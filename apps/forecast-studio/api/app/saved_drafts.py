"""Saved drafts (milestone 4.9, part A): a visitor keeps a copy of the draft they are working on under a name, lists their saved drafts,
opens one again and deletes one.

A saved draft is one more `plan.ForecastVersion` row of the session (Status Draft, `SavedName` set) with its own copy of the driver sets,
adjustments and acknowledgements. The row the visitor works on never has a name (`drafts.current()` skips named rows), so saving and
opening never change what publishing, the calculation or the history see. Opening copies: the saved draft stays as it is.

The columns come with database migration V021. The API can start before that migration has been applied (the two deploys run at the
same time): until then the list says `available: false`, saving and opening answer 503 and everything else works as before.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from . import context, db, drafts, sessions, textfilter
from .errors import ApiError, DataUnavailable
from .schemas import DraftState, SavedDraftOut, SavedDraftsOut, SaveDraftRequest

router = APIRouter()

NAME_LENGTH = 30  # the column's width
DEFAULT_LIMIT = 5


def _limit_setting(conn) -> int:
    row = conn.cursor().execute("SELECT SettingValue FROM [plan].[Setting] WHERE SettingKey = N'Draft.MaxSavedPerSession'").fetchone()
    try:
        return max(0, int(row[0])) if row else DEFAULT_LIMIT
    except ValueError:
        return DEFAULT_LIMIT


def _require_available(conn) -> None:
    if not drafts.saved_available(conn):
        raise ApiError(503, "saved_unavailable", "Saved drafts are not available yet. Please try again in a few minutes.")


def _saved(conn, session_id: str) -> list[tuple[drafts.Row, str, str]]:
    """The session's saved drafts as (row, name, saved at), newest first."""
    rows = (
        conn.cursor()
        .execute(
            "SELECT VersionId, [Status], AsOfDate, VersionName, UpdatedAtUtc, SavedName, SavedAtUtc FROM [plan].[ForecastVersion] "
            "WHERE SessionId = ? AND SavedName IS NOT NULL AND IsOfficial = 0 ORDER BY SavedAtUtc DESC, VersionId DESC",
            session_id,
        )
        .fetchall()
    )
    return [(drafts.Row(int(r[0]), r[1], r[2], r[3], r[4].isoformat() + "Z"), r[5], r[6].isoformat() + "Z") for r in rows]


def _is_unsaved(conn, session_id: str, ctx: context.Context, saved: list[tuple[drafts.Row, str, str]]) -> bool:
    """The draft being worked on has changes that exist nowhere else: it is not published, and it differs from the default drivers, from
    the official starting point and from every saved draft. The pages ask before they replace such a draft."""
    row = drafts.current(conn, session_id)
    if row is None or row.status in drafts.LOCKED:
        return False
    mine = drafts.forecast_of(drafts.load(conn, session_id, ctx, row))
    fresh = [drafts.forecast_of(DraftState()), drafts.forecast_of(DraftState(drivers=drafts._official_drivers(conn, ctx)))]
    return mine not in fresh + [drafts.forecast_of(drafts.load(conn, session_id, ctx, snap)) for snap, _, _ in saved]


def listing(conn, session_id: str, ctx: context.Context) -> SavedDraftsOut:
    if not drafts.saved_available(conn):
        return SavedDraftsOut(available=False, limit=0, drafts=[], unsaved=False, fromSaved=None)
    row = drafts.current(conn, session_id)
    ui = drafts.load(conn, session_id, ctx, row).ui if row else None
    saved = _saved(conn, session_id)
    return SavedDraftsOut(
        available=True,
        limit=_limit_setting(conn),
        drafts=[SavedDraftOut(id=r.version_id, name=name, savedAt=at) for r, name, at in saved],
        unsaved=_is_unsaved(conn, session_id, ctx, saved),
        fromSaved=ui.fromSaved if ui else None,
    )


def _clean_name(value: str) -> str:
    try:
        name = textfilter.clean(value, "name", NAME_LENGTH)
    except textfilter.TextError as exc:
        raise ApiError(422, "refused_text", str(exc)) from exc
    if not name:
        raise ApiError(422, "refused_text", "Give the saved draft a name.")
    return name


