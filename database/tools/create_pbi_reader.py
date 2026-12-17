"""Create (or rotate) the read-only Power BI user ``pbi_reader`` in Azure SQL. Run by the owner, never by a migration.

Usage (repository root, after ``az login`` as the Entra admin; FINANCEHUB_CONN points at Azure with
``Authentication=AzureCliToken``, see database/.env.example)::

    python database/tools/create_pbi_reader.py --vault kv-fpa-<suffix>            # first time; does nothing if the user exists
    python database/tools/create_pbi_reader.py --vault kv-fpa-<suffix> --rotate   # new password

``pbi_reader`` is a contained database user with a password (the Power BI service signs in with SQL authentication) and is
a member of ``role_reader`` only (SELECT on schema ``rpt``, DATA_CONTRACT.md section 4). The password is generated here (40
random characters), stored in Key Vault as ``pbi-reader-password`` and **never printed, logged or written to a file or to git**.
The owner reads it from Key Vault when typing it into the Power BI service (docs/DEPLOYMENT.md section 11).

The secret is stored first, then the database is changed, so a failure never leaves a user whose password is unknown.
"""

from __future__ import annotations

import argparse
import os
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import azure_auth  # noqa: E402, F401
import keyvault_secret  # noqa: E402
import pyodbc  # noqa: E402

USER = "pbi_reader"
ROLE = "role_reader"
SECRET_NAME = "pbi-reader-password"
PASSWORD_LENGTH = 40
# Letters, digits and three punctuation marks: nothing that needs quoting in T-SQL, in a URL or in the Power BI credential box.
ALPHABET = string.ascii_letters + string.digits + "-_."


def generate_password(length: int = PASSWORD_LENGTH) -> str:
    """A random password that always has an upper-case letter, a lower-case letter and a digit."""
    while True:
        password = "".join(secrets.choice(ALPHABET) for _ in range(length))
        if (any(c.isupper() for c in password) and any(c.islower() for c in password)
                and any(c.isdigit() for c in password)):
            return password


def redact(text: str, password: str) -> str:
    """Remove the password from any text that may be shown (a driver error can quote the statement)."""
    return text.replace(password, "***") if password else text


def _create_sql(password: str) -> str:
    if not all(c in ALPHABET for c in password):
        raise ValueError("Unexpected character in the password")
    return f"CREATE USER [{USER}] WITH PASSWORD = N'{password}'"


def _alter_sql(password: str) -> str:
    if not all(c in ALPHABET for c in password):
        raise ValueError("Unexpected character in the password")
    return f"ALTER USER [{USER}] WITH PASSWORD = N'{password}'"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--vault", default=os.environ.get("FPA_KEY_VAULT", ""), help="Key Vault name, e.g. kv-fpa-e6054")
    parser.add_argument("--rotate", action="store_true", help="set a new password (new Key Vault version, ALTER USER)")
    args = parser.parse_args()
    if not args.vault:
        raise SystemExit("Give --vault <name> (or set FPA_KEY_VAULT).")
    conn_string = os.environ.get("FINANCEHUB_CONN", "")
    if ".database.windows.net" not in conn_string.lower():
        raise SystemExit("FINANCEHUB_CONN must point at Azure SQL (this tool is only for Azure).")

    cursor = pyodbc.connect(conn_string, autocommit=True).cursor()
    exists = cursor.execute("SELECT COUNT(*) FROM sys.database_principals WHERE name = ?", USER).fetchone()[0]
    if exists and not args.rotate:
        print(f"{USER} already exists; nothing changed (use --rotate for a new password).")
    else:
        password = generate_password()
        try:
            keyvault_secret.set_secret(args.vault, SECRET_NAME, password)  # first: the password is never unknown
            cursor.execute(_alter_sql(password) if exists else _create_sql(password))
        except (pyodbc.Error, RuntimeError) as error:
            raise SystemExit(redact(f"Failed: {error}", password)) from None
        print(f"{USER} {'password rotated' if exists else 'created'}; the password is in Key Vault secret '{SECRET_NAME}' only.")

    cursor.execute(f"ALTER ROLE {ROLE} ADD MEMBER [{USER}]")
    roles = [r[0] for r in cursor.execute(
        "SELECT r.name FROM sys.database_principals dp "
        "JOIN sys.database_role_members m ON m.member_principal_id = dp.principal_id "
        "JOIN sys.database_principals r ON r.principal_id = m.role_principal_id WHERE dp.name = ? ORDER BY r.name", USER)]
    kind = cursor.execute(
        "SELECT type_desc, authentication_type_desc FROM sys.database_principals WHERE name = ?", USER).fetchone()
    print(f"{USER}: {kind[0]}, authentication {kind[1]}; member of {', '.join(roles)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
