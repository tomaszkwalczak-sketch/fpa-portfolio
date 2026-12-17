#!/usr/bin/env python
"""
Number check for the Power BI report: every figure the click-through list (docs/CLICKTHROUGH.md) used to quote, plus every tile,
total and label changed in the milestone 2.4 review round, evaluated with DAX in the OPEN Power BI Desktop model and compared with
an independent SQL calculation on FinanceHub (the rpt views). The expected values are computed from SQL at run time, nothing is typed in.

Run with the database virtual environment (it has pyodbc):
    database\\.venv\\Scripts\\python powerbi\\tests\\verify_numbers.py --port <port> [--report powerbi/tests/verify_numbers_24.md]

Output: one table  page | value | DAX | SQL | OK   (markdown) and the list of failures on the console.
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
from decimal import Decimal

import pyodbc
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
load_dotenv(os.path.join(ROOT, "database", ".env"))

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, required=True)
ap.add_argument("--report", default=os.path.join(HERE, "verify_numbers_24.md"))
ap.add_argument("--define", action="store_true", help="define the review-round-3, 4 and 5 measures of scripts/model_changes_24.py as query measures (while they are not in the open model yet)")
args = ap.parse_args()

conn = pyodbc.connect(os.environ["FINANCEHUB_CONN"])
cur = conn.cursor()


def q(sql):
    return cur.execute(sql).fetchall()


# ------------------------------------------------------------------------------------------------ SQL data (rpt views only)
SCN = {r[1]: r[0] for r in q("SELECT ScenarioKey, Scenario FROM rpt.Scenario")}
SCN_INFO = {r[0]: r for r in q("SELECT ScenarioKey, Scenario, ScenarioType, ScenarioCase, AsOfDate, IsOfficial, PublishedAtUtc FROM rpt.Scenario")}
ACTUAL, BUDGET, BASE, UPSIDE, DOWNSIDE = 1, 2, 3, 4, 5
FIN = q("""SELECT f.DateKey, f.ScenarioKey, a.AccountGroup, a.CostType, a.Account, r.Region, p.Product, s.CustomerSegment, d.Department, f.Amount
           FROM rpt.Financials f JOIN rpt.Account a ON a.AccountKey = f.AccountKey JOIN rpt.Region r ON r.RegionKey = f.RegionKey
           JOIN rpt.Product p ON p.ProductKey = f.ProductKey JOIN rpt.CustomerSegment s ON s.SegmentKey = f.SegmentKey
           JOIN rpt.Department d ON d.DepartmentKey = f.DepartmentKey""")
FCOLS = ["dk", "scn", "group", "ctype", "account", "region", "product", "segment", "dept", "amt"]
FIN = [dict(zip(FCOLS, r)) for r in FIN]
RR = [dict(zip(["dk", "scn", "region", "product", "segment", "open", "nb", "exp", "con", "chu", "close", "ccount", "ncust", "chcust"], r)) for r in q(
    """SELECT x.DateKey, x.ScenarioKey, r.Region, p.Product, s.CustomerSegment, x.OpeningARR, x.NewBusinessARR, x.ExpansionARR, x.ContractionARR,
              x.ChurnedARR, x.ClosingARR, x.ClosingCustomers, x.NewCustomers, x.ChurnedCustomers
       FROM rpt.RecurringRevenue x JOIN rpt.Region r ON r.RegionKey = x.RegionKey JOIN rpt.Product p ON p.ProductKey = x.ProductKey
       JOIN rpt.CustomerSegment s ON s.SegmentKey = x.SegmentKey""")]
CASH = {(r[0], r[1]): r for r in q("SELECT DateKey, ScenarioKey, ClosingCash, FreeCashFlow, EBITDA, CashTaxes, InterestIncome, ChangeInWorkingCapital, CapitalExpenditure FROM rpt.CashFlow")}
HC = q("SELECT DateKey, ScenarioKey, SUM(Headcount) FROM rpt.Headcount GROUP BY DateKey, ScenarioKey")
HC = {(r[0], r[1]): r[2] for r in HC}
ACC = q("SELECT ScenarioKey, DateKey, Metric, NaiveValue, StatisticalValue, DriversOnlyValue, ForecastValue, ActualValue FROM rpt.ForecastAccuracy")
MONTHS = sorted(r[0] for r in q("SELECT DateKey FROM rpt.Date WHERE IsMonthEnd = 1"))
ASOF = int(q("SELECT CONVERT(char(8), ActualsThrough, 112) FROM demo.SyntheticDataNotice")[0][0])
ASOF_D = dt.datetime.strptime(str(ASOF), "%Y%m%d").date()


def mshift(dk, n):
    """month-end key n months after the month-end key dk"""
    d = dt.datetime.strptime(str(dk), "%Y%m%d").date()
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    nd = dt.date(y, m + 1, 1)
    nxt = dt.date(y + (m + 1) // 12, (m + 1) % 12 + 1, 1)
    return int((nxt - dt.timedelta(days=1)).strftime("%Y%m%d"))


def fy_bounds(dk):
    d = dt.datetime.strptime(str(dk), "%Y%m%d").date()
    fy = d.year + (1 if d.month >= 10 else 0)
    return int(f"{fy - 1}1001"), int(f"{fy}0930"), fy


FY0, FYE, FY = fy_bounds(ASOF)
PY0, PYE = int(f"{FY - 2}1001"), int(f"{FY - 1}0930")
LY = mshift(ASOF, -12)
NEXT = mshift(ASOF, 1)
D12F = mshift(ASOF, 12)                 # last month of the 12 forecast months
R12_0 = mshift(ASOF, -11)               # first month of the rolling 12 months ending at the as-of month
GROUPS = ["Cost of Goods Sold", "Sales & Marketing", "Research & Development", "General & Administrative"]


def fsum(scn, lo, hi, groups=None, **flt):
    t = Decimal(0)
    for r in FIN:
        if r["scn"] != scn or r["dk"] < lo or r["dk"] > hi:
            continue
        if groups is not None and r["group"] not in groups:
            continue
        if any(r[k] != v for k, v in flt.items()):
            continue
        t += r["amt"]
    return float(t)


def costs(scn, lo, hi, **flt):
    return fsum(scn, lo, hi, GROUPS, **flt)


def rev(scn, lo, hi, **flt):
    return fsum(scn, lo, hi, ["Revenue"], **flt)


def ebitda(scn, lo, hi, **flt):
    return rev(scn, lo, hi, **flt) - costs(scn, lo, hi, **flt)


def rr(col, scn, lo, hi, **flt):
    return float(sum(r[col] for r in RR if r["scn"] == scn and lo <= r["dk"] <= hi and all(r[k] == v for k, v in flt.items())))


def arr_at(scn, dk, **flt):
    return rr("close", scn, dk, dk, **flt)


def netmove(scn, lo, hi):
    return rr("nb", scn, lo, hi) + rr("exp", scn, lo, hi) - rr("con", scn, lo, hi) - rr("chu", scn, lo, hi)


def pct_label(v, suffix):
    return f"{'▲' if v >= 0 else '▼'} {abs(v) * 100:.1f}%{suffix}"


# ------------------------------------------------------------------------------------------------ checks
CHECKS = []        # dict(page, label, dax, kind, sql, tol)


# the report pages that carry the hidden page filter Period Type = Actual (the queries must apply it too)
ACTUAL_PAGES = {"Executive Overview", "P&L Analysis", "Revenue & SaaS", "Cost & Profitability"}
ROW_PREFIX = 'EVALUATE ROW("v", '


def chk(page, label, dax, sql, kind="num", tol=0.01):
    if page in ACTUAL_PAGES and dax.startswith(ROW_PREFIX):
        dax = ROW_PREFIX + "CALCULATE(" + dax[len(ROW_PREFIX):-1] + ", 'Date'[Period Type] = \"Actual\"))"
    CHECKS.append(dict(page=page, label=label, dax=dax, sql=sql, kind=kind, tol=tol, mode="scalar"))


def D(expr):
    return 'EVALUATE ROW("v", ' + expr + ")"


def rows_chk(page, label, dax, expected, tol=0.01, keys=1):
    """expected: list of tuples (key..., value...) compared row by row against the rows returned by the query (one report line per value)."""
    CHECKS.append(dict(page=page, label=label, dax=dax, sql=expected, kind="rows", tol=tol, mode="rows", keys=keys))


def src(k):
    return f"TREATAS({{{k}}}, 'Outlook Source'[Source Key])"


SRC_KEYS = {"FC Dec-26": SCN["FC Dec-26"], "FC Nov-26": SCN["FC Nov-26"], "FC Oct-26": SCN["FC Oct-26"], "System Base": BASE}

# ---- Executive Overview and P&L Analysis (default selection: year to date Oct-Nov, no slicer)
P = "Executive Overview"
r_a, r_b = rev(ACTUAL, FY0, ASOF), rev(BUDGET, FY0, ASOF)
e_a, e_b = ebitda(ACTUAL, FY0, ASOF), ebitda(BUDGET, FY0, ASOF)
chk(P, "Revenue YTD (tile)", D("[Revenue (ytd)]"), r_a)
chk(P, "Revenue vs budget label", D("[Revenue (ytd) vs budget label]"), pct_label(r_a / r_b - 1, " vs budget"), "text")
chk(P, "EBITDA YTD (tile)", D("[EBITDA (ytd)]"), e_a)
chk(P, "EBITDA vs budget label", D("[EBITDA (ytd) vs budget label]"), pct_label(e_a / e_b - 1, " vs budget"), "text")
chk(P, "EBITDA margin YTD (tile)", D("[EBITDA Margin (ytd) (%)]"), e_a / r_a, tol=1e-9)
dpp = (e_a / r_a - e_b / r_b) * 100
chk(P, "EBITDA margin vs budget label", D("[EBITDA Margin (ytd) vs budget label]"), f"{'▲' if dpp >= 0 else '▼'} {abs(dpp):.1f} pp vs budget", "text")
chk(P, "ARR closing (tile)", D("[ARR]"), arr_at(ACTUAL, ASOF))
chk(P, "ARR vs last year label", D("[ARR vs last year label]"), pct_label(arr_at(ACTUAL, ASOF) / arr_at(ACTUAL, LY) - 1, " vs last year"), "text")
chk(P, "Cash closing (tile)", D("[Cash Balance]"), CASH[(ASOF, ACTUAL)][2])
chk(P, "Cash vs budget label", D("[Cash Balance vs budget label]"), pct_label(float(CASH[(ASOF, ACTUAL)][2]) / float(CASH[(ASOF, BUDGET)][2]) - 1, " vs budget"), "text")
rev_py = rev(ACTUAL, PY0, mshift(ASOF, -12))
LINE = "'Profit and Loss Line'[Profit and Loss Line]"
chk(P, "Table: Revenue actual", D(f'CALCULATE([P&L YTD Actual], {LINE} = "Revenue")'), r_a)
chk(P, "Table: Revenue budget", D(f'CALCULATE([P&L YTD Budget], {LINE} = "Revenue")'), r_b)
chk(P, "Table: Revenue variance", D(f'CALCULATE([P&L YTD Variance], {LINE} = "Revenue")'), r_a - r_b)
chk(P, "Table: Revenue variance %", D(f'CALCULATE([P&L YTD Variance (%)], {LINE} = "Revenue")'), (r_a - r_b) / r_b, tol=1e-9)
chk(P, "Table: Revenue vs prior year %", D(f'CALCULATE([P&L YTD vs Prior Year (%)], {LINE} = "Revenue")'), r_a / rev_py - 1, tol=1e-9)
chk(P, "Table: EBITDA actual", D(f'CALCULATE([P&L YTD Actual], {LINE} = "EBITDA")'), e_a)
chk(P, "Table: EBITDA budget", D(f'CALCULATE([P&L YTD Budget], {LINE} = "EBITDA")'), e_b)
qlabel = f"FY{str(FY)[2:]} Q1 (2 of 3 months)"
chk(P, "Quarter axis label of the last quarter", D(f"CALCULATE(MAX('Date'[Fiscal Year Quarter Label]), 'Date'[Date] = DATE({ASOF // 10000}, {ASOF // 100 % 100}, {ASOF % 100}))"), qlabel, "text")
mon = lambda dk: dt.datetime.strptime(str(dk), "%Y%m%d").strftime("%b %Y")
mon3 = lambda dk: dt.datetime.strptime(str(dk), "%Y%m%d").strftime("%b")
chk(P, "Period caption", D("[Reporting Period]"),
    f"MTD {mon(ASOF)}  •  QTD {mon3(FY0)}–{mon(ASOF)}  •  YTD {mon3(FY0)}–{mon(ASOF)}  •  R12M {mon(R12_0)}–{mon(ASOF)}", "text")

P = "P&L Analysis"
cogs_a = fsum(ACTUAL, FY0, ASOF, ["Cost of Goods Sold"])
cogs_b = fsum(BUDGET, FY0, ASOF, ["Cost of Goods Sold"])
chk(P, "Gross margin % actual (P&L table)", D(f'CALCULATE([P&L Basis Actual], {LINE} = "Gross Margin %")'), (r_a - cogs_a) / r_a, tol=1e-9)
chk(P, "EBITDA margin % actual (P&L table)", D(f'CALCULATE([P&L Basis Actual], {LINE} = "EBITDA Margin %")'), e_a / r_a, tol=1e-9)
chk(P, "EBITDA margin % budget (P&L table)", D(f'CALCULATE([P&L Basis Budget], {LINE} = "EBITDA Margin %")'), e_b / r_b, tol=1e-9)
chk(P, "Revenue actual (P&L table, year to date)", D(f'CALCULATE([P&L Basis Actual], {LINE} = "Revenue")'), r_a)
chk(P, "EBITDA actual (P&L table, year to date)", D(f'CALCULATE([P&L Basis Actual], {LINE} = "EBITDA")'), e_a)
# cost breakdown follows the Period basis slicer (item 1)
BASISX = {"Month to date": (ASOF, ASOF), "Quarter to date": (FY0, ASOF), "Year to date": (FY0, ASOF), "Rolling 12 months": (R12_0, ASOF)}
for b_, (lo_, hi_) in BASISX.items():
    chk(P, f"Cost breakdown total, basis = {b_}", D(f"CALCULATE([Total Costs (basis)], TREATAS({{\"{b_}\"}}, 'Period Basis'[Period Basis]))"), costs(ACTUAL, lo_, hi_))
    chk(P, f"Cost breakdown R&D Payroll, basis = {b_}",
        D(f"CALCULATE([Total Costs (basis)], 'Account'[Account] = \"R&D Payroll\", TREATAS({{\"{b_}\"}}, 'Period Basis'[Period Basis]))"),
        costs(ACTUAL, lo_, hi_, account="R&D Payroll"))
chk(P, "Cost breakdown total, no basis chosen (= year to date)", D("[Total Costs (basis)]"), costs(ACTUAL, FY0, ASOF))
chk(P, "Cost breakdown subtitle, basis = Rolling 12 months",
    D("CALCULATE([Cost Basis Subtitle], TREATAS({\"Rolling 12 months\"}, 'Period Basis'[Period Basis]))"),
    "Rolling 12 months, EUR M • follows the Period basis slicer • right-click an account to drill through", "text")
chk(P, "Cost breakdown R&D Payroll, year to date (axis value)", D("CALCULATE([Total Costs (basis)], 'Account'[Account] = \"R&D Payroll\")"),
    costs(ACTUAL, FY0, ASOF, account="R&D Payroll"))

# ---- Revenue & SaaS
P = "Revenue & SaaS"
arr_n, arr_ly, arr_b = arr_at(ACTUAL, ASOF), arr_at(ACTUAL, LY), arr_at(BUDGET, ASOF)
chk(P, "ARR closing (tile)", D("[ARR]"), arr_n)
chk(P, "ARR vs last year label", D("[ARR vs last year label]"), pct_label(arr_n / arr_ly - 1, " vs last year"), "text")
chk(P, "MRR closing (tile)", D("[MRR]"), arr_n / 12)
chk(P, "MRR tile label (ARR vs budget)", D("[ARR vs budget label]"), pct_label(arr_n / arr_b - 1, " vs budget"), "text")
nn_a = netmove(ACTUAL, FY0, ASOF)
nn_b = netmove(BUDGET, FY0, ASOF)
chk(P, "Net new ARR YTD (tile)", D("[Net New ARR (ytd)]"), nn_a)
chk(P, "Net new ARR YTD vs budget label", D("[Net New ARR (ytd) vs budget label]"), pct_label(nn_a / nn_b - 1, " vs budget"), "text")
exp12, con12, chu12 = rr("exp", ACTUAL, R12_0, ASOF), rr("con", ACTUAL, R12_0, ASOF), rr("chu", ACTUAL, R12_0, ASOF)
nrr = (arr_ly + exp12 - con12 - chu12) / arr_ly
grr = (arr_ly - con12 - chu12) / arr_ly
chk(P, "Net revenue retention R12M (tile)", D("[Net Revenue Retention (%)]"), nrr, tol=1e-9)
chk(P, "Gross revenue retention R12M", D("[Gross Revenue Retention (%)]"), grr, tol=1e-9)
chk(P, "Retention tile label", D("[Retention label]"), f"GRR {grr * 100:.1f}% (rolling 12m)", "text")
sm12 = fsum(ACTUAL, R12_0, ASOF, ["Sales & Marketing"])
rev12, cogs12 = rev(ACTUAL, R12_0, ASOF), fsum(ACTUAL, R12_0, ASOF, ["Cost of Goods Sold"])
gm12 = (rev12 - cogs12) / rev12
nb12 = rr("nb", ACTUAL, R12_0, ASOF)
payback = sm12 / ((nb12 + exp12) * gm12) * 12
cust_now = rr("ccount", ACTUAL, ASOF, ASOF)
cust_ly = rr("ccount", ACTUAL, LY, LY)
newc12, chc12 = rr("ncust", ACTUAL, R12_0, ASOF), rr("chcust", ACTUAL, R12_0, ASOF)
cac = sm12 / newc12
ltv = (arr_n / cust_now * gm12) / (chc12 / cust_ly)
chk(P, "LTV : CAC (tile)", D("[LTV to CAC Ratio]"), ltv / cac, tol=1e-6)
chk(P, "CAC payback months", D("[CAC Payback (months)]"), payback, tol=1e-6)
chk(P, "Unit economics label", D("[Unit economics label]"), f"CAC payback {payback:.1f} months", "text")
first_dk = min(r["dk"] for r in RR if r["scn"] == ACTUAL)
chk(P, "ARR bridge: opening ARR (all months)", D("[Opening ARR]"), rr("open", ACTUAL, first_dk, first_dk))
chk(P, "ARR bridge: new business (all months)", D("[New Business ARR]"), rr("nb", ACTUAL, first_dk, ASOF))
chk(P, "ARR bridge: expansion (all months)", D("[Expansion ARR]"), rr("exp", ACTUAL, first_dk, ASOF))
chk(P, "ARR bridge: contraction (all months)", D("[Contraction ARR]"), rr("con", ACTUAL, first_dk, ASOF))
chk(P, "ARR bridge: churn (all months)", D("[Churned ARR]"), rr("chu", ACTUAL, first_dk, ASOF))
chk(P, "ARR bridge: check (must be 0)", D("[ARR Bridge Check]"), 0.0)
for reg in ["EMEA", "North America", "APAC", "LATAM"]:
    chk(P, f"Revenue by region YTD: {reg}", D(f"CALCULATE([Revenue (ytd)], 'Region'[Region] = \"{reg}\")"), rev(ACTUAL, FY0, ASOF, region=reg))
    chk(P, f"Revenue by region budget YTD: {reg}", D(f"CALCULATE([Revenue (ytd budget)], 'Region'[Region] = \"{reg}\")"), rev(BUDGET, FY0, ASOF, region=reg))
segs = ["Enterprise", "Mid-Market", "SMB"]
tot_seg = sum(rev(ACTUAL, FY0, ASOF, segment=sg) for sg in segs)
for sg in segs:
    chk(P, f"Donut: revenue YTD of {sg}", D(f"CALCULATE([Revenue (ytd) by segment], 'Segment Mix'[Segment] = \"{sg}\")"), rev(ACTUAL, FY0, ASOF, segment=sg))
    chk(P, f"Donut: share of {sg}", D(f"DIVIDE(CALCULATE([Revenue (ytd) by segment], 'Segment Mix'[Segment] = \"{sg}\"), SUMX('Segment Mix', [Revenue (ytd) by segment]))"),
        rev(ACTUAL, FY0, ASOF, segment=sg) / tot_seg, tol=1e-9)
# donut keeps all segments when one is chosen in the slicer and only the colour changes
for chosen in segs:
    for sg in segs:
        chk(P, f"Donut with {chosen} chosen: value of {sg} (all segments stay)",
            D(f"CALCULATE([Revenue (ytd) by segment], 'Segment Mix'[Segment] = \"{sg}\", TREATAS({{\"{chosen}\"}}, 'Customer Segment'[Customer Segment]))"), rev(ACTUAL, FY0, ASOF, segment=sg))
        own = {"Enterprise": "#1E4E8C", "Mid-Market": "#12A6A6", "SMB": "#8D9AB0"}[sg]
        pale = {"Enterprise": "#C9D6EA", "Mid-Market": "#C3E8E8", "SMB": "#E3E7EE"}[sg]
        chk(P, f"Donut with {chosen} chosen: colour of {sg}",
            D(f"CALCULATE([Segment Slice Color], 'Segment Mix'[Segment] = \"{sg}\", TREATAS({{\"{chosen}\"}}, 'Customer Segment'[Customer Segment]))"),
            own if sg == chosen else pale, "text")
chk(P, "Donut with nothing chosen: colour of SMB", D("CALCULATE([Segment Slice Color], 'Segment Mix'[Segment] = \"SMB\")"), "#8D9AB0", "text")


# trend charts: 12 months ending at the chosen month (item 4)
def trend_expected(anchor):
    idx = [m for m in MONTHS if m <= ASOF]
    pos = idx.index(anchor)
    win = [m for m in idx[max(0, pos - 11):pos + 1] if m >= first_dk]        # months before the first data month have no values and no bars
    out = []
    for m in win:
        a, b_ = arr_at(ACTUAL, m), arr_at(BUDGET, m)
        ly = mshift(m, -12)
        row = [m // 100, a, b_, None, None]
        if ly >= first_dk:
            s_ = arr_at(ACTUAL, ly)
            lo_ = mshift(m, -11)
            e_, c_, h_ = rr("exp", ACTUAL, lo_, m), rr("con", ACTUAL, lo_, m), rr("chu", ACTUAL, lo_, m)
            row[3], row[4] = (s_ + e_ - c_ - h_) / s_, (s_ - c_ - h_) / s_
        out.append(tuple(row))
    return out


for anchor_sort in (ASOF // 100, mshift(ASOF, -5) // 100, 202503):
    anchor = [m for m in MONTHS if m // 100 == anchor_sort][0]
    qry = (f"EVALUATE SELECTCOLUMNS(FILTER(SUMMARIZECOLUMNS('Trend Month'[Month Sort], KEEPFILTERS(TREATAS({{{anchor_sort}}}, 'Date'[Year Month Sort])), "
           f"TREATAS({{\"Actual\"}}, 'Date'[Period Type]), "
           f"\"a\", [ARR (trend)], \"b\", [ARR (budget) (trend)], \"n\", [Net Revenue Retention (trend)], \"g\", [Gross Revenue Retention (trend)]), "
           f"NOT ISBLANK([a])), \"m\", 'Trend Month'[Month Sort], \"a\", [a], \"b\", [b], \"n\", [n], \"g\", [g]) ORDER BY [m]")
    rows_chk(P, f"Trend charts with {mon(anchor)} chosen (month | ARR | budget | NRR | GRR)", qry, trend_expected(anchor), keys=1, tol=1e-6)
chk(P, "Trend window with no month chosen: number of months", D("COUNTROWS(FILTER(VALUES('Trend Month'[Month Sort]), CALCULATE([Trend In Window]) = 1))"),
    float(len([m for m in MONTHS if m <= ASOF])), tol=0)
chk(P, "Trend window with FY chosen (FY27): number of months",
    D(f"COUNTROWS(FILTER(VALUES('Trend Month'[Month Sort]), CALCULATE([Trend In Window], TREATAS({{\"FY{str(FY)[2:]}\"}}, 'Date'[Fiscal Year])) = 1))"),
    float(len([m for m in MONTHS if FY0 <= m <= ASOF])), tol=0)
first_nrr_dk = mshift(first_dk, 12)
chk(P, "Retention subtitle with March 2025 chosen (history too short)",
    D("CALCULATE([Retention Chart Subtitle], TREATAS({202503}, 'Date'[Year Month Sort]))"),
    f"No retention for Mar 2025: it needs 12 months of history, the first month with data is {mon(first_nrr_dk)}", "text")
chk(P, "ARR trend subtitle with Mar 2025 chosen (data starts inside the window)", D("CALCULATE([ARR Trend Subtitle], TREATAS({202503}, 'Date'[Year Month Sort]))"),
    f"Closing ARR, EUR M • hover for MRR • 12 months ending Mar 2025 (data starts {mon(first_dk)})", "text")
chk(P, "Retention subtitle, no month chosen", D("[Retention Chart Subtitle]"), f"Rolling 12 months • dashed line = 100% • first month with data: {mon(first_nrr_dk)}", "text")
chk(P, "ARR trend subtitle with Nov chosen", D(f"CALCULATE([ARR Trend Subtitle], TREATAS({{{ASOF // 100}}}, 'Date'[Year Month Sort]))"),
    f"Closing ARR, EUR M • hover for MRR • 12 months ending {mon(ASOF)}", "text")

# ---- Cost & Profitability
P = "Cost & Profitability"
c_a, c_b = costs(ACTUAL, FY0, ASOF), costs(BUDGET, FY0, ASOF)
pay = sum(r["amt"] for r in FIN if r["scn"] == ACTUAL and FY0 <= r["dk"] <= ASOF and r["ctype"] == "Payroll")
chk(P, "Total costs YTD (tile)", D("[Total Costs (ytd)]"), c_a)
chk(P, "Total costs vs budget label", D("[Total Costs (ytd) vs budget label]"), pct_label(c_a / c_b - 1, " vs budget"), "text")
chk(P, "Payroll YTD (tile)", D("[Payroll Expense (ytd)]"), float(pay))
chk(P, "Payroll share label", D("[Payroll Expense (ytd) share label]"), f"{float(pay) / c_a * 100:.1f}% of total costs", "text")
gmb = (r_b - cogs_b) / r_b
chk(P, "Gross margin YTD (tile)", D("[Gross Margin (ytd) (%)]"), (r_a - cogs_a) / r_a, tol=1e-9)
dg = ((r_a - cogs_a) / r_a - gmb) * 100
chk(P, "Gross margin vs budget label", D("[Gross Margin (ytd) vs budget label]"), f"{'▲' if dg >= 0 else '▼'} {abs(dg):.1f} pp vs budget", "text")
chk(P, "Headcount closing (tile)", D("[Headcount]"), float(HC[(ASOF, ACTUAL)]))
dh = int(HC[(ASOF, ACTUAL)]) - int(HC[(ASOF, BUDGET)])
chk(P, "Headcount vs budget label", D("[Headcount vs budget label]"), f"{'▲' if dh >= 0 else '▼'} {abs(dh)} vs budget", "text")

# ---- Forecast & Scenarios
P = "Forecast & Scenarios"
rev_f, eb_f = rev(BASE, NEXT, D12F), ebitda(BASE, NEXT, D12F)
rev_l12, eb_l12 = rev(ACTUAL, R12_0, ASOF), ebitda(ACTUAL, R12_0, ASOF)
chk(P, "Revenue next 12 months (tile, Base)", D("[Revenue (forecast horizon)]"), rev_f)
chk(P, "Revenue next 12 months label", D("[Revenue (forecast horizon) vs actual label]"), pct_label(rev_f / rev_l12 - 1, " vs last 12 months"), "text")
chk(P, "EBITDA next 12 months (tile, Base)", D("[EBITDA (forecast horizon)]"), eb_f)
chk(P, "EBITDA next 12 months label", D("[EBITDA (forecast horizon) vs actual label]"), pct_label(eb_f / eb_l12 - 1, " vs last 12 months"), "text")
chk(P, "ARR at the end of the horizon (tile)", D("[ARR at forecast horizon]"), arr_at(BASE, D12F))
chk(P, "ARR horizon label", D("[ARR at forecast horizon vs today label]"), pct_label(arr_at(BASE, D12F) / arr_n - 1, f" vs {mon(ASOF)}"), "text")
chk(P, "Cash at the end of the horizon (tile)", D("[Cash Balance at forecast horizon]"), CASH[(D12F, BASE)][2])
chk(P, "Cash horizon label", D("[Cash Balance at forecast horizon vs today label]"),
    pct_label(float(CASH[(D12F, BASE)][2]) / float(CASH[(ASOF, ACTUAL)][2]) - 1, f" vs {mon(ASOF)}"), "text")
chk(P, "Page subtitle", D("[Forecast Horizon Label]"),
    f"Twelve-month outlook ({mon(NEXT)} - {mon(D12F)}) in three cases, with revenue and cost sensitivity", "text")
chk(P, "ARR tile title", D("[ARR Tile Label]"), f"ARR · {mon(D12F).upper()}", "text")
for case, key in (("Base", BASE), ("Upside", UPSIDE), ("Downside", DOWNSIDE)):
    f = f"'Scenario'[Scenario Case] = \"{case}\", 'Scenario'[Scenario Type] = \"Forecast\""
    chk(P, f"Scenario comparison {case}: revenue", D(f"CALCULATE([Revenue (forecast horizon)], {f})"), rev(key, NEXT, D12F))
    chk(P, f"Scenario comparison {case}: EBITDA", D(f"CALCULATE([EBITDA (forecast horizon)], {f})"), ebitda(key, NEXT, D12F))
    chk(P, f"Scenario comparison {case}: EBITDA %", D(f"CALCULATE([EBITDA Margin (forecast horizon) (%)], {f})"), ebitda(key, NEXT, D12F) / rev(key, NEXT, D12F), tol=1e-9)
# window of the two line charts (item 6): 12 actual months + 12 forecast months
win = [m for m in MONTHS if mshift(ASOF, -11) <= m <= mshift(ASOF, 12)]
chk(P, "Line charts: months in the window", D("COUNTROWS(FILTER(VALUES('Date'[Year Month Sort]), CALCULATE([Chart Window 24M]) = 1))"), float(len(win)), tol=0)
chk(P, "Line charts: first month", D("MINX(FILTER(VALUES('Date'[Year Month Sort]), CALCULATE([Chart Window 24M]) = 1), 'Date'[Year Month Sort])"), float(win[0] // 100), tol=0)
chk(P, "Line charts: last month", D("MAXX(FILTER(VALUES('Date'[Year Month Sort]), CALCULATE([Chart Window 24M]) = 1), 'Date'[Year Month Sort])"), float(win[-1] // 100), tol=0)
chk(P, "Line charts subtitle", D("[Forecast Chart Subtitle]"),
    f"EUR M per month • last 12 actual months (to {mon(ASOF)}) and the 12 forecast months (from {mon(NEXT)})", "text")
for m_ in (ASOF, NEXT, D12F):
    sk = m_ // 100
    ctx = f"'Date'[Year Month Sort] = {sk}"
    if m_ <= ASOF:
        chk(P, f"Revenue (actual) {mon(m_)}", D(f"CALCULATE([Revenue], {ctx})"), rev(ACTUAL, m_, m_))
    else:
        chk(P, f"Revenue (base) {mon(m_)}", D(f"CALCULATE([Revenue (base)], {ctx})"), rev(BASE, m_, m_))
        chk(P, f"Revenue (upside) {mon(m_)}", D(f"CALCULATE([Revenue (upside)], {ctx})"), rev(UPSIDE, m_, m_))
        chk(P, f"Revenue (downside) {mon(m_)}", D(f"CALCULATE([Revenue (downside)], {ctx})"), rev(DOWNSIDE, m_, m_))
        chk(P, f"Cash balance (base) {mon(m_)}", D(f"CALCULATE([Cash Balance (base)], {ctx})"), CASH[(m_, BASE)][2])
        chk(P, f"Cash balance (upside) {mon(m_)}", D(f"CALCULATE([Cash Balance (upside)], {ctx})"), CASH[(m_, UPSIDE)][2])
        chk(P, f"Cash balance (downside) {mon(m_)}", D(f"CALCULATE([Cash Balance (downside)], {ctx})"), CASH[(m_, DOWNSIDE)][2])
chk(P, f"Cash balance (actual) {mon(ASOF)}", D(f"CALCULATE([Cash Balance], 'Date'[Year Month Sort] = {ASOF // 100})"), CASH[(ASOF, ACTUAL)][2])
chk(P, f"Cash balance (budget) {mon(D12F)}", D(f"CALCULATE([Cash Balance (budget)], 'Date'[Year Month Sort] = {D12F // 100})"), CASH[(D12F, BUDGET)][2] if (D12F, BUDGET) in CASH else None)
# rolling 12 months chart (item 5)
for m_ in (ASOF, D12F):
    lo_ = mshift(m_, -11)
    if m_ <= ASOF:
        r_, e_ = rev(ACTUAL, lo_, m_), ebitda(ACTUAL, lo_, m_)
    else:
        r_ = rev(ACTUAL, lo_, ASOF) + rev(BASE, NEXT, m_)
        e_ = ebitda(ACTUAL, lo_, ASOF) + ebitda(BASE, NEXT, m_)
    ctx = f"'Date'[Year Month Sort] = {m_ // 100}"
    chk(P, f"Revenue R12M at {mon(m_)} (columns)", D(f"CALCULATE([Revenue (outlook r12m)], {ctx})"), r_)
    chk(P, f"EBITDA R12M at {mon(m_)} (line)", D(f"CALCULATE([EBITDA (outlook r12m)], {ctx})"), e_)
    chk(P, f"EBITDA margin R12M at {mon(m_)} (line label)", D(f"CALCULATE([EBITDA Margin (outlook r12m) (%)], {ctx})"), e_ / r_, tol=1e-9)
chk(P, "Rolling 12-month chart subtitle", D("[R12M Chart Subtitle]"),
    f"Columns = revenue R12M (left axis, EUR M) • line = EBITDA R12M (right axis, own scale), labelled with its margin % (EBITDA R12M ÷ revenue R12M) • {mon(NEXT)} onward = forecast", "text")

# ---- Forecast Versions
P = "Forecast Versions"
VERS = sorted([k for k, v in SCN_INFO.items() if v[2] == "Version"], key=lambda k: SCN_INFO[k][4])
newest = VERS[-1]
chk(P, "Versions published (tile)", D("[Versions Published]"), float(len(VERS)), tol=0)
chk(P, "Latest version (tile)", D("[Latest Version]"), "★ " + SCN_INFO[newest][1], "text")
pub = SCN_INFO[newest][6]
for k in VERS:
    nm = SCN_INFO[k][1]
    lab = ("★ " if SCN_INFO[k][5] else "") + nm
    sel = f"'Version List'[Version Label] = \"{lab}\""
    vr = rev(k, 0, 99999999)
    ve = ebitda(k, 0, 99999999)
    chk(P, f"Published versions table: {nm} revenue 12m", D(f"CALCULATE([Row Revenue (12m)], {sel})"), vr)
    chk(P, f"Published versions table: {nm} EBITDA 12m", D(f"CALCULATE([Row EBITDA (12m)], {sel})"), ve)
    chk(P, f"Published versions table: {nm} EBITDA margin", D(f"CALCULATE([Row EBITDA Margin (%)], {sel})"), ve / vr, tol=1e-9)
    last_dk = max(r["dk"] for r in FIN if r["scn"] == k)
    chk(P, f"Published versions table: {nm} ARR at end", D(f"CALCULATE([Row ARR at End], {sel})"), arr_at(k, last_dk))
    chk(P, f"Published versions table: {nm} cash at end", D(f"CALCULATE([Row Cash at End], {sel})"), CASH[(last_dk, k)][2])
chk(P, "Newest version: published at (UTC)", D("[Latest Version Published]"),
    f"published {pub.strftime('%Y-%m-%d %H:%M')} UTC · visible after refresh", "text")
# accuracy metric selector really switches the metric (item 7): all versions x metrics x measures
for k in VERS:
    nm = SCN_INFO[k][1]
    for metric in ("Revenue", "EBITDA", "ARR"):
        rows_ = [r for r in ACC if r[0] == k and r[2] == metric]
        if not rows_:
            continue
        den = float(sum(abs(r[7]) for r in rows_))
        ctx = f"'Scenario'[Scenario] = \"{nm}\", 'Forecast Accuracy'[Metric] = \"{metric}\""
        n_w = float(sum(abs(r[3] - r[7]) for r in rows_)) / den
        s_w = float(sum(abs(r[4] - r[7]) for r in rows_)) / den
        p_w = float(sum(abs(r[6] - r[7]) for r in rows_)) / den
        chk(P, f"WAPE naive, {nm}, {metric}", D(f"CALCULATE([Naive WAPE], {ctx})"), n_w, tol=1e-9)
        chk(P, f"WAPE statistical, {nm}, {metric}", D(f"CALCULATE([Statistical WAPE], {ctx})"), s_w, tol=1e-9)
        chk(P, f"WAPE published, {nm}, {metric}", D(f"CALCULATE([Version WAPE], {ctx})"), p_w, tol=1e-9)
        chk(P, f"Value added (pp), {nm}, {metric}", D(f"CALCULATE([Forecast Value Added (pp)], {ctx})"), (s_w - p_w) * 100, tol=1e-7)
        for mth, val in (("Naive", n_w), ("Statistical", s_w), ("Published", p_w)):
            chk(P, f"Error chart value ({mth}), {nm}, {metric}", D(f"CALCULATE([WAPE by method], 'Accuracy Method'[Method] = \"{mth}\", {ctx})"), val, tol=1e-9)
chk(P, "Accuracy subtitle, metric = EBITDA",
    D("CALCULATE([Accuracy Subtitle], 'Forecast Accuracy'[Metric] = \"EBITDA\")"),
    "Metric: EBITDA • strong bar = chosen version", "text")
# highlight of the chosen version
older = VERS[-2]
newest_acc = max(k for k in VERS if any(r[0] == k for r in ACC))        # the newest version that has scored months (the highlight falls back to it)
for chosen, label in ((None, "nothing chosen (newest version with scored months)"), (older, f"{SCN_INFO[older][1]} chosen")):
    for k in VERS:
        flt_ = "" if chosen is None else f", TREATAS({{{chosen}}}, 'Version Selector'[Version Key])"
        want = (k == (newest_acc if chosen is None else chosen))
        chk(P, f"Highlight with {label}: {SCN_INFO[k][1]} is the strong bar", D(f"CALCULATE([WAPE Version Color], 'Scenario'[Scenario Key] = {k}{flt_})"),
            "#1E4E8C" if want else "#C3CFE2", "text")
        chk(P, f"Highlight with {label}: {SCN_INFO[k][1]} prints its numbers (label colour)", D(f"CALCULATE([WAPE Label Color], 'Scenario'[Scenario Key] = {k}{flt_})"),
            "#1D2939" if want else "#FFFFFF", "text")

# ---- Full-Year Outlook and Outlook Drivers
P = "Full-Year Outlook"
BR = {}  # budget side
bud_rev, bud_eb = rev(BUDGET, FY0, FYE), ebitda(BUDGET, FY0, FYE)
bud_arr = arr_at(BUDGET, FYE)
bud_cash = float(CASH[(FYE, BUDGET)][2])
py_rev, py_eb = rev(ACTUAL, PY0, PYE), ebitda(ACTUAL, PY0, PYE)
py_arr, py_cash = arr_at(ACTUAL, PYE), float(CASH[(PYE, ACTUAL)][2])
act_arr, act_cash = arr_n, float(CASH[(ASOF, ACTUAL)][2])


def outlook(k):
    """FY outlook of source k: actual to the as-of month plus the source's months after it; ARR and cash start from the actual position."""
    o = dict(
        rev=rev(ACTUAL, FY0, ASOF) + rev(k, NEXT, FYE), eb=ebitda(ACTUAL, FY0, ASOF) + ebitda(k, NEXT, FYE),
        arr=act_arr + netmove(k, NEXT, FYE),
        cash=act_cash + float(sum(CASH[(m, k)][3] for m in MONTHS if NEXT <= m <= FYE)),
        rem=rev(k, NEXT, FYE), rem_eb=ebitda(k, NEXT, FYE))
    return o


