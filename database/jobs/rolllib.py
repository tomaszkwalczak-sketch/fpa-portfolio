"""The calculations of the roll-forward job. Pure Python: no database, no pyodbc, so the unit tests run in CI.

Everything here works on small in-memory objects (``Month``: ARR bridge per cell, P&L amounts per account and cell,
headcount per department, one cash-flow row) and returns new ones; ``rollforward.py`` reads them from SQL Server and writes
them back. All money is ``Decimal``, rounded to cents (ARR to whole euros, as in the original data), so every identity the
accounting checks test (ARR bridge, subscription = average ARR / 12, EBITDA, cash roll-forward) holds exactly by construction.

Random numbers come from ``derive_new_tables.stream`` (keyed by seed and name), so a rerun gives the same numbers and adding
a month never changes an earlier one. The assumptions are documented in docs/DATA_PLATFORM.md, milestone 1.4.
"""

from __future__ import annotations

import calendar
import datetime as dt
import statistics
import sys
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "seed"))
import derive_new_tables as derive  # noqa: E402  (random streams, money(), the 1.2 derivation constants)
import seedlib  # noqa: E402

D = Decimal
Cell = tuple[int, int, int]  # region, product, segment

# --- assumptions (the legacy generator's cash rules, see sample_engine.py) and the size of the deviations
TAX_RATE = D("0.10")  # cash tax on positive EBITDA
INTEREST_RATE = D("0.024")  # a year, on opening cash
WC_SHARE = D("0.15")  # working-capital build per EUR of net new ARR
COST_INFLATION = D("1.03")  # a year, for non-revenue-linked costs when a month is carried one year ahead
LINE_DEVIATION = D("0.04")  # a line's factor is 0.96 - 1.04 (typically 2-3%)
PAYROLL_DEVIATION = D("0.015")  # payroll mostly follows headcount, so its own deviation is smaller
CELL_JITTER = D("0.01")  # extra +-1% per cell
HEADCOUNT_STEPS = ((-1, 15), (0, 55), (1, 30))  # attrition, no change, a hire: weights in percent
BUDGET_COST_DEVIATION = D("0.01")  # budget costs are within 1% of Base before the revenue-linked scaling
BUDGET_STRETCH_RANGE = (300, 500)  # revenue stretch over Base in basis points: 3.00% - 5.00%
SUBSCRIPTION, USAGE, SERVICES, COMMISSION = "4010", "4020", "4030", "6020"
REVENUE_LINKED = ("5010", "5030", "6040")  # costs that follow total revenue


# ----------------------------------------------------------------------------- rounding and randomness
def money(value: Decimal) -> Decimal:
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)


def whole(value: Decimal) -> Decimal:
    return value.quantize(D("1"), rounding=ROUND_HALF_UP)


def draw(seed: int, low: Decimal, high: Decimal, *key) -> Decimal:
    """A number between low and high (4 decimals) that depends only on the seed and the key."""
    rng = derive.stream(seed, *key)
    return D(rng.randint(int(low * 10000), int(high * 10000))) / 10000


def line_factor(seed: int, month: int, line: str, limit: Decimal = LINE_DEVIATION) -> Decimal:
    return 1 + draw(seed, -limit, limit, "roll", "line", month, line)


def cell_factor(seed: int, month: int, line: str, cell: Cell) -> Decimal:
    return 1 + draw(seed, -CELL_JITTER, CELL_JITTER, "roll", "cell", month, line, *cell)


def headcount_step(seed: int, month: int, department: int) -> int:
    rng = derive.stream(seed, "roll", "hc", month, department)
    return rng.choices([s for s, _ in HEADCOUNT_STEPS], weights=[w for _, w in HEADCOUNT_STEPS])[0]


# ----------------------------------------------------------------------------- calendar
def month_end(year: int, month: int) -> dt.date:
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def last_closed_month(today: dt.date) -> dt.date:
    """The as-of rule: the last fully closed calendar month = the last month-end before today (today itself is not closed)."""
    return today.replace(day=1) - dt.timedelta(days=1)


def parse_month(text: str) -> dt.date:
    """'2026-10' -> 2026-10-31."""
    year, month = (int(part) for part in text.split("-"))
    return month_end(year, month)


def key_of(date: dt.date) -> int:
    return date.year * 10000 + date.month * 100 + date.day


