# FP&A Portfolio: Architecture

Status: approved 2026-11-17 · Owner: FP&A Manager (portfolio author) · All data is **synthetic**.

## 1. Purpose and audience

The portfolio gives recruiters and hiring managers proof, not claims, of five skills:

| Skill to prove | Where it is proven |
|---|---|
| Power BI and SQL | Power BI dashboard on a dimensional SQL model with 270+ measures |
| Complex dashboards and databases | One shared database with five schemas, a data contract, stored procedures and automated tests |
| Python and JavaScript automation for finance and accounting | Forecast Studio (forecast engine, statistics), AI Invoice Studio (reading, checks, coding and posting), Excel automation |
| Deploying complete solutions | Everything is live in the cloud with automatic tests and deployments; nothing is a local demo |
| Strong use of AI | Live Claude-powered features (invoice reading and coding, scenario generation, commentary), and the whole build done with AI agents |

**The recruiter's path:**
1. They click the link in the CV.
2. A 30-second video shows the concept.
3. "Check it yourself" shows four tiles.
4. They try any product without signing in.

Most recruiters will only watch the video, so the video and the tiles must work on their own, with the products as
proof behind them.

## 2. The final product

### 2.1 Overview

```mermaid
flowchart LR
  V[Visitor's browser] --> L[Landing page + video]
  L --> PBI[Power BI dashboard]
  L --> FS[Forecast Studio]
  L --> INV[AI Invoice Studio]
  L --> XL[Excel bank reconciliation]
  FS -- publish version --> DB[(Azure SQL: FinanceHub)]
  INV -- post invoice --> DB
  DB -- rpt views, refresh 8x a day --> PBI
  DB -- open invoices via API --> XL
  FS -. reads actuals and budget .-> DB
```

### 2.2 The products

| Product | What a visitor can do | Reads | Writes | Connection to the others |
|---|---|---|---|---|
| **Landing page** | Watch the video, open the 4 products, read "How it was built" (stack, architecture diagram, link to the code) | — | — | Wakes up the APIs in the background while the video plays |
| **Power BI dashboard** | Browse the existing 5 pages (Executive Overview, P&L Analysis, Revenue & SaaS, Cost & Profitability, Forecast & Scenarios) and 2 new pages: **Forecast Versions** (published forecasts vs actuals, budget and the system forecast, forecast accuracy) and **AP & Automation** (AI-processed invoices, coding accuracy, spend). Drill through from an invoice to **Invoice detail** (lines, AI coding, journal entry, posting history) | `rpt` views only | — | Shows versions published in Forecast Studio and invoices posted in the invoice app after the next scheduled refresh |
| **Forecast Studio** | Build a 12-month rolling forecast in 7 steps: **Baseline** (statistics), **Drivers** (revenue, people, costs, capex, FX), **Adjustments**, **Scenarios** (including AI-generated ones), **Cash and covenants**, **P&L review**, **Publish**. Home shows the result and what needs attention | `demo` (actuals, budget, dimensions), `plan` | `plan` (drafts, drivers, adjustments, published versions) | Publish → `plan` → `rpt` → Power BI "Forecast Versions" |
| **AI Invoice Studio** | Upload a purchase invoice or receipt (PDF or image), or drag one of five sample documents. AI extracts the header and lines; code checks the amounts, duplicates, the period and missing data; AI assesses the Polish VAT treatment. AI proposes a full double-entry journal (account, department, debit, credit) with an AI confidence rate (AICR) and a reason per line. The visitor reviews and edits everything on one screen, accepts or fills missing data, and posts. New vendors get a payables subaccount; reports show the control account only. The **Ledger** tab shows posted entries, an expandable journal per entry, a detail page and reversals. Design source: `docs/mockups/ai-invoice-studio-v3.html` | `ap`, `demo` dimensions | `ap` (invoices, lines, journal entries) | Posted invoices appear in Power BI "AP & Automation" and "Invoice detail"; open invoices feed the Excel workbook |
| **Excel bank reconciliation** | Download an Excel 365 workbook (no macros). **Refresh** pulls the current open invoices from the API and a synthetic bank statement. Power Query matches bank lines to invoices in 4 passes: exact reference → amount and date → fuzzy vendor name → manual. The result is a reconciliation summary | Platform API: open invoices, bank lines | — (results stay in Excel) | Uses invoices posted in the invoice app |

