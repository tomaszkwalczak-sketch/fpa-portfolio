"""One-time bootstrap: let the GitHub deploy identity into the database as db_owner (Azure SQL, run by the owner).

Usage (from the repository root, after ``az login`` as the Entra admin; FINANCEHUB_CONN points at Azure with
``Authentication=AzureCliToken``, see database/.env.example)::

    python database/tools/grant_deploy_identity.py --name id-gh-deploy --client-id <client id>

The identity is a user-assigned managed identity created by infra/. The user is created with the identity's SID (the client ID
written as bytes), which needs no directory permission on the SQL server. db_owner is what deploy-db.yml needs to apply
migrations; it is never used by a running app (DATA_CONTRACT.md section 4). The script is safe to run twice. The client ID
is an argument, so it is never stored in this repository.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import azure_auth  # noqa: E402, F401
import pyodbc  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--name", required=True, help="name of the managed identity, e.g. id-gh-deploy")
    parser.add_argument("--client-id", required=True, help="its client ID (a GUID)")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", args.name):
        raise SystemExit("Bad identity name")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", args.client_id):
        raise SystemExit("The client ID must be a GUID")
    conn_string = os.environ.get("FINANCEHUB_CONN", "")
    if ".database.windows.net" not in conn_string.lower():
        raise SystemExit("FINANCEHUB_CONN must point at Azure SQL (this tool is only for Azure).")

    cursor = pyodbc.connect(conn_string, autocommit=True).cursor()
    sid = cursor.execute(
        "SELECT CONVERT(VARCHAR(100), CAST(CAST(? AS UNIQUEIDENTIFIER) AS VARBINARY(16)), 1)", args.client_id
    ).fetchone()[0]
    exists = cursor.execute("SELECT COUNT(*) FROM sys.database_principals WHERE name = ?", args.name).fetchone()[0]
    if not exists:
        cursor.execute(f"CREATE USER [{args.name}] WITH SID = {sid}, TYPE = E")
    cursor.execute(f"ALTER ROLE db_owner ADD MEMBER [{args.name}]")
    row = cursor.execute(
        "SELECT dp.name, dp.type_desc, r.name FROM sys.database_principals dp "
        "JOIN sys.database_role_members m ON m.member_principal_id = dp.principal_id "
        "JOIN sys.database_principals r ON r.principal_id = m.role_principal_id WHERE dp.name = ?",
        args.name,
    ).fetchone()
    print(f"{row[0]} ({row[1]}) is a member of {row[2]} in {cursor.execute('SELECT DB_NAME()').fetchone()[0]}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
