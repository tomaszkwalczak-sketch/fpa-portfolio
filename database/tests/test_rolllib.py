"""Unit tests of the roll-forward calculations (jobs/rolllib.py). No database: they run in CI.

A small synthetic company (2 cells, 7 accounts, 3 departments) is enough to prove the identities the accounting checks rely on
(ARR bridge, subscription = average ARR / 12, EBITDA, cash roll-forward), the determinism of the seeded deviations, the as-of rule
and the fiscal-year logic.
"""

import datetime as dt
from decimal import Decimal

import pytest
import rolllib as rl
import seedlib

D = Decimal
CELLS = [(1, 1, 1), (2, 1, 1)]
SUB, USE, SVC, HOST, PAY_PS, COMM, OTHER = 1, 2, 3, 4, 5, 6, 7


def meta() -> rl.Meta:
    accounts = [
        rl.Account(SUB, "4010", True, "Revenue", 0), rl.Account(USE, "4020", True, "Revenue", 0),
        rl.Account(SVC, "4030", True, "Revenue", 0), rl.Account(HOST, "5010", False, "Non-Payroll", 5),
        rl.Account(PAY_PS, "5040", False, "Payroll", 4), rl.Account(COMM, "6020", False, "Payroll", 1),
        rl.Account(OTHER, "6240", False, "Non-Payroll", 7),
    ]
    return rl.Meta({a.key: a for a in accounts})


def month(key: int, opening: dict, open_cash: str = "1000000.00", scale: str = "1") -> rl.Month:
    """A synthetic month: ARR bridge per cell from the given opening ARR, P&L derived from it, cash by the legacy rules."""
    f = D(scale)
    arr, fin = {}, {}
    for cell, (open_arr, open_c) in opening.items():
        new, exp, con, churn = (D(v) * f for v in ("10000", "4000", "1500", "2500"))
        new, exp, con, churn = rl.whole(new), rl.whole(exp), rl.whole(con), rl.whole(churn)
        close = open_arr + new + exp - con - churn
        arr[cell] = rl.Arr(open_arr, new, exp, con, churn, close, open_c, 3, 1, open_c + 2)
        sub = rl.money((open_arr + close) / 2 / 12)
        fin[(SUB, cell)] = sub
        fin[(USE, cell)] = rl.money(sub * D("0.2"))
        fin[(SVC, cell)] = D("5000.00")
        fin[(HOST, cell)] = rl.money(sub * D("0.15"))
        fin[(PAY_PS, cell)] = D("9000.00")
        fin[(COMM, cell)] = rl.money((new + exp / 2) * D("0.1"))
        fin[(OTHER, cell)] = D("3000.00")
    m = rl.Month(key, arr, fin, {1: 10, 4: 6, 7: 4}, rl.cash_row(D(open_cash), D(0), D(0), D(0)))
    ebitda = rl.revenue_total(m, meta()) - rl.cost_total(m, meta())
    m.cash = rl.cash_row(D(open_cash), ebitda, rl.money(rl.net_new_arr(m) * D("0.15")), D("20000.00"))
    return m


def chain(months: int = 14):
    """Previous actual month, then Base months continuing from it."""
    opening = {c: (D("1200000"), 100) for c in CELLS}
    previous = month(20260930, opening)
    base = []
    prev = previous
    for i in range(months):
        key = seedlib.month_end_key(*seedlib.add_months(2026, 10, i))
        opening = {c: (a.close, a.close_c) for c, a in prev.arr.items()}
        m = month(key, opening, str(prev.cash.closing), scale=str(1 + i / 100))
        base.append(m)
        prev = m
    return previous, base


def check_identities(m: rl.Month, mt: rl.Meta) -> None:
    for a in m.arr.values():
        assert a.close == a.open + a.new + a.exp - a.con - a.churn
        assert a.close_c == a.open_c + a.new_c - a.churn_c >= 0
    subscription = sum(v for (acc, _), v in m.fin.items() if acc == SUB)
    implied = sum((a.open + a.close) / 2 / 12 for a in m.arr.values())
    assert abs(subscription - implied) <= D("0.01") * len(m.arr)
    c = m.cash
    assert c.ebitda == rl.revenue_total(m, mt) - rl.cost_total(m, mt)
    assert c.ocf == c.ebitda + c.taxes + c.interest + c.wc
    assert c.fcf == c.ocf - c.capex
    assert c.closing == c.opening + c.fcf


