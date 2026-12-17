"""Request and answer shapes of POST /calculate (FORECAST_STUDIO.md section 7). The frontend types are generated from these."""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from engine.drivers import Adjustment, Drivers


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


RESERVED_IDS = ("base", "up", "down", "budget", "published", "none")  # names the pages already use for a column or a compare


class CustomScenario(Strict):
    id: str = Field(min_length=1, max_length=10)
    name: str = Field(min_length=1, max_length=40)
    drivers: Drivers

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not re.fullmatch(r"[a-z][a-z0-9]{0,9}", v) or v in RESERVED_IDS:
            raise ValueError("a custom scenario id is lower-case letters and digits, and not base, up, down, budget or published")
        return v


MethodId = Literal["AutoETS", "Ensemble", "Theta", "AutoARIMA", "SeasonalNaive"]
SeriesKey = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}:[A-Za-z][A-Za-z &-]{0,39}$")]  # "<account code>:<region>"
Methods = dict[SeriesKey, MethodId]  # the baseline method a visitor chose per series; a series not listed uses the most accurate


class CalculateRequest(Strict):
    """The draft state. `drivers` null means the defaults derived from the database. `overrides` holds drivers a visitor has
    set for Upside or Downside; without them those scenarios are presets of the base drivers."""

    selected: str = Field(default="base", max_length=10)
    drivers: Drivers | None = None
    overrides: dict[Literal["up", "down"], Drivers] = Field(default_factory=dict)
    custom: list[CustomScenario] = Field(default_factory=list, max_length=5)
    adjustments: list[Adjustment] = Field(default_factory=list, max_length=50)
    methods: Methods = Field(default_factory=dict, max_length=100)


class PreviewRequest(CalculateRequest):
    """One adjustment before it is saved: `adjustments` is the list as it is, `replacing` the id of the one being edited."""

    candidate: Adjustment
    replacing: int | None = None


class PreviewOut(Strict):
    account: str
    before: list[float]  # the account in the selected scenario, 12 months, without this adjustment
    after: list[float]
    ebitdaEffect: float  # 12 months of EBITDA, selected scenario
    problem: str | None  # why it cannot be saved: a second "replace", or a line below zero in some scenario
    warnings: list[str]


class NegativeOut(Strict):
    scenario: str
    scenarioName: str
    account: str
    month: int


class KpisOut(Strict):
    revenue: float
    ebitda: float
    ebitdaMargin: float
    arrEnd: float
    lowestCash: float
    lowestCashMonth: int
    cashEnd: float
    fcf: float
    fcfPctOfEbitda: float | None
    grossMargin: float
    headcountEnd: float


class CovenantOut(Strict):
    testDate: str
    month: int
    ltmEbitda: float
    minLtmEbitda: float | None
    ltmOk: bool
    minCash: float
    minLiquidity: float
    liquidityOk: bool
    netLeverage: float | None
    maxNetLeverage: float
    leverageOk: bool
    ok: bool


class SeriesOut(Strict):
    revenue: list[float]
    ebitda: list[float]
    arr: list[float]
    cash: list[float]


class ScenarioOut(Strict):
    id: str
    name: str
    kpis: KpisOut
    series: SeriesOut
    covenants: list[CovenantOut]
    flags: list[str]


class WorstCaseOut(Strict):
    testDate: str
    lowestLtmHeadroom: float | None  # smallest (LTM EBITDA minus its minimum) across scenarios; negative is a breach
    lowestLtmScenario: str
    lowestCash: float
    lowestCashScenario: str


class DeptOut(Strict):
    name: str
    close: list[float]
    hires: list[float]
    leavers: list[float]
    costPerHead: list[float]
    payroll: list[float]


class AdjustmentEffect(Strict):
    id: int
    amount: float


