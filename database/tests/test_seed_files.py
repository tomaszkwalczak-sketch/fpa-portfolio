"""File-based tests for the seed files (DB-03 manifest part, DB-04, DB-07). No database: these run in CI too."""

import datetime as dt
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import derive_new_tables as derive
import pytest
import seedlib

DB_DIR = Path(__file__).resolve().parent.parent


def rows(directory, table):
    return seedlib.read_dicts(directory, table)


def total(items, field):
    return sum((Decimal(i[field]) for i in items), Decimal(0))


@pytest.fixture(scope="module")
def inp():
    return derive.load_inputs()


@pytest.fixture(scope="module")
def actual_cash(inp):
    return {int(r["DateKey"]): r for r in rows(seedlib.LEGACY_DIR, "CashFlow") if int(r["ScenarioKey"]) == inp["actual"]}


# ---------------------------------------------------------------- DB-03 (CI part): files match manifests
@pytest.mark.parametrize("directory", [seedlib.LEGACY_DIR, seedlib.DERIVED_DIR], ids=["legacy", "derived"])
def test_seed_files_match_manifest(directory):
    assert seedlib.verify_directory(directory) == []


def test_every_seed_table_has_a_file():
    for directory, table in seedlib.LOAD_ORDER:
        assert (directory / f"{table}.csv.gz").exists(), table


def test_legacy_row_counts_are_the_original_ones():
    counts = {t: e["rows"] for t, e in seedlib.read_manifest(seedlib.LEGACY_DIR)["tables"].items()}
    assert counts["Financials"] == 54432 and counts["RecurringRevenue"] == 3024
    assert counts["Headcount"] == 504 and counts["CashFlow"] == 84 and counts["Date"] == 1095


def test_derived_files_are_reproducible_from_legacy_files(inp):
    """Running the derivation again gives exactly the committed files (so nothing changes by accident)."""
    working_capital, _ = derive.derive_working_capital(inp)
    fresh = {
        "Capex": derive.derive_capex(inp),
        "WorkingCapital": working_capital,
        "Pipeline": derive.derive_pipeline(inp),
        "PipelineDeal": derive.derive_open_deals(inp),
        "FxRate": derive.derive_fx(inp),
    }
    for table, data in fresh.items():
        _, committed = seedlib.read_table(seedlib.DERIVED_DIR, table)
        assert [derive.format_row(table, r) for r in data] == committed, table


# ---------------------------------------------------------------- DB-04: the as-of month is read from one place
def test_as_of_comes_from_the_notice_and_matches_the_date_table(inp):
    notice = rows(seedlib.LEGACY_DIR, "SyntheticDataNotice")
    assert len(notice) == 1
    as_of = dt.date.fromisoformat(notice[0]["ActualsThrough"])
    assert (as_of + dt.timedelta(days=1)).day == 1, "ActualsThrough must be a month-end"
    for r in rows(seedlib.LEGACY_DIR, "Date"):
        expected = "Actual" if dt.date.fromisoformat(r["Date"]) <= as_of else "Forecast"
        assert r["PeriodType"] == expected, r["Date"]


def test_date_table_covers_as_of_plus_12_months(inp):
    dates = [dt.date.fromisoformat(r["Date"]) for r in rows(seedlib.LEGACY_DIR, "Date")]
    as_of = dt.date.fromisoformat(rows(seedlib.LEGACY_DIR, "SyntheticDataNotice")[0]["ActualsThrough"])
    assert min(dates) == dt.date(2024, 10, 1)
    y, m = seedlib.add_months(as_of.year, as_of.month, 12)
    assert max(dates) >= dt.date.fromisoformat(f"{y}-{m:02d}-01")


def test_no_month_is_hard_coded_in_the_seed_or_tool_scripts():
    pattern = re.compile(r"\b20[2-3]\d(0[1-9]|1[0-2])[0-3]\d\b|\b20[2-3]\d-(0[1-9]|1[0-2])\b")
    offenders = []
    for folder in ("seed", "tools"):
        for path in (DB_DIR / folder).glob("*.py"):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                if pattern.search(line):
                    offenders.append(f"{path.name}:{number}: {line.strip()}")
    assert offenders == []