for nm, k in SRC_KEYS.items():
    o = outlook(k)
    s_ = src(k)
    chk(P, f"Source {nm}: revenue outlook (tile)", D(f"CALCULATE([FYO Revenue Outlook], {s_})"), o["rev"])
    chk(P, f"Source {nm}: EBITDA outlook (tile)", D(f"CALCULATE([FYO EBITDA Outlook], {s_})"), o["eb"])
    chk(P, f"Source {nm}: ARR at year end (tile)", D(f"CALCULATE([FYO ARR Outlook], {s_})"), o["arr"])
    chk(P, f"Source {nm}: cash at year end (tile)", D(f"CALCULATE([FYO Cash Outlook], {s_})"), o["cash"])
    chk(P, f"Source {nm}: revenue gap to budget", D(f"CALCULATE([FYO Revenue Gap], {s_})"), o["rev"] - bud_rev)
    chk(P, f"Source {nm}: revenue gap %", D(f"CALCULATE([FYO Revenue Gap %], {s_})"), (o["rev"] - bud_rev) / bud_rev, tol=1e-9)
    chk(P, f"Source {nm}: EBITDA gap %", D(f"CALCULATE([FYO EBITDA Gap %], {s_})"), (o["eb"] - bud_eb) / bud_eb, tol=1e-9)
    chk(P, f"Source {nm}: ARR gap %", D(f"CALCULATE([FYO ARR Gap %], {s_})"), (o["arr"] - bud_arr) / bud_arr, tol=1e-9)
    chk(P, f"Source {nm}: cash gap %", D(f"CALCULATE([FYO Cash Gap %], {s_})"), (o["cash"] - bud_cash) / bud_cash, tol=1e-9)
    chk(P, f"Source {nm}: revenue vs prior year %", D(f"CALCULATE([FYO Revenue vs PY %], {s_})"), o["rev"] / py_rev - 1, tol=1e-9)
    chk(P, f"Source {nm}: remaining forecast revenue (table)", D(f"CALCULATE([FYO Revenue Remaining], {s_})"), o["rem"])
    chk(P, f"Source {nm}: ARR outlook check (bridge closes, must be 0)", D(f"CALCULATE([FYO ARR Check], {s_})"), 0.0, tol=0.01)
