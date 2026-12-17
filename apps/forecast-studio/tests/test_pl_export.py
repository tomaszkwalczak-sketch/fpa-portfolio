"""FS-11 (the P&L table behind the screen) and FS-12 (the Excel workbook), on fixed inputs: no database.

The workbook and the screen are built from the same `PlTable`; these tests open the .xlsx file again with openpyxl and compare every
cell with that table, so "values equal the screen" is checked on the file itself.
"""

from __future__ import annotations

import csv
import io

import pytest
from openpyxl import load_workbook
from test_engine_golden import FIXTURE, fixture_history, month_ends

from app import export
from app.plview import CompareSource, build_pl
from engine import Adjustment, Drivers, calculate

CASE = next(c for c in FIXTURE["cases"] if c["name"] == "defaults")
ADJ_CASE = next(c for c in FIXTURE["cases"] if c["name"] == "changed drivers with every adjustment type")


def make(view="fn", compare=None, adjustments=None, case=CASE):
    history, settings = fixture_history()
    drivers = Drivers.model_validate(case["drivers"])
    adj = [Adjustment.model_validate(a) for a in (case["adjustments"] if adjustments is None else adjustments)]
    result = calculate(history, drivers, adj, settings)
    codes = [a.code for a in history.dims.accounts]
    actual = {c: [1000.0 * (k + 1) + m * 10 for m in range(12)] for k, c in enumerate(codes)}
    product_actual = [[300.0 + 10 * j + m for m in range(12)] for j in range(len(history.dims.products))]
    table = build_pl(
        dims=history.dims,
        result=result,
        drivers=drivers,
        actual_pl=actual,
        actual_sub_by_product=product_actual,
        actual_months=list(month_ends(2025, 10)),
        forecast_months=list(history.months),
        view=view,
        compare=compare,
    )
    return table, result, history


def by_id(table):
    return {r.id: r for r in table.rows}


# ----------------------------------------------------------------------------- the table


def test_function_view_row_outline():
    table, _, history = make("fn")
    ids = [r.id for r in table.rows]
    revenue = list(history.dims.revenue_accounts)
    assert ids[:6] == ["rev", revenue[0], "p0", "p1", "p2", revenue[1]] and ids[6] == revenue[2]
    assert ids.index("cogs") < ids.index("gp") < ids.index("gm") < ids.index("opex") < ids.index("eb") < ids.index("ebm")
    rows = by_id(table)
    assert rows["opex"].level == 0 and rows["S&M"].level == 1 and rows["S&M"].parent == "opex"
    sm_accounts = [a.code for a in history.dims.accounts if a.function == "S&M"]
    assert [r.id for r in table.rows if r.parent == "S&M"] == sm_accounts and all(rows[c].level == 2 for c in sm_accounts)
    assert rows["rev"].bold and rows["gm"].kind == "ratio" and rows["gm"].ratio == ("gp", "rev")
    assert rows[revenue[0]].label == "Subscription" and rows["p0"].parent == revenue[0]


def test_cost_type_view_groups_payroll_and_non_payroll():
    table, _, history = make("type")
    rows = by_id(table)
    pay = [a.code for a in history.dims.accounts if a.kind == "pay"]
    nonpay = [a.code for a in history.dims.accounts if a.kind == "np"]
    assert [r.id for r in table.rows if r.parent == "pay"] == pay
    assert [r.id for r in table.rows if r.parent == "np"] == nonpay
    for m in range(12):
        assert rows["tc"].forecast[m] == pytest.approx(rows["pay"].forecast[m] + rows["np"].forecast[m])
        assert rows["eb"].forecast[m] == pytest.approx(rows["rev"].forecast[m] - rows["tc"].forecast[m])


def test_totals_are_sums_of_their_children_in_every_month_and_side():
    table, result, history = make("fn", adjustments=ADJ_CASE["adjustments"], case=ADJ_CASE)
    rows = by_id(table)
    revenue = list(history.dims.revenue_accounts)
    for side in ("actual", "forecast"):
        for m in range(12):

            def get(rid, side=side, m=m):
                return getattr(rows[rid], side)[m]

            assert get("rev") == pytest.approx(sum(get(c) for c in revenue))
            cogs = [a.code for a in history.dims.accounts if a.function == "COGS"]
            assert get("cogs") == pytest.approx(sum(get(c) for c in cogs))
            assert get("gp") == pytest.approx(get("rev") - get("cogs"))
            assert get("opex") == pytest.approx(sum(get(f) for f in ("S&M", "R&D", "G&A")))
            assert get("eb") == pytest.approx(get("gp") - get("opex"))
            assert get("ebm") == pytest.approx(get("eb") / get("rev") * 100)
    assert rows["eb"].forecast == pytest.approx(result.ebitda)  # the screen and the engine agree


