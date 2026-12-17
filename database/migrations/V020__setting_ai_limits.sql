-- V020: the global limits of the AI features, as company settings (milestone 4.8).
-- AiDailyCap: AI runs a day, all visitors together. AiDailyBudgetUsd: US dollars a day (UTC days); the worst possible cost of a call
-- is reserved in app.AiUsage before it is made, so 0.60 a day is at most 18.60 in a 31-day month, under the owner's 20 limit.
-- Either value at 0 (or missing) switches the AI off; every page then shows its template text.
-- An addition to plan.Setting (DATA_CONTRACT.md); an existing row is left as it is.

IF NOT EXISTS (SELECT 1 FROM [plan].[Setting] WHERE SettingKey = N'AiDailyCap')
    INSERT INTO [plan].[Setting] (SettingKey, SettingValue, Description)
    VALUES (N'AiDailyCap', N'60', N'AI runs a day, all visitors together (0 switches the AI off)');

IF NOT EXISTS (SELECT 1 FROM [plan].[Setting] WHERE SettingKey = N'AiDailyBudgetUsd')
    INSERT INTO [plan].[Setting] (SettingKey, SettingValue, Description)
    VALUES (N'AiDailyBudgetUsd', N'0.60', N'AI spend a day, US dollars, worst cost of each call reserved first (0 switches the AI off)');
GO
