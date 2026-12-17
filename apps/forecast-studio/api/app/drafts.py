"""The visitor's draft: GET/PUT/DELETE /drafts/current (autosave, FORECAST_STUDIO.md sections 2 and 7).

A draft is one `plan.ForecastVersion` row (Status Draft, SessionId = the session) with its `plan.DriverSet`, `plan.Adjustment` and
`plan.Acknowledgement` rows. Only the tables and rights of DATA_CONTRACT.md are used; no migration. Three consequences of those rights:

* `plan.DriverSet` has no DELETE for the API, so a scenario that is removed from the draft is overwritten with `{}` (an empty
  object means "not set"), and an empty `base` means "the default drivers".
* The page state (scenario shown, steps opened, banner) is stored as one more DriverSet row with the scenario id `_ui`, and the
  baseline choices (method per series, and what "Align drivers to statistics" replaced, for undo) as `_baseline`. Publishing
  (milestone 4.7) must skip both.
* `plan.Adjustment` has no column for the browser's adjustment id, so ids are numbered 1, 2, 3 ... in the saved order.

The draft belongs to the session that made it. Nothing here reads another session's rows, except the drivers of the latest official
version (`new_version`, source "official"), which everyone may see.

The session's current version is its newest row. Its workflow (Draft, Submitted, Approved, Published; the routes are in
app/publish_api.py) decides what a save may do:
  * Submitted or Approved: a change of the forecast sends it back to Draft. The page state and the acknowledgements do not.
  * Published (or Archived, no longer shown): read-only. Only the page state is still saved; "Start again with..." starts the next.

Months are stored as positions of the window of `ForecastVersion.AsOfDate`. After a monthly roll a draft is moved to today's window
when it is read (app/rolls.py), so every value stays with its calendar month.
"""

from __future__ import annotations

import calendar
import json
import time
from dataclasses import dataclass
from datetime import date

from fastapi import APIRouter, Depends

from engine import ENGINE_VERSION
from engine.drivers import Adjustment, Drivers

from . import adjustments as adjustment_rules
from . import context, db, rolls, sessions, settings
from .errors import ApiError, DataUnavailable
from .ratelimit import DbLimiter
from .schemas import AckIn, BaselineChoices, CustomScenario, DraftOut, DraftSaved, DraftState, NewDraftRequest, UiState

router = APIRouter()
UI_ROW = "_ui"
BASELINE_ROW = "_baseline"
EMPTY = "{}"
LOCKED = ("Published", "Archived")


# What the visitor sees as the name of the draft (top bar, version popover, chart legend, Excel header). The stored version name
# (`draft_name`, "FC Dec-26") is the same as the name of the last published version, so it is never shown as the draft's own name.
DRAFT_LABEL = "Your draft"


def draft_name(first_forecast_month: date) -> str:
    """`FC <Mon-YY of the first forecast month>` (DATA_CONTRACT.md, plan.ForecastVersion)."""
    return f"FC {calendar.month_abbr[first_forecast_month.month]}-{first_forecast_month.year % 100:02d}"


@dataclass(frozen=True)
class Row:
    version_id: int
    status: str  # as stored
    as_of: date
    name: str
    updated: str

    def shown(self, as_of: date) -> str:
        """The status the pages show. A submission or approval of older actuals no longer counts."""
        if self.status in LOCKED:
            return "Published"
        return self.status if self.as_of == as_of else "Draft"


_RECHECK_SECONDS = 30
_saved_column = {"found": False, "checked": -1e9}


def saved_available(conn) -> bool:
    """True when the database has migration V021 (the column SavedName). The API may start before the database deploy has run; until
    then nothing touches the column and the app works as it did. A missing column is looked for again every 30 seconds."""
    if _saved_column["found"]:
        return True
    now = time.monotonic()
    if now - _saved_column["checked"] < _RECHECK_SECONDS:
        return False
    _saved_column["checked"] = now
    _saved_column["found"] = conn.cursor().execute("SELECT COL_LENGTH(N'plan.ForecastVersion', N'SavedName')").fetchone()[0] is not None
    return _saved_column["found"]


def forget_saved_check() -> None:
    """For tests: look at the database again at the next question."""
    _saved_column.update(found=False, checked=-1e9)


