-- V021: saved drafts (milestone 4.9, part A).
-- A visitor can keep a copy of their draft under a name of their own and open it again later. A saved draft is one more
-- plan.ForecastVersion row of the visitor's session, Status Draft, with a name in the new column SavedName. The row the visitor is
-- working on never has a name, so "the session's current version" (the newest row without a name) works as before.
--   1. SavedName and SavedAtUtc (NULL for every existing row); only an unpublished visitor draft can carry a name; a name is used
--      once per session.
--   2. plan.usp_DeleteSavedDraft: the visitor's own saved draft, with its driver sets, adjustments and acknowledgements. role_forecast
--      has no DELETE on these tables, and a procedure that checks the session is narrower than granting it.
--   3. plan.Setting 'Draft.MaxSavedPerSession': how many saved drafts one session may keep (5).
-- Saved drafts are removed by usp_DeleteStaleDrafts (V019) like any other draft, 30 days after the session was last seen.
-- Additive (DATA_CONTRACT.md change log): two nullable columns, one check, one index, one procedure, one setting.

ALTER TABLE [plan].[ForecastVersion]
    ADD SavedName   NVARCHAR(30) NULL,
        SavedAtUtc  DATETIME2(0) NULL;
GO

ALTER TABLE [plan].[ForecastVersion] ADD CONSTRAINT CK_plan_ForecastVersion_Saved
    CHECK (SavedName IS NULL
           OR (LEN(SavedName) >= 1 AND SavedAtUtc IS NOT NULL AND SessionId IS NOT NULL
               AND IsOfficial = 0 AND IsSeed = 0 AND [Status] = N'Draft'));
GO

CREATE UNIQUE INDEX UX_plan_ForecastVersion_SavedName
    ON [plan].[ForecastVersion] (SessionId, SavedName) WHERE SavedName IS NOT NULL;
GO

CREATE PROCEDURE [plan].[usp_DeleteSavedDraft]
    @VersionId INT,
    @SessionId UNIQUEIDENTIFIER
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    IF NOT EXISTS (SELECT 1 FROM [plan].[ForecastVersion]
                   WHERE VersionId = @VersionId AND SessionId = @SessionId AND SavedName IS NOT NULL
                     AND [Status] = N'Draft' AND IsOfficial = 0 AND IsSeed = 0)
        THROW 50032, N'That is not a saved draft of this session.', 1;

    BEGIN TRY
        BEGIN TRANSACTION;
        DELETE FROM [plan].[Acknowledgement] WHERE VersionId = @VersionId;
        DELETE FROM [plan].[Adjustment]      WHERE VersionId = @VersionId;
        DELETE FROM [plan].[DriverSet]       WHERE VersionId = @VersionId;
        DELETE FROM [plan].[ForecastVersion] WHERE VersionId = @VersionId;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

GRANT EXECUTE ON [plan].[usp_DeleteSavedDraft] TO [role_forecast];
GO

IF NOT EXISTS (SELECT 1 FROM [plan].[Setting] WHERE SettingKey = N'Draft.MaxSavedPerSession')
    INSERT INTO [plan].[Setting] (SettingKey, SettingValue, Description)
    VALUES (N'Draft.MaxSavedPerSession', N'5', N'Saved drafts one visitor session may keep (milestone 4.9)');
GO
