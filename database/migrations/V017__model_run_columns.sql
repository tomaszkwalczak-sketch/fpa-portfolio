-- V017: columns the baseline job needs on plan.ModelRun (milestone 4.2a).
-- plan.ModelRun has existed since V003 (one row per run x series x method). The nightly baseline job (apps/forecast-studio/jobs/baseline)
-- needs seven more facts per row. All are additive and NULL-able (the table is still empty when this migration runs), so no object is
-- renamed or removed and the contract stays v1 (DATA_CONTRACT.md section 3.3 and the change log).
--   RunBatchId      one id for all rows of one run (RunAtUtc has a resolution of one second and is not a reliable key)
--   InputHash       SHA-256 of the 44 input series: a run whose history and settings did not change is skipped, so the table does not
--                   grow every night
--   HistoryMonths   how many actual months the series had (the job uses all months in the database, capped at 36)
--   SeasonalUsed    1 if the method used a yearly (12-month) seasonal component, 0 if it fitted without one (too little history)
--   FallbackMethod  the method that stood in when FallbackUsed = 1
--   FallbackReason  plain-English reason for the fallback
--   LibraryVersion  the statistics library and its version that made the row

ALTER TABLE [plan].[ModelRun] ADD
    RunBatchId     UNIQUEIDENTIFIER NULL,
    InputHash      CHAR(64)         NULL,
    HistoryMonths  INT              NULL,
    SeasonalUsed   BIT              NULL,
    FallbackMethod NVARCHAR(40)     NULL,
    FallbackReason NVARCHAR(200)    NULL,
    LibraryVersion NVARCHAR(60)     NULL;
GO

-- "the latest run" = the batch with the newest RunAtUtc; the API and the job both look it up by batch.
CREATE INDEX IX_plan_ModelRun_Batch ON [plan].[ModelRun] (RunBatchId, SeriesKey) INCLUDE (Method, IsSelected);
GO