def _copy_rows(conn, source_id: int, saved_name: str) -> int:
    """A copy of the working draft, its driver sets, adjustments and acknowledgements, under a name."""
    cur = conn.cursor()
    cur.execute(
        "SET NOCOUNT ON; DECLARE @t TABLE (id INT); "
        "INSERT INTO [plan].[ForecastVersion] (VersionName, AsOfDate, [Status], ForecastCase, SessionId, IsOfficial, IsSeed, "
        "EngineVersion, ParentVersionId, SavedName, SavedAtUtc) "
        "OUTPUT INSERTED.VersionId INTO @t "
        "SELECT VersionName, AsOfDate, N'Draft', ForecastCase, SessionId, 0, 0, EngineVersion, ParentVersionId, ?, SYSUTCDATETIME() "
        "FROM [plan].[ForecastVersion] WHERE VersionId = ?; SELECT id FROM @t;",
        saved_name,
        source_id,
    )
    new_id = int(cur.fetchone()[0])
    cur.execute(
        "INSERT INTO [plan].[DriverSet] (VersionId, ScenarioId, ScenarioName, DriversJson) "
        "SELECT ?, ScenarioId, ScenarioName, DriversJson FROM [plan].[DriverSet] WHERE VersionId = ?",
        new_id,
        source_id,
    )
    cur.execute(
        "INSERT INTO [plan].[Adjustment] (VersionId, ScenarioId, AccountCode, Scope, MonthsJson, AdjType, Unit, Amount, Spread, "
        "TargetMonth, Comment, Source, IsActive) "
        "SELECT ?, ScenarioId, AccountCode, Scope, MonthsJson, AdjType, Unit, Amount, Spread, TargetMonth, Comment, Source, IsActive "
        "FROM [plan].[Adjustment] WHERE VersionId = ?",
        new_id,
        source_id,
    )
    cur.execute(
        "INSERT INTO [plan].[Acknowledgement] (VersionId, NoteId, NoteText, Comment) "
        "SELECT ?, NoteId, NoteText, Comment FROM [plan].[Acknowledgement] WHERE VersionId = ?",
        new_id,
        source_id,
    )
    return new_id


def _delete(conn, session_id: str, saved_id: int) -> None:
    cur = conn.cursor()
    try:
        cur.execute("EXEC [plan].[usp_DeleteSavedDraft] @VersionId = ?, @SessionId = ?", saved_id, session_id)
    except Exception as exc:
        if "50032" in str(exc):
            raise ApiError(404, "no_such_saved_draft", "That saved draft is not there any more. Please reload the page.") from exc
        raise


def save_current(conn, session_id: str, ctx: context.Context, body: SaveDraftRequest) -> SavedDraftsOut:
    name = _clean_name(body.name)
    _require_available(conn)
    row = drafts.current(conn, session_id, lock=True)
    if row is None or row.status in drafts.LOCKED:
        raise ApiError(409, "nothing_to_save", "There is no unpublished draft to save. A published version is kept in the history.")
    existing = {n.lower(): r.version_id for r, n, _ in _saved(conn, session_id)}
    taken = existing.get(name.lower())
    if taken is not None:
        if not body.replace:
            raise ApiError(409, "name_taken", f'You already have a saved draft called "{name}".')
        _delete(conn, session_id, taken)
        existing.pop(name.lower())
    if len(existing) >= _limit_setting(conn):
        raise ApiError(
            409, "saved_limit", f"You can keep {_limit_setting(conn)} saved drafts. Delete one to make room."
        )
    _copy_rows(conn, row.version_id, name)
    return listing(conn, session_id, ctx)


def _call(session_id: str, action):
    drafts._limit(session_id)
    ctx = context.get()
    try:
        with db.connection() as conn:
            return action(conn, ctx)
    except ApiError:
        raise
    except Exception as exc:
        raise DataUnavailable from exc


@router.get("/drafts/saved", response_model=SavedDraftsOut)
def list_saved(session_id: str = Depends(sessions.require)) -> SavedDraftsOut:
    ctx = context.get()
    try:
        with db.connection() as conn:
            return listing(conn, session_id, ctx)
    except ApiError:
        raise
    except Exception as exc:
        raise DataUnavailable from exc


@router.post("/drafts/saved", response_model=SavedDraftsOut)
def post_saved(body: SaveDraftRequest, session_id: str = Depends(sessions.require)) -> SavedDraftsOut:
    """Keep a copy of the draft being worked on under a name."""
    return _call(session_id, lambda conn, ctx: save_current(conn, session_id, ctx, body))


@router.delete("/drafts/saved/{saved_id}", response_model=SavedDraftsOut)
def delete_saved(saved_id: int, session_id: str = Depends(sessions.require)) -> SavedDraftsOut:
    def action(conn, ctx):
        _require_available(conn)
        _delete(conn, session_id, saved_id)
        return listing(conn, session_id, ctx)

    return _call(session_id, action)
