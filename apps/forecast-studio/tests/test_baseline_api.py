"""The baseline as the app reads it (milestone 4.2a): plan.ModelRun -> Needs attention, anomaly dots, History tab.

The unit tests use rows built by hand. The `db` tests write a run into the local FinanceHub through the job's own writer, with a
stand-in fitter whose numbers are known, and remove exactly that run afterwards (the real runs of the job are never touched).
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

import pytest
from test_baselinelib import Fake
from test_sessions import client, fake_ip, fake_turnstile, start, tidy  # noqa: F401  (fixtures)
from test_view_api import session  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "forecast-studio" / "jobs" / "baseline"))
import baseline_job  # noqa: E402
import baselinelib as lib  # noqa: E402

from app import baseline, context  # noqa: E402


def test_the_job_and_the_api_name_the_series_the_same_way():
    # the job (own environment, no app code) and the API keep two copies of the rule: they must never drift apart
    assert lib.REGIONAL_ACCOUNTS == baseline.REGIONAL_ACCOUNTS and lib.ALL_REGIONS == baseline.ALL_REGIONS
    for account, region in [("4010", "EMEA"), ("4020", "EMEA"), ("4030", "APAC"), ("6240", "LATAM")]:
        assert lib.series_key(account, region) == baseline.series_key(account, region)


MONTHS = [date(2026, 12, 31), date(2027, 1, 31)] + [date(2027, m, 28) for m in range(2, 12)]


# ----------------------------------------------------------------------------- by hand: rows -> answers


def row(key, method, selected, forecast, band=10.0, as_of=date(2026, 11, 30), fallback=None, wape=1.0):
    months = [d.isoformat() for d in MONTHS]
    back = json.dumps({"months": months[:6], "actual": [1.0] * 6, "forecast": [1.0] * 6})
    fore = json.dumps({"months": months, "forecast": [forecast] * 12, "lo80": [forecast - band] * 12, "hi80": [forecast + band] * 12})
    return (
        as_of,
        key,
        method,
        selected,
        wape,
        0.5,
        1.0,
        back,
        fore,
        1 if fallback else 0,
        "2026-12-07",
        26,
        1,
        fallback,
        "AutoARIMA: failed" if fallback else None,
        "statsforecast 2.1.1",
    )


def rows_for(keys, **kw):
    out = []
    for key in keys:
        out.append(row(key, "AutoETS", 0, 100.0, **kw))
        out.append(row(key, "Theta", 1, 110.0, wape=0.5, **kw))
    return out


def test_build_reads_rows_and_picks_the_selected_method():
    data = baseline.build("b", rows_for(["4010:EMEA", "4010:APAC"]), date(2026, 11, 30), MONTHS)
    assert list(data.series) == ["4010:EMEA", "4010:APAC"]
    assert data.chosen("4010:EMEA").method == "Theta"  # the most accurate by default
    assert data.chosen("4010:EMEA", {"4010:EMEA": "AutoETS"}).method == "AutoETS"  # the draft's choice
    assert data.chosen("4010:EMEA", {"4010:EMEA": "Nonsense"}).method == "Theta"  # an unknown choice is ignored


def test_a_run_for_another_as_of_month_or_window_is_not_used():
    assert baseline.build("b", rows_for(["4010:EMEA"]), date(2026, 12, 31), MONTHS) is None
    assert baseline.build("b", rows_for(["4010:EMEA"]), date(2026, 11, 30), MONTHS[1:] + [date(2027, 12, 31)]) is None
    assert baseline.build("b", [], date(2026, 11, 30), MONTHS) is None


def test_revenue_total_is_the_sum_of_the_chosen_methods_and_the_ranges_add_up():
    data = baseline.build("b", rows_for(["4010:EMEA", "4010:APAC", "4020:EMEA"]), date(2026, 11, 30), MONTHS)
    forecast, lo, hi = baseline.revenue_total(data, ["4010", "4020"])
    assert forecast == [330.0] * 12 and lo == [300.0] * 12 and hi == [360.0] * 12  # 3 series x 110 +- 3 x 10
    forecast, _, _ = baseline.revenue_total(data, ["4010", "4020"], {"4010:EMEA": "AutoETS"})
    assert forecast == [320.0] * 12


def test_account_range_sums_the_regions_and_names_the_method():
    data = baseline.build("b", rows_for(["4010:EMEA", "4010:APAC", "5010:EMEA"]), date(2026, 11, 30), MONTHS)
    r = baseline.account_range(data, "4010", 3)
    assert (r.forecast, r.lo, r.hi, r.method) == (220.0, 200.0, 240.0, "Theta")
    assert baseline.account_range(data, "9999", 0) is None


def test_summary_names_the_method_that_fell_back_most():
    plain = baseline.build("b", rows_for(["4010:EMEA", "4010:APAC"]), date(2026, 11, 30), MONTHS)
    assert baseline.summary(plain, ["4010"]).fallback_series == 0
    rows = rows_for(["4010:EMEA", "4010:APAC"])
    rows += [row(k, "AutoARIMA", 0, 100.0, fallback="AutoETS") for k in ("4010:EMEA", "4010:APAC")]
    s = baseline.summary(baseline.build("b", rows, date(2026, 11, 30), MONTHS), ["4010"])
    assert (s.fallback_series, s.series_count, s.primary_method, s.fallback_method) == (2, 2, "ARIMA", "Exponential smoothing")
    assert baseline.summary(None, ["4010"]) is None


# ----------------------------------------------------------------------------- live: a run written into the local database


class Level(Fake):
    """Forecasts a flat multiple of the last 12 months' average, so the statistical total is known and far from the drivers."""

    def __init__(self, factor, **kw):
        super().__init__(**kw)
        self.factor = factor

    def fit(self, method, y, horizon, band):
        if method in self.fail:
            raise ValueError(f"{method} did not converge")
        level = self.factor * sum(y[-12:]) / 12
        extra = {"AutoETS": 0.0, "AutoARIMA": 0.001, "Theta": 0.002, "SeasonalNaive": 0.003}[method] * level
        point = [level + extra] * horizon
        lo = [p * 0.99 for p in point] if band else None
        hi = [p * 1.01 for p in point] if band else None
        return lib.Fit(point, lo, hi, seasonal=True)