def current(conn, session_id: str, *, lock: bool = False, published_only: bool = False) -> Row | None:
    """The session's newest version that is not a saved draft. `lock` holds it to the end of the transaction, so a save and a publish
    cannot cross."""
    hint = " WITH (UPDLOCK)" if lock else ""
    only = " AND [Status] IN (N'Published', N'Archived')" if published_only else ""
    named = " AND SavedName IS NULL" if saved_available(conn) else ""
    row = (
        conn.cursor()
        .execute(
            f"SELECT TOP (1) VersionId, [Status], AsOfDate, VersionName, UpdatedAtUtc FROM [plan].[ForecastVersion]{hint} "
            f"WHERE SessionId = ? AND IsOfficial = 0{only}{named} ORDER BY VersionId DESC",
            session_id,
        )
        .fetchone()
    )
    return Row(int(row[0]), row[1], row[2], row[3], row[4].isoformat() + "Z") if row else None


def saved_row(conn, session_id: str, saved_id: int) -> tuple[Row, str]:
    """A saved draft of this session and its name. Another session's, or a number that is not a saved draft, is "not found"."""
    row = None
    if saved_available(conn):
        row = (
            conn.cursor()
            .execute(
                "SELECT VersionId, [Status], AsOfDate, VersionName, UpdatedAtUtc, SavedName FROM [plan].[ForecastVersion] "
                "WHERE VersionId = ? AND SessionId = ? AND SavedName IS NOT NULL AND IsOfficial = 0",
                saved_id,
                session_id,
            )
            .fetchone()
        )
    if row is None:
        raise ApiError(404, "no_such_saved_draft", "That saved draft is not there any more. Please reload the page.")
    return Row(int(row[0]), row[1], row[2], row[3], row[4].isoformat() + "Z"), row[5]


def load(conn, session_id: str, ctx: context.Context, row: Row | None = None) -> DraftOut:
    name = draft_name(ctx.history.months[0])
    row = row or current(conn, session_id)
    if row is None:
        return DraftOut(exists=False, versionName=name, updatedAt=None, asOf=ctx.history.as_of)
    cur = conn.cursor()
    version_id, saved_as_of = row.version_id, row.as_of
    drivers: Drivers | None = None
    overrides: dict[str, Drivers] = {}
    custom: list[CustomScenario] = []
    ui = UiState()
    choices = BaselineChoices()
    for scenario_id, scenario_name, text in cur.execute(
        "SELECT ScenarioId, ScenarioName, DriversJson FROM [plan].[DriverSet] WHERE VersionId = ? ORDER BY ScenarioId", version_id
    ).fetchall():
        if text.strip() == EMPTY:
            continue
        if scenario_id == UI_ROW:
            ui = UiState.model_validate_json(text)
        elif scenario_id == BASELINE_ROW:
            choices = BaselineChoices.model_validate_json(text)
        elif scenario_id == "base":
            drivers = Drivers.model_validate_json(text)
        elif scenario_id in ("up", "down"):
            overrides[scenario_id] = Drivers.model_validate_json(text)
        else:
            custom.append(CustomScenario(id=scenario_id, name=scenario_name, drivers=Drivers.model_validate_json(text)))
    adjustments = []
    for i, (acc, scope, months_json, kind, unit, amount, spread, target, comment, source, active) in enumerate(
        cur.execute(
            "SELECT AccountCode, Scope, MonthsJson, AdjType, Unit, Amount, Spread, TargetMonth, Comment, [Source], IsActive "
            "FROM [plan].[Adjustment] WHERE VersionId = ? ORDER BY AdjustmentId",
            version_id,
        ).fetchall(),
        start=1,
    ):
        target_index = rolls.months_after(saved_as_of, target) - 1 if target else 0  # in the window it was saved in
        adjustments.append(
            Adjustment(
                id=i,
                acc=acc,
                months=json.loads(months_json),
                type=kind,
                unit=unit,
                amount=float(amount),
                spread=spread,
                target=target_index,
                where=scope or "All",
                comment=comment,
                source=source,
                on=bool(active),
            )  # fmt: skip
        )
    acks = [
        AckIn(noteId=n, text=t, comment=c or "(no comment)")
        for n, t, c in cur.execute(
            "SELECT NoteId, NoteText, Comment FROM [plan].[Acknowledgement] WHERE VersionId = ? ORDER BY CreatedAtUtc, NoteId", version_id
        ).fetchall()
    ]
    stored = DraftOut(
        exists=True,
        versionName=name,
        updatedAt=row.updated,
        versionId=row.version_id,
        status=row.shown(ctx.history.as_of),
        publishedName=row.name if row.status in LOCKED else None,
        hasPublished=row.status in LOCKED or current(conn, session_id, published_only=True) is not None,
        drivers=drivers,
        overrides=overrides,  # type: ignore[arg-type]
        custom=custom,
        adjustments=adjustments,
        acknowledgements=acks,
        ui=ui,
        methods=choices.methods,
        align=choices.align,
        asOf=ctx.history.as_of,
    )
    return rolls.move_draft(stored, saved_as_of, ctx.history.as_of, ctx.defaults)