chk(P, "Revenue budget, full year", D("[FYO Revenue Budget FY]"), bud_rev)
chk(P, "Revenue actual year to date (table)", D("[FYO Revenue Actual YTD]"), r_a)
chk(P, "Revenue prior fiscal year", D("[FYO Revenue Prior FY]"), py_rev)
chk(P, "EBITDA prior fiscal year (budget FY EBITDA)", D("[FYO EBITDA Budget FY]"), bud_eb)
chk(P, "ARR budget at year end", D("[FYO ARR Budget FY]"), bud_arr)
chk(P, "ARR prior fiscal year end", D("[FYO ARR Prior FY]"), py_arr)
chk(P, "Cash prior fiscal year end", D("[FYO Cash Prior FY]"), py_cash)
chk(P, "Default source name", D("[Outlook Source Name]"), "★ " + SCN_INFO[newest][1] + " (latest official)", "text")
chk(P, "Source note months remaining", D("[FYO Source Note]"), f"★ {SCN_INFO[newest][1]} (latest official) supplies the forecast for the {len([m for m in MONTHS if NEXT <= m <= FYE])} remaining month(s) of the fiscal year. System Base is shown as a reference.", "text")
# evolution chart (as published)
for k in VERS:
    a_ = SCN_INFO[k][4]
    asof_k = int(a_.strftime("%Y%m%d"))
    covers = max(r["dk"] for r in FIN if r["scn"] == k) >= FYE
    if not covers:
        continue
    pubrev = rev(ACTUAL, FY0, asof_k) + rev(k, mshift(asof_k, 1), FYE)
    chk(P, f"Evolution bar {SCN_INFO[k][1]} (as published)", D(f"CALCULATE([FYO Evo Revenue], TREATAS({{{k}}}, 'Outlook Evolution'[Version Key]))"), pubrev)