def date_of(key: int) -> dt.date:
    return dt.date(key // 10000, key // 100 % 100, key % 100)


def shift_key(key: int, months: int) -> int:
    year, month = seedlib.add_months(key // 10000, key // 100 % 100, months)
    return seedlib.month_end_key(year, month)


def next_month_key(key: int) -> int:
    return shift_key(key, 1)


def months_between(after: dt.date, up_to: dt.date) -> list[dt.date]:
    """Month-ends after `after` up to and including `up_to`."""
    out, (year, month) = [], seedlib.add_months(after.year, after.month, 1)
    while month_end(year, month) <= up_to:
        out.append(month_end(year, month))
        year, month = seedlib.add_months(year, month, 1)
    return out


def fiscal_year(date: dt.date) -> int:
    """The fiscal year runs Oct - Sep and is named after the year it ends in: Oct-26 is FY27."""
    return date.year + 1 if date.month >= 10 else date.year


def enters_new_fiscal_year(date: dt.date) -> bool:
    return date.month == 10


def fiscal_year_month_keys(fy: int) -> list[int]:
    """The 12 month-end keys of a fiscal year: Oct of the year before .. Sep."""
    return [seedlib.month_end_key(*seedlib.add_months(fy - 1, 10, i)) for i in range(12)]


def date_rows(year: int, month: int) -> list[list]:
    """demo.Date rows for every day of one month, in the format of the seed file (PeriodType Forecast; the job sets Actual)."""
    last = calendar.monthrange(year, month)[1]
    quarter = (month - 1) // 3 + 1
    rows = []
    for day in range(1, last + 1):
        d = dt.date(year, month, day)
        rows.append([key_of(d), d, year, f"Q{quarter}", f"FY{year} Q{quarter}", year * 10 + quarter, month, d.strftime("%B"),
                     d.strftime("%b"), d.strftime("%b %Y"), year * 100 + month, day, 1 if day == last else 0, "Forecast"])
    return rows


# ----------------------------------------------------------------------------- the model objects
@dataclass
class Arr:
    open: Decimal
    new: Decimal
    exp: Decimal
    con: Decimal
    churn: Decimal
    close: Decimal
    open_c: int
    new_c: int
    churn_c: int
    close_c: int


@dataclass
class Cash:
    opening: Decimal
    ebitda: Decimal
    taxes: Decimal
    interest: Decimal
    wc: Decimal
    ocf: Decimal
    capex: Decimal
    fcf: Decimal
    closing: Decimal


@dataclass
class Month:
    date_key: int
    arr: dict[Cell, Arr]
    fin: dict[tuple[int, Cell], Decimal]  # (account key, cell) -> amount; zero amounts are not stored
    hc: dict[int, int]
    cash: Cash


@dataclass(frozen=True)
class Account:
    key: int
    code: str
    is_revenue: bool
    cost_type: str
    department: int


@dataclass
class Meta:
    accounts: dict[int, Account]

    def key_of_code(self, code: str) -> int:
        return next(a.key for a in self.accounts.values() if a.code == code)

    def codes(self, *codes: str) -> set[int]:
        return {a.key for a in self.accounts.values() if a.code in codes}

    def payroll_keys(self) -> set[int]:
        """Payroll accounts that follow headcount. Sales commissions (6020) are CostType Payroll too, but follow bookings."""
        return {a.key for a in self.accounts.values() if a.cost_type == "Payroll" and a.code != COMMISSION}

    def services_department(self) -> int:
        """Revenue accounts have no department; professional services revenue follows the Services Delivery headcount (5040)."""
        return self.accounts[self.key_of_code("5040")].department


def revenue_total(month: Month, meta: Meta) -> Decimal:
    return sum((v for (acc, _), v in month.fin.items() if meta.accounts[acc].is_revenue), D(0))


def cost_total(month: Month, meta: Meta) -> Decimal:
    return sum((v for (acc, _), v in month.fin.items() if not meta.accounts[acc].is_revenue), D(0))


def net_new_arr(month: Month) -> Decimal:
    return sum((a.close - a.open for a in month.arr.values()), D(0))


def cash_row(opening: Decimal, ebitda: Decimal, wc: Decimal, capex: Decimal) -> Cash:
    """The legacy cash rules: tax on positive EBITDA, interest on opening cash; every identity is exact in cents."""
    taxes = -money(max(ebitda, D(0)) * TAX_RATE)
    interest = money(opening * INTEREST_RATE / 12)
    ocf = ebitda + taxes + interest + wc
    fcf = ocf - capex
    return Cash(opening, ebitda, taxes, interest, wc, ocf, capex, fcf, opening + fcf)


def bookings(a: Arr) -> Decimal:
    return a.new + a.exp / 2 + 1  # the commission base of the legacy generator (+1 avoids dividing by zero)


# ----------------------------------------------------------------------------- the new actual month
def make_actual_month(seed: int, base: Month, previous: Month, meta: Meta) -> Month:
    """The new actual month: the system Base forecast of that month plus a seeded deviation, continuing from `previous`
    (the last actual month). Every line gets its own factor (0.96 - 1.04), every cell +-1% on top."""
    m = base.date_key
    new_flow = line_factor(seed, m, "arr.new")
    churn_flow = line_factor(seed, m, "arr.churn")
    arr: dict[Cell, Arr] = {}
    for cell, b in base.arr.items():
        p = previous.arr[cell]

        def flow(line: str, value: Decimal, cell=cell) -> Decimal:
            return whole(value * line_factor(seed, m, line) * cell_factor(seed, m, line, cell))

        new, exp, con, churn = flow("arr.new", b.new), flow("arr.exp", b.exp), flow("arr.con", b.con), flow("arr.churn", b.churn)
        new_c = max(0, int(whole(D(b.new_c) * new_flow)))
        churn_c = min(int(whole(D(b.churn_c) * churn_flow)), max(p.close_c + new_c - 1, 0))
        arr[cell] = Arr(p.close, new, exp, con, churn, p.close + new - con - churn + exp, p.close_c, new_c, churn_c,
                        p.close_c + new_c - churn_c)

    sub_key, usage_key, svc_key = (meta.key_of_code(c) for c in (SUBSCRIPTION, USAGE, SERVICES))
    fin: dict[tuple[int, Cell], Decimal] = {}
    for cell, a in arr.items():
        sub = money((a.open + a.close) / 2 / 12)
        base_sub = base.fin.get((sub_key, cell), D(0))
        ratio = sub / base_sub if base_sub > 0 else D(1)
        fin[(sub_key, cell)] = sub
        for key, scale in ((usage_key, ratio), (svc_key, D(1))):
            value = base.fin.get((key, cell))
            if value:
                line = meta.accounts[key].code
                fin[(key, cell)] = money(value * scale * line_factor(seed, m, line) * cell_factor(seed, m, line, cell))
    rev_actual = sum((v for (acc, _), v in fin.items()), D(0))
    rev_ratio = rev_actual / revenue_total(base, meta)

    hc = {d: max(1, n + headcount_step(seed, m, d)) for d, n in base.hc.items()}
    linked, payroll_keys = meta.codes(*REVENUE_LINKED), meta.payroll_keys()
    commission = meta.key_of_code(COMMISSION)
    for (acc, cell), value in base.fin.items():
        account = meta.accounts[acc]
        if account.is_revenue:
            continue
        limit = PAYROLL_DEVIATION if acc in payroll_keys else LINE_DEVIATION
        factor = line_factor(seed, m, account.code, limit) * cell_factor(seed, m, account.code, cell)
        if acc in linked:
            factor *= rev_ratio
        elif acc == commission:
            factor *= bookings(arr[cell]) / bookings(base.arr[cell])
        elif acc in payroll_keys:
            factor *= D(hc[account.department]) / D(base.hc[account.department])
        amount = money(value * factor)
        if amount:
            fin[(acc, cell)] = amount

    ebitda = rev_actual - cost_total(Month(m, arr, fin, hc, base.cash), meta)
    wc = base.cash.wc * (1 + draw(seed, D("-0.10"), D("0.10"), "roll", "wc", m)) + money(WC_SHARE * (net_new_arr(Month(m, arr, fin, hc, base.cash)) - net_new_arr(base)))
    capex = money(base.cash.capex * rev_ratio * (1 + draw(seed, D("-0.10"), D("0.10"), "roll", "capex", m)))
    return Month(m, arr, fin, hc, cash_row(previous.cash.closing, ebitda, money(wc), capex))


# ----------------------------------------------------------------------------- the forecast window
def rebase_window(case_m: Month, window: list[Month], anchor: Month, meta: Meta) -> list[Month]:
    """Re-base the months after the rolled one on the new actual month: ARR, customers and cash restart from the actual closing
    balances; flows (new, expansion, contraction, churn), services and non-linked costs stay. Subscription revenue follows the
    new ARR, usage keeps its share of subscription, revenue-linked costs follow revenue, payroll follows headcount, cash is
    recomputed. `case_m` is the case's own row of the rolled month, read before it was removed."""
    delta_hc = {d: anchor.hc[d] - case_m.hc[d] for d in case_m.hc}
    sub_key, usage_key = meta.key_of_code(SUBSCRIPTION), meta.key_of_code(USAGE)
    linked = meta.codes(*REVENUE_LINKED)
    payroll_keys = meta.payroll_keys()
    out, previous = [], anchor
    for old in window:
        arr: dict[Cell, Arr] = {}
        for cell, o in old.arr.items():
            p = previous.arr[cell]
            churn_c = min(o.churn_c, max(p.close_c + o.new_c - 1, 0))
            arr[cell] = Arr(p.close, o.new, o.exp, o.con, o.churn, p.close + o.new + o.exp - o.con - o.churn, p.close_c,
                            o.new_c, churn_c, p.close_c + o.new_c - churn_c)
        hc = {d: max(1, n + delta_hc[d]) for d, n in old.hc.items()}
        fin: dict[tuple[int, Cell], Decimal] = {}
        for (acc, cell) in old.fin:
            if acc == sub_key:
                a = arr[cell]
                fin[(acc, cell)] = money((a.open + a.close) / 2 / 12)
        for (acc, cell), value in old.fin.items():
            if acc == usage_key:
                old_sub = old.fin.get((sub_key, cell), D(0))
                fin[(acc, cell)] = money(value * fin[(sub_key, cell)] / old_sub) if old_sub > 0 else value
            elif meta.accounts[acc].is_revenue and acc != sub_key:
                fin[(acc, cell)] = value
        rev_ratio = revenue_total(Month(old.date_key, arr, fin, hc, old.cash), meta) / revenue_total(old, meta)
        for (acc, cell), value in old.fin.items():
            account = meta.accounts[acc]
            if account.is_revenue:
                continue
            if acc in linked:
                value = money(value * rev_ratio)
            elif acc in payroll_keys:
                value = money(value * D(hc[account.department]) / D(old.hc[account.department]))
            fin[(acc, cell)] = value
        month = Month(old.date_key, arr, fin, hc, old.cash)
        ebitda = revenue_total(month, meta) - cost_total(month, meta)
        wc = old.cash.wc + money(WC_SHARE * (net_new_arr(month) - net_new_arr(old)))
        month.cash = cash_row(previous.cash.closing, ebitda, wc, money(old.cash.capex * rev_ratio))
        out.append(month)
        previous = month
    return out


def extend_window(case_m: Month, last: Month, previous_actual: Month, meta: Meta) -> Month:
    """The new far-end month (the same calendar month one year after the rolled month) of one case: the case's row of the
    rolled month (`case_m`, taken BEFORE it is removed) scaled by the growth of the opening ARR (flows), of headcount (payroll
    and services) and by 3% a year (other costs). `last` is the case's last re-based month, `previous_actual` the actual month
    before the rolled one (for the headcount step of a year ago)."""
    key = shift_key(case_m.date_key, 12)
    sub_key, usage_key, svc_key = (meta.key_of_code(c) for c in (SUBSCRIPTION, USAGE, SERVICES))
    linked = meta.codes(*REVENUE_LINKED)
    payroll_keys = meta.payroll_keys()
    commission = meta.key_of_code(COMMISSION)
    arr: dict[Cell, Arr] = {}
    for cell, o in case_m.arr.items():
        p = last.arr[cell]
        ratio = p.close / o.open if o.open > 0 else D(1)
        new, exp, con, churn = (whole(v * ratio) for v in (o.new, o.exp, o.con, o.churn))
        new_c = int(whole(D(o.new_c) * ratio))
        churn_c = min(int(whole(D(o.churn_c) * ratio)), max(p.close_c + new_c - 1, 0))
        arr[cell] = Arr(p.close, new, exp, con, churn, p.close + new + exp - con - churn, p.close_c, new_c, churn_c,
                        p.close_c + new_c - churn_c)
    hc = {d: max(1, last.hc[d] + case_m.hc[d] - previous_actual.hc[d]) for d in case_m.hc}
    fin: dict[tuple[int, Cell], Decimal] = {}
    for cell, a in arr.items():
        fin[(sub_key, cell)] = money((a.open + a.close) / 2 / 12)
    for (acc, cell), value in case_m.fin.items():
        if acc == usage_key:
            old_sub = case_m.fin.get((sub_key, cell), D(0))
            fin[(acc, cell)] = money(fin[(sub_key, cell)] * value / old_sub) if old_sub > 0 else value
        elif acc == svc_key:
            dept = meta.services_department()
            fin[(acc, cell)] = money(value * D(hc[dept]) / D(case_m.hc[dept]))
    partial = Month(key, arr, fin, hc, case_m.cash)
    rev_ratio = revenue_total(partial, meta) / revenue_total(case_m, meta)
    for (acc, cell), value in case_m.fin.items():
        account = meta.accounts[acc]
        if account.is_revenue:
            continue
        if acc in linked:
            value = money(value * rev_ratio)
        elif acc == commission:
            value = money(value * bookings(arr[cell]) / bookings(case_m.arr[cell]))
        elif acc in payroll_keys:
            value = money(value * D(hc[account.department]) / D(case_m.hc[account.department]) * COST_INFLATION)
        else:
            value = money(value * COST_INFLATION)
        fin[(acc, cell)] = value
    month = Month(key, arr, fin, hc, case_m.cash)
    ebitda = revenue_total(month, meta) - cost_total(month, meta)
    wc = case_m.cash.wc + money(WC_SHARE * (net_new_arr(month) - net_new_arr(case_m)))
    month.cash = cash_row(last.cash.closing, ebitda, wc, money(case_m.cash.capex * rev_ratio))
    return month


# ----------------------------------------------------------------------------- the budget of a new fiscal year
def build_budget(seed: int, fy: int, base_rows: list[Month], last_budget: Month, meta: Meta, uplift: Decimal) -> list[Month]:
    """Budget for 12 months from the system Base: new-business and expansion ARR stretched by `uplift`, contraction and churn at
    the Base rates, costs within 1% of Base (revenue-linked costs follow revenue, commissions follow bookings, payroll follows
    the Base headcount). Continues the Budget ARR and cash chain from `last_budget`."""
    sub_key, usage_key = meta.key_of_code(SUBSCRIPTION), meta.key_of_code(USAGE)
    linked = meta.codes(*REVENUE_LINKED)
    commission = meta.key_of_code(COMMISSION)
    deviation = {code: draw(seed, -BUDGET_COST_DEVIATION, BUDGET_COST_DEVIATION, "budget", fy, code)
                 for code in {a.code for a in meta.accounts.values()}}
    out, previous = [], last_budget
    for b in base_rows:
        arr: dict[Cell, Arr] = {}
        for cell, o in b.arr.items():
            p = previous.arr[cell]
            ratio = p.close / o.open if o.open > 0 else D(1)
            new, exp = whole(o.new * uplift), whole(o.exp * uplift)
            con, churn = whole(o.con * ratio), whole(o.churn * ratio)
            new_c = int(whole(D(o.new_c) * uplift))
            churn_c = min(int(whole(D(o.churn_c) * ratio)), max(p.close_c + new_c - 1, 0))
            arr[cell] = Arr(p.close, new, exp, con, churn, p.close + new + exp - con - churn, p.close_c, new_c, churn_c,
                            p.close_c + new_c - churn_c)
        fin: dict[tuple[int, Cell], Decimal] = {}
        for cell, a in arr.items():
            fin[(sub_key, cell)] = money((a.open + a.close) / 2 / 12)
        for (acc, cell), value in b.fin.items():
            if acc == usage_key:
                old_sub = b.fin.get((sub_key, cell), D(0))
                fin[(acc, cell)] = money(fin[(sub_key, cell)] * value / old_sub) if old_sub > 0 else value
            elif meta.accounts[acc].is_revenue and acc != sub_key:
                fin[(acc, cell)] = value
        rev_ratio = revenue_total(Month(b.date_key, arr, fin, b.hc, b.cash), meta) / revenue_total(b, meta)
        for (acc, cell), value in b.fin.items():
            account = meta.accounts[acc]
            if account.is_revenue:
                continue
            factor = 1 + deviation[account.code]
            if acc in linked:
                factor *= rev_ratio
            elif acc == commission:
                factor *= bookings(arr[cell]) / bookings(b.arr[cell])
            fin[(acc, cell)] = money(value * factor)
        month = Month(b.date_key, arr, fin, dict(b.hc), b.cash)
        ebitda = revenue_total(month, meta) - cost_total(month, meta)
        wc = b.cash.wc + money(WC_SHARE * (net_new_arr(month) - net_new_arr(b)))
        month.cash = cash_row(previous.cash.closing, ebitda, wc, money(b.cash.capex * rev_ratio))
        out.append(month)
        previous = month
    return out


def stretch_target(seed: int, fy: int) -> Decimal:
    """The seeded revenue stretch of a budget over Base (3.00% - 5.00%)."""
    return D(derive.stream(seed, "budget", fy, "stretch").randint(*BUDGET_STRETCH_RANGE)) / 10000


def create_budget(seed: int, fy: int, base_rows: list[Month], last_budget: Month, meta: Meta) -> tuple[list[Month], Decimal, Decimal]:
    """Build the budget and tune the ARR uplift until the year's revenue is the seeded 3-5% above Base.
    Returns (months, target stretch, achieved stretch)."""
    target = stretch_target(seed, fy)
    base_revenue = sum((revenue_total(b, meta) for b in base_rows), D(0))
    low, high = D(0), D(8)
    best: tuple[Decimal, list[Month], Decimal] | None = None
    for _ in range(40):
        uplift = (low + high) / 2
        rows = build_budget(seed, fy, base_rows, last_budget, meta, uplift)
        stretch = sum((revenue_total(r, meta) for r in rows), D(0)) / base_revenue - 1
        if best is None or abs(stretch - target) < abs(best[2] - target):
            best = (uplift, rows, stretch)
        if abs(stretch - target) < D("0.0001"):
            break
        if stretch < target:
            low = uplift
        else:
            high = uplift
    assert best is not None
    if abs(best[2] - target) > D("0.002"):
        raise RuntimeError(f"cannot reach the budget revenue target {target:.2%} (got {best[2]:.2%})")
    return best[1], target, best[2]


# ----------------------------------------------------------------------------- derived history rows (1.2 rules, one month)
def capex_split(capex: Decimal, revenue: Decimal, hires: int, typical_rate: Decimal) -> list[tuple[str, Decimal]]:
    """Maintenance / New-hire equipment / Projects, with the 1.2 rules."""
    equipment = derive.HIRE_EQUIPMENT_EUR * max(0, hires)
    typical = money(typical_rate * revenue)
    if capex > derive.LUMPY_FACTOR * typical:
        maintenance = max(D(0), typical - equipment)
        projects = capex - maintenance - equipment
    else:
        maintenance, projects = capex - equipment, D(0)
    if maintenance < 0 or projects < 0:  # a month with few hires and low capex: put the remainder in maintenance
        maintenance, equipment, projects = capex, D(0), D(0)
    return [("Maintenance", maintenance), ("New-hire equipment", equipment), ("Projects", projects)]


def typical_capex_rate(capex_by_month: dict[int, Decimal], revenue_by_month: dict[int, Decimal]) -> Decimal:
    return statistics.median(capex_by_month[m] / revenue_by_month[m] for m in capex_by_month)


def working_capital_row(opening: dict, spend_1: Decimal, spend_2: Decimal, revenue: Decimal, subscription: Decimal,
                        new_arr: Decimal, opening_arr: Decimal, spend: Decimal, cf_change: Decimal) -> dict:
    """One month of demo.WorkingCapital with the 1.2 rules (upfront billing, 42/58 collection, 85/15 supplier payment,
    OtherWorkingCapital = 0: receivables absorb what the stated pattern cannot explain). `opening` holds the closing balances of
    the month before: ar, dr, ap."""
    u = derive.UPFRONT_SHARE
    billings = money(u * (new_arr + opening_arr / 12) + (1 - u) * subscription + (revenue - subscription))
    paid = money(derive.PAY_1M * spend_1 + derive.PAY_2M * spend_2)
    dr = opening["dr"] + billings - money(revenue)
    ap = opening["ap"] + spend - paid
    d_ar = (dr - opening["dr"]) + (ap - opening["ap"]) - cf_change
    ar = opening["ar"] + d_ar
    if ar < 0:
        raise RuntimeError("receivables would be negative")
    return {"Billings": billings, "CashCollected": billings - d_ar, "AccountsReceivable": ar, "DeferredRevenue": dr,
            "SupplierSpend": spend, "SupplierPayments": paid, "AccountsPayable": ap, "OtherWorkingCapital": D(0),
            "OpeningAccountsReceivable": opening["ar"], "OpeningDeferredRevenue": opening["dr"],
            "OpeningAccountsPayable": opening["ap"]}


def pipeline_rows(seed: int, month: int, regions: list[int], won: dict[int, Decimal], growth: Decimal) -> list[list]:
    """demo.Pipeline rows of one actual month (the 1.2 rules): WonARR = actual new business ARR of the region."""
    rows = []
    for region in sorted(regions):
        rng = derive.stream(seed, "pipeline", region, month)
        win_rate = derive.WIN_RATE * D(rng.randint(920, 1080)) / 1000
        cycle = D(30 + rng.randint(-3, 3)) / 10
        w = won.get(region, D(0))
        lost = money(w * (1 - win_rate) / win_rate) if w else D(0)
        created = money((w + lost) * growth ** derive.CYCLE_MONTHS)
        rows.append([month, region, created, w, lost, cycle])
    return rows


def deal_cohort(seed: int, as_of_key: int, ahead: int, regions: dict[int, str], targets: dict[int, dict[tuple[int, int], Decimal]],
                first_key: int, used_names: set[str], first_deal_key: int) -> list[list]:
    """Open deals expected to close `ahead` months after the as-of month (the 1.2 rules, one cohort). `targets` is, per region,
    the Base new-business ARR of the closing month by (product, segment)."""
    as_year, as_month = as_of_key // 10000, as_of_key // 100 % 100
    close_key = shift_key(as_of_key, ahead)
    rows = []
    for region in sorted(regions):
        cells = targets.get(region, {})
        target = sum(cells.values(), D(0))
        if target <= 0:
            continue
        rng = derive.stream(seed, "deals", region, close_key)
        count = max(1, min(8, round(target / 35000) + rng.randint(0, 1)))
        mix = derive.STAGE_MIX[min(ahead, 3)]
        deals = []
        for _ in range(count):
            stage = rng.choices([s for s, _ in mix], weights=[w for _, w in mix])[0]
            prob = derive.STAGES[stage] + D(rng.randint(-4, 4)) / 100
            cell = rng.choices(list(cells), weights=[float(v) for v in cells.values()])[0]
            deals.append({"stage": stage, "prob": prob, "size": D(rng.randint(50, 200)), "cell": cell,
                          "age": derive.STAGE_AGE_MONTHS[stage] + rng.randint(0, 1)})
        goal = target * D(rng.randint(950, 1050)) / 1000
        factor = goal / sum(d["prob"] * d["size"] for d in deals)
        for d in deals:
            arr = max(D(1000), (d["size"] * factor / 100).quantize(D("1"), rounding=ROUND_HALF_UP) * 100)
            created_y, created_m = seedlib.add_months(as_year, as_month, -d["age"])
            created_key = max(first_key, seedlib.month_end_key(created_y, created_m))
            name = ""
            for _ in range(80):
                name = (f"{rng.choice(derive.NAME_START)}{rng.choice(derive.NAME_END)} {rng.choice(derive.NAME_TRADE)} "
                        f"{rng.choice(derive.NAME_FORM[regions[region]])}")
                if name not in used_names:
                    break
            if name in used_names:
                raise RuntimeError("could not find a unique deal name")
            used_names.add(name)
            rows.append([0, name, region, d["cell"][0], d["cell"][1], created_key, close_key, d["stage"], d["prob"], arr])
    for offset, row in enumerate(rows):
        row[0] = first_deal_key + offset
    return rows

