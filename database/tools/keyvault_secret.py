"""Read and write one Key Vault secret with the Azure CLI login (no extra packages, nothing on a command line).

``az keyvault secret set --value`` would put the secret on a command line, so this module calls the Key Vault REST API with the
access token of the current ``az login`` instead. The secret value is only ever held in memory: it is never printed, logged or
written to a file by this module. Callers must not print it either.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import urllib.error
import urllib.request

API_VERSION = "7.4"


def _token() -> str:
    az = shutil.which("az") or shutil.which("az.cmd")
    if not az:
        raise RuntimeError("Azure CLI (az) not found on PATH; install it and run `az login`.")
    result = subprocess.run(
        [az, "account", "get-access-token", "--resource", "https://vault.azure.net",
         "--query", "accessToken", "--output", "tsv"],
        capture_output=True, text=True, check=False,
    )
    token = result.stdout.strip()
    if result.returncode != 0 or not token:
        raise RuntimeError("Could not get a Key Vault token from the Azure CLI. Run `az login` first.")
    return token


def _url(vault: str, name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9-]{3,24}", vault):
        raise ValueError("Bad Key Vault name")
    if not re.fullmatch(r"[A-Za-z0-9-]{1,127}", name):
        raise ValueError("Bad secret name")
    return f"https://{vault}.vault.azure.net/secrets/{name}?api-version={API_VERSION}"


def _call(method: str, url: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header("Authorization", f"Bearer {_token()}")
    request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (fixed https URL built above)
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        # The body of a Key Vault error never contains the secret value, only the error code and message.
        raise RuntimeError(f"Key Vault returned HTTP {error.code} for {method}: {error.read().decode()[:300]}") from None


def set_secret(vault: str, name: str, value: str) -> None:
    """Create the secret, or a new version of it."""
    _call("PUT", _url(vault, name), {"value": value})


def get_secret(vault: str, name: str) -> str:
    """Return the current value (keep it in memory, never print it)."""
    return _call("GET", _url(vault, name))["value"]
