"""Unit tests (no database) for the managed-identity sign-in of Container Apps (milestone 3.3, CLD-07).

The token comes from the platform's identity endpoint; the connection string carries no password. The tests replace the network
call and the real connect, so nothing leaves the machine.
"""

import io
import json
import struct

import azure_auth
import pytest


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_token_request_uses_the_platform_endpoint_and_the_identity_client_id(monkeypatch):
    seen = {}

    def fake_urlopen(request, timeout):
        seen["url"], seen["header"] = request.full_url, request.get_header("X-identity-header")
        return FakeResponse(json.dumps({"access_token": "TOKEN-VALUE"}).encode())

    monkeypatch.setenv("IDENTITY_ENDPOINT", "http://localhost:42356/msi/token")
    monkeypatch.setenv("IDENTITY_HEADER", "header-value")
    monkeypatch.setenv("AZURE_CLIENT_ID", "00000000-0000-0000-0000-000000000001")
    monkeypatch.setattr(azure_auth.urllib.request, "urlopen", fake_urlopen)
    assert azure_auth.managed_identity_token() == "TOKEN-VALUE"
    assert seen["header"] == "header-value"
    assert seen["url"].startswith("http://localhost:42356/msi/token?")
    assert "resource=https%3A%2F%2Fdatabase.windows.net%2F" in seen["url"]
    assert "client_id=00000000-0000-0000-0000-000000000001" in seen["url"]


def test_outside_a_container_app_the_error_says_so(monkeypatch):
    monkeypatch.delenv("IDENTITY_ENDPOINT", raising=False)
    monkeypatch.delenv("IDENTITY_HEADER", raising=False)
    with pytest.raises(RuntimeError, match="only works in an Azure Container App"):
        azure_auth.managed_identity_token()


def test_a_failing_endpoint_never_leaks_the_header(monkeypatch):
    def broken(request, timeout):
        raise OSError("connection refused for header-secret")

    monkeypatch.setenv("IDENTITY_ENDPOINT", "http://localhost:1/msi/token")
    monkeypatch.setenv("IDENTITY_HEADER", "header-secret")
    monkeypatch.setattr(azure_auth.urllib.request, "urlopen", broken)
    with pytest.raises(RuntimeError) as error:
        azure_auth.managed_identity_token()
    assert "header-secret" not in str(error.value)


def test_connect_swaps_the_marker_for_the_token_and_keeps_the_string_free_of_passwords(monkeypatch):
    captured = {}

    def fake_original(conn_string, *args, **kwargs):
        captured["conn_string"], captured["attrs"] = conn_string, kwargs.get("attrs_before")
        return "connection"

    monkeypatch.setenv("IDENTITY_ENDPOINT", "http://localhost:42356/msi/token")
    monkeypatch.setenv("IDENTITY_HEADER", "h")
    monkeypatch.setattr(azure_auth, "_original_connect", fake_original)
    monkeypatch.setattr(azure_auth, "managed_identity_token", lambda: "abc")
    result = azure_auth.connect("Driver={ODBC Driver 18 for SQL Server};Server=tcp:x.database.windows.net;Database=FinanceHub;"
                                "Authentication=ManagedIdentityToken;Encrypt=yes")
    assert result == "connection"
    text = captured["conn_string"].lower()
    assert "managedidentitytoken" not in text and "pwd" not in text and "password" not in text and "uid" not in text
    raw = "abc".encode("utf-16-le")
    assert captured["attrs"][azure_auth.SQL_COPT_SS_ACCESS_TOKEN] == struct.pack("<I", len(raw)) + raw


def test_plain_strings_pass_through_untouched(monkeypatch):
    captured = {}
    monkeypatch.setattr(azure_auth, "_original_connect", lambda *a, **k: captured.update(args=a, kwargs=k) or "c")
    azure_auth.connect("Driver=x;Server=localhost;Trusted_Connection=yes")
    assert captured["args"] == ("Driver=x;Server=localhost;Trusted_Connection=yes",) and captured["kwargs"] == {}
