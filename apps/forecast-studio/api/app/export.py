"""GET /export/pl.xlsx and /export/pl.csv: the P&L of the visitor's saved draft (FORECAST_STUDIO.md section 5.7).

The workbook is made from the same `PlTable` as the screen (plview.py), so its numbers are the screen's numbers. Layout:

* rows: the same outline as the screen; the drill-down is a row outline (parent row above its children);
* columns: the same fiscal-quarter groups as the screen (plview.fiscal_groups): each group is its months (outline level 1) and its
  total on the right (level 0), so Excel's own +/- buttons fold a quarter like the buttons on the screen. A quarter that holds
  actual and forecast months is one group (`FY27 Q1 (2A + 1F)`). Two plain columns at the end hold the 12-month totals ("Actual 12
  months", "Forecast 12 months"). A side that is folded on the screen is hidden here;
* frozen panes under the header and right of the label column; values in euro with a number format that shows thousands;
* a "Capex and cash" sheet: capex by category, the monthly cash flow and the covenant tests of the same scenario (the Cash page's
  rows, from cash.py);
* a Notes sheet: version, scenario, compared with, as-of month, adjustments and the synthetic-data disclosure.

The query can pass the screen's fold state (`fold`) and the rows that are open (`open`), so the file opens the way the screen looks.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass

from fastapi import APIRouter, Depends, Query, Response

from engine import ENGINE_VERSION
from engine.calculate import ScenarioResult
from engine.drivers import Adjustment

from . import adjustments as adjustment_rules
from . import cash, context, db, drafts, sessions, settings, view_api
from .attention import month_label
from .errors import ApiError, DataUnavailable
from .pl_api import PlResult, compute_pl
from .plview import N, PlRow, PlTable, fiscal_groups
from .ratelimit import DbLimiter

router = APIRouter(prefix="/export")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DEFAULT_OPEN = ("rev", "opex")
EUR_THOUSANDS = '#,##0,;-#,##0,;"–"'
PERCENT = "0.0%;-0.0%;0.0%"
DISCLOSURE = (
    "All data in this workbook is synthetic. It describes a fictional company (Northwind Cloud Software) "
    "and must not be used for real financial decisions."
)


@dataclass
class Column:
    kind: str  # "month", "group" (the total of a fiscal quarter) or "year" (the 12-month total of a side)
    positions: list[int]  # the months it covers: positions on the 24-month timeline (0 to 11 actual, 12 to 23 forecast)
    label: str
    fold_key: str  # the screen's key: "G0", "G1".. (a fiscal quarter, in order) or "A" / "F" (a side of 12 months)
    shade: str  # "A" actual, "M" mixed (a quarter with both), "F" forecast


def _side(position: int, n_actual: int = N) -> str:
    return "A" if position < n_actual else "F"


def columns(table: PlTable) -> list[Column]:
    months = [*table.actual_months, *table.forecast_months]
    n_a, n_f = len(table.actual_months), len(table.forecast_months)
    out: list[Column] = []
    for g, group in enumerate(fiscal_groups(table.actual_months, table.forecast_months)):
        key = f"G{g}"
        for i in group.positions:
            out.append(Column("month", [i], month_label(months[i]), key, _side(i, n_a)))
        shade = "M" if group.is_mixed else _side(group.positions[0], n_a)
        out.append(Column("group", list(group.positions), group.label, key, shade))
    if n_a:
        out.append(Column("year", list(range(n_a)), f"Actual {n_a} months", "A", "A"))
    out.append(Column("year", list(range(n_a, n_a + n_f)), f"Forecast {n_f} months", "F", "F"))
    if table.mode == "fy":  # the fiscal year: its actual months and its forecast months, the figure the Budget is compared with
        out.append(Column("year", list(range(n_a + n_f)), table.total_label, "T", "F"))
    return out


def row_value(row: PlRow, by_id: dict[str, PlRow], positions: list[int]) -> float:
    """An amount is the sum of its months; a ratio is the ratio of the sums of its two rows (so a folded margin is a real margin)."""

    def at(r: PlRow) -> list[float]:
        return [*r.actual, *r.forecast]

    if row.kind == "ratio" and row.ratio:
        num, den = at(by_id[row.ratio[0]]), at(by_id[row.ratio[1]])
        n = sum(num[i] for i in positions)
        d = sum(den[i] for i in positions)
        return n / d * 100 if d else 0.0
    values = at(row)
    return sum(values[i] for i in positions)


def _pair_sums(row: PlRow, months: list[int], n_actual: int) -> tuple[float, float]:
    """(compared, mine) of one row over the forecast `months`, plus the first `n_actual` actual months (the fiscal-year view)."""
    theirs = sum(row.compare[i] for i in months)  # type: ignore[index, misc]
    mine = sum(row.forecast[i] for i in months)
    if n_actual:
        theirs += sum(row.compare_actual[i] for i in range(n_actual))  # type: ignore[index, misc]
        mine += sum(row.actual[i] for i in range(n_actual))
    return theirs, mine


def compare_pair(row: PlRow, by_id: dict[str, PlRow], months: list[int], n_actual: int = 0) -> tuple[float, float] | None:
    """(the compared value, this forecast's value) over the months the comparison covers, or None when it has none."""
    if row.compare is None or not months:
        return None
    if row.kind == "ratio" and row.ratio:
        num, den = by_id[row.ratio[0]], by_id[row.ratio[1]]
        if num.compare is None or den.compare is None:
            return None
        theirs_num, mine_num = _pair_sums(num, months, n_actual)
        theirs_den, mine_den = _pair_sums(den, months, n_actual)
        return (theirs_num / theirs_den * 100 if theirs_den else 0.0), (mine_num / mine_den * 100 if mine_den else 0.0)
    return _pair_sums(row, months, n_actual)


def _closed(row: PlRow, by_id: dict[str, PlRow], opened: set[str]) -> bool:
    """A row is hidden when any ancestor is not open."""
    parent = row.parent
    while parent:
        if parent not in opened:
            return True
        parent = by_id[parent].parent
    return False


def build_workbook(
    table: PlTable,
    *,
    version_name: str,
    as_of: str,
    adjustments: list[Adjustment],
    fold: set[str],
    opened: set[str],
    draft_label: str = drafts.DRAFT_LABEL,
    account_names: dict[str, str] | None = None,
    result: ScenarioResult | None = None,
) -> bytes:  # noqa: PLR0915
    by_id = {r.id: r for r in table.rows}
    cols = columns(table)
    # openpyxl is imported here, not at the top: it costs about 100 ms of start time that only an export needs
    from openpyxl import Workbook  # noqa: PLC0415
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: PLC0415
    from openpyxl.utils import get_column_letter  # noqa: PLC0415

    wb = Workbook()
    ws = wb.active
    ws.title = "P&L"
    ws.sheet_properties.outlinePr.summaryBelow = False  # the parent row sits above its children
    ws.sheet_properties.outlinePr.summaryRight = True  # quarter and year totals sit right of their months
    bold = Font(bold=True)
    grey = PatternFill("solid", fgColor="F3F4F6")
    mixed = PatternFill("solid", fgColor="FEF9E7")  # a quarter with actual and forecast months
    line = Border(bottom=Side(style="thin", color="D1D5DB"))

    ws["A1"] = f"P&L review · {draft_label} · {table.scenario_name} scenario · {table.period_line}"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = "€ thousands (the cells hold euro; the number format shows thousands). Synthetic data."
    ws["A2"].font = Font(color="6B7280", italic=True)
    ws.cell(row=4, column=1, value="€ thousands").font = bold

    first_col = 2
    for offset, c in enumerate(cols):
        col = first_col + offset
        header = ws.cell(row=4, column=col, value=c.label)
        header.font = bold
        header.alignment = Alignment(horizontal="right", wrap_text=True)
        if c.shade == "A":
            header.fill = grey
        elif c.shade == "M":
            header.fill = mixed
    ws.cell(row=3, column=first_col, value="Actual").font = bold
    forecast_start = first_col + next(i for i, c in enumerate(cols) if c.kind == "month" and c.positions[0] >= len(table.actual_months))
    ws.cell(row=3, column=forecast_start, value="Forecast").font = bold
    end_col = first_col + len(cols)
    if table.compare_name:
        # the fiscal year is compared over all its months; a version or scenario over the forecast months it has
        heading = table.compare_name if table.mode == "fy" else f"{table.compare_name} ({len(table.compare_months)} of 12 months)"
        for k, text in enumerate((heading, "Variance", "Variance %")):
            cell = ws.cell(row=4, column=end_col + k, value=text)
            cell.font = bold
            cell.alignment = Alignment(horizontal="right", wrap_text=True)

    # ---- rows
    for r_index, row in enumerate(table.rows):
        r = 5 + r_index
        label = ws.cell(row=r, column=1, value=row.label)
        label.alignment = Alignment(indent=row.level)
        if row.bold:
            label.font = bold
        for offset, c in enumerate(cols):
            value = row_value(row, by_id, c.positions)
            cell = ws.cell(row=r, column=first_col + offset)
            if row.kind == "ratio":
                cell.value, cell.number_format = value / 100, PERCENT
            else:
                cell.value, cell.number_format = value, EUR_THOUSANDS
            if row.bold:
                cell.font = bold
            if c.shade == "A":
                cell.fill = grey
            elif c.shade == "M":
                cell.fill = mixed
            if c.kind != "month":
                cell.border = line
        pair = compare_pair(row, by_id, table.compare_months, len(table.actual_months) if table.mode == "fy" else 0)
        if table.compare_name and pair is not None:
            theirs, mine = pair
            diff = mine - theirs
            cells = (theirs, diff, None if row.kind == "ratio" or not theirs else diff / abs(theirs))
            for k, v in enumerate(cells):
                cell = ws.cell(row=r, column=end_col + k)
                if v is None:
                    continue
                if row.kind == "ratio":
                    cell.value, cell.number_format = v / 100, PERCENT
                elif k == 2:
                    cell.value, cell.number_format = v, PERCENT
                else:
                    cell.value, cell.number_format = v, EUR_THOUSANDS
        ws.row_dimensions[r].outlineLevel = row.level
        if _closed(row, by_id, opened):
            ws.row_dimensions[r].hidden = True
        if any(x.parent == row.id for x in table.rows) and row.id not in opened:
            ws.row_dimensions[r].collapsed = True

    # ---- column groups: a quarter's months are outline level 1, its total (the summary) level 0; the two year totals are plain
    for offset, c in enumerate(cols):
        letter = get_column_letter(first_col + offset)
        dim = ws.column_dimensions[letter]
        dim.width = 13 if c.kind != "year" else 18
        if c.kind == "year":
            continue
        dim.outlineLevel = 1 if c.kind == "month" else 0
        folded_sides = {_side(i, len(table.actual_months)) for i in c.positions} & fold  # a folded side is hidden, as on the screen
        quarter_folded = c.fold_key in fold
        if c.kind == "month" and (folded_sides or quarter_folded):
            dim.hidden = True
        if c.kind == "group":
            if folded_sides:  # a side absorbs its months; a quarter partly absorbed has no total, like on the screen
                dim.hidden = True
            elif quarter_folded:
                dim.collapsed = True
    for k in range(3):
        ws.column_dimensions[get_column_letter(end_col + k)].width = 16
    ws.column_dimensions["A"].width = 38
    ws.freeze_panes = "B5"

    if result is not None:
        _cash_sheet(wb.create_sheet("Capex and cash"), result, table, draft_label)

    # ---- notes
    notes = wb.create_sheet("Notes")
    notes.column_dimensions["A"].width = 26
    notes.column_dimensions["B"].width = 110
    facts = [
        ("Version", f"{draft_label} (stored as {version_name})"),
        ("Scenario", table.scenario_name),
        ("Compared with", table.compare_name or "nothing"),
        ("As-of month", as_of),
        ("Period", table.period_line),
        (
            "Actual months",
            f"{month_label(table.actual_months[0])} – {month_label(table.actual_months[-1])}" if table.actual_months else "none",
        ),
        ("Forecast months", f"{month_label(table.forecast_months[0])} – {month_label(table.forecast_months[-1])}"),
        ("Costs shown by", "function" if table.view == "fn" else "cost type"),
        ("Engine version", ENGINE_VERSION),
        ("Synthetic data", DISCLOSURE),
    ]
    for i, (k, v) in enumerate(facts, start=1):
        notes.cell(row=i, column=1, value=k).font = bold
        notes.cell(row=i, column=2, value=v).alignment = Alignment(wrap_text=True, vertical="top")
    start = len(facts) + 2
    notes.cell(row=start, column=1, value="Adjustments").font = bold
    if not adjustments:
        notes.cell(row=start, column=2, value="None in this draft.")
    for i, a in enumerate(adjustments, start=1):
        account = f"{a.acc} {(account_names or {}).get(a.acc, '')}".strip()
        change = adjustment_rules.change_text(a, table.window_months)
        months = adjustment_rules.months_text(a.months, table.window_months)
        notes.cell(row=start + i, column=1, value=f"{account}{'' if a.on else ' (switched off)'}")
        text = f"{change} · {months} · {a.where}: {a.comment} ({a.source})"
        notes.cell(row=start + i, column=2, value=text).alignment = Alignment(wrap_text=True)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


CAPEX_ROWS = (
    ("pct", "Maintenance capex (% of revenue)"),
    ("hire", "Equipment for new hires"),
    ("one", "Projects"),
    ("tot", "Total capex"),
)


def _cash_sheet(ws, result: ScenarioResult, table: PlTable, draft_label: str) -> None:
    """Capex by category, then the Cash page's monthly rows (12 forecast months and a total), then the covenant tests."""
    from openpyxl.styles import Alignment, Font  # noqa: PLC0415
    from openpyxl.utils import get_column_letter  # noqa: PLC0415

    bold = Font(bold=True)
    ws["A1"] = f"Capex and cash · {draft_label} · {result.name} scenario"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = "€ thousands (the cells hold euro; the number format shows thousands). Payments are negative. Synthetic data."
    ws["A2"].font = Font(color="6B7280", italic=True)

    def header(row: int, first: str, labels: list[str]) -> None:
        ws.cell(row=row, column=1, value=first).font = bold
        for i, text in enumerate(labels):
            cell = ws.cell(row=row, column=2 + i, value=text)
            cell.font = bold
            cell.alignment = Alignment(horizontal="right", wrap_text=True)

    def line(row: int, label: str, values: list, *, strong: bool = False, indent: int = 0) -> None:
        name = ws.cell(row=row, column=1, value=label)
        name.alignment = Alignment(indent=indent)
        if strong:
            name.font = bold
        for i, value in enumerate(values):
            cell = ws.cell(row=row, column=2 + i, value=value)
            if isinstance(value, str):
                cell.alignment = Alignment(horizontal="right")
            elif value is not None:
                cell.number_format = EUR_THOUSANDS
            if strong:
                cell.font = bold

    months = [*[month_label(m) for m in table.window_months], "12 months"]
    at = 4
    header(at, "Capex by category", months)
    for key, label in CAPEX_ROWS:
        at += 1
        values = result.operating.capex[key]
        line(at, label, [*values, sum(values)], strong=key == "tot")

    at += 2
    header(at, "Cash flow", months)
    for r in cash.rows(result):
        at += 1
        if r.kind == "head":
            line(at, r.label, [], strong=True)
        else:
            line(at, r.label, [*r.values, r.total], strong=r.bold, indent=r.level)

    at += 2
    tests = result.covenants
    header(at, "Covenant tests", [month_label(t.test_date) for t in tests])
    for label, values in (
        ("EBITDA, last 12 months", [t.ltm_ebitda for t in tests]),
        ("Minimum EBITDA", [t.min_ltm_ebitda for t in tests]),
        ("Lowest month-end cash in the quarter", [t.min_cash for t in tests]),
        ("Minimum liquidity", [t.min_liquidity for t in tests]),
        ("Headroom over minimum liquidity", [t.min_cash - t.min_liquidity for t in tests]),
        (
            "Net debt / EBITDA",
            [
                "net cash"
                if t.leverage_ok and (t.net_leverage or 0) <= 0
                else "no EBITDA"
                if t.net_leverage is None
                else f"{t.net_leverage:.2f}×"
                for t in tests
            ],
        ),
        ("All three tests", ["Pass" if t.ok else "Breach" for t in tests]),
    ):
        at += 1
        line(at, label, values, strong=label == "All three tests")

    ws.column_dimensions["A"].width = 40
    for i in range(len(months)):
        ws.column_dimensions[get_column_letter(2 + i)].width = 13
    ws.freeze_panes = "B4"


def build_csv(table: PlTable) -> str:
    """A flat table: one line per row, the actual and forecast months of the view, its total and the compared total (euro)."""
    by_id = {r.id: r for r in table.rows}
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "Row",
            *[f"Actual {month_label(m)}" for m in table.actual_months],
            *[f"Forecast {month_label(m)}" for m in table.forecast_months],
            table.total_label if table.mode == "fy" else "Forecast 12 months",
            (table.compare_name if table.mode == "fy" else f"{table.compare_name} ({len(table.compare_months)} of 12 months)")
            if table.compare_name
            else "Compared months",
        ]
    )
    n_a, n_f = len(table.actual_months), len(table.forecast_months)
    for r in table.rows:
        digits = 4 if r.kind == "ratio" else 2
        total = row_value(r, by_id, list(range(n_a + n_f)) if table.mode == "fy" else list(range(n_a, n_a + n_f)))
        pair = compare_pair(r, by_id, table.compare_months, n_a if table.mode == "fy" else 0)
        writer.writerow(
            [
                ("  " * r.level) + r.label,
                *[round(v, digits) for v in r.actual],
                *[round(v, digits) for v in r.forecast],
                round(total, digits),
                "" if pair is None else round(pair[0], digits),
            ]
        )
    return out.getvalue()


