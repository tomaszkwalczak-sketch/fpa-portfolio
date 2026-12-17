#!/usr/bin/env python
"""
Model changes of the milestone 2.4 review round, written once as data.

  python model_changes_24.py --emit-tmsl create|delete <file>   TMSL table commands for apply_model_changes_24.ps1 (OPEN Desktop model)
  python model_changes_24.py --emit-mcp <file>    the measure changes in the shape of the modeling tools (measure_operations)
  python model_changes_24.py --write-tmdl         writes the same changes into FinancialAnalysis.SemanticModel/definition (only these objects)

The two outputs come from this one list, so the live model and the files cannot drift apart.
Kinds: measure (add), update_measure (replace expression/description of an existing measure), delete_measure, calc_table, delete_table.
"""
import argparse
import json
import os
import re
import sys
import uuid

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFN = os.path.join(ROOT, "FinancialAnalysis.SemanticModel", "definition")
TABLES = os.path.join(DEFN, "tables")

FIN, RR, DT, FA = "Financials", "Recurring Revenue", "Date", "Forecast Accuracy"
BR = "'ARR Gap Bridge Step'"
BRS, BRO = "'ARR Gap Bridge Step'[ARR Gap Bridge Step]", "'ARR Gap Bridge Step'[ARR Gap Bridge Step Order]"


def m(table, name, expr, desc, fmt=None, hidden=False, folder=None, fmt_expr=None):
    return dict(kind="measure", table=table, name=name, expr=expr, desc=desc, fmt=fmt, hidden=hidden, folder=folder, fmt_expr=fmt_expr)


def um(table, name, expr, desc):
    return dict(kind="update_measure", table=table, name=name, expr=expr, desc=desc)


def dm(table, name):
    return dict(kind="delete_measure", table=table, name=name)


# The step order and the ARR gap bridge helpers are all written with the same two pieces: the step of the row and its order.
STEP_ORDER = f"SELECTEDVALUE({BRO})"