# ---------------------------------------------------------------- DB-07: derived tables reconcile
def test_capex_sums_to_cash_flow_capex_every_month(inp, actual_cash):
    per_month = defaultdict(Decimal)
    for r in rows(seedlib.DERIVED_DIR, "Capex"):
        assert Decimal(r["Amount"]) >= 0
        per_month[int(r["DateKey"])] += Decimal(r["Amount"])
    assert sorted(per_month) == inp["actual_months"], "capex covers actual months only"
    for month, amount in per_month.items():
        assert amount == Decimal(actual_cash[month]["CapitalExpenditure"]), month


def test_working_capital_reproduces_change_in_working_capital(inp, actual_cash):
    wc = rows(seedlib.DERIVED_DIR, "WorkingCapital")
    assert [int(r["DateKey"]) for r in wc] == inp["actual_months"], "actual months only"
    for r in wc:
        change = ((Decimal(r["DeferredRevenue"]) - Decimal(r["OpeningDeferredRevenue"]))
                  - (Decimal(r["AccountsReceivable"]) - Decimal(r["OpeningAccountsReceivable"]))
                  + (Decimal(r["AccountsPayable"]) - Decimal(r["OpeningAccountsPayable"]))
                  + Decimal(r["OtherWorkingCapital"]))
        assert change == Decimal(actual_cash[int(r["DateKey"])]["ChangeInWorkingCapital"]), r["DateKey"]
        assert Decimal(r["OtherWorkingCapital"]) == 0, "no balancing line: the residual sits in CashCollected"
        assert Decimal(r["CashCollected"]) > 0
        # the balances roll forward from billings, collections, spend and payments
        assert Decimal(r["AccountsReceivable"]) == (Decimal(r["OpeningAccountsReceivable"])
                                                    + Decimal(r["Billings"]) - Decimal(r["CashCollected"]))
        assert Decimal(r["AccountsPayable"]) == (Decimal(r["OpeningAccountsPayable"])
                                                 + Decimal(r["SupplierSpend"]) - Decimal(r["SupplierPayments"]))


def test_receivables_are_never_negative_and_dso_is_between_30_and_75_days():
    for r in rows(seedlib.DERIVED_DIR, "WorkingCapital"):
        receivables, billings = Decimal(r["AccountsReceivable"]), Decimal(r["Billings"])
        assert receivables >= 0, r["DateKey"]
        assert Decimal(30) <= receivables / billings * 30 <= Decimal(75), r["DateKey"]


def test_working_capital_opening_is_previous_closing():
    wc = rows(seedlib.DERIVED_DIR, "WorkingCapital")
    for prev, cur in zip(wc, wc[1:], strict=False):
        assert cur["OpeningAccountsReceivable"] == prev["AccountsReceivable"]
        assert cur["OpeningDeferredRevenue"] == prev["DeferredRevenue"]
        assert cur["OpeningAccountsPayable"] == prev["AccountsPayable"]


def test_pipeline_won_equals_actual_new_business_arr_by_region(inp):
    expected = defaultdict(Decimal)
    for r in rows(seedlib.LEGACY_DIR, "RecurringRevenue"):
        if int(r["ScenarioKey"]) == inp["actual"]:
            expected[(int(r["DateKey"]), int(r["RegionKey"]))] += Decimal(r["NewBusinessARR"])
    pipeline = rows(seedlib.DERIVED_DIR, "Pipeline")
    assert {(int(r["DateKey"]), int(r["RegionKey"])) for r in pipeline} == set(expected)
    for r in pipeline:
        assert Decimal(r["WonARR"]) == expected[(int(r["DateKey"]), int(r["RegionKey"]))]
        assert Decimal(r["LostARR"]) >= 0 and Decimal(r["PipelineCreatedARR"]) >= 0


