"""Load plan.Setting: the static values from plan_settings.json plus working-capital parameters derived from the data.

Usage (from the ``database`` folder, after ``python tools/migrate.py`` and ``python seed/load_seed.py``)::

    python seed/load_settings.py

It is idempotent: every key is inserted or updated. The derived values (DSO, DPO, upfront share, deferred-revenue
index) are computed from demo.WorkingCapital over the last 12 actual months, with the months read from the data.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

import seedlib

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import migrate  # noqa: E402

SETTINGS_FILE = seedlib.SEED_DIR / "plan_settings.json"


def static_settings() -> list[dict]:
    return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))["settings"]


def derived_settings(cursor) -> list[dict]:
    """Working-capital parameters from the last 12 actual months of demo.WorkingCapital."""
    cursor.execute(
        "SELECT TOP (12) w.DateKey, w.Billings, w.AccountsReceivable, w.DeferredRevenue, w.SupplierSpend, w.AccountsPayable, "
        "       (SELECT SUM(r.ClosingARR) FROM demo.RecurringRevenue r "
        "        WHERE r.DateKey = w.DateKey AND r.ScenarioKey = w.ScenarioKey) "
        "FROM demo.WorkingCapital w ORDER BY w.DateKey DESC"
    )
    rows = cursor.fetchall()
    if len(rows) < 12:
        raise RuntimeError("demo.WorkingCapital needs at least 12 months")
    dso = statistics.mean(float(r[2]) / float(r[1]) * 30 for r in rows)
    dpo = statistics.mean(float(r[5]) / float(r[4]) * 30 for r in rows)
    # deferred revenue / (half of the closing ARR): the share of ARR billed annually upfront, on average half-way through its year
    upfront = [float(r[3]) / (0.5 * float(r[6])) for r in rows]
    cursor.execute(
        "SELECT w.DateKey, w.DeferredRevenue, (SELECT SUM(r.ClosingARR) FROM demo.RecurringRevenue r "
        "WHERE r.DateKey = w.DateKey AND r.ScenarioKey = w.ScenarioKey) FROM demo.WorkingCapital w"
    )
    by_month = defaultdict(list)
    mean_upfront = statistics.mean(upfront)
    for date_key, deferred, arr in cursor.fetchall():
        by_month[date_key // 100 % 100].append(float(deferred) / (mean_upfront * 0.5 * float(arr)))
    index = [statistics.mean(by_month[m]) if by_month[m] else 1.0 for m in range(1, 13)]
    return [
        {
            "key": "WorkingCapital.DsoDays",
            "value": f"{dso:.1f}",
            "description": "Days sales outstanding (receivables / billings x 30), mean of the last 12 months",
        },
        {
            "key": "WorkingCapital.DpoDays",
            "value": f"{dpo:.1f}",
            "description": "Days payables outstanding (payables / supplier spend x 30), mean of the last 12 months",
        },
        {
            "key": "WorkingCapital.UpfrontShare",
            "value": f"{mean_upfront:.4f}",
            "description": "Share of ARR billed annually upfront (deferred revenue / half of closing ARR), last 12 months",
        },
        {
            "key": "WorkingCapital.DeferredIndex",
            "value": json.dumps([round(x, 4) for x in index]),
            "description": "Deferred revenue seasonality index by calendar month, January first",
        },
    ]


def upsert(cursor, settings: list[dict]) -> None:
    for s in settings:
        cursor.execute(
            "UPDATE [plan].[Setting] SET SettingValue = ?, Description = ?, UpdatedAtUtc = SYSUTCDATETIME() WHERE SettingKey = ?",
            s["value"],
            s["description"],
            s["key"],
        )
        if cursor.rowcount == 0:
            cursor.execute(
                "INSERT INTO [plan].[Setting] (SettingKey, SettingValue, Description) VALUES (?, ?, ?)",
                s["key"],
                s["value"],
                s["description"],
            )


def load_settings(conn) -> int:
    cursor = conn.cursor()
    settings = static_settings() + derived_settings(cursor)
    upsert(cursor, settings)
    conn.commit()
    return len(settings)


def main() -> int:
    try:
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass
    conn = migrate.connect()
    try:
        print(f"plan.Setting: {load_settings(conn)} keys loaded")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