chk(P, "Evolution bar System Base today (gold reference)", D("CALCULATE([FYO Evolution Reference], 'Outlook Evolution'[Item] = \"System Base (today)\")"), outlook(BASE)["rev"])
chk(P, "Evolution bar FY budget", D("CALCULATE([FYO Evolution Budget], 'Outlook Evolution'[Item] = \"FY budget\")"), bud_rev)
# EBITDA bridge, default source
o = outlook(newest)
steps = {"Revenue": rev(ACTUAL, FY0, ASOF) + rev(newest, NEXT, FYE) - bud_rev}
for gname, label in (("Cost of Goods Sold", "COGS"), ("Sales & Marketing", "Sales & Marketing"), ("Research & Development", "R&D"), ("General & Administrative", "G&A")):
    steps[label] = fsum(BUDGET, FY0, FYE, [gname]) - (fsum(ACTUAL, FY0, ASOF, [gname]) + fsum(newest, NEXT, FYE, [gname]))
for label, val in steps.items():
    chk(P, f"EBITDA bridge step: {label}", D(f"CALCULATE([FYO Bridge Step Value], 'EBITDA Bridge Step'[EBITDA Bridge Step] = \"{label}\")"), val)
chk(P, "EBITDA bridge: budget EBITDA bar", D("CALCULATE([FYO Bridge Total], 'EBITDA Bridge Step'[EBITDA Bridge Step] = \"FY budget EBITDA\")"), bud_eb)
chk(P, "EBITDA bridge: outlook EBITDA bar", D("CALCULATE([FYO Bridge Total], 'EBITDA Bridge Step'[EBITDA Bridge Step] = \"Outlook EBITDA\")"), o["eb"])
chk(P, "EBITDA bridge: check (must be 0)", D("[FYO Bridge Check]"), 0.0)
for acct in ("Subscription Revenue", "R&D Payroll", "Professional Services Revenue"):
    isrev = acct.endswith("Revenue")
    out_ = fsum(ACTUAL, FY0, ASOF, account=acct) + fsum(newest, NEXT, FYE, account=acct)
    bud_ = fsum(BUDGET, FY0, FYE, account=acct)
    chk(P, f"Largest variances: {acct} (favourable positive)", D(f"CALCULATE([FYO Account Var], 'Account'[Account] = \"{acct}\")"), (out_ - bud_) if isrev else (bud_ - out_))