# ------------------------------------------------------------------------------------------ the as-of rule and the calendar
@pytest.mark.parametrize("today, expected", [
    (dt.date(2026, 12, 1), dt.date(2026, 11, 30)),   # as of 1 Dec 2026 the last closed month is November
    (dt.date(2026, 11, 30), dt.date(2026, 10, 31)),  # on the last day November is not closed yet
    (dt.date(2027, 1, 15), dt.date(2026, 12, 31)),
    (dt.date(2028, 3, 1), dt.date(2028, 2, 29)),     # leap year
])
def test_as_of_is_the_last_fully_closed_calendar_month(today, expected):
    assert rl.last_closed_month(today) == expected


def test_to_override_and_month_list():
    assert rl.parse_month("2026-10") == dt.date(2026, 10, 31)
    assert rl.parse_month("2028-02") == dt.date(2028, 2, 29)
    assert rl.months_between(dt.date(2026, 9, 30), dt.date(2026, 12, 31)) == [
        dt.date(2026, 10, 31), dt.date(2026, 11, 30), dt.date(2026, 12, 31)]
    assert rl.months_between(dt.date(2026, 10, 31), dt.date(2026, 10, 31)) == []  # nothing to roll: idempotent
    assert rl.months_between(dt.date(2026, 10, 31), dt.date(2026, 9, 30)) == []    # a target in the past rolls nothing


def test_fiscal_year_runs_october_to_september():
    assert rl.fiscal_year(dt.date(2026, 9, 30)) == 2026 and rl.fiscal_year(dt.date(2026, 10, 31)) == 2027
    assert rl.enters_new_fiscal_year(dt.date(2026, 10, 31)) and not rl.enters_new_fiscal_year(dt.date(2026, 11, 30))
    keys = rl.fiscal_year_month_keys(2027)
    assert keys[0] == 20261031 and keys[-1] == 20270930 and len(keys) == 12