class DetailOut(Strict):
    """Full results of the selected scenario."""

    pl: dict[str, list[float]]  # account code -> 12 months, after adjustments
    plBeforeAdjustments: dict[str, list[float]]
    arrBridge: dict[str, list[float]]
    arrBridgeByRegion: list[dict[str, list[float]]]
    subscriptionByProduct: list[list[float]]
    departments: list[DeptOut]
    headcountTotal: list[float]
    cash: dict[str, list[float]]
    cashSuppliersByFunction: dict[str, list[float]]
    capex: dict[str, list[float]]
    fx: dict[str, list[float]]
    adjustmentCells: dict[str, list[AdjustmentEffect]]  # "<account>|<month index>" -> what touched that cell


class AttentionOut(Strict):
    id: str
    severity: Literal["red", "amber", "info"]
    text: str
    target: dict[str, str | int]  # page, and where it applies scenario, row, month, region, tab


class CalculateResponse(Strict):
    engineVersion: str
    asOf: str
    months: list[str]  # the 12 forecast month-ends
    selected: str
    scenarios: list[ScenarioOut]
    worstCase: list[WorstCaseOut]
    detail: DetailOut
    attention: list[AttentionOut]
    drivers: Drivers  # what the selected scenario was calculated with (the draft's own, a preset, or the defaults)
    reference: KpisOut  # the selected scenario with the default drivers and the same adjustments ("vs default drivers")
    presetText: str | None = None  # how Upside and Downside are made from Base; None for the other scenarios
    # The selected scenario's P&L with EUR/USD held at the last actual rate in every month: the FX tab shows the difference.
    plConstantCurrency: dict[str, list[float]]
    negatives: list[NegativeOut] = Field(default_factory=list)  # lines that adjustments leave below zero, in any scenario


# ----------------------------------------------------------------------------- GET /context (milestone 4.1b)


class AccountOut(Strict):
    code: str
    name: str
    kind: Literal["rev", "pay", "np"]
    function: str | None


class DepartmentOut(Strict):
    name: str
    headcountNow: float  # month-end headcount of the as-of month
    payrollAccount: str  # the account that holds this department's salaries


class OpenDealOut(Strict):
    """A named open deal of demo.PipelineDeal. Read-only: the pipeline method uses it until the sales cycle has passed."""

    name: str
    region: int
    product: int
    stage: str
    arr: float
    probPct: float
    month: int  # the expected close month, 0..11 in the forecast window


class CostRefOut(Strict):
    """What the last 12 actual months say about a cost account under one method: the value and its monthly pattern."""

    val: float
    seas: list[float]


class DimsOut(Strict):
    regions: list[str]
    products: list[str]
    accounts: list[AccountOut]
    departments: list[DepartmentOut]


class MetricSeries(Strict):
    """The four Home metrics, ready made. None where the source has no month."""

    revenue: list[float | None]
    ebitda: list[float | None]
    arr: list[float | None]
    cash: list[float | None]


class ActualOut(Strict):
    pl: dict[str, list[float]]  # account code -> the 12 actual months
    subscriptionByProduct: list[list[float]]
    headcount: list[float]
    series: MetricSeries


class FyLeadOut(Strict):
    """The actual months before the 12-month window, back to the start of the previous fiscal year (the Home table needs them to show
    that whole year). Empty lists when the window already starts there (as of Sep). Same shape as `ActualOut`."""

    months: list[str]
    pl: dict[str, list[float]]
    headcount: list[float]
    series: MetricSeries


class BudgetOut(Strict):
    name: str
    pl: dict[str, list[float | None]]  # 24 months: the 12 actual months, then the 12 forecast months
    headcount: list[float | None]
    series: MetricSeries  # 24 months


class PublishedKpis(Strict):
    revenue: float
    ebitda: float
    arrEnd: float
    cashEnd: float


