"""Create the database users of the app identities in Azure SQL and put each in its role (run by the owner, never by a migration).

Usage (repository root, after ``az login`` as the Entra admin; FINANCEHUB_CONN points at Azure with
``Authentication=AzureCliToken``, see database/.env.example)::

    python database/tools/grant_app_identities.py                 # create or repair the four users
    python database/tools/grant_app_identities.py --check         # read-only: report what exists, change nothing

The identities are user-assigned managed identities made by infra/ (DATA_CONTRACT.md section 4):

    id-forecast  -> role_forecast     id-invoices -> role_invoices
    id-platform  -> role_platform     id-jobs     -> role_jobs

Each user is created with the identity's SID (its client ID written as bytes), which needs no directory permission on the SQL
server, exactly as ``grant_deploy_identity.py`` does for the deploy identity. There is no password anywhere. The client IDs are
read from Azure at run time (``az identity show``), so none is stored in this repository. The script is safe to run twice and
reports any role the user has besides its own (it never removes anything).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import azure_auth  # noqa: E402, F401
import pyodbc  # noqa: E402

IDENTITY_ROLES = {
    "id-forecast": "role_forecast",
    "id-invoices": "role_invoices",
    "id-platform": "role_platform",
    "id-jobs": "role_jobs",
}
GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def statements(name: str, role: str, sid_hex: str, exists: bool) -> list[str]:
    """The T-SQL to run for one identity (names are checked: they come from the table above, never from input)."""
    if name not in IDENTITY_ROLES or IDENTITY_ROLES[name] != role:
        raise ValueError(f"Unknown identity or role: {name} / {role}")
    if not re.fullmatch(r"0x[0-9A-Fa-f]{32}", sid_hex):
        raise ValueError("The SID must be 16 bytes written as 0x...")
    out = [] if exists else [f"CREATE USER [{name}] WITH SID = {sid_hex}, TYPE = E"]
    out.append(f"ALTER ROLE [{role}] ADD MEMBER [{name}]")
    return out


def client_id_of(name: str, resource_group: str) -> str:
    az = shutil.which("az") or shutil.which("az.cmd")
    if not az:
        raise SystemExit("Azure CLI (az) not found on PATH; install it and run `az login`.")
    command = [az, "identity", "show", "--name", name, "--resource-group", resource_group, "--query", "clientId", "-o", "tsv"]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    value = result.stdout.strip()
    if result.returncode != 0 or not GUID.fullmatch(value):
        raise SystemExit(f"Could not read the client ID of {name} in {resource_group}. Is it deployed and are you signed in?")
    return value


def principal(cursor, name: str):
    sql = "SELECT type_desc, authentication_type_desc FROM sys.database_principals WHERE name = ?"
    return cursor.execute(sql, name).fetchone()


def roles_of(cursor, name: str) -> list[str]:
    return [r[0] for r in cursor.execute(
        "SELECT r.name FROM sys.database_principals u JOIN sys.database_role_members m ON m.member_principal_id = u.principal_id "
        "JOIN sys.database_principals r ON r.principal_id = m.role_principal_id WHERE u.name = ? ORDER BY r.name", name)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--resource-group", default="rg-fpa-portfolio")
    parser.add_argument("--check", action="store_true", help="read-only: report only")
    args = parser.parse_args()
    conn_string = os.environ.get("FINANCEHUB_CONN", "")
    if ".database.windows.net" not in conn_string.lower():
        raise SystemExit("FINANCEHUB_CONN must point at Azure SQL (this tool is only for Azure).")
    cursor = pyodbc.connect(conn_string, autocommit=True).cursor()
    problems = 0
    for name, role in IDENTITY_ROLES.items():
        row = principal(cursor, name)
        if not args.check:
            guid = client_id_of(name, args.resource_group)
            to_hex = "SELECT CONVERT(VARCHAR(100), CAST(CAST(? AS UNIQUEIDENTIFIER) AS VARBINARY(16)), 1)"
            for sql in statements(name, role, cursor.execute(to_hex, guid).fetchone()[0], exists=row is not None):
                cursor.execute(sql)
            row = principal(cursor, name)
        if row is None:
            print(f"{name}: MISSING")
            problems += 1
            continue
        roles = roles_of(cursor, name)
        ok = roles == [role] and row[0] == "EXTERNAL_USER"
        problems += 0 if ok else 1
        note = "" if ok else f"  <-- expected only {role}"
        print(f"{name}: {row[0]}, authentication {row[1]}; member of {', '.join(roles) or 'no role'}{note}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