def forecast_of(state: DraftState, *, comments: bool = False) -> str:
    """Everything in a draft that changes its numbers (and, with `comments`, its acknowledgements), in one comparable form."""
    adjustments = []
    for a in state.adjustments:
        values = a.model_dump(exclude={"id"})  # ids are renumbered when a draft is read
        values["amount"] = round(a.amount, 2)  # the column holds cents
        values["target"] = a.target if a.type == "shift" else 0
        adjustments.append(values)
    out = {
        "drivers": state.drivers.model_dump() if state.drivers else None,
        "overrides": {sid: d.model_dump() for sid, d in state.overrides.items()},
        "custom": sorted((c.model_dump() for c in state.custom), key=lambda c: c["id"]),
        "adjustments": adjustments,
        "methods": state.methods,
        "align": {sid: record.model_dump() for sid, record in state.align.items()},
    }
    if comments:
        out["acknowledgements"] = sorted((a.noteId, a.comment) for a in state.acknowledgements)
    return json.dumps(out, sort_keys=True, default=str)


def _insert(conn, session_id: str, ctx: context.Context, parent: int | None = None) -> int:
    cur = conn.cursor()
    cur.execute(
        "SET NOCOUNT ON; DECLARE @t TABLE (id INT); "
        "INSERT INTO [plan].[ForecastVersion] "
        "(VersionName, AsOfDate, [Status], ForecastCase, SessionId, IsOfficial, IsSeed, EngineVersion, ParentVersionId) "
        "OUTPUT INSERTED.VersionId INTO @t VALUES (?, ?, N'Draft', N'Base', ?, 0, 0, ?, ?); SELECT id FROM @t;",
        draft_name(ctx.history.months[0]),
        ctx.history.as_of,
        session_id,
        ENGINE_VERSION,
        parent,
    )
    return int(cur.fetchone()[0])


def _put_set(cur, version_id: int, existing: set[str], sid: str, scenario_name: str, text: str) -> None:
    if sid in existing:
        cur.execute(
            "UPDATE [plan].[DriverSet] SET ScenarioName = ?, DriversJson = ?, UpdatedAtUtc = SYSUTCDATETIME() "
            "WHERE VersionId = ? AND ScenarioId = ?",
            scenario_name,
            text,
            version_id,
            sid,
        )
    else:
        cur.execute(
            "INSERT INTO [plan].[DriverSet] (VersionId, ScenarioId, ScenarioName, DriversJson) VALUES (?, ?, ?, ?)",
            version_id,
            sid,
            scenario_name,
            text,
        )


def _existing_sets(cur, version_id: int) -> set[str]:
    return {r[0] for r in cur.execute("SELECT ScenarioId FROM [plan].[DriverSet] WHERE VersionId = ?", version_id).fetchall()}


