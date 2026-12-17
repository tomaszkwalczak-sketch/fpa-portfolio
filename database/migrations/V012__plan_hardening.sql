-- V012: database-level hardening of plan.ForecastVersion (milestone 1.4, step 0a).
--   1. role_forecast may not update IsOfficial, IsSeed, PublishedAtUtc or PublishedBy. (IsSeed is added to the list asked
--      for, for the same reason: seed rows are the ones cleanup never touches.) Status is NOT denied, because the API itself
--      moves a version Draft -> Submitted -> Approved.
--   2. A trigger keeps the publish and archive states honest, for every caller:
--        * a version can become Published only when its published rows exist and PublishedAtUtc is set; only
--          plan.usp_PublishVersion can write those rows, so only it can publish;
--        * a version can become Archived only from Published and only when its published rows are gone (only
--          plan.usp_ArchiveVersion and the cap inside usp_PublishVersion remove them);
--        * a Published or Archived version cannot be moved back to another status.
--   3. A role_forecast member cannot insert a version that is official, seed, Published or Archived.
-- The procedures are not changed: they already satisfy these rules. Error 50151.

DENY UPDATE (IsOfficial, IsSeed, PublishedAtUtc, PublishedBy) ON [plan].[ForecastVersion] TO [role_forecast];
GO

CREATE TRIGGER [plan].[trg_ForecastVersion_Guard] ON [plan].[ForecastVersion]
AFTER INSERT, UPDATE
AS
BEGIN
    SET NOCOUNT ON;
    IF NOT EXISTS (SELECT 1 FROM deleted)   -- INSERT
    BEGIN
        IF IS_MEMBER(N'role_forecast') = 1 AND EXISTS (
            SELECT 1 FROM inserted WHERE IsOfficial = 1 OR IsSeed = 1 OR [Status] IN (N'Published', N'Archived'))
            THROW 50151, N'A visitor version starts as a draft: it cannot be official, seed, published or archived.', 1;
        RETURN;
    END
    IF NOT UPDATE([Status]) RETURN;

    IF EXISTS (SELECT 1 FROM inserted n JOIN deleted o ON o.VersionId = n.VersionId
               WHERE n.[Status] <> o.[Status] AND o.[Status] IN (N'Published', N'Archived') AND NOT (o.[Status] = N'Published' AND n.[Status] = N'Archived'))
        THROW 50151, N'A published or archived version cannot be moved back to another status.', 1;

    IF EXISTS (SELECT 1 FROM inserted n JOIN deleted o ON o.VersionId = n.VersionId
               WHERE n.[Status] = N'Published' AND o.[Status] <> N'Published'
                 AND (n.PublishedAtUtc IS NULL OR NOT EXISTS (SELECT 1 FROM [plan].[PublishedCashFlow] c WHERE c.VersionId = n.VersionId)))
        THROW 50151, N'A version can become Published only through plan.usp_PublishVersion (its published rows do not exist).', 1;

    IF EXISTS (SELECT 1 FROM inserted n JOIN deleted o ON o.VersionId = n.VersionId
               WHERE n.[Status] = N'Archived' AND o.[Status] <> N'Archived'
                 AND (o.[Status] <> N'Published' OR EXISTS (SELECT 1 FROM [plan].[PublishedCashFlow] c WHERE c.VersionId = n.VersionId)))
        THROW 50151, N'A version can become Archived only through plan.usp_ArchiveVersion (its published rows still exist).', 1;
END
GO
