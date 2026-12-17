"""FS-03 and FS-04: the engine's inputs and default drivers come from the database, and no month is hard-coded.

Needs FinanceHub (marker `db`). FS-04 uses two databases with different as-of months: FinanceHub (rolled) and FinanceHub_seed
(the seed state, built by database/tools/build_seed_db.py); it skips if the second one does not exist.
"""

from __future__ import annotations

import io
import re
import tokenize
from datetime import date
from pathlib import Path

import pytest

from app import history
from app.defaults import default_drivers
from engine import calculate

pytestmark = pytest.mark.db
API = Path(__file__).resolve().parents[1] / "api"


def _connect(database: str | None = None):
    import pyodbc

    from app import db, settings

    if database is None:
        return db.connect()
    conn_string = re.sub(r"Database=[^;]+", f"Database={database}", settings.connection_string(), count=1)
    return pyodbc.connect(conn_string, timeout=60)


@pytest.fixture(scope="module")
def main_db():
    conn = _connect()
    yield conn
    conn.close()


@pytest.fixture(scope="module")
def seed_db():
    try:
        conn = _connect("FinanceHub_seed")
    except Exception:
        pytest.skip("FinanceHub_seed does not exist here (python database/tools/build_seed_db.py --name FinanceHub_seed)")
    yield conn
    conn.close()


def one(conn, sql, *params):
    return conn.cursor().execute(sql, *params).fetchone()[0]


def revenue_of(a, m):
    return sum(a.pl[c][m] for c in a.dims.revenue_accounts)


@pytest.fixture(scope="module")
def loaded(main_db):
    a = history.load_actuals(main_db)
    return a, history.build_history(a), history.engine_settings(a), default_drivers(a)


# ----------------------------------------------------------------------------- FS-04: no hard-coded months


def test_the_timeline_is_read_from_the_database(main_db, loaded):
    a, h, _, _ = loaded
    as_of = one(main_db, "SELECT ActualsThrough FROM demo.SyntheticDataNotice")
    assert a.as_of == as_of == h.as_of
    assert len(h.months) == 12 and len(a.hist_months) == 12
    assert a.hist_months[-1] == as_of
    assert h.months[0] > as_of and (h.months[0].year, h.months[0].month) == (as_of.year + (as_of.month == 12), as_of.month % 12 + 1)
    assert all(m.month != n.month or m.year != n.year for m, n in zip(h.months, h.months[1:], strict=False))
    assert h.months[-1].month == as_of.month and h.months[-1].year == as_of.year + 1  # 12 months, so a year ahead
    assert h.jan_index is not None and h.months[h.jan_index].month == 1


def test_two_as_of_months_move_every_label_and_window(main_db, seed_db):
    """FS-04: the same code on two databases with different as-of months. Nothing is shared except the code."""
    a1, a2 = history.load_actuals(main_db), history.load_actuals(seed_db)
    assert a1.as_of != a2.as_of
    for a in (a1, a2):
        h = history.build_history(a)
        assert a.hist_months[-1] == a.as_of and h.months[0] > a.as_of
        assert (h.months[-1].year, h.months[-1].month) == (a.as_of.year + 1, a.as_of.month)
        assert h.months[h.jan_index].month == 1
        s = history.engine_settings(a)
        # one cash parameter per window month, taken from the calendar month of that window month
        assert len(s.def_idx) == 12
    d1, d2 = history.build_history(a1), history.build_history(a2)
    assert d1.months != d2.months and d1.jan_index != d2.jan_index
    # each answer follows its own as-of month
    for a in (a1, a2):
        r = calculate(history.build_history(a), default_drivers(a), [], history.engine_settings(a))
        assert r.kpis.revenue > 0


def test_no_month_or_year_is_written_in_the_code():
    """FS-04, source check: no number or string in the engine or the app reads like a calendar month, a year or a fiscal year."""
    month_names = {
        "jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec",
        "january", "february", "march", "april", "june", "july", "august", "september", "october", "november", "december",
    }  # fmt: skip
    problems = []
    for path in [*(API / "engine").glob("*.py"), *(API / "app").glob("*.py")]:
        tokens = list(tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline))
        for i, tok in enumerate(tokens):
            if tok.type == tokenize.NUMBER and re.fullmatch(r"20[23]\d", tok.string):
                problems.append(f"{path.name}:{tok.start[0]} year {tok.string}")
            if tok.type == tokenize.STRING:
                text = tok.string.strip("\"'").lower()
                is_docstring = (
                    i > 0 and tokens[i - 1].type in (tokenize.NEWLINE, tokenize.NL, tokenize.INDENT, tokenize.DEDENT) and len(text) > 40
                )
                if is_docstring:
                    continue
                if text in month_names or re.fullmatch(r"(19|20)\d\d(-\d\d(-\d\d)?)?", text) or re.fullmatch(r"fy\d\d", text):
                    problems.append(f"{path.name}:{tok.start[0]} {tok.string}")
    assert not problems, problems


