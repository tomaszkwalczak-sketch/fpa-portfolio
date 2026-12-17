# FP&A Portfolio: working rules for every AI session

This repository holds a CV portfolio for a Finance FP&A Manager. It contains four products built on one shared
database, describing a **fictional, synthetic** SaaS company called Northwind Cloud Software. The owner is not a
software developer: explain decisions in plain language and keep them short.

## 1. Start of every session
1. Read `docs/PROGRESS.md`. It says what is done, what is next and which known issues exist.
2. Read **only** the documents your task needs (see the table below). Do not build things that belong to another task.
3. Before you change anything, state the milestone you are working on and show a short plan. Wait for the owner's OK.

| Task | Read |
|---|---|
| Any task (context) | `docs/ARCHITECTURE.md` (sections 1, 2 and 7 at least) |
| Database (Phase 1) | `docs/DATA_PLATFORM.md`, `docs/DATA_CONTRACT.md`, `database/CLAUDE.md` |
| Power BI (Phase 2) | `docs/DATA_PLATFORM.md`, `docs/DATA_CONTRACT.md`, `powerbi/CLAUDE.md` |
| Cloud and deployment (Phase 3, and every deploy) | `docs/DEPLOYMENT.md`, `docs/DATA_CONTRACT.md` |
| Forecast Studio (Phase 4) | `docs/FORECAST_STUDIO.md`, `docs/DATA_CONTRACT.md`, `apps/forecast-studio/CLAUDE.md`, mockup `docs/mockups/forecast-studio-v3.html` |
| Testing a milestone | `docs/ACCEPTANCE.md` |

## 2. Hard rules
1. **Never touch** the original `FinancialAnalysis` project (the original Power BI project, outside this repository) or the
   database `FinanceAnalytics`. They are the owner's backup. You may read them for reference.
2. The database changes **only** through new numbered migration files in `database/migrations/`. Never edit an
   applied migration, and never change a database by hand.
3. `docs/DATA_CONTRACT.md` is binding. Objects listed there may be **added to, never renamed or removed**. A breaking
   change needs a new versioned object, an updated contract, and the owner's approval.
4. No secrets in git: API keys, passwords, connection strings with passwords, or tokens. Settings come from environment
   variables. `.env` files are git-ignored; `.env.example` files show the names with dummy values.
5. Ask before you install software, create cloud resources (they cost money), or change account settings. Account
   creation, payments, API keys and admin portal settings are done by the owner; you give click-by-click steps.
6. All data is synthetic. Never add real company names, real people or real personal data.
7. English for code, UI, comments and docs. Talk to the owner in the language they write in.
8. Do not reproduce third-party products or brands in the UI. The design follows the accepted mockup.

## 3. Git and GitHub
- `main` is always deployable. Work on a branch per milestone: `phase1/1.2-migrations`, `phase4/4.3-drivers`.
- Commit in small, meaningful steps with clear messages. **Commit, push or open a pull request only when the owner's
  prompt says so.**
- A pull request must have passing tests. Never merge with failing checks, never force-push to `main`, and never
  skip hooks.
- Use the `gh` CLI for GitHub. Git identity: the owner's GitHub no-reply e-mail (milestone 1.1 sets it), never a
  private e-mail address.

## 4. Quality bar
- Every milestone ends with: tests passing, its acceptance items from `docs/ACCEPTANCE.md` checked, and
  `docs/PROGRESS.md` updated (what was done, how it was tested, what is next, any open issue).
- "Code calculates, AI explains": every number shown to a user is computed by code. AI text may only quote numbers
  that code has computed, and a verifier checks this before the text is shown.
- Prefer simple, boring solutions. When in doubt, choose the option that is easier to deploy and to explain in an
  interview.
- Before writing any code that calls the Claude API, load the `claude-api` skill and follow it.
- Before working on the Power BI semantic model or report, load the `powerbi-authoring` skills.

## 5. End of a session
Update `docs/PROGRESS.md`, list anything the owner must do by hand, and stop. Do not start the next milestone without
being asked.