CHANGES = [
    # ------------------------------------------------------------------------------------------------ P&L Analysis: cost breakdown follows Period basis
    m(FIN, "Total Costs (basis)",
      "VAR b = [P&L Basis] RETURN SWITCH(b, \"Month to date\", CALCULATE([Total Costs], DATESMTD('Date'[Date])), \"Quarter to date\", CALCULATE([Total Costs], DATESQTD('Date'[Date])), \"Rolling 12 months\", CALCULATE([Total Costs], DATESINPERIOD('Date'[Date], MAX('Date'[Date]), -12, MONTH)), CALCULATE([Total Costs], DATESBETWEEN('Date'[Date], [Fiscal Year Start Date], [Selection End Date])))",
      "Total costs over the period basis chosen in the Period basis slicer of the P&L Analysis page (month, quarter or year to date, or rolling 12 months), ending at the last month of the current selection. Same basis as the P&L statement.",
      fmt="€#,##0", folder="Costs"),
    m(FIN, "Cost Basis Subtitle",
      "[P&L Basis] & \", EUR M • follows the Period basis slicer • right-click an account to drill through\"",
      "Subtitle of the cost breakdown chart: names the period basis in force.", fmt="@", hidden=True, folder="Costs"),

    # ------------------------------------------------------------------------------------------------ Revenue & SaaS: segment donut keeps all segments, highlights the selection
    dict(kind="calc_table", name="Segment Mix",
         desc="Disconnected list of the customer segments for the segment donut: the Customer segment slicer does not filter it, it only highlights the chosen segment.",
         expr="SELECTCOLUMNS('Customer Segment', \"Segment\", 'Customer Segment'[Customer Segment], \"Segment Order\", 'Customer Segment'[Segment Sort])",
         columns=[dict(name="Segment", type="String", sort_by="Segment Order"), dict(name="Segment Order", type="Int64", hidden=True)]),
    m(FIN, "Revenue (ytd) by segment",
      "VAR seg = SELECTEDVALUE('Segment Mix'[Segment]) RETURN CALCULATE([Revenue (ytd)], REMOVEFILTERS('Customer Segment'), 'Customer Segment'[Customer Segment] = seg)",
      "Year-to-date revenue of each customer segment of the donut. Ignores the Customer segment slicer (all segments stay visible) and obeys every other filter.",
      fmt="€#,##0", folder="Revenue"),
    m(FIN, "Segment Slice Color",
      "VAR seg = SELECTEDVALUE('Segment Mix'[Segment]) VAR own = SWITCH(seg, \"Enterprise\", \"#1E4E8C\", \"Mid-Market\", \"#12A6A6\", \"#8D9AB0\") VAR pale = SWITCH(seg, \"Enterprise\", \"#C9D6EA\", \"Mid-Market\", \"#C3E8E8\", \"#E3E7EE\") RETURN IF(ISFILTERED('Customer Segment'[Customer Segment]) && NOT (seg IN VALUES('Customer Segment'[Customer Segment])), pale, own)",
      "Slice colour of the segment donut: the segment's own colour, or a pale tint of it for a segment that is not chosen in the Customer segment slicer.",
      fmt="@", hidden=True, folder="Revenue"),

    # ------------------------------------------------------------------------------------------------ Revenue & SaaS: trend charts end at the selected month
    dict(kind="calc_table", name="Trend Month",
         desc="Disconnected month axis for the trend charts of Revenue & SaaS. With one month chosen in the Month slicer, the charts show the 12 months that end at that month.",
         expr="VAR m = SUMMARIZE('Date', 'Date'[Year Month], 'Date'[Year Month Sort]) RETURN SELECTCOLUMNS(m, \"Month\", [Year Month], \"Month Sort\", [Year Month Sort], \"Month Index\", VAR s = [Year Month Sort] RETURN COUNTROWS(FILTER(m, [Year Month Sort] <= s)))",
         columns=[dict(name="Month", type="String", sort_by="Month Sort"), dict(name="Month Sort", type="Int64", hidden=True), dict(name="Month Index", type="Int64", hidden=True)]),
    m(DT, "Trend Anchor Sort",
      "IF(COUNTROWS(VALUES('Date'[Year Month Sort])) = 1 || ([Trend Quarter Mode] = 1 && COUNTROWS(VALUES('Date'[Fiscal Year Quarter Sort])) = 1), MAX('Date'[Year Month Sort]))",
      "Sort key (yyyymm) of the month chosen in the Month slicer when exactly one month is in the selection, or of the last actual month of the quarter chosen in the Quarter slicer; otherwise blank. The end of the 12-month window of the monthly trend charts.",
      fmt="0", hidden=True, folder="Trend window"),
    m(DT, "Trend In Window",
      "VAR mo = SELECTEDVALUE('Trend Month'[Month Sort]) VAR idx = SELECTEDVALUE('Trend Month'[Month Index]) VAR a = [Trend Anchor Sort] VAR ai = IF(ISBLANK(a), BLANK(), LOOKUPVALUE('Trend Month'[Month Index], 'Trend Month'[Month Sort], a)) RETURN IF(ISBLANK(mo), BLANK(), IF(NOT ISBLANK(ai), IF(idx > ai - 12 && idx <= ai, 1), IF(mo IN VALUES('Date'[Year Month Sort]), 1)))",
      "1 for the months a trend chart shows: the 12 months ending at the month chosen in the Month slicer, or, when no single month is chosen, the months of the current selection. Used as a visual filter on the trend charts.",
      fmt="0", hidden=True, folder="Trend window"),
    m(RR, "ARR (trend)",
      "IF([Trend In Window] = 1, CALCULATE([ARR], REMOVEFILTERS('Date'), 'Date'[Year Month Sort] = SELECTEDVALUE('Trend Month'[Month Sort])))",
      "Closing ARR of the month on the trend axis (see Trend In Window).", fmt="€#,##0", folder="Trend charts"),
    m(RR, "ARR (budget) (trend)",
      "IF([Trend In Window] = 1, CALCULATE([ARR (budget)], REMOVEFILTERS('Date'), 'Date'[Year Month Sort] = SELECTEDVALUE('Trend Month'[Month Sort])))",
      "Budget closing ARR of the month on the trend axis.", fmt="€#,##0", folder="Trend charts"),
    m(RR, "MRR (trend)",
      "DIVIDE([ARR (trend)], 12)", "Monthly recurring revenue of the month on the trend axis (tooltip).", fmt="€#,##0", folder="Trend charts"),
    m(RR, "Net Revenue Retention (trend)",
      "IF([Trend In Window] = 1, CALCULATE([Net Revenue Retention (%)], REMOVEFILTERS('Date'), 'Date'[Year Month Sort] = SELECTEDVALUE('Trend Month'[Month Sort])))",
      "Net revenue retention (rolling 12 months) of the month on the trend axis; blank for months with less than 12 months of history.", fmt="0.0%", folder="Trend charts"),
    m(RR, "Gross Revenue Retention (trend)",
      "IF([Trend In Window] = 1, CALCULATE([Gross Revenue Retention (%)], REMOVEFILTERS('Date'), 'Date'[Year Month Sort] = SELECTEDVALUE('Trend Month'[Month Sort])))",
      "Gross revenue retention (rolling 12 months) of the month on the trend axis; blank for months with less than 12 months of history.", fmt="0.0%", folder="Trend charts"),
    m(RR, "ARR Trend Subtitle",
      "VAR a = [Trend Anchor Sort] VAR firstIdx = MINX(FILTER(ALL('Trend Month'), VAR ms = 'Trend Month'[Month Sort] RETURN NOT ISBLANK(CALCULATE([ARR], REMOVEFILTERS('Date'), 'Date'[Year Month Sort] = ms))), 'Trend Month'[Month Index]) VAR ai = IF(ISBLANK(a), BLANK(), LOOKUPVALUE('Trend Month'[Month Index], 'Trend Month'[Month Sort], a)) RETURN \"Closing ARR, EUR M • hover for MRR\" & IF(ISBLANK(a), \"\", \" • 12 months ending \" & LOOKUPVALUE('Trend Month'[Month], 'Trend Month'[Month Sort], a) & IF(ai - 11 < firstIdx, \" (data starts \" & LOOKUPVALUE('Trend Month'[Month], 'Trend Month'[Month Index], firstIdx) & \")\", \"\"))",
      "Subtitle of the ARR trend chart: says which 12 months end at the chosen month.", fmt="@", hidden=True, folder="Trend charts"),
    m(RR, "Retention Chart Subtitle",
      "VAR first = MINX(FILTER(ALL('Trend Month'), VAR ms = 'Trend Month'[Month Sort] RETURN NOT ISBLANK(CALCULATE([Net Revenue Retention (%)], REMOVEFILTERS('Date'), 'Date'[Year Month Sort] = ms))), 'Trend Month'[Month Index]) VAR firstLbl = LOOKUPVALUE('Trend Month'[Month], 'Trend Month'[Month Index], first) VAR a = [Trend Anchor Sort] VAR ai = IF(ISBLANK(a), BLANK(), LOOKUPVALUE('Trend Month'[Month Index], 'Trend Month'[Month Sort], a)) VAR aLbl = LOOKUPVALUE('Trend Month'[Month], 'Trend Month'[Month Sort], a) RETURN IF(ISBLANK(a), \"Rolling 12 months • dashed line = 100% • first month with data: \" & firstLbl, IF(ai < first, \"No retention for \" & aLbl & \": it needs 12 months of history, the first month with data is \" & firstLbl, \"12 months ending \" & aLbl & \" • dashed line = 100%\" & IF(ai - 11 < first, \" • months before \" & firstLbl & \" have no retention (12 months of history needed)\", \"\")))",
      "Subtitle of the two retention charts: the window shown, and why months are missing when the history is too short.",
      fmt="@", hidden=True, folder="Trend charts"),

    # ------------------------------------------------------------------------------------------------ Forecast & Scenarios: 24-month window
    m(DT, "Chart Window 24M",
      "VAR a = [Last Actual Date] VAR d = MAX('Date'[Date]) RETURN IF(d > EOMONTH(a, -12) && d <= EOMONTH(a, 12), 1)",
      "1 for the last 12 actual months and the 12 forecast months after the last actual month. Used as a visual filter on the two history-versus-forecast line charts so they need no scrollbar.",
      fmt="0", hidden=True, folder="Trend window"),

    um(DT, "Forecast Chart Subtitle",
       "\"EUR M per month • last 12 actual months (to \" & [Actuals Through] & \") and the 12 forecast months (from \" & [Forecast Start Label] & \")\"",
       "Chart subtitle on the Forecasting & Scenarios page: the window of the two history-versus-forecast charts (last 12 actual months and the 12 forecast months)."),
    um(DT, "R12M Chart Subtitle",
       "\"Columns = revenue R12M (left axis, EUR M) • line = EBITDA R12M (right axis, own scale), labelled with its margin % (EBITDA R12M ÷ revenue R12M) • \" & [Forecast Start Label] & \" onward = forecast\"",
       "Subtitle of the rolling 12-month chart on the Forecasting & Scenarios page: what the columns, the line and its labels show."),

    # ------------------------------------------------------------------------------------------------ Forecast Versions: highlight the chosen version
    m(FA, "Accuracy Highlight Key",
      "VAR k = [Selected Version Key] VAR n = COUNTROWS(FILTER(ALL('Forecast Accuracy'), 'Forecast Accuracy'[Scenario Key] = k)) RETURN IF(n > 0, k, MAXX(ALL('Forecast Accuracy'), 'Forecast Accuracy'[Scenario Key]))",
      "Key of the version highlighted in the forecast error charts: the version chosen in the Version selector (the newest when none is chosen), or the newest version that has scored months when that one has none yet.",
      fmt="0", hidden=True, folder="Highlight"),
    m(FA, "Accuracy Is Selected Version",
      "SELECTEDVALUE('Scenario'[Scenario Key]) = [Accuracy Highlight Key]",
      "True for the bar of the version highlighted in the forecast error charts (see Accuracy Highlight Key).", fmt="TRUE;TRUE;FALSE", hidden=True, folder="Highlight"),
    dict(kind="calc_table", name="Accuracy Method",
         desc="Disconnected list of the three ways a forecast is scored in the forecast error chart: naive, statistical, published.",
         expr="DATATABLE(\"Method\", STRING, \"Method Order\", INTEGER, {{\"Naive\", 1}, {\"Statistical\", 2}, {\"Published\", 3}})",
         columns=[dict(name="Method", type="String", sort_by="Method Order"), dict(name="Method Order", type="Int64", hidden=True)], datatable=True),
    m(FA, "WAPE by method",
      "SWITCH(SELECTEDVALUE('Accuracy Method'[Method]), \"Naive\", [Naive WAPE], \"Statistical\", [Statistical WAPE], \"Published\", [Version WAPE])",
      "Forecast error (WAPE) of the method of the row of the Accuracy Method list, for the accuracy metric chosen in the slicer.", fmt="0.0%", folder="Highlight"),
    m(FA, "WAPE Version Color",
      "IF([Accuracy Is Selected Version], \"#1E4E8C\", \"#C3CFE2\")",
      "Colour of the bars of one version in the forecast error chart: strong for the version chosen in the Version selector, pale for the others.", fmt="@", hidden=True, folder="Highlight"),
    m(FA, "WAPE Label Color", "IF([Accuracy Is Selected Version], \"#1D2939\", \"#FFFFFF\")",
      "Colour of the data labels in the forecast error chart: dark for the version chosen in the Version selector, white (invisible on the card) for the others, so only one set of numbers is printed.", fmt="@", hidden=True, folder="Highlight"),
    m(FA, "Value Added Bar Color", "IF([Accuracy Is Selected Version], \"#2E9E6B\", \"#C4E5D5\")", "Bar colour of the forecast value added: strong for the chosen version, pale for the others.", fmt="@", hidden=True, folder="Highlight"),
    um(FA, "Accuracy Subtitle",
       "\"Metric: \" & [Accuracy Metric] & \" • strong bar = chosen version\"",
       "Subtitle of the forecast error chart: the accuracy metric in force and how to read the highlight."),

    # ------------------------------------------------------------------------------------------------ Outlook: ARR and cash outlook rebased on the last actual month
    m(FIN, "FYO ARR Drift",
      "VAR k = [Outlook Source Key] VAR la = [Last Actual Date] RETURN IF([FYO Months Remaining] = 0, 0, VAR v = CALCULATE(SUM('Recurring Revenue'[Closing ARR Amount]), REMOVEFILTERS('Scenario'), 'Scenario'[Scenario Key] = k, 'Date'[Date] = la) RETURN IF(ISBLANK(v), 0, CALCULATE([ARR], 'Date'[Date] = la) - v))",
      "How far the actual closing ARR of the last actual month is from what the source had forecast for that month (0 when the source starts after it). Added to the source's later balances, so the outlook starts from the actual position, like the revenue and EBITDA outlooks do.",
      fmt="€#,##0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO Cash Drift",
      "VAR k = [Outlook Source Key] VAR la = [Last Actual Date] RETURN IF([FYO Months Remaining] = 0, 0, VAR v = CALCULATE(SUM('Cash Flow'[Closing Cash Amount]), REMOVEFILTERS('Scenario'), 'Scenario'[Scenario Key] = k, 'Date'[Date] = la) RETURN IF(ISBLANK(v), 0, CALCULATE([Cash Balance], 'Date'[Date] = la) - v))",
      "How far the actual closing cash of the last actual month is from what the source had forecast for that month (0 when the source starts after it). Added to the source's later balances.",
      fmt="€#,##0", hidden=True, folder="Full-year outlook"),
    um(FIN, "FYO ARR Outlook",
       "VAR fye = [Outlook FY End] VAR k = [Outlook Source Key] RETURN IF([FYO Months Remaining] = 0, CALCULATE([ARR], 'Date'[Date] = fye), IF([FYO Covered] = 1, CALCULATE(SUM('Recurring Revenue'[Closing ARR Amount]), REMOVEFILTERS('Scenario'), 'Scenario'[Scenario Key] = k, 'Date'[Date] = fye) + [FYO ARR Drift]))",
       "Closing ARR at the end of the fiscal year: the actual when the year has ended, otherwise the source's forecast balance moved onto the actual position of the last actual month (actual ARR plus the source's forecast movements for the remaining months)."),
    um(FIN, "FYO Cash Outlook",
       "VAR fye = [Outlook FY End] VAR k = [Outlook Source Key] RETURN IF([FYO Months Remaining] = 0, CALCULATE([Cash Balance], 'Date'[Date] = fye), IF([FYO Covered] = 1, CALCULATE(SUM('Cash Flow'[Closing Cash Amount]), REMOVEFILTERS('Scenario'), 'Scenario'[Scenario Key] = k, 'Date'[Date] = fye) + [FYO Cash Drift]))",
       "Closing cash at the end of the fiscal year: the actual when the year has ended, otherwise the source's forecast balance moved onto the actual position of the last actual month (actual cash plus the source's forecast cash flows for the remaining months)."),
    um(FIN, "FYO Phase Forecast",
       "VAR d = MAX('Date'[Date]) VAR inFY = NOT ISBLANK(d) && d >= [Outlook FY Start] && d <= [Outlook FY End] RETURN IF(inFY && d > [Last Actual Date] && [FYO Covered] = 1, SWITCH([Chart Metric Name], \"Revenue\", [Outlook Revenue], \"EBITDA\", [Outlook EBITDA], \"ARR\", [Outlook ARR] + [FYO ARR Drift], \"Cash\", [Outlook Closing Cash] + [FYO Cash Drift]))",
       "Monthly phasing: forecast of the source for the months after the last actual month (lighter columns). ARR and cash balances start from the actual position of the last actual month."),
    um(FIN, "FYO Phase Month Outlook",
       "VAR d = MAX('Date'[Date]) VAR inFY = NOT ISBLANK(d) && d >= [Outlook FY Start] && d <= [Outlook FY End] RETURN IF(inFY, IF(d <= [Last Actual Date], SWITCH([Chart Metric Name], \"Revenue\", [Revenue], \"EBITDA\", [EBITDA], \"ARR\", [ARR], \"Cash\", [Cash Balance]), IF([FYO Covered] = 1, SWITCH([Chart Metric Name], \"Revenue\", [Outlook Revenue], \"EBITDA\", [Outlook EBITDA], \"ARR\", [Outlook ARR] + [FYO ARR Drift], \"Cash\", [Outlook Closing Cash] + [FYO Cash Drift]))))",
       "Actual or forecast of the month (building block of the cumulative line). ARR and cash balances start from the actual position of the last actual month."),

    # ------------------------------------------------------------------------------------------------ Outlook Drivers: ARR gap bridge from zero
    dict(kind="calc_table", name="ARR Gap Bridge Step",
         desc="Disconnected steps of the ARR gap bridge on the Outlook Drivers page (the gap to budget, built up from zero).",
         expr="DATATABLE(\"ARR Gap Bridge Step\", STRING, \"ARR Gap Bridge Step Order\", INTEGER, {{\"Opening gap\", 1}, {\"New business\", 2}, {\"Expansion\", 3}, {\"Contraction\", 4}, {\"Churn\", 5}, {\"Total ARR gap\", 6}})",
         columns=[dict(name="ARR Gap Bridge Step", type="String", sort_by="ARR Gap Bridge Step Order"), dict(name="ARR Gap Bridge Step Order", type="Int64", hidden=True)],
         datatable=True),
    m(FIN, "FYO ARRG Step Delta",
      "VAR step = SELECTEDVALUE(" + BRS + ") VAR fys = [Outlook FY Start] VAR fye = [Outlook FY End] "
      "VAR bnb = CALCULATE(SUM('Recurring Revenue'[New Business ARR Amount]), REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = \"Budget\", DATESBETWEEN('Date'[Date], fys, fye)) "
      "VAR bex = CALCULATE(SUM('Recurring Revenue'[Expansion ARR Amount]), REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = \"Budget\", DATESBETWEEN('Date'[Date], fys, fye)) "
      "VAR bco = CALCULATE(SUM('Recurring Revenue'[Contraction ARR Amount]), REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = \"Budget\", DATESBETWEEN('Date'[Date], fys, fye)) "
      "VAR bch = CALCULATE(SUM('Recurring Revenue'[Churned ARR Amount]), REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = \"Budget\", DATESBETWEEN('Date'[Date], fys, fye)) "
      "VAR bop = CALCULATE([ARR (budget)], 'Date'[Date] = EOMONTH(fys, -1)) "
      "RETURN SWITCH(step, \"Opening gap\", [FYO ARR Opening Outlook] - bop, \"New business\", [FYO ARR New business Outlook] - bnb, \"Expansion\", [FYO ARR Expansion Outlook] - bex, \"Contraction\", [FYO ARR Contraction Outlook] + bco, \"Churn\", [FYO ARR Churn Outlook] + bch)",
      "Gap to budget of one step of the ARR bridge: the opening ARR gap carried in from the prior fiscal year, then outlook minus budget for new business, expansion, contraction and churn (negative = worse than budget).",
      fmt="+€#,##0;-€#,##0;€0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Level",
      "VAR o = " + STEP_ORDER + " RETURN IF(ISBLANK([FYO ARR Outlook]), BLANK(), IF(o = 6, [FYO ARR Outlook] - [FYO ARR Budget FY], SUMX(FILTER(ALL(" + BR + "), " + BRO + " <= o), VAR cur = " + BRO + " RETURN CALCULATE([FYO ARRG Step Delta], REMOVEFILTERS(" + BR + "), " + BRO + " = cur))))",
      "Running total of the ARR gap after the step. The last step (Total ARR gap) is the outlook closing ARR minus the full-year budget closing ARR, computed on its own, so the bridge can be checked against it.",
      fmt="+€#,##0;-€#,##0;€0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Hi",
      "VAR o = " + STEP_ORDER + " VAR l1 = [FYO ARRG Level] VAR l0 = IF(o = 6, 0, l1 - [FYO ARRG Step Delta]) RETURN IF(ISBLANK(l1), BLANK(), MAX(l0, l1))",
      "Upper end of the bar of the step (the higher of the running totals before and after it; a total bar starts at 0).", fmt="€#,##0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Lo",
      "VAR o = " + STEP_ORDER + " VAR l1 = [FYO ARRG Level] VAR l0 = IF(o = 6, 0, l1 - [FYO ARRG Step Delta]) RETURN IF(ISBLANK(l1), BLANK(), MIN(l0, l1))",
      "Lower end of the bar of the step.", fmt="€#,##0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Base",
      "VAR o = " + STEP_ORDER + " VAR hi = [FYO ARRG Hi] VAR lo = [FYO ARRG Lo] RETURN IF(ISBLANK(hi), BLANK(), IF(o = 6, 0, IF(hi <= 0, hi, IF(lo >= 0, lo, 0))))",
      "Invisible part under (or over) the floating bar of a step, so the bar sits at its running total.", fmt="€#,##0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Total",
      "IF(" + STEP_ORDER + " = 6, [FYO ARRG Level])",
      "Bar of the last step: the total ARR gap, drawn from 0.", fmt="€#,##0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Up Neg",
      "VAR o = " + STEP_ORDER + " VAR hi = [FYO ARRG Hi] VAR lo = [FYO ARRG Lo] RETURN IF(o < 6 && [FYO ARRG Step Delta] > 0, IF(hi <= 0, lo - hi, IF(lo < 0, lo, BLANK())))",
      "Part of an improving step (better than budget) that lies below zero.", fmt="€#,##0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Up Pos",
      "VAR o = " + STEP_ORDER + " VAR hi = [FYO ARRG Hi] VAR lo = [FYO ARRG Lo] RETURN IF(o < 6 && [FYO ARRG Step Delta] > 0, IF(lo >= 0, hi - lo, IF(hi > 0, hi, BLANK())))",
      "Part of an improving step (better than budget) that lies above zero.", fmt="€#,##0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Down Neg",
      "VAR o = " + STEP_ORDER + " VAR hi = [FYO ARRG Hi] VAR lo = [FYO ARRG Lo] RETURN IF(o < 6 && [FYO ARRG Step Delta] < 0, IF(hi <= 0, lo - hi, IF(lo < 0, lo, BLANK())))",
      "Part of a worsening step (worse than budget) that lies below zero.", fmt="€#,##0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Down Pos",
      "VAR o = " + STEP_ORDER + " VAR hi = [FYO ARRG Hi] VAR lo = [FYO ARRG Lo] RETURN IF(o < 6 && [FYO ARRG Step Delta] < 0, IF(lo >= 0, hi - lo, IF(hi > 0, hi, BLANK())))",
      "Part of a worsening step (worse than budget) that lies above zero.", fmt="€#,##0", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Label Pos",
      "[FYO ARRG Hi]",
      "Invisible line at the upper end of every bar; its data labels print the step's gap in EUR k (dynamic format string).",
      fmt=None, hidden=True, folder="Full-year outlook",
      fmt_expr="VAR o = " + STEP_ORDER + " VAR v = IF(o = 6, [FYO ARRG Level], [FYO ARRG Step Delta]) VAR txt = FORMAT(v / 1000, \"+€#,##0;-€#,##0;€0\") & \"k\" RETURN IF(ISBLANK(v), \"0\", \"\"\"\" & txt & \"\"\"\" & \";\" & \"\"\"\" & txt & \"\"\"\")"),
    m(FIN, "FYO ARRG Check",
      "IF(ISBLANK([FYO ARR Outlook]), BLANK(), CALCULATE([FYO ARRG Level], REMOVEFILTERS(" + BR + "), " + BRO + " = 5) - CALCULATE([FYO ARRG Level], REMOVEFILTERS(" + BR + "), " + BRO + " = 6))",
      "Control: the running total after the five steps minus the total ARR gap (must be 0).", fmt="€#,##0.00", hidden=True, folder="Full-year outlook"),
    m(FIN, "FYO ARRG Subtitle",
      "IF(ISBLANK([FYO ARR Outlook]), \"no outlook from this source for the chosen fiscal year\", \"ARR only • EUR k • step = outlook movement minus budget movement • red = worse than budget\" & IF([FYO Months Remaining] > 0, \" • \" & [FYO Rebase Note], \"\"))",
      "Subtitle of the ARR gap bridge.", fmt="@", hidden=True, folder="Full-year outlook"),

    # old ARR waterfall (bars started at EUR 32M, did not close for older versions): replaced by the gap bridge
    *[dm(FIN, n) for n in ["FYO ARRW Total", "FYO ARRW Base", "FYO ARRW Increase", "FYO ARRW Decrease", "FYO ARRW Step Value", "FYO ARRW Label Pos", "FYO ARRW Check", "FYO ARRW Subtitle"]],
    *[dm(FIN, n) for n in ["Total Costs (12m)", "Gross Margin (12m)", "Gross Margin (budget) (12m)", "EBITDA Margin (12m)", "EBITDA Margin (budget) (12m)"]],
    *[dm(DT, n) for n in ["Trend In Window 12M", "Trend Anchor Month", "Trend Window Text"]],
    *[dm(FA, n) for n in ["Naive Bar Color", "Statistical Bar Color", "Published Bar Color", "WAPE Bar Color"]],
    dict(kind="delete_table", name="ARR Gap Step"),
]


