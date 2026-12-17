-- V005: the app schema (platform tables). See docs/DATA_CONTRACT.md section 3.5.
-- SessionId columns elsewhere are plain values without a foreign key, so the 30-day session cleanup never blocks.

CREATE TABLE [app].[Session] (
    SessionId     UNIQUEIDENTIFIER NOT NULL CONSTRAINT PK_app_Session PRIMARY KEY CONSTRAINT DF_app_Session_Id DEFAULT NEWID(),
    CreatedAtUtc  DATETIME2(0) NOT NULL CONSTRAINT DF_app_Session_Created DEFAULT SYSUTCDATETIME(),
    LastSeenAtUtc DATETIME2(0) NOT NULL CONSTRAINT DF_app_Session_LastSeen DEFAULT SYSUTCDATETIME(),
    IpHash        CHAR(64)     NULL,   -- salted hash only, never an IP address
    TurnstileOk   BIT          NOT NULL CONSTRAINT DF_app_Session_Turnstile DEFAULT 0
);
GO
CREATE INDEX IX_app_Session_LastSeen ON [app].[Session] (LastSeenAtUtc);
GO

CREATE TABLE [app].[AiUsage] (
    AiUsageId    BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_app_AiUsage PRIMARY KEY,
    SessionId    UNIQUEIDENTIFIER NULL,
    Feature      NVARCHAR(40)  NOT NULL,
    Model        NVARCHAR(60)  NOT NULL,
    InputTokens  INT           NOT NULL,
    OutputTokens INT           NOT NULL,
    CostUsd      DECIMAL(10,6) NOT NULL,
    CreatedAtUtc DATETIME2(0)  NOT NULL CONSTRAINT DF_app_AiUsage_Created DEFAULT SYSUTCDATETIME()
);
GO
CREATE INDEX IX_app_AiUsage_Session ON [app].[AiUsage] (SessionId, CreatedAtUtc);
CREATE INDEX IX_app_AiUsage_Created ON [app].[AiUsage] (CreatedAtUtc);
GO

CREATE TABLE [app].[RateLimit] (
    RateLimitKey  NVARCHAR(120) NOT NULL,
    WindowStartUtc DATETIME2(0) NOT NULL,
    RequestCount  INT           NOT NULL,
    CONSTRAINT PK_app_RateLimit PRIMARY KEY (RateLimitKey, WindowStartUtc)
);
GO

CREATE TABLE [app].[JobRun] (
    JobRunId      BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_app_JobRun PRIMARY KEY,
    JobName       NVARCHAR(60)  NOT NULL,
    StartedAtUtc  DATETIME2(0)  NOT NULL CONSTRAINT DF_app_JobRun_Started DEFAULT SYSUTCDATETIME(),
    FinishedAtUtc DATETIME2(0)  NULL,
    [Status]      NVARCHAR(10)  NOT NULL CONSTRAINT DF_app_JobRun_Status DEFAULT N'Running',
    Message       NVARCHAR(1000) NULL,
    CONSTRAINT CK_app_JobRun_Status CHECK ([Status] IN (N'Running', N'Succeeded', N'Failed'))
);
GO
CREATE INDEX IX_app_JobRun_Name ON [app].[JobRun] (JobName, StartedAtUtc);
GO
