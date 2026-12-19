# Go-public checklist

This file lists, in order, what changes when the portfolio goes public, who does it, and how to check it. The owner
decides and runs anything that cannot be undone (a repository visibility change, buying a domain, entering secrets).
**Nothing from section 1.3 onwards has been started. Do not start the release until the owner says "go".**

Status of the site today: the search-engine block is removed only when the step 14 pull request is merged (after step 17); until then search engines are still blocked. The domain **fpa-portfolio.com** is bought and attached to
the Static Web App (`www` and the apex both Ready, managed certificates), but **no default custom domain is set**, so the visitor
still lands on the default Azure host until step 13. Canonical address at launch: `https://www.fpa-portfolio.com/`.

Who does what: **[Owner]** by hand (the build session gives click-by-click steps; account, secret and settings changes are
never done by the build session). **[Claude]** prepared or run by the build session, in a pull request or a command the owner
has approved (every cloud action needs the owner's OK first).

## 0. Decisions of the owner (2026-12-16)
1. **History: option (b), a new public repository from one clean snapshot of `main`.** It is the **last** release step:
   create it **private**, connect and test everything, and make it public last (sections 1.3 and 6). **This repository stays
   private, with its full history, as an archive and is never made public.**
2. **Licence: none, all rights reserved.** There is no `LICENSE` file; the README says in one line that the code is visible for
   review and may not be reused without permission (done, 2026-12-16).
3. **The earlier GitHub account name in `docs/PROGRESS.md` stays** (it is the owner's real name, and (b) does not carry the
   history, so it never reaches the new repository's commits or pull requests).
4. **Domain: `fpa-portfolio.com`, bought and live on `swa-fpa-portfolio` (2026-12-16).** DNS at the registrar (seohost): `www` is a
   CNAME to the default `azurestaticapps.net` host; the apex is an A record to the app's stable inbound IP (this registrar has no
   ALIAS); one TXT record validated the domain. **Canonical address: `https://www.fpa-portfolio.com/`.**
   **Do not set a default custom domain before go-live.** On a Static Web App it also redirects the default `azurestaticapps.net`
   host to the custom one, which breaks Forecast Studio until the API's CORS and Turnstile list the new domain (tested and reverted).
   Setting `www` as the default domain belongs to step 13.
5. **New repository: named `fpa-portfolio`.** The current repository is renamed to `fpa-portfolio-dev` first (it stays private as
   the archive).
6. **Commit identity in the new repository: the GitHub no-reply address** (as in section 1.3, step 2 of the procedure).
7. **Contact: none on the landing page** (no footer, no e-mail address, no CV link). **The README has a LinkedIn link only.**

## 0.1 What is left, in order
**Status 2026-12-20: steps 1 to 17 are done; the site is public at `https://www.fpa-portfolio.com/`. Step 12 left out the baseline job (same code, it deploys with its next change). Only step 18 is open.**

| # | Step | Who | Where it is described |
|---|---|---|---|
| 1 | The README as a front page: what it is and for whom, the live link, a screenshot per product, what is real and what is synthetic, the architecture picture, how to run the tests, one contact line (no private address, no phone number). The licence line is already in | [Claude] writes, [Owner] reads and approves | section 5 |
| 2 | ~~Decide the **domain**~~ **Done (2026-12-16):** `fpa-portfolio.com` is bought and attached to the Static Web App; no default domain is set yet (section 0, decision 4) | [Owner] | section 3 |
| 3 | ~~Decide the new repository's name and the commit identity~~ **Done (2026-12-16):** the new repository is `fpa-portfolio` (rename this one to `fpa-portfolio-dev` first), identity = the GitHub no-reply address, contact = LinkedIn link in the README only (section 0, decisions 5 to 7) | [Owner] | section 1.3 |
| 3a | **The landing page (Phase 7, stages 7.1 to 7.5), built in this repository before the freeze**, so the snapshot carries it, and all of it done before the flip to public. Stages and preview URLs: `docs/PROGRESS.md`. (Numbered 3a so the other step numbers stay as the owner knows them) | [Claude] builds, [Owner] reviews each stage | `docs/mockups/landing-v3.html` |
| 4 | Finish and merge every open pull request, then freeze `main`, and say **"go"** | [Owner] | section 1.3 |
| 5 | Export the snapshot, make the one commit, run the scan on that folder and report | [Claude] | sections 1.3 and 1.4 |
| 6 | Create the new repository **private**, then push the snapshot | [Owner] creates, [Claude] or [Owner] pushes | section 1.3 |
| 7 | Read the new repository's owner and repository IDs, change `githubSubjectRepository` in `infra/main.bicepparam` (and the domain, if bought) in a pull request, run the what-if. **The same pull request adds the domain to the API's CORS parameter** (`www.fpa-portfolio.com` and the apex, next to the default host), so one infrastructure deploy (step 8) carries the repository move and the CORS change | [Claude] | sections 1.3 and 3 |
| 8 | **Approve and run the infrastructure deploy** (the deployment identity's federated credential now trusts the new repository) | [Owner] | section 1.3 |
| 9 | Enter the 3 Actions secrets and 2 variables in the new repository | [Owner] | section 1.3 |
| 10 | Connect the 3 container packages in `ghcr.io` to the new repository (Manage Actions access) and keep them public | [Owner] | section 1.3 |
| 11 | Repository settings: branch protection, secret scanning and push protection, Dependabot alerts, Actions settings, wiki and projects off | [Owner] | section 4 |
| 12 | Full deploy from the new repository (database, API, jobs, baseline job, site) and the smoke test; the end-to-end run on the live site | [Claude] runs once the owner OKs the cloud actions | section 1.3 |
| 13 | The domain goes live: **Turnstile widget hostnames** list `www.fpa-portfolio.com` (and the default host while it is used) [Owner]; **set `www` as the default custom domain** of the Static Web App [Owner]; check the CORS smoke test with `--origin https://www.fpa-portfolio.com` and the site smoke test against the new address [Claude]. (The API CORS parameter itself was deployed in step 8.) | [Owner], [Claude] checks | section 3 |
| 14 | In the new repository, a pull request that rewrites the "private" statements in the docs, removes the search-engine block, updates the smoke test and adds the canonical links. **Prepared now, merged only after step 17** | [Claude] prepares, [Owner] merges | sections 2 and 4 |
| 15 | The last checks: the scan on exactly the content that will be public, `docs/DEPLOYMENT.md` section 9 (every box, with the spend limits and the budget alert), and a recruiter test on a second device in light and dark mode and on a phone | [Owner] | section 6 |
| 16 | **Flip the new repository to public** | [Owner] | section 6 |
| 17 | Merge the pull request of step 14 and let the site deploy; then announce | [Owner] | section 6 |
| 18 | After a week: Anthropic spend, Azure cost, Turnstile and rate-limit logs. Archive this (old) repository on GitHub so nothing is pushed to it by mistake | [Owner], [Claude] reads the logs | section 6 |

## 1. Personal data

### 1.1 Done in the working tree (milestone "personal data", PR 82, 2026-12-16)
- The local Windows path of the original project is gone from `CLAUDE.md` and `powerbi/CLAUDE.md` ("the original
  `FinancialAnalysis` project, outside this repository").
- The re-scan below found nothing else in the files at `main`.

### 1.2 Still in the git history of this repository (which stays private; nothing was rewritten)
| Where | What | Why it matters |
|---|---|---|
| The six merge commits of PR 1 to PR 6 (`2fd72ca`, `ef21ef3`, `103a955`, `3c9eb33`, `ae00066`, `fdf4b4d`; 30 Nov to 2 Dec 2026) | The owner's private e-mail address as author | Visible in `git log` to anyone who clones a public repository |
| The initial commit `5e015dd` (18 Nov 2026) | The local Windows path of the original project, in `CLAUDE.md` and `powerbi/CLAUDE.md` | Reveals the Windows user name |
| 28 commits | The identity of an earlier GitHub account (a no-reply address, nothing private), and the same account name in a few lines of `docs/PROGRESS.md` | The account name is the owner's real name. **Decided: it stays in `PROGRESS.md`**; option (b) does not carry the history |
| GitHub itself (pull requests 1 to 81) | Titles, descriptions and comments; the hidden refs `refs/pull/N/head` keep every commit of every pull request | These stay reachable by their commit ID even after a history rewrite, until GitHub support purges them |

Nothing else was found: no keys, tokens, passwords, connection strings, subscription IDs or tenant IDs (see 1.4).

### 1.3 The release procedure (option b, decided 2026-12-16)
The new repository gets one commit and none of the history, so nothing from the old commits or the pull requests (including the
hidden `refs/pull/N/head` refs) can leak, and there is nothing to purge afterwards. The cost is a new repository ID, which is why
the steps below exist. Option (a), rewriting this repository in place, was not chosen: its leak is in places a rewrite cannot
reach (hidden pull request refs, cached commits), and a mistake in it is a force-push to `main`.

Order (numbers are those of section 0.1):
1. **[Owner] Name and "go" (steps 3 and 4).** Choose the new repository's name (any; the examples use `<name>`). Finish and
   merge every open pull request. Say "go". `main` is frozen from then on: nothing else is merged to this repository.
2. **[Claude] The snapshot (step 5).** Export the tracked files only (`git archive main | tar -x -C ../fpa-portfolio-public`,
   a folder outside this repository), `git init -b main` there, set the identity to the GitHub no-reply address
   (`348963220+tomaszkwalczak-sketch@users.noreply.github.com`), `git add -A`, one commit "Initial commit". Run the scan of section 1.4
   on that folder and report; fix what it finds before anything is pushed. Also search the snapshot for the old repository's
   name and IDs (links in the docs, the workflow files, `infra/main.bicepparam`) and list every hit.
3. **[Owner] Create the repository private (step 6).** `gh repo create <name> --private --source . --push` from the snapshot
   folder (or the website: New repository, Private, no README). **Never** create it public first.
4. **[Claude] The Azure trust (step 7).** The OIDC token of a workflow names the repository with the owner and repository IDs
   (the immutable form `owner@ownerId/name@repoId`). The owner ID stays (`348963220`); the repository ID is new. Read it with
   `gh api repos/<owner>/<name> --jq .id`, change `githubSubjectRepository` in `infra/main.bicepparam` (and the name in it),
   open a pull request in the new repository and run the **what-if** (`az deployment ... what-if`): it must show only the change of the
   deployment identity's federated credential and the API's CORS value (the domain `fpa-portfolio.com`, decided; section 3).
5. **[Owner] Approve and run the infrastructure deploy (step 8).** After it, the new repository can sign in to Azure and the
   old one can no longer (as intended: the old repository is an archive and must not be able to deploy). The deployment
   identity `id-gh-deploy` and its database rights are unchanged (`database/tools/grant_deploy_identity.py` is not run again).
6. **[Owner] Secrets and variables (step 9).** Settings, Secrets and variables, Actions, in the new repository: the three
   **secrets** `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` and the two **variables** `AZURE_SQL_SERVER_NAME` and
   `TURNSTILE_SMOKE`. They are the same values as in this repository (the build session gives the click-by-click steps and the
   `az` commands that print them; the values are never pasted into a chat or a file).
7. **[Owner] Container packages (step 10).** `ghcr.io` holds `fpa-forecast-api`, `fpa-jobs` and `fpa-baseline-job`. Each package
   was created by this repository's workflows, so the new repository may not write to it until it is allowed: package page,
   Package settings, "Manage Actions access", Add Repository, role **Write**; and check that the package stays **public** (the Container Apps
   pull it without a password). The `org.opencontainers.image.source` label of the next image points to the new repository, which
   connects it.
8. **[Owner] Settings (step 11)** as listed in section 4.
9. **[Claude] A full deploy and the smoke test (step 12).** With the owner's OK for each cloud action: the workflows `deploy-db.yml`
   (read-only tests), `deploy-forecast.yml`, `deploy-jobs.yml`, `deploy-baseline.yml` and `deploy-site.yml` from `main` of the new
   repository, then the smoke test, and the end-to-end run on the live site (`docs/ACCEPTANCE.md`). Everything must pass while the repository is still private.
10. **Nothing is made public until section 6 is done.** This repository stays private for good; archive it on GitHub when
    the new one is live.

What does not change: the Azure resources, the database, Key Vault and its secrets, the Power BI workspace, the Static Web App
(its deployment token is read by the workflow with the OIDC sign-in, not stored), the Container Apps and the Anthropic key.
What the new repository does **not** have: the 313 commits and the 81 pull requests (this repository keeps them). If the owner
wants the story of how it was built visible to recruiters, a short "how this was built" section in the README is the place for it.

### 1.4 The scan (repeat it on whatever will be published)
Run from the repository root, on the files and on the history. Each should print nothing unexpected.
```
git grep -InE "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}" HEAD                     # e-mail addresses
git log --all --format='%an <%ae> | %cn <%ce>' | sort -u                                 # author and committer identities
git log --all -p | grep -aoE "[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}" | sort -u  # e-mail addresses in the whole history
git log --all -p | grep -aoE "[A-Za-z]:[\\/]+(Users|Documents)[^ ]{0,60}" | sort -u     # local paths
git log --all -p | grep -aoE "\b([0-9]{1,3}\.){3}[0-9]{1,3}\b" | sort -u                 # IP addresses
git log --all -p | grep -aoE "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}" | sort -u   # GUIDs
git log --all -p | grep -acE "sk-ant-|AKIA[0-9A-Z]{16}|BEGIN [A-Z ]*PRIVATE KEY|ghp_|github_pat_|AccountKey=|[?&]sig="   # keys
```
Result on 2026-12-16 (313 commits): the only e-mail addresses are the two GitHub no-reply addresses, the Anthropic
co-author address, one `me@example.com` in a test, and the private address in the author line of the six merge commits;
IP addresses are loopback, documentation ranges (`203.0.113.x`, `198.51.100.x`) and test values; GUIDs outside `powerbi/` are
Azure built-in role IDs and test placeholders; the only token-like strings are the Power BI "Publish to web" link and the
Cloudflare Turnstile **site** key, both public by design; no private keys, tokens or passwords.

## 2. Search engines
Today the site asks to be left alone. At launch remove all four, then update the smoke test in the same pull request (step 14 of
section 0.1: prepared in the new repository early, merged only after the repository is public):
- `apps/landing/robots.txt` (delete the file, or replace `Disallow: /` with an allow-all file and a sitemap line),
- `<meta name="robots" content="noindex">` in `apps/landing/index.html` and `apps/forecast-studio/web/index.html`,
- the `X-Robots-Tag` header in `apps/landing/staticwebapp.config.json`.

Then change `apps/forecast-studio/tests/smoke/smoke.py`: the checks that require the noindex meta tag on `/` and `/forecast/`
(lines near 277 and 347), the `X-Robots-Tag` header check (near 297) and the `robots.txt` check (near 363) should now assert the
opposite (no noindex, no `Disallow: /`). Also reword the docstring at the top of the file. After the deploy: search for
the site in a private window a few days later, and use "URL inspection" in Google Search Console.

Because the default `*.azurestaticapps.net` address keeps working next to a custom domain, add
`<link rel="canonical" href="https://www.fpa-portfolio.com/">` (and `.../forecast/` for the app) to both pages so search engines list one address.

## 3. Custom domain (`fpa-portfolio.com`)
1. **Done (2026-12-16):** the domain is bought (registrar: seohost).
2. **Done (2026-12-16):** attached to `swa-fpa-portfolio` (Free plan, up to two custom domains, free managed certificates):
   `www` (CNAME to the default host) and the apex (A record to the app's stable inbound IP, because the registrar has no ALIAS),
   with the TXT validation record. Both show Ready. **Still open: set `www` as the default domain, and not before step 13**
   (it redirects the default host and breaks Forecast Studio until CORS and Turnstile list the new domain).
3. API origin (CORS): `infra/hosting.bicep` sets `CORS_ORIGINS` to the Static Web App's default host only. Add the custom
   domains (a parameter, comma separated: `https://www.fpa-portfolio.com` and `https://fpa-portfolio.com`). **This goes into the
   same pull request and infrastructure deploy as the repository move** (steps 7 and 8); check the CORS smoke test afterwards with
   `--origin https://www.fpa-portfolio.com`.
4. Cloudflare Turnstile ([Owner], step 13): widget hostnames must list `www.fpa-portfolio.com` (and the default host as long as it
   is used); the site key does not change.
5. Content-Security-Policy: no change needed (the API host does not change). If the API also gets a custom name, update
   `__API_ORIGIN__` in the deploy workflows.
6. Run the site smoke test against the new address (`--site https://www.fpa-portfolio.com`); open the landing page and Forecast
   Studio on a phone; check the Power BI link still works from the landing page.
7. Update the docs that give the address (`docs/DEPLOYMENT.md`, section 5, the `CORS_ORIGINS` row; the README).

## 4. The repository (settings of the new repository, [Owner]; the build session gives the click-by-click steps)
- [x] **History and licence decided** (section 0). No `LICENSE` file: all rights reserved, said in one line in the README.
- [ ] Turn on secret scanning and push protection, Dependabot alerts, and branch protection for `main` (pull request and the
  CI checks required, no force-push).
- [ ] Actions settings: "Require approval for all outside collaborators" for workflows from forks; deploy workflows run only
  from `main`, and the Azure sign-in (OIDC) is bound to the new repository and branch, so a fork gets no access.
- [ ] Disable the wiki and projects; Issues off (simplest).
- [ ] Re-read every place that says the repository is private and change it, in the new repository's step-14 pull request:
  `docs/DATA_PLATFORM.md` (line 30, the `--private` command near line 44, and line 62), `docs/ARCHITECTURE.md` (the repository
  decision, near line 136), `docs/PROGRESS.md` ("Git / GitHub" bullet and the entries that mention the private repository), and the
  "fresh repository" item in `docs/DEPLOYMENT.md` section 9.
- [ ] The three container packages in `ghcr.io` are public already; each is connected to the new repository (section 1.3, step 7).

## 5. README as the public front page
The README is the first thing a recruiter reads. It needs: one sentence on who it is for and what it shows; the live link
(landing page) and a screenshot of each product; a short "what is real and what is synthetic" paragraph (all data is
synthetic, a fictional company); the architecture picture from `docs/ARCHITECTURE.md`; how the four products connect; how to
run the tests; the licence line (done: "all rights reserved", code visible for review); **contact = a LinkedIn link only** (decided 2026-12-16; the
landing page has no footer, e-mail address or CV link). It must not contain a private e-mail address or a phone number.

## 6. Last checks before the switch ([Owner], in this order)
- [ ] The secret scan (1.4) on exactly the content that will be public (the new repository, private until now): nothing unexpected.
- [ ] `docs/DEPLOYMENT.md` section 9 (the launch checklist): every box ticked, including the spend limits and the budget alert.
- [ ] A recruiter test on a second device, in light and dark mode and on a phone.
- [ ] **Flip the new repository's visibility to public** (Settings, General, Danger zone, Change visibility). This is the last step
  that is hard to take back: a public repository can be cloned at once.
- [ ] Merge the step-14 pull request (removes the search-engine block, updates the smoke test) and let the site deploy; then
  announce.
- [ ] After a week: Anthropic spend, Azure cost, Turnstile and rate-limit logs. Archive this (old) private repository on GitHub.
