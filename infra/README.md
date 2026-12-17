# infra/: Azure foundation (milestone 3.1) and app hosting (milestone 3.3)

Bicep for the resources of `docs/DEPLOYMENT.md`, section 2, as far as milestone 3.1 goes: resource group, Azure SQL server and
`FinanceHub` (Basic), Key Vault, Log Analytics, Application Insights, and the identity GitHub Actions uses to deploy (OIDC, no secrets).
Region: **Sweden Central** (this subscription may not create Azure SQL servers in West Europe, North Europe or Germany West Central: `RegionDoesNotAllowProvisioning`; check a region first with `az rest` on `Microsoft.Sql/locations/<region>/capabilities`). Milestone 3.3 adds `hosting.bicep` (Container Apps environment and jobs, identities, Static Web App, storage, alert; see the section below). The budget `budget-fpa` was created by the owner in the portal at
**billing-account scope** and is not in Bicep on purpose.

| File | What |
|---|---|
| `main.bicep` | Subscription scope: the resource group, then `resources.bicep` inside it |
| `resources.bicep` | The 3.1 resources, the role assignments and the federated credentials |
| `hosting.bicep` | The 3.3 resources: `cae-fpa`, `job-rollforward`, `job-cleanup`, `id-forecast`, `id-invoices`, `id-platform`, `id-jobs`, `swa-fpa-portfolio`, `stfpa<suffix>`, the deploy identity's extra role, the failed-job alert |
| `main.bicepparam` | Non-personal values (suffix, repository, branches). Personal values come from environment variables (`FPA_ENTRA_ADMIN_LOGIN`, `FPA_ENTRA_ADMIN_OBJECT_ID`, `FPA_ALERT_EMAIL`). `githubSubjectRepository` is the repository as GitHub writes it in the OIDC token: `owner@ownerId/name@repoId` (find the IDs with `gh api repos/<owner>/<name> --jq '.owner.id, .id'`) |

No personal data in git: your e-mail, object ID, IP address, tenant and subscription IDs are deploy-time values (environment
variables for the Bicep, GitHub secrets for the workflows). The suffix and the resource names are not personal.

## Deploy (owner; PowerShell, after `az login`)
```powershell
# 1. Once per subscription: register the providers (an account setting)
foreach ($p in 'Microsoft.Sql','Microsoft.KeyVault','Microsoft.OperationalInsights','Microsoft.Insights','Microsoft.ManagedIdentity') { az provider register --namespace $p }

# 2. Your sign-in name and object ID come from your own login, nothing is typed or saved
$env:FPA_ENTRA_ADMIN_LOGIN = az ad signed-in-user show --query userPrincipalName -o tsv
$env:FPA_ENTRA_ADMIN_OBJECT_ID = az ad signed-in-user show --query id -o tsv

# 3. Preview (changes nothing), then deploy
az deployment sub what-if --location swedencentral --name fpa-foundation --template-file infra/main.bicep --parameters infra/main.bicepparam
az deployment sub create  --location swedencentral --name fpa-foundation --template-file infra/main.bicep --parameters infra/main.bicepparam
```
Running the deployment a second time changes nothing (`what-if` shows no changes: CLD-01). The firewall rule `allow-owner-ip` is
kept by `database/tools/allow_my_ip.ps1`, not by Bicep, so what-if ignores it.

## One-time steps after the first deploy
1. Allow your IP: `powershell -File database\tools\allow_my_ip.ps1` (run it again whenever your IP changes).
2. Compatibility level 160: `python database/tools/set_compat_level.py` with `FINANCEHUB_CONN` pointing at Azure (see `database/.env.example`).
3. Let the deploy identity into the database. As the Entra admin, connected to `FinanceHub`, run (the client ID is the output
   `deployIdentityClientId`; the SID form needs no directory permission):
   ```sql
   CREATE USER [id-gh-deploy] WITH SID = <client id as hex>, TYPE = E;
   ALTER ROLE db_owner ADD MEMBER [id-gh-deploy];
   ```
   where the hex is `SELECT CONVERT(VARCHAR(100), CAST(CAST('<client id>' AS UNIQUEIDENTIFIER) AS VARBINARY(16)), 1)`.
4. GitHub (repository settings): secrets `AZURE_CLIENT_ID` (the output above), `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`; variable
   `AZURE_SQL_SERVER_NAME` (the output `sqlServerName`).

