-- V009: database roles and their grants (docs/DATA_CONTRACT.md section 4).
-- Only roles and grants live here, because they work the same locally and in Azure SQL.
-- No users, logins or passwords are created by a migration: tests create temporary users WITHOUT LOGIN, and the real
-- identities (managed identities, the contained user pbi_reader) are added in Phase 3 (docs/DEPLOYMENT.md).
-- No role gets ALTER, CREATE, DROP or any right on dbo. The Published* and journal tables have no direct grants:
-- they are written only by the procedures (ownership chaining), as the contract requires.

IF DATABASE_PRINCIPAL_ID(N'role_reader')   IS NULL CREATE ROLE [role_reader];
IF DATABASE_PRINCIPAL_ID(N'role_forecast') IS NULL CREATE ROLE [role_forecast];
IF DATABASE_PRINCIPAL_ID(N'role_invoices') IS NULL CREATE ROLE [role_invoices];
IF DATABASE_PRINCIPAL_ID(N'role_platform') IS NULL CREATE ROLE [role_platform];
IF DATABASE_PRINCIPAL_ID(N'role_jobs')     IS NULL CREATE ROLE [role_jobs];
GO

/* role_reader: Power BI. SELECT on the rpt schema only. */
GRANT SELECT ON SCHEMA::[rpt] TO [role_reader];
GO

/* role_forecast: Forecast Studio API */
GRANT SELECT ON SCHEMA::[demo] TO [role_forecast];
GRANT SELECT ON SCHEMA::[rpt]  TO [role_forecast];
GRANT SELECT, INSERT, UPDATE         ON [plan].[ForecastVersion]  TO [role_forecast];
GRANT SELECT, INSERT, UPDATE         ON [plan].[DriverSet]        TO [role_forecast];
GRANT SELECT, INSERT, UPDATE, DELETE ON [plan].[Adjustment]       TO [role_forecast];
GRANT SELECT, INSERT, DELETE         ON [plan].[Acknowledgement]  TO [role_forecast];
GRANT SELECT                         ON [plan].[ModelRun]         TO [role_forecast];
GRANT SELECT                         ON [plan].[Setting]          TO [role_forecast];
GRANT SELECT                         ON [plan].[vw_AllocationMix] TO [role_forecast];
GRANT EXECUTE ON [plan].[usp_PublishVersion] TO [role_forecast];
GRANT EXECUTE ON [plan].[usp_ArchiveVersion] TO [role_forecast];
GRANT SELECT, INSERT, UPDATE ON [app].[Session]   TO [role_forecast];   -- "own rows": the API only touches its session's rows
GRANT SELECT, INSERT, UPDATE ON [app].[AiUsage]   TO [role_forecast];
GRANT SELECT, INSERT, UPDATE ON [app].[RateLimit] TO [role_forecast];
GO

/* role_invoices: Invoice API.
   Added to the contract text: SELECT on demo.FxRate (invoice rates) and SELECT on ap.Invoice / ap.InvoiceLine (reading its drafts). */
GRANT SELECT ON [demo].[Date]              TO [role_invoices];
GRANT SELECT ON [demo].[Department]        TO [role_invoices];
GRANT SELECT ON [demo].[Account]           TO [role_invoices];
GRANT SELECT ON [demo].[Region]            TO [role_invoices];
GRANT SELECT ON [demo].[Product]           TO [role_invoices];
GRANT SELECT ON [demo].[CustomerSegment]   TO [role_invoices];
GRANT SELECT ON [demo].[ProfitAndLossLine] TO [role_invoices];
GRANT SELECT ON [demo].[FxRate]            TO [role_invoices];
GRANT SELECT ON [ap].[Vendor]              TO [role_invoices];
GRANT SELECT ON [ap].[BalanceSheetAccount] TO [role_invoices];
GRANT SELECT, INSERT, UPDATE ON [ap].[Invoice]     TO [role_invoices];   -- Draft only: enforced by the API and the procedures
GRANT SELECT, INSERT, UPDATE ON [ap].[InvoiceLine] TO [role_invoices];
GRANT EXECUTE ON [ap].[usp_PostInvoice]    TO [role_invoices];
GRANT EXECUTE ON [ap].[usp_ReverseInvoice] TO [role_invoices];
GRANT SELECT, INSERT, UPDATE ON [app].[Session]   TO [role_invoices];
GRANT SELECT, INSERT, UPDATE ON [app].[AiUsage]   TO [role_invoices];
GRANT SELECT, INSERT, UPDATE ON [app].[RateLimit] TO [role_invoices];
GO

/* role_platform: Platform API (Excel workbook and shared endpoints) */
GRANT SELECT ON [rpt].[OpenInvoices] TO [role_platform];
GRANT SELECT ON [rpt].[ApVendor]     TO [role_platform];
GRANT SELECT, INSERT, UPDATE ON [app].[Session]   TO [role_platform];
GRANT SELECT, INSERT, UPDATE ON [app].[AiUsage]   TO [role_platform];
GRANT SELECT, INSERT, UPDATE ON [app].[RateLimit] TO [role_platform];
GO

/* role_jobs: roll-forward, baseline, official versions, cleanup */
GRANT SELECT, INSERT, UPDATE, DELETE ON SCHEMA::[demo] TO [role_jobs];
GRANT SELECT ON SCHEMA::[rpt] TO [role_jobs];
GRANT SELECT, INSERT, UPDATE         ON [plan].[ForecastVersion] TO [role_jobs];   -- official versions
GRANT SELECT, INSERT, UPDATE         ON [plan].[DriverSet]       TO [role_jobs];
GRANT SELECT, INSERT, UPDATE, DELETE ON [plan].[ModelRun]        TO [role_jobs];
GRANT SELECT, UPDATE                 ON [plan].[Setting]         TO [role_jobs];   -- the roll-forward recomputes working-capital settings
GRANT EXECUTE ON [plan].[usp_PublishVersion] TO [role_jobs];
GRANT EXECUTE ON [plan].[usp_ArchiveVersion] TO [role_jobs];
GRANT EXECUTE ON [ap].[usp_Cleanup]          TO [role_jobs];
GRANT SELECT, INSERT, UPDATE, DELETE ON [app].[JobRun]    TO [role_jobs];
GRANT SELECT, DELETE ON [app].[Session]   TO [role_jobs];   -- the nightly cleanup of visitor data
GRANT SELECT, DELETE ON [app].[AiUsage]   TO [role_jobs];
GRANT SELECT, DELETE ON [app].[RateLimit] TO [role_jobs];
GO
