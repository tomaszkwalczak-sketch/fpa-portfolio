"""Unit tests for migrate.py that need no database (these also run in GitHub Actions)."""

import migrate
import pytest


def test_split_on_go_lines():
    script = "SELECT 1;\nGO\nSELECT 2;\ngo\n\nGO\nSELECT 3;"
    assert migrate.split_batches(script) == ["SELECT 1;", "SELECT 2;", "SELECT 3;"]


def test_go_inside_a_word_is_not_a_separator():
    script = "SELECT 'GO';\nSELECT GOTO_COL FROM t;"
    assert migrate.split_batches(script) == [script]


def test_checksum_ignores_line_endings():
    assert migrate.checksum_of("a\r\nb") == migrate.checksum_of("a\nb")


def test_real_migrations_are_valid_and_ordered():
    found = migrate.discover()
    assert found, "there must be at least V001"
    versions = [m.version for m in found]
    assert versions == sorted(versions)
    assert versions[0] == 1


def test_bad_file_name_is_rejected(tmp_path):
    (tmp_path / "create_stuff.sql").write_text("SELECT 1;")
    with pytest.raises(ValueError):
        migrate.discover(tmp_path)


def test_duplicate_version_is_rejected(tmp_path):
    (tmp_path / "V001__a.sql").write_text("SELECT 1;")
    (tmp_path / "V001__b.sql").write_text("SELECT 2;")
    with pytest.raises(ValueError):
        migrate.discover(tmp_path)
