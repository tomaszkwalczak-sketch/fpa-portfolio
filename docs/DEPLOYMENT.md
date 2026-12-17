# Deployment: Azure, GitHub Actions, Power BI service

Hosting choice: "cheap Azure", about €5–15 a month (see ARCHITECTURE.md, section 5).
Principle: **prove the cloud early (Phase 3), then deploy on every merge.** There is no big deployment at the end.

## 1. Environments

| Environment | Where | Database | Used for |
|---|---|---|---|
| **local** | Owner's PC | SQL Server `localhost`, database `FinanceHub` | Building and testing every milestone |
| **prod** | Azure, region **Sweden Central** (the subscription may not create Azure SQL servers in West Europe, North Europe or Germany West Central, see section 10), one resource group `rg-fpa-portfolio` | Azure SQL `FinanceHub` (Basic) | The public portfolio |

There is no separate staging environment, to save cost. Pull requests run all tests against a temporary database
in the CI runner (a SQL Server container) before merge. Until the release (Phase 8), the public URL is simply not
shared.

## 2. Azure resources (Bicep in `infra/`)

| Resource | Name (example) | Tier and settings |
|---|---|---|
| Resource group | `rg-fpa-portfolio` | — |
| Azure SQL logical server | `sql-fpa-<suffix>` | Entra ID admin = the owner; "Allow Azure services" ON (needed for Power BI); public network access ON with a firewall (owner's IP for admin work) |
| Azure SQL database | `FinanceHub` | **Basic**, 2 GB, compatibility level 160, backup retention 7 days |
| Container Apps environment | `cae-fpa` | Consumption only, Log Analytics workspace (30-day retention) |
| Container Apps | `ca-forecast-api` (4.0), later `ca-invoices-api`, `ca-platform-api` | min 0 / max 2 replicas, 0.5 vCPU / 1 GiB, HTTP ingress, user-assigned managed identity per app (`id-forecast`, `id-invoices`, `id-platform`). **`ca-forecast-api` has max 1 replica until milestone 4.1 adds per-session rate limits** (owner decision, 4.0: the endpoint is public, so this halves the worst case of a flood; revisit the maximum together with the rate limits) |
| Container Apps Jobs | `job-rollforward`, `job-cleanup` (3.3); later `job-baseline`, `job-official` (4.7) | Cron triggers (UTC), identity `id-jobs`, image on GHCR (see section 12) |
| Static Web App | `swa-fpa-portfolio` | **Free**; resource in **Central US** (West Europe was refused, section 12); custom domain `portfolio.<your-domain>` |
| Storage account | `stfpa<suffix>` | Standard LRS, Hot; container `invoices` (private); lifecycle rule deletes blobs after 30 days |
| Key Vault | `kv-fpa-<suffix>` | Standard, RBAC; secrets `anthropic-api-key`, `turnstile-secret` |
| Application Insights | `appi-fpa` | Workspace-based, daily cap 0.2 GB |
| Alert | `alert-job-rollforward-failed`, `alert-job-cleanup-failed`, action group `ag-fpa-owner` | Metric alert on failed job executions, e-mail to the owner (address passed at deploy time) |
| Budget | `budget-fpa` | €25 a month, e-mail alerts to the owner at 50%, 80% and 100% actual and 100% forecast. **Created by the owner in the portal at billing-account scope** (covers all spend); it is not in Bicep and must not be created again |

**Database access:**
- Each managed identity is added to its database role (DATA_CONTRACT.md section 4) by `database/tools/grant_app_identities.py` (a deploy step run by the owner, **not** a migration; the user is created from the identity's SID, which needs no directory permission). *(As built in 3.3; the earlier plan was a migration.)*
- Apps and jobs connect with `Authentication=ManagedIdentityToken` (as built in 3.3: `database/tools/azure_auth.py` asks the Container Apps identity endpoint for a token; the ODBC driver's own `ActiveDirectoryMsi` was not used). There are no passwords in Azure, except the read-only
  `pbi_reader` **contained database user** (`CREATE USER pbi_reader WITH PASSWORD ...`, member of `role_reader`),
  whose password the owner keeps in Key Vault (secret `pbi-reader-password`) and types into Power BI. A tool creates it
  (`database/tools/create_pbi_reader.py`), never a migration, so no password is ever in git. SQL authentication is switched
  on for the server only for this user (milestone 3.2).
- **Local database (Phases 1-2):** no SQL logins and no passwords are created. SQL Server accepts Windows
  authentication only. The migrations create the database roles (`role_reader`, `role_forecast`, `role_invoices`,
  `role_platform`, `role_jobs`) and their grants, which are portable. Permission tests create temporary users with
  `CREATE USER ... WITHOUT LOGIN` and use `EXECUTE AS USER` inside the test fixture; no migration creates users.
  The real identities (managed identities and `pbi_reader`) arrive in Phase 3.

## 3. What the owner does by hand (the build session gives click-by-click steps)

| # | When | Step |
|---|---|---|
| O-1 | Phase 0 | Install GitHub CLI (`winget install GitHub.cli`), run `gh auth login` |
| O-2 | Phase 3 start | Create an Azure account (pay-as-you-go) with your work e-mail or a new Microsoft account. Set up the **budget alert**. *Done (milestone 3.1): `budget-fpa`, billing-account scope; the owner confirms thresholds and e-mail in the portal (CLD-03).* |
| O-3 | Phase 3 | Install Azure CLI (`winget install Microsoft.AzureCLI`), run `az login` |
| O-4 | Phase 3 | Power BI: get a **work or school** Microsoft 365 tenant where you are the admin. If your domain e-mail is not on Microsoft 365, buy **Power BI Pro** (or Microsoft 365 Business Basic + Power BI Pro) through Microsoft's business sign-up, which creates `<name>.onmicrosoft.com`. To add your domain later, use a **TXT record only**; do **not** change MX records |
| O-5 | Phase 3 | Power BI admin portal → Tenant settings → Export and sharing → **Publish to web**: Enabled; "Choose how embed codes work": **Allow existing and new codes** |
| O-6 | Phase 3 | Approve the GitHub ↔ Azure trust (OIDC federated credential) that the build session prepares. You run the `az` commands it shows you. *Done in 3.1: the credentials are in Bicep (identity `id-gh-deploy`); the owner ran the deployment and `database/tools/grant_deploy_identity.py`.* |
| O-7 | Phase 4.8 | Anthropic Console: create a **new workspace** "fpa-portfolio", set a **monthly spend limit** (e.g. $20), create an API key in that workspace, and store it with `az keyvault secret set --vault-name kv-fpa-<suffix> --name anthropic-api-key --value <key>`. Never paste the key into a chat |
| O-8 | Phase 4.1 | Cloudflare: create a Turnstile widget for `portfolio.<your-domain>`; store the secret in Key Vault the same way; the site key is public |
| O-9 | Phase 8 | Cloudflare DNS: the CNAME for `portfolio.<your-domain>` → the Static Web App, then validate the domain in Azure |

## 4. CI/CD (GitHub Actions)

| Workflow | Trigger | Steps |
|---|---|---|
| `ci.yml` | Every pull request | Lint (ruff, eslint); unit tests; start a SQL Server 2022 container, apply all migrations, load a small seed, run the **contract tests** and API tests; build the frontends; Power BI `verify_report_bindings.py` |
| `deploy-db.yml` | Merge to `main` that changes `database/migrations/`, `database/tools/` or the workflow itself; and manual (in milestone 3.1 a push to the milestone branch also ran the read-only tests; that trigger and its credential are gone) | OIDC login → open the SQL firewall for the runner's IP (closed again at the end, always) → on `main` only: apply new migrations and set compatibility level 160 → run the **read-only** contract tests against Azure (`pytest -m "db and not writes and not local_only"`). Nothing is deployed from a branch. The deploy identity `id-gh-deploy` is a database `db_owner`, not the Entra admin |
| `seed-azure.yml` | Manual (`workflow_dispatch`), `main` only, the box must say `LOAD` | Migrations, `seed/load_seed.py`, `seed/load_samples.py`, `jobs/rollforward.py` against an empty Azure database |
| `deploy-forecast.yml` (4.0, files list extended in 4.1a) | Pull request / merge to `main` that changes `apps/forecast-studio/api/`, `database/tools/azure_auth.py`, the inspect script or the workflow; manual (`image_tag`) for a rollback | Build `apps/forecast-studio/api/Dockerfile`, **inspect the image** (same script as the jobs image, with this image's file pattern), on `main` push to GHCR (tag = commit SHA, and `latest`) → update `ca-forecast-api` → wait for the new revision (4 minutes at most) → **smoke test** (API and CORS) |
| `deploy-site.yml` (4.0, replaces `deploy-landing.yml`) | Merge to `main` that changes `apps/landing/`, `apps/forecast-studio/web/` or the workflow; manual | OIDC login → read the API and site addresses → `npm ci`, lint, typecheck, test, build the web app (base `/forecast/`, the API address baked in) → assemble `site/` (landing at `/`, web app at `/forecast/`) → read the deployment token (masked) → upload → **smoke test FS-00** (site, API, CORS). One workflow, because a Static Web App takes one upload for the whole site |
| `ci.yml` jobs `forecast-api`, `forecast-web` (4.0) | Every pull request | API: ruff and pytest (no database); web: `npm ci`, eslint, typecheck, vitest, build |
| `cleanup-images.yml` | Weekly | Keep the last 5 images per package in GHCR |

Rules:
- **Tests against Azure (owner rule, milestone 3.1).** A deploy workflow runs **only read-only** tests against Azure SQL. Tests that write `TEST` rows (and remove them again) never run automatically once the site is public: they run locally, or by hand against Azure with `ALLOW_AZURE_WRITE_TESTS=1`. Tests that create scratch databases or need the seed-state database never run against Azure at all (each Azure database is billed; `tools/build_seed_db.py` refuses `*.database.windows.net`). The split is automatic (`tests/conftest.py`): markers `writes` (fixtures `scratch`, `role_user`), `local_only` (seed, scratch-database and legacy fixtures) and `readonly` (the two permission-matrix tests, which only create and drop a temporary user to probe rights); the new `test_target_readonly.py` is the read-only twin of DB-01 and DB-02.
- Deploys only run from `main`.
- Images are tagged with the commit SHA, so rollback = re-deploy the previous SHA (`gh workflow run deploy-forecast.yml -f sha=<old>`).
- Migrations are forward-only. A bad migration is fixed by a new migration, never by editing the old one.

## 5. Settings and secrets

| Setting | local (`.env`) | prod |
|---|---|---|
| `FINANCEHUB_CONN` | `Driver={ODBC Driver 18 for SQL Server};Server=localhost;Database=FinanceHub;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes` or a test login | Apps and jobs: `...;Server=tcp:sql-fpa-<suffix>.database.windows.net,1433;Database=FinanceHub;Authentication=ManagedIdentityToken;Encrypt=yes` plus the environment variable `AZURE_CLIENT_ID` = the identity's client ID (no UID, no password; Container App environment variables). Tools, tests and workflows (owner's PC and GitHub Actions): `...;Authentication=AzureCliToken;Encrypt=yes` (the sign-in of `az login`, handled by `database/tools/azure_auth.py`; the ODBC driver of this PC has no `ActiveDirectoryDefault`). Set it in the shell for that run, never in a committed file |
| SQL session setting `LOCK_TIMEOUT` | Every connection runs `SET LOCK_TIMEOUT 30000` right after it opens (the test connection does) | The same in every app and job (in the connection factory), so a lock wait fails after 30 seconds with error 1222 and a clear message instead of hanging a request |
| `ANTHROPIC_API_KEY` | Owner's own test key, optional (AI features fall back to templates without it) | Key Vault reference |
| `TURNSTILE_SECRET` | Cloudflare test secret `1x0000000000000000000000000000000AA` (always passes; it is public, so it may be in `.env.example`) | Key Vault secret `turnstile-secret`, read by the Container App with its own identity (as built in 4.1a: section 14) |
| `AI_MODEL_<FEATURE>` (`SCENARIO`, `COMMENTARY`, `BRIDGE`) | not set = `claude-sonnet-5-5` | not set = `claude-sonnet-5-5` (owner, 2026-12-11) |
| `LIMIT_AI_PER_SESSION_PER_HOUR`, `LIMIT_AI_PER_NETWORK_PER_DAY` | not set = 10 and 20 | the same. The daily caps for everybody are in the database: `plan.Setting` `AiDailyCap` (60 runs) and `AiDailyBudgetUsd` (0.60); set either to 0 to switch the AI off |
| `CORS_ORIGINS` | `http://localhost:5173` | the Static Web Apps default host plus the `corsExtraOrigins` parameter of `infra/main.bicepparam` (`https://www.fpa-portfolio.com`, `https://fpa-portfolio.com`), comma separated |
| `POWERBI_PUBLIC_URL`, `REFRESH_TIMES` | placeholders | The real link and schedule |

## 6. Power BI service setup (Phase 3, milestone 3.2; as built in section 11)
The committed model always reads `localhost` / `FinanceHub` (local development keeps working). The service copy reads Azure
through the semantic model's **parameters** `Server` and `Database`, which are set in the service, never in git.
1. **Publish = Publish in Desktop, then run `powerbi/scripts/post_publish.ps1`.** In Power BI Desktop (`powerbi/FinancialAnalysis.pbip`)
   press Refresh, then **Publish** to the workspace `FP&A Portfolio`. A republish resets the service parameters to the file values
   (`localhost`), so every publish is followed by the script, which sets `Server` and `Database` in the service through the Power BI
   REST API, starts a refresh and waits up to 5 minutes (`-NoRefresh` only sets the parameters, `-Status` shows parameters, schedule and
   refresh history, `-Verify` checks that the published model equals Azure SQL). It reads the workspace and model by name and the server name from your Azure login: nothing personal is stored.
   **A publish that replaces the model also clears the data source credentials** (seen 2026-12-11), so **enter them again (step 2) before
   running `post_publish.ps1`**: Basic, `pbi_reader`, privacy level Organizational. Without them the script's refresh fails.
2. In the service, open the semantic model → Settings:
   - **Data source credentials:** Basic, `pbi_reader`, privacy level Organizational (the password is in Key Vault, section 11);
   - **no gateway** (cloud source, "Allow Azure services" is on);
   - **Scheduled refresh** at 08:00, 10:00, 12:00, 14:00, 16:00, 18:00, 20:00, 23:00 (Central European time zone);
   - failure e-mails on.
3. Report → File → Embed report → **Publish to web**. Copy the link and embed code into `POWERBI_PUBLIC_URL`.
4. Note: after a model change, re-publish from Desktop and run the script. The Publish-to-web link stays the same.

## 7. Smoke tests (after every deploy, `apps/forecast-studio/tests/smoke/smoke.py`, as built in 4.0: section 13)
1. `GET /api/forecast/health` returns 200 within 60 s (allowing a cold start), and reports the expected as-of month.
2. `GET /bootstrap` returns 12 forecast months and non-zero actual revenue.
3. `POST /calculate` with default drivers returns balanced results (the ARR bridge closes, cash rolls forward).
4. The frontend `/forecast/` returns 200 and contains the app root element.
5. The contract tests run against Azure SQL using a read-only test role.
6. Weekly (manual in Phase 4.7, then scheduled): the publish path, where a test session publishes and then archives
   a version.

## 8. Milestones for Phase 3

| # | Milestone | Steps | Done when |
|---|---|---|---|
| 3.1 | Azure foundation | Owner steps O-2, O-3; Bicep for the resource group, SQL, Key Vault, Log Analytics, App Insights (the budget exists, billing-account scope); OIDC trust (O-6); `deploy-db.yml`; migrations and the seed load to Azure SQL; contract tests against Azure. **Built, see section 10** | CLD-01 to CLD-03 |
| 3.2 | Power BI in the service | Owner steps O-4, O-5; publish; credentials; schedule; Publish to web link | CLD-04 to CLD-06 |
| 3.3 | App hosting ready | Container Apps environment, Static Web App, storage, identities and DB users; jobs for roll-forward and cleanup deployed; a placeholder page at `/` **Built, see section 12** | CLD-07 to CLD-09 (plus CLD-10, CLD-11) |

Then Phase 4 starts with milestone 4.0 (FORECAST_STUDIO.md).

## 9. Release checklist (Phase 8)
- [ ] All acceptance items pass on prod (Claude chat runs the full list).
- [ ] Custom domain with HTTPS works; old default URLs redirect or are not shared.
- [ ] Turnstile, rate limits and the AI daily cap are verified (try to exceed each).
- [ ] The Anthropic workspace spend limit is set and the key works only from Key Vault.
- [ ] The budget alert is active; the actual monthly cost over the last 30 days is within the expected range.
- [ ] The roll-forward job ran at least once in the cloud; Power BI shows the new as-of month.
- [ ] Cleanup job ran; seed data is intact.
- [ ] Power BI scheduled refresh: the last 7 days have no failures.
- [ ] Every page shows the synthetic-data notice.
- [ ] (The whole go-public checklist, with the decision on the git history, is in `docs/RELEASE.md`.)
- [ ] **Publish the portfolio from a fresh repository** (a single initial commit), not by making this repository public (owner decision, milestone 3.1): the history here holds earlier commit identities (a private e-mail on one merge commit, an older GitHub name). Run the secret scan on the fresh repository's content before publishing.
- [ ] **Remove the search-engine block at launch** (added in 4.0, owner decision: the site must not be indexed before launch): delete `apps/landing/robots.txt`, the `<meta name="robots" content="noindex">` tags in `apps/landing/index.html` and `apps/forecast-studio/web/index.html`, and the `X-Robots-Tag` header in `apps/landing/staticwebapp.config.json`; update the smoke test (`robots` checks in `apps/forecast-studio/tests/smoke/smoke.py`); then check that `/robots.txt` no longer disallows and that a search engine may index the pages. The three Container Apps' APIs are JSON and are not covered.
- [ ] The landing page, video and all 4 tiles work on desktop and mobile (video 9:16 version).
- [ ] An end-to-end recruiter test: open the link on another device → watch the video → publish a forecast →
      next refresh → see it in Power BI → upload an invoice → post → drill through in Power BI → download Excel →
      refresh → matches.

## 10. As built (milestone 3.1, 2026-12-02)

**Region: Sweden Central.** The subscription (a new pay-as-you-go account) may not create Azure SQL servers in West Europe, North Europe, Germany West Central, Switzerland North, Norway East or East US 2 (`RegionDoesNotAllowProvisioning` / `locationineligible`: "provisioning is restricted in this region"; an exception needs a support request). Before choosing a region run `az rest --method get --url https://management.azure.com/subscriptions/<id>/providers/Microsoft.Sql/locations/<region>/capabilities?api-version=2021-11-01` and look for `status: Available`. Available at the time: Sweden Central, Poland Central, Italy North, Spain Central, France Central, UK South, UK West, Central US. Sweden Central and Basic cost the same as West Europe (€0.1468 a day). A first deployment to North Europe failed on the SQL server and was deleted again (resource group removed, the soft-deleted Key Vault name purged).

| Resource | Name | As built |
|---|---|---|
| Resource group | `rg-fpa-portfolio` | Sweden Central, tag `project=fpa-portfolio` |
| SQL server | `sql-fpa-e6054` | **Entra-only sign-in** (no SQL password existed in 3.1; milestone 3.2 switched SQL authentication on for `pbi_reader` only, section 11), Entra admin = the owner, TLS 1.2, public access with firewall: rule `AllowAllWindowsAzureIps` (Bicep) and `allow-owner-ip` (kept by `database/tools/allow_my_ip.ps1`, never by Bicep) |
| SQL database | `FinanceHub` | Basic (5 DTU), 2 GB, collation `Polish_CI_AS` (the same as the local database), compatibility level **160** (set by `database/tools/set_compat_level.py`, Bicep cannot), backup retention 7 days, locally redundant backups |
| Key Vault | `kv-fpa-e6054` | Standard, RBAC, soft delete 7 days, the owner is Key Vault Administrator |
| Log Analytics | `log-fpa` | PerGB2018, 30 days, **daily cap 0.2 GB on the workspace** (a workspace-based Application Insights is capped there; raise it in 3.3 if Container Apps logs need more) |
| Application Insights | `appi-fpa` | Workspace-based, 30 days |
| Deploy identity | `id-gh-deploy` | User-assigned managed identity with federated credentials (OIDC, no secrets) for the repository's `main` branch (a temporary one for the milestone branch existed during 3.1 and was deleted on 2026-12-02); role "SQL Server Contributor" on the SQL server only (it opens the runner's firewall rule); `db_owner` inside `FinanceHub` (granted once with `database/tools/grant_deploy_identity.py`, the SID form needs no directory permission) |
| Budget | `budget-fpa` | **Billing-account scope**, EUR 25 a month, alerts at 50%, 80%, 100% actual and 100% forecast; created by the owner in the portal; not in Bicep. `az consumption budget list` and the subscription budgets API do not list it (it is not a subscription budget), so CLD-03 is confirmed by the owner in the portal (thresholds and alert e-mail) |

Expected cost of milestone 3.1: about **€4.5 a month** (SQL Basic; everything else is free at this volume; worst case about €8 with the daily cap). Nothing from 3.2 or 3.3 exists yet: no `pbi_reader`, no app identities, no Container Apps, no storage.

**OIDC subject format.** This repository's OIDC tokens name the repository with its immutable IDs (`repo:<owner>@<ownerId>/<name>@<repoId>:ref:refs/heads/<branch>`), not with `owner/name`; the first CI run failed with AADSTS700213 until the credentials used that form (Bicep parameter `githubSubjectRepository`). A new repository (Phase 8) needs its own IDs there.

**Entra-only and Power BI.** In 3.1 the server was Entra-only (no SQL authentication). Milestone 3.2's `pbi_reader` has a password, so 3.2 switched SQL authentication on (owner decision, 3.1: acceptable, only for `pbi_reader`); see section 11.

**Deploying the Bicep again** (`infra/README.md`): `az deployment sub what-if` against the live state shows 11 resources unchanged and 2 ignored; it lists two "Modify" entries that are noise of the preview, not changes: the role assignment's `principalId` (a value only known at deploy time; equal to the identity's real one) and two defaults of Application Insights (`Flow_Type`, `Request_Source`) that the service does not return.

**Loaded from the owner's PC (the workflows cannot start before they are on `main`), with `Authentication=AzureCliToken` and the owner's `az login`:** migrations V001-V014 (9 s), `load_seed.py` (50 s, 18 tables), `load_samples.py` (66 s: 3 official sample versions, 12 vendors, 40 invoices), `jobs/rollforward.py` (2 min 8 s; as-of 2026-09 to 2026-11, published FC Oct-26, FC Nov-26, FC Dec-26). Basic (5 DTU) was fast enough, no scaling was needed. `.github/workflows/seed-azure.yml` does the same on demand once it is on `main`.

**Parity local vs Azure** (`database/tools/compare_databases.py`, read-only, both as-of 2026-11): 60 of 61 tables and views in `demo`, `plan`, `ap`, `app`, `rpt`, `dbo` have equal row counts and equal sums of every numeric column, including all of `demo` and `rpt` (for example `rpt.Financials` 110,160 rows). Expected differences: `app.JobRun` (3 rows locally from two roll days, 1 on Azure); the generated numbers `VersionId`, `ScenarioKey` and `rpt.Scenario.SortOrder` (local 5, 6, 7, 282, 283, 475, Azure 1 to 6, because tests on the PC used up identity numbers: every version is compared by name instead and matches); publish times of FC Nov-26 (local 2026-11-30 19:26:58, Azure 2026-11-03 06:00:00, because Azure caught up both months in one run) and FC Dec-26 (local 2026-12-01 19:52:01, Azure 2026-12-02 15:27:33); `dbo.SchemaVersion` apply times.

**Reserved words.** The only schema, table, view, procedure or column name in the six schemas that is a T-SQL reserved word is the schema `plan` (always written `[plan]`). The migrations, the loaders, the roll-forward and all contract tests work on Azure SQL with it.

**Tests against Azure (2026-12-02):** read-only run `pytest -m "db and not writes and not local_only"` **134 passed** (3 min 58 s); the write tests, run by hand with `ALLOW_AZURE_WRITE_TESTS=1` **63 passed** (8 min 28 s) and left no `TEST` row behind (no test invoice, vendor, version, session or temporary user); 55 local-only tests are skipped on Azure by design. Parity was unchanged after the write run.

**After the merge of milestone 3.1 (2026-12-02):** the temporary credential `gh-phase3-3-1-foundation` was deleted with the owner's `az` login, `phase3/3.1-foundation` left `deployBranches` in `infra/main.bicepparam` and the `phase3/**` push trigger left `deploy-db.yml`. Only `gh-main` remains.

## 11. As built (milestone 3.2, Power BI in the service, 2026-12-02)

**SQL authentication, only for `pbi_reader`.** `az sql server ad-only-auth disable` switched it on. Azure did not ask for an admin password: a server created Entra-only carries a placeholder SQL admin login (`CloudSA...`) whose password nobody knows. That login is never used. `infra/resources.bicep` says `azureADOnlyAuthentication: false` and `what-if` shows the server unchanged. Everyone else still signs in with Entra ID.

**`pbi_reader`** is a contained database user (`authentication DATABASE`), member of `role_reader` only. It is made by `database/tools/create_pbi_reader.py --vault kv-fpa-<suffix>` (run by the owner after `az login`; never a migration). The tool generates 40 random characters, stores them in Key Vault as the secret `pbi-reader-password` **first**, then runs `CREATE USER`; it never prints, logs or writes the password to a file (`database/tools/keyvault_secret.py` calls the Key Vault REST API with the `az` token, so the value is never on a command line). Running it again changes nothing.

**CLD-06 (`database/tools/verify_pbi_reader.py --vault kv-fpa-<suffix>`, run 2026-12-02):** signed in as `pbi_reader` with SQL authentication, member of `role_reader` and of no other role; `SELECT` works on 19 of 19 objects in `rpt`; `SELECT` is refused (permission denied) on 42 of 42 tables and views in `demo` (18), `plan` (12), `ap` (7), `app` (4) and `dbo` (1); `EXECUTE` is refused on all 9 procedures; `INSERT` and `DELETE` on a `rpt` view, `CREATE TABLE` and `INSERT` into a base table are refused. Result: PASS. The tool lists the objects with the owner's Entra sign-in, so the numbers move when the schema grows.

**Read the password yourself (never printed, never in chat or git):**
```powershell
az keyvault secret show --vault-name kv-fpa-<suffix> --name pbi-reader-password --query value -o tsv | clip
```
It goes to the clipboard only; paste it into the credential box of the Power BI service, then copy something else to clear the clipboard.

**Rotate the `pbi_reader` password** (on a schedule, or when it may have leaked):
1. `python database/tools/create_pbi_reader.py --vault kv-fpa-<suffix> --rotate` (with `FINANCEHUB_CONN` pointing at Azure and `Authentication=AzureCliToken`, as in `database/.env.example`). It writes a new version of the Key Vault secret, then runs `ALTER USER pbi_reader WITH PASSWORD`. Between those two steps nothing is lost: the new password is already in Key Vault.
2. Run `python database/tools/verify_pbi_reader.py --vault kv-fpa-<suffix>` (it reads the new secret; PASS means the new password works and the rights are unchanged).
3. In the service: semantic model → Settings → Data source credentials → Edit credentials → Basic, user `pbi_reader`, the new password (copy it with the command above), privacy level Organizational. Until this is done the scheduled refresh fails and sends the failure e-mail.
4. Check the next refresh in the history (`post_publish.ps1 -Status`).

**Security trade-off (owner decision, accepted):** SQL authentication on a public endpoint. Limits: the only SQL login in use is `pbi_reader`, with a random 40-character password, read-only on `rpt`; the firewall allows Azure services and the owner's IP; the server's own admin login is an unusable placeholder.

**The Power BI service copy (as built).**
- Workspace `FP&A Portfolio` (Pro licence mode), semantic model and report `FinancialAnalysis`, no gateway. Parameters in the service: `Server` = the SQL server, `Database` = `FinanceHub`, set by `powerbi/scripts/post_publish.ps1` (Power BI REST API, `Default.UpdateParameters`). Credentials: Basic, user `pbi_reader`, privacy level Organizational (typed once in the service; the password is copied from Key Vault with the command above).
- **The script and the two logins.** The Azure subscription of this project belongs to a different account than the Power BI Pro licence, so the script keeps its own Azure CLI profile for Power BI (folder `.azure-powerbi` in the user's home folder, one browser sign-in with `az login --allow-no-subscriptions`); `-UseDefaultAzLogin` uses the normal login when both are the same account. It reads the workspace and the model by name and the server name from the Azure login at run time, so nothing personal is committed. `-NoRefresh` only sets the parameters, `-Status` is read-only (parameters, schedule, last 12 refreshes). On shared capacity API refreshes are limited to 8 a day.
- **First refresh: 73 seconds** on Basic (5 DTU), 2026-12-02; no scaling to S0 was needed. The first **scheduled** refresh (23:00 CET, same day) completed in **13 minutes** (22:00:02Z to 22:13:04Z), much slower than the on-demand runs (41 to 73 seconds); cause unknown. Watch it in the history (`-Status`); S0 for the refresh window is the fallback.
- **Schedule** (read back with `-Status`): enabled, Central European Standard Time, every day at 08:00, 10:00, 12:00, 14:00, 16:00, 18:00, 20:00 and 23:00, failure notification on. The notification goes to the work mailbox of the model owner; it cannot be forwarded to a mailbox outside the organisation, so failures are also read with `post_publish.ps1 -Status`.
- **Publish to web (public link, meant to be public, synthetic data only):**
  **The link for the landing page (`POWERBI_PUBLIC_URL`), ending in `&language=en-US`:**
  `https://app.powerbi.com/view?r=eyJrIjoiNTE2NmFiMTMtMGM2OC00ZDAyLWI4ZmItNjRmYTEzY2ViZWU3IiwidCI6IjIyY2Q1ZTVmLTU1MWEtNGRkMC04NTY1LWQ3ODVjYzQyMjJiMyJ9&language=en-US`
  The ending forces English number formats (`€5.4M`, `12.4%`, "All", "1 of 9"; PBI-02 passes with it). Without it the visitor's browser language decides (a Polish browser shows `€5,4 mln`), so always publish the link with the ending. The link carries the tenant ID in encoded form, as every such link does. To withdraw it: service → Settings → Manage embed codes → delete.
- **`post_publish.ps1 -Verify`** (read-only, run after the script or any time): runs DAX queries on the published model and the same questions in SQL on Azure and prints PASS/FAIL for: parameters point at Azure, as-of month, row counts of Financials, Recurring Revenue, Date and AP Invoice, and the Financials amount total. First run 2026-12-02: **7 of 7 PASS** (as-of Nov 2026, 110,160 Financials rows, 6,120 recurring-revenue rows, 1,156 date rows, 40 invoices, amount total equal). It needs the Power BI REST API setting "Dataset Execute Queries" (on by default).
- **Checks in the service** (CLD-04 to CLD-06 and the Phase 3 follow-ups): see `docs/PROGRESS.md`, log entry "Milestone 3.2", and `docs/ACCEPTANCE.md`. Evidence: `powerbi/docs/screenshots/service-*.jpg`.
- **After a model change: Publish in Desktop, then `post_publish.ps1`** (section 6). **Tested on 2026-12-02:** a Desktop republish (Replace) resets `Server` and `Database` to the file values (`localhost`); the schedule survived, and so did the stored credentials in that test. **On 2026-12-11 a Replace publish cleared the credentials**, so check them and enter them again before the script (section 6). Until the script has run, a refresh fails with `ModelRefreshDisabled_CredentialNotSpecified`, so run the script right after publishing. The script's refresh then completes without any click in the service (41 seconds).

## 12. As built (milestone 3.3, app hosting, 2026-12-02)

Bicep: `infra/hosting.bicep` (called from `infra/main.bicep`); deploy steps in `infra/README.md`. `what-if` before the deploy: 19 to create, 2 preview-noise modifies, nothing deleted; **after** the deploy: no create and no delete, 11 "modify" entries that are not changes (server defaults, the job's client ID written as a deploy-time reference to the same value, and the e-mail address, which what-if cannot compare because it is a secure parameter).

| Resource | Name | As built |
|---|---|---|
| Container Apps environment | `cae-fpa` | Consumption profile only, logs to `log-fpa` (its 0.2 GB a day cap covers them), no zone redundancy |
| Jobs | `job-rollforward` | `0 3 1 * *` (UTC: the 1st at 03:00, 04:00 CET, before Power BI's 08:00 refresh), runs `python jobs/rollforward.py`, 0.5 vCPU / 1 GiB, timeout 30 min, no retry, parallelism 1 |
| | `job-cleanup` | `0 1 * * *` (every night 01:00 UTC), runs `python jobs/nightly_cleanup.py`, same size |
| Identities | `id-forecast`, `id-invoices`, `id-platform`, `id-jobs` | User-assigned; database users and roles per DATA_CONTRACT.md section 4 (below); only `id-jobs` is used so far (both jobs) |
| Static Web App | `swa-fpa-portfolio` | Free, **Central US**. **West Europe was refused** for new Static Web Apps on this subscription (`locationineligible`, like the SQL regions in 3.1); the Free plan exists only in Central US, East US 2, West US 2, West Europe and East Asia, and `what-if` accepted the other four. The content is served from a global network; the region only holds its settings. The landing page (`apps/landing`, a small Vite project, `docs/LANDING.md`; a placeholder page until Phase 7.1) |
| Storage | `stfpae6054` | StorageV2, Standard LRS, Hot, TLS 1.2, no public blob access, **no account keys** (Entra sign-in only), container `invoices` private, lifecycle rule `delete-invoices-after-30-days` (block blobs under `invoices/`, 30 days after the last write). No identity has a role on it yet: `id-invoices` gets "Storage Blob Data Contributor" on the container in Phase 5 |
| Deploy rights | custom role `fpa-app-deployer (rg-fpa-portfolio)` + "Managed Identity Operator" on `id-jobs` | For `id-gh-deploy`: read, write and start Container Apps Jobs, read the environment, read the Static Web App and its deployment token. No built-in role covers a job's write rights (Container Apps Contributor has none). It cannot create resources, assign roles or touch SQL, Key Vault or storage |
| Alert | `alert-job-rollforward-failed`, `alert-job-cleanup-failed`, action group `ag-fpa-owner` | Metric `Executions` with `state = Failed` > 0 in 1 hour, checked every 15 minutes, one rule per job (Azure does not allow a multi-resource alert for Container Apps Jobs); e-mail with the common alert schema |

**Expected cost of 3.3: about EUR 0.05 a month** (storage; everything else is free at this volume): the environment has no base fee, both jobs use about 500 vCPU-seconds a month against a free grant of 180,000, the Static Web App is Free, the 2 alert time series are inside the first 10 free (Microsoft's price list: 0 up to 10, EUR 0.0912 each above), e-mail is free, GHCR is free. The total stays about **EUR 4.5 a month** (SQL Basic).

**Database users (`database/tools/grant_app_identities.py`, run 2026-12-02 with the owner's `az login`):** `id-forecast` to `role_forecast`, `id-invoices` to `role_invoices`, `id-platform` to `role_platform`, `id-jobs` to `role_jobs`; type EXTERNAL_USER, no password; `--check` is read-only. Migration **V015** (one grant: `role_jobs` may DELETE `plan.DriverSet`) was applied to Azure with `migrate.py` the same day: the roll-forward, run as `role_jobs` for the first time, stopped on that missing right.

**Sign-in of the jobs.** `FINANCEHUB_CONN` = `...;Authentication=ManagedIdentityToken;Encrypt=yes`, `AZURE_CLIENT_ID` = the client ID of `id-jobs`. `azure_auth.py` gets the token from `IDENTITY_ENDPOINT` / `IDENTITY_HEADER` (set by Azure inside the job) and passes it to the driver; nothing is stored. The jobs worked at the first attempt.

**The image (`database/jobs/Dockerfile`, package `ghcr.io/tomaszkwalczak-sketch/fpa-jobs`, public).** Python 3.12 slim (Debian 12), ODBC Driver 18, pyodbc, non-root user, **15 project files** under `/app/database/` (jobs 5 incl. `requirements.txt`, seed code 7 incl. `plan_settings.json`, tools 3) by an explicit `COPY` list and a deny-by-default `Dockerfile.dockerignore`. `inspect_job_image.sh` lists the image in every build (artifact `job-image-files`) and fails on a file outside that pattern, on a forbidden file name anywhere in the image, or on a secret-looking environment variable (the only exception: `GPG_KEY`, the public fingerprint of Python's signing key from the base image). A test that stages exactly the copied files found one lazy import (`load_seed`) that a plain import test misses. The package is public, so Azure pulls it without any registry password (checked anonymously: HTTP 200). **Public means the job code is public**: it holds no secret and no data.

**Results (2026-12-02):** the two jobs each ran once in Azure (CLD-08); one deliberately failed execution fired the alert (CLD-10); the landing page was deployed by CI and answers over HTTPS (CLD-09); `deploy-jobs.yml` moved both jobs to the CI-built image (`[deploy]` commit on the branch), and the cleanup ran on it afterwards. The first roll in Azure found nothing to roll, because Azure was already at 2026-11. Details and numbers: ACCEPTANCE.md CLD-07 to CLD-11.

**Temporary branch credential (owner decision, 3.3), removed.** `gh-phase3-3-3-hosting` on `id-gh-deploy` let the milestone branch log in to Azure so that CI could be proven before the merge. After PR 13 was merged it was **deleted with the owner's `az` login** (`az identity federated-credential list` now shows only `gh-main`), `phase3/3.3-hosting` left `deployBranches` in `infra/main.bicepparam`, and the branch trigger and the `[deploy]` gate left `deploy-jobs.yml` and `deploy-landing.yml` (closeout PR). `what-if` against the live state shows no create and no delete. On the branch the Azure steps had only run when the commit message contained `[deploy]` (GitHub cannot start a workflow by hand from a branch). A later milestone that needs a branch credential may add its branch to `deployBranches` again and remove it after the merge:
```powershell
az identity federated-credential delete --identity-name id-gh-deploy --resource-group rg-fpa-portfolio --name <credential name> --yes
```

**Things learned:** (1) **verify the e-mail address of the Azure account before testing alert e-mail**: until it was verified, the action group's test notification was refused (HTTP 400 "no valid receivers", CLI and REST) and the real alert e-mail did not arrive; the portal said the verification was done at the first attempt but it was not, and it worked about 30 minutes after a second attempt. The alert itself was proven by a forced failure; a metric alert is stateful, so it notifies only when it changes state (Fired, then Resolved about an hour after the last failure), and a second failure while it is still Fired sends nothing; (2) the failed run needs `--command false`: from Git Bash `/bin/false` is rewritten into a Windows path and the container never starts (an execution then stays `Running`; stop it with `az containerapp job execution stop`); (3) the alert fires about 5 minutes after the metric arrives (the rule runs every 15 minutes); (4) `az ... -o tsv` output ends in a carriage return on this PC: strip it before using a value; (5) an overridden start (`az containerapp job start --command`) needs `--image` and `--container-name job`.

**Local database is for development only.** From now on the monthly roll runs in Azure (`job-rollforward`, on the 1st at 03:00 UTC). The local `FinanceHub` is no longer rolled by hand and may fall behind the as-of month of Azure; rebuild it from the seed (`build_seed_db.py`, `load_seed.py`, `load_samples.py`) or re-run `rollforward.py` locally if a test needs a current as-of month. Power BI in the service reads Azure.

## 13. As built (milestone 4.0, Forecast Studio walking skeleton, 2026-12-03)

**What exists.** `apps/forecast-studio/api/` (FastAPI, Python 3.12), `apps/forecast-studio/web/` (Vite + React + TypeScript), the Container App `ca-forecast-api`, and `/forecast/` on the existing Static Web App. The landing placeholder stays at `/`.

| Part | As built |
|---|---|
| API routes | `GET /api/forecast/health` (liveness, **no database**, returns the engine version) and `GET /api/forecast/bootstrap` (as-of month from `demo.SyntheticDataNotice.ActualsThrough`, and the revenue of that month: `demo.Financials`, `ScenarioKey` 1, accounts with `IsRevenue`). A database failure answers 503 with `{code, message, errorId}` (plain English, the details only in the log). **Deviation from FORECAST_STUDIO.md section 7** (owner decision): `/health` does not return the as-of month; see that section |
| Sign-in | `database/tools/azure_auth.py` (the one shared helper, copied into the image by an explicit list): `Trusted_Connection` on the PC, `AzureCliToken` for a run against Azure from the PC, `ManagedIdentityToken` in Azure. Every connection runs `SET LOCK_TIMEOUT 30000`. Settings only from environment variables: `FINANCEHUB_CONN`, `AZURE_CLIENT_ID`, `CORS_ORIGINS` (`.env.example` shows the names) |
| Container App | `ca-forecast-api` in `cae-fpa`, Sweden Central, identity `id-forecast` (database role `role_forecast`), 0.5 vCPU / 1 GiB, HTTP ingress on port 8000 (HTTPS only), liveness and readiness probes on `/health`, **min 0 / max 1 replica** (see below), HTTP scale rule at 30 concurrent requests (20 since 4.1a), no secrets, no registry credentials. CORS is done by the app: `CORS_ORIGINS` = `https://<Static Web App host>` only (exact origin, GET and OPTIONS); a foreign origin gets no CORS header |
| Image | `apps/forecast-studio/api/Dockerfile` (Python 3.12 slim, ODBC 18, non-root, **7 project files in 4.0, 22 since 4.1a (section 14)** by an explicit `COPY` list and a deny-by-default ignore file), package `ghcr.io/tomaszkwalczak-sketch/fpa-forecast-api`, **public** after the owner reviewed the file list. Inspected in every build by `inspect_job_image.sh` with this image's own allowed-file pattern. About 155 MB |
| Web | Vite `base: '/forecast/'`; the API address is read from Azure at build time (`VITE_API_BASE`, public, baked into the bundle). One page: skeleton and "Starting the forecast engine…" until `/health` answers, "Still waking up…" with a retry after 30 s, a plain-English error with the error id, then as-of month and last actual revenue (English formats whatever the browser language). 70 KB gzipped |
| Static Web App | One upload for the whole site: `deploy-site.yml` assembles `apps/landing/` (at `/`) and the web build (at `/forecast/`) into `site/` and uploads it (it replaced `deploy-landing.yml`, because two workflows would overwrite each other). `/forecast` without the slash is served directly (HTTP 200), so no redirect rule is needed. There is no client-side routing yet; a navigation fallback for `/forecast/*` comes with the first multi-page milestone (4.1) |
| Packages | Python: fastapi 0.165.0, uvicorn 0.55.0, pydantic 2.14.4, pyodbc 5.5.0, python-dotenv 1.2.4; tests httpx 0.29.0, pytest 9.2.0, ruff 0.17.6. npm (exact versions, `package-lock.json` committed): react and react-dom 19.3.1, vite 8.4.1, @vitejs/plugin-react 6.3.1, typescript **6.0.3** (7.0.2 is out, but typescript-eslint 8.74.0 supports only versions below 6.1), eslint 10.16.0, @eslint/js 10.0.1, typescript-eslint 8.74.0, vitest 5.1.2, @types/react 19.3.3, @types/react-dom 19.3.0 |

**Max replicas = 1 (owner decision in 4.0; confirmed in 4.1a, section 14).** The API is a public endpoint. One replica halves the worst case of a flood.

**Smoke test (`apps/forecast-studio/tests/smoke/smoke.py`, standard library only, limited to 5 minutes).** API: `/health` 200 (a cold start is allowed for), `/bootstrap` with a valid as-of month (month-end date) and revenue above zero, a foreign origin gets no CORS header, the site's origin is allowed (request and preflight). Site: `/forecast/` serves the app root and its assets under `/forecast/assets/`, the security headers are present, the bundle contains the address of this API, `/` still shows the landing page. `deploy-forecast.yml` runs the API checks, `deploy-site.yml` all of them (FS-00). The same script ran locally against a local API and a local copy of the site (everything passed except the security headers, which only the Static Web App sends).

**Cost of 4.0: about EUR 0 to 0.05 a month more** (total stays about EUR 4.5). The Container App is on the Consumption plan with min 0 replicas: nothing is billed while nobody uses it, and normal use stays inside the monthly free grant (180,000 vCPU-seconds, 360,000 GiB-seconds, 2 million requests); the Static Web App, GHCR and the identity are free; logs go to the existing workspace (daily cap 0.2 GB). Replicas scale to zero 5 minutes after the last request (default cool-down). Check the replica count (`az containerapp replica list`) if the budget alert ever fires.

**Deploy order (done in 4.0, and the pattern for the next two API apps).** (1) A `[deploy]` commit on the branch built the image and pushed it to GHCR (private); the Azure steps failed on purpose because the temporary credential did not exist yet. (2) The owner reviewed the file list and made the package public. (3) The owner ran the Bicep deploy (`infra/README.md`) with `FPA_FORECAST_IMAGE` = that tag: 3 creates (the app, a role assignment, the temporary credential). (4) A second `[deploy]` commit moved the app to a new image, built and uploaded the site and ran the smoke test: green.

**`what-if` after the deploy (2026-12-03): no create, no delete, 14 "Modify" entries, all known noise:** the Container App and both jobs (values written as deploy-time references to the same value: the identity's client ID and the Static Web App origin; service defaults such as traffic, cool-down, polling interval), `cae-fpa` (workspace ID reference, mTLS defaults), four role assignments (`principalId` as a deploy-time reference), the custom role `fpa-app-deployer` (what-if shows its old description as "before"; the live role was read back and holds all 5 new actions and the new description), the action group (the e-mail address is a secure parameter, what-if cannot compare it), Application Insights defaults, the storage blob service and container defaults, and the Static Web App's repository properties.

**Review of the new app (the CLD-07 check for `ca-forecast-api`):** identity type UserAssigned = `id-forecast` only; no secrets, no registries; the three environment variables are `FINANCEHUB_CONN` (no UID, no PWD: `...Authentication=ManagedIdentityToken;Encrypt=yes...`), `AZURE_CLIENT_ID` and `CORS_ORIGINS`; ingress external, HTTPS only (`allowInsecure` false); `grant_app_identities.py --check`: `id-forecast` is an EXTERNAL_USER in `role_forecast` and nothing else.

**Cold start.** The smoke test of the site run saw `/health` answer 30 s after the script started (the app had been idle). A warm request takes about 0.3 to 0.6 s. A proper cold-start measurement against the spec's 20 s target is left to 4.1 (it needs the app idle for more than 5 minutes first).

**Temporary branch credential (owner decision, 4.0), removed.** `gh-phase4-4-0-skeleton` on `id-gh-deploy` let the milestone branch log in to Azure so that CI could be proven before the merge. After PR 15 was merged it was **deleted with the owner's `az` login** (list before: `gh-main`, `gh-phase4-4-0-skeleton`; after: `gh-main`), `phase4/4.0-skeleton` left `deployBranches` in `infra/main.bicepparam`, and the branch trigger and the `[deploy]` conditions left `deploy-forecast.yml` and `deploy-site.yml` (closeout PR). `what-if` against the live state: no create, no delete, 13 "Modify" entries, all the noise described above. **First runs on `main` after the merge (PR 15, 2026-12-03): green with the permanent `gh-main` login:** `Deploy Forecast Studio API` (image built and inspected, pushed to GHCR, `ca-forecast-api` moved to the new tag, revision ready, smoke test 4 of 4), `Deploy site` (smoke test FS-00 9 of 9), `Deploy jobs` and `CI`. A later milestone that needs a branch credential may add its branch to `deployBranches` again and remove it after the merge (command in section 12).

**Not indexed (owner request before the merge).** `apps/landing/robots.txt` (`Disallow: /`), `<meta name="robots" content="noindex">` on `/` and `/forecast/`, and `X-Robots-Tag: noindex` as a global header in `staticwebapp.config.json`; the smoke test checks all four. Phase 8 checklist item: remove them at launch (section 9). Note: with `Disallow: /` a well-behaved crawler does not even fetch the pages, so it never reads the noindex tags; the tags and the header are the second layer for a crawler that finds the URL through a link.

**Things learned:** (1) a Static Web App takes one upload for the whole site: two workflows that upload different folders overwrite each other; (2) a workflow whose paths do not match the changed files does not start: a docs-only `[deploy]` commit deploys nothing; (3) `typescript-eslint` limits the TypeScript version; (4) environment variables set in one PowerShell call are gone in the next; set them again in every call that needs them; (5) a revision of a min-0 app becomes "ready" within about 30 s of the update.

## 14. As built (milestone 4.1a, Forecast Studio engine and sessions, 2026-12-03)

**What exists.** The Python engine (`apps/forecast-studio/api/engine/`, 6 files, pure code: no database, no clock, no network), the data layer that turns the database into engine inputs (`api/app/history.py`, `defaults.py`, `context.py`), sessions with a Turnstile check, per-session rate limits and `POST /api/forecast/calculate`. No web changes (the shell comes in 4.1b).

| Part | As built |
|---|---|
| Routes | `GET /health`, `GET /bootstrap` (open, 60 a minute per address, kept in memory per replica), `POST /session` (Turnstile token in, session token out), `GET /drivers/default` and `POST /calculate` (both need `Authorization: Bearer <session token>`). Errors are always `{code, message, errorId}`; `429` carries `Retry-After` and "try again in N minutes" |
| Engine | Port of the mockup's engine with the additions of FORECAST_STUDIO.md section 4 (open pipeline deals before the cycle, deals on top of every method, clamps and flags). Version `1.0.0` (returned by `/health` and `/calculate`). Drivers, history and settings are plain data classes; `calculate_all` returns base, upside, downside and any custom scenarios |
| Timeline | Read from `demo.SyntheticDataNotice.ActualsThrough`: the 12 forecast months follow it, the 12 actual months before it are the basis of the default drivers. No month or year is written in the code (a test scans the source) |
| Sessions | A session is a random uuid4 stored in `app.Session`, sent back as the bearer token. Only a daily-salted HMAC of the caller's address is kept (never the address), plus created/last-seen times; the nightly cleanup removes the hash before it is 48 hours old (4.7). The client address is the **last** entry of `X-Forwarded-For` (the one Azure's proxy adds; earlier entries can be forged). A session lasts as long as the settings say; the nightly cleanup job removes old ones |
| Turnstile | Checked once per session start, **fail-closed** (a Cloudflare outage or a wrong secret means no new sessions, never a bypass). The secret is the environment variable `TURNSTILE_SECRET`, which the Container App takes from the Key Vault secret `turnstile-secret` through its own identity `id-forecast` (role "Key Vault Secrets User" on that one secret only). The site key is public |
| Rate limits (owner-approved) | Session start 5 per hour per address; `/calculate` 120 a minute per session; open routes 60 a minute per address. The first two are fixed windows in `app.RateLimit` (shared by all replicas); the third is in memory. `nightly_cleanup.py` deletes windows older than one day, which also removes the hashes in their keys (new in 4.1a, tested in `database/tests/test_nightly_cleanup.py`) |
| Limits on size | A request body above 512 KB gets 413 (411 if the length is missing) |
| Logging | One JSON line per request (path, status, milliseconds, calculation milliseconds, first 8 characters of the session id, error id) to the console, which the Container Apps environment sends to Log Analytics. **No Application Insights SDK (owner decision, 4.1a):** the logs answer every question the portfolio needs and the SDK would add a dependency and cost. **The web server's own access log is off (`--no-access-log`, 4.7):** it wrote the visitor's address on every request; lines written before that expire with the 30-day log retention |
| Container App | Unchanged size (0.5 vCPU, 1 GiB, **min 0 / max 1**), **scale rule 20 concurrent requests** (was 30), new secret reference `turnstile-secret`, new variable `TURNSTILE_SECRET`, new role assignment on the one Key Vault secret |
| Image | `fpa-forecast-api`: **22 project files** by explicit `COPY` list (`requirements.txt`, 14 files in `app/`, 6 in `engine/`, `database/tools/azure_auth.py`) and a deny-by-default ignore file. The inspection pattern in `deploy-forecast.yml` allows exactly `app/*.py` and `engine/*.py` besides the two fixed files |
| Packages | No new package (standard library only for the Turnstile call) |

**Live measurements (2026-12-03, `ca-forecast-api` revision 0000005, max 1, scale rule 20, Turnstile test secret).**

| Measurement | Result | Target (section 9) |
|---|---|---|
| `/calculate`, the API's own time (`Server-Timing`, 20 calls, in CI) | p50 16 ms, p95 19 ms | p95 under 300 ms: **met** |
| `/calculate`, round trip from the owner's PC (20 calls) | p50 147 ms, p95 247 ms | under 300 ms: met |
| `/calculate`, round trip from a GitHub runner (new TLS connection per call, far from Sweden Central) | p50 653 ms, p95 670 ms | the network, not the API: reported, not judged |
| Cold start: `/health` after the app had scaled to 0 replicas (`az containerapp replica list` = 0) | **32.5 s** (then 0.15 s warm) | under 20 s: **missed** |
| First `/bootstrap` after the start (managed-identity sign-in to Azure SQL) | 3.2 s (then 0.13 s) | n/a |

**Cold start breakdown (measured 2026-12-06 from the platform's own event timestamps; owner decision: no always-on replica for now).** A second cold start (app at 0 replicas) answered `/health` after **25.8 s** (the first measurement, 32.5 s, was slower; the spread between cold starts is large, so judge by the steps, not by one number):

| Step (UTC clock of that run) | Time | What it is |
|---|---|---|
| 16:08:19.8 request arrives, 16:08:20 scale-up triggered and a node assigned | 0.2 s | The ingress holds the request; KEDA starts the replica at once |
| to 16:08:22.1 "Pulling image" | 2.1 s | The platform prepares the replica |
| to 16:08:26.3 "Successfully pulled image" | 4.2 s | Image pull from GHCR (56.6 MB, the platform says 4.00 s). The image is small; this is not where the time goes |
| to 16:08:36.4 "Created container" | **10.1 s** | Platform work between the pull and the container: not under our control (it was there in 4.0, before any Key Vault secret) |
| to 16:08:39.4 first probe answered | 3.1 s | Python and uvicorn start, the app's imports (1.2 s on this PC; the container has 0.5 vCPU) |
| to 16:08:45.6 the held request is answered | **6.1 s** | The app was already answering the probe at 16:08:39.4; the ingress routed the request 6 s later (the readiness probe runs every 10 s, and the platform needs time to add the replica to the route) |
| first `/bootstrap` afterwards | 0.9 s (1.1 s seen by the client) | Managed-identity sign-in and the first connection to Azure SQL |

So the 26 s is about 16 s of platform time we do not control (scheduling, pull, container creation), about 3 s of our start, and about 6 s of waiting for the route. **Free reductions, with an honest guess of the gain** (none is built yet; they are proposals for the owner's OK):
1. **Probes (Bicep, needs the owner's deploy): readiness every 2 s with a startup probe instead of every 10 s.** Possible gain up to 6 s; uncertain, because part of that wait may be the platform's route update. It is an experiment: change, measure two cold starts, keep it only if it helps.
2. **Warm-up at start (code, free): connect to Azure SQL and load the data context in a background thread when the app starts**, so the first `/bootstrap`, `/session` and `/calculate` do not pay for the sign-in and the first query. Gain 1 to 3 s on the first calls (the first `/calculate` also loads the history from the database); no effect on `/health`.
3. **Lazy imports and precompiled files (code, free):** import the engine and the Turnstile/session code on first use and compile the app files at build time (the image sets `PYTHONDONTWRITEBYTECODE`, so every start compiles them again). Gain about 0.5 to 1 s. Small; only worth it together with 2.
4. **Smaller image: not worth it.** The pull is 4 s for 56.6 MB; the ODBC driver is most of it and is needed.
5. **Pre-warm from the landing page (4.1b, already decided)** hides most of the wait when a visitor stays on the landing page for a few seconds, and the cold-start states in the app shell cover the rest.

Realistic result of 1 to 3 together: about 17 to 21 s instead of 26 s, so the 20 s target is borderline without an always-on replica. The 10 s platform gap is the part only `minReplicas` 1 removes.

**Switching `minReplicas` to 1 temporarily (for the weeks the owner actively sends the CV).** One replica always on means no cold start at all (the first request is answered in 0.15 s). It changes only the scaling setting; nothing else. Owner, PowerShell, after `az login`:
```powershell
# Switch ON (always one replica; a revision is not recreated, the replica starts within about a minute)
az containerapp update --name ca-forecast-api --resource-group rg-fpa-portfolio --min-replicas 1
az containerapp replica list --name ca-forecast-api --resource-group rg-fpa-portfolio --query "length(@)" -o tsv   # expect 1, also when nobody uses the site

# Switch OFF again (back to 0; the replica goes away after the cool-down of 5 minutes)
az containerapp update --name ca-forecast-api --resource-group rg-fpa-portfolio --min-replicas 0
```
`infra/main.bicepparam` and `hosting.bicep` keep `minReplicas: 0`, so the next Bicep deploy sets it back to 0 by itself (a CI deploy of a new image does not change it). **Expected cost (an estimate: the per-second rates did not load on Microsoft's page when I looked, so check the Azure pricing calculator for Sweden Central before relying on it):** the replica is billed at the lower "idle" rate when nobody uses it. With 0.5 vCPU and 1 GiB for a whole month that is about EUR 9 to 10 a month before the free grant, **about EUR 0.30 a day, so about EUR 2 a week**, minus whatever the free grant still covers (180,000 vCPU-seconds and 360,000 GiB-seconds a month, which also covers idle time: that is roughly the first 4 days of an always-on replica, so in a month that has not used the grant otherwise, a one-week campaign costs about EUR 1). The budget alert (EUR 25 a month) stays far away. After the switch check the cost after a week in Cost Management (filter: resource `ca-forecast-api`). **Remember to switch it OFF** when the campaign ends: the replica count (`az containerapp replica list`) is the first thing to check if the budget alert ever fires.

**Replica decision: max replicas stays 1.** The warm `/calculate` takes about 19 ms of the API's own time, so one replica serves far more than a visitor session needs, and the scale rule (20 concurrent requests) is a safety net. A second replica would not shorten the cold start (min is 0) and would double the worst case of a flood. **The cold start is the open point:** 32.5 s misses the 20 s target (4.0 saw about 30 s). Options, cheapest first: (1) pre-warm from the landing page (planned for 4.1b: the landing page calls `/health` when it loads, so the app is awake by the time a visitor opens the forecast), plus the cold-start states in the app shell; (2) keep one replica always on (`minReplicas` 1; the owner decides, it costs an estimated EUR 8 to 10 a month, check with `az` before choosing); (3) find the part of the 32 s that is the image pull and trim it. Option 1 is built in 4.1b; the measurement is repeated there.

**Smoke test, extended.** `smoke.py` now also checks that `/calculate` without a session or with a made-up token is refused (401), that `/session` without a Turnstile token is refused (422) and, with `--turnstile test`, that Cloudflare's dummy token opens a session, `/drivers/default` answers and 20 calls to `/calculate` return three scenarios with p95 under the target. With `--turnstile real` (after the owner puts the real secret in) the dummy token must be refused (403). `deploy-forecast.yml` passes `--turnstile` from the repository variable `TURNSTILE_SMOKE` (default `test`; the owner sets it to `real` when the real secret is in place). Without the flag the Turnstile steps are skipped, because a session start counts against 5 an hour per address. Run locally against a local API: all passed (p50 31 ms, p95 41 ms round trip).

**Deploy order (4.1a).** (1) The owner puts Cloudflare's **test** secret into Key Vault as `turnstile-secret` (the Bicep deploy fails if the secret does not exist). (2) A `[deploy]` commit on the branch builds and inspects the image and pushes it to GHCR; the package is already public, so the file list is shown to the owner **before** that push. (3) The owner runs the Bicep deploy (`infra/README.md`, what-if first): scale rule, secret reference, role assignment and the temporary branch credential. (4) A second `[deploy]` commit moves the app to the new image and runs the smoke test. (5) After the merge the credential is deleted and the branch leaves `deployBranches` (closeout PR). (6) **Before 4.1b** the owner replaces the test secret by the real Cloudflare secret (new secret version, then a new Container App revision) and allows the Static Web App host and `localhost` for the widget in Cloudflare.

**Temporary branch credential (owner decision, as in 4.0).** `gh-phase4-4-1a-engine` on `id-gh-deploy`, created by the Bicep deploy because the branch is in `deployBranches`; the `[deploy]` guard in `deploy-forecast.yml` keeps ordinary pushes from deploying. Delete after the merge with the command in section 12 (`--name gh-phase4-4-1a-engine`).

**A wrong role ID was caught by the deploy, not before it.** The Bicep had a made-up ID for "Key Vault Secrets User" (`4633458b-17de-406b-...`); the first create failed, the reviewer corrected it to the real `4633458b-17de-408a-b874-0445c86b69e6` (checked with `az role definition list`) and the redeploy succeeded (revision `0000004`, `TURNSTILE_SECRET` set, scale rule 20, max 1). **New rule:** every built-in role ID in Bicep is verified against Azure before a what-if or deploy with `python infra/tools/check_role_ids.py` (stdlib only; it needs `az login`; it fails on an unknown ID or on an ID whose role name differs from its variable name; `az role definition list` answers an unknown ID with an empty list and exit code 0, so the script checks for the empty list). It found all 4 IDs in `infra/*.bicep` correct after the fix and fails on the old wrong one.

**Temporary branch credential (4.1a), removed.** `gh-phase4-4-1a-engine` on `id-gh-deploy` was **deleted with the owner's `az` login after PR 17 was merged (2026-12-06)** (list before: `gh-main`, `gh-phase4-4-1a-engine`; after: `gh-main`). `phase4/4.1a-engine` left `deployBranches` in `infra/main.bicepparam`, and the branch trigger and the `[deploy]` conditions left `deploy-forecast.yml` (closeout PR); the smoke path trigger, the `--turnstile` variable and the 22-file pattern stay. **`what-if` against the live state after the removal (2026-12-06): no create, no delete, 14 "Modify" entries (the known noise of section 13), 19 unchanged.** **First runs on `main` after the merge (PR 17): `CI`, `Deploy jobs`, `Deploy site` and `Deploy Forecast Studio API` all green** (with the permanent `gh-main` login).

**Decisions for the start of 4.1b (owner, 2026-12-06).** Build the cold-start reductions 2 and 3 above (warm-up at start, lazy imports and precompiled files). Include reduction 1 (readiness probe every 2 s plus a startup probe) in the first 4.1b Bicep deploy **as an experiment: keep it only if two measured cold starts improve, otherwise revert it.** The landing-page pre-warm and the cold-start states of the shell are part of 4.1b. No always-on replica for now (switch described above for CV periods).

**Things learned:** (1) on Windows `localhost` first tries IPv6 and waits about 1 second before IPv4, which looked like a slow API (p95 2 s) in a local smoke run; the server log showed 20 ms, so use `127.0.0.1` for local timing; (2) the first golden-test run proved its worth only after mutating one input of the engine and seeing the test fail (a fixture full of zeros would pass anything).


## 15. As built (milestone 4.1b, Forecast Studio shell, Home, P&L, export, 2026-12-06)

**What went live.** API image `9e75362…` (revision `0000010`) and the site, from the branch `phase4/4.1b-shell` (PR 19, not merged at the time of writing). The first `[deploy]` run of the API workflow failed once at the push to GHCR with "unknown blob" (a registry hiccup; nothing in our files); the re-run of the failed job passed. Smoke after the deploy: API 7 of 7 (health, bootstrap, CORS twice, no `/calculate` without a session, no `/session` without Turnstile, the real Turnstile secret refuses the dummy token), site 14 of 14 (app root, security headers, **the Content-Security-Policy has every directive and this API's address**, **deep link `/forecast/pl` serves the app**, bundle points at this API, landing page, **the landing page's pre-warm script calls this API**, `robots.txt`). With `TURNSTILE_SMOKE=real` the smoke test skips the checks that need a session (draft save and read-back, `/context`, `/pl`, Excel export); they run with `--turnstile test` and were proven on the live site by a real browser instead (below). Each smoke run with a session leaves one Draft row (the app has no DELETE right).

**Image file list (shown to and approved by the owner before the first push).** 21 app files (`__init__, attention, bootstrap, calc_api, context, context_api, db, defaults, drafts, errors, export, history, main, pl_api, plview, ratelimit, schemas, series, sessions, settings, turnstile`), 6 engine files (`__init__, calculate, core, drivers, kpis, state`), `database/tools/azure_auth.py`, the compiled `.pyc` of those, and `requirements.txt` (now with `openpyxl==3.1.5`). The inspection pattern in `deploy-forecast.yml` allows exactly these shapes and fails the build on anything else.

**Temporary branch credential.** `gh-phase4-4-1b-shell` on `id-gh-deploy`, created by the owner's Bicep deploy (the reviewer ran role-ID check: PASS for 4 roles; what-if: 1 create and the probes only, no delete; create: Succeeded). **Delete after the merge** (closeout PR): `az identity federated-credential delete --identity-name id-gh-deploy --resource-group rg-fpa-portfolio --name gh-phase4-4-1b-shell --yes`, take the branch out of `deployBranches` in `infra/main.bicepparam`, and remove the branch trigger and the `[deploy]` conditions from `deploy-forecast.yml` and `deploy-site.yml`.

**Cold-start probe experiment: result and decision (REVERTED).** Rule agreed with the owner: keep the faster probes (startup probe every second, readiness every 2 s) only if two measured cold starts improve on the 25.8 to 32.5 s seen before.

| Measurement (app at 0 replicas, first request until `/health` answers 200) | Time |
|---|---|
| Before (4.1a, two cold starts, no probe change, no warm-up) | 32.5 s and 25.8 s |
| With the probes live, run 1 (my script; replicas 0 at 18:57; the response header `server-timing: app;dur=1.8` shows the app's own time) | **31.2 s** |
| With the probes live, the site smoke test in CI after the deploy (it woke the sleeping API) | **32 s** |

No improvement: both values are inside the earlier spread. The owner stopped the measurement after run 1 (a second run cannot change the outcome) and decided to revert. **`infra/hosting.bicep` on this branch is back to the readiness probe `initialDelaySeconds: 3` / `periodSeconds: 10` and no startup probe (identical to `main`).** The revert goes live with the closeout deploy after the merge, together with deleting the credential; until then revision `0000010` still has the faster probes. Honest reading: those 31 s also include the warm-up and the precompiled files built in this milestone, and still did not shorten the wait, which supports the earlier finding that about 16 s are platform time and the rest is the route being added, neither of which the probes changed. **The cold start stays above the 20 s target.** What reduces it for a visitor: the landing-page pre-warm and the cold-start states of the shell (both live), and for the weeks the CV is sent out the `minReplicas` switch of section 14.

**Content-Security-Policy.** Sent by Static Web Apps (`apps/landing/staticwebapp.config.json`; the workflow replaces `__API_ORIGIN__` with the API host and a grep fails the deploy if the placeholder is left): `default-src 'self'; script-src 'self' https://challenges.cloudflare.com; frame-src https://challenges.cloudflare.com; connect-src 'self' <forecast API host>; img-src 'self' data:; font-src 'self'; style-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'`. **Proof on the deployed site (2026-12-06, Chrome with the real Turnstile, a listener for `securitypolicyviolation` installed before the page loaded):** Home (chart drawn, chip clicked), P&L (opened from the app, cell detail opened), the Excel export (`forecast-studio-pl.xlsx`, 21,126 bytes) and the Turnstile widget (the session started with the real secret): **0 violations, 0 failed requests, no console message.** Control: an inline script added on purpose was blocked and reported (`script-src-elem inline`), so the check would have shown a violation. Turnstile needed no `style-src` or other allowance. Headless Chrome does not pass the real Turnstile check (it stays on "Checking that you are a person"), so the proof used a visible Chrome window.

**Navigation fallback.** `/forecast/*` addresses that are not files are rewritten to `/forecast/index.html`; assets and static extensions are excluded. Limit: an unknown address outside `/forecast/` is also answered with the app, because the fallback rule cannot exclude it (the landing page at `/` is unaffected).

**Pre-warm and warm-up.** The landing page loads `/prewarm.js`, which calls `/health` once (the address is written in by the workflow). The API reads the data context in a background thread at start (`WARMUP=0` switches it off for tests; about 0.25 s locally), and the app files are compiled at build time (`compileall`), so the first calls do not pay for them.

**Live proof of the Needs-attention rules (FS-10 step 1).** On the deployed site: a Base draft shows the red Downside covenant breach at the Sep 27 test (EBITDA last 12 months EUR 3.03M against EUR 3.35M); with North America churn raised by 50% and two adjustments on 6040 in Feb 27 and Mar 27 the page also shows the amber unusual-driver item and two overlap items, saved through `PUT /drafts/current` and shown again after a reload. Screenshots: `docs/mockups/compare-4.1b/live_home.png`, `live_pl.png`, `live_attention.png` (and the side-by-side with the mockup).


## 16. As built (milestone 4.1b closeout, 2026-12-06)

**Removed from the repository.** `phase4/4.1b-shell` is out of `deployBranches` in `infra/main.bicepparam`, and the branch trigger and every `[deploy]` condition are out of `deploy-forecast.yml` and `deploy-site.yml` (the image job runs for pull requests and for pushes to `main`; the deploy jobs only on `main`). Nothing in `.github/` or `infra/` names the 4.1b branch any more.

**By hand, in this order (commands in `infra/README.md`, "Milestone 4.1b closeout"; the owner runs them).** (1) Merge the closeout PR and wait until `Deploy Forecast Studio API`, `Deploy site` and `Deploy jobs` are green on `main` (the API and site carry the closeout changes, the jobs image the new cleanup step, `deploy-db.yml` applies migration V016). (2) From a checkout of `main`: read the personal values and the two images from the live resources, `what-if`, then `create`. **Expected what-if: no create, no delete; `ca-forecast-api` modified (the experiment probes go back to readiness `initialDelaySeconds: 3` / `periodSeconds: 10`, no startup probe); plus the known noise of section 13.** (3) Delete the credential: `az identity federated-credential delete --identity-name id-gh-deploy --resource-group rg-fpa-portfolio --name gh-phase4-4-1b-shell --yes`, then list: only `gh-main` may remain (an incremental deployment never deletes a credential that left the template). After the create, check that the new revision is healthy and the API answers (the commands are in the README; Claude can run the check when told the create is done).

**Result of the probe revert and of the credential removal: to be filled in after the owner's run** (what-if output, revision name, health, the credential list).

**Cold-start decision stays as documented (sections 14 and 15).** No always-on replica; the landing-page pre-warm and the cold-start states of the shell are the visitor-facing measures; `minReplicas` 1 (`az containerapp update ... --min-replicas 1`, off again with `0`) only for the weeks the CV is actively sent out. The faster probes did not help and are being reverted.

**A gap in the nightly cleanup, found and fixed (migration V016).** A leftover Draft row from a live test led to the check: `jobs/nightly_cleanup.py` deleted `app.Session` rows after 30 days (and archived published visitor versions above the cap) but **never a visitor draft**. The draft row of that live test was only hours old, so it was still correct that it stayed; but after 30 days the session would have gone and the draft (`plan.ForecastVersion` plus its `plan.DriverSet`, `plan.Adjustment`, `plan.Acknowledgement` rows) would have stayed forever, because there is no foreign key from a version to its session and no job right to delete versions. Fix, with the least rights: **`plan.usp_DeleteStaleDrafts`** (DATA_CONTRACT.md section 3.3, change log) deletes only Draft versions that are not official or seed, belong to a session that is gone or was last seen more than 30 days ago, and are not the parent of another version; `role_jobs` gets `EXECUTE` on it and no table `DELETE` right, and the application still has no `DELETE` on `plan.ForecastVersion`. The nightly job calls it before it deletes sessions and reports `drafts deleted N` in its `app.JobRun` message. Tests (`database/tests/test_nightly_cleanup.py`, run as `role_jobs`): old, vanished and recent sessions, a published version of an old session, official and seed versions untouched, the parent rule, direct `DELETE` denied, `@OlderThanDays` below 1 refused; `test_permissions.py` lists the new procedure for `role_jobs` only. **What happens to the existing smoke and test drafts in Azure:** `deploy-db.yml` applies V016 on the merge and the job image is updated by `deploy-jobs.yml`; the next 01:00 UTC run removes the drafts whose session has been idle for more than 30 days, so the draft of the 6 December live tests goes about 30 days after its last use (the job's `JobRun` message shows the count; the owner or Claude can read the last `nightly_cleanup` row of `app.JobRun`). Nobody deletes by hand. Order of the two deploys on the merge: `deploy-db.yml` (the migration) and `deploy-jobs.yml` (the new job code) start together; the job runs at 01:00 UTC, so both are long finished. If the job ever ran new code on a database without V016 it would stop with "could not find stored procedure", record `Failed` in `app.JobRun` and send the alert e-mail (CLD-10): it fails loudly, never silently.

**Tests (all run locally before the PR; CI runs the no-database part).** API and web: 132 backend tests with the database, 46 web tests, lint, typecheck and build; database suite 318 tests (including the new cleanup tests and the permission matrix).

**Live check after the deploy (Claude, in a real browser with the real Turnstile; to be recorded here and in a small follow-up documentation PR):** Home legend, note and fiscal quarter table, P&L fiscal headers, the Excel export, the version pill and popover, and the browser console for Content-Security-Policy violations (none expected: the legend uses SVG attributes, not style attributes). A new set of side-by-side screenshots with the mockup is in `docs/mockups/compare-4.1b/` (`closeout_home_side_by_side.png`, `closeout_pl_side_by_side.png`, made from the local app on the same data); live screenshots follow the live check.

## 17. As built (milestone 4.2a, baseline job and data, 2026-12-07)

**What was added.** Migration **V017** (new columns on `plan.ModelRun`: batch id, input hash, history months, seasonal flag, fallback method and reason, library version; one index). The **baseline job** (`apps/forecast-studio/jobs/baseline/`): 44 series (3 revenue and 8 non-payroll accounts by region, read from the database) x 5 methods (exponential smoothing, ARIMA, Theta, same-as-last-year, ensemble), a blind 6-month backtest, a 12-month forecast with an 80% band, WAPE, MASE, bias and fallback flags, written to `plan.ModelRun` in one transaction; the newest 5 runs are kept. The API reads the latest run (a run is used only when it fits the current as-of month and window); the three statistical Needs-attention rules, the anomaly dots and the History tab of the P&L are live. The page itself (and the method choice, the gap card and Align) is 4.2b.

**Container Apps Job `job-baseline`** (Bicep, `infra/hosting.bicep`): environment `cae-fpa`, identity `id-jobs` (database role `role_jobs`: SELECT on `demo`, INSERT and DELETE on `plan.ModelRun`, `app.JobRun` rows; no new right is needed), cron `0 4 * * *` (04:00 UTC daily) and one start after every deploy of the image; 1.0 vCPU and 2 GiB, timeout 20 minutes, one retry (`replicaRetryLimit: 1`, added after the first start failed; it takes effect with the owner's next `create`). Most nights the job reads the actuals, finds the same input hash as the latest run and stops after a few seconds ("Skipped: the inputs are unchanged"); it computes only when the actuals changed (once a month) or a deploy changed the library. Alert `alert-job-baseline-failed` (same pattern as the other jobs). Output `baselineJobName`.

**Image** `ghcr.io/<owner>/fpa-baseline-job` (python 3.12 slim + ODBC driver 18, 28 pinned packages in `jobs/baseline/requirements.txt`, no numba, non-root user). Only seven files are copied into it (`deploy-baseline.yml` lists them in `.dockerignore` style and the workflow **fails if any other file is in the image**; the list is uploaded as the artifact `baseline-image-files` and printed in the run). The owner makes the GHCR package public **after** reading that list.

**Workflow `deploy-baseline.yml`:** build, inspect the files, report the size, push, then (main, or a `[deploy]` commit on the temporary branch) update the job's image, start it once and wait up to 12 minutes. CI has a new job `forecast-baseline-job` (Python 3.12: ruff, `test_baselinelib.py` with a fake fitter, `test_baseline_numbers.py` with the real library on series of known pattern and against statsmodels).

**Temporary credential.** Branch `phase4/4.2a-baseline-job` is in `deployBranches` (`infra/main.bicepparam`), with `[deploy]` guards on the branch triggers of `deploy-baseline.yml` and `deploy-forecast.yml`. Both go out again, and the owner deletes `gh-phase4-4-2a-baseline-job`, in the closeout (command in `infra/README.md`).

**Owner steps, in order** (`infra/README.md`, "Milestone 4.2a"): V017 with `migrate.py`; what-if; create; start the job; the SQL check of FS-13 (`apps/forecast-studio/tests/sql/fs13_check.sql`). **Expected what-if: the new job and its alert as creates, `ca-forecast-api` NOT in the list (the probes were reverted in 4.1b: revision 0000014/0000015, Liveness and Readiness only), no deletes, plus the known noise of section 13. If a probe of `ca-forecast-api` shows up, stop.**

**Measured (2026-12-07).**

| What | Value |
|---|---|
| Image, on disk (CI) | 670,957,798 bytes (about 640 MiB), 11 layers, user 10001, 7 files under /app, nothing forbidden elsewhere |
| Image, compressed (Azure pull) | 219,152,384 bytes, pulled in 9.1 to 9.8 s |
| Execution, scheduled to completed | 59 s (first run), 50 s (second run) |
| Container running | 32 s and 22 s |
| Computing (job's own message) | 31 s and 21 s for 44 series x 5 methods |
| Peak memory | not recorded |
| A run with nothing to compute (after the merge, `job-baseline-wm8js0p`) | 32 s scheduled to completed, container 3 s, the job itself 2 s |

**Cost, calculated from list prices, not read from a bill.** Consumption plan, about 0.000024 USD per vCPU-second and 0.000003 USD per GiB-second. Even if every night computed for the full 59 s at 1 vCPU and 2 GiB, a month is about 1,830 vCPU-seconds and 3,660 GiB-seconds, about 1% of the monthly free grant (180,000 and 360,000, shared with the API and the other jobs): **0 EUR in practice, under 0.10 EUR a month without the free grant**. The alert is a metric alert (3 time series in all, the first 10 are free) and the image is a public GHCR package (free). No change to the total of about 4.5 EUR a month against the EUR 25 budget.

**The Azure runs.** First computing run `job-baseline-c3ukrnn` (image `4148a22`): 44 series x 5 methods, no fallback; `fs13_check.sql` 15 of 15 PASS; `verify_model_run.py` 140 of 140. Second computing run `job-baseline-yym37wk` (image `249812c`, after the Theta fix, deployed by the `[deploy]` run of the branch, which proves the deploy path and the deploy identity's rights on the job): all 220 rows have the same backtest, forecast and selected method as the first; only one seasonal flag differs; 15 of 15 PASS and 140 of 140 again.

**The first start failed (`job-baseline-2hxnbj3`, 19:10 UTC).** The system log shows the replica scheduled (19:10:55) and "Job has reached the specified backoff limit" 7 seconds later, with no image-pull event, no container-created event, no console output, and no `app.JobRun` row: **the container never started, so the job's code did not run**. Azure recorded no reason, so the cause is not known. The same image and configuration succeeded at 22:35 (and a diagnostic execution with an overridden command loaded every import), which points to a one-off in the platform or the first image pull; not verified is whether the GHCR package was already public at 19:10. Because a rerun is safe (run lock, one transaction, skip when unchanged), the job now retries once; the failed-run alert still fires if both tries fail.

**Seasonal fits per method (of 44, no fallbacks):** exponential smoothing 5, ARIMA 15, Theta 1, ensemble 16 (any of its three), same as last year 44 (by definition). **Theta showed 0 in the first run because of a bug in the job**: it read the library's flag under the wrong name. Forecasts were not affected (the library applies the adjustment itself). The bug hid one series (6220 LATAM); the low count is otherwise real: Theta's own seasonality test needs at least 24 months and a clear year-on-year pattern, the history is 26 months, and the backtest (20 months of training) can never pass it. The test that now covers it ties the flag to the forecast.

**Accuracy: revenue and cost series apart** (6-month backtest, each series with its most accurate method):

| Series | Average WAPE (each series counts once) | WAPE weighted by amount |
|---|---|---|
| Revenue, 12 | 13.1% (0.3% to 39.0%) | 3.0% |
| Cost, 32 | 19.4% (0.9% to 89.9%) | 20.2% |
| Cost without marketing programmes and travel, 24 | 3.8% | 2.8% |

Total revenue (the 12 series added up, which is what the Home rules use) misses by 1.7% over the test months, 1.7% too low. By revenue account: subscription 1.1%, usage 10.0%, professional services 28.3%. **The high average comes from marketing programmes (67%) and travel and events (66%)**: by region these are lumpy (months at zero next to large months), which no method can time; their 80% bands are the honest signal. The "about 22%" in the per-method table is a plain average over all 44 series for one method; picking the best method per series gives 17.7%. Two cautions: choosing the best of five on the same 6 months flatters the selected figure, and most methods forecast too low because 20 months of training are less than two seasons. From as-of 2027-03 (30 months of history) the backtest trains on 24 months. No change to the method set.

**Known limitation on the owner's PC.** Windows Application Control refuses to load one compiled file of the statistics library (`coreforecast`), so the library cannot run on the PC; this is not bypassed. Everything that does not need the library (job logic with a fake fitter, 220-row write, rules, API, SQL check) is tested on the PC; the real library is tested in CI on Python 3.12, and the FS-13 reference numbers come from the Azure run (Python 3.12). Numbers are compared with a stated tolerance, never for equality, because the last digits can differ between Python versions.

## 18. As built (milestone 4.2a closeout, 2026-12-08)

**After the merge of PR 27 (2026-12-07 22:55 UTC):** `Deploy database`, `Deploy site`, `Deploy Forecast Studio API` and `Deploy baseline job` all succeeded on `main`; `ca-forecast-api` revision 0000016 runs the merged image with Liveness and Readiness probes only and `/api/forecast/health` answers 200; the job's run after the deploy reported "Skipped: the inputs are unchanged".

**Removed from the repository.** `phase4/4.2a-baseline-job` is out of `deployBranches` in `infra/main.bicepparam`, and the branch trigger and every `[deploy]` condition are out of `deploy-baseline.yml` and `deploy-forecast.yml` (the image job runs for pull requests and for pushes to `main`; the deploy jobs only on `main`).

**By hand, in this order (commands in `infra/README.md`, "Milestone 4.2a closeout"):** merge the closeout PR; what-if and create from `main` for the one retry of `job-baseline`; delete the credential `gh-phase4-4-2a-baseline-job`.

**Result (owner's run, 2026-12-08):** the deploys of PR 28 were green; the what-if from `main` showed only `job-baseline` `replicaRetryLimit` 0 to 1 plus the known noise, no create and no delete; the create succeeded; the API is healthy on revision 0000017 with Liveness and Readiness probes only; `gh-phase4-4-2a-baseline-job` is deleted and only `gh-main` remains. (Confirmed read-only afterwards: the credential list, the retry value 1 and the revision.)

## 19. Milestone 4.2b (Baseline page, 2026-12-08)

**No migration, no new package, no infrastructure change, nothing to run by hand.** Merging the pull request deploys the API (`Deploy Forecast Studio API`, whose image now copies `app/align.py` and `app/baseline_api.py`) and the site (`Deploy site`). The baseline job is not rebuilt. There is no temporary branch credential: the click test is on the live site after the merge.

## 20. Milestone 4.7, the official-version job

**New in Azure:** the Container Apps Job `job-official` (daily 05:00 UTC, 0.5 vCPU / 1 GiB, identity `id-jobs`, the Forecast Studio API image with the command `python -m app.official_job`) and the failed-run alert `alert-job-official-failed`. No new identity, role assignment, secret or database right, and no migration. Cost: well under EUR 1 a month (a few seconds a day).

**Order:** merge the pull request first (the new job module is inside the API image, and the roll-forward image stops publishing), then what-if and create from `main` with the image the app then runs (commands in `infra/README.md`, "Milestone 4.7"). `deploy-forecast.yml` keeps the job on the same image as the app after that; before the job exists it only prints a warning. **Create the job before 20 December**: after the merge nothing else publishes the official version of January.

**Result (owner's run, 2026-12-10):** PR 46 merged, `CI`, `Deploy jobs` and `Deploy Forecast Studio API` green; what-if showed the two creates, no delete, no image change and only the known noise; create succeeded; `job-official` runs on the new image, daily 05:00 UTC. First run succeeded: "FC Dec-26 is already published; nothing to do; rehearsal passed, nothing kept: revenue 36,630,696, EBITDA 4,482,416, closing ARR 35,714,294, closing cash 24,836,349 EUR".

## 21. Milestone 4.7, publishing from Forecast Studio

**Nothing to create in Azure.** No migration, no new resource, no new right and no new setting is needed: merging deploys the API and the web app (`deploy-forecast.yml`), and `role_forecast` already may do everything publishing needs.

**Optional settings of the Container App** (the defaults are what the app uses without them):

| Setting | Default | Meaning |
|---|---|---|
| `LIMIT_PUBLISH_PER_NETWORK_PER_DAY` | 6 | Publishes per network address per UTC day. Only a salted hash is stored; `job-cleanup` deletes it the next night |
| `LIMIT_PUBLISH_TOTAL_PER_DAY` | 30 | Publishes of all visitors per UTC day |
| `LIMIT_PUBLISH_ATTEMPTS_PER_MINUTE` | 10 | Publish requests per session per minute, refused ones included |
| `POWERBI_REPORT_URL` | the public link of section 11 | Where **Open Power BI** goes |

One visitor's limit of 3 a day is the database setting `Publish.MaxPerSessionPerDay` (`plan.Setting`).

**Hiding a version** that should not be there (from the repository root, after `az login`, with `FINANCEHUB_CONN` pointing at Azure): `python database/tools/hide_version.py` lists the visitor versions, `python database/tools/hide_version.py <number>` hides one. The number is the one at the end of its name (`· v1234`). Power BI drops it at the next refresh. It cannot be undone.

## 22. Milestone 4.8, the Claude API key

`infra/hosting.bicep`: `ca-forecast-api` gets one more Container App secret that points at the Key Vault secret `anthropic-api-key` (read with `id-forecast`), the variable `ANTHROPIC_API_KEY` that refers to it, and one role assignment, "Key Vault Secrets User" on that secret only. The app waits for the assignment (`dependsOn`). No new resource that costs money; the cost of the AI itself is capped in the database (`AiDailyBudgetUsd`) and by the $20 monthly limit of the Anthropic workspace. No job gets the key. Whoever can deploy code to the app can use the key, which is why only `main` can deploy and the spend limit exists.

**What-if (read-only, from the branch, 2026-12-11):** 1 create (the role assignment), `ca-forecast-api` gains the secret and the variable, 15 further "Modify" entries that are the known noise of section 13, no delete, no image change. **Deploy:** by the owner after the merge, `infra/README.md`, "Milestone 4.8". **Result (owner's run, 2026-12-11):** the what-if matched (1 create: the role assignment; the secret and `ANTHROPIC_API_KEY` added on `ca-forecast-api`; no delete, no image change), the create succeeded, the variable refers to the secret, the new revision is Healthy, and `/ai/status` answered `available: true`, 10 runs left, with no console errors.

## 23. Milestone 4.8, the end-to-end run on the live site and the AI log check

**End-to-end run on the live site:** not possible in practice. In the owner's run of 2026-12-11 Turnstile did not accept the
automated window, and nothing was published. Check the live site by hand before sharing the link or after a larger change
(`apps/forecast-studio/e2e/README.md`). Nothing in Azure was added or changed for it.

**AI log check (FS-51, read-only query on `log-fpa`, 2026-12-11):** 6 AI calls from the owner's click tests were logged
with feature, model, attempt, outcome, tokens, cost ($0.038 in total) and time, and nothing else. No line in any app held a
key prefix or the text typed in the click test.

## 24. Milestone 4.9a, saved drafts: the order of the two deploys
Merging the pull request starts two deploys at once: `deploy-db.yml` applies migration **V021** (the columns `SavedName` and
`SavedAtUtc`, `plan.usp_DeleteSavedDraft`, the setting `Draft.MaxSavedPerSession`) and `deploy-forecast.yml` ships the new API (and the site with `deploy-site.yml`). Either
may finish first, and nothing needs doing by hand.

- **API first (a few minutes at most):** the API checks that the column exists before it uses it (`drafts.saved_available`, looked at
  again every 30 seconds while it is missing). Until V021 is there the site works as before: no question is asked, the "Your saved
  drafts" card is hidden and saving answers "not available yet". Tested on a database built without V021
  (`tests/test_saved_drafts.py::test_the_api_works_before_v021_is_applied_and_notices_it_afterwards`).
- **Database first:** the old API ignores the new columns and the new procedure; every existing row has no name, so nothing changes.
- **Check after the deploys:** open the site, change a driver, choose Start again with… and see "Save your current draft first?".
  `Publish → History` shows the saved draft. The setting can be changed in `plan.Setting` (`Draft.MaxSavedPerSession`).
