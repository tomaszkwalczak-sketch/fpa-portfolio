# Rules for work in `database/`

- Source of truth: `docs/DATA_PLATFORM.md` (what to build) and `docs/DATA_CONTRACT.md` (what others rely on).
- Target engine: **Azure SQL Database**. Locally we use SQL Server 2022 (`localhost`, Windows authentication), so
  only use features that work on both: no cross-database queries, no SQL Agent, no CLR, no `USE` statements inside
  migrations, and database compatibility level 160.
- Layout:
  - `migrations/` holds numbered, idempotent-safe scripts (`V001__create_schemas.sql`, ...), applied in order by
    `tools/migrate.py`. The applied list is recorded in `dbo.SchemaVersion`.
  - `seed/` holds the committed seed files (`seed/legacy/` copied once from `FinanceAnalytics`, `seed/derived/`
    for the derived history tables), the one-off export and derive scripts, and the loaders. The generator is
    not ported: history is never regenerated, new months are appended (milestone 1.4).
  - `jobs/` holds the monthly roll-forward (`rollforward.py`, calculations in `rolllib.py`, which needs no database) and the
    nightly cleanup. `tools/build_seed_db.py` builds a database in the seed state (used by tests and by Power BI regression).
  - `tests/` holds pytest tests: the contract tests, accounting checks and reconciliation.
  - `legacy/` is a read-only copy of the original scripts, kept for reference.
- Never edit an applied migration; add a new one. Never drop or rename an object listed in `docs/DATA_CONTRACT.md`.
- The apps never get DDL rights. Only the migration identity (`dbo`) changes structure.
- Every change ends with `pytest database/tests` passing.
- Do not touch `powerbi/` or `apps/` from a database task. If a change affects them, write it into `docs/PROGRESS.md`
  under "Needs follow-up".
