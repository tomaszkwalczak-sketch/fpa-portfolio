-- V010: role_jobs may execute the posting procedures.
-- The posting-date rule (ap.usp_PostInvoice / ap.usp_ReverseInvoice) accepts @PostingDate only for Source = 'Seed' invoices
-- and only from db_owner or role_jobs. Without this grant the role_jobs half of that rule could never be used, so the
-- jobs identity (seed and sample loaders in Azure) could not load dated sample invoices. An addition to the contract
-- text, recorded in the change log; visitors' roles are unchanged.

GRANT EXECUTE ON [ap].[usp_PostInvoice]    TO [role_jobs];
GRANT EXECUTE ON [ap].[usp_ReverseInvoice] TO [role_jobs];
GO