P = "Outlook Drivers"
for reg in ["EMEA", "North America", "APAC", "LATAM"]:
    out_ = fsum(ACTUAL, FY0, ASOF, region=reg) + fsum(newest, NEXT, FYE, region=reg)
    bud_ = fsum(BUDGET, FY0, FYE, region=reg)
    out_r = rev(ACTUAL, FY0, ASOF, region=reg) + rev(newest, NEXT, FYE, region=reg)
    bud_r = rev(BUDGET, FY0, FYE, region=reg)
    chk(P, f"Revenue gap by region: {reg}", D(f"CALCULATE([FYO Revenue Gap], 'Region'[Region] = \"{reg}\")"), out_r - bud_r)
    chk(P, f"Revenue gap % by region: {reg}", D(f"CALCULATE([FYO Revenue Gap %], 'Region'[Region] = \"{reg}\")"), (out_r - bud_r) / bud_r, tol=1e-9)
for prod in ["Core Platform", "Analytics Suite", "Automation Add-ons"]:
    out_r = rev(ACTUAL, FY0, ASOF, product=prod) + rev(newest, NEXT, FYE, product=prod)
    bud_r = rev(BUDGET, FY0, FYE, product=prod)
    chk(P, f"Revenue gap by product: {prod}", D(f"CALCULATE([FYO Revenue Gap], 'Product'[Product] = \"{prod}\")"), out_r - bud_r)
    chk(P, f"Revenue gap % by product: {prod}", D(f"CALCULATE([FYO Revenue Gap %], 'Product'[Product] = \"{prod}\")"), (out_r - bud_r) / bud_r, tol=1e-9)
chk(P, "Gap by month: cumulative revenue gap at the fiscal year end", D(f"CALCULATE([FYO Phase Cum Gap], 'Date'[Year Month Sort] = {FYE // 100}, 'Chart Metric'[Metric] = \"Revenue\")"), o["rev"] - bud_rev)
for m_ in (ASOF, NEXT, FYE):
    kind_ = "Actual" if m_ <= ASOF else "Forecast"
    v_ = rev(ACTUAL, m_, m_) if m_ <= ASOF else rev(newest, m_, m_)
    chk(P, f"Monthly phasing, revenue, {mon(m_)} ({kind_.lower()} column)", D(f"CALCULATE([FYO Phase {kind_}], 'Date'[Year Month Sort] = {m_ // 100}, 'Chart Metric'[Metric] = \"Revenue\")"), v_)
for metric, getter in (("ARR", lambda k, m_: act_arr + netmove(k, NEXT, m_)), ("Cash", lambda k, m_: act_cash + float(sum(CASH[(x, k)][3] for x in MONTHS if NEXT <= x <= m_)))):
    chk(P, f"Monthly phasing, {metric}, {mon(FYE)} (forecast column starts from the actual position)",
        D(f"CALCULATE([FYO Phase Forecast], 'Date'[Year Month Sort] = {FYE // 100}, 'Chart Metric'[Metric] = \"{metric}\")"), getter(newest, FYE))
    chk(P, f"Monthly phasing, {metric}, {mon(NEXT)}",
        D(f"CALCULATE([FYO Phase Forecast], 'Date'[Year Month Sort] = {NEXT // 100}, 'Chart Metric'[Metric] = \"{metric}\")"), getter(newest, NEXT))
# ARR gap bridge (item 9): every step for every source
STEPS = ["Opening gap", "New business", "Expansion", "Contraction", "Churn", "Total ARR gap"]
for nm, k in SRC_KEYS.items():
    op = int((dt.datetime.strptime(str(FY0), "%Y%m%d").date() - dt.timedelta(days=1)).strftime("%Y%m%d"))
    deltas = [
        arr_at(ACTUAL, op) - arr_at(BUDGET, op),
        rr("nb", ACTUAL, FY0, ASOF) + rr("nb", k, NEXT, FYE) - rr("nb", BUDGET, FY0, FYE),
        rr("exp", ACTUAL, FY0, ASOF) + rr("exp", k, NEXT, FYE) - rr("exp", BUDGET, FY0, FYE),
        -(rr("con", ACTUAL, FY0, ASOF) + rr("con", k, NEXT, FYE)) + rr("con", BUDGET, FY0, FYE),
        -(rr("chu", ACTUAL, FY0, ASOF) + rr("chu", k, NEXT, FYE)) + rr("chu", BUDGET, FY0, FYE)]
    total = outlook(k)["arr"] - bud_arr
    s_ = src(k)
    lvl = 0.0
    for i_, (st, dl) in enumerate(zip(STEPS[:5], deltas), 1):
        lvl += dl
        stf = f"'ARR Gap Bridge Step'[ARR Gap Bridge Step] = \"{st}\""
        chk(P, f"ARR gap bridge, {nm}: step {st}", D(f"CALCULATE([FYO ARRG Step Delta], {s_}, {stf})"), dl)
        chk(P, f"ARR gap bridge, {nm}: running total after {st}", D(f"CALCULATE([FYO ARRG Level], {s_}, {stf})"), lvl)
    chk(P, f"ARR gap bridge, {nm}: total ARR gap bar", D(f"CALCULATE([FYO ARRG Total], {s_}, 'ARR Gap Bridge Step'[ARR Gap Bridge Step] = \"Total ARR gap\")"), total)
    chk(P, f"ARR gap bridge, {nm}: steps add up to the total (check, must be 0)", D(f"CALCULATE([FYO ARRG Check], {s_})"), 0.0)
    chk(P, f"ARR gap bridge, {nm}: sum of the five steps equals the independent total", D(f"CALCULATE([FYO ARRG Level], {s_}, 'ARR Gap Bridge Step'[ARR Gap Bridge Step Order] = 5)"), total)
# floating bar geometry of the default source (labels sit on the upper end)
k = newest
lvl = 0.0
op = int((dt.datetime.strptime(str(FY0), "%Y%m%d").date() - dt.timedelta(days=1)).strftime("%Y%m%d"))
dl_all = [arr_at(ACTUAL, op) - arr_at(BUDGET, op),
          rr("nb", ACTUAL, FY0, ASOF) + rr("nb", k, NEXT, FYE) - rr("nb", BUDGET, FY0, FYE),
          rr("exp", ACTUAL, FY0, ASOF) + rr("exp", k, NEXT, FYE) - rr("exp", BUDGET, FY0, FYE),
          -(rr("con", ACTUAL, FY0, ASOF) + rr("con", k, NEXT, FYE)) + rr("con", BUDGET, FY0, FYE),
          -(rr("chu", ACTUAL, FY0, ASOF) + rr("chu", k, NEXT, FYE)) + rr("chu", BUDGET, FY0, FYE)]
for st, dl in zip(STEPS[:5], dl_all):
    l0, l1 = lvl, lvl + dl
    lvl = l1
    hi, lo = max(l0, l1), min(l0, l1)
    base = hi if hi <= 0 else (lo if lo >= 0 else 0.0)
    stf = f"'ARR Gap Bridge Step'[ARR Gap Bridge Step] = \"{st}\""
    chk(P, f"Bridge bar geometry (default source), {st}: top of the bar", D(f"CALCULATE([FYO ARRG Hi], {stf})"), hi)
    chk(P, f"Bridge bar geometry (default source), {st}: invisible base", D(f"CALCULATE([FYO ARRG Base], {stf})"), base)
    shown = (lo - hi) if hi <= 0 else None
    colname = ("FYO ARRG Up Neg" if dl > 0 else "FYO ARRG Down Neg")
    if shown is not None and dl != 0:
        chk(P, f"Bridge bar geometry (default source), {st}: visible bar ({'green' if dl > 0 else 'red'})", D(f"CALCULATE([{colname}], {stf})"), shown)
REB = f"outlook starts from the {mon(ASOF)} actual"
chk(P, "ARR bridge subtitle (says the outlook starts from the last actual)", D("[FYO ARRG Subtitle]"),
    "ARR only • EUR k • step = outlook movement minus budget movement • red = worse than budget • " + REB, "text")
chk(P, "Gap by month legend names stay short (Above/Below/Cumulative): measure still returns the gap",
    D(f"CALCULATE([FYO Phase Gap], 'Date'[Year Month Sort] = {NEXT // 100}, 'Chart Metric'[Metric] = \"Revenue\")"), rev(newest, NEXT, NEXT) - rev(BUDGET, NEXT, NEXT))

# ---- review round 3: cash gap bridge (item 11)
P = "Outlook Drivers"
CSTEPS = ["Opening gap", "EBITDA", "Taxes", "Interest", "Working capital", "Capex", "Total cash gap"]
opx = int((dt.datetime.strptime(str(FY0), "%Y%m%d").date() - dt.timedelta(days=1)).strftime("%Y%m%d"))


def csum(scn, lo, hi, idx):
    return float(sum(r[idx] for (d_, sc_), r in CASH.items() if sc_ == scn and lo <= d_ <= hi))


def cash_deltas(k):
    out = [float(CASH[(opx, ACTUAL)][2]) - float(CASH[(opx, BUDGET)][2])]
    for idx, sign in ((4, 1), (5, 1), (6, 1), (7, 1), (8, -1)):
        out.append(sign * (csum(ACTUAL, FY0, ASOF, idx) + csum(k, NEXT, FYE, idx) - csum(BUDGET, FY0, FYE, idx)))
    return out


for nm, k in SRC_KEYS.items():
    deltas = cash_deltas(k)
    total = outlook(k)["cash"] - bud_cash
    s_ = src(k)
    lvl = 0.0
    for st, dl in zip(CSTEPS[:6], deltas):
        lvl += dl
        stf = f"'Cash Gap Bridge Step'[Cash Gap Bridge Step] = \"{st}\""
        chk(P, f"Cash gap bridge, {nm}: step {st}", D(f"CALCULATE([FYO CASHG Step Delta], {s_}, {stf})"), dl)
        chk(P, f"Cash gap bridge, {nm}: running total after {st}", D(f"CALCULATE([FYO CASHG Level], {s_}, {stf})"), lvl)
    chk(P, f"Cash gap bridge, {nm}: total cash gap bar", D(f"CALCULATE([FYO CASHG Total], {s_}, 'Cash Gap Bridge Step'[Cash Gap Bridge Step] = \"Total cash gap\")"), total)
    chk(P, f"Cash gap bridge, {nm}: the six steps add up to the total (check, must be 0)", D(f"CALCULATE([FYO CASHG Check], {s_})"), 0.0)
    chk(P, f"Cash gap bridge, {nm}: running total after the six steps equals the independent closing gap",
        D(f"CALCULATE([FYO CASHG Level], {s_}, 'Cash Gap Bridge Step'[Cash Gap Bridge Step Order] = 6)"), total)
    chk(P, f"Cash gap bridge, {nm}: closing cash gap = outlook closing cash minus budget closing cash (tile logic)", D(f"CALCULATE([FYO Cash Outlook] - [FYO Cash Budget FY], {s_})"), total)
lvl = 0.0
for st, dl in zip(CSTEPS[:6], cash_deltas(newest)):
    l0, l1 = lvl, lvl + dl
    lvl = l1
    hi, lo = max(l0, l1), min(l0, l1)
    base = hi if hi <= 0 else (lo if lo >= 0 else 0.0)
    stf = f"'Cash Gap Bridge Step'[Cash Gap Bridge Step] = \"{st}\""
    chk(P, f"Cash bridge bar geometry (default source), {st}: top of the bar", D(f"CALCULATE([FYO CASHG Hi], {stf})"), hi)
    chk(P, f"Cash bridge bar geometry (default source), {st}: invisible base", D(f"CALCULATE([FYO CASHG Base], {stf})"), base)
    if hi <= 0 and dl != 0:
        chk(P, f"Cash bridge bar geometry (default source), {st}: visible bar ({'green' if dl > 0 else 'red'})",
            D(f"CALCULATE([{'FYO CASHG Up Neg' if dl > 0 else 'FYO CASHG Down Neg'}], {stf})"), lo - hi)
