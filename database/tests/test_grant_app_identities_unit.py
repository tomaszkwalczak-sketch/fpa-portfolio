"""Unit tests (no database) for tools/grant_app_identities.py: the mapping of CLD-07 and the statements it would run."""

import grant_app_identities as tool
import pytest


def test_each_identity_maps_to_its_own_role_as_in_the_contract():
    assert tool.IDENTITY_ROLES == {
        "id-forecast": "role_forecast", "id-invoices": "role_invoices", "id-platform": "role_platform", "id-jobs": "role_jobs",
    }


def test_statements_create_an_external_user_from_the_sid_and_never_a_password():
    sql = tool.statements("id-jobs", "role_jobs", "0x" + "ab" * 16, exists=False)
    assert sql == ["CREATE USER [id-jobs] WITH SID = 0x" + "ab" * 16 + ", TYPE = E", "ALTER ROLE [role_jobs] ADD MEMBER [id-jobs]"]
    assert not any("PASSWORD" in s.upper() for s in sql)


def test_an_existing_user_only_gets_the_role_membership():
    assert tool.statements("id-forecast", "role_forecast", "0x" + "00" * 16, exists=True) == ["ALTER ROLE [role_forecast] ADD MEMBER [id-forecast]"]


@pytest.mark.parametrize("name,role,sid", [
    ("id-jobs", "role_forecast", "0x" + "00" * 16),   # a pair that is not in the table
    ("id-other", "role_jobs", "0x" + "00" * 16),      # an identity that is not in the table
    ("id-jobs", "role_jobs", "0x00; DROP USER x"),    # an injected SID
])
def test_bad_input_is_refused(name, role, sid):
    with pytest.raises(ValueError):
        tool.statements(name, role, sid, exists=False)