@pytest.fixture
def stored_run():
    from app import db

    made: list[str] = []

    def store(fitter) -> str:
        with db.connect() as conn:
            as_of, history, forecast, series = baseline_job.load_inputs(conn)
            results = [lib.run_series(k, v, fitter) for k, v in series.items()]
            batch = baseline_job.write_results(conn, as_of, history, forecast, results, "t" * 64, "test fitter")
        made.append(batch)
        context.reset()
        return batch

    yield store
    with db.connect() as conn:
        for batch in made:
            conn.cursor().execute("DELETE FROM [plan].[ModelRun] WHERE RunBatchId = ?", batch)
        conn.commit()
    context.reset()


@pytest.mark.db
def test_the_context_reads_the_newest_run_and_ignores_a_stale_one(stored_run):
    from app import db

    batch = stored_run(Level(1.0))
    data = context.get().baseline
    assert data is not None and data.batch.lower() == batch.lower()
    assert len(data.series) == 14 and all(len(s.methods) == 5 for s in data.series.values())
    assert all(sum(m.is_selected for m in s.methods.values()) == 1 for s in data.series.values())
    # the same run, but for another as-of month: not used until tonight's run
    with db.connect() as conn:
        conn.cursor().execute("UPDATE [plan].[ModelRun] SET AsOfDate = '2020-01-31' WHERE RunBatchId = ?", batch)
        conn.commit()
    context.reset()
    assert context.get().baseline is None