class PublishedOut(Strict):
    name: str
    asOf: str
    publishedAt: str | None
    aligned: bool  # the version forecasts exactly the 12 months of this window
    pl: dict[str, list[float | None]]  # 12 forecast months
    headcount: list[float | None]
    series: MetricSeries  # 12 forecast months
    kpis: PublishedKpis | None  # None when the version does not cover the whole window
    viewable: bool = True  # its inputs can be shown read-only (false for a version made by the earlier sample engine)
    viewableFrom: str | None = None  # when not viewable: the name of the first official forecast that will be ("FC Jan-27")


class ContextOut(Strict):
    engineVersion: str
    asOf: str
    months: list[str]  # the 12 forecast month-ends
    histMonths: list[str]  # the 12 actual month-ends
    draftName: str  # "FC <Mon-YY of the first forecast month>": the stored name of the draft (the same as the last published version's)
    draftLabel: str  # what the pages call the draft: "Your draft"
    dims: DimsOut
    actual: ActualOut
    fyLead: FyLeadOut | None  # None when the database lacks a month the previous fiscal year needs
    budget: BudgetOut
    lastPublished: PublishedOut | None
    refreshTimes: list[str]  # Power BI refresh times (CET), for the Home footer
    openDeals: list[OpenDealOut]  # the Drivers page, pipeline method
    costHistory: dict[str, dict[Literal["pctRev", "perHead", "fixed"], CostRefOut]]  # non-payroll account -> method -> last 12 months
    fxActualRate: float  # EUR/USD of the as-of month, USD per 1 EUR: the constant-currency rate
    fxBudgetRate: float | None  # the rate the Budget assumes (plan.Setting), for comparison only; None when not set


# ----------------------------------------------------------------------------- the draft (autosave)