# ----------------------------------------------------------------------------- FS-03: defaults derived from the database


def test_first_forecast_month_revenue_is_close_to_the_last_actual_month(main_db, seed_db):
    for conn in (main_db, seed_db):
        a = history.load_actuals(conn)
        r = calculate(history.build_history(a), default_drivers(a), [], history.engine_settings(a))
        last_actual = revenue_of(a, 11)
        change = r.revenue[0] / last_actual - 1
        assert abs(change) <= 0.03, f"as-of {a.as_of}: month 1 revenue {change:+.2%} against the last actual month"


def test_actuals_equal_direct_queries(main_db, loaded):
    a, _, _, _ = loaded
    as_of_key = history.key(a.as_of)
    direct_revenue = one(
        main_db,
        "SELECT SUM(f.Amount) FROM demo.Financials f JOIN demo.Account x ON x.AccountKey = f.AccountKey "
        "WHERE f.ScenarioKey = 1 AND x.IsRevenue = 1 AND f.DateKey = ?",
        as_of_key,
    )
    assert abs(revenue_of(a, 11) - float(direct_revenue)) < 0.01
    assert (
        abs(a.cash - float(one(main_db, "SELECT ClosingCash FROM demo.CashFlow WHERE ScenarioKey = 1 AND DateKey = ?", as_of_key))) < 0.01
    )
    arr = one(main_db, "SELECT SUM(ClosingARR) FROM demo.RecurringRevenue WHERE ScenarioKey = 1 AND DateKey = ?", as_of_key)
    assert abs(sum(sum(r) for r in a.arr_close) - float(arr)) < 0.01
    ebitda = one(
        main_db,
        "SELECT SUM(CASE WHEN x.IsRevenue = 1 THEN f.Amount ELSE -f.Amount END) FROM demo.Financials f "
        "JOIN demo.Account x ON x.AccountKey = f.AccountKey "
        "WHERE f.ScenarioKey = 1 AND f.DateKey = ?",
        as_of_key,
    )
    assert abs(a.ebitda_history[-1] - float(ebitda)) < 0.01
    # billings of the last actual month: the stated rule (revenue + change in deferred revenue) reproduces the table
    billings = one(main_db, "SELECT Billings FROM demo.WorkingCapital WHERE ScenarioKey = 1 AND DateKey = ?", as_of_key)
    assert abs(sum(a.bills[k][1] for k in "sup") - float(billings)) < 5.0


def test_revenue_drivers_equal_direct_sql(main_db, loaded):
    a, _, _, d = loaded
    first_key = history.key(a.hist_months[0])
    as_of_key = history.key(a.as_of)
    for r, name in enumerate(a.dims.regions):
        exp, nb, opening = (
            main_db.cursor()
            .execute(
                "SELECT SUM(ExpansionARR), SUM(NewBusinessARR), SUM(OpeningARR) FROM demo.RecurringRevenue rr "
                "JOIN demo.Region g ON g.RegionKey = rr.RegionKey "
                "WHERE rr.ScenarioKey = 1 AND rr.DateKey BETWEEN ? AND ? AND g.Region = ?",
                first_key,
                as_of_key,
                name,
            )
            .fetchone()
        )
        g = d.regions[r]
        assert g.nb == pytest.approx(float(nb) / 12)  # the average month of the last 12
        assert g.expA == pytest.approx(float(exp) / (float(opening) / 12) * 100)  # sum of the movement / average opening ARR
        assert g.method == "runrate" and len(g.monthly) == 12
    assert sum(d.prodMix) == pytest.approx(100)
    assert sum(d.seasNB) / 12 == pytest.approx(1.0)  # an average month is 1.00
    sub, usage = (sum(a.pl[c]) for c in ("4010", "4020"))
    assert d.usagePct == pytest.approx(usage / sub * 100)


