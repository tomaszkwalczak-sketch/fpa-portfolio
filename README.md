# FP&A Portfolio

A working portfolio of a Finance Manager (FP&A), by Tomasz Walczak: four connected finance tools built on one shared
database for a fictional SaaS company. It accompanies a CV, so each claim on the CV can be opened and clicked through.

**Live: https://www.fpa-portfolio.com/**  ·  [LinkedIn](https://www.linkedin.com/in/walczak-tomasz/)

**All data is synthetic.** Northwind Cloud Software is a fictional company. No real company, client or person appears
anywhere, and visitors are anonymous.

| Tool | What it shows | Status |
|---|---|---|
| **Management report** (Power BI) | Dimensional SQL model, 600+ measures, budget vs actual, forecast versions, full-year outlook, AP drill-through | Live |
| **Forecast Studio** (React + FastAPI) | Rolling 12-month forecast: statistical baseline, drivers, adjustments, scenarios (also AI-written), cash and covenants, publishing to the report | Live |
| **AI Invoice Studio** (Claude API) | AI reads an invoice or receipt, runs checks (duplicates, missing data, Polish VAT), proposes a double-entry journal with a confidence rate per line; a person reviews, edits and posts it; ledger with details and reversals | In progress |
| **Bank reconciliation** (Excel 365) | Power Query matching of bank lines to open invoices, no macros | In progress |

![Management report (Power BI): Executive Overview](powerbi/docs/screenshots/management-report-executive-overview-en-us.png)

![Forecast Studio](docs/mockups/dark-5.1/home-dark.png)

## How it fits together

```mermaid
flowchart LR
  FS[Forecast Studio] -- publish version --> DB[(Azure SQL: FinanceHub)]
  INV[AI Invoice Studio] -- post invoice --> DB
  DB -- rpt views, refresh 8x a day --> PBI[Power BI report]
  DB -- open invoices via API --> XL[Excel reconciliation]
  FS -. reads actuals and budget .-> DB
```

Publish a forecast in Forecast Studio and it appears as a scenario in the Power BI report after the next refresh.
The database is the only thing the tools share, through a written, versioned contract
([docs/DATA_CONTRACT.md](docs/DATA_CONTRACT.md)). Power BI reads only the `rpt` views.

## AI Invoice Studio (in progress)
The design is accepted: a clickable mockup is in [`docs/mockups/ai-invoice-studio-v3.html`](docs/mockups/ai-invoice-studio-v3.html). The build is next.

**What it does**
- Upload a purchase invoice or receipt (PDF or image), or use one of five samples: a Polish vendor invoice, an EU
  reverse-charge invoice, a receipt paid by an employee, a duplicate and an invoice with missing data.
- Claude reads the header and the lines; code checks the totals, duplicates, the period and missing fields; AI checks
  the Polish VAT treatment.
- It proposes a full double-entry journal with a reason for each coding (account, department). A person reviews it,
  fills in or accepts the warnings, and posts.
- A Ledger tab shows the posting history and reversals.

**How it connects**
- Posting writes a balanced entry to the AP subledger in the same Azure SQL database (expense net, 1420 input VAT,
  2010 payables).
- Power BI (the "AP & Automation" page and the invoice drill-through) shows it after the next refresh, 8 times a day.
  Visitor uploads are masked there: the vendor shows as "Visitor upload", the invoice number as its last 4 characters,
  and descriptions are hidden.
- It never changes the P&L actuals: closed months stay reconciled, and the monthly roll-forward does not touch invoices.
- The Excel reconciliation reads the open invoices through the API.

**Data rules**
- Public and synthetic: upload AI-generated invoices only.
- Visitor invoices are kept for 30 days (the newest ~300); the 40 seed invoices stay; uploaded files are deleted after
  30 days.
- Approval limit: an invoice above EUR 50,000 net cannot be posted. The app says it needs management board sign-off.

## What is real and what is synthetic

- **Real:** the engineering. Code, tests, the database migrations, the automatic deployments to Azure, and the formulas
  and forecasting methods are working software.
- **Synthetic:** every number, company, vendor and invoice. The company "lives": a monthly job rolls the data forward.
- **Code calculates, AI explains:** every figure comes from code. AI text may only quote numbers the code computed,
  and a check verifies this before the text is shown.

## Stack

Azure SQL · Power BI (PBIP/TMDL, DAX) · Python 3.12, FastAPI, statsforecast · React, TypeScript, Vite ·
Claude API · Bicep · GitHub Actions with OIDC (no stored cloud passwords) · Azure Static Web Apps and Container Apps.
Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Current status: [docs/PROGRESS.md](docs/PROGRESS.md).

## Run the tests

```
cd database                 && pip install -r requirements.txt     && pytest -m "not db"
cd apps/forecast-studio/api && pip install -r requirements-dev.txt && pytest -q
cd apps/forecast-studio/web && npm ci && npm test
```

Tests marked `db` and the browser tests in `apps/forecast-studio/e2e` need a SQL Server; CI runs them in a throw-away
container.

**Licence:** all rights reserved. The code is visible for review only; please do not reuse it without permission.