# ================================================================================================================ review round 3: cash gap bridge, 12-month windows
CF = "'Cash Flow'"
CBR = "'Cash Gap Bridge Step'"


def _comp(col, key):
    """actual to date, the source's remaining months, and the full-year budget of one cash flow component (EUR, as stored)"""
    a = f"VAR act{key} = CALCULATE(SUM({CF}[{col}]), REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = \"Actual\", DATESBETWEEN('Date'[Date], fys, t)) "
    r = (f"VAR rem{key} = IF([FYO Months Remaining] = 0, 0, IF([FYO Covered] = 1, CALCULATE(SUM({CF}[{col}]), REMOVEFILTERS('Scenario'), "
         f"'Scenario'[Scenario Key] = k, DATESBETWEEN('Date'[Date], rs, fye)))) ")
    b = f"VAR bud{key} = CALCULATE(SUM({CF}[{col}]), REMOVEFILTERS('Scenario'), 'Scenario'[Scenario] = \"Budget\", DATESBETWEEN('Date'[Date], fys, fye)) "
    return a + r + b


CASH_STEP_DELTA = (
    "VAR step = SELECTEDVALUE(" + CBR + "[Cash Gap Bridge Step]) VAR fys = [Outlook FY Start] VAR fye = [Outlook FY End] VAR t = [FYO Through] "
    "VAR k = [Outlook Source Key] VAR rs = EOMONTH([Last Actual Date], 1) VAR op = EOMONTH(fys, -1) "
    + _comp("EBITDA Amount", "E") + _comp("Cash Taxes Amount", "T") + _comp("Interest Income Amount", "I")
    + _comp("Working Capital Change Amount", "W") + _comp("Capital Expenditure Amount", "C")
    + "RETURN SWITCH(step, \"Opening gap\", CALCULATE([Cash Balance], 'Date'[Date] = op) - CALCULATE([Cash Balance (budget)], 'Date'[Date] = op), "
      "\"EBITDA\", IF(ISBLANK(remE), BLANK(), actE + remE - budE), \"Taxes\", IF(ISBLANK(remT), BLANK(), actT + remT - budT), \"Interest\", IF(ISBLANK(remI), BLANK(), actI + remI - budI), "
      "\"Working capital\", IF(ISBLANK(remW), BLANK(), actW + remW - budW), \"Capex\", IF(ISBLANK(remC), BLANK(), -((actC + remC) - budC)))")


