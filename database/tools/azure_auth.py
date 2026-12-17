"""Password-free sign-in to Azure SQL with the Azure CLI login (no secrets, no extra packages).

Put ``Authentication=AzureCliToken`` in a connection string and ``pyodbc.connect`` signs in with the access token of the
current ``az login`` (on this PC: the owner; in GitHub Actions: the deploy identity after ``azure/login``). The word is
ours, not the ODBC driver's: this module removes it from the string and passes the token to the driver instead. Importing
this module installs the wrapper once, so every existing ``pyodbc.connect(...)`` call in the tools and tests works unchanged.
Connection strings without that word are passed through untouched (local Windows authentication keeps working).

``Authentication=ManagedIdentityToken`` does the same inside an Azure Container App or Job (milestone 3.3): the token comes from
the platform's identity endpoint (``IDENTITY_ENDPOINT`` and ``IDENTITY_HEADER``, set by Azure), for the user-assigned identity
whose client ID is in ``AZURE_CLIENT_ID``. No password and no secret is configured anywhere; the connection string has neither
``UID`` nor ``PWD``.

The token is never printed or stored.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import urllib.parse
import urllib.request

import pyodbc

SQL_COPT_SS_ACCESS_TOKEN = 1256  # connection attribute of the Microsoft ODBC driver
MARKER = re.compile(r"(?i)\bAuthentication\s*=\s*AzureCliToken\s*;?")
MI_MARKER = re.compile(r"(?i)\bAuthentication\s*=\s*ManagedIdentityToken\s*;?")
SQL_RESOURCE = "https://database.windows.net/"
_original_connect = pyodbc.connect


def _pack(token: str) -> bytes:
    raw = token.encode("utf-16-le")
    return struct.pack("<I", len(raw)) + raw


def _token_struct() -> bytes:
    az = shutil.which("az") or shutil.which("az.cmd")
    if not az:
        raise RuntimeError("Azure CLI (az) not found on PATH; install it and run `az login`.")
    result = subprocess.run(
        [az, "account", "get-access-token", "--resource", SQL_RESOURCE, "--query", "accessToken", "--output", "tsv"],
        capture_output=True, text=True, check=False,
    )
    token = result.stdout.strip()
    if result.returncode != 0 or not token:
        raise RuntimeError("Could not get an Azure SQL token from the Azure CLI. Run `az login` first.")
    return _pack(token)


def managed_identity_token() -> str:
    """An Azure SQL access token for the managed identity of this Container App / Job (never printed, never stored)."""
    endpoint, header = os.environ.get("IDENTITY_ENDPOINT"), os.environ.get("IDENTITY_HEADER")
    if not endpoint or not header:
        raise RuntimeError("No identity endpoint is set: ManagedIdentityToken only works in an Azure Container App or Job.")
    query = {"resource": SQL_RESOURCE, "api-version": "2019-08-01"}
    if os.environ.get("AZURE_CLIENT_ID"):
        query["client_id"] = os.environ["AZURE_CLIENT_ID"]
    request = urllib.request.Request(f"{endpoint}?{urllib.parse.urlencode(query)}", headers={"X-IDENTITY-HEADER": header})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 (the endpoint is set by the platform)
            token = json.load(response).get("access_token", "")
    except OSError as error:
        raise RuntimeError(f"Could not get a token from the managed identity endpoint: {type(error).__name__}") from None
    if not token:
        raise RuntimeError("The managed identity endpoint returned no access token.")
    return token


def connect(*args, **kwargs):
    if args and isinstance(args[0], str):
        for marker, get_token in ((MARKER, _token_struct), (MI_MARKER, lambda: _pack(managed_identity_token()))):
            if marker.search(args[0]):
                attrs = dict(kwargs.pop("attrs_before", None) or {})
                attrs[SQL_COPT_SS_ACCESS_TOKEN] = get_token()
                return _original_connect(marker.sub("", args[0]), *args[1:], attrs_before=attrs, **kwargs)
    return _original_connect(*args, **kwargs)


def install() -> None:
    if pyodbc.connect is not connect:
        pyodbc.connect = connect


install()
