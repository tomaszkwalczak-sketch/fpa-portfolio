"""Writes the API's OpenAPI description to web/src/api/openapi.json (the browser's types are generated from it).

Run from apps/forecast-studio/api:   python ../tools/dump_openapi.py
Then, in apps/forecast-studio/web:   npm run types
tests/test_openapi_contract.py fails when the committed file no longer matches the API, so the two cannot drift apart.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

API = Path(__file__).resolve().parents[1] / "api"
TARGET = Path(__file__).resolve().parents[1] / "web" / "src" / "api" / "openapi.json"


def render() -> str:
    sys.path.insert(0, str(API))
    from app.main import app  # noqa: PLC0415

    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    TARGET.write_text(render(), encoding="utf-8", newline="\n")
    print(f"wrote {TARGET}")
