"""The system forecast cases (Base, Upside, Downside) in the demo schema, kept equal to the app's engine (milestone 5.0).

Power BI's "Forecasting & Scenarios" page reads the three cases from `demo.*` (ScenarioKey 3, 4, 5, through the rpt views), while the app
calculates them with its engine. Until 5.0 they were two different forecasts. `job-official` now calls `sync` after it has published the
official version, so there is one forecast source: the engine.

How, with no new database object and no new right:
  1. For each case the engine's payload (`payload.build`, the same one a published version uses) goes through `plan.usp_PublishVersion`
     on a throw-away version inside a transaction that is rolled back (the rehearsal's way). The procedure allocates it to the full grain
     (department, region, product, customer segment; segments by the actual mix of the last 12 months, `plan.fn_AllocationMix`) and the
     rows are read back from the rpt views (`ScenarioKey = 1000 + VersionId`), which role_jobs may read. Nothing is kept.
  2. The rows are compared with what `demo.*` holds for the case. Only a case that differs is written, in one transaction of its own
     (delete the case, insert the new rows). A run that finds no difference writes nothing.
The publish of the official version is committed before this runs and never depends on it (official_job.run).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass

from engine import PRESETS, apply_preset, calculate

from . import official_job, payload

# demo.Scenario keys of the three system cases, by engine scenario id
CASE_KEYS = {"base": 3, "up": 4, "down": 5}
THROW_AWAY = "Case sync"

# table -> (columns without ScenarioKey, in the order used to read and to write)
TABLES: dict[str, tuple[str, ...]] = {
    "Financials": ("DateKey", "AccountKey", "DepartmentKey", "RegionKey", "ProductKey", "SegmentKey", "Amount"),
    "RecurringRevenue": (
        "DateKey", "RegionKey", "ProductKey", "SegmentKey", "OpeningARR", "NewBusinessARR", "ExpansionARR", "ContractionARR",
        "ChurnedARR", "ClosingARR", "OpeningCustomers", "NewCustomers", "ChurnedCustomers", "ClosingCustomers",
    ),
    "Headcount": ("DateKey", "DepartmentKey", "Headcount"),
    "CashFlow": (
        "DateKey", "OpeningCash", "EBITDA", "CashTaxes", "InterestIncome", "ChangeInWorkingCapital", "OperatingCashFlow",
        "CapitalExpenditure", "FreeCashFlow", "ClosingCash",
    ),
}  # fmt: skip

Rows = dict[str, list[tuple]]


@dataclass(frozen=True)
class CaseResult:
    key: int
    name: str
    changed: bool
    rows: int


def case_drivers(inputs: official_job.Inputs, scenario_id: str):
    """The drivers of a system case: Base is the default drivers, Upside and Downside are presets of them (the same as the app)."""
    return inputs.drivers if scenario_id == "base" else apply_preset(inputs.drivers, scenario_id)


def engine_rows(conn, inputs: official_job.Inputs, scenario_id: str) -> Rows:
    """The full-grain rows of one case as the engine makes them. Written to the database inside a transaction that is always rolled
    back; the rows are read from the rpt views before that."""
    name = PRESETS[scenario_id]["name"]
    result = calculate(inputs.history, case_drivers(inputs, scenario_id), [], inputs.settings, scenario_id)
    session_id = str(uuid.uuid4())
    try:
        version_id = official_job._new_version(conn, THROW_AWAY, inputs.history.as_of, official=False, session_id=session_id)
        body = payload.build(inputs.actuals, inputs.history, inputs.run, result, result, version_id=version_id, forecast_case=name)
        conn.cursor().execute(
            "EXEC [plan].[usp_PublishVersion] @VersionId = ?, @SessionId = ?, @PayloadJson = ?, @PublishedBy = ?",
            version_id,
            session_id,
            json.dumps(body),
            official_job.PUBLISHED_BY,
        ).fetchall()
        return {table: _read(conn, f"rpt.[{table}]", columns, 1000 + version_id) for table, columns in TABLES.items()}
    finally:
        conn.rollback()


def _read(conn, source: str, columns: tuple[str, ...], scenario_key: int) -> list[tuple]:
    listed = ", ".join(f"[{c}]" for c in columns)
    order = ", ".join(f"[{c}]" for c in columns[: _key_width(columns)])
    cursor = conn.cursor().execute(f"SELECT {listed} FROM {source} WHERE ScenarioKey = ? ORDER BY {order}", scenario_key)
    return [tuple(row) for row in cursor.fetchall()]


def _key_width(columns: tuple[str, ...]) -> int:
    """How many leading columns identify a row (the dimension keys); the rest are values."""
    return len([c for c in columns if c.endswith("Key")])


def _stored(conn, table: str, columns: tuple[str, ...], scenario_key: int) -> list[tuple]:
    return _read(conn, f"demo.[{table}]", columns, scenario_key)


def differs(engine: Rows, stored: Rows) -> bool:
    return any(engine[t] != stored[t] for t in TABLES)


def _replace(conn, scenario_key: int, rows: Rows) -> None:
    cursor = conn.cursor()
    cursor.fast_executemany = True
    for table, columns in TABLES.items():
        cursor.execute(f"DELETE FROM demo.[{table}] WHERE ScenarioKey = ?", scenario_key)
        listed = ", ".join(["ScenarioKey", *(f"[{c}]" for c in columns)])
        marks = ", ".join("?" for _ in range(len(columns) + 1))
        if rows[table]:
            cursor.executemany(f"INSERT INTO demo.[{table}] ({listed}) VALUES ({marks})", [(scenario_key, *row) for row in rows[table]])


def sync(conn, inputs: official_job.Inputs | None = None) -> list[CaseResult]:
    """Brings demo's Base, Upside and Downside in line with the engine; returns what was done. Each case is its own transaction."""
    inputs = inputs or official_job.load_inputs(conn)
    results = []
    for scenario_id, key in CASE_KEYS.items():
        wanted = engine_rows(conn, inputs, scenario_id)
        have = {table: _stored(conn, table, columns, key) for table, columns in TABLES.items()}
        changed = differs(wanted, have)
        if changed:
            try:
                _replace(conn, key, wanted)
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
        else:
            conn.rollback()
        results.append(CaseResult(key, PRESETS[scenario_id]["name"], changed, sum(len(r) for r in wanted.values())))
    return results


def describe(results: list[CaseResult]) -> str:
    changed = [r for r in results if r.changed]
    if not changed:
        return "forecast cases: already equal to the engine, nothing written"
    return "forecast cases written from the engine: " + ", ".join(f"{r.name} ({r.rows:,} rows)" for r in changed)