def _cash_bridge_changes():
    out = [
        dict(kind="calc_table", name="Cash Gap Bridge Step",
             desc="Disconnected steps of the cash gap bridge on the Outlook Drivers page (the gap to budget, built up from zero).",
             expr="DATATABLE(\"Cash Gap Bridge Step\", STRING, \"Cash Gap Bridge Step Order\", INTEGER, {{\"Opening gap\", 1}, {\"EBITDA\", 2}, {\"Taxes\", 3}, {\"Interest\", 4}, {\"Working capital\", 5}, {\"Capex\", 6}, {\"Total cash gap\", 7}})",
             columns=[dict(name="Cash Gap Bridge Step", type="String", sort_by="Cash Gap Bridge Step Order"), dict(name="Cash Gap Bridge Step Order", type="Int64", hidden=True)],
             datatable=True),
        m(FIN, "FYO CASHG Step Delta", CASH_STEP_DELTA,
          "Gap to budget of one step of the cash bridge: the opening cash gap carried in from the prior fiscal year, then (actual to date + the source's remaining months) minus the budget for EBITDA, cash taxes, interest income, change in working capital and capital expenditure (negative = worse than budget; taxes and capex as cash outflows).",
          fmt="+€#,##0;-€#,##0;€0", hidden=True, folder="Full-year outlook"),
    ]
    for c in CHANGES:
        nm = c.get("name", "")
        if c["kind"] != "measure" or not nm.startswith("FYO ARRG ") or nm in ("FYO ARRG Step Delta", "FYO ARRG Subtitle"):
            continue
        d = dict(c)
        rep = [("'ARR Gap Bridge Step'[ARR Gap Bridge Step Order]", CBR + "[Cash Gap Bridge Step Order]"), ("'ARR Gap Bridge Step'", CBR), ("FYO ARRG", "FYO CASHG"),
               ("[FYO ARR Outlook] - [FYO ARR Budget FY]", "[FYO Cash Outlook] - [FYO Cash Budget FY]"), ("ISBLANK([FYO ARR Outlook])", "ISBLANK([FYO Cash Outlook])"),
               ("o = 6", "o = 7"), ("o < 6", "o < 7"), (" = 6)", " = 7)"), (" = 6, ", " = 7, "), (" = 5", " = 6")]
        for k_ in ("expr", "fmt_expr"):
            if d.get(k_):
                for a_, b_ in rep:
                    d[k_] = d[k_].replace(a_, b_)
        d["name"] = nm.replace("FYO ARRG", "FYO CASHG")
        d["desc"] = d["desc"].replace("ARR", "cash")
        out.append(d)
    out.append(m(FIN, "FYO CASHG Subtitle",
                 "IF(ISBLANK([FYO Cash Outlook]), \"no outlook from this source for the chosen fiscal year\", \"Cash only • EUR k • step = outlook flow minus budget flow • red = worse than budget\" & IF([FYO Months Remaining] > 0, \" • \" & [FYO Rebase Note], \"\"))",
                 "Subtitle of the cash gap bridge.", fmt="@", hidden=True, folder="Full-year outlook"))
    return out


