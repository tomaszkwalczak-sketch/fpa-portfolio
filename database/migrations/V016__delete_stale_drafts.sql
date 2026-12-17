-- V016: nightly removal of visitor drafts nobody can reach any more (milestone 4.1b closeout).
-- Found while checking the leftover draft row of a live test: nightly_cleanup.py deleted app.Session rows older than 30 days but never a
-- visitor DRAFT (plan.ForecastVersion with its plan.DriverSet, plan.Adjustment and plan.Acknowledgement rows, which Forecast Studio
-- saves one per session from milestone 4.1b on). The session went, the draft stayed forever.
-- Least rights: role_jobs gets EXECUTE on this one procedure instead of DELETE on three tables. The procedure removes only
--   * Draft versions that are not official and not seed and belong to a session,
--   * whose session no longer exists or was last seen more than @OlderThanDays days ago (default 30, the age at which sessions go),
--   * and that no other version names as its parent,
-- children first, in one transaction. Published, archived, official and seed versions can never be touched by it. Error 50031.
-- Additive: one new procedure (DATA_CONTRACT.md section 3.3 and the change log); no object is renamed or removed.

CREATE PROCEDURE [plan].[usp_DeleteStaleDrafts]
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
        WHERE v.[Status] = N'Draft' AND v.IsOfficial = 0 AND v.IsSeed = 0 AND v.SessionId IS NOT NULL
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

GRANT EXECUTE ON [plan].[usp_DeleteStaleDrafts] TO [role_jobs];
GO
