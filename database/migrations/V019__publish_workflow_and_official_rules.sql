-- V019: what publishing from Forecast Studio needs in the database (milestone 4.7).
--   1. When a version was submitted and approved.
--   2. At most one official version per month, and none for a month the roll-forward has not closed (error 50152).
--   3. A Submitted or Approved visitor version that was never published is removed like a stale draft.
--   4. The nightly cleanup may blank the salted network hash of a session (that one column, nothing else).
-- Additive (DATA_CONTRACT.md change log): two nullable columns, one check, one index, one trigger, one column grant;
-- usp_DeleteStaleDrafts keeps its name, parameter and result.

ALTER TABLE [plan].[ForecastVersion]
    ADD SubmittedAtUtc DATETIME2(0) NULL,
        ApprovedAtUtc  DATETIME2(0) NULL;
GO

ALTER TABLE [plan].[ForecastVersion] ADD CONSTRAINT CK_plan_ForecastVersion_OfficialMonthEnd
    CHECK (IsOfficial = 0 OR AsOfDate = EOMONTH(AsOfDate));
GO

CREATE UNIQUE INDEX UX_plan_ForecastVersion_OfficialMonth
    ON [plan].[ForecastVersion] (AsOfDate) WHERE IsOfficial = 1;
GO

CREATE TRIGGER [plan].[trg_ForecastVersion_Official] ON [plan].[ForecastVersion]
AFTER INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF EXISTS (SELECT 1 FROM inserted i CROSS JOIN [demo].[SyntheticDataNotice] n
               WHERE i.IsOfficial = 1 AND i.AsOfDate > n.ActualsThrough)
        THROW 50152, N'An official version cannot be made for a month the roll-forward has not closed yet.', 1;
END
GO

-- Same as V016 except the list of statuses.
CREATE OR ALTER PROCEDURE [plan].[usp_DeleteStaleDrafts]
    @OlderThanDays INT = 30
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF @OlderThanDays IS NULL OR @OlderThanDays < 1 THROW 50031, N'@OlderThanDays must be at least 1.', 1;
    DECLARE @Cutoff DATETIME2(0) = DATEADD(DAY, -@OlderThanDays, SYSUTCDATETIME());
    DECLARE @Doomed TABLE (VersionId INT NOT NULL PRIMARY KEY);

    BEGIN TRY
        BEGIN TRANSACTION;

        INSERT INTO @Doomed (VersionId)
        SELECT v.VersionId
        FROM [plan].[ForecastVersion] v
        WHERE v.[Status] IN (N'Draft', N'Submitted', N'Approved') AND v.IsOfficial = 0 AND v.IsSeed = 0 AND v.SessionId IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM [plan].[ForecastVersion] child WHERE child.ParentVersionId = v.VersionId)
          AND (NOT EXISTS (SELECT 1 FROM [app].[Session] s WHERE s.SessionId = v.SessionId)
               OR EXISTS (SELECT 1 FROM [app].[Session] s WHERE s.SessionId = v.SessionId AND s.LastSeenAtUtc < @Cutoff));

        DELETE a FROM [plan].[Acknowledgement] a JOIN @Doomed d ON d.VersionId = a.VersionId;
        DELETE a FROM [plan].[Adjustment]      a JOIN @Doomed d ON d.VersionId = a.VersionId;
        DELETE s FROM [plan].[DriverSet]       s JOIN @Doomed d ON d.VersionId = s.VersionId;
        DELETE v FROM [plan].[ForecastVersion] v JOIN @Doomed d ON d.VersionId = v.VersionId;

        COMMIT TRANSACTION;
        SELECT COUNT(*) AS DraftsDeleted FROM @Doomed;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

GRANT UPDATE ([IpHash]) ON [app].[Session] TO [role_jobs];
GO
