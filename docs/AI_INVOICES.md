# AI Invoice Studio: plan (Phase 5)

Status: **plan approved by the owner on 2026-12-20 (PR 8 decisions); no code, migration or Azure change exists yet.** Design source: `docs/mockups/ai-invoice-studio-v3.html`
(accepted 2026-12-16). Decisions already taken: `docs/ARCHITECTURE.md` section 9 (2026-12-16 and 2026-12-20 rows).
The milestones are called **I1 to I7** so they are not confused with the earlier "polish round 5.0 to 5.4".

## 1. Scope (from mockup v3)

A visitor can:
1. **Upload** a PDF or image of a purchase invoice or receipt, or click one of **five samples** (a sample never calls the AI: it shows a
   stored AI result, recorded once in I3 and labelled with its date, so it works at any time and costs nothing): team dinner receipt (paid by an
   employee), Polish vendor invoice (VAT 23%), duplicate, EU reverse-charge invoice, invoice with missing data.
2. **AI extraction:** Claude reads the header (vendor, tax id, number, dates, currency, totals) and the lines.
3. **Code checks** (no AI): lines add up to the totals, duplicate (vendor + number + amount), period is open, billed to us,
   required data missing.
4. **AI Polish VAT check:** rate, deductible or not, reverse charge. Shown as "AI assessment, not tax advice".
5. **Journal:** a full double-entry entry (expense lines, input VAT, payable) with a **reason per line** and an **AICR**
   (AI confidence rate) per line.
6. **Warnings** the visitor fills in or accepts (accepted ones are saved with the posting).
7. **Post.** A new vendor gets a payables subaccount (`2010-00nn`); reports show the control account only.
8. **Ledger:** posted entries, expandable journal, detail page, **reversal** (own entries, open period).

Out of scope: sales invoices, payment, bank matching (the Excel workbook does that), real tax advice.

## 2. Rules already decided

| Rule | How it is built |
|---|---|
| AP subledger only | Never written to `demo` P&L actuals; the monthly roll-forward ignores `ap`. |
| Posting date = today (UTC), inside the open period | Already in `ap.usp_PostInvoice` (after the as-of month). |
| Retention | Visitor invoices 30 days, newest about 300, seed rows (40) kept: `ap.usp_Cleanup` + nightly `job-cleanup` (exist). |
| Files | Private blob container `invoices` (exists); lifecycle rule deletes after 30 days (exists). |
| Abuse | Turnstile session, rate limits, daily AI spend cap, same pattern and tables as Forecast Studio (`app.Session`, `app.RateLimit`, `app.AiUsage`, `plan.Setting`). **Owner decision 2026-12-20:** real uploads only: 5 a session an hour, 15 a network a day, **20 invoices and USD 0.60 a day in total** (about USD 19 a month at most). All limits are `plan.Setting` rows (`Ap.AiDailyCap`, `Ap.AiDailyBudgetUsd`, plus the per-session and per-network ones), so they can be raised without a deploy. Samples are not counted. |
| **Approval limit** | Net above **EUR 50,000** (EUR at the invoice-date rate, from `demo.FxRate`): message "Invoices above EUR 50,000 require management board sign-off", Post disabled. Enforced in the API **and** in `ap.usp_PostInvoice` (new error, setting `Ap.ApprovalLimitEur` in `plan.Setting`). Seed invoices are exempt. |
| "Code calculates, AI explains" | Amounts, totals, EUR conversion, balance and the limit are computed by code. The AI proposes text and accounts only; a verifier rejects any AI sentence quoting a number the code did not compute (same module idea as Forecast Studio `ai_verify.py`). |

## 3. Open items and how I propose to close them

1. **Accounts 2220 and 2310.** Add both to `ap.BalanceSheetAccount` (data only, additive; the `ap` object list in the contract grows).
   `2220 Output VAT (reverse charge)`, `2310 Employee reimbursements`. In I1.
2. **Posting rules the mockup needs but `usp_PostInvoice` lacks** (today: debit expense and 1420, credit 2010). The procedure keeps
   its name and signature and learns four cases, decided by columns on the invoice, **not** by journal lines sent from the browser
   (the visitor edits expense accounts and departments; the balance-sheet side is derived by code):

   | Case | Debit | Credit |
   |---|---|---|
   | Domestic, VAT deductible | expense (net), 1420 | 2010-sub (gross) |
   | VAT not deductible (e.g. restaurant) | expense (gross) | 2010-sub or 2310-sub (gross) |
   | EU reverse charge | expense (net), 1420 | 2220 (same VAT), 2010-sub (net) |
   | Receipt paid by an employee | as above | 2310-sub instead of 2010-sub |

   Subaccounts are derived (`2010-` + vendor id, `2310-` + a number), no new table. New columns on `ap.Invoice`: document type,
   paid by, VAT treatment, accepted-missing list, duplicate reason, VAT check JSON. A visitor vendor is created by the API
   (done in I1 without an INSERT right: the procedure `ap.usp_EnsureVendor`, which can only create `IsSeed = 0` vendors; a trigger was tried and dropped because it breaks `OUTPUT INSERTED` for every caller) and **`usp_Cleanup` must also delete visitor vendors with no
   invoice left** (today it does not). Both in I1.