def save(conn, session_id: str, ctx: context.Context, state: DraftState) -> DraftSaved:  # noqa: PLR0915
    name = draft_name(ctx.history.months[0])
    if state.asOf:  # a page opened before a monthly roll still counts its months from the old window
        state = rolls.move_draft(state, state.asOf, ctx.history.as_of, ctx.defaults)
    for a in state.adjustments:
        if a.type == "shift" and a.target >= len(ctx.history.months):
            raise ApiError(422, "invalid_input", "An adjustment points at a month outside the forecast.")
    clash = adjustment_rules.replace_clash(state.adjustments)
    if clash:
        name = next((x.name for x in ctx.history.dims.accounts if x.code == clash[0]), clash[0])
        raise ApiError(422, "invalid_input", adjustment_rules.clash_message(name, ctx.history.months[clash[1]]))
    cur = conn.cursor()
    row = current(conn, session_id, lock=True)
    if row and row.status in LOCKED:
        if forecast_of(state, comments=True) != forecast_of(load(conn, session_id, ctx, row), comments=True):
            raise ApiError(409, "published_locked", "This version is published and cannot be changed. Choose Start again with… first.")
        _put_set(cur, row.version_id, _existing_sets(cur, row.version_id), UI_ROW, "Page state", state.ui.model_dump_json())
        return DraftSaved(versionName=name, updatedAt=row.updated, status="Published")
    status = "Draft"
    if row is None:
        version_id = _insert(conn, session_id, ctx)
    else:
        version_id = row.version_id
        status = row.shown(ctx.history.as_of)
        if status != "Draft" and forecast_of(state) != forecast_of(load(conn, session_id, ctx, row)):
            status = "Draft"
        cur.execute(
            "UPDATE [plan].[ForecastVersion] SET UpdatedAtUtc = SYSUTCDATETIME(), AsOfDate = ?, VersionName = ?, EngineVersion = ? "
            "WHERE VersionId = ?",
            ctx.history.as_of,
            name,
            ENGINE_VERSION,
            version_id,
        )
        if status == "Draft" and row.status != "Draft":
            _back_to_draft(cur, version_id)

    # ---- driver sets (no DELETE right: a removed scenario is overwritten with {})
    wanted: dict[str, tuple[str, str]] = {UI_ROW: ("Page state", state.ui.model_dump_json())}
    choices = BaselineChoices(methods=state.methods, align=state.align)
    wanted[BASELINE_ROW] = ("Baseline choices", choices.model_dump_json())
    wanted["base"] = ("Base", state.drivers.model_dump_json() if state.drivers else EMPTY)
    for sid in ("up", "down"):
        d = state.overrides.get(sid)
        wanted[sid] = ({"up": "Upside", "down": "Downside"}[sid], d.model_dump_json() if d else EMPTY)
    for c in state.custom:
        wanted[c.id] = (c.name, c.drivers.model_dump_json())
    existing = _existing_sets(cur, version_id)
    for sid in existing - set(wanted):
        cur.execute(
            "UPDATE [plan].[DriverSet] SET DriversJson = ?, UpdatedAtUtc = SYSUTCDATETIME() WHERE VersionId = ? AND ScenarioId = ?",
            EMPTY,
            version_id,
            sid,
        )
    for sid, (scenario_name, text) in wanted.items():
        _put_set(cur, version_id, existing, sid, scenario_name, text)

    # ---- adjustments and acknowledgements (replaced as a whole)
    cur.execute("DELETE FROM [plan].[Adjustment] WHERE VersionId = ?", version_id)
    months = ctx.history.months
    for a in state.adjustments:
        cur.execute(
            "INSERT INTO [plan].[Adjustment] (VersionId, ScenarioId, AccountCode, Scope, MonthsJson, AdjType, Unit, Amount, Spread, "
            "TargetMonth, Comment, [Source], IsActive) VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            version_id,
            a.acc,
            a.where,
            json.dumps(a.months),
            a.type,
            a.unit,
            a.amount,
            a.spread,
            months[a.target] if a.type == "shift" else None,
            a.comment,
            a.source,
            1 if a.on else 0,
        )
    cur.execute("DELETE FROM [plan].[Acknowledgement] WHERE VersionId = ?", version_id)
    for ack in {a.noteId: a for a in state.acknowledgements}.values():
        cur.execute(
            "INSERT INTO [plan].[Acknowledgement] (VersionId, NoteId, NoteText, Comment) VALUES (?, ?, ?, ?)",
            version_id,
            ack.noteId,
            ack.text,
            ack.comment,
        )
    updated = cur.execute("SELECT UpdatedAtUtc FROM [plan].[ForecastVersion] WHERE VersionId = ?", version_id).fetchone()[0]
    return DraftSaved(versionName=name, updatedAt=updated.isoformat() + "Z", status=status)


def _back_to_draft(cur, version_id: int) -> None:
    cur.execute(
        "UPDATE [plan].[ForecastVersion] SET [Status] = N'Draft', SubmittedAtUtc = NULL, ApprovedAtUtc = NULL "
        "WHERE VersionId = ? AND [Status] IN (N'Submitted', N'Approved')",
        version_id,
    )