def test_product_rows_add_up_to_subscription_revenue_also_after_adjustments():
    table, _, history = make("fn", adjustments=ADJ_CASE["adjustments"], case=ADJ_CASE)
    rows = by_id(table)
    sub = list(history.dims.revenue_accounts)[0]
    products = [rows[f"p{j}"] for j in range(len(history.dims.products))]
    for m in range(12):
        assert sum(p.forecast[m] for p in products) == pytest.approx(rows[sub].forecast[m])


def test_compare_uses_only_the_months_the_other_side_has():
    history, _ = fixture_history()
    codes = [a.code for a in history.dims.accounts]
    budget = {c: [100.0 * (k + 1) for _ in range(10)] + [None, None] for k, c in enumerate(codes)}
    table, *_ = make("fn", compare=CompareSource("Budget", budget))
    rows = by_id(table)
    assert table.compare_name == "Budget" and table.compare_months == list(range(10))
    assert rows["rev"].compare[:10] == pytest.approx([sum(budget[c][0] for c in history.dims.revenue_accounts)] * 10)
    assert rows["rev"].compare[10:] == [None, None]
    assert rows["p0"].compare is None  # no budget by product
    assert rows["eb"].compare[0] is not None and rows["ebm"].compare[11] is None


def test_without_a_comparison_there_is_no_compare_column():
    table, *_ = make("fn", compare=None)
    assert table.compare_name is None and table.compare_months == [] and all(r.compare is None for r in table.rows)


def test_every_forecast_cell_says_what_it_is_made_of():
    table, _, history = make("fn")
    for a in history.dims.accounts:
        for m in range(12):
            cell = table.cells[f"{a.code}|{m}"]
            assert cell.made_of and "{" not in cell.made_of and "None" not in cell.made_of
    assert "Average headcount" in table.cells[f"{next(a.code for a in history.dims.accounts if a.kind == 'pay')}|3"].made_of
    sub = list(history.dims.revenue_accounts)[0]
    assert "Opening ARR" in table.cells[f"{sub}|0"].made_of and "÷ 24" in table.cells[f"{sub}|0"].made_of
    assert table.cells["rev|5"].made_of.startswith("Subscription ")
    assert table.cells["rev|5"].same_month_last_year == by_id(table)["rev"].actual[5]


def test_adjustments_appear_in_the_cells_they_touch():
    table, result, _ = make("fn", adjustments=ADJ_CASE["adjustments"], case=ADJ_CASE)
    assert set(table.adjustment_cells) == {f"{c}|{m}" for (c, m) in result.adjustment_cells}
    assert any("after adjustments" in c.made_of for c in table.cells.values())


# ----------------------------------------------------------------------------- the workbook (FS-12)


@pytest.fixture(scope="module")
def workbook():
    history, _ = fixture_history()
    codes = [a.code for a in history.dims.accounts]
    budget = {c: [500.0 * (k + 1) for _ in range(12)] for k, c in enumerate(codes)}
    table, _, _ = make("fn", compare=CompareSource("Budget", budget), adjustments=ADJ_CASE["adjustments"], case=ADJ_CASE)
    adjustments = [Adjustment.model_validate(a) for a in ADJ_CASE["adjustments"]]
    data = export.build_workbook(
        table, version_name="FC Oct-26", as_of="2026-09-30", adjustments=adjustments, fold={"A", "G6"}, opened={"rev", "opex", "S&M"}
    )
    return table, adjustments, load_workbook(io.BytesIO(data))


def header_columns(ws):
    return {c.value: c.column for c in ws[4] if c.value}


def test_every_cell_of_the_file_equals_the_screen_table(workbook):
    table, _, wb = workbook
    ws = wb["P&L"]
    rows = by_id(table)
    cols = export.columns(table)
    for r_index, row in enumerate(table.rows):
        r = 5 + r_index
        assert ws.cell(row=r, column=1).value == row.label
        for offset, c in enumerate(cols):
            expected = export.row_value(row, rows, c.positions)
            got = ws.cell(row=r, column=2 + offset).value
            if row.kind == "ratio":
                assert got == pytest.approx(expected / 100), (row.id, c.label)
            else:
                assert got == pytest.approx(expected), (row.id, c.label)
                assert round(got / 1000) == round(expected / 1000)  # the thousands the screen prints