def _tm(name, base, desc, fmt, win="Trend In Window", table=FIN, folder="Trend charts"):
    return m(table, name, f"IF([{win}] = 1, CALCULATE({base}, REMOVEFILTERS('Date'), 'Date'[Year Month Sort] = SELECTEDVALUE('Trend Month'[Month Sort])))", desc, fmt=fmt, folder=folder)


def _sel(name, base, desc, fmt):
    return m(FIN, name, f"IF([Trend Selected Month] = 1, {base})", desc, fmt=fmt, folder="Trend charts")


def _trend_changes():
    return [
        # the window measures
        m(DT, "Trend Selected Month",
          "VAR a = IF(COUNTROWS(VALUES('Date'[Year Month Sort])) = 1, MAX('Date'[Year Month Sort])) RETURN IF(NOT ISBLANK(a) && SELECTEDVALUE('Trend Month'[Month Sort]) = a, 1)",
          "1 for the month on the trend axis that is the single month chosen in the Month slicer (the highlighted month), otherwise blank.", fmt="0", hidden=True, folder="Trend window"),
        m(DT, "Trend Window Text (selection)",
          "VAR a = [Trend Anchor Sort] RETURN IF(ISBLANK(a), \"all months of the selection\", \"12 months ending \" & LOOKUPVALUE('Trend Month'[Month], 'Trend Month'[Month Sort], a))",
          "Text for the subtitle of a trend chart that shows all months of the selection, or the 12 months ending at the chosen month.", fmt="@", hidden=True, folder="Trend window"),
        # windowed measures: months of the selection, or the 12 months ending at the chosen month
        _tm("Revenue (trend)", "[Revenue]", "Revenue of the month on the trend axis (see Trend In Window).", "€#,##0"),
        _tm("Revenue (budget) (trend)", "[Revenue (budget)]", "Budget revenue of the month on the trend axis.", "€#,##0"),
        _tm("Revenue (ly) (trend)", "[Revenue (ly)]", "Revenue of the same month one year earlier, for the month on the trend axis.", "€#,##0"),
        _tm("EBITDA (trend)", "[EBITDA]", "EBITDA of the month on the trend axis.", "€#,##0"),
        _tm("EBITDA (budget) (trend)", "[EBITDA (budget)]", "Budget EBITDA of the month on the trend axis.", "€#,##0"),
        _tm("EBITDA variance to budget (trend)", "[EBITDA variance to budget]", "EBITDA minus budget of the month on the trend axis (tooltip).", "+€#,##0;-€#,##0;€0"),
        _tm("EBITDA variance to budget (%) (trend)", "[EBITDA variance to budget (%)]", "EBITDA variance in percent of budget, for the month on the trend axis (tooltip).", "+0.0%;-0.0%;0.0%"),
        _tm("Total Costs (trend)", "CALCULATE([Actual Amount], KEEPFILTERS('Account'[Account Group] <> \"Revenue\"))", "Total costs of the month on the trend axis.", "€#,##0"),
        _tm("Total Costs (budget) (trend)", "CALCULATE([Budget Amount], KEEPFILTERS('Account'[Account Group] <> \"Revenue\"))", "Budget total costs of the month on the trend axis.", "€#,##0"),
        # P&L Analysis: always the 12 months ending at the chosen month (or at the last actual month)
        _tm("Gross Margin (trend)", "[Gross Margin (%)]", "Gross margin of the month on the trend axis.", "0.0%"),
        _tm("Gross Margin (budget) (trend)", "[Gross Margin (budget) (%)]", "Budget gross margin of the month on the trend axis.", "0.0%"),
        _tm("EBITDA Margin (trend)", "[EBITDA Margin (%)]", "EBITDA margin of the month on the trend axis.", "0.0%"),
        _tm("EBITDA Margin (budget) (trend)", "[EBITDA Margin (budget) (%)]", "Budget EBITDA margin of the month on the trend axis.", "0.0%"),
        _sel("Total Costs (selected month)", "[Total Costs (trend)]", "Total costs of the month chosen in the Month slicer, blank for every other month: draws the marker of the chosen month.", "€#,##0"),
        _sel("Gross Margin (selected month)", "[Gross Margin (trend)]", "Gross margin of the chosen month only (marker).", "0.0%"),
        _sel("EBITDA Margin (selected month)", "[EBITDA Margin (trend)]", "EBITDA margin of the chosen month only (marker).", "0.0%"),
        m(FIN, "P&L Cost Structure Subtitle", "\"Total cost by P&L section, EUR M per month • \" & [Trend Window Text (selection)] & \" • gold marker = chosen month • not affected by Period basis\"",
          "Subtitle of the monthly cost structure chart of P&L Analysis: the months shown.", fmt="@", hidden=True, folder="Trend charts"),
        m(FIN, "P&L Margin Subtitle", "\"% of revenue • solid = actual, dashed = budget, gold marker = chosen month • \" & [Trend Window Text (selection)] & \" • not affected by Period basis\"",
          "Subtitle of the two margin charts of P&L Analysis: the months shown.", fmt="@", hidden=True, folder="Trend charts"),
        m(FIN, "Exec Revenue Trend Subtitle", "\"EUR M per month • \" & [Trend Window Text (selection)]", "Subtitle of the revenue trend chart of the Executive Overview.", fmt="@", hidden=True, folder="Trend charts"),
        m(FIN, "Exec EBITDA Trend Subtitle", "\"EUR M per month • hover a month for actual, budget and variance • \" & [Trend Window Text (selection)]",
          "Subtitle of the EBITDA by month chart of the Executive Overview.", fmt="@", hidden=True, folder="Trend charts"),
        m(FIN, "Cost Trend Subtitle", "\"Total cost by P&L section, EUR M per month • \" & [Trend Window Text (selection)]", "Subtitle of the cost structure trend chart of Cost & Profitability.", fmt="@", hidden=True, folder="Trend charts"),
        m(FIN, "Account Monthly Subtitle", "\"EUR thousands per month • \" & [Trend Window Text (selection)]", "Subtitle of the monthly cost chart of the Account detail page.", fmt="@", hidden=True, folder="Trend charts"),
        # the gap-by-month chart has no legend any more (a legend entry without a line is misleading): its subtitle says what the colours and the line mean
        um(FIN, "FYO Gap By Month Subtitle",
           "IF([Chart Metric Name] = \"ARR\", \"Month-end balance vs budget, EUR k • green above, red below • no running total\", \"Columns: gap of the month, EUR k, green = above budget, red = below • line: cumulative gap (right axis)\")",
           "Subtitle of the gap-by-month chart: what the colours and the line mean (a balance has no running total)."),
    ]