The detailed specifications are separate documents:
- `FORECAST_STUDIO.md` (available now).
- `AI_INVOICES.md`, `EXCEL_RECON.md` and `LANDING_AND_VIDEO.md`, each written and approved before its phase starts.

### 2.3 What is public
Everything is public and synthetic. A banner in each app says so and asks visitors to upload AI-generated invoices
only. What visitors create is shared with all visitors:
- Published versions appear in Power BI. Visitors can publish at most 3 a day, and the newest 20 are kept.
- Invoices are kept for 30 days, with at most about 300 in total. Seed rows are never deleted.

## 3. The synthetic company

| Item | Value (follows the existing database `FinanceAnalytics`, schema `demo`) |
|---|---|
| Company | Northwind Cloud Software (fictional), B2B SaaS, reporting currency EUR, fiscal year = calendar year |
| Size | ARR about €28M at Sep 2026; revenue about €29M over the last 12 months; about 176 employees |
| Regions | EMEA, North America, APAC, LATAM |
| Products | Core Platform, Analytics Suite, Automation Add-ons |
| Customer segments | Enterprise, Mid-Market, SMB |
| Departments | Non-Departmental, Sales, Marketing, Customer Success, Professional Services, Cloud Operations, Research & Development, General & Administrative |
| Accounts (18) | Revenue: 4010 Subscription Revenue, 4020 Usage & Overage Revenue, 4030 Professional Services Revenue. Cost of Goods Sold: 5010 Hosting & Infrastructure, 5020 Customer Success Payroll, 5030 Third-Party Licenses, 5040 Services Delivery Payroll. Sales & Marketing: 6010 Sales Payroll, 6020 Sales Commissions, 6030 Marketing Payroll, 6040 Marketing Programs, 6050 Travel & Events. Research & Development: 6110 R&D Payroll, 6120 R&D Tools & Cloud. General & Administrative: 6210 G&A Payroll, 6220 Professional Fees, 6230 Rent & Facilities, 6240 Software & Other G&A |
| Scenarios | Actual, Budget, Forecast - Base / Upside / Downside (the system forecast), plus published Forecast Studio versions |
| Timeline | Starts Oct 2024. The **as-of month** (last closed month) is a setting; a monthly job moves it forward, so the company "lives" and no month is hard-coded anywhere |

## 4. Technology stack

| Layer | Technology | Why |
|---|---|---|
| Database | SQL Server 2022 locally, **Azure SQL Database** in the cloud. Schemas `demo`, `plan`, `ap`, `app`, `rpt`. Migrations with a small Python runner. | Same engine everywhere; Power BI refreshes from it without a gateway |
| Seed data and jobs | Python 3.12: a one-off read-only export of the original data to committed seed files, a loader, and a monthly "append next month" job (history is never regenerated; seed 20261028) | Reproducible synthetic history that can roll forward |
| Reporting | Power BI Desktop (PBIP project in git, TMDL model, PBIR report), Power BI Pro, Publish to web | Industry standard; text-based project files work with git and AI |
| Backend APIs | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 Core, pyodbc with ODBC Driver 18 | Finance-friendly language; typed and validated API |
| Statistics | statsforecast (AutoETS, AutoARIMA, Theta, seasonal naive, ensemble), run in a scheduled job | Fast, well-known models with backtesting |
| AI | Anthropic Python SDK, Claude API. Default model `claude-opus-5-5`; the model is a setting, so a cheaper model can be chosen per feature. Structured JSON output, PDF and image input | Reads invoices and writes scenarios and commentary; code verifies every number |
| Frontend | React 19 + TypeScript + Vite, Tailwind CSS + shadcn/ui, TanStack Query and TanStack Table, Zustand, ECharts, React Hook Form + Zod, types generated from the API's OpenAPI schema | Modern, typed, matches the mockup |
| Excel | Excel 365, Power Query (M), no VBA | Works in any company's locked-down Excel |
| Video | Remotion (React video as code) using clips the owner records | AI can edit the whole video as code |
| Infrastructure as code | Bicep | Azure-native, readable |
| CI/CD | GitHub Actions with OIDC (no stored cloud passwords), GitHub Container Registry | Every merge to `main` is tested and deployed |
| Local development | Local SQL Server (Windows), Python virtual environments, Node 22 LTS | Docker is optional, not required |

