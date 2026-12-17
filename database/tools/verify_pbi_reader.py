"""CLD-06: prove that ``pbi_reader`` can read only schema ``rpt`` in Azure SQL (read-only, changes nothing that persists).

Usage (repository root, after ``az login`` as the Entra admin; FINANCEHUB_CONN points at Azure with
``Authentication=AzureCliToken``)::

    python database/tools/verify_pbi_reader.py --vault kv-fpa-<suffix>

Two connections: the owner's Entra sign-in lists every table, view and procedure in the schemas ``demo``, ``plan``, ``ap``,
``app`` and ``dbo``; then ``pbi_reader`` (SQL authentication, password read from Key Vault into memory, never printed) tries
to SELECT from every one of them, which must all fail with "permission denied", and from every ``rpt`` object, which must all
work. It also tries a procedure call, an INSERT, a CREATE TABLE and a DELETE, which must all be refused. Exit code 0 = pass.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import azure_auth  # noqa: E402, F401
import keyvault_secret  # noqa: E402
import pyodbc  # noqa: E402
from create_pbi_reader import ROLE, SECRET_NAME, USER, redact  # noqa: E402

DENIED_SCHEMAS = ("demo", "plan", "ap", "app", "dbo")
DENIED_CODES = ("229", "230", "262", "297", "300", "916")  # permission denied (916: not even allowed to open the database)


def _setting(conn_string: str, key: str) -> str:
    match = re.search(rf"(?i)\b{key}\s*=\s*([^;]+)", conn_string)
    if not match:
        raise SystemExit(f"FINANCEHUB_CONN has no {key}=")
    return match.group(1).strip()


def _denied(error: pyodbc.Error) -> bool:
    text = str(error)
    return any(f"({code})" in text for code in DENIED_CODES) or "denied" in text.lower()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--vault", default=os.environ.get("FPA_KEY_VAULT", ""), help="Key Vault name")
    args = parser.parse_args()
    if not args.vault:
        raise SystemExit("Give --vault <name> (or set FPA_KEY_VAULT).")
    admin_conn = os.environ.get("FINANCEHUB_CONN", "")
    if ".database.windows.net" not in admin_conn.lower():
        raise SystemExit("FINANCEHUB_CONN must point at Azure SQL.")
    server, database = _setting(admin_conn, "Server"), _setting(admin_conn, "Database")

    admin = pyodbc.connect(admin_conn, autocommit=True).cursor()
    schema_list = ",".join(f"'{s}'" for s in DENIED_SCHEMAS)
    denied_tables = [(r[0], r[1]) for r in admin.execute(
        f"SELECT s.name, o.name FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id "
        f"WHERE o.type IN ('U','V') AND s.name IN ({schema_list}) ORDER BY s.name, o.name")]
    procedures = [(r[0], r[1]) for r in admin.execute(
        f"SELECT s.name, o.name FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id "
        f"WHERE o.type = 'P' AND s.name IN ({schema_list}) ORDER BY s.name, o.name")]
    rpt_objects = [r[0] for r in admin.execute(
        "SELECT o.name FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id "
        "WHERE o.type IN ('U','V') AND s.name = 'rpt' ORDER BY o.name")]

    password = keyvault_secret.get_secret(args.vault, SECRET_NAME)
    reader_conn = (f"Driver={{ODBC Driver 18 for SQL Server}};Server={server};Database={database};"
                   f"UID={USER};PWD={password};Encrypt=yes;TrustServerCertificate=no;Connection Timeout=60")
    try:
        reader = pyodbc.connect(reader_conn, autocommit=True).cursor()
    except pyodbc.Error as error:
        print(redact(f"FAIL: could not sign in as {USER}: {error}", password))
        return 1

    failures: list[str] = []

    def line(ok: bool, text: str) -> None:
        print(f"{'PASS' if ok else 'FAIL'}  {text}")
        if not ok:
            failures.append(text)

    who, member = reader.execute(f"SELECT USER_NAME(), IS_MEMBER('{ROLE}')").fetchone()
    line(who == USER and member == 1, f"signed in as {who} (SQL authentication); member of {ROLE}: {member}")
    roles = sorted(r[0] for r in admin.execute(
        "SELECT r.name FROM sys.database_principals dp "
        "JOIN sys.database_role_members m ON m.member_principal_id = dp.principal_id "
        "JOIN sys.database_principals r ON r.principal_id = m.role_principal_id WHERE dp.name = ?", USER))
    line(roles == [ROLE], f"database roles of {USER}: {', '.join(roles) or 'none'} (expected only {ROLE})")

    readable = 0
    for name in rpt_objects:
        try:
            reader.execute(f"SELECT TOP (1) * FROM rpt.[{name}]").fetchall()
            readable += 1
        except pyodbc.Error as error:
            line(False, f"rpt.{name} is NOT readable: {redact(str(error), password)[:120]}")
    line(readable == len(rpt_objects) and readable > 0, f"SELECT works on {readable} of {len(rpt_objects)} objects in schema rpt")

    allowed: list[str] = []
    refused = 0
    for schema, name in denied_tables:
        try:
            reader.execute(f"SELECT TOP (1) * FROM [{schema}].[{name}]").fetchall()
            allowed.append(f"{schema}.{name}")
        except pyodbc.Error as error:
            if _denied(error):
                refused += 1
            else:
                allowed.append(f"{schema}.{name} (unexpected error)")
    per_schema = ", ".join(f"{s} {sum(1 for x, _ in denied_tables if x == s)}" for s in DENIED_SCHEMAS)
    line(not allowed and refused == len(denied_tables),
         f"SELECT refused (permission denied) on {refused} of {len(denied_tables)} objects in {per_schema}"
         + (f"; READABLE: {', '.join(allowed)}" if allowed else ""))

    proc_ok = True
    for schema, name in procedures:
        try:
            reader.execute(f"EXEC [{schema}].[{name}]")
            proc_ok = False
        except pyodbc.Error as error:
            proc_ok = proc_ok and _denied(error)
    line(proc_ok, f"EXECUTE refused on {len(procedures)} procedures")

    for label, sql in (("INSERT into a rpt view", f"INSERT INTO rpt.[{rpt_objects[0]}] DEFAULT VALUES"),
                       ("DELETE from a rpt view", f"DELETE FROM rpt.[{rpt_objects[0]}]"),
                       ("CREATE TABLE", "CREATE TABLE rpt.pbi_reader_must_fail (x int)"),
                       ("INSERT into a base table", "INSERT INTO demo.SyntheticDataNotice DEFAULT VALUES")):
        try:
            reader.execute(sql)
            line(False, f"{label} was ALLOWED")
        except pyodbc.Error as error:
            line(_denied(error), f"{label} refused")

    print("\nRESULT:", "PASS" if not failures else f"FAIL ({len(failures)} problem(s))")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
