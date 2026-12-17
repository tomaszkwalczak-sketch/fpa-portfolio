"""The browser's types come from web/src/api/openapi.json. This test fails when that file is out of date with the API."""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
COMMITTED = Path(__file__).resolve().parents[1] / "web" / "src" / "api" / "openapi.json"


def test_the_committed_openapi_file_matches_the_api():
    sys.path.insert(0, str(TOOLS))
    import dump_openapi  # noqa: PLC0415

    # read_text turns a Windows line ending into a plain one, so a checkout with CRLF compares equal too
    assert COMMITTED.read_text(encoding="utf-8") == dump_openapi.render(), (
        "web/src/api/openapi.json is out of date: run `python ../tools/dump_openapi.py` in apps/forecast-studio/api, "
        "then `npm run types` in apps/forecast-studio/web"
    )