## 5. Hosting ("cheap Azure", about €5–15 a month)

| Component | Azure service and tier | Behaviour |
|---|---|---|
| All web frontends (landing at `/`, Forecast Studio at `/forecast/`, invoices at `/invoices/`) | **Static Web Apps, Free** | Plain files on a global CDN, always on, free HTTPS and a custom domain |
| Forecast Studio API | **Container Apps** (Consumption), min replicas 0 | Sleeps when idle; wakes in about 5–15 s. Pre-warmed by the landing page |
| Invoice API, Platform API (Excel and shared endpoints) | Container Apps (Consumption), min 0 | Same as above; separate apps, so each has its own minimal database rights |
| Scheduled work: nightly baseline and cleanup, monthly roll-forward | **Container Apps Jobs** (cron) | Runs and stops; costs cents |
| Database | **Azure SQL Database, Basic** (5 DTU, 2 GB) | Always on, about €5 a month, no cold start |
| Invoice files | Blob Storage (Hot, LRS), lifecycle rule deletes after 30 days | Cents |
| Secrets | Key Vault (Standard) | Holds the Claude API key and Turnstile secret |
| Monitoring | Application Insights (free allowance), budget alert at €25 | Errors, latency, costs |
| Container images | GitHub Container Registry | Free; old images cleaned up automatically |
| Domain and DNS | Cloudflare (owner's domain) | `portfolio.<your-domain>` → Static Web Apps; API subdomains optional |
| Power BI | Power BI Pro (owner's Microsoft 365 work tenant), Publish to web | Refreshes 8 times a day: 08, 10, 12, 14, 16, 18, 20, 23 CET |

**Cold start handling:**
- The frontends load instantly and show their layout straight away, with "Starting the forecast engine…" until the API answers.
- The landing page pings all APIs as soon as it opens.
- To remove the wait completely, set min replicas = 1 for an API (about +€15–25 a month).

## 6. Security

1. **Claude API key:**
   - It exists only in Key Vault and in the API containers' memory.
   - It belongs to a **separate Anthropic workspace with a monthly spend limit**, so visitors cannot reach anything
     else in the owner's Anthropic account.
   - The browser never sees it, and logs never contain it.
2. **Abuse limits:**
   - Cloudflare Turnstile checks each new visitor session once.
   - AI calls are limited per session (for example 10 an hour) and globally (a daily cap in `app.AiUsage`).
   - Uploads are capped at 5 MB.
   - Text that visitors enter is filtered before it is shown publicly.
3. **Least privilege in the database:**
   - Each app has its own identity and database role (see `DATA_CONTRACT.md`, section 4).
   - No app can change the database structure.
   - Power BI can only read `rpt`.
4. **No personal data:**
   - Visitors are anonymous; there are no sign-ins and no e-mails.
   - IP addresses are stored only as salted hashes, for rate limiting.
5. **Retention:** visitor data is kept for 30 days, and the published versions are capped (section 2.3).
6. **Repository:** public since release (one clean snapshot of the code, with no earlier history), with secret scanning, push
   protection and `.gitignore` for `.env` files. The private repository in which it was built is kept only as an archive.

## 7. Repository structure

```
fpa-portfolio/
├─ CLAUDE.md                     working rules for AI sessions
├─ docs/
│  ├─ ARCHITECTURE.md            this file
│  ├─ DATA_CONTRACT.md           shared database agreement (binding)
│  ├─ DATA_PLATFORM.md           Phase 1–2: database and Power BI build
│  ├─ FORECAST_STUDIO.md         Phase 4: app specification
│  ├─ DEPLOYMENT.md              Phase 3+: Azure, CI/CD, release checklist
│  ├─ ACCEPTANCE.md              numbered, testable requirements
│  ├─ PROGRESS.md                handoff log between sessions
│  └─ mockups/forecast-studio-v3.html
├─ database/   migrations/ seed/ jobs/ tests/ tools/ legacy/   (+ CLAUDE.md)
├─ powerbi/    FinancialAnalysis.pbip, .SemanticModel/, .Report/, scripts/, tests/, docs/   (+ CLAUDE.md)
├─ apps/
│  ├─ forecast-studio/  api/ web/ jobs/ tests/   (+ CLAUDE.md)
│  ├─ invoices/         (Phase 5)
│  ├─ platform-api/     (Phase 6: Excel and shared endpoints)
│  └─ landing/          (Phase 7)
├─ excel/      (Phase 6)
├─ video/      (Phase 7, Remotion)
├─ infra/      Bicep templates
└─ .github/workflows/   CI and deploy pipelines
```

## 8. Phases: objectives and responsibilities

Who does what:
- **"Claude (chat)"** is the planning conversation in the Claude desktop app, which holds the design history.
- **"Build session"** is a Claude Code session opened in this repository, in VS Code or the desktop app, started
  fresh for each milestone.
- **"Owner"** is you.

| Phase | Objective | Owner | Claude (chat) | Build session | Done when |
|---|---|---|---|---|---|
| **0. Docs and repo** | One written source of truth | Approve docs; install `gh` and run `gh auth login` | Write docs; set up folders; copy the mockup and PBIP; `git init` | — | Docs approved; repository initialised |
| **1. Database (local)** | FinanceHub database with all schemas, synthetic data and `rpt` contract v1 | Paste the milestone prompts; approve plans | Test against ACCEPTANCE.md | Milestones 1.1–1.4 (DATA_PLATFORM.md) | DB-* acceptance items pass |
| **2. Power BI (local)** | The dashboard reads FinanceHub `rpt`, culture en-US, new pages, invoice drill-through | Review visuals in Power BI Desktop | Check the model and numbers with DAX | Milestones 2.1–2.4 | PBI-* items pass; contract v1 frozen |
| **3. Cloud foundation** | Prove hosting works before any app code | Azure account and budget alert; `az login`; Power BI Pro and tenant; Publish to web setting | Check the public report against Azure data | Milestones 3.1–3.3 (DEPLOYMENT.md) | CLD-* items pass: public link shows Azure data; a scheduled refresh succeeded |
| **4. Forecast Studio** | The live app, milestones 4.0 (skeleton) to 4.8 (AI) | Anthropic workspace and key into Key Vault; click-test each milestone | Test each milestone on the live URL | Milestones in FORECAST_STUDIO.md | FS-* items pass; a published version shows in Power BI |
| **5. AI invoices** | Live upload, coding, posting and ledger | Click-test | Write AI_INVOICES.md; test | Build | INV-* items pass |
| **6. Excel reconciliation** | Downloadable workbook | Test in Excel | Write EXCEL_RECON.md; test | Build | XL-* items pass |
| **7. Landing and video** | The recruiter-facing entry point | Record the clips | Write LANDING_AND_VIDEO.md; edit the video in Remotion | Landing page | Video in 16:9 and 9:16; tiles work |
| **8. Release** | Public launch | Final click-through; share the link | Run the end-to-end checklist | Fixes | DEPLOYMENT.md release checklist complete |

**Protection against "reverse work at the end":**
- Production-like settings are used from the start (environment variables, Azure-compatible SQL).
- The cloud is proven in Phase 3, before any app code.
- Every merge deploys automatically from milestone 4.0 onward.
- Smoke tests run after every deploy (DEPLOYMENT.md, section 7).

## 9. Decision log

| Date | Decision | Reason |
|---|---|---|
| 2026-11-04 | 4 products on one shared database; English UI | One coherent story; recruiters can see how products connect |
| 2026-11-04 | Live AI on the owner's own Claude API, in a separate workspace with a spend limit | Real capability, cost capped, owner's other data unreachable |
| 2026-11-13 | Excel bank reconciliation replaces the "Budget Pack" idea | Realistic, easy to show, no macros needed |
| 2026-11-13 | Invoices are upload-first, with a Ledger tab | Proves real extraction, not a canned demo |
| 2026-11-14 | Forecast Studio mockup v3 accepted (`docs/mockups/forecast-studio-v3.html`) | Covers all feedback points |
| 2026-11-17 | Monorepo with a written data contract; database first, then Power BI, then apps | Prevents the app and Power BI breaking each other |
| 2026-11-17 | Hosting "cheap Azure": scale-to-zero APIs, free Static Web Apps, Azure SQL Basic | Non-commercial portfolio; about €5–15 a month |
| 2026-11-17 | Published versions enter Power BI as extra scenarios with `ScenarioType = "Version"` | The 272 existing measures keep working unchanged |
| 2026-11-17 | The forecast engine runs on the server in Python; the browser recalculates through the API with debouncing | One engine for screen, publish and AI verification |
| 2026-11-17 | Posted AP invoices are an open-period subledger and do not change closed actuals | Closed months stay reconciled; the AP story stays separate |
| 2026-12-16 | The invoice app is "AI Invoice Studio", purchase side only (invoices and employee-paid receipts; no sales invoices) | Fits the existing `ap` schema; a receipt is a purchase whose payable goes to the employee |
| 2026-12-16 | AI Invoice Studio mockup v3 accepted (`docs/mockups/ai-invoice-studio-v3.html`): one review screen, full double-entry journal with AICR, missing data as warnings the user fills or accepts, AI check of Polish VAT, Forecast Studio colours and colour mode | Owner's review of the first mockups |
| 2026-12-20 | AI Invoice Studio approval limit: an invoice above EUR 50,000 net (converted to EUR at the invoice-date rate) cannot be posted by anyone; review shows "Invoices above EUR 50,000 require management board sign-off" and Post is disabled. Enforced in the API and in `ap.usp_PostInvoice` (not only in the browser); seed invoices are not affected. Visitor invoices are an AP subledger: they never enter P&L actuals, the monthly roll-forward does not touch them, and they are removed only by the 30-day cleanup | Owner: keeps implausible amounts out of the public AP charts, in finance language |
| 2026-12-20 | AI Invoice Studio plan approved (`docs/AI_INVOICES.md`). The five samples show a stored AI result and never call the AI; real uploads are capped at 20 invoices and USD 0.60 a day, held in `plan.Setting`. Azure changes: what-if first, the owner runs the deploy | Demo works at any time and costs nothing; spend stays small |

## 10. Open items

| Item | Needed by |
|---|---|
| Owner's domain name (placeholder `portfolio.<your-domain>`) | Phase 3 |
| Make the repository public at release? | Phase 8 |
| Per-feature AI model (default `claude-opus-5-5`; a cheaper model is the owner's choice) | Phase 4.8 |
| Name shown on published versions: an optional visitor nickname, or "Visitor" | Phase 4.7 |