@pytest.mark.db
def test_the_three_statistical_rules_fire_on_a_live_run(session, stored_run):  # noqa: F811
    c, headers, _ = session
    quiet = c.post("/api/forecast/calculate", json={}, headers=headers).json()["attention"]
    assert {"anomaly", "gap", "fallback"}.isdisjoint(i["id"] for i in quiet)  # no run yet: silent
    stored_run(Level(0.5, fail={"AutoARIMA"}))  # statistics at half of what the drivers say, ARIMA never fits
    items = {i["id"]: i for i in c.post("/api/forecast/calculate", json={}, headers=headers).json()["attention"]}
    assert items["anomaly"]["target"]["page"] == "pl" and items["anomaly"]["severity"] == "amber"
    assert "vs the statistical forecast" in items["gap"]["text"]
    # the click lands on the revenue series where the drivers and the statistics are furthest apart, in euros
    target = items["gap"]["target"]
    assert target["page"] == "baseline"
    revenue = [k for k in context.get().baseline.series if k.split(":")[0] in context.get().revenue_accounts]
    apart = {}
    for k in revenue:
        o = c.post("/api/forecast/baseline/compare", json={"series": k}, headers=headers).json()
        apart[k] = abs(o["drivers"] - o["statistics"])
    assert target["series"] == max(apart, key=lambda k: apart[k])
    assert items["fallback"]["severity"] == "info"
    assert items["fallback"]["text"] == "ARIMA could not fit 14 of 14 series. Exponential smoothing was used for them."
    pl = c.post("/api/forecast/pl", json={"compare": "none"}, headers=headers).json()
    assert pl["anomalyMonths"], "dots on the revenue row"


def snapshot(c, headers):
    """Everything /calculate and /pl return, except the parts that are meant to depend on the baseline."""
    calc = c.post("/api/forecast/calculate", json={}, headers=headers).json()
    calc.pop("attention")
    pl = c.post("/api/forecast/pl", json={"compare": "none"}, headers=headers).json()
    pl.pop("anomalyMonths")
    for cell in pl["cells"].values():
        cell.pop("statistical")
    return calc, pl


@pytest.mark.db
def test_a_run_changes_no_home_or_pl_number_only_the_statistical_parts(session, stored_run):  # noqa: F811
    c, headers, _ = session
    before = snapshot(c, headers)
    stored_run(Level(0.5))
    after = snapshot(c, headers)
    assert before == after


@pytest.mark.db
def test_the_history_tab_range_equals_the_sum_of_the_regions_read_straight_from_sql(session, stored_run):  # noqa: F811
    from app import db

    c, headers, _ = session
    shown = c.post("/api/forecast/pl", json={"compare": "none"}, headers=headers).json()["cells"]
    assert all(cell["statistical"] is None for cell in shown.values())
    batch = stored_run(Level(1.0))
    cells = c.post("/api/forecast/pl", json={"compare": "none"}, headers=headers).json()["cells"]
    with db.connect() as conn:
        rows = (
            conn.cursor()
            .execute(
                "SELECT ForecastJson FROM [plan].[ModelRun] WHERE RunBatchId = ? AND SeriesKey LIKE '4010:%' AND IsSelected = 1", batch
            )
            .fetchall()
        )
    assert len(rows) == 4
    for month in (0, 5, 11):
        parts = [json.loads(r[0]) for r in rows]
        stat = cells[f"4010|{month}"]["statistical"]
        assert stat["forecast"] == pytest.approx(sum(p["forecast"][month] for p in parts), abs=0.01)
        assert stat["lo"] == pytest.approx(sum(p["lo80"][month] for p in parts), abs=0.01)
        assert stat["hi"] == pytest.approx(sum(p["hi80"][month] for p in parts), abs=0.01)
        assert stat["lo"] <= stat["forecast"] <= stat["hi"]
    revenue = cells["rev|3"]["statistical"]
    assert revenue["forecast"] == pytest.approx(sum(cells[f"{a}|3"]["statistical"]["forecast"] for a in ("4010", "4020", "4030")), abs=0.01)
