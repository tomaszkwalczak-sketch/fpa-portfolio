"""Unit tests (no database) for the pbi_reader tools: the generated password and the redaction of error text."""

import create_pbi_reader as tool
import keyvault_secret


def test_password_is_long_random_and_safe_for_sql():
    first, second = tool.generate_password(), tool.generate_password()
    assert len(first) == 40 and first != second
    assert all(c in tool.ALPHABET for c in first)
    assert "'" not in first and '"' not in first and ";" not in first and "{" not in first
    assert any(c.isupper() for c in first) and any(c.islower() for c in first) and any(c.isdigit() for c in first)


def test_redact_hides_the_password_in_error_text():
    password = tool.generate_password()
    text = f"Incorrect syntax near 'WITH PASSWORD = N''{password}'''"
    assert password not in tool.redact(text, password)
    assert tool.redact("nothing to hide", "") == "nothing to hide"


def test_statements_only_accept_the_safe_alphabet():
    password = tool.generate_password()
    assert tool._create_sql(password).startswith("CREATE USER [pbi_reader] WITH PASSWORD = N'")
    assert tool._alter_sql(password).startswith("ALTER USER [pbi_reader] WITH PASSWORD = N'")
    for bad in ("abc'; DROP USER x;--", "has space", "semi;colon"):
        for builder in (tool._create_sql, tool._alter_sql):
            try:
                builder(bad)
            except ValueError:
                continue
            raise AssertionError("an unsafe password was accepted")


def test_key_vault_names_are_checked():
    for vault, name in (("../x", "ok-name"), ("kv-ok", "bad name"), ("kv ok", "ok")):
        try:
            keyvault_secret._url(vault, name)
        except ValueError:
            continue
        raise AssertionError("a bad Key Vault or secret name was accepted")
    assert keyvault_secret._url("kv-fpa-test", "pbi-reader-password").startswith("https://kv-fpa-test.vault.azure.net/secrets/")