3. **Masking at the source.** Today only the Power BI import queries mask uploads. Proposal: **add** columns to the existing
   `rpt` views (additive): `VendorNameShown`, `InvoiceNumberShown`, `DescriptionShown`, `CodingReasonShown` on `ApVendor`,
   `ApInvoice`, `ApInvoiceLine`: "Visitor upload", last 4 characters, "(hidden)" for `Source = Upload`, real text for the rest.
   The old columns stay (renaming or removing would be a breaking change). The Platform API (open invoices) and Power BI use
   only the `*Shown` columns. The invoice app's own Ledger shows real text **only to the session that uploaded it** and the masked
   form to everyone else (as in the mockup). A duplicate message about someone else's upload is masked the same way. In I1 (views)
   and I5 (API).
4. **PBI-24 on Azure.** Re-check with one real upload after I5 (the one thing Phase 3 could not test): the model must show
   "Visitor upload", `… 7731`, "(hidden)". Done in I6, with a screenshot.
5. **`id-invoices`.** It exists with its database user. Missing: the storage role **Storage Blob Data Contributor on the
   container `invoices` only** (not the account), the Container App `ca-invoices-api`, and the deploy workflow. Click-by-click steps
   for the owner or `az` commands for approval, in I2. No key, no password.
6. **Model and cost.** Recommend `claude-sonnet-5-5` for extraction and coding (reads PDFs and images, structured output) and the
   same model for the VAT check, set per feature (`AI_MODEL_<FEATURE>`) so a cheaper one can be tried later. Two calls per invoice.
   Forecast Studio's calls cost about $0.005 each; an invoice call carries a document, so I expect **1 to 3 US cents per invoice**.
   I3 **measures** it (the one-time recording of the five samples, plus one real upload) and writes the real figure into this file. Only real uploads cost money at run time. Worst-case cost is reserved before each call.
   The Anthropic key and the spend-limited workspace already exist for Forecast Studio.

## 4. How it reaches Power BI and Excel

- **Power BI:** the model already has AP & Automation and the hidden Invoice detail page, reading `rpt.ApInvoice`, `ApInvoiceLine`,
  `ApJournalLine`, `ApVendor`, `LedgerAccount`. Changes: (a) the new accounts 2220 and 2310 appear in `rpt.LedgerAccount` (it reads
  `ap.BalanceSheetAccount`, so this is automatic); (b) the import queries switch from their own masking to the `*Shown` columns
  (one place for the rule); (c) check that a reverse-charge entry (credit 2220) and an employee payable (2310) show in Invoice detail
  and the journal visual. A Desktop session and a publish are needed, so this is milestone I6, with the owner pressing Refresh and
  Publish. Data arrives after the next refresh (8 times a day).
- **Excel reconciliation:** `rpt.OpenInvoices` already lists posted, not reversed, unmatched invoices. Receipts paid by an employee are
  not bank payments to a vendor, so the view must **exclude document type "Receipt"** (additive change to the view's filter, I1;
  mark in the contract change log). The Excel workbook itself is a later phase.
- **Contract (DATA_CONTRACT.md), every change additive, contract stays v1:** 2 rows in `ap.BalanceSheetAccount`; new columns on
  `ap.Invoice`; one `plan.Setting` rows (approval limit and the AI limits); `*Shown` columns on three `rpt` views; `usp_PostInvoice` and
  `usp_Cleanup` get new behaviour with the **same signatures**; new procedure `ap.usp_EnsureVendor` (EXECUTE for `role_invoices`). Written in the change log
  in I1. Nothing renamed or removed.

## 5. API and web app (short)

`apps/invoice-studio/` with `api` (FastAPI, same layout as Forecast Studio), `web` (the mockup turned into the real screens, same
colours and colour mode, phone layout) and `tests`. Endpoints: `POST /session`, `POST /extract` (upload or sample id), `PUT /invoice/{id}`
(edits and accepted warnings), `POST /invoice/{id}/post`, `GET /ledger`, `GET /entry/{id}`, `POST /entry/{id}/reverse`. Upload rules:
PDF, PNG, JPG, up to 5 MB, 3 pages, file type checked by content not name, text inside the file is treated as data, never as
instructions. The five sample files are synthetic and stored in the repository. Hosted at `/invoices/` on the same Static Web App.

## 6. Milestones (one small PR each; INV items are added to `docs/ACCEPTANCE.md`)

