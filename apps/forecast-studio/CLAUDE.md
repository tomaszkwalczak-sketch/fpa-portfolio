# Rules for work in `apps/forecast-studio/`

- Source of truth: `docs/FORECAST_STUDIO.md`, the mockup `docs/mockups/forecast-studio-v3.html`, and
  `docs/DATA_CONTRACT.md`.
- The mockup shows the accepted **look and behaviour**. Its numbers and its simplified JavaScript engine are
  placeholders: real numbers come from the database, and the real engine is the Python one described in
  FORECAST_STUDIO.md, section 4.
- Layout: `api/` (Python 3.12, FastAPI), `web/` (React + TypeScript + Vite), `jobs/` (nightly baseline and other
  scheduled work), `tests/`.
- Database access:
  - Read `demo` (actuals, budget, dimensions) and `rpt`.
  - Read and write `plan`, but **only** through the tables and procedures listed in DATA_CONTRACT.md.
  - Publishing goes **only** through `plan.usp_PublishVersion`.
  - Never write `demo`, `ap` or `rpt`, and never run DDL.
- If you need a new table, column or procedure, **do not create it here**. Add a migration in `database/migrations/`
  in a separate commit, update DATA_CONTRACT.md, run the contract tests, and tell the owner.
- Never edit `powerbi/`.
- Never hard-code months. The timeline comes from `demo.SyntheticDataNotice.ActualsThrough` (the "as-of" month).
- Settings come from environment variables (`.env` locally, Key Vault and Container Apps settings in Azure).
  The Claude API key is used only on the server; it must never reach the browser or the logs.
- Before writing Claude API code, load the `claude-api` skill.