def test_number_formats_show_thousands_and_percent(workbook):
    table, _, wb = workbook
    ws = wb["P&L"]
    rev_row = 5 + [r.id for r in table.rows].index("rev")
    gm_row = 5 + [r.id for r in table.rows].index("gm")
    assert ws.cell(row=rev_row, column=2).number_format == export.EUR_THOUSANDS
    assert "," in export.EUR_THOUSANDS.split(";")[0] and export.EUR_THOUSANDS.split(";")[0].endswith(",")
    assert ws.cell(row=gm_row, column=2).number_format == export.PERCENT


def test_panes_are_frozen_and_the_outline_follows_the_screen(workbook):
    table, _, wb = workbook
    ws = wb["P&L"]
    assert ws.freeze_panes == "B5"
    assert ws.sheet_properties.outlinePr.summaryBelow is False  # the parent row sits above its children
    rows = {r.id: 5 + i for i, r in enumerate(table.rows)}
    revenue = next(r.id for r in table.rows if r.level == 1 and r.parent == "rev")
    assert ws.row_dimensions[rows["rev"]].outlineLevel == 0 and ws.row_dimensions[rows[revenue]].outlineLevel == 1
    assert ws.row_dimensions[rows["p0"]].outlineLevel == 2
    assert ws.row_dimensions[rows["p0"]].hidden is True  # Subscription is not open, so its products are hidden
    assert ws.row_dimensions[rows["opex"]].hidden is False and ws.row_dimensions[rows["S&M"]].hidden is False
    assert ws.row_dimensions[rows["R&D"]].hidden is False
    first_rd_account = next(r.id for r in table.rows if r.parent == "R&D")
    assert ws.row_dimensions[rows[first_rd_account]].hidden is True  # R&D is not open
    assert ws.row_dimensions[rows["S&M"]].collapsed is not True and ws.row_dimensions[rows["R&D"]].collapsed is True


def test_column_groups_are_months_then_the_quarter_total_then_two_year_totals(workbook):
    table, _, wb = workbook
    ws = wb["P&L"]
    cols = export.columns(table)
    kinds = [c.kind for c in cols]
    assert kinds[:4] == ["month", "month", "month", "group"] and kinds[-2:] == ["year", "year"] and kinds.count("year") == 2
    assert [c.label for c in cols[-2:]] == ["Actual 12 months", "Forecast 12 months"]
    assert [c.label for c in cols if c.kind == "group"] == [
        f"FY{y} Q{q}" for y in (26, 27) for q in (1, 2, 3, 4)
    ]  # aligned: 8 whole quarters
    from openpyxl.utils import get_column_letter

    level = {"month": 1, "group": 0, "year": 0}
    for offset, c in enumerate(cols):
        assert ws.column_dimensions[get_column_letter(2 + offset)].outlineLevel == level[c.kind]
    # the fold state of the screen: the actual side (A) and the third forecast quarter (G6) are folded
    for o, c in enumerate(cols):
        hidden = bool(ws.column_dimensions[get_column_letter(2 + o)].hidden)
        if c.kind == "year":
            assert not hidden  # the 12-month totals always stay
            continue
        side_folded = c.positions[0] < 12  # in this window no quarter crosses the boundary
        quarter_months_hidden = c.kind == "month" and c.fold_key == "G6"
        assert hidden == (side_folded or quarter_months_hidden), (c.kind, c.label)


def test_year_total_is_the_sum_of_the_twelve_months(workbook):
    table, _, wb = workbook
    ws = wb["P&L"]
    cols = export.columns(table)
    row = 5 + [r.id for r in table.rows].index("rev")
    forecast_months = [2 + o for o, c in enumerate(cols) if c.kind == "month" and c.positions[0] >= 12]
    year = 2 + next(o for o, c in enumerate(cols) if c.label == "Forecast 12 months")
    assert sum(ws.cell(row=row, column=c).value for c in forecast_months) == pytest.approx(ws.cell(row=row, column=year).value)
    assert len(forecast_months) == 12


def test_compare_columns_hold_the_variance(workbook):
    table, _, wb = workbook
    ws = wb["P&L"]
    cols = export.columns(table)
    end = 2 + len(cols)
    assert ws.cell(row=4, column=end).value == "Budget (12 of 12 months)"
    row = 5 + [r.id for r in table.rows].index("rev")
    theirs, diff, pct = (ws.cell(row=row, column=end + k).value for k in range(3))
    year = 2 + next(o for o, c in enumerate(cols) if c.label == "Forecast 12 months")
    assert diff == pytest.approx(ws.cell(row=row, column=year).value - theirs)
    assert pct == pytest.approx(diff / abs(theirs))