## Branch credential of milestone 3.1 (history)
The credential `gh-phase3-3-1-foundation` (so that the milestone branch could run the read-only contract tests before the merge) was
deleted on 2026-12-02 with `az identity federated-credential delete --identity-name id-gh-deploy --resource-group rg-fpa-portfolio --name gh-phase3-3-1-foundation --yes`, and the branch left `deployBranches` in `main.bicepparam`. A later milestone that needs the same
may add its branch to `deployBranches` again and remove it after the merge.

## Milestone 3.3: app hosting (owner; PowerShell, after `az login`)
```powershell
# 1. Once per subscription: register the providers (an account setting, free)
foreach ($p in 'Microsoft.App','Microsoft.Web','Microsoft.Storage') { az provider register --namespace $p }
foreach ($p in 'Microsoft.App','Microsoft.Web','Microsoft.Storage') { az provider show --namespace $p --query registrationState -o tsv }   # all "Registered"

# 2. Personal values, from your own login and mailbox; nothing is saved to a file
$env:FPA_ENTRA_ADMIN_LOGIN = az ad signed-in-user show --query userPrincipalName -o tsv
$env:FPA_ENTRA_ADMIN_OBJECT_ID = az ad signed-in-user show --query id -o tsv
$env:FPA_ALERT_EMAIL = "<the address that should get the failed-job e-mail>"
$env:FPA_JOBS_IMAGE = "ghcr.io/tomaszkwalczak-sketch/fpa-jobs:<the commit SHA of the image built by deploy-jobs.yml>"

# 3. Preview (changes nothing), then deploy
az deployment sub what-if --location swedencentral --name fpa-hosting --template-file infra/main.bicep --parameters infra/main.bicepparam
az deployment sub create  --location swedencentral --name fpa-hosting --template-file infra/main.bicep --parameters infra/main.bicepparam
```
Deploying again later: set `FPA_JOBS_IMAGE` to the tag the jobs run now (`az containerapp job show --name job-cleanup --resource-group rg-fpa-portfolio --query properties.template.containers[0].image -o tsv`), otherwise the template moves them back to the tag in the variable. The Static Web App region is `centralus` (West Europe was refused for this subscription). The jobs' image is a **public** GHCR package, so no registry password exists.

After the deploy: `python database/tools/grant_app_identities.py` (creates the four database users, no password; `--check` only reports), then the checks in `docs/DEPLOYMENT.md` section 12.

## Branch credential of milestone 3.3 (history)
The credential `gh-phase3-3-3-hosting` (so that CI could be proven from the milestone branch before the merge) was deleted on 2026-12-03 after PR 13 was merged, and the branch left `deployBranches`. Only `gh-main` remains.

