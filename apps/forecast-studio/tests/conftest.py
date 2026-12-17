import os
import sys
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1] / "api"
sys.path.insert(0, str(API_DIR))


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.setenv("CORS_ORIGINS", "https://site.example")


def _db_reachable() -> bool:
    from app import settings

    settings.load_env()
    if not os.environ.get("FINANCEHUB_CONN"):
        return False
    try:
        from app import db

        db.connect().close()
        return True
    except Exception:
        return False


def pytest_collection_modifyitems(config, items):
    if any("db" in i.keywords for i in items) and not _db_reachable():
        skip = pytest.mark.skip(reason="no reachable FinanceHub database (set FINANCEHUB_CONN)")
        for item in items:
            if "db" in item.keywords:
                item.add_marker(skip)