def test_the_notes_sheet_lists_version_scenario_adjustments_and_the_disclosure(workbook):
    table, adjustments, wb = workbook
    notes = wb["Notes"]
    facts = {notes.cell(row=r, column=1).value: notes.cell(row=r, column=2).value for r in range(1, 12)}
    assert facts["Version"] == "Your draft (stored as FC Oct-26)" and facts["Scenario"] == "Base" and facts["Compared with"] == "Budget"
    assert facts["As-of month"] == "2026-09-30" and "synthetic" in facts["Synthetic data"].lower()
    text = " ".join(str(c.value) for row in notes.iter_rows() for c in row if c.value)
    for a in adjustments:
        assert a.comment in text
    assert wb.sheetnames == ["P&L", "Notes"]


def test_a_workbook_without_adjustments_or_comparison(workbook):
    table, _, _ = make("type", compare=None, adjustments=[])
    wb = load_workbook(
        io.BytesIO(export.build_workbook(table, version_name="FC", as_of="x", adjustments=[], fold=set(), opened=set(export.DEFAULT_OPEN)))
    )
    ws = wb["P&L"]
    assert ws.cell(row=4, column=2 + len(export.columns(table))).value is None  # no compare columns
    assert "None in this draft." in str([c.value for row in wb["Notes"].iter_rows() for c in row])
    assert not any(ws.column_dimensions[k].hidden for k in ws.column_dimensions)  # nothing folded


def test_csv_holds_the_same_numbers(workbook):
    table, _, _ = workbook
    rows = list(csv.reader(io.StringIO(export.build_csv(table))))
    assert rows[0][0] == "Row" and rows[0][1] == "Actual Oct 25" and rows[0][13].startswith("Forecast ")
    first = next(r for r in rows if r[0] == "Revenue")
    rev = by_id(table)["rev"]
    assert [float(v) for v in first[1:13]] == pytest.approx(rev.actual, abs=0.01)
    assert [float(v) for v in first[13:25]] == pytest.approx(rev.forecast, abs=0.01)
    assert float(first[25]) == pytest.approx(sum(rev.forecast), abs=0.02)
    assert any(r[0].startswith("    ") for r in rows)  # the outline is kept as indentation


def months_of(year, month):
    return list(month_ends(year, month))


def groups(actual_start, forecast_start):
    from app.plview import fiscal_groups

    return fiscal_groups(months_of(*actual_start), months_of(*forecast_start))


# the same cases are tested in the browser code: web/src/fiscal.test.ts
def test_as_of_november_the_current_quarter_is_one_group_and_the_edges_are_stubs():
    g = groups((2025, 12), (2026, 12))  # actual Dec 25 to Nov 26, forecast Dec 26 to Nov 27
    assert [q.label for q in g] == [
        "FY26 Q1 (1 of 3 months)",
        "FY26 Q2",
        "FY26 Q3",
        "FY26 Q4",
        "FY27 Q1 (2A + 1F)",
        "FY27 Q2",
        "FY27 Q3",
        "FY27 Q4",
        "FY28 Q1 (2 of 3 months)",
    ]
    assert [q.positions for q in g] == [
        (0,),
        (1, 2, 3),
        (4, 5, 6),
        (7, 8, 9),
        (10, 11, 12),
        (13, 14, 15),
        (16, 17, 18),
        (19, 20, 21),
        (22, 23),
    ]
    mixed = g[4]
    assert (mixed.actual, mixed.forecast, mixed.is_mixed, mixed.is_complete) == (2, 1, True, True)
    assert [q.name for q in g if q.is_complete] == [
        f"FY{y} Q{q}" for y, q in ((26, 2), (26, 3), (26, 4), (27, 1), (27, 2), (27, 3), (27, 4))
    ]


def test_as_of_september_the_window_is_aligned_so_there_is_no_mixed_quarter_and_no_stub():
    g = groups((2025, 10), (2026, 10))
    assert [q.label for q in g] == [f"FY{y} Q{q}" for y in (26, 27) for q in (1, 2, 3, 4)]
    assert not any(q.is_mixed for q in g) and all(q.is_complete for q in g)


