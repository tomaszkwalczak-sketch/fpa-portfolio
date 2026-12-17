-- V001: schemas and the migration log table.
-- demo = synthetic company data, plan = forecast versions, ap = accounts-payable app,
-- app = platform tables (sessions, usage, jobs), rpt = views that Power BI and the apps read.
-- Names are always written in brackets: [plan] is a reserved word in newer SQL Server versions.
-- Each CREATE SCHEMA runs through EXEC because CREATE SCHEMA must be alone in its batch;
-- the IF guards make the script safe to re-run.

IF SCHEMA_ID(N'demo') IS NULL EXEC(N'CREATE SCHEMA [demo]');
IF SCHEMA_ID(N'plan') IS NULL EXEC(N'CREATE SCHEMA [plan]');
IF SCHEMA_ID(N'ap')   IS NULL EXEC(N'CREATE SCHEMA [ap]');
IF SCHEMA_ID(N'app')  IS NULL EXEC(N'CREATE SCHEMA [app]');
IF SCHEMA_ID(N'rpt')  IS NULL EXEC(N'CREATE SCHEMA [rpt]');
GO

-- migrate.py records every applied file here. It is created by this first migration,
-- which is why migrate.py treats a missing table as "nothing applied yet".
IF OBJECT_ID(N'dbo.SchemaVersion', N'U') IS NULL
CREATE TABLE dbo.SchemaVersion
(
    Version      int           NOT NULL CONSTRAINT PK_SchemaVersion PRIMARY KEY,
    Name         nvarchar(200) NOT NULL,
    Checksum     char(64)      NOT NULL,
    AppliedAtUtc datetime2(0)  NOT NULL CONSTRAINT DF_SchemaVersion_AppliedAtUtc DEFAULT SYSUTCDATETIME(),
    AppliedBy    sysname       NOT NULL CONSTRAINT DF_SchemaVersion_AppliedBy DEFAULT SUSER_SNAME()
);
GO