ROUND3 = _cash_bridge_changes() + _trend_changes()      # review round 3 additions (the number check can define them as query measures before they are in a model)
CHANGES += ROUND3


# ============================================================================================================ TMSL emitter (live model)
def existing_props(table, name):
    """formatString / displayFolder / isHidden of an existing measure, read from its TMDL block (a replace must not lose them)."""
    text, _ = read(os.path.join(TABLES, table + ".tmdl"))
    text = text.replace("\r\n", "\n")
    mm = re.search(r"^\tmeasure " + re.escape(q(name)) + r" =[^\n]*\n((?:\t\t[^\n]*\n)*)", text, re.M)
    props = {}
    if mm:
        for ln in mm.group(1).split("\n"):
            ln = ln.strip()
            if ln.startswith("formatString:"):
                props["formatString"] = ln.split(":", 1)[1].strip()
            elif ln.startswith("displayFolder:"):
                props["displayFolder"] = ln.split(":", 1)[1].strip()
            elif ln == "isHidden":
                props["isHidden"] = True
    return props


def tmsl_commands(phase):
    """Table commands only (TMSL cannot address one measure): phase 'create' = new calculated tables (+ calculate), 'delete' = tables to drop."""
    cmds = []
    db = "__DB__"
    for c in CHANGES:
        if phase == "create" and c["kind"] == "calc_table":
            cols = []
            for col in c["columns"]:
                d = {"name": col["name"], "dataType": col["type"].lower(), "type": "calculatedTableColumn", "sourceColumn": col["name"], "summarizeBy": "none"}
                if col.get("hidden"):
                    d["isHidden"] = True
                if col.get("sort_by"):
                    d["sortByColumn"] = col["sort_by"]
                cols.append(d)
            cmds.append({"createOrReplace": {"object": {"database": db, "table": c["name"]},
                                              "table": {"name": c["name"], "description": c["desc"], "columns": cols,
                                                        "partitions": [{"name": c["name"], "mode": "import", "source": {"type": "calculated", "expression": c["expr"]}}]}}})
            cmds.append({"refresh": {"type": "calculate", "objects": [{"database": db, "table": c["name"]}]}})
        elif phase == "delete" and c["kind"] == "delete_table":
            cmds.append({"delete": {"object": {"database": db, "table": c["name"]}}})
    return cmds


def mcp_measures():
    """The measure changes in the shape of the modeling tools (measure_operations Create / Update / Delete)."""
    create, update, delete = [], [], []
    for c in CHANGES:
        if c["kind"] == "measure":
            d = {"name": c["name"], "tableName": c["table"], "expression": c["expr"], "description": c["desc"]}
            if c.get("fmt"):
                d["formatString"] = c["fmt"]
            if c.get("hidden"):
                d["isHidden"] = True
            if c.get("folder"):
                d["displayFolder"] = c["folder"]
            if c.get("fmt_expr"):
                d["formatStringExpression"] = c["fmt_expr"]
            create.append(d)
        elif c["kind"] == "update_measure":
            update.append({"name": c["name"], "tableName": c["table"], "expression": c["expr"], "description": c["desc"]})
        elif c["kind"] == "delete_measure":
            delete.append({"name": c["name"], "tableName": c["table"]})
    return {"create": create, "update": update, "delete": delete}


# ============================================================================================================ TMDL writer
def q(name):
    return "'" + name.replace("'", "''") + "'" if re.search(r"[^A-Za-z0-9_]", name) else name


def new_tag():
    return str(uuid.uuid4())


def measure_block(c):
    lines = []
    lines.append(f"\t/// {c['desc']}")
    lines.append(f"\tmeasure {q(c['name'])} = {c['expr']}")
    if c.get("fmt"):
        lines.append(f"\t\tformatString: {c['fmt']}")
    if c.get("hidden"):
        lines.append("\t\tisHidden")
    if c.get("folder"):
        lines.append(f"\t\tdisplayFolder: {c['folder']}")
    lines.append(f"\t\tlineageTag: {new_tag()}")
    if c.get("fmt_expr"):
        lines.append("")
        lines.append(f"\t\tformatStringDefinition = {c['fmt_expr']}")
    return "\n".join(lines) + "\n"


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        t = f.read()
    return t, ("\r\n" if "\r\n" in t else "\n")


def write(path, text, nl):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace("\r\n", "\n").replace("\n", nl))


def split_blocks(text):
    """Split a table file into (header, [blocks]); a block starts at a tab-indented /// or measure/column/partition line."""
    parts = re.split(r"\n(?=\t(?:///|measure |column |partition ))", text.replace("\r\n", "\n"))
    return parts[0], parts[1:]


def block_measure_name(b):
    mm = re.search(r"^\tmeasure (.+?) =", b, re.M)
    return mm.group(1).strip("'").replace("''", "'") if mm else None


