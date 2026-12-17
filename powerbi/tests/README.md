# Power BI regression (milestone 2.1, PBI-03)

Proves that the repointed model (reads `rpt.*` views of `FinanceHub`) gives the same numbers as the original project (reads `demo.*` of `FinanceAnalytics`).

| File | What it is |
|---|---|
| `queries/*.dax` | 19 DAX queries: the key measures by year, quarter, month, region, product, segment, scenario; P&L matrix; scenario table of the Forecasting page; raw fact sums. The first line `// keys: N` says how many leading columns identify a row |
| `measure_list.json` | Every measure of the original model (272). Each one is evaluated in every context of `sweep_contexts.json` |
| `sweep_contexts.json` | 8 filter contexts (all dates, Sep 2026, 2025, 2026, a quarter, EMEA, forecast months, Mar 2027 with Downside) |
| `baseline_legacy.json` | Result from the **original** project (pl-PL, `demo`), taken 2026-11-30 and repeated once (identical) |
| `baseline_new_nosamples.json` | Copy on `FinanceHub_seed` built with `--no-samples` |
| `baseline_new_samples.json` | Copy on `FinanceHub_seed` with the 3 sample versions, 12 vendors and 40 invoices |
| `baseline_new_samples_after_fix.json` | The same after the budget fix of `docs/BUDGET_ONLY_MONTHS.md` |
| `baseline_fiscal.json` | Reference after the fiscal-year change of milestone 2.2 (fiscal YTD, label guards; 10 contexts) |
| `baseline_outlook.json` | **Reference after the 2.2 review** (growth blank without an actual, `(ytd ly)` over the months that have an actual). Compare future runs with it; the intended changes since `baseline_fiscal.json` are in `outlook_changes.md` (allow-list `expected_changes_outlook.json`) |
| `expected_changes_fiscal.json`, `compare_fiscal.md`, `fiscal_changes.md` | The measures allowed to change in 2.2, the comparison with legacy, and every before/after value (`docs/FISCAL_YEAR.md` summarises them) |
| `privacy_upload_fixture.py` | Milestone 2.3 privacy test: `add` posts one temporary visitor-upload invoice (TEST text everywhere) into the scratch copy `FinanceHub_seed`, `remove` deletes it again. It refuses any other database |
| `compare_ap.md` | Milestone 2.3: regression at the seed state against `baseline_outlook.json`: 6,025 values, 0 differences |
| `compare_*.md` | Reports of `compare_regression.py` (every text difference is listed) |

## How to run
1. Open the model in Power BI Desktop (never save the original project). Find its port: the modeling tools' `ListLocalInstances`, or the task manager.
2. `powershell -File scripts/run_regression.ps1 -Port <port> -Out tests/<name>.json` (about 30 seconds; read-only, only `EVALUATE` queries are sent).
3. `python scripts/compare_regression.py tests/baseline_outlook.json tests/<name>.json --report tests/<report>.md` (against the legacy baseline add `--allow tests/expected_changes_fiscal.json`)

Numbers must be equal. Text measures may differ only by the culture (decimal comma in pl-PL, decimal point in en-US); anything else fails.
Rows of type `Version` in the scenario list are an expected addition once samples are loaded.

The regression is run on **`FinanceHub_seed`** (`python database/tools/build_seed_db.py --name FinanceHub_seed --rebuild [--no-samples]`), because the working
`FinanceHub` has been rolled forward and no longer equals the legacy data. To run it, set the model parameter `Database` to `FinanceHub_seed`, refresh, run, and set it back.
