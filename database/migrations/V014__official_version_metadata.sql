-- V014: data fix for the official versions that already exist (milestone 2.2 review). No schema change.
--   1. The comment of an official version said "simple sample driver set"; it now reads like a real one
--      (the seed loader and the monthly job write the same text to new versions).
--   2. A backfilled official version (published by the monthly job for an as-of month that is not the latest published one)
--      gets the publish time a real one would have had: the 3rd of the month after its as-of month, 06:00 UTC, like the seed versions.
-- Idempotent, and a no-op on a database without such versions.
UPDATE [plan].[ForecastVersion]
SET Comment = N'Official monthly forecast: statistical baseline + driver assumptions'
WHERE IsOfficial = 1 AND Comment LIKE N'%simple%';
GO

UPDATE v
SET CreatedAtUtc   = DATEADD(HOUR, 6, CAST(DATEADD(DAY, 3, v.AsOfDate) AS DATETIME2(0))),
    UpdatedAtUtc   = DATEADD(HOUR, 6, CAST(DATEADD(DAY, 3, v.AsOfDate) AS DATETIME2(0))),
    PublishedAtUtc = DATEADD(HOUR, 6, CAST(DATEADD(DAY, 3, v.AsOfDate) AS DATETIME2(0)))
FROM [plan].[ForecastVersion] v
WHERE v.IsOfficial = 1 AND v.IsSeed = 0 AND v.[Status] = N'Published'
  AND v.AsOfDate < (SELECT MAX(AsOfDate) FROM [plan].[ForecastVersion] WHERE IsOfficial = 1 AND [Status] = N'Published')
  AND v.PublishedAtUtc > DATEADD(HOUR, 6, CAST(DATEADD(DAY, 3, v.AsOfDate) AS DATETIME2(0)));
GO