| # | Milestone | Acceptance items | Owner tests by hand |
|---|---|---|---|
| **I1** | **Database and contract.** Migration V022: accounts, invoice columns, `usp_PostInvoice` cases and limit, vendor insert and cleanup, `*Shown` columns, `OpenInvoices` filter, settings (`Ap.ApprovalLimitEur`, `Ap.AiDailyCap`, `Ap.AiDailyBudgetUsd`). Contract change log. Tests against a scratch database. | INV-01 each of the four posting cases balances and credits the right account; INV-02 net above 50,000 is rejected by the procedure (seed exempt); INV-03 cleanup removes visitor vendors with no invoice and keeps seed; INV-04 `*Shown` columns mask uploads, contract tests and guards still pass | Approve the migration on Azure (the existing deploy workflow applies it after merge) |
| **I2** | **API and Azure foundation.** Session, Turnstile, rate limits, AI budget, blob upload, `ca-invoices-api`, `id-invoices` storage role, deploy workflow, health. No AI yet. | INV-05 session and limits work; INV-06 file type, size and page checks; INV-07 identity has no password and only the `invoices` container role (review as CLD-07) | Create nothing by hand if you approve the `az` commands; otherwise follow my click steps. Add the Turnstile hostname if needed |
| **I3** | **Extraction and code checks.** Claude extraction (structured, cached prompt, refusals), the five samples **recorded once** (stored extraction, VAT check and journal proposal with the recording date, kept in the repository; nothing calls the AI for a sample), checks (totals, duplicate, period, missing data), cost measured. | INV-08 the five stored sample results match the expected header and lines and a sample makes no AI call (not counted in `app.AiUsage`); INV-09 totals, duplicate, period and missing data each caught by code; INV-10 real cost per invoice recorded; INV-11 a prompt-injection file changes nothing | Upload one real PDF of your own (AI-generated) and see the extraction |
| **I4** | **Coding, VAT check and verifier.** Journal proposal with reasons and AICR, Polish VAT check, subaccounts, approval limit in the API, verifier of AI text. | INV-12 each sample gives the journal in the mockup; INV-13 amounts equal code, an AI sentence with an invented number is rejected; INV-14 limit message and Post disabled above EUR 50,000 net, also via a direct API call; INV-15 when the daily cap is reached a real upload shows "AI is resting for today" while the samples still work | Try an invoice above EUR 50,000; check that a sample works when the cap is 0 |
| **I5** | **Web app.** Upload and samples, review screen, warnings, Post, Ledger, entry detail, reversal, masking for other visitors, colour mode, phone, e2e test. | INV-16 post then see it in Ledger; INV-17 reverse and the mirror entry; INV-18 other visitors see masked text; INV-19 phone and colour mode; INV-20 end-to-end test passes on every PR | Click test on the live site, laptop and iPhone |
| **I6** | **Power BI and Excel feed.** Model switches to `*Shown` columns, new accounts in the journal visual, publish, **PBI-24 re-check with a real upload on Azure**. | INV-21 AP & Automation and Invoice detail show the new entry after refresh, masked; INV-22 reverse charge and reimbursement entries display correctly; INV-23 a receipt is absent from `rpt.OpenInvoices` | Press Refresh in Desktop, Publish, then open the public report |
| **I7** | **Go live.** `apps/landing/src/content/tools.ts` line 42 `status: 'live'`, README section "AI Invoice Studio" rewritten (no "in progress"), PROGRESS and this file updated, 30-day retention checked. | INV-24 landing tile is live and opens `/invoices/`; INV-25 retention: a visitor invoice and its file disappear after 30 days (cleanup run on a test copy); INV-26 README matches what exists | Click the tile on the live site; check the page in search later |

Tests stay light: the database tests use a scratch database as before; AI tests use recorded responses, with **at most 12 real Claude
calls per milestone** (I3: the five samples recorded once, two calls each, plus one real upload), logged in PROGRESS like milestone 4.8.

## 7. Decisions (owner, 2026-12-20, on PR 8)

| # | Decision |
|---|---|
| 1 | Plan and order I1 to I7 approved. |
| 2 | Model `claude-sonnet-5-5` for extraction, coding and VAT (per-feature setting, so it can change). |
| 3 | **Changed:** the five samples never call the AI; they show a result recorded once in I3, labelled with its date. Real uploads only: 20 invoices and USD 0.60 a day (about USD 19 a month at most), all limits in `plan.Setting`. |
| 4 | Masking by added `*Shown` columns on the `rpt` views. |
| 5 | Other visitors' uploads are visible but masked in the Ledger; real text only for the uploader. |
| 6 | The visitor edits expense accounts, departments and header fields; VAT and payable lines are derived by code. |
| 7 | No employee table; others see "Employee". |
| 8 | Reuse the Forecast Studio Turnstile widget. |
| 9 | Receipts paid by an employee stay out of `rpt.OpenInvoices`. |
| 10 | Azure changes in I1 and I2 approved in principle: **always a what-if first, and the owner runs the deploy.** |
