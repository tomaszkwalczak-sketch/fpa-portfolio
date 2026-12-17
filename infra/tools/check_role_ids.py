"""Check every built-in Azure role ID written in the Bicep files against Azure itself (run it before every what-if / deploy).

    az login
    python infra/tools/check_role_ids.py

A role ID that does not exist makes `az deployment` fail halfway (milestone 4.1a: a wrong ID for "Key Vault Secrets User" was caught only
by the deploy). The script finds every line `var role<Name> = '<guid>'` in infra/*.bicep, asks `az role definition list --name <guid>`
and fails when Azure knows no such role, or when the role's real name is not the variable's name ("roleKeyVaultSecretsUser" must be
"Key Vault Secrets User"). Standard library only. Exit code 0 = every ID is real and matches its name.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

INFRA = Path(__file__).resolve().parents[1]
LINE = re.compile(r"^\s*var\s+(role[A-Za-z0-9]+)\s*=\s*'([0-9a-fA-F-]{36})'", re.M)


def squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def find_roles() -> list[tuple[str, str, str]]:
    """(file, variable, guid) for every role variable in infra/*.bicep."""
    return [
        (f.name, m.group(1), m.group(2).lower())
        for f in sorted(INFRA.glob("*.bicep"))
        for m in LINE.finditer(f.read_text(encoding="utf-8"))
    ]


def azure_names(guid: str) -> list[str]:
    az = shutil.which("az") or shutil.which("az.cmd")
    if not az:
        raise SystemExit("The Azure CLI (az) is not installed or not on the PATH.")
    out = subprocess.run([az, "role", "definition", "list", "--name", guid, "-o", "json"], capture_output=True, text=True, check=False)  # noqa: S603
    if out.returncode != 0:
        raise SystemExit(f"az failed (are you logged in? run `az login`): {out.stderr.strip()[:300]}")
    return [d["roleName"] for d in json.loads(out.stdout or "[]")]


def main() -> int:
    roles = find_roles()
    if not roles:
        print("No `var role... = '<guid>'` line found in infra/*.bicep: the check would be empty, so it fails.")
        return 1
    failed = 0
    for file, var, guid in roles:
        names = azure_names(guid)
        if not names:
            print(f"FAIL  {file}: {var} = {guid} does not exist in Azure")
            failed += 1
        elif squash(names[0]) != squash(var.removeprefix("role")):
            print(f'FAIL  {file}: {var} = {guid} is the role "{names[0]}", not what the variable name says')
            failed += 1
        else:
            print(f'PASS  {file}: {var} = {guid} is "{names[0]}"')
    print(f"{'FAILED' if failed else 'All role IDs verified'} ({len(roles)} checked)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