def _official_drivers(conn, ctx: context.Context) -> Drivers | None:
    """The drivers of the latest official version, moved to today's months. None (the defaults) when it stored none."""
    row = (
        conn.cursor()
        .execute(
            "SELECT s.DriversJson, v.AsOfDate FROM (SELECT TOP (1) VersionId, AsOfDate FROM [plan].[ForecastVersion] "
            "WHERE IsOfficial = 1 AND [Status] = N'Published' ORDER BY AsOfDate DESC) v "
            "JOIN [plan].[DriverSet] s ON s.VersionId = v.VersionId AND s.ScenarioId = N'base'"
        )
        .fetchone()
    )
    if row is None or row[0].strip() == EMPTY:
        return None
    try:
        drivers = Drivers.model_validate_json(row[0])
    except ValueError:  # stored by an older engine
        return None
    drivers = rolls.roll_drivers(drivers, rolls.months_after(row[1], ctx.history.as_of), ctx.defaults)
    return None if drivers == ctx.defaults else drivers


def new_version(conn, session_id: str, ctx: context.Context, source: str, saved_id: int | None = None) -> DraftOut:
    """A draft to work on: from the default drivers, from the latest official version, from the visitor's own last published one or
    from one of their saved drafts (a copy: the saved draft stays as it is). A published version stays as it is and a new row is made;
    an unpublished draft is replaced (the pages offer to save it first)."""
    row = current(conn, session_id, lock=True)
    before = load(conn, session_id, ctx, row) if row else None
    ui = UiState(bannerDismissed=bool(before and before.ui.bannerDismissed))
    parent = None
    if source == "saved":
        if saved_id is None:
            raise ApiError(422, "invalid_input", "Say which saved draft to open.")
        saved, saved_name = saved_row(conn, session_id, saved_id)
        opened = load(conn, session_id, ctx, saved)
        state = DraftState.model_validate(opened.model_dump(include=set(DraftState.model_fields)))
        state = state.model_copy(update={"ui": ui.model_copy(update={"fromSaved": saved_name}), "asOf": ctx.history.as_of})
    elif source == "mine":
        mine = current(conn, session_id, published_only=True)
        if mine is None:
            raise ApiError(409, "nothing_published", "You have not published a version yet.")
        published = load(conn, session_id, ctx, mine)
        state = DraftState.model_validate(published.model_dump(include=set(DraftState.model_fields)))
        state = state.model_copy(update={"ui": ui, "asOf": ctx.history.as_of})
        parent = mine.version_id
    elif source == "official":
        state = DraftState(drivers=_official_drivers(conn, ctx), ui=ui)
    else:
        state = DraftState(ui=ui)
    if row and row.status in LOCKED:
        _insert(conn, session_id, ctx, parent)
    elif row:
        _back_to_draft(conn.cursor(), row.version_id)
    save(conn, session_id, ctx, state)
    return load(conn, session_id, ctx)


def _limit(session_id: str) -> None:
    with db.connection() as conn:
        DbLimiter(conn).hit(f"draft:{session_id}", 60, settings.limit_draft_per_minute())


@router.get("/drafts/current", response_model=DraftOut)
def get_draft(session_id: str = Depends(sessions.require)) -> DraftOut:
    ctx = context.get()
    try:
        with db.connection() as conn:
            return load(conn, session_id, ctx)
    except ApiError:
        raise
    except Exception as exc:
        raise DataUnavailable from exc


@router.put("/drafts/current", response_model=DraftSaved)
def put_draft(state: DraftState, session_id: str = Depends(sessions.require)) -> DraftSaved:
    _limit(session_id)
    ctx = context.get()
    try:
        with db.connection() as conn:
            return save(conn, session_id, ctx, state)
    except ApiError:
        raise
    except Exception as exc:
        raise DataUnavailable from exc


def _start_again(session_id: str, source: str, saved_id: int | None = None) -> DraftOut:
    _limit(session_id)
    ctx = context.get()
    try:
        with db.connection() as conn:
            return new_version(conn, session_id, ctx, source, saved_id)
    except ApiError:
        raise
    except Exception as exc:
        raise DataUnavailable from exc


@router.post("/drafts", response_model=DraftOut)
def post_draft(body: NewDraftRequest, session_id: str = Depends(sessions.require)) -> DraftOut:
    """Start again with… (defaults, the latest official version, the visitor's own last published one, or a saved draft)."""
    return _start_again(session_id, body.source, body.savedId)


@router.delete("/drafts/current", response_model=DraftSaved)
def reset_draft(session_id: str = Depends(sessions.require)) -> DraftSaved:
    """Start again from the default drivers (the same as POST /drafts with source "defaults")."""
    draft = _start_again(session_id, "defaults")
    return DraftSaved(versionName=draft.versionName, updatedAt=draft.updatedAt or "", status=draft.status)