chk(P, "Cash bridge subtitle (says the outlook starts from the last actual)", D("[FYO CASHG Subtitle]"), "Cash only • EUR k • step = outlook flow minus budget flow • red = worse than budget • " + REB, "text")
chk(P, "Gap-by-month subtitle with ARR", D("CALCULATE([FYO Gap By Month Subtitle], 'Chart Metric'[Metric] = \"ARR\")"),
    "Month-end balance vs budget, EUR k • green above, red below • no running total • " + REB, "text")
chk(P, "Gap-by-month subtitle with Revenue", D("CALCULATE([FYO Gap By Month Subtitle], 'Chart Metric'[Metric] = \"Revenue\")"),
    "Columns: gap of the month, EUR k, green = above budget, red = below • line: cumulative gap (right axis)", "text")
chk(P, "Rebase note", D("[FYO Rebase Note]"), REB, "text")
chk(P, "Phasing subtitle with ARR (says the outlook starts from the last actual)", D("CALCULATE([FYO Phasing Subtitle], 'Chart Metric'[Metric] = \"ARR\")"),
    "Solid = actual • lighter = forecast • dashed line = budget • metric from the slicer above • " + REB, "text")
chk(P, "Phasing subtitle with Revenue (no rebase note, revenue is not rebased)", D("CALCULATE([FYO Phasing Subtitle], 'Chart Metric'[Metric] = \"Revenue\")"),
    "Solid = actual • lighter = forecast • dashed line = budget • metric from the slicer above", "text")
chk(P, "Region and product gap subtitle with ARR", D("CALCULATE([FYO Gap Split Subtitle], 'Chart Metric'[Metric] = \"ARR\")"),
    "Outlook minus full-year budget, EUR k and % of budget • green = above budget, red = below • " + REB, "text")
chk(P, "Region and product gap subtitle with Revenue", D("CALCULATE([FYO Gap Split Subtitle], 'Chart Metric'[Metric] = \"Revenue\")"),
    "Outlook minus full-year budget, EUR k and % of budget • green = above budget, red = below", "text")
chk(P, "Region and product gap subtitle with Cash", D("CALCULATE([FYO Gap Split Subtitle], 'Chart Metric'[Metric] = \"Cash\")"),
    "Cash is held at company level: no split by region or product", "text")
P = "Full-Year Outlook"
chk(P, "Line under the four tiles", D("[FYO Tiles Note]"),
    f"Revenue and EBITDA = actuals to date + the source's forecast for the remaining months • ARR and cash = the actual position of {mon(ASOF)} + the source's forecast movements", "text")
P = "Outlook Drivers"


# ---- review round 3: 12-month windows on every trend chart that used to collapse to one point (item 12)
def window12(anchor_dk):
    ai = MONTHS.index(anchor_dk)
    return MONTHS[max(0, ai - 11):ai + 1]


