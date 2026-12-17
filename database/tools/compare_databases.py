"""Compare two FinanceHub databases (for example the local one and Azure SQL). Read-only: it only runs SELECT statements.

Usage (from the ``database`` folder)::

    # the left database is FINANCEHUB_CONN, the right one AZURE_FINANCEHUB_CONN (set both in the shell; never commit them)
    python tools/compare_databases.py
    python tools/compare_databases.py --out parity.md --schemas demo rpt

For every table and view of the chosen schemas it compares: the column list and types, the row count and the sum of every
numeric column (amount totals, counts, keys). It also lists, apart, the values that are expected to differ between two
databases built at different times (publish times of versions, job runs). The exit code is 1 when something that is
not expected differs. Connection strings are never printed.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import sys
from decimal import Decimal
from pathlib import Path

DEFAULT_SCHEMAS = ["demo", "plan", "ap", "app", "rpt", "dbo"]
NUMERIC_TYPES = {"decimal", "numeric", "money", "smallmoney", "float", "real", "int", "bigint", "smallint", "tinyint", "bit"}

# Numbers the database generates (identity values). They differ between two databases by nature (local tests used up numbers),
# so they are not compared as sums; instead every version is compared BY NAME (see per_version_fingerprint).
GENERATED = {"VersionId", "ScenarioKey", "JobRunId"}
GENERATED_BY_OBJECT = {"rpt.Scenario": {"SortOrder"}}

# object -> why a difference is expected (the row count or the sums may differ)
EXPECTED = {
    "app.JobRun": "one row per job run: the local database ran the roll-forward on two days, Azure ran it once",
    "dbo.SchemaVersion": "only the apply time differs by nature; counts and versions must still be equal",
}


def connect(variable: str):
    import pyodbc

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import azure_auth  # noqa: F401

    value = os.environ.get(variable)
    if not value:
        raise SystemExit(f"{variable} is not set")
    conn = pyodbc.connect(value, autocommit=True)
    conn.cursor().execute("SET LOCK_TIMEOUT 30000")
    return conn


def objects(conn, schemas):
    sql = (
        "SELECT s.name, o.name, o.type FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id "
        "WHERE o.type IN ('U','V') AND o.is_ms_shipped = 0 AND s.name IN ({}) ORDER BY s.name, o.name"
    ).format(",".join("?" * len(schemas)))
    return [(r[0], r[1]) for r in conn.cursor().execute(sql, *schemas).fetchall()]


def columns(conn, schema, name):
    sql = (
        "SELECT c.name, t.name, c.max_length, c.precision, c.scale FROM sys.columns c "
        "JOIN sys.types t ON t.user_type_id = c.user_type_id WHERE c.object_id = OBJECT_ID(?) ORDER BY c.column_id"
    )
    return [tuple(r) for r in conn.cursor().execute(sql, f"[{schema}].[{name}]").fetchall()]


def fingerprint(conn, schema, name, cols):
    """(row count, {numeric column: sum})."""
    numeric = [c[0] for c in cols if c[1] in NUMERIC_TYPES]
    parts = ["COUNT_BIG(*)"] + [f"SUM(CAST([{c}] AS DECIMAL(38,6)))" for c in numeric]
    row = conn.cursor().execute(f"SELECT {', '.join(parts)} FROM [{schema}].[{name}]").fetchone()
    sums = {c: (Decimal(0) if v is None else Decimal(v)) for c, v in zip(numeric, row[1:], strict=True)}
    return int(row[0]), sums


def per_version_fingerprint(conn, schema, name, cols):
    """Row counts and numeric sums per version NAME, for tables and views that carry VersionId or ScenarioKey."""
    names = {c[0] for c in cols}
    if "ScenarioKey" in names:
        join, label = "JOIN [rpt].[Scenario] s ON s.ScenarioKey = t.ScenarioKey", "s.[Scenario]"
    elif "VersionId" in names:
        join, label = "JOIN [plan].[ForecastVersion] v ON v.VersionId = t.VersionId", "v.[VersionName]"
    else:
        return None
    skip = GENERATED | GENERATED_BY_OBJECT.get(f"{schema}.{name}", set())
    numeric = [c[0] for c in cols if c[1] in NUMERIC_TYPES and c[0] not in skip and not c[0].endswith("Key")]
    parts = [f"{label}", "COUNT_BIG(*)"] + [f"SUM(CAST(t.[{c}] AS DECIMAL(38,6)))" for c in numeric]
    sql = f"SELECT {', '.join(parts)} FROM [{schema}].[{name}] t {join} GROUP BY {label} ORDER BY {label}"
    return {r[0]: tuple(None if v is None else Decimal(v) for v in r[1:]) for r in conn.cursor().execute(sql).fetchall()}


def version_times(conn):
    rows = conn.cursor().execute(
        "SELECT VersionName, CONVERT(VARCHAR(19), PublishedAtUtc, 120), PublishedBy "
        "FROM [plan].ForecastVersion ORDER BY VersionId"
    ).fetchall()
    return [tuple(r) for r in rows]


def job_runs(conn):
    rows = conn.cursor().execute(
        "SELECT JobName, [Status], CONVERT(VARCHAR(19), StartedAtUtc, 120) FROM [app].JobRun ORDER BY JobRunId"
    ).fetchall()
    return [tuple(r) for r in rows]


def as_of(conn):
    return str(conn.cursor().execute("SELECT ActualsThrough FROM demo.SyntheticDataNotice").fetchone()[0])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--left-env", default="FINANCEHUB_CONN")
    parser.add_argument("--right-env", default="AZURE_FINANCEHUB_CONN")
    parser.add_argument("--left-name", default="local")
    parser.add_argument("--right-name", default="azure")
    parser.add_argument("--schemas", nargs="+", default=DEFAULT_SCHEMAS)
    parser.add_argument("--out", help="also write the report (markdown) to this file")
    args = parser.parse_args(argv)

    with contextlib.suppress(ImportError):
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parent.parent / ".env")

    left, right = connect(args.left_env), connect(args.right_env)
    lname, rname = args.left_name, args.right_name
    lines = [f"# Parity: {lname} vs {rname}", "", f"As-of month: {lname} {as_of(left)}, {rname} {as_of(right)}", "",
             f"| Object | rows {lname} | rows {rname} | numeric sums | result |", "|---|---:|---:|---|---|"]
    unexpected, expected_diffs, equal, key_diffs = [], [], 0, []

    left_objects, right_objects = objects(left, args.schemas), objects(right, args.schemas)
    for missing in sorted(set(left_objects) ^ set(right_objects)):
        side = lname if missing in left_objects else rname
        unexpected.append(f"{missing[0]}.{missing[1]} exists only in {side}")
    for schema, name in sorted(set(left_objects) & set(right_objects)):
        key = f"{schema}.{name}"
        lcols, rcols = columns(left, schema, name), columns(right, schema, name)
        if lcols != rcols:
            unexpected.append(f"{key}: columns differ")
            lines.append(f"| {key} | | | | columns differ |")
            continue
        lrows, lsums = fingerprint(left, schema, name, lcols)
        rrows, rsums = fingerprint(right, schema, name, rcols)
        generated = GENERATED | GENERATED_BY_OBJECT.get(key, set())
        diff_cols = [c for c in lsums if lsums[c] != rsums[c] and c not in generated]
        generated_diff = [c for c in lsums if lsums[c] != rsums[c] and c in generated]
        same = lrows == rrows and not diff_cols
        sums_text = "equal" if not diff_cols else "differ: " + ", ".join(diff_cols[:4]) + (" ..." if len(diff_cols) > 4 else "")
        if same and generated_diff and key not in EXPECTED:
            # Only generated numbers differ: the versions must then match one by one, by name.
            lpv, rpv = per_version_fingerprint(left, schema, name, lcols), per_version_fingerprint(right, schema, name, rcols)
            if lpv == rpv:
                sums_text = f"equal by version name ({', '.join(generated_diff)} numbered differently)"
                key_diffs.append(key)
            else:
                same = False
                bad = sorted(k for k in set(lpv or {}) | set(rpv or {}) if (lpv or {}).get(k) != (rpv or {}).get(k))
                sums_text = f"differ for versions: {', '.join(map(str, bad))}"
        if same and key in EXPECTED and (lrows != rrows or generated_diff):
            result = "expected difference"
            expected_diffs.append(f"{key}: {EXPECTED[key]}")
        elif same:
            equal += 1
            result = "equal"
        elif key in EXPECTED:
            result = "expected difference"
            expected_diffs.append(f"{key}: {EXPECTED[key]}")
        else:
            result = "DIFFERENT"
            unexpected.append(f"{key}: rows {lrows} vs {rrows}; sums differing in {', '.join(diff_cols) or 'none'}")
        lines.append(f"| {key} | {lrows} | {rrows} | {sums_text} | {result} |")

    lines += ["", f"**{equal} of {len(set(left_objects) & set(right_objects))} objects equal.**", ""]
    if key_diffs:
        lines += [
            "## Generated numbers", "",
            "Version IDs and scenario keys are identity numbers. They differ because tests on the local PC used up numbers;",
            "every version still matches by name (same row counts and the same sums of every other numeric column): "
            + ", ".join(key_diffs), "",
        ]
    if expected_diffs:
        lines += ["## Expected differences", *[f"- {d}" for d in expected_diffs], ""]
    lines += ["## Times that differ by nature (not compared as numbers)", "", f"Published versions ({lname} | {rname}):", ""]
    lv, rv = version_times(left), version_times(right)
    for i in range(max(len(lv), len(rv))):
        a = " ".join(str(x) for x in lv[i]) if i < len(lv) else "-"
        b = " ".join(str(x) for x in rv[i]) if i < len(rv) else "-"
        lines.append(f"- {a}  |  {b}")
    lines += ["", f"Job runs: {lname} {len(job_runs(left))}, {rname} {len(job_runs(right))}", ""]
    if unexpected:
        lines += ["## UNEXPECTED differences", *[f"- {u}" for u in unexpected], ""]
    else:
        lines += ["No unexpected differences.", ""]

    report = "\n".join(lines)
    print(report)
    if args.out:
        Path(args.out).write_text(report + "\n", encoding="utf-8")
    return 1 if unexpected else 0


if __name__ == "__main__":
    sys.exit(main())
