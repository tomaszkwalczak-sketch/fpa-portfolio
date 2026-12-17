"""The publish payload (FORECAST_STUDIO.md 4.9), without a database: the identities plan.usp_PublishVersion checks are exact to the
cent and the payload says what the engine says. test_official_job.py publishes it and reads the views Power BI reads."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest
from test_engine import CASES, drivers
from test_engine_golden import fixture_history

from app import baseline, payload
from engine import Adjustment, calculate

CHANGED = "changed drivers with every adjustment type"


def cents(values):
    return [round(v * 100) for v in values]


def fake_actuals(history):
    pl = {a.code: [1000.0 + m for m in range(12)] for a in history.dims.accounts}
    return SimpleNamespace(pl=pl, dims=history.dims, ebitda_history=[500.0 + m for m in range(12)], arr_close=history.arr)


@pytest.fixture(scope="module", params=["defaults", CHANGED])
def built(request):
    history, settings = fixture_history()
    adjustments = [Adjustment.model_validate(a) for a in CASES[request.param]["adjustments"]]
    final = calculate(history, drivers(request.param), adjustments, settings)
    plain = calculate(history, drivers(request.param), [], settings)
    out = payload.build(fake_actuals(history), history, None, final, plain, version_id=7, forecast_case="Base")
    return history, final, plain, out


def test_every_account_is_there_and_adds_up_to_the_engine(built):
    history, final, _, out = built
    assert out["versionId"] == 7 and out["asOf"] == history.as_of.isoformat() and len(out["months"]) == 12
    for account in history.dims.accounts:
        rows = [r["amounts"] for r in out["pnl"] if r["accountCode"] == account.code]
        assert rows, account.code
        assert [sum(cents(v)) for v in zip(*rows, strict=True)] == cents(final.pl[account.code]), account.code


def test_only_subscription_and_usage_revenue_are_split_and_the_split_follows_the_forecast(built):
    history, final, _, out = built
    cells = len(history.dims.regions) * len(history.dims.products)
    split = history.dims.revenue_accounts[:2]
    for account in history.dims.accounts:
        rows = [r for r in out["pnl"] if r["accountCode"] == account.code]
        assert len(rows) == (cells if account.code in split else 1)
        assert all((r["region"] is None) == (account.code not in split) for r in rows)
    sub = final.operating.sub_cells
    total = sum(sub[r][j][0] for r in range(len(history.dims.regions)) for j in range(len(history.dims.products)))
    for row in (r for r in out["pnl"] if r["accountCode"] == split[0]):
        r, j = history.dims.regions.index(row["region"]), history.dims.products.index(row["product"])
        assert row["amounts"][0] == pytest.approx(final.pl[split[0]][0] * sub[r][j][0] / total, abs=0.02)


def test_the_arr_bridge_is_exact_and_ends_where_the_engine_ends(built):
    history, final, _, out = built
    assert len(out["arr"]) == len(history.dims.regions) * len(history.dims.products)
    for row in out["arr"]:
        o, n, e, c, h, z = (cents(row[k]) for k in ("open", "newBusiness", "expansion", "contraction", "churn", "close"))
        for m in range(12):
            assert z[m] == o[m] + n[m] + e[m] - c[m] - h[m]
            assert min(o[m], n[m], e[m], c[m], h[m], z[m]) >= 0
            if m:
                assert o[m] == z[m - 1]
    assert sum(r["close"][11] for r in out["arr"]) == pytest.approx(final.operating.bridge["close"][11], abs=0.5)
    bridge = final.operating.bridge
    assert sum(sum(r["expansion"]) for r in out["arr"]) == pytest.approx(sum(bridge["exp"]) + sum(bridge["up"]), abs=1)


def test_cash_rolls_forward_exactly_and_free_cash_flow_includes_interest(built):
    _, final, _, out = built
    c = {k: cents(v) for k, v in out["cash"].items()}
    for m in range(12):
        assert c["operatingCashFlow"][m] == c["ebitda"][m] + c["cashTaxes"][m] + c["interest"][m] + c["workingCapital"][m]
        assert c["freeCashFlow"][m] == c["operatingCashFlow"][m] - c["capex"][m]
        assert c["closing"][m] == c["opening"][m] + c["freeCashFlow"][m]
        if m:
            assert c["opening"][m] == c["closing"][m - 1]
    assert out["cash"]["closing"] == pytest.approx(final.cash.close, abs=0.005)
    assert out["cash"]["freeCashFlow"] == pytest.approx(final.cash.net, abs=0.02)  # with interest
    before_interest = [f - i for f, i in zip(out["cash"]["freeCashFlow"], out["cash"]["interest"], strict=True)]
    assert before_interest == pytest.approx(final.cash.fcf, abs=0.02)  # what Scenarios and Cash show as free cash flow


def test_departments_add_up_to_the_rounded_headcount(built):
    _, final, _, out = built
    for m in range(12):
        values = [row["close"][m] for row in out["headcount"]]
        assert all(isinstance(v, int) and v >= 0 for v in values)
        assert sum(values) == int(final.operating.hc_total[m] + 0.5)


def test_steps_and_totals(built):
    history, final, plain, out = built
    assert list(out["steps"]) == ["Naive", "DriversOnly", "Final"]  # no baseline run: no Statistical step
    revenue_codes = history.dims.revenue_accounts
    assert out["steps"]["Naive"]["Revenue"] == [len(revenue_codes) * 1011.0] * 12
    assert out["steps"]["Naive"]["EBITDA"] == [511.0] * 12
    assert out["steps"]["DriversOnly"]["Revenue"] == pytest.approx(plain.revenue, abs=0.005)
    assert out["steps"]["Final"]["EBITDA"] == pytest.approx(final.ebitda, abs=0.005)
    assert out["totals"] == {
        "revenue": sum(final.revenue),
        "ebitda": sum(final.ebitda),
        "closingArr": final.operating.bridge["close"][11],
        "closingCash": final.cash.close[11],
    }


def test_the_statistical_step_uses_the_baseline_and_repeats_payroll():
    history, _ = fixture_history()
    actuals = fake_actuals(history)
    first_revenue = history.dims.revenue_accounts[0]
    non_payroll = next(a.code for a in history.dims.accounts if a.kind == "np")

    def series(code, value):
        months = [d.isoformat() for d in history.months]
        row = baseline.MethodRow(
            "Theta", True, None, None, None, False, False, None, None, [], [], [], months, [value] * 12, [0.0] * 12, [0.0] * 12
        )
        return baseline.SeriesRun(f"{code}:X", 24, {"Theta": row})

    run = baseline.ModelRunData(
        "b", history.as_of, date(2026, 1, 1), "t", {s.key: s for s in (series(first_revenue, 5000.0), series(non_payroll, 70.0))}
    )
    step = payload.statistical_step(actuals, run)
    last = 1011.0  # every account's last actual month in the stand-in
    revenue = 5000.0 + last * (len(history.dims.revenue_accounts) - 1)
    other_costs = sum(1 for a in history.dims.accounts if a.kind != "rev") - 1
    assert step["Revenue"] == [revenue] * 12
    assert step["EBITDA"] == [revenue - 70.0 - last * other_costs] * 12
    assert step["ARR"] == [5000.0 * 12] * 12


def test_a_line_below_zero_cannot_be_published():
    history, settings = fixture_history()
    account = next(a for a in history.dims.accounts if a.kind == "np")
    cut = Adjustment.model_validate(
        {"id": 1, "acc": account.code, "months": [2], "type": "decrease", "unit": "eur", "amount": 10_000_000_000, "comment": "x"}
    )
    final = calculate(history, drivers(), [cut], settings)
    with pytest.raises(payload.PayloadError, match=f"{account.name} is below zero"):
        payload.build(fake_actuals(history), history, None, final, final, version_id=1, forecast_case="Base")