def test_every_default_comes_from_the_settings_and_data(loaded):
    a, h, s, d = loaded
    assert d.uplift == float(a.settings["PriceUpliftPct"]) and d.people.merit == float(a.settings["MeritPct"])
    assert all(p.attrA == float(a.settings["AttritionPct"]) for p in d.people.depts)
    assert d.fx.start == d.fx.end == a.fx_ref > 0
    assert d.fx.naUsd == float(a.settings["Fx.NaUsdPct"]) and d.fx.hostUsd == float(a.settings["Fx.HostUsdPct"])
    assert {c.method for c in d.costs.acc.values()} == {"pctRev", "perHead", "fixed"}
    assert set(d.costs.acc) == {x.code for x in h.dims.accounts if x.kind == "np"}
    assert all(c.seas == c.py for c in d.costs.acc.values())
    assert all(p.cph > 0 for p in d.people.depts) and all(len(p.hires) == 12 for p in d.people.depts)
    assert d.deals == [] and d.costs.oneoffs == [] and d.capex.oneoffs == []  # a new draft starts clean
    assert all(g.note == "" for g in d.regions)
    # the cash parameters are the working-capital settings, not typed numbers
    assert abs(sum(s.collect) - 1) < 1e-9
    assert abs(sum(s.pay) - 1) < 1e-9 and s.tax_pct > 0 and len(s.def_idx) == 12


def test_covenant_schedule_comes_from_plan_setting(main_db, loaded):
    a, _, s, _ = loaded
    rows = (
        main_db.cursor()
        .execute("SELECT SettingKey, SettingValue FROM [plan].[Setting] WHERE SettingKey LIKE 'Covenant.MinLtmEbitda.2%'")
        .fetchall()
    )
    assert len(rows) >= 1 and len(s.covenants.min_ltm_ebitda) == len(rows)
    for key, value in rows:
        assert s.covenants.min_ltm_ebitda[date.fromisoformat(key.rsplit(".", 1)[1])] == float(value)
    assert s.covenants.flat_after == float(a.settings["Covenant.MinLtmEbitda.FlatAfter"])


def test_open_deals_are_read_from_the_database(main_db, loaded):
    a, h, _, _ = loaded
    in_window = one(
        main_db,
        "SELECT COUNT(*) FROM demo.PipelineDeal WHERE ExpectedCloseDateKey > ? AND ExpectedCloseDateKey <= ?",
        history.key(a.as_of),
        history.key(h.months[-1]),
    )
    assert len(h.open_deals) == in_window > 0
    assert all(0 < d.prob < 1 and d.arr > 0 and 0 <= d.month < 12 for d in h.open_deals)


# ----------------------------------------------------------------------------- 4.11a: hiring keeps fractions, collection follows the days


def test_default_hiring_follows_the_budget_path_without_losing_fractions_of_people(loaded):
    """Leavers are replaced as fractions (a department that loses 0.3 people a month still replaces about 3.6 a year), so the closing
    headcount lands within one person of today's headcount plus the budget's growth. Rounding every month on its own put R&D 4 above
    and Sales 2-3 below it."""
    a, h, s, d = loaded
    result = calculate(h, d, [], s)
    for i, dept in enumerate(result.operating.dept):
        path = a.budget_hc[i]
        last = max(m for m in range(12) if path[m + 1] is not None)
        expected = a.hc_close[i] + path[last + 1] - path[0]
        assert abs(dept.close[last] - expected) <= 1.0, (a.dims.departments[i], dept.close[last], expected)
        assert all(float(v).is_integer() for v in d.people.depts[i].hires)  # still whole people each month


@pytest.mark.parametrize(
    ("days", "split"),
    [("53", (0.2333, 0.7667)), ("47.4", (0.42, 0.58)), ("30", (1.0, 0.0)), ("20", (1.0, 0.0)), ("100", (0.0, 1.0))],
)
def test_collection_follows_the_measured_days(days, split):
    one, two = history.collection_split({"WorkingCapital.DsoDays": days, "Collection.Month1Pct": "42", "Collection.Month2Pct": "58"})
    assert (round(one, 4), round(two, 4)) == split and abs(one + two - 1) < 1e-9


def test_collection_falls_back_to_the_stored_shares_without_measured_days():
    assert history.collection_split({"Collection.Month1Pct": "42", "Collection.Month2Pct": "58"}) == (0.42, 0.58)


def test_the_cash_parameters_use_the_measured_days(loaded):
    a, _, s, _ = loaded
    assert round(s.collect[0] * 30 + s.collect[1] * 60, 1) == round(float(a.settings["WorkingCapital.DsoDays"]), 1)
