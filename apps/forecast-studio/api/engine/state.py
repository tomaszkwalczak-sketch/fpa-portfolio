"""Inputs that come from the database (history, settings) and the shapes of the results.

The engine never reads a database: the API builds a HistoryState and an EngineSettings from it (app/history.py) and
passes them in. Everything here is plain data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

N = 12


@dataclass(frozen=True)
class Account:
    code: str
    name: str
    kind: str  # "rev", "pay" (payroll, including commissions) or "np" (non-payroll)
    function: str | None  # "COGS", "S&M", "R&D", "G&A"; None for revenue


@dataclass(frozen=True)
class Department:
    key: str
    name: str
    function: str
    payroll_account: str  # the account that holds this department's salaries
    role: str | None = None  # "rd" (R&D heads drive R&D tools), "ps" (consultants drive services revenue)


@dataclass(frozen=True)
class Dimensions:
    regions: tuple[str, ...]
    products: tuple[str, ...]
    departments: tuple[Department, ...]
    accounts: tuple[Account, ...]
    functions: tuple[str, ...] = ("COGS", "S&M", "R&D", "G&A")
    na_region: int | None = None  # index of the region whose subscription revenue is billed partly in USD
    commission_account: str = "6020"
    hosting_account: str = "5010"  # hosting is partly paid in USD
    revenue_accounts: tuple[str, ...] = ("4010", "4020", "4030")  # subscription, usage, professional services

    def account(self, code: str) -> Account:
        for a in self.accounts:
            if a.code == code:
                return a
        raise KeyError(code)


@dataclass(frozen=True)
class OpenDeal:
    """A named open deal from demo.PipelineDeal. `month` is the index of the expected close month in the window."""

    name: str
    region: int
    product: int
    month: int
    arr: float
    prob: float  # 0..1
    stage: str = ""


@dataclass(frozen=True)
class HistoryState:
    as_of: date  # the last actual month-end (demo.SyntheticDataNotice.ActualsThrough)
    months: tuple[date, ...]  # the 12 forecast month-ends; months[0] is the month after as_of
    dims: Dimensions
    arr: list[list[float]]  # closing ARR in the as-of month, [region][product]
    hc: list[float]  # closing headcount in the as-of month, one per department
    cash: float  # closing cash in the as-of month
    deferred: float  # deferred revenue balance in the as-of month
    bills: dict[str, list[float]]  # billings of the last two actual months: "s" subscription, "u" usage, "p" services
    costs: dict[str, list[float]]  # non-payroll cost of the last two actual months per function
    ebitda_history: list[float]  # EBITDA of the last 12 actual months, oldest first
    fx_ref: float  # EUR/USD in the as-of month: the constant-currency reference
    open_deals: tuple[OpenDeal, ...] = ()

    @property
    def jan_index(self) -> int | None:
        for i, d in enumerate(self.months):
            if d.month == 1:
                return i
        return None


@dataclass(frozen=True)
class CovenantSettings:
    min_ltm_ebitda: dict[date, float]  # one threshold per test date (stepped schedule)
    flat_after: float | None
    min_liquidity: float
    max_net_leverage: float
    revolver: float = 0.0

    def min_ltm_for(self, test_date: date) -> float | None:
        """The threshold of one test date: its own row; after the last scheduled date the flat value; else the nearest earlier step."""
        if test_date in self.min_ltm_ebitda:
            return self.min_ltm_ebitda[test_date]
        if self.min_ltm_ebitda:
            last = max(self.min_ltm_ebitda)
            if test_date > last and self.flat_after is not None:
                return self.flat_after
            earlier = [d for d in self.min_ltm_ebitda if d < test_date]
            return self.min_ltm_ebitda[max(earlier)] if earlier else self.min_ltm_ebitda[min(self.min_ltm_ebitda)]
        return self.flat_after


@dataclass(frozen=True)
class EngineSettings:
    """Cash and covenant parameters. Derived from plan.Setting by the roll-forward job; never a user input (section 4.7)."""

    upf: float  # deferred revenue = upf x closing ARR x def_idx[m]
    def_idx: list[float]  # one value per window month
    collect: tuple[float, float]  # share of billings collected 1 and 2 months later
    pay: tuple[float, float]  # share of supplier spend paid 1 and 2 months later
    tax_pct: float  # fraction of positive EBITDA, for example 0.10
    interest_pct: float  # a year, as a fraction, for example 0.024
    covenants: CovenantSettings


# ----------------------------------------------------------------------------- results


@dataclass
class DeptResult:
    open: list[float]
    hires: list[float]
    leave: list[float]
    close: list[float]
    cph: list[float]
    pay: list[float]


@dataclass
class Operating:
    """What the drivers produce, before adjustments."""

    pl: dict[str, list[float]]
    bridge_by_region: list[dict[str, list[float]]]
    bridge: dict[str, list[float]]  # all regions
    sub_by_product: list[list[float]]
    dept: list[DeptResult]
    hc_total: list[float]  # closing headcount, all departments
    hc_avg: list[float]
    hires_total: list[float]
    capex: dict[str, list[float]]  # pct, hire, one, tot
    fx: dict[str, list[float]]  # rate, naUsd, naEur, revImp, hostImp
    flags: list[str] = field(default_factory=list)
    bridge_cells: list[list[dict[str, list[float]]]] = field(default_factory=list)  # [region][product], for the publish payload
    sub_cells: list[list[list[float]]] = field(default_factory=list)  # [region][product][month] subscription revenue


@dataclass
class CashResult:
    open: list[float]
    rc_s: list[float]
    rc_u: list[float]
    rc_p: list[float]
    rc: list[float]
    pay: list[float]
    sup: dict[str, list[float]]
    sup_t: list[float]
    tax: list[float]
    capex: list[float]
    interest: list[float]
    net: list[float]
    close: list[float]
    fcf: list[float]