def _state_for_export(
    session_id: str, ctx: context.Context, scenario: str | None, version: str | None = None
) -> tuple[drafts.DraftOut, str]:
    """The stored draft, or with `version` ("official" or "mine", 4.9b) the inputs of that published version, as the pages show it."""
    try:
        with db.connection() as conn:
            if version is None:
                draft = drafts.load(conn, session_id, ctx)
            else:
                row, draft = view_api.inputs(conn, session_id, ctx, version)
                draft = draft.model_copy(update={"versionName": row.name})
    except ApiError:
        raise
    except Exception as exc:
        raise DataUnavailable from exc
    return draft, scenario or draft.ui.selected


def _result(
    session_id: str, scenario: str | None, compare: str, view: str, version: str | None = None
) -> tuple[PlResult, drafts.DraftOut, context.Context]:
    with db.connection() as conn:
        DbLimiter(conn).hit(f"export:{session_id}", 60, settings.limit_export_per_minute())
    ctx = context.get()
    draft, selected = _state_for_export(session_id, ctx, scenario, version)
    stored = None
    if version is not None:  # the file holds what the screen shows: the figures as published, where the version has them
        with db.connection() as conn:
            stored = view_api.stored_series(conn, session_id, ctx, version)
    result = compute_pl(
        ctx,
        stored=stored,
        stored_name=draft.versionName,
        selected=selected,
        drivers=draft.drivers,
        overrides=draft.overrides,
        custom=draft.custom,
        adjustments=draft.adjustments,
        methods=draft.methods,
        view=view,
        compare=compare,
    )
    return result, draft, ctx


