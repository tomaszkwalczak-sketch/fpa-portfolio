"""Hide a visitor's published version from Power BI and the app (moderation; run by the owner).

Usage (repository root; FINANCEHUB_CONN says which database, and for Azure ``az login`` first, see database/.env.example)::

    python database/tools/hide_version.py            # list the visitor versions that are visible now
    python database/tools/hide_version.py 1234       # hide version 1234 (the number at the end of its name), after a question

It calls plan.usp_ArchiveVersion, which deletes the version's published figures and keeps the version row. This cannot be undone.
Official and seed versions are refused. Power BI shows the change after its next refresh.
"""

from __future__ import annotations

import argparse
import contextlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import migrate  # noqa: E402

VISIBLE = "[Status] = N'Published' AND IsOfficial = 0 AND IsSeed = 0"


def visible_versions(conn) -> list:
    return conn.cursor().execute(
        "SELECT VersionId, VersionName, PublishedBy, Comment, PublishedAtUtc FROM [plan].[ForecastVersion] "
        f"WHERE {VISIBLE} ORDER BY PublishedAtUtc DESC, VersionId DESC"
    ).fetchall()


def describe(row) -> str:
    """One line. The texts were typed by a visitor, so they are printed quoted: control characters cannot reach the terminal."""
    version_id, name, by, comment, published = row
    return f"{version_id:>6}  {published:%Y-%m-%d %H:%M} UTC  name {name!r}  by {by!r}  comment {comment!r}"


def hide(conn, version_id: int) -> None:
    sql = f"SELECT 1 FROM [plan].[ForecastVersion] WHERE VersionId = ? AND {VISIBLE}"
    if not conn.cursor().execute(sql, version_id).fetchone():
        raise ValueError(f"Version {version_id} is not a visible visitor version: nothing was changed.")
    conn.cursor().execute("EXEC [plan].[usp_ArchiveVersion] @VersionId = ?, @SessionId = NULL", version_id)
    conn.commit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("version_id", type=int, nargs="?", help="leave out to list the visible visitor versions")
    parser.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    args = parser.parse_args(argv)
    with contextlib.suppress(ImportError):
        from dotenv import load_dotenv

        load_dotenv(HERE.parent / ".env")
    conn = migrate.connect()
    try:
        rows = visible_versions(conn)
        if args.version_id is None:
            print("\n".join(describe(r) for r in rows) or "No visitor version is visible.")
            return 0
        match = [r for r in rows if r[0] == args.version_id]
        if not match:
            print(f"Version {args.version_id} is not a visible visitor version: nothing was changed.")
            return 1
        print(describe(match[0]))
        if not args.yes and input("Hide this version? It cannot be undone. Type yes: ").strip().lower() != "yes":
            print("Nothing was changed.")
            return 1
        hide(conn, args.version_id)
        print("Hidden. Power BI shows the change after its next refresh.")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
