# Database

SQL Server database `FinanceHub` (local: `localhost`, Windows authentication). It changes only through numbered
migration files in `migrations/`. `legacy/` is a read-only copy of the original scripts.

## One-time setup (Windows, from the repository root)

```powershell
python -m venv database\.venv
database\.venv\Scripts\python -m pip install -r database\requirements.txt
copy database\.env.example database\.env      # then check the connection string inside
```

The empty database itself is created once with:

```powershell
sqlcmd -S localhost -E -C -Q "CREATE DATABASE FinanceHub; ALTER DATABASE FinanceHub SET COMPATIBILITY_LEVEL = 160"
```

## Loading the demo data (milestone 1.2)

The data comes from committed seed files, so nothing needs the original database except the one-off export.

```powershell
.venv\Scripts\python tools\migrate.py          # creates the tables (V002)
.venv\Scripts\python seed\load_seed.py          # loads seed/legacy and seed/derived (refuses if tables have rows)
.venv\Scripts\python seed\load_seed.py --reload # empties the seed tables first
```

- `seed/export_legacy.py` (one-off, read-only on `FinanceAnalytics`, needs `FINANCEANALYTICS_CONN`) wrote
  `seed/legacy/`. `seed/derive_new_tables.py` writes `seed/derived/` from those files. Re-running them gives the
  same bytes.
- The as-of month is stored in `demo.SyntheticDataNotice.ActualsThrough` and nowhere else.

## Settings and sample data (milestone 1.3)

```powershell
.venv\Scripts\python seed\load_settings.py          # plan.Setting: limits, stepped covenant schedule, derived working-capital values
.venv\Scripts\python seed\load_samples.py           # 3 official versions, 12 vendors, 40 invoices (refuses if they exist)
.venv\Scripts\python seed\load_samples.py --reload  # removes the sample rows first
```

- The covenant schedule lives in `seed/plan_settings.json` (one row per test date plus a flat-after value), never in code.
- Once `plan` and `ap` rows reference `demo`, `seed\load_seed.py --reload` stops on a foreign-key error. Remove the samples first
  (`load_samples.py --reload` recreates them afterwards).
- No SQL logins are created. The permission tests make temporary users `WITHOUT LOGIN` and use `EXECUTE AS USER`.

## Jobs and the seed-state database (milestone 1.4)

```powershell
.venv\Scripts\python jobs\rollforward.py               # roll to the last fully closed calendar month (1 Dec 2026 -> 2026-11)
.venv\Scripts\python jobs\rollforward.py --to 2026-12  # roll to a given month (tests)
.venv\Scripts\python jobs\nightly_cleanup.py           # visitor invoices, versions, sessions and AI usage
.venv\Scripts\python tools\build_seed_db.py --name FinanceHub_seed            # a database in the seed state (no roll)
.venv\Scripts\python tools\build_seed_db.py --name FinanceHub_seed --rebuild  # drop it and build it again
.venv\Scripts\python seed\load_samples.py --refresh-naive   # only rewrite the Naive step values of the 3 seed versions
```

- **The roll-forward** appends one actual month per run (the system Base forecast of that month plus a seeded deviation), moves the
  three forecast cases on, creates the Budget of a new fiscal year (Oct-Sep) when it is missing and writes a row to `app.JobRun`.
  The official version of the new month is published afterwards by the Forecast Studio job `job-official`. Running it twice for the same month does nothing. Details: `docs/DATA_PLATFORM.md`.
- **`FinanceHub` is rolled forward and no longer equals the legacy data.** `FinanceHub_seed` is the seed state: the exact comparison
  with `FinanceAnalytics` (DB-03), the covenant headroom and the Power BI regression of milestone 2.1 use it. The tests build it on first
  use. The roll-forward and cleanup tests build and drop throw-away databases (`FinanceHub_roll`, `FinanceHub_clean`).
- `seed\load_seed.py --reload` refuses when the database has months after the seed as-of (it would delete them).
- Posted invoices are protected by triggers (migration V011); a maintenance script that must delete them uses `tools/guards.py`.

## Everyday commands (from the `database` folder)

```powershell
.venv\Scripts\python tools\migrate.py --status   # what is applied / pending
.venv\Scripts\python tools\migrate.py            # apply pending migrations (a second run does nothing)
.venv\Scripts\python -m pytest                   # all tests (database tests skip if there is no connection)
.venv\Scripts\python -m pytest -m "not db"       # only tests that need no database (what GitHub runs)
.venv\Scripts\python -m ruff check .             # lint
```

## Rules

- Never edit a migration that has been applied; add a new `V###__name.sql`. `migrate.py` refuses to run if an
  applied file changed.
- Settings come from environment variables. `database/.env` is git-ignored; `.env.example` shows the names.
