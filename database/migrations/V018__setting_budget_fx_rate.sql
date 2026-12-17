-- V018: the exchange rate of the Budget, as a company setting (milestone 4.3b).
-- The Budget is stored in EUR and carries no rate, so the FX tab of Forecast Studio had nothing to compare the forecast rate with.
-- The value is units of USD per 1 EUR (as in demo.FxRate), and is the level the synthetic rates move around (DATA_PLATFORM.md).
-- Reference only: no calculation uses it. An addition to plan.Setting (DATA_CONTRACT.md); an existing row is left as it is.

IF NOT EXISTS (SELECT 1 FROM [plan].[Setting] WHERE SettingKey = N'Fx.BudgetRateUsd')
    INSERT INTO [plan].[Setting] (SettingKey, SettingValue, Description)
    VALUES (N'Fx.BudgetRateUsd', N'1.08', N'EUR/USD assumed by the Budget (USD per 1 EUR), shown for comparison only');
GO