def apply_tmdl():
    for c in CHANGES:
        k = c["kind"]
        if k in ("measure", "update_measure", "delete_measure"):
            path = os.path.join(TABLES, c["table"] + ".tmdl")
            text, nl = read(path)
            head, blocks = split_blocks(text)
            # a leading '///' line belongs to the measure that follows it, so blocks starting with /// are glued to the next block
            merged, pend = [], None
            for b in blocks:
                if all(ln.startswith("\t///") for ln in b.split("\n") if ln.strip()):
                    pend = b
                    continue
                merged.append((pend + "\n" + b) if pend else b)
                pend = None
            blocks = merged
            idx = next((i for i, b in enumerate(blocks) if block_measure_name(b) == c["name"]), None)
            if k == "measure":
                nb = measure_block(c).rstrip("\n") + "\n"
                if idx is not None:   # already there (a re-run): replace the block, keep its lineage tag
                    tag = re.search(r"lineageTag: (\S+)", blocks[idx])
                    if tag:
                        nb = re.sub(r"lineageTag: \S+", lambda _: "lineageTag: " + tag.group(1), nb, count=1)
                    blocks[idx] = nb
                else:
                    last_measure = max(i for i, b in enumerate(blocks) if block_measure_name(b))
                    blocks.insert(last_measure + 1, nb)
            elif k == "update_measure":
                if idx is None:
                    raise SystemExit(f"measure not found: {c['name']}")
                b = blocks[idx]
                b = re.sub(r"^\t///[^\n]*\n", "", b)                       # drop old description
                b = re.sub(r"^(\tmeasure [^\n]*? = )[^\n]*$", lambda mo: mo.group(1) + c["expr"], b, count=1, flags=re.M)
                b = f"\t/// {c['desc']}\n" + b
                blocks[idx] = b
            else:
                if idx is None:
                    print("  (already gone)", c["name"])
                    continue
                del blocks[idx]
            out = head + "\n" + "\n".join(x.rstrip("\n") + "\n" for x in blocks)
            write(path, re.sub(r"\n{3,}", "\n\n", out).rstrip("\n") + "\n", nl)
        elif k == "calc_table":
            path = os.path.join(TABLES, c["name"] + ".tmdl")
            lines = [f"/// {c['desc']}", f"table {q(c['name'])}", f"\tlineageTag: {new_tag()}", ""]
            for col in c["columns"]:
                lines.append(f"\tcolumn {q(col['name'])}")
                if col.get("hidden"):
                    lines.append("\t\tisHidden")
                lines.append(f"\t\tlineageTag: {new_tag()}")
                lines.append("\t\tsummarizeBy: none")
                lines.append("\t\tisNameInferred")
                lines.append(f"\t\tsourceColumn: [{col['name']}]")
                if col.get("sort_by"):
                    lines.append(f"\t\tsortByColumn: {q(col['sort_by'])}")
                lines.append("")
            lines.append(f"\tpartition {q(c['name'])} = calculated")
            lines.append(f"\t\tsource = {c['expr']}")
            write(path, "\n".join(lines) + "\n", "\r\n")
            mp = os.path.join(DEFN, "model.tmdl")
            mt, mnl = read(mp)
            ref = f"ref table {q(c['name'])}"
            if ref not in mt:
                mt = mt.replace("ref table 'Outlook Expand'", "ref table 'Outlook Expand'" + mnl + ref, 1)
                write(mp, mt, mnl)
        elif k == "delete_table":
            path = os.path.join(TABLES, c["name"] + ".tmdl")
            if os.path.exists(path):
                os.remove(path)
            mp = os.path.join(DEFN, "model.tmdl")
            mt, mnl = read(mp)
            mt = re.sub(r"ref table " + re.escape(q(c["name"])) + r"\r?\n", "", mt)
            write(mp, mt, mnl)


def _round4_changes():
    """Owner decisions after the click-through: the ARR and cash outlooks start from the last actual position (said in every affected subtitle), and the
    labels of the forecast error chart print only for the chosen version."""
    return [
        m(FIN, "FYO Rebase Note",
          "IF([FYO Months Remaining] = 0, \"\", \"outlook starts from the \" & [Actuals Through] & \" actual\")",
          "Short note for the subtitles of the ARR and cash outlooks: they start from the actual position of the last actual month (empty when the fiscal year is finished).",
          fmt="@", hidden=True, folder="Full-year outlook"),
        m(FIN, "FYO Tiles Note",
          "IF([FYO Months Remaining] = 0, \"Finished fiscal year: every value is an actual\", \"Revenue and EBITDA = actuals to date + the source's forecast for the remaining months • ARR and cash = the actual position of \" & [Actuals Through] & \" + the source's forecast movements\")",
          "Line under the four outlook tiles: how each outlook is built, including the rebasing of ARR and cash on the last actual position.",
          fmt="@", hidden=True, folder="Full-year outlook"),
        m(FIN, "FYO Phasing Subtitle",
          "\"Solid = actual • lighter = forecast • dashed line = budget • metric from the slicer above\" & IF(AND([Chart Metric Name] IN {\"ARR\", \"Cash\"}, [FYO Months Remaining] > 0), \" • \" & [FYO Rebase Note], \"\")",
          "Subtitle of the monthly phasing chart; for ARR and cash it says the forecast balances start from the last actual position.",
          fmt="@", hidden=True, folder="Full-year outlook"),
        um(FIN, "FYO Gap By Month Subtitle",
           "IF([Chart Metric Name] = \"ARR\", \"Month-end balance vs budget, EUR k • green above, red below • no running total\" & IF([FYO Months Remaining] > 0, \" • \" & [FYO Rebase Note], \"\"), \"Columns: gap of the month, EUR k, green = above budget, red = below • line: cumulative gap (right axis)\")",
           "Subtitle of the gap-by-month chart: what the colours and the line mean (a balance has no running total); for ARR it says the outlook starts from the last actual position."),
        um(FIN, "FYO Gap Split Subtitle",
           "IF([Chart Metric Name] = \"Cash\", \"Cash is held at company level: no split by region or product\", \"Outlook minus full-year budget, EUR k and % of budget • green = above budget, red = below\" & IF(AND([Chart Metric Name] = \"ARR\", [FYO Months Remaining] > 0), \" • \" & [FYO Rebase Note], \"\"))",
           "Subtitle of the region and product gap charts; for ARR it says the outlook starts from the last actual position."),
        # forecast error chart: only the chosen version prints its numbers (the others had white labels that overlapped); the axis keeps its normal format
        m(FA, "WAPE by method",
          "SWITCH(SELECTEDVALUE('Accuracy Method'[Method]), \"Naive\", [Naive WAPE], \"Statistical\", [Statistical WAPE], \"Published\", [Version WAPE])",
          "Forecast error (WAPE) of the method of the row of the Accuracy Method list, for the accuracy metric chosen in the slicer. Its number format hides the label of every version except the chosen one.",
          fmt=None, folder="Highlight",
          fmt_expr="IF(ISINSCOPE('Scenario'[Scenario]) && NOT [Accuracy Is Selected Version], \";;;\", \"0.0%\")"),
    ]


ROUND4 = _round4_changes()
CHANGES += ROUND4


# ---- review round 4b: a Quarter slicer; EBITDA (Executive) and Cost structure (P&L) switch to quarters when a quarter is chosen
AXG, AXS, AXI = "SELECTEDVALUE('Trend Axis'[Grain])", "SELECTEDVALUE('Trend Axis'[Sort])", "SELECTEDVALUE('Trend Axis'[Index])"


def _ax(name, base, desc, fmt):
    """A measure of the month or quarter on the combined axis: one month, or the actual months of one quarter (so a part quarter compares like with like)."""
    return m(FIN, name,
             f"IF([Trend Axis In View] = 1, IF({AXG} = \"Month\", CALCULATE({base}, REMOVEFILTERS('Date'), 'Date'[Year Month Sort] = {AXS}), "
             f"CALCULATE({base}, REMOVEFILTERS('Date'), 'Date'[Period Type] = \"Actual\", 'Date'[Fiscal Year Quarter Sort] = {AXS})))",
             desc, fmt=fmt, folder="Trend charts")