class AckIn(Strict):
    noteId: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=400)
    comment: str = Field(min_length=1, max_length=400)

    @field_validator("comment")
    @classmethod
    def _comment(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("an acknowledgement needs a comment")
        return v.strip()


class UiState(Strict):
    """What the page remembers between visits: the scenario shown, the steps opened, the banner and the tour."""

    selected: str = Field(default="base", max_length=10)
    stepsDone: list[str] = Field(default_factory=list, max_length=8)
    bannerDismissed: bool = False
    # The name of the saved draft this one was opened from (4.9): it is offered again when the visitor saves.
    fromSaved: str | None = Field(default=None, max_length=30)
    # Month-ends that became actuals since the draft was saved: the "your draft moved" notice, until the visitor closes it.
    moved: list[date] = Field(default_factory=list, max_length=24)

    @field_validator("stepsDone")
    @classmethod
    def _steps(cls, v: list[str]) -> list[str]:
        if any(not re.fullmatch(r"[a-z]{1,12}", x) for x in v):
            raise ValueError("a step is a page name")
        return list(dict.fromkeys(v))


class AlignRecord(Strict):
    """Legacy: the "Align drivers" button was removed in 4.10e2, but an old draft may still carry a record and still loads. It once
    kept what was needed to undo an alignment. `previous` is what the draft stored for that scenario before."""

    factor: float = Field(ge=0, le=1000)
    previous: Drivers | None = None
    replaced: Drivers | None = None  # the drivers the first alignment started from; Undo takes only the new business back from them
    appliedAt: str = Field(max_length=30)


class BaselineChoices(Strict):
    """What the draft stores in its `_baseline` row."""

    methods: Methods = Field(default_factory=dict, max_length=100)
    align: dict[str, AlignRecord] = Field(default_factory=dict, max_length=8)


class DraftState(Strict):
    """The draft: the drivers and adjustments /calculate needs (the scenario shown is `ui.selected`), plus the acknowledgements."""

    asOf: date | None = None  # the as-of month the month positions below count from (None: today's)

    drivers: Drivers | None = None
    overrides: dict[Literal["up", "down"], Drivers] = Field(default_factory=dict)
    custom: list[CustomScenario] = Field(default_factory=list, max_length=5)
    adjustments: list[Adjustment] = Field(default_factory=list, max_length=50)
    acknowledgements: list[AckIn] = Field(default_factory=list, max_length=60)
    ui: UiState = Field(default_factory=UiState)
    methods: Methods = Field(default_factory=dict, max_length=100)
    align: dict[Annotated[str, StringConstraints(max_length=10)], AlignRecord] = Field(default_factory=dict, max_length=8)


WorkflowStatus = Literal["Draft", "Submitted", "Approved", "Published"]


class DraftOut(DraftState):
    exists: bool  # False: nothing has been saved yet, this is the starting point
    versionName: str
    updatedAt: str | None
    versionId: int | None = None  # the row the publish routes act on
    status: WorkflowStatus = "Draft"
    publishedName: str | None = None  # set once published: the draft is then read-only
    hasPublished: bool = False  # the visitor has a published version to start again with


class DraftSaved(Strict):
    versionName: str
    updatedAt: str
    status: WorkflowStatus = "Draft"


class NewDraftRequest(Strict):
    source: Literal["defaults", "official", "mine", "saved"] = "defaults"
    savedId: int | None = Field(default=None, ge=1)  # the saved draft to open, with source "saved"


class SavedDraftOut(Strict):
    id: int
    name: str
    savedAt: str


class SavedDraftsOut(Strict):
    """The visitor's saved drafts (4.9). `available` is False until the database has migration V021: nothing then works with
    saved drafts and the pages behave as before."""

    available: bool
    limit: int
    drafts: list[SavedDraftOut]
    unsaved: bool  # the draft being worked on has changes that exist nowhere else: ask before replacing it
    fromSaved: str | None


class SaveDraftRequest(Strict):
    name: str = Field(max_length=200)  # the text filter says what is wrong with a long one
    replace: bool = False  # the visitor agreed to replace the saved draft of that name


# ----------------------------------------------------------------------------- publishing (milestone 4.7)


class CheckOut(Strict):
    id: str
    status: Literal["pass", "warning", "fail"]
    text: str
    target: dict[str, str | int] | None = None  # where "Review" goes
    noteId: str | None = None  # set when a comment settles the row
    comment: str | None = None
    blocks: bool  # True: the forecast cannot be submitted or published yet


class PublishedOutcome(Strict):
    """The visitor's published version, with the totals read back from the views Power BI reads."""

    name: str
    case: str
    comment: str | None
    publishedBy: str | None
    publishedAt: str | None
    visible: bool  # False: no longer shown (older than 30 days, or beyond the newest 20)
    outdated: bool  # the actual months have moved on since
    revenue: float | None
    ebitda: float | None
    closingArr: float | None
    closingCash: float | None
    fcf: float | None  # before interest, as the app shows free cash flow
    fcfWithInterest: float | None  # as Power BI shows it


class PublishOut(Strict):
    versionId: int | None
    status: WorkflowStatus
    submittedAt: str | None
    approvedAt: str | None
    publishedAt: str | None
    scenario: str  # the scenario the checks are for and a publish would store
    scenarioName: str
    checks: list[CheckOut]
    ready: bool  # no check blocks
    defaultName: str
    nameSuffix: str  # added to the name, so no two visitors' versions are called the same
    nameMax: int
    publishesLeft: int
    publishesPerDay: int
    published: PublishedOutcome | None
    reportUrl: str


class WorkflowRequest(Strict):
    scenario: str = Field(default="base", max_length=10)


class TotalsIn(Strict):
    """The four figures the page shows for the scenario. The server recalculates them and refuses a difference above EUR 1."""

    revenue: float
    ebitda: float
    closingArr: float
    closingCash: float


class PublishRequest(WorkflowRequest):
    name: str = Field(max_length=60)
    comment: str = Field(default="", max_length=400)
    nickname: str = Field(default="", max_length=60)
    totals: TotalsIn


# ----------------------------------------------------------------------------- POST /pl (milestone 4.1b)


class PlRequest(CalculateRequest):
    view: Literal["fn", "type"] = "fn"  # costs by function, or by cost type (payroll and non-payroll)
    compare: str = Field(default="budget", max_length=10)  # budget, published, none, or a scenario id
    # a published version shown read-only (4.11c): its stored figures are shown as published, and the name is for the words
    version: str | None = Field(default=None, pattern="^(official|mine|[0-9]{1,9})$")
    versionName: str | None = Field(default=None, max_length=80)


class PlRowOut(Strict):
    id: str
    label: str
    level: int
    parent: str | None
    bold: bool
    kind: Literal["amount", "ratio"]
    isCost: bool
    account: str | None
    ratio: list[str] | None  # [numerator row id, denominator row id] for a ratio row
    actual: list[float]  # the actual months shown (12; in the fiscal-year view those of the fiscal year)
    forecast: list[float]  # the forecast months shown (12; in the fiscal-year view those of the fiscal year)
    compare: list[float | None] | None  # per forecast month shown; None where the compared version has no month
    compareActual: list[float | None] | None = None  # the fiscal-year view: the Budget of each actual month shown
    hasStatistics: bool = False  # the row is one the baseline forecasts (revenue, a non-payroll account, total revenue)


class StatRangeOut(Strict):
    method: str  # what the page calls the method behind the numbers
    forecast: float
    lo: float  # the 80% range
    hi: float


class PlCellOut(Strict):
    madeOf: str  # the formula with the real inputs, written by code
    sameMonthLastYear: float
    lastActual: float
    statistical: StatRangeOut | None = (
        None  # the statistical forecast of the cell's account (revenue and non-payroll costs), None until the baseline has run  # noqa: E501
    )


class CommentaryOut(Strict):
    """The text under the P&L, written by code (section 6.2). The AI writes it only when asked (POST /ai/commentary)."""

    basis: str  # what is compared with what, over which months
    lines: list[str]


class PlOut(Strict):
    scenario: str
    scenarioName: str
    compareName: str | None
    compareMonths: list[int]  # the forecast months the comparison covers (the variance uses only these)
    mode: Literal["fy", "next12"] = "next12"  # one fiscal year against the Budget, or the next 12 forecast months (4.11c)
    periodLine: str = ""  # "Fiscal year FY27: 2 actual + 10 forecast months vs Budget FY27"
    totalLabel: str = "Forecast 12m"  # "Outlook FY27" in the fiscal-year view
    notice: str | None = None  # why the view is not the one asked for
    storedName: str | None = None  # a published version's name when the table holds the figures stored at publication (4.11c)
    view: Literal["fn", "type"]
    actualMonths: list[str]
    months: list[str]
    rows: list[PlRowOut]
    cells: dict[str, PlCellOut]  # "<account or rev>|<forecast month index>"
    adjustmentCells: dict[str, list[AdjustmentEffect]]
    anomalyMonths: list[int]  # forecast months whose revenue is outside the statistical band (from the latest baseline run, 4.2a)
    commentary: CommentaryOut | None = None  # null: nothing to compare with, or no difference


# ----------------------------------------------------------------------------- GET /baseline and POST /baseline/compare (4.2b, 4.10e2)


class BaselineSeriesItem(Strict):
    key: str
    account: str
    accountName: str
    region: str
    label: str
    best: MethodId  # the most accurate method of the 6-month test
    fallbacks: list[str]  # one sentence per method that could not be fitted on this series


class BaselineMethodOut(Strict):
    method: MethodId
    name: str
    description: str
    wape: float | None
    bias: float | None
    mase: float | None
    biasText: str
    benchmarkText: str  # "20% smaller error", "114% larger error"
    fallbackText: str | None
    fallbackSeries: int  # on how many of all series this method needed a fallback
    best: bool
    summary: str  # the sentence under the chart when this method is selected
    backtest: list[float]
    forecast: list[float]
    low: list[float]
    high: list[float]


class BaselineSeriesOut(Strict):
    key: str
    label: str
    historyMonths: list[str]  # up to 24 actual month-ends
    history: list[float]
    testMonths: list[str]
    months: list[str]  # the 12 forecast month-ends
    historyLength: int  # months the job used
    shortHistory: bool
    lumpyNote: str | None
    methods: list[BaselineMethodOut]


class BaselineOut(Strict):
    available: bool
    message: str | None = None  # why there is nothing to show
    runAt: str | None = None
    seriesCount: int = 0
    series: list[BaselineSeriesItem] = Field(default_factory=list)
    selected: BaselineSeriesOut | None = None


class CompareRequest(CalculateRequest):
    """The draft, and the baseline series to hold against the drivers (`selected` is the scenario)."""

    series: str = Field(max_length=60)


class LeverOut(Strict):
    """The one driver that would have to change for the two views to agree."""

    label: str  # "Churn in EMEA"
    now: float  # the field's value now, and the value at which the two views agree
    needed: float | None
    nowText: str  # "5.1% a year"
    neededText: str | None  # None when no value the field accepts closes the gap
    changePct: float | None  # how far the value moves, relative to what it is now
    sentence: str
    target: dict[str, str | int]  # where Drivers shows the field


class CompareOut(Strict):
    """One baseline series against the drivers behind it, for the selected scenario. Nothing here is saved."""

    series: str
    label: str
    scenario: str
    scenarioName: str
    statistics: float  # 12 months, the chosen method
    low: float  # the sum of the monthly 80% ranges: deliberately wide
    high: float
    drivers: float  # 12 months, what the drivers give (before adjustments)
    gapPct: float
    verdict: Literal["agree", "plausible", "high", "low"]
    headline: str
    detail: str
    biasText: str
    adjustmentsNote: str | None
    lever: LeverOut | None  # None when the two views agree


# ----------------------------------------------------------------------------- POST /scenarios (milestone 4.5)


class ScenariosRequest(CalculateRequest):
    """The draft plus the two sides of the EBITDA bridge: a scenario id, "budget" or "published"."""

    fromId: str = Field(default="base", max_length=10)
    toId: str = Field(default="down", max_length=10)


class ScenarioCardOut(Strict):
    id: str
    name: str
    follows: bool  # Upside or Downside still made from Base with the preset multipliers
    ownDrivers: bool  # Upside or Downside with drivers of its own ("Follow Base again" removes them)
    changes: list[str]  # what makes the scenario, in words
    revenue: float
    ebitda: float
    lowestCash: float
    lowestCashMonth: int


class CovenantStatusOut(Strict):
    """Pass or breach by the same tests as Home, and the test with the least room as a share of its limit."""

    status: Literal["pass", "breach", "none"]
    firstBreach: str | None  # the month of the first failed test (the one Needs attention names)
    tightestTest: str | None  # "Minimum EBITDA, Sep 27"
    tightestDetail: str | None  # "EUR 3.45M against a limit of EUR 3.35M: 3.0% to spare"


class CompareColumnOut(Strict):
    id: str
    name: str
    kind: Literal["scenario", "budget", "published"]
    months: list[int]  # the window months its numbers cover
    note: str | None  # said under the name when it covers fewer months than the view
    covenant: CovenantStatusOut


class CompareRowOut(Strict):
    id: str
    label: str
    level: int
    kind: Literal["head", "money", "pct", "count"]
    values: list[float | None]  # one per column
    notes: list[str | None]  # one per column: the month of a lowest point, or of a balance that is not the view's last month


class CompareViewOut(Strict):
    id: Literal["next12", "budgetMonths"]
    label: str
    note: str | None = None  # why a column the visitor may expect (the Budget) is not in this view
    columns: list[CompareColumnOut]
    rows: list[CompareRowOut]


class BridgeStepOut(Strict):
    id: str
    label: str
    amount: int  # whole euros; positive raises EBITDA


class BridgeOut(Strict):
    fromId: str
    toId: str
    fromName: str
    toName: str
    months: list[int]  # the window months both sides have
    monthsLabel: str
    fromValue: int | None  # None when there is nothing to compare (see `sentence`)
    toValue: int | None
    steps: list[BridgeStepOut]  # fromValue + the steps = toValue, to the euro
    sentence: str


class OptionOut(Strict):
    id: str
    name: str


class ScenariosOut(Strict):
    asOf: str
    months: list[str]
    adjustmentCount: int  # switched-on adjustments: they are in every scenario, not in the Budget or the published version
    cards: list[ScenarioCardOut]
    views: list[CompareViewOut]  # "next12"; "budgetMonths" (the Budget's fiscal year) too when the Budget stops before the window does
    options: list[OptionOut]  # what the bridge can go from and to
    bridge: BridgeOut


# ----------------------------------------------------------------------------- the Cash page (POST /cash, section 5.6)


class CashTagOut(Strict):
    """One derived assumption: read-only, written by the server from the settings the engine uses."""

    id: str
    text: str
    tip: str


class CashKpisOut(Strict):
    today: float  # the last actual month-end cash
    lowest: float
    lowestMonth: int
    end: float
    publishedName: str | None
    publishedEnd: float | None
    fcf: float  # before interest
    publishedFcf: float | None  # before interest
    ebitda: float
    conversion: float | None  # % of EBITDA; None when EBITDA is not positive
    headroom: float  # lowest month-end cash minus the minimum-liquidity limit (cash only, as the covenant test)
    headroomText: str  # written like the covenant table writes it
    headroomMonth: int
    headroomTested: bool  # the month falls in a quarter that has a covenant test


class CashRowOut(Strict):
    id: str
    label: str
    level: int
    kind: Literal["head", "money"]
    bold: bool
    values: list[float | None]  # 12 months; payments are negative
    total: float | None  # flows added up; for a balance its value at the start or the end of the 12 months


class CashWaterfallOut(Strict):
    fromValue: int  # opening cash, whole euros
    toValue: int  # closing cash, whole euros
    steps: list[BridgeStepOut]  # they add up exactly to toValue - fromValue


class CovenantCellOut(Strict):
    text: str
    note: str | None
    ok: bool | None  # None: not a test, only a figure


class CovenantRowOut(Strict):
    id: str
    label: str
    cells: list[CovenantCellOut]  # one per test date


class CovenantViewOut(Strict):
    id: str  # a scenario id or "worst"
    name: str
    rows: list[CovenantRowOut]


class CashOut(Strict):
    asOf: str
    months: list[str]
    scenario: str
    scenarioName: str
    adjustmentCount: int
    minLiquidity: float
    facility: float  # the revolving credit facility, undrawn
    kpis: CashKpisOut
    tags: list[CashTagOut]
    rows: list[CashRowOut]
    waterfall: CashWaterfallOut
    quarters: list[str]  # the test dates, "Dec 26"
    covenants: list[CovenantViewOut]  # every scenario, then the worst case


# ----------------------------------------------------------------------------- history and accuracy (section 5.8)


class VersionRowOut(Strict):
    """One published version, read from the rpt views. The totals are of the version's own months."""

    id: int
    name: str
    official: bool
    asOf: str
    months: str  # "Sep 26 – Aug 27"
    publishedAt: str | None
    case: str | None
    revenue: float | None
    ebitda: float | None
    closingArr: float | None
    closingCash: float | None


class VersionsOut(Strict):
    versions: list[VersionRowOut]


class VersionCompareOut(Strict):
    id: int
    name: str
    scenario: str
    scenarioName: str
    view: CompareViewOut | None  # columns: your forecast, then the version; None when they share no month
    difference: list[float | None]  # one per row of the view: your forecast minus the version


class AccuracyStepOut(Strict):
    id: Literal["naive", "statistical", "driversOnly", "final"]
    label: str
    wape: float  # per cent, one decimal
    change: float | None  # percentage points against the step before; negative is better


class AccuracyMetricOut(Strict):
    metric: str  # "Revenue", "EBITDA" or "ARR"
    steps: list[AccuracyStepOut]
    summary: str


class AccuracyOut(Strict):
    version: str | None  # None until an official version has three actual months
    months: str | None
    monthsScored: int
    sampleEngine: bool  # made by the earlier sample engine, not by this app's
    metrics: list[AccuracyMetricOut]



# ----------------------------------------------------------------------------- milestone 4.8: the AI scenario


class AiScenarioRequest(CalculateRequest):
    """The draft state and what the visitor wrote. The text goes to Claude; it is never stored or logged."""

    text: str = Field(min_length=1, max_length=500)
    clarification: str = Field(default="", max_length=200)  # the answer to the one question the AI asked about `text` (4.10g2)


class AiChangeOut(Strict):
    label: str  # the driver, written by code
    before: str  # its value in Base, as written
    after: str
    months: str | None
    reason: str | None  # written by the AI, shown only when it passed the checks
    read: str  # how the change was read ("Set to 20 hires in Mar 27 only"), written by code


class AiIgnoredOut(Strict):
    what: str
    why: str


class AiEffectOut(Strict):
    id: Literal["revenue", "ebitda", "arrEnd", "lowestCash", "cashEnd"]
    label: str
    base: float
    proposed: float


class AiTextOut(Strict):
    """The commentary or the bridge summary. `lines` is the AI's text when status is "ok", otherwise the text written by code."""

    status: Literal["ok", "off", "session_limit", "network_limit", "resting", "too_long", "refused", "rejected", "error"]
    message: str | None
    lines: list[str]


class AiAnswerOut(Strict):
    label: str  # the button
    says: str  # what the request says with this answer; sent back as `clarification`


class AiQuestionOut(Strict):
    """One question about an ambiguous request, with the answers to click. Nothing is proposed until it is answered."""

    text: str
    answers: list[AiAnswerOut]


class AiScenarioOut(Strict):
    status: Literal["ok", "off", "session_limit", "network_limit", "resting", "too_long", "refused", "rejected", "error"]
    message: str | None  # why there is no proposal
    id: str  # the scenario "Apply as new scenario" would add
    name: str
    changes: list[AiChangeOut] = Field(default_factory=list)
    ignored: list[AiIgnoredOut] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    effect: list[AiEffectOut] = Field(default_factory=list)  # next 12 months, Base against the proposal
    drivers: Drivers | None = None  # null: nothing could be applied
    question: AiQuestionOut | None = None  # set: the AI asks first and proposes nothing yet


# ----------------------------------------------------------------------------- read-only view of a published version (4.9b)


class ViewTotals(Strict):
    revenue: float
    ebitda: float
    closingArr: float
    closingCash: float


class StoredSeriesOut(Strict):
    """The monthly figures of a published version as stored (4.11d): what Home's chart and fiscal-year table draw while it is viewed."""

    revenue: list[float]
    ebitda: list[float]
    arr: list[float]
    cash: list[float]
    cogs: list[float]
    headcount: list[float]


class ViewOut(Strict):
    """What the pages need to show a published version read-only: its inputs (so every page recalculates it with today's engine) and
    whether the recalculated totals agree with the figures stored when it was published (within EUR 1)."""

    target: Literal["official", "mine"]
    name: str
    asOf: str
    publishedAt: str | None
    scenario: str  # the scenario it was published as
    scenarioName: str
    draft: DraftOut
    stored: ViewTotals | None  # read from the views Power BI reads
    storedSeries: StoredSeriesOut | None = None  # the same figures month by month, for Home's chart and fiscal-year table
    storedKpis: KpisOut | None = None  # the headline numbers as published (4.11c); None when the version has no figures for this window
    shown: ViewTotals | None  # the same four totals, calculated now
    matches: bool | None  # None: not comparable (made for earlier actual months, or nothing stored)
    note: str  # the sentence for the view bar