def test_the_a_and_f_counts_follow_the_as_of_month_never_a_fixed_number():
    assert [q.label for q in groups((2026, 1), (2027, 1)) if q.is_mixed] == []  # as of Dec 26: a quarter ends there
    assert [q.label for q in groups((2025, 11), (2026, 11)) if q.is_mixed] == ["FY27 Q1 (1A + 2F)"]  # as of Oct 26


@pytest.mark.parametrize("start", [(2026, 12), (2026, 10), (2026, 11), (2027, 1), (2027, 3)])
def test_every_month_is_in_exactly_one_group_and_the_groups_follow_each_other(start):
    g = groups((start[0] - 1, start[1]), start)
    assert [i for q in g for i in q.positions] == list(range(24))
    assert all(1 <= len(q.positions) <= 3 for q in g)
    assert all(q.is_complete for q in g[1:-1])  # only the first and the last can be partial
    assert sum(q.actual for q in g) == 12 and sum(q.forecast for q in g) == 12


@pytest.mark.parametrize("fold", [set(), {"G0", "G8"}, {"A"}, {"F"}, {"A", "F"}, {"G4"}])
def test_every_quarter_total_equals_the_sum_of_its_months_also_across_the_boundary_and_with_folds(fold):
    table, _, _ = make("fn", adjustments=ADJ_CASE["adjustments"], case=ADJ_CASE)
    table.actual_months = months_of(2025, 12)  # as of Nov 26: nine groups, the fifth holds Oct, Nov (actual) and Dec (forecast)
    table.forecast_months = months_of(2026, 12)
    data = export.build_workbook(
        table, version_name="FC Dec-26", as_of="2026-11-30", adjustments=[], fold=fold, opened=set(export.DEFAULT_OPEN)
    )
    ws = load_workbook(io.BytesIO(data))["P&L"]
    cols = export.columns(table)
    assert [c.label for c in cols if c.kind == "group"][3:6] == ["FY26 Q4", "FY27 Q1 (2A + 1F)", "FY27 Q2"]
    assert [c.label for c in cols if c.kind == "group"][-1] == "FY28 Q1 (2 of 3 months)"
    for r_index, row in enumerate(table.rows):
        if row.kind == "ratio":
            continue
        r = 5 + r_index
        for offset, c in enumerate(cols):
            if c.kind != "group":
                continue
            months = [ws.cell(row=r, column=2 + o).value for o, m in enumerate(cols) if m.kind == "month" and m.positions[0] in c.positions]
            assert len(months) == len(c.positions)
            assert ws.cell(row=r, column=2 + offset).value == pytest.approx(sum(months)), (row.id, c.label)
    # each year total is also the sum of its months, and every month sits in exactly one group
    r = 5 + [x.id for x in table.rows].index("rev")
    for label, side in (("Actual 12 months", 0), ("Forecast 12 months", 12)):
        year_col = 2 + next(o for o, c in enumerate(cols) if c.label == label)
        months = [
            ws.cell(row=r, column=2 + o).value for o, c in enumerate(cols) if c.kind == "month" and side <= c.positions[0] < side + 12
        ]
        assert len(months) == 12 and sum(months) == pytest.approx(ws.cell(row=r, column=year_col).value)
    assert sorted(c.positions[0] for c in cols if c.kind == "month") == list(range(24))


def test_a_folded_side_is_hidden_in_the_file_and_a_partly_folded_quarter_loses_its_total():
    table, _, _ = make("fn")
    table.actual_months = months_of(2025, 12)
    table.forecast_months = months_of(2026, 12)
    data = export.build_workbook(table, version_name="x", as_of="x", adjustments=[], fold={"A"}, opened=set(export.DEFAULT_OPEN))
    ws = load_workbook(io.BytesIO(data))["P&L"]
    from openpyxl.utils import get_column_letter

    cols = export.columns(table)
    hidden = {c.label + c.kind: bool(ws.column_dimensions[get_column_letter(2 + o)].hidden) for o, c in enumerate(cols)}
    assert hidden["FY26 Q2group"] and hidden["FY26 Q2" + "group"]  # a whole actual quarter folds into the side
    assert hidden["FY27 Q1 (2A + 1F)group"]  # partly absorbed: its total goes, its forecast month stays
    forecast_month = next(o for o, c in enumerate(cols) if c.kind == "month" and c.positions[0] == 12)
    assert not ws.column_dimensions[get_column_letter(2 + forecast_month)].hidden
    assert not hidden["Actual 12 monthsyear"] and not hidden["FY27 Q2group"]
