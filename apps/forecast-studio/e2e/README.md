# End-to-end test (FS-53)

A real browser opens the app, changes a driver, adds an adjustment, publishes, and checks the success card.

## On every pull request
The CI job `forecast-e2e` does it on a SQL Server that exists only for that run, with Cloudflare's test keys and a stand-in
for Claude. No Azure, no key, no cost. A failed run keeps a screenshot, a trace and the logs as the artifact `e2e-failure`.

On a PC with SQL Server (repository root, `FINANCEHUB_CONN` set as in `database/.env.example`):

```
pip install -r apps/forecast-studio/e2e/requirements.txt
python -m playwright install chromium
python -m pytest apps/forecast-studio/e2e
```

It drops and builds the database `FinanceHub_e2e` and rebuilds `web/dist`. It never touches `FinanceHub`.

## On the live site: Turnstile blocks automated windows
Cloudflare's bot check does not accept a browser driven by a program. On 2026-12-11 the page stayed on "Checking that you
are a person" with no box to tick, so the run stopped and published nothing. We do not try to get around the check.

**The live site is therefore checked by clicking through it by hand**; the same clicks run automatically on every pull
request. `prod_run.py` is kept in case the check changes. To try it, in PowerShell from the repository folder:

```
az login
powershell -File database\tools\allow_my_ip.ps1
apps\forecast-studio\api\.venv\Scripts\python apps\forecast-studio\e2e\prod_run.py
```

Type `yes`. A browser window opens on a new, empty profile folder (none of your sign-ins or cookies). If it gets in, it
publishes a version called "E2E check", hides it again and ends with `PASS`.

- It will not start from 20 minutes before to 10 minutes after a Power BI refresh, so a test version stays out of the report.
- It does not start if it cannot reach the database, because it could not hide the version afterwards.
- A run that gets in uses one of your network's 6 publishes a day, and no AI.
- If it says it could not hide the version: `python database/tools/hide_version.py` (with `FINANCEHUB_CONN` for Azure).