def test_date_rows_have_the_format_of_the_seed_date_table():
    """The Date rows the job adds are identical to the seed file for every month of the seed (apart from PeriodType)."""
    header, rows = seedlib.read_table(seedlib.LEGACY_DIR, "Date")
    by_key = {int(r[0]): r for r in rows}
    months = sorted({(k // 10000, k // 100 % 100) for k in by_key})
    for year, mon in months:
        for generated in rl.date_rows(year, mon):
            seed_row = by_key[generated[0]]
            assert [seedlib.to_text(v) for v in generated[:13]] == seed_row[:13], generated[0]


# ------------------------------------------------------------------------------------------ the seeded deviation
def test_deviations_are_deterministic_and_within_the_stated_size():
    first = [rl.line_factor(20261028, 20261031, "arr.new"), rl.cell_factor(20261028, 20261031, "arr.new", (1, 1, 1))]
    assert first == [rl.line_factor(20261028, 20261031, "arr.new"), rl.cell_factor(20261028, 20261031, "arr.new", (1, 1, 1))]
    factors = [rl.line_factor(20261028, 20261031 + i, f"line{i}") for i in range(300)]
    assert all(D("0.96") <= f <= D("1.04") for f in factors)
    assert min(factors) < D("0.97") and max(factors) > D("1.03"), "the factors really use the 4% range"
    assert rl.line_factor(1, 20261031, "x") != rl.line_factor(2, 20261031, "x"), "the seed matters"
    assert {rl.headcount_step(20261028, 20261031, d) for d in range(1, 300)} == {-1, 0, 1}, "headcount can fall, stay or grow"


def test_new_actual_month_is_base_plus_deviation_and_keeps_every_identity():
    previous, base = chain()
    mt = meta()
    actual = rl.make_actual_month(20261028, base[0], previous, mt)
    assert actual.date_key == base[0].date_key
    check_identities(actual, mt)
    for cell, a in actual.arr.items():
        assert a.open == previous.arr[cell].close and a.open_c == previous.arr[cell].close_c, "continues the last actual month"
        for field in ("new", "exp", "con", "churn"):
            expected, got = getattr(base[0].arr[cell], field), getattr(a, field)
            assert abs(got / expected - 1) <= D("0.0501"), field  # line factor 4% and cell jitter 1%
    assert actual.cash.opening == previous.cash.closing
    assert {d: actual.hc[d] - base[0].hc[d] for d in actual.hc}.keys() == base[0].hc.keys()
    assert all(abs(actual.hc[d] - base[0].hc[d]) <= 1 for d in actual.hc)
    again = rl.make_actual_month(20261028, base[0], previous, mt)
    assert again == actual, "a rerun gives the same month"
    assert rl.make_actual_month(7, base[0], previous, mt) != actual, "another seed gives another month"


# ------------------------------------------------------------------------------------------ the forecast window
def test_rebase_restarts_the_window_from_the_new_actual_closing_balances():
    previous, base = chain()
    mt = meta()
    actual = rl.make_actual_month(20261028, base[0], previous, mt)
    window = rl.rebase_window(base[0], base[1:12], actual, mt)
    assert len(window) == 11
    prev = actual
    for m in window:
        check_identities(m, mt)
        for cell, a in m.arr.items():
            assert a.open == prev.arr[cell].close and a.open_c == prev.arr[cell].close_c
        assert m.cash.opening == prev.cash.closing
        prev = m
    # the flows stay as they were in the Base case
    assert all(window[0].arr[c].new == base[1].arr[c].new for c in CELLS)


def test_the_new_far_end_month_is_built_from_the_row_of_the_rolled_month():
    """Step 'append the far-end month': it comes from the case's row of the rolled month (read before it is removed)."""
    previous, base = chain()
    mt = meta()
    actual = rl.make_actual_month(20261028, base[0], previous, mt)
    window = rl.rebase_window(base[0], base[1:12], actual, mt)
    far = rl.extend_window(base[0], window[-1], previous, mt)
    assert far.date_key == 20271031, "the same calendar month one year after the rolled month"
    check_identities(far, mt)
    for cell in CELLS:
        ratio = window[-1].arr[cell].close / base[0].arr[cell].open
        assert far.arr[cell].new == rl.whole(base[0].arr[cell].new * ratio)
        assert far.arr[cell].open == window[-1].arr[cell].close
    assert far.cash.opening == window[-1].cash.closing
    # change the rolled month's row and the far-end month follows it: it really reads that row
    altered = rl.Month(base[0].date_key, {c: rl.Arr(**{**a.__dict__, "new": a.new * 2}) for c, a in base[0].arr.items()},
                       base[0].fin, base[0].hc, base[0].cash)
    far_altered = rl.extend_window(altered, window[-1], previous, mt)
    assert all(far_altered.arr[c].new == 2 * far.arr[c].new for c in CELLS)


# ------------------------------------------------------------------------------------------ the budget
def test_budget_is_three_to_five_percent_above_base_with_costs_close_to_base():
    previous, base = chain(12)
    mt = meta()
    budget_open = rl.make_actual_month(1, base[0], previous, mt)  # any month to continue from
    rows, target, achieved = rl.create_budget(20261028, 2027, base, budget_open, mt)
    assert D("0.03") <= target <= D("0.05") and abs(achieved - target) < D("0.002")
    base_rev = sum(rl.revenue_total(b, mt) for b in base)
    assert D("0.029") <= sum(rl.revenue_total(r, mt) for r in rows) / base_rev - 1 <= D("0.051")
    cost_ratio = sum(rl.cost_total(r, mt) for r in rows) / sum(rl.cost_total(b, mt) for b in base)
    # in this toy company most costs follow revenue, so the bound is wide; the real data must stay within 3% (DB-18)
    assert D("0.99") <= cost_ratio <= D("1.08")
    prev = budget_open
    for r in rows:
        check_identities(r, mt)
        assert r.cash.opening == prev.cash.closing
        assert all(r.arr[c].open == prev.arr[c].close for c in CELLS)
        prev = r
    assert rl.stretch_target(20261028, 2027) == target, "the target is seeded"


# ------------------------------------------------------------------------------------------ derived history
def test_capex_split_adds_up_and_is_never_negative():
    for capex, revenue, hires in ((D("48000.00"), D("2600000"), 3), (D("200000.00"), D("2600000"), 0), (D("1000.00"), D("2600000"), 9)):
        parts = rl.capex_split(capex, revenue, hires, D("0.018"))
        assert sum(a for _, a in parts) == capex and all(a >= 0 for _, a in parts)
        assert [n for n, _ in parts] == ["Maintenance", "New-hire equipment", "Projects"]


def test_working_capital_row_reproduces_the_cash_flow_change():
    opening = {"ar": D("3000000.00"), "dr": D("9000000.00"), "ap": D("700000.00")}
    row = rl.working_capital_row(opening, D("600000"), D("580000"), D("2700000"), D("2300000"), D("130000"), D("28000000"),
                                 D("640000"), D("31000.00"))
    change = ((row["DeferredRevenue"] - opening["dr"]) - (row["AccountsReceivable"] - opening["ar"])
              + (row["AccountsPayable"] - opening["ap"]))
    assert change == D("31000.00") and row["OtherWorkingCapital"] == 0 and row["AccountsReceivable"] >= 0


def test_the_new_months_fx_rates_do_not_change_earlier_ones():
    import derive_new_tables as derive

    seed = 20261028
    months = [int(r["DateKey"]) for r in seedlib.read_dicts(seedlib.LEGACY_DIR, "Date") if r["IsMonthEnd"] == "1"]
    base = derive.derive_fx({"seed": seed, "month_ends": months})
    longer = derive.derive_fx({"seed": seed, "month_ends": months + [20271031]})
    assert longer[: len(base)] == base and len(longer) > len(base)