## Milestone 4.0: Forecast Studio API app `ca-forecast-api` (owner; PowerShell, after `az login`)
`hosting.bicep` now also creates `ca-forecast-api` (Container App, min 0 / max 1 replica, `id-forecast`, HTTP ingress, CORS only for the Static Web App's address), a role assignment (the deploy identity may use `id-forecast`), and more rights in the custom role `fpa-app-deployer`. During 4.0 `main.bicepparam` temporarily listed the branch `phase4/4.0-skeleton` in `deployBranches` (a temporary OIDC credential `gh-phase4-4-0-skeleton`); both are gone after the merge, see `docs/DEPLOYMENT.md` section 13.
```powershell
# Same personal values as for 3.3 (nothing is saved to a file), plus the image: a commit tag built by deploy-forecast.yml
$env:FPA_ENTRA_ADMIN_LOGIN = az ad signed-in-user show --query userPrincipalName -o tsv
$env:FPA_ENTRA_ADMIN_OBJECT_ID = az ad signed-in-user show --query id -o tsv
$env:FPA_ALERT_EMAIL = "<the address that gets the failed-job e-mail>"
$env:FPA_JOBS_IMAGE = (az containerapp job show --name job-cleanup --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv).Trim()
$env:FPA_FORECAST_IMAGE = "ghcr.io/tomaszkwalczak-sketch/fpa-forecast-api:<the commit SHA of the image built by deploy-forecast.yml>"
az deployment sub what-if --location swedencentral --name fpa-forecast --template-file infra/main.bicep --parameters infra/main.bicepparam
az deployment sub create  --location swedencentral --name fpa-forecast --template-file infra/main.bicep --parameters infra/main.bicepparam
```
Deploying again later: set `FPA_FORECAST_IMAGE` to the tag the app runs now (`az containerapp show --name ca-forecast-api --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv`), otherwise the template moves it back. The package `fpa-forecast-api` must be **public** before the first deploy, so that Azure can pull it without a password (the owner makes it public after reviewing the image's file list).

## Branch credential of milestone 4.0 (history)
The credential `gh-phase4-4-0-skeleton` (so that CI could be proven from the milestone branch before the merge) was deleted on 2026-12-03 after PR 15 was merged, and the branch left `deployBranches`. Only `gh-main` remains.

## Milestone 4.1a: sessions, Turnstile secret and the scale rule (owner; PowerShell, after `az login`)
`hosting.bicep` now also gives `ca-forecast-api` the Turnstile secret from Key Vault (secret reference `turnstile-secret`, variable `TURNSTILE_SECRET`), a role assignment ("Key Vault Secrets User", scope: that one secret), and a scale rule of 20 concurrent requests. During 4.1a `main.bicepparam` temporarily listed the branch `phase4/4.1a-engine` in `deployBranches` (credential `gh-phase4-4-1a-engine`); both were removed after the merge on 2026-12-06 (`docs/DEPLOYMENT.md` section 14).

**Step 1: the secret must exist before the deploy.** Cloudflare's published **test** secret (it accepts every token; the real secret replaces it before 4.1b):
```powershell
az keyvault secret set --vault-name kv-fpa-e6054 --name turnstile-secret --value "1x0000000000000000000000000000000AA" --query id -o tsv
```
If this says "Forbidden", your account lacks a data role on the vault: give yourself "Key Vault Secrets Officer" on `kv-fpa-e6054` (portal: the vault, Access control (IAM), Add role assignment) and wait a minute.

**Step 1b: check the built-in role IDs against Azure (before every what-if, new rule since 4.1a).** A wrong role ID only shows up halfway through a deploy:
```powershell
python infra/tools/check_role_ids.py   # every `var role... = '<guid>'` in infra/*.bicep must exist in Azure and carry the name of its variable
```

**Step 2: the deploy** (same personal values as for 4.0; `FPA_FORECAST_IMAGE` = the tag the app runs now, `az containerapp show --name ca-forecast-api --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv`, or the tag built by the first `[deploy]` commit):
```powershell
az deployment sub what-if --location swedencentral --name fpa-forecast --template-file infra/main.bicep --parameters infra/main.bicepparam
az deployment sub create  --location swedencentral --name fpa-forecast --template-file infra/main.bicep --parameters infra/main.bicepparam
```
Expected in the what-if: 2 creates (the role assignment, the temporary credential) and a modified Container App; no delete.

**Step 3, before 4.1b: the real secret.** Put the real Turnstile secret in as a **new version** (do not paste it into any chat or file), then start a new revision so the app reads it:
```powershell
az keyvault secret set --vault-name kv-fpa-e6054 --name turnstile-secret --value (Read-Host "Real Turnstile secret") --query id -o tsv
az containerapp revision copy --name ca-forecast-api --resource-group rg-fpa-portfolio --query "properties.provisioningState" -o tsv
```
Then tell the workflow the secret is real: `gh variable set TURNSTILE_SMOKE --body real` (the deploy workflow passes it to the smoke test as `--turnstile`; without the variable it uses `test`).

## Milestone 4.1b closeout: probe revert, removing the temporary credential (owner; PowerShell, after `az login`)
History: during 4.1b `main.bicepparam` listed the branch `phase4/4.1b-shell` in `deployBranches` (credential `gh-phase4-4-1b-shell`) and `hosting.bicep` carried an experiment (a startup probe every second and the readiness probe every 2 s). The experiment gave no improvement (31.2 s and 32 s against 25.8 to 32.5 s), so the probes are back to the old values in `hosting.bicep` on `main`, but **the live `ca-forecast-api` still runs with the experiment probes until the deploy below**. The branch has left `deployBranches` and both deploy workflows. An incremental deployment never deletes a resource that is no longer in the template, so the credential must be deleted by hand (step 3).

Order: (1) the closeout PR is merged and `main` has deployed the API, the site and the jobs image (the three deploy workflows are green); (2) step 1 and step 2 below from a checkout of `main`; (3) step 3.

**Step 1: the personal values and the images, all read from the live resources** (nothing is typed from memory, so the what-if cannot move anything by accident):
```powershell
git checkout main; git pull
python infra/tools/check_role_ids.py
$env:FPA_ENTRA_ADMIN_LOGIN     = az sql server ad-admin list --server sql-fpa-e6054 --resource-group rg-fpa-portfolio --query "[0].login" -o tsv
$env:FPA_ENTRA_ADMIN_OBJECT_ID = az sql server ad-admin list --server sql-fpa-e6054 --resource-group rg-fpa-portfolio --query "[0].sid" -o tsv
$env:FPA_ALERT_EMAIL           = az monitor action-group show --name ag-fpa-owner --resource-group rg-fpa-portfolio --query "emailReceivers[0].emailAddress" -o tsv
$env:FPA_FORECAST_IMAGE        = az containerapp show --name ca-forecast-api --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
$env:FPA_JOBS_IMAGE            = az containerapp job show --name job-rollforward --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
$env:FPA_ENTRA_ADMIN_LOGIN, $env:FPA_FORECAST_IMAGE, $env:FPA_JOBS_IMAGE   # none of the five may be empty; the two images must be ghcr.io/...:<40-character tag>
```

**Step 2: what-if first, then create.** Expected in the what-if: **no create, no delete**; the Container App `ca-forecast-api` modified (the probes go back: the startup probe goes away, the readiness probe returns to `initialDelaySeconds: 3` and `periodSeconds: 10`); plus the known noise of `docs/DEPLOYMENT.md` section 13 (other resources listed as "Modify" although nothing real changes). Anything else, above all a changed image, secret, SQL or alert setting, or any delete: do not run `create`.
```powershell
az deployment sub what-if --location swedencentral --name fpa-forecast --template-file infra/main.bicep --parameters infra/main.bicepparam
az deployment sub create  --location swedencentral --name fpa-forecast --template-file infra/main.bicep --parameters infra/main.bicepparam
```
After the create, check the new revision and the API (Claude can do this for you when you tell it the create has finished):
```powershell
az containerapp revision list --name ca-forecast-api --resource-group rg-fpa-portfolio --query "[].{name:name, active:properties.active, health:properties.healthState, created:properties.createdTime}" -o table
az containerapp show --name ca-forecast-api --resource-group rg-fpa-portfolio --query "properties.template.containers[0].probes[].type" -o tsv   # expect Liveness and Readiness only
```

**Step 3: delete the temporary credential and check what is left.**
```powershell
az identity federated-credential delete --identity-name id-gh-deploy --resource-group rg-fpa-portfolio --name gh-phase4-4-1b-shell --yes
az identity federated-credential list   --identity-name id-gh-deploy --resource-group rg-fpa-portfolio --query "[].name" -o tsv
```
The list must show only `gh-main`. (A credential for a later milestone is created again by adding its branch to `deployBranches`, and deleted after its merge in the same way.)

## Branch credential of milestone 4.1a (history)
The credential `gh-phase4-4-1a-engine` was deleted on 2026-12-06 after PR 17 was merged, and the branch left `deployBranches`. Only `gh-main` remains.

## Milestone 4.2a: the baseline job (owner; PowerShell, after `az login`; my other chat reviews each output)
`hosting.bicep` now also creates `job-baseline` (daily 04:00 UTC, 1 vCPU / 2 GiB, runs as `id-jobs`, its own image `ghcr.io/tomaszkwalczak-sketch/fpa-baseline-job`) and the failed-run alert `alert-job-baseline-failed`. During 4.2a `main.bicepparam` temporarily listed the branch `phase4/4.2a-baseline-job` in `deployBranches` (temporary credential `gh-phase4-4-2a-baseline-job`). Steps 1 to 5 are done (2026-12-07); what remains is the closeout below.

**Before step 1 (Claude does this, you review):** a `[deploy]` commit on the branch builds the job image and pushes it to GHCR; the Azure steps of that run stop at the login on purpose (no credential yet). The API image of the branch is built by the pull request check and is deployed by the merge to `main`, not before. The image's file list is in the workflow artifact `baseline-image-files` and in the PR description. **You look at it first, then make the package `fpa-baseline-job` public** (GitHub, your profile, Packages, `fpa-baseline-job`, Package settings, Change visibility: Public), so Azure can pull it without a password. The API image (`fpa-forecast-api`) is already public.

**The personal values and the images, all read from the live resources** (nothing typed from memory), plus the new image tag (the commit SHA of the `[deploy]` run that built `fpa-baseline-job`):
```powershell
git fetch; git checkout phase4/4.2a-baseline-job; git pull
python infra/tools/check_role_ids.py
$env:FPA_ENTRA_ADMIN_LOGIN     = az sql server ad-admin list --server sql-fpa-e6054 --resource-group rg-fpa-portfolio --query "[0].login" -o tsv
$env:FPA_ENTRA_ADMIN_OBJECT_ID = az sql server ad-admin list --server sql-fpa-e6054 --resource-group rg-fpa-portfolio --query "[0].sid" -o tsv
$env:FPA_ALERT_EMAIL           = az monitor action-group show --name ag-fpa-owner --resource-group rg-fpa-portfolio --query "emailReceivers[0].emailAddress" -o tsv
$env:FPA_FORECAST_IMAGE        = az containerapp show --name ca-forecast-api --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
$env:FPA_JOBS_IMAGE            = az containerapp job show --name job-rollforward --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
$env:FPA_BASELINE_IMAGE        = "ghcr.io/tomaszkwalczak-sketch/fpa-baseline-job:<the 40-character commit SHA>"
```
Check that none of the six is empty and that the three images are `ghcr.io/...:<40-character tag>`.

**Step 1: V017 to Azure** (adds the columns to `plan.ModelRun`; it must exist before the job writes, and before the new API reads, otherwise the API shows "not available yet"):
```powershell
powershell -File database\tools\allow_my_ip.ps1
$env:FINANCEHUB_CONN = "Driver={ODBC Driver 18 for SQL Server};Server=tcp:sql-fpa-e6054.database.windows.net,1433;Database=FinanceHub;Authentication=AzureCliToken;Encrypt=yes"
python database\tools\migrate.py --status      # expect: V001 to V016 applied, V017 pending
python database\tools\migrate.py               # applies V017 only
python database\tools\migrate.py --status      # expect: all applied
```

**Step 2: what-if.** Expected: **creates** `job-baseline`, `alert-job-baseline-failed` and the credential `gh-phase4-4-2a-baseline-job`; **no delete**; the known "Modify" noise of `docs/DEPLOYMENT.md` section 13. **No probe change on `ca-forecast-api`** (the live probes are already Liveness and Readiness only, as `main` has them): **if the what-if shows any probe change, any other change to `ca-forecast-api`, an image, secret, SQL or alert setting, or any delete, stop and do not run `create`.**
```powershell
az deployment sub what-if --location swedencentral --name fpa-baseline --template-file infra/main.bicep --parameters infra/main.bicepparam
```

**Step 3: create.**
```powershell
az deployment sub create --location swedencentral --name fpa-baseline --template-file infra/main.bicep --parameters infra/main.bicepparam
```

**Step 4: start the job once and watch it** (the first run computes everything: about 1 to 2 minutes expected; the result and the duration go into `docs/DEPLOYMENT.md` section 17):
```powershell
az containerapp job start --name job-baseline --resource-group rg-fpa-portfolio --query name -o tsv
az containerapp job execution list --name job-baseline --resource-group rg-fpa-portfolio --query "[].{name:name, status:properties.status, start:properties.startTime, end:properties.endTime}" -o table
```

**Step 5: the SQL check of FS-13** (read-only; every row must say PASS; then three information tables: how each method fitted, and the reasons for any fallback). Entra sign-in; if `sqlcmd -G` does not work for you, paste the file into the Azure portal's query editor of `FinanceHub` instead:
```powershell
sqlcmd -S sql-fpa-e6054.database.windows.net -d FinanceHub -G -i apps\forecast-studio\tests\sql\fs13_check.sql
```
Optional, same run: the independent recalculation of a few series (plain Python, no statistics library; needs `FINANCEHUB_CONN` from step 1):
```powershell
cd apps\forecast-studio\api; python ..\tools\verify_model_run.py
```

## Milestone 4.2a closeout (owner; PowerShell, after `az login`; the other chat reviews the what-if)
**The order matters:** merge the closeout PR first. Before that merge `main` still lists the 4.2a branch, so a `create` would bring a deleted credential back.

**1. Merge the closeout PR** and wait until `Deploy Forecast Studio API` and `Deploy baseline job` are green on `main` (the workflow files changed, so both images are rebuilt and deployed; the job run says "Skipped: the inputs are unchanged").

**2. One retry for the job** (added after the first start failed, `docs/DEPLOYMENT.md` section 17). From a checkout of `main`, all values read from the live resources:
```powershell
git checkout main; git pull
python infra/tools/check_role_ids.py
$env:FPA_ENTRA_ADMIN_LOGIN     = az sql server ad-admin list --server sql-fpa-e6054 --resource-group rg-fpa-portfolio --query "[0].login" -o tsv
$env:FPA_ENTRA_ADMIN_OBJECT_ID = az sql server ad-admin list --server sql-fpa-e6054 --resource-group rg-fpa-portfolio --query "[0].sid" -o tsv
$env:FPA_ALERT_EMAIL           = az monitor action-group show --name ag-fpa-owner --resource-group rg-fpa-portfolio --query "emailReceivers[0].emailAddress" -o tsv
$env:FPA_FORECAST_IMAGE        = az containerapp show --name ca-forecast-api --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
$env:FPA_JOBS_IMAGE            = az containerapp job show --name job-rollforward --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
$env:FPA_BASELINE_IMAGE        = az containerapp job show --name job-baseline --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
az deployment sub what-if --location swedencentral --name fpa-baseline-closeout --template-file infra/main.bicep --parameters infra/main.bicepparam
```
**Expected what-if:** `job-baseline` modified (`replicaRetryLimit` 0 to 1) and the known noise of `docs/DEPLOYMENT.md` section 13; **no create, no delete, no change to `ca-forecast-api`, no image change.** Anything else: stop. Otherwise:
```powershell
az deployment sub create --location swedencentral --name fpa-baseline-closeout --template-file infra/main.bicep --parameters infra/main.bicepparam
az containerapp job show --name job-baseline --resource-group rg-fpa-portfolio --query properties.configuration.replicaRetryLimit -o tsv   # expect 1
```

**3. Delete the temporary credential** (the list must then show only `gh-main`):
```powershell
az identity federated-credential delete --identity-name id-gh-deploy --resource-group rg-fpa-portfolio --name gh-phase4-4-2a-baseline-job --yes
az identity federated-credential list   --identity-name id-gh-deploy --resource-group rg-fpa-portfolio --query "[].name" -o tsv
```

## Milestone 4.7: the official-version job (owner; PowerShell, after `az login`)
**Order: merge the PR first**, wait until `Deploy Forecast Studio API` and `Deploy jobs` are green on `main`, then from a checkout of `main` (all values read from the live resources; the API image is the new one):
```powershell
git checkout main; git pull
python infra/tools/check_role_ids.py
$env:FPA_ENTRA_ADMIN_LOGIN     = az sql server ad-admin list --server sql-fpa-e6054 --resource-group rg-fpa-portfolio --query "[0].login" -o tsv
$env:FPA_ENTRA_ADMIN_OBJECT_ID = az sql server ad-admin list --server sql-fpa-e6054 --resource-group rg-fpa-portfolio --query "[0].sid" -o tsv
$env:FPA_ALERT_EMAIL           = az monitor action-group show --name ag-fpa-owner --resource-group rg-fpa-portfolio --query "emailReceivers[0].emailAddress" -o tsv
$env:FPA_FORECAST_IMAGE        = az containerapp show --name ca-forecast-api --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
$env:FPA_JOBS_IMAGE            = az containerapp job show --name job-rollforward --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
$env:FPA_BASELINE_IMAGE        = az containerapp job show --name job-baseline --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
az deployment sub what-if --location swedencentral --name fpa-hosting --template-file infra/main.bicep --parameters infra/main.bicepparam
```
**Expected what-if:** creates `job-official` and `alert-job-official-failed`; **no delete**; the known "Modify" noise of `docs/DEPLOYMENT.md` section 13; no image change. Anything else: stop. Otherwise:
```powershell
az deployment sub create --location swedencentral --name fpa-hosting --template-file infra/main.bicep --parameters infra/main.bicepparam
az containerapp job start --name job-official --resource-group rg-fpa-portfolio --query name -o tsv
az containerapp job execution list --name job-official --resource-group rg-fpa-portfolio --query "[].{name:name, status:properties.status, start:properties.startTime}" -o table
```
The run must be `Succeeded`. Its message (log of the job, and the newest `official_version` row of `app.JobRun`) must read `FC Dec-26 is already published; nothing to do; rehearsal passed, nothing kept: …`. In January check that `FC Jan-27` was published on the 1st.

## Milestone 4.8: the Claude API key (owner; PowerShell, after `az login`)
`ca-forecast-api` gets the Key Vault secret `anthropic-api-key` (step O-7) as the variable `ANTHROPIC_API_KEY`, read with its own identity `id-forecast`, which gets "Key Vault Secrets User" on that one secret. The value never appears in the template, the command line or the output.

**Order: merge the PR first** (merging changes nothing in Azure), then from a checkout of `main`:
```powershell
git checkout main; git pull
python infra/tools/check_role_ids.py
$env:FPA_ENTRA_ADMIN_LOGIN     = az sql server ad-admin list --server sql-fpa-e6054 --resource-group rg-fpa-portfolio --query "[0].login" -o tsv
$env:FPA_ENTRA_ADMIN_OBJECT_ID = az sql server ad-admin list --server sql-fpa-e6054 --resource-group rg-fpa-portfolio --query "[0].sid" -o tsv
$env:FPA_ALERT_EMAIL           = az monitor action-group show --name ag-fpa-owner --resource-group rg-fpa-portfolio --query "emailReceivers[0].emailAddress" -o tsv
$env:FPA_FORECAST_IMAGE        = az containerapp show --name ca-forecast-api --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
$env:FPA_JOBS_IMAGE            = az containerapp job show --name job-rollforward --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
$env:FPA_BASELINE_IMAGE        = az containerapp job show --name job-baseline --resource-group rg-fpa-portfolio --query "properties.template.containers[0].image" -o tsv
az deployment sub what-if --location swedencentral --name fpa-hosting --template-file infra/main.bicep --parameters infra/main.bicepparam
```
**Expected what-if** (run read-only from the branch on 2026-12-11: 1 to create, 16 to modify, 21 no change, 2 to ignore): **creates** one role assignment under `kv-fpa-e6054/secrets/anthropic-api-key`; on `ca-forecast-api` **adds** the secret `anthropic-api-key` and the variable `ANTHROPIC_API_KEY`; everything else is the known "Modify" noise of `docs/DEPLOYMENT.md` section 13; **no delete and no image change.** Anything else: stop. Otherwise:
```powershell
az deployment sub create --location swedencentral --name fpa-hosting --template-file infra/main.bicep --parameters infra/main.bicepparam
az containerapp show --name ca-forecast-api --resource-group rg-fpa-portfolio --query "properties.template.containers[0].env[].{name:name, secretRef:secretRef}" -o table
az containerapp revision list --name ca-forecast-api --resource-group rg-fpa-portfolio --query "[].{name:name, active:properties.active, health:properties.healthState}" -o table
```
`ANTHROPIC_API_KEY` must be listed with `anthropic-api-key`, and the active revision healthy. If `create` fails saying the secret cannot be read, the new access right has not spread yet: wait five minutes and run `create` again.

**Check that the app sees the key** (costs nothing, calls no AI). Open the live Forecast Studio, wait for the page to load, press F12, open **Console** and paste (Chrome may first ask you to type `allow pasting`):
```js
fetch('https://ca-forecast-api.wittymeadow-57933c12.swedencentral.azurecontainerapps.io/api/forecast/ai/status',
  { headers: { Authorization: 'Bearer ' + localStorage.getItem('fs-session') } }).then(r => r.json()).then(console.log)
```
Expected: `available: true`, `runsLeft: 10`.

**Switching the AI off in a hurry:** disable the key in the Anthropic Console (the pages go on with their template text). A new key is a new version of the same secret, then a new revision of the app (`az containerapp update --name ca-forecast-api --resource-group rg-fpa-portfolio --revision-suffix key<date>`).

## Release step 7: the repository moved, and the custom domains in CORS
The public repository is a new one (one clean snapshot), so its ID is new: `githubSubjectRepository` in `main.bicepparam` carries it (the owner ID is unchanged), and the federated credential `gh-main` of `id-gh-deploy` trusts the new repository after the next infrastructure deploy. The same deploy writes the API's `CORS_ORIGINS` as the Static Web App's default host plus `corsExtraOrigins` (`https://www.fpa-portfolio.com`, `https://fpa-portfolio.com`). Expected what-if: no create, no delete; two real changes (the `gh-main` subject, and the `CORS_ORIGINS` value of `ca-forecast-api`) plus the known noise of `docs/DEPLOYMENT.md` section 13.