def _round5_changes():
    return [
        dict(kind="calc_table", name="Trend Axis",
             desc="Disconnected axis with every month and every fiscal quarter (Grain = Month or Quarter). EBITDA on the Executive Overview and the cost structure on P&L Analysis use it: months normally, quarters when a quarter is chosen in the Quarter slicer.",
             expr="VAR mo = SUMMARIZE('Date', 'Date'[Year Month], 'Date'[Year Month Sort]) VAR qu = SUMMARIZE('Date', 'Date'[Fiscal Year Quarter Label], 'Date'[Fiscal Year Quarter Sort]) RETURN UNION(SELECTCOLUMNS(mo, \"Label\", [Year Month], \"Sort\", [Year Month Sort], \"Grain\", \"Month\", \"Index\", VAR s = [Year Month Sort] RETURN COUNTROWS(FILTER(mo, [Year Month Sort] <= s))), SELECTCOLUMNS(qu, \"Label\", [Fiscal Year Quarter Label], \"Sort\", [Fiscal Year Quarter Sort], \"Grain\", \"Quarter\", \"Index\", VAR s = [Fiscal Year Quarter Sort] RETURN COUNTROWS(FILTER(qu, [Fiscal Year Quarter Sort] <= s))))",
             columns=[dict(name="Label", type="String", sort_by="Sort"), dict(name="Sort", type="Int64", hidden=True), dict(name="Grain", type="String", hidden=True),
                      dict(name="Index", type="Int64", hidden=True)]),
        m(DT, "Trend Quarter Mode",
          "IF(ISFILTERED('Date'[Fiscal Year Quarter]) && NOT (ISFILTERED('Date'[Year Month]) || ISFILTERED('Date'[Year Month Sort])), 1)",
          "1 when a quarter is chosen in the Quarter slicer and no month is chosen: the quarter charts then show the history by quarter up to that quarter.", fmt="0", hidden=True, folder="Trend window"),
        m(DT, "Trend Month Mode",
          "IF([Trend Quarter Mode] = 1, BLANK(), 1)",
          "1 when the trend charts show months (no quarter chosen), blank when a quarter is chosen. Visual filter of the monthly twin of the cost structure chart.", fmt="0", hidden=True, folder="Trend window"),
        m(DT, "Trend Axis In View",
          "VAR g = " + AXG + " VAR s = " + AXS + " VAR idx = " + AXI + " VAR a = [Trend Anchor Sort] VAR ai = IF(ISBLANK(a), BLANK(), LOOKUPVALUE('Trend Axis'[Index], 'Trend Axis'[Sort], a, 'Trend Axis'[Grain], \"Month\")) "
          "RETURN IF(ISBLANK(g), BLANK(), IF([Trend Quarter Mode] = 1, IF(g = \"Quarter\", VAR qsel = MAX('Date'[Fiscal Year Quarter Sort]) RETURN IF(s <= qsel && CALCULATE(COUNTROWS('Date'), REMOVEFILTERS('Date'), 'Date'[Period Type] = \"Actual\", 'Date'[Fiscal Year Quarter Sort] = s) > 0, 1)), "
          "IF(g = \"Month\", IF(NOT ISBLANK(ai), IF(idx > ai - 12 && idx <= ai, 1), IF(s IN VALUES('Date'[Year Month Sort]), 1)))))",
          "1 for the rows of the combined axis that a chart shows: the quarters up to the chosen quarter when a quarter is chosen, otherwise the months (the months of the selection, or the 12 months ending at the chosen month). Visual filter.", fmt="0", hidden=True, folder="Trend window"),
        _ax("EBITDA (axis)", "[EBITDA]", "EBITDA of the month or quarter on the combined axis.", "€#,##0"),
        _ax("EBITDA (budget) (axis)", "[EBITDA (budget)]", "Budget EBITDA of the month or quarter on the combined axis (a part quarter: its actual months only).", "€#,##0"),
        _ax("EBITDA variance to budget (axis)", "[EBITDA variance to budget]", "EBITDA minus budget of the month or quarter on the combined axis (tooltip).", "+€#,##0;-€#,##0;€0"),
        _ax("EBITDA variance to budget (%) (axis)", "[EBITDA variance to budget (%)]", "EBITDA variance in percent of budget, month or quarter on the combined axis (tooltip).", "+0.0%;-0.0%;0.0%"),
        _ax("Total Costs (axis)", "CALCULATE([Actual Amount], KEEPFILTERS('Account'[Account Group] <> \"Revenue\"))", "Total costs of the month or quarter on the combined axis.", "€#,##0"),
        *[_ax(f"Costs {short} (axis)", f"CALCULATE([Actual Amount], KEEPFILTERS('Account'[Account Group] = \"{grp}\"))",
              f"{grp} costs of the month or quarter on the combined axis (one stacked segment of the cost structure chart).", "€#,##0")
          for (short, grp) in (("COGS", "Cost of Goods Sold"), ("S&M", "Sales & Marketing"), ("R&D", "Research & Development"), ("G&A", "General & Administrative"))],
        m(FIN, "Trend Axis Text",
          "IF([Trend Quarter Mode] = 1, \"up to \" & LOOKUPVALUE('Date'[Fiscal Year Quarter], 'Date'[Fiscal Year Quarter Sort], MAX('Date'[Fiscal Year Quarter Sort])) & \" \u2022 part quarter = actual months only\", [Trend Window Text (selection)])",
          "Text for the subtitle of the charts that switch to quarters: the quarters shown, or the months shown.", fmt="@", hidden=True, folder="Trend charts"),
        m(FIN, "Exec EBITDA Trend Title", "IF([Trend Quarter Mode] = 1, \"EBITDA by quarter\", \"EBITDA by month\")", "Title of the EBITDA chart of the Executive Overview.", fmt="@", hidden=True, folder="Trend charts"),
        m(FIN, "Exec EBITDA Trend Subtitle", "\"EUR M per \" & IF([Trend Quarter Mode] = 1, \"quarter \u2022 hover for variance\", \"month \u2022 hover for actual, budget and variance\") & \" \u2022 \" & [Trend Axis Text]",
          "Subtitle of the EBITDA chart of the Executive Overview.", fmt="@", hidden=True, folder="Trend charts"),
        m(FIN, "P&L Cost Structure Subtitle",
          "IF([Trend Quarter Mode] = 1, \"EUR M per quarter and cost type \u2022 \" & [Trend Axis Text] & \" \u2022 ignores Period basis\", \"Total cost by P&L section, EUR M per month \u2022 \" & [Trend Axis Text] & \" \u2022 not affected by Period basis\")",
          "Subtitle of the cost structure chart of P&L Analysis: the grain and the months or quarters shown.", fmt="@", hidden=True, folder="Trend charts"),
    ]


ROUND5 = _round5_changes() + [dm(FIN, "Total Costs (selected axis)"), dm(DT, "Trend Axis Is Selected")]
CHANGES += ROUND5


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--emit-tmsl", nargs=2, metavar=("PHASE", "FILE"))
    ap.add_argument("--emit-mcp")
    ap.add_argument("--write-tmdl", action="store_true")
    a = ap.parse_args()
    if a.emit_tmsl:
        cmds = tmsl_commands(a.emit_tmsl[0])
        with open(a.emit_tmsl[1], "w", encoding="utf-8") as f:
            json.dump(cmds, f, ensure_ascii=False, indent=1)
        print("wrote", a.emit_tmsl[1], len(cmds), "TMSL commands")
    if a.emit_mcp:
        with open(a.emit_mcp, "w", encoding="utf-8") as f:
            json.dump(mcp_measures(), f, ensure_ascii=False, indent=1)
        print("wrote", a.emit_mcp)
    if a.write_tmdl:
        apply_tmdl()
        print("TMDL written")
    if not a.emit_tmsl and not a.emit_mcp and not a.write_tmdl:
        ap.print_help()
        sys.exit(1)