def trend_chk(page, label, ctx, months, cols, tol=0.01, flag="Trend In Window"):
    """cols = [(dax measure, f(month_dk) -> expected or None)]; one report line per month and measure; ctx = extra filter arguments of the query"""
    meas = ", ".join(f'"c{i}", {m}' for i, (m, _) in enumerate(cols))
    names = ", ".join(f'"c{i}", [c{i}]' for i in range(len(cols)))
    qry = (f"EVALUATE SELECTCOLUMNS(FILTER(SUMMARIZECOLUMNS('Trend Month'[Month Sort], {ctx}TREATAS({{\"Actual\"}}, 'Date'[Period Type]), "
           f"\"w\", [{flag}], {meas}), [w] = 1), \"m\", 'Trend Month'[Month Sort], {names})")
    exp = [tuple([m // 100] + [(f(m) if first_dk <= m <= ASOF else None) for (_, f) in cols]) for m in months]
    rows_chk(page, label, qry, exp, tol=tol, keys=1)


def tsel(sort):
    return f"KEEPFILTERS(TREATAS({{{sort}}}, 'Date'[Year Month Sort])), "


def tfy(fy):
    return f"KEEPFILTERS(TREATAS({{\"{fy}\"}}, 'Date'[Fiscal Year])), "


P = "P&L Analysis"
gm = lambda scn: (lambda m: (rev(scn, m, m) - fsum(scn, m, m, ["Cost of Goods Sold"])) / rev(scn, m, m))
em = lambda scn: (lambda m: ebitda(scn, m, m) / rev(scn, m, m))
mid = mshift(ASOF, -5)
early = [m for m in MONTHS if m // 100 == 202503][0]
all_actual = [m for m in MONTHS if first_dk <= m <= ASOF]
fy_prev = [m for m in MONTHS if first_dk <= m <= ASOF and fy_bounds(m)[2] == FY - 1]
for label, ctx, months in (("nothing chosen (full history)", "", all_actual), (f"{mon(mid)} chosen", tsel(mid // 100), window12(mid)),
                           ("Mar 2025 chosen", tsel(202503), window12(early)),
                           (f"FY{str(FY - 1)[2:]} chosen (the months of that fiscal year)", tfy(f"FY{str(FY - 1)[2:]}"), fy_prev)):
    trend_chk(P, f"Cost structure, monthly total, {label} (month | total costs)", ctx, months, [("[Total Costs (trend)]", lambda m: costs(ACTUAL, m, m))])
    trend_chk(P, f"Margins, {label} (month | gross margin | budget | EBITDA margin | budget)", ctx, months,
              [("[Gross Margin (trend)]", gm(ACTUAL)), ("[Gross Margin (budget) (trend)]", gm(BUDGET)), ("[EBITDA Margin (trend)]", em(ACTUAL)), ("[EBITDA Margin (budget) (trend)]", em(BUDGET))], tol=1e-9)
# the chosen month is marked, the other months are not
trend_chk(P, f"Chosen-month marker, {mon(mid)} chosen (only that month has a value)", tsel(mid // 100), window12(mid),
          [("[Total Costs (selected month)]", lambda m: costs(ACTUAL, m, m) if m == mid else None), ("[Gross Margin (selected month)]", lambda m: gm(ACTUAL)(m) if m == mid else None),
           ("[EBITDA Margin (selected month)]", lambda m: em(ACTUAL)(m) if m == mid else None)], tol=1e-9)
trend_chk(P, "Chosen-month marker with nothing chosen (no marker)", "", all_actual, [("[Total Costs (selected month)]", lambda m: None)])
# the stacked columns are split by account group
for grp in GROUPS:
    trend_chk(P, f"Cost structure, {grp}, {mon(ASOF)} chosen", tsel(ASOF // 100) + "KEEPFILTERS(TREATAS({\"" + grp + "\"}, 'Account'[Account Group])), ", window12(ASOF), [("[Total Costs (trend)]", lambda m, g=grp: fsum(ACTUAL, m, m, [g]))])
chk(P, "Cost structure subtitle, nothing chosen", D("[P&L Cost Structure Subtitle]"),
    "Total cost by P&L section, EUR M per month • all months of the selection • not affected by Period basis", "text")
chk(P, "Cost structure subtitle, month chosen", D(f"CALCULATE([P&L Cost Structure Subtitle], TREATAS({{{mid // 100}}}, 'Date'[Year Month Sort]))"),
    f"Total cost by P&L section, EUR M per month • 12 months ending {mon(mid)} • not affected by Period basis", "text")
chk(P, "Margin charts subtitle, month chosen", D(f"CALCULATE([P&L Margin Subtitle], TREATAS({{{mid // 100}}}, 'Date'[Year Month Sort]))"),
    f"% of revenue • solid = actual, dashed = budget, gold marker = chosen month • 12 months ending {mon(mid)} • not affected by Period basis", "text")

P = "Executive Overview"
ex_cols = [("[Revenue (trend)]", lambda m: rev(ACTUAL, m, m)), ("[Revenue (budget) (trend)]", lambda m: rev(BUDGET, m, m)),
           ("[Revenue (ly) (trend)]", lambda m: rev(ACTUAL, mshift(m, -12), mshift(m, -12)) if mshift(m, -12) >= first_dk else None),
           ("[EBITDA (trend)]", lambda m: ebitda(ACTUAL, m, m)), ("[EBITDA (budget) (trend)]", lambda m: ebitda(BUDGET, m, m)),
           ("[EBITDA variance to budget (trend)]", lambda m: ebitda(ACTUAL, m, m) - ebitda(BUDGET, m, m)),
           ("[EBITDA variance to budget (%) (trend)]", lambda m: (ebitda(ACTUAL, m, m) - ebitda(BUDGET, m, m)) / ebitda(BUDGET, m, m))]
trend_chk(P, f"Revenue and EBITDA trend, {mon(mid)} chosen: the 12 months ending at it", tsel(mid // 100), window12(mid), ex_cols, tol=1e-6, flag="Trend In Window")
trend_chk(P, "Revenue and EBITDA trend, nothing chosen: all months", "", all_actual, ex_cols, tol=1e-6, flag="Trend In Window")
trend_chk(P, "Revenue and EBITDA trend, Mar 2025 chosen: only the months that have data", tsel(202503), [m for m in window12(early) if m >= first_dk], ex_cols, tol=1e-6, flag="Trend In Window")
chk(P, "Subtitle text of the selection-window charts, nothing chosen", D("[Trend Window Text (selection)]"), "all months of the selection", "text")
chk(P, "Subtitle text of the selection-window charts, month chosen", D(f"CALCULATE([Trend Window Text (selection)], TREATAS({{{mid // 100}}}, 'Date'[Year Month Sort]))"), f"12 months ending {mon(mid)}", "text")

P = "Cost & Profitability"
trend_chk(P, f"Cost structure trend by month, {mon(mid)} chosen (month | costs | budget)", tsel(mid // 100), window12(mid),
          [("[Total Costs (trend)]", lambda m: costs(ACTUAL, m, m)), ("[Total Costs (budget) (trend)]", lambda m: costs(BUDGET, m, m))], flag="Trend In Window")
trend_chk(P, "Cost structure trend by month, nothing chosen: all months", "", all_actual,
          [("[Total Costs (trend)]", lambda m: costs(ACTUAL, m, m)), ("[Total Costs (budget) (trend)]", lambda m: costs(BUDGET, m, m))], flag="Trend In Window")
P = "Account detail / Account invoices"
trend_chk(P, f"Account detail, Professional Fees, monthly cost with {mon(mid)} chosen (month | costs | budget)",
          tsel(mid // 100) + "TREATAS({\"Professional Fees\"}, 'Account'[Account]), ", window12(mid),
          [("[Total Costs (trend)]", lambda m: costs(ACTUAL, m, m, account="Professional Fees")), ("[Total Costs (budget) (trend)]", lambda m: costs(BUDGET, m, m, account="Professional Fees"))], flag="Trend In Window")
P = "Region tooltip"
trend_chk(P, f"Region tooltip, EMEA, revenue vs budget with {mon(mid)} chosen", tsel(mid // 100) + "TREATAS({\"EMEA\"}, 'Region'[Region]), ", window12(mid),
          [("[Revenue (trend)]", lambda m: rev(ACTUAL, m, m, region="EMEA")), ("[Revenue (budget) (trend)]", lambda m: rev(BUDGET, m, m, region="EMEA"))], flag="Trend In Window")


# ---- review round 5: a Quarter slicer; EBITDA (Executive) and Cost structure (P&L) show quarters when a quarter is chosen
def qkey(fy, qn):
    """(first month-end key, last month-end key) of fiscal quarter qn (1 = Oct-Dec) of fiscal year fy"""
    first_month = {1: (fy - 1, 10), 2: (fy, 1), 3: (fy, 4), 4: (fy, 7)}[qn]
    y, m0 = first_month
    lo = int(f"{y}{m0:02d}01")
    y2, m2 = divmod(y * 12 + m0 - 1 + 2, 12)
    hi = mshift(int(f"{y2}{m2 + 1:02d}01"), 0)
    return lo, hi


def quarters_upto(fy, qn):
    out = []
    for f in range(first_dk // 10000 + 1, fy + 1):
        for k in (1, 2, 3, 4):
            if f * 10 + k > fy * 10 + qn:
                continue
            lo, hi = qkey(f, k)
            if hi >= first_dk and lo <= ASOF:
                out.append((f * 10 + k, lo, min(hi, ASOF)))
    return out


def axis_chk(page, label, ctx, rows, cols, tol=0.01, flag="Trend Axis In View"):
    """rows = [(axis sort key, v1, v2, ...)]; cols = [dax measure, ...]; the query lists the rows of the combined axis that the chart shows"""
    meas = ", ".join(f'"c{i}", {m}' for i, m in enumerate(cols))
    names = ", ".join(f'"c{i}", [c{i}]' for i in range(len(cols)))
    qry = (f"EVALUATE SELECTCOLUMNS(FILTER(SUMMARIZECOLUMNS('Trend Axis'[Sort], 'Trend Axis'[Grain], {ctx}TREATAS({{\"Actual\"}}, 'Date'[Period Type]), "
           f"\"w\", [{flag}], {meas}), [w] = 1), \"m\", 'Trend Axis'[Sort], {names})")
    rows_chk(page, label, qry, rows, tol=tol, keys=1)


def tq(label):
    return f"KEEPFILTERS(TREATAS({{\"{label}\"}}, 'Date'[Fiscal Year Quarter])), "


q_mid = (FY - 1, 3)                                  # a finished quarter in the middle of the history (Apr-Jun of the previous fiscal year)
q_part = ((ASOF // 10000) + (1 if (ASOF // 100) % 100 >= 10 else 0), (((ASOF // 100) % 100 - 10) % 12) // 3 + 1)   # the quarter of the last actual month (a part quarter in Nov)
ebq = lambda lo, hi: (ebitda(ACTUAL, lo, hi), ebitda(BUDGET, lo, hi), ebitda(ACTUAL, lo, hi) - ebitda(BUDGET, lo, hi), (ebitda(ACTUAL, lo, hi) - ebitda(BUDGET, lo, hi)) / ebitda(BUDGET, lo, hi))
ebm = lambda m_: (ebitda(ACTUAL, m_, m_), ebitda(BUDGET, m_, m_), ebitda(ACTUAL, m_, m_) - ebitda(BUDGET, m_, m_), (ebitda(ACTUAL, m_, m_) - ebitda(BUDGET, m_, m_)) / ebitda(BUDGET, m_, m_))
EBX = ["[EBITDA (axis)]", "[EBITDA (budget) (axis)]", "[EBITDA variance to budget (axis)]", "[EBITDA variance to budget (%) (axis)]"]
fylab = lambda fy, k: f"FY{str(fy)[2:]} Q{k}"

P = "Executive Overview"
for tag, (fy_, k_) in (("a finished quarter", q_mid), ("the current part quarter", q_part)):
    qs = quarters_upto(fy_, k_)
    axis_chk(P, f"EBITDA by quarter, {fylab(fy_, k_)} chosen ({tag}): every quarter up to it (quarter | actual | budget | variance | variance %)", tq(fylab(fy_, k_)),
             [(k, *ebq(lo, hi)) for (k, lo, hi) in qs], EBX, tol=1e-6)
axis_chk(P, "EBITDA by month, nothing chosen: the months, as before", "", [(m_ // 100, *ebm(m_)) for m_ in all_actual], EBX, tol=1e-6)
axis_chk(P, f"EBITDA by month, {mon(mid)} chosen: the 12 months ending at it", tsel(mid // 100), [(m_ // 100, *ebm(m_)) for m_ in window12(mid)], EBX, tol=1e-6)
axis_chk(P, f"EBITDA by month, {mon(mid)} and its quarter chosen: a month wins, the 12 months ending at it", tsel(mid // 100) + tq(fylab(*q_mid)),
         [(m_ // 100, *ebm(m_)) for m_ in window12(mid)], EBX, tol=1e-6)
fyp = f"FY{str(FY - 1)[2:]}"
axis_chk(P, f"EBITDA by month, {fyp} chosen: the months of that fiscal year", tfy(fyp), [(m_ // 100, *ebm(m_)) for m_ in fy_prev], EBX, tol=1e-6)
chk(P, "Quarter axis label, the part quarter says how many months it has", D(f"CALCULATE(MAX('Trend Axis'[Label]), 'Trend Axis'[Sort] = {q_part[0] * 10 + q_part[1]}, 'Trend Axis'[Grain] = \"Quarter\")"),
    f"{fylab(*q_part)} ({(ASOF // 100) % 100 - 9 if (ASOF // 100) % 100 >= 10 else (ASOF // 100) % 100 + 3} of 3 months)", "text")
chk(P, "Quarter axis label, a finished quarter has no note", D(f"CALCULATE(MAX('Trend Axis'[Label]), 'Trend Axis'[Sort] = {q_mid[0] * 10 + q_mid[1]}, 'Trend Axis'[Grain] = \"Quarter\")"), fylab(*q_mid), "text")
chk(P, "Title with a quarter chosen", D(f"CALCULATE([Exec EBITDA Trend Title], {tq(fylab(*q_mid))[:-2]})"), "EBITDA by quarter", "text")
chk(P, "Title with nothing chosen", D("[Exec EBITDA Trend Title]"), "EBITDA by month", "text")
chk(P, "Subtitle with a quarter chosen", D(f"CALCULATE([Exec EBITDA Trend Subtitle], {tq(fylab(*q_mid))[:-2]})"),
    f"EUR M per quarter \u2022 hover for variance \u2022 up to {fylab(*q_mid)} \u2022 part quarter = actual months only", "text")
chk(P, "Subtitle with nothing chosen", D("[Exec EBITDA Trend Subtitle]"), "EUR M per month \u2022 hover for actual, budget and variance \u2022 all months of the selection", "text")
# the monthly charts with a quarter chosen end their 12 months at the last actual month of the quarter
for fy_, k_ in (q_mid, q_part):
    qs = quarters_upto(fy_, k_)
    end_m = qs[-1][2]
    trend_chk(P, f"Revenue and EBITDA by month with {fylab(fy_, k_)} chosen: the 12 months ending at its last actual month ({mon(end_m)})", tq(fylab(fy_, k_)), window12(end_m), ex_cols, tol=1e-6)

P = "P&L Analysis"
for tag, (fy_, k_) in (("a finished quarter", q_mid), ("the current part quarter", q_part)):
    qs = quarters_upto(fy_, k_)
    axis_chk(P, f"Cost structure by quarter, {fylab(fy_, k_)} chosen ({tag}): total costs (quarter | total costs)", tq(fylab(fy_, k_)),
             [(k, costs(ACTUAL, lo, hi)) for (k, lo, hi) in qs], ["[Total Costs (axis)]"], tol=0.01)
    axis_chk(P, f"Cost structure by quarter, {fylab(fy_, k_)} chosen: the four stacked sections (quarter | COGS | S&M | R&D | G&A)", tq(fylab(fy_, k_)),
             [(k, *[fsum(ACTUAL, lo, hi, [g_]) for g_ in GROUPS]) for (k, lo, hi) in qs],
             ["[Costs COGS (axis)]", "[Costs S&M (axis)]", "[Costs R&D (axis)]", "[Costs G&A (axis)]"], tol=0.01)
axis_chk(P, f"Cost structure by month, {mon(mid)} chosen: the four stacked sections (month | COGS | S&M | R&D | G&A)", tsel(mid // 100),
         [(m_ // 100, *[fsum(ACTUAL, m_, m_, [g_]) for g_ in GROUPS]) for m_ in window12(mid)],
         ["[Costs COGS (axis)]", "[Costs S&M (axis)]", "[Costs R&D (axis)]", "[Costs G&A (axis)]"], tol=0.01)
axis_chk(P, "Cost structure by month, nothing chosen: the four sections add up to the total costs", "",
         [(m_ // 100, 0.0) for m_ in all_actual],
         ["[Costs COGS (axis)] + [Costs S&M (axis)] + [Costs R&D (axis)] + [Costs G&A (axis)] - [Total Costs (axis)]"], tol=0.01)
axis_chk(P, "Cost structure by month, nothing chosen: the months, as before", "", [(m_ // 100, costs(ACTUAL, m_, m_)) for m_ in all_actual], ["[Total Costs (axis)]"], tol=0.01)
axis_chk(P, f"Cost structure by month, {mon(mid)} chosen: the 12 months ending at it", tsel(mid // 100), [(m_ // 100, costs(ACTUAL, m_, m_)) for m_ in window12(mid)], ["[Total Costs (axis)]"], tol=0.01)
chk(P, "Cost structure: the monthly chart is filled when nothing is chosen (mode 1), the quarter chart is not", D("[Trend Month Mode] + 10 * COALESCE([Trend Quarter Mode], 0)"), 1.0)
chk(P, "Cost structure: with a quarter chosen the monthly chart is empty and the quarter chart is filled", D(f"CALCULATE(COALESCE([Trend Month Mode], 0) + 10 * COALESCE([Trend Quarter Mode], 0), {tq(fylab(*q_mid))[:-2]})"), 10.0)
chk(P, "Cost structure: with a month chosen the monthly chart is filled", D(f"CALCULATE(COALESCE([Trend Month Mode], 0) + 10 * COALESCE([Trend Quarter Mode], 0), {tsel(mid // 100)[:-2]})"), 1.0)
chk(P, "Cost structure: with a month and its quarter chosen the monthly chart is filled", D(f"CALCULATE(COALESCE([Trend Month Mode], 0) + 10 * COALESCE([Trend Quarter Mode], 0), {tsel(mid // 100)}{tq(fylab(*q_mid))[:-2]})"), 1.0)
chk(P, "Cost structure subtitle with a quarter chosen", D(f"CALCULATE([P&L Cost Structure Subtitle], {tq(fylab(*q_mid))[:-2]})"),
    f"EUR M per quarter and cost type \u2022 up to {fylab(*q_mid)} \u2022 part quarter = actual months only \u2022 ignores Period basis", "text")
for fy_, k_ in (q_mid, q_part):
    end_m = quarters_upto(fy_, k_)[-1][2]
    trend_chk(P, f"Margins by month with {fylab(fy_, k_)} chosen: the 12 months ending at its last actual month ({mon(end_m)})", tq(fylab(fy_, k_)), window12(end_m),
              [("[Gross Margin (trend)]", gm(ACTUAL)), ("[EBITDA Margin (trend)]", em(ACTUAL))], tol=1e-9)


# ---- AP & Automation and its drill-throughs
P = "AP & Automation"
inv = q("SELECT InvoiceKey, InvoiceNumber, VendorKey, PostingDateKey, Status, Source, ExtractionConfidence, ProcessingSeconds, AiCostUsd, GrossAmount FROM rpt.ApInvoice")
lines = q("SELECT l.InvoiceKey, l.NetAmount, l.CodingChangedByUser, a.Account, d.Department, l.AccountKey FROM rpt.ApInvoiceLine l "
          "JOIN rpt.ApInvoice i ON i.InvoiceKey = l.InvoiceKey LEFT JOIN rpt.Account a ON a.AccountKey = l.AccountKey LEFT JOIN rpt.Department d ON d.DepartmentKey = l.DepartmentKey")
vend = {r[0]: r[1] for r in q("SELECT VendorKey, VendorName FROM rpt.ApVendor")}
status = {r[0]: r[4] for r in inv}
today = dt.date.today()
tk = int(today.strftime("%Y%m%d"))
t30 = int((today - dt.timedelta(days=30)).strftime("%Y%m%d"))
chk(P, "Invoices processed (tile)", D("[AP Invoices Processed]"), float(len(inv)), tol=0)
chk(P, "Invoices posted (tile)", D("[AP Invoices Posted]"), float(sum(1 for r in inv if r[4] == "Posted")), tol=0)
chk(P, "Invoices reversed (tile)", D("[AP Invoices Reversed]"), float(sum(1 for r in inv if r[4] == "Reversed")), tol=0)
chk(P, "Processed, last 30 days (subtitle, follows today's date)", D("[AP Processed Last 30 Days]"), float(sum(1 for r in inv if t30 < r[3] <= tk)), tol=0)
chk(P, "Posted, last 30 days (subtitle)", D("[AP Posted Last 30 Days]"), float(sum(1 for r in inv if r[4] == "Posted" and t30 < r[3] <= tk)), tol=0)
chk(P, "Reversed, last 30 days (subtitle)", D("[AP Reversed Last 30 Days]"), float(sum(1 for r in inv if r[4] == "Reversed" and t30 < r[3] <= tk)), tol=0)
posted_lines = [l for l in lines if status[l[0]] == "Posted"]
chk(P, "Net spend, posted, net of VAT (tile)", D("[AP Spend (net)]"), float(sum(l[1] for l in posted_lines)))
nl, kept = len(lines), sum(1 for l in lines if not l[2])
chk(P, "Auto-coding accuracy (tile)", D("[AP Auto-Coding Accuracy]"), kept / nl, tol=1e-9)
chk(P, "Auto-coding accuracy subtitle", D("[AP Auto-Coding Subtitle]"), f"{kept} of {nl} lines kept", "text")
chk(P, "Average extraction confidence (tile)", D("[AP Avg Extraction Confidence]"), float(sum(r[6] for r in inv) / len(inv)), tol=1e-9)
chk(P, "Average processing seconds (tile)", D("[AP Avg Processing Seconds]"), float(sum(r[7] for r in inv) / len(inv)), tol=1e-9)
chk(P, "AI cost per invoice, USD (tile)", D("[AP AI Cost per Invoice (USD)]"), float(sum(r[8] for r in inv) / len(inv)), tol=1e-9)
chk(P, "Slowest invoice, seconds (tile subtitle)", D("[AP Processing Subtitle]"), f"slowest {max(float(r[7]) for r in inv):.1f} s", "text")
wk = {}
for r in inv:
    if r[4] in ("Posted", "Reversed"):
        d_ = dt.datetime.strptime(str(r[3]), "%Y%m%d").date()
        mon_ = d_ - dt.timedelta(days=d_.weekday())
        wk.setdefault(mon_, [0, 0])
        wk[mon_][0 if r[4] == "Posted" else 1] += 1
rows_chk(P, "Invoices per week (week | posted | reversed)",
         "EVALUATE SELECTCOLUMNS(SUMMARIZECOLUMNS('AP Invoice'[Posting Week], \"p\", [AP Invoices Posted], \"r\", [AP Invoices Reversed]), "
         "\"w\", 'AP Invoice'[Posting Week], \"p\", [p], \"r\", [r])",
         [(f"Wk {k_.day} {k_.strftime('%b')}", float(v_[0]), float(v_[1]) if v_[1] else None) for k_, v_ in sorted(wk.items())], tol=0)    # DAX shows 0 reversals as blank
byacct, bydept, byvend = {}, {}, {}
for l in posted_lines:
    byacct[l[3]] = byacct.get(l[3], 0) + float(l[1])
    bydept[l[4]] = bydept.get(l[4], 0) + float(l[1])
ven_of = {r[0]: r[2] for r in inv}
for l in posted_lines:
    byvend[vend[ven_of[l[0]]]] = byvend.get(vend[ven_of[l[0]]], 0) + float(l[1])
for nm, v_ in sorted(byacct.items(), key=lambda x: -x[1])[:3]:
    chk(P, f"Spend by account: {nm}", D(f"CALCULATE([AP Spend (net)], 'Account'[Account] = \"{nm}\")"), v_)
for nm, v_ in sorted(bydept.items(), key=lambda x: -x[1])[:3]:
    chk(P, f"Spend by department: {nm}", D(f"CALCULATE([AP Spend (net)], 'Department'[Department] = \"{nm}\")"), v_)
for nm, v_ in sorted(byvend.items(), key=lambda x: -x[1])[:3]:
    chk(P, f"Spend by vendor: {nm}", D(f"CALCULATE([AP Spend (net)], 'AP Vendor'[Vendor Name] = \"{nm}\")"), v_)
P = "Account detail / Account invoices"
pf = [l for l in lines if l[3] == "Professional Fees" and status[l[0]] == "Posted"]
chk(P, "Professional Fees: invoices with lines on the account", D("CALCULATE([AP Account Invoices], 'Account'[Account] = \"Professional Fees\")"), float(len({l[0] for l in pf})), tol=0)
chk(P, "Professional Fees: net spend of those invoices", D("CALCULATE([AP Account Net Spend], 'Account'[Account] = \"Professional Fees\")"), float(sum(l[1] for l in pf)))
P = "Invoice detail"
jl = q("SELECT InvoiceKey, EntryType, JournalEntryKey, Debit, Credit FROM rpt.ApJournalLine")
for key in (1, 9):
    row = [r for r in inv if r[0] == key][0]
    ctx = f"'AP Invoice'[Invoice Key] = {key}"
    jd = float(sum(r[3] for r in jl if r[0] == key))
    jc = float(sum(r[4] for r in jl if r[0] == key))
    chk(P, f"Invoice {key} ({row[1]}): amount payable, EUR gross", D(f"CALCULATE([AP Detail Gross EUR], {ctx})"), float(row[9]))
    chk(P, f"Invoice {key}: journal debit total", D(f"CALCULATE([AP Debit Total], {ctx})"), jd)
    chk(P, f"Invoice {key}: journal credit total", D(f"CALCULATE([AP Credit Total], {ctx})"), jc)
    chk(P, f"Invoice {key}: balance check text", D(f"CALCULATE([AP Journal Balance Check], {ctx})"), "Balanced: debit = credit" if abs(jd - jc) < 0.005 else "not balanced", "text")
    chk(P, f"Invoice {key}: journal entries", D(f"CALCULATE(DISTINCTCOUNT('AP Journal Line'[Journal Entry Key]), {ctx})"), float(len({r[2] for r in jl if r[0] == key})), tol=0)
chk(P, "Invoice 1: number shown", D("CALCULATE([AP Detail Number], 'AP Invoice'[Invoice Key] = 1)"), [r for r in inv if r[0] == 1][0][1], "text")


# ------------------------------------------------------------------------------------------------ run DAX and compare
def fmt(x):
    if x is None:
        return "blank"
    if isinstance(x, str):
        return x
    x = float(x)
    if abs(x) >= 100:
        return f"{x:,.2f}"
    return f"{x:.6f}".rstrip("0").rstrip(".") if x != int(x) else f"{int(x)}"


DEFINE = ""
if args.define:
    sys.path.insert(0, os.path.join(ROOT, "powerbi", "scripts"))
    import model_changes_24 as spec
    lines_ = []
    last_ = {}
    for c_ in spec.ROUND3 + spec.ROUND4 + spec.ROUND5 + [c for c in spec.CHANGES if c.get("name") in ("FYO ARRG Subtitle", "Trend Anchor Sort") or "Trend Anchor Sort" in str(c.get("expr", ""))]:
        if c_["kind"] in ("measure", "update_measure"):
            last_[(c_["table"], c_["name"])] = c_["expr"]      # the last definition of a measure wins
    for (t_, n_), e_ in last_.items():
        lines_.append("MEASURE '" + t_ + "'[" + n_ + "] = " + e_)
    DEFINE = "DEFINE\n" + "\n".join(lines_) + "\n"

tmp = tempfile.mkdtemp()
qin, qout = os.path.join(tmp, "q.json"), os.path.join(tmp, "r.json")
queries = [{"id": f"c{i}", "dax": DEFINE + c["dax"]} for i, c in enumerate(CHECKS)]
with open(qin, "w", encoding="utf-8") as f:
    json.dump(queries, f, ensure_ascii=False)
subprocess.run(["powershell", "-NoProfile", "-File", os.path.join(ROOT, "powerbi", "scripts", "run_dax.ps1"), "-Port", str(args.port), "-In", qin, "-Out", qout],
               check=True, capture_output=True)
with open(qout, encoding="utf-8-sig") as f:
    RES = json.load(f)

lines_out, fails = [], []


def same(kind, a, b, tol):
    if kind == "text":
        return a == b
    if a is None or b is None:
        return a is None and b is None
    return abs(float(a) - float(b)) <= tol


for i, c in enumerate(CHECKS):
    r = RES[f"c{i}"]
    if not r["ok"]:
        lines_out.append((c["page"], c["label"], "ERROR: " + r["error"][:90], fmt(c["sql"]) if c["mode"] == "scalar" else "-", False))
        fails.append((c["page"], c["label"], r["error"]))
        continue
    if c["mode"] == "scalar":
        raw = r["rows"][0][0] if r["rows"] else None
        dax_v = raw if (c["kind"] == "text" or raw is None) else float(raw)
        ok = same(c["kind"], dax_v, c["sql"], c["tol"])
        lines_out.append((c["page"], c["label"], fmt(dax_v), fmt(c["sql"]), ok))
        if not ok:
            fails.append((c["page"], c["label"], f"DAX {fmt(dax_v)} vs SQL {fmt(c['sql'])}"))
    else:
        got = {tuple(x[:c["keys"]]): x[c["keys"]:] for x in r["rows"]}
        exp = {tuple(str(e) for e in x[:c["keys"]]): x[c["keys"]:] for x in c["sql"]}
        for key_ in sorted(set(got) | set(exp)):
            g, e = got.get(key_), exp.get(key_)
            ok = g is not None and e is not None and len(g) == len(e) and all(
                (gv is None and ev is None) or (gv is not None and ev is not None and abs(float(gv) - float(ev)) <= c["tol"]) for gv, ev in zip(g, e))
            lines_out.append((c["page"], f"{c['label']} · {key_[0]}", ", ".join(fmt(None if v is None else float(v)) for v in g) if g else "missing",
                              ", ".join(fmt(v) for v in e) if e else "missing", ok))
            if not ok:
                fails.append((c["page"], f"{c['label']} · {key_[0]}", f"DAX {g} vs SQL {e}"))

n_ok = sum(1 for x in lines_out if x[4])
head = [f"# Number check, DAX against SQL (milestone 2.4 review round)",
        "",
        f"Open Power BI Desktop model (port {args.port}) against `FinanceHub` as-of {ASOF_D:%Y-%m-%d}, run {dt.datetime.now():%Y-%m-%d %H:%M}. "
        f"Every expected value is computed from the `rpt` views with SQL at run time. **{n_ok} of {len(lines_out)} values equal; {len(lines_out) - n_ok} differ.**",
        "", "| Page | Value | DAX | SQL | OK |", "|---|---|---|---|---|"]
body = [f"| {p} | {l.replace('|', '/')} | {d.replace('|', '/')} | {s.replace('|', '/')} | {'yes' if ok else '**NO**'} |" for (p, l, d, s, ok) in lines_out]
with open(args.report, "w", encoding="utf-8") as f:
    f.write("\n".join(head + body) + "\n")
print(f"{n_ok} of {len(lines_out)} equal")
for p, l, m in fails:
    print("FAIL", p, "|", l, "|", m[:230])
sys.exit(0 if not fails else 1)