def _set(text: str | None, default: tuple[str, ...] = ()) -> set[str]:
    return set(default) if text is None else {x for x in text.split(",") if x}


@router.get("/pl.xlsx")
def export_xlsx(
    scenario: str | None = Query(default=None, max_length=10),
    compare: str = Query(default="budget", max_length=10),
    view: str = Query(default="fn", pattern="^(fn|type)$"),
    fold: str | None = Query(default=None, max_length=60),
    open: str | None = Query(default=None, max_length=300),  # noqa: A002  (the screen's name for it)
    version: str | None = Query(default=None, pattern="^(official|mine|[0-9]{1,9})$"),  # a published version shown read-only (4.9b, 4.11b)
    session_id: str = Depends(sessions.require),
) -> Response:
    result, draft, ctx = _result(session_id, scenario, compare, view, version)
    data = build_workbook(
        result.table,
        version_name=draft.versionName,
        draft_label=draft.versionName if version else drafts.DRAFT_LABEL,
        as_of=ctx.history.as_of.isoformat(),
        adjustments=draft.adjustments,
        account_names={a.code: a.name for a in ctx.history.dims.accounts},
        fold=_set(fold),
        opened=_set(open, DEFAULT_OPEN),
        result=result.result,
    )
    return Response(
        content=data,
        media_type=XLSX,
        headers={"Content-Disposition": 'attachment; filename="forecast-studio-pl.xlsx"', "Cache-Control": "no-store"},
    )


@router.get("/pl.csv")
def export_csv(
    scenario: str | None = Query(default=None, max_length=10),
    compare: str = Query(default="budget", max_length=10),
    view: str = Query(default="fn", pattern="^(fn|type)$"),
    version: str | None = Query(default=None, pattern="^(official|mine|[0-9]{1,9})$"),
    session_id: str = Depends(sessions.require),
) -> Response:
    result, _draft, _ctx = _result(session_id, scenario, compare, view, version)
    if not result.table.rows:
        raise ApiError(404, "not_found", "There is nothing to export.")
    return Response(
        content=build_csv(result.table),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="forecast-studio-pl.csv"', "Cache-Control": "no-store"},
    )