def test_pipeline_win_rate_and_cycle_are_about_22_percent_and_3_months():
    pipeline = rows(seedlib.DERIVED_DIR, "Pipeline")
    won, lost = total(pipeline, "WonARR"), total(pipeline, "LostARR")
    assert Decimal("0.20") <= won / (won + lost) <= Decimal("0.24")
    cycles = [Decimal(r["AvgSalesCycleMonths"]) for r in pipeline]
    assert Decimal("2.5") <= min(cycles) and max(cycles) <= Decimal("3.5")


def test_fx_rates_exist_for_usd_and_gbp_for_every_month_of_the_date_table(inp):
    fx = rows(seedlib.DERIVED_DIR, "FxRate")
    assert {r["Currency"] for r in fx} == {"GBP", "USD"}, "EUR is 1 by definition and has no row"
    bounds = {"USD": (Decimal("1.00"), Decimal("1.16")), "GBP": (Decimal("0.75"), Decimal("0.95"))}
    for currency, (low, high) in bounds.items():
        mine = [r for r in fx if r["Currency"] == currency]
        assert sorted(int(r["DateKey"]) for r in mine) == inp["month_ends"], currency
        assert all(low < Decimal(r["RateToEur"]) < high for r in mine), currency


def test_adding_gbp_did_not_change_the_usd_rates():
    """The USD series is a fixed stream: its values are the ones committed with milestone 1.2."""
    usd = {r["DateKey"]: r["RateToEur"] for r in rows(seedlib.DERIVED_DIR, "FxRate") if r["Currency"] == "USD"}
    assert usd["20241031"] == "1.071127" and usd["20250131"] == "1.082067"


# ---------------------------------------------------------------- open deals (pipeline driver)
def test_open_deals_are_open_named_and_fictional(inp):
    deals = rows(seedlib.DERIVED_DIR, "PipelineDeal")
    assert deals, "there must be named open deals"
    names = [d["DealName"] for d in deals]
    assert len(names) == len(set(names))
    last_actual_month = inp["actual_months"][-1]
    horizon_end = seedlib.month_end_key(*seedlib.add_months(*derive.month_of(inp["as_of_key"]), derive.CYCLE_MONTHS))
    for d in deals:
        assert int(d["ExpectedCloseDateKey"]) > inp["as_of_key"]
        assert int(d["ExpectedCloseDateKey"]) <= horizon_end
        assert int(d["CreatedDateKey"]) <= last_actual_month
        assert d["Stage"] in derive.STAGES
        assert Decimal(0) < Decimal(d["Probability"]) < Decimal(1) and Decimal(d["ARR"]) > 0


def test_open_deals_weighted_arr_is_close_to_the_base_forecast(inp):
    base = defaultdict(Decimal)
    for r in rows(seedlib.LEGACY_DIR, "RecurringRevenue"):
        if int(r["ScenarioKey"]) == inp["base"]:
            base[(int(r["DateKey"]), int(r["RegionKey"]))] += Decimal(r["NewBusinessARR"])
    weighted = defaultdict(Decimal)
    for d in rows(seedlib.DERIVED_DIR, "PipelineDeal"):
        weighted[(int(d["ExpectedCloseDateKey"]), int(d["RegionKey"]))] += Decimal(d["Probability"]) * Decimal(d["ARR"])
    close_months = sorted({month for month, _ in weighted})
    assert len(close_months) == derive.CYCLE_MONTHS
    for key, value in weighted.items():  # every region and month with deals
        assert abs(value / base[key] - 1) <= Decimal("0.08"), key
    for month in close_months:  # every month, all regions together
        target = sum(v for (m, _), v in base.items() if m == month)
        got = sum(v for (m, _), v in weighted.items() if m == month)
        assert abs(got / target - 1) <= Decimal("0.08"), month
    all_target = sum(v for (m, _), v in base.items() if m in close_months)
    assert abs(sum(weighted.values()) / all_target - 1) <= Decimal("0.06")
