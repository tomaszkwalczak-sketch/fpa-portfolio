// The (?) texts of the Scenarios page, in plain English. One place, so a row, a column and a control are each explained once.
import { FCF_POWER_BI } from '../format'

export const TIPS = {
  page: 'The same business under different assumptions. Base is your drivers. Upside and Downside are Base with fixed multipliers, until you give one its own drivers. Your adjustments are in every scenario. Nothing here changes your draft unless you press a button: Apply on an AI proposal, or a button on a card.',
  cards:
    'Revenue and EBITDA are totals of the next 12 months; the lowest cash point is the lowest month-end balance in them. The multipliers change the new-business and retention drivers; open and named deals are not multiplied.',
  showOnAll: 'Shows this scenario on Home, Drivers, P&L and the other pages, so you can follow its numbers. The version button at the top does the same.',
  followBase: 'Removes this scenario’s own drivers. It is then made from Base with the fixed multipliers again, and follows your Base changes.',
  ai: 'Describe what changes in plain English and Claude proposes new driver values: retention, new business, prices, exchange rate, hiring, pay, costs, capex and one-off costs or deals. The program checks every value against the allowed range and calculates the effect itself. Nothing changes until you press Apply. The fiscal year runs October to September, so Q1 is October to December. When a description can be read in more than one way, the AI asks one short question first; answering it uses one more run.',
  aiLeftOut: 'What was asked for but not applied, because the value is outside the allowed range or there is no such driver.',
  aiEffect: 'Calculated by the forecast engine, not by the AI. Revenue and EBITDA are totals of the next 12 months, with your adjustments, compared with Base.',
  aiHistory: 'Your last five requests, kept in this browser only: they are not sent to or stored on our servers, so another browser or a private window does not see them. Click one to read the answer again. Clear history removes them.',
  aiApply: 'Adds the proposal as a scenario of its own, a copy of Base with these changes. It then appears everywhere scenarios do. Up to five; each can be removed on its card.',
  remove: 'Takes this scenario out of your draft. Base, Upside and Downside stay.',
  metric: 'Which measure the chart shows. Revenue and EBITDA are per month; ARR and cash are the balance at the end of each month.',
  chips: 'Change of the scenario shown on all pages, 1, 3, 6 and 12 months ahead, against the last actual month.',
  chart: '12 months of actuals, then every scenario, the last official forecast and the Budget. Click a name in the legend to hide or show its line. The dashed upright line marks the last actual month.',
  compare: 'Totals and balances side by side, in € thousands. The Budget and the last official forecast are read from the database, as Power BI reads them. Your adjustments are not in them.',
  viewSwitch:
    'Next 12 months: scenarios and the last official forecast over the whole period. The Budget is one fiscal year that stops in September, so it is not in this view. Fiscal year: the forecast months of the Budget year, every column over the same months, the Budget included.',
  bridgeCard:
    'How EBITDA gets from one version to another: the change in each revenue stream, in payroll and in the other costs of each function. A higher cost lowers EBITDA, so it counts as a minus. The steps add up exactly.',
  from: 'Where the bridge starts: a scenario, the Budget or the last official forecast.',
  to: 'Where the bridge ends. If one side stops earlier (the Budget), both sides are counted over the months they share.',
  sentence:
    'The program writes this sentence from the numbers in the table, in € thousands, and names the two largest steps. “Summarise with AI” asks Claude to write it instead; its sentence is shown only if every figure and direction in it matches. It cannot check the reasoning.',
  rounding: 'In whole euros. The two totals are rounded to the euro, and the steps are rounded so that they add up to them exactly; none moves by as much as €1.',
} as const

export const COLUMN_TIPS: Record<string, string> = {
  base: 'Your drivers (the last 12 months until you change them), plus your adjustments.',
  up: 'Base with more new business and expansion and less churn, or your own drivers for Upside, plus your adjustments.',
  down: 'Base with less new business and expansion, more churn and a weaker dollar, or your own drivers for Downside, plus your adjustments.',
  budget: 'The approved annual plan. It ends at the fiscal year end (September), so it has fewer months than the forecast.',
  published: 'The last official forecast, as published to the database and shown in Power BI.',
  version: 'The published version, read from the database views that Power BI uses.',
}

export const ROW_TIPS: Record<string, string> = {
  revenue: 'All revenue in the period.',
  'rev-4010': 'Recurring subscription fees: the largest revenue line.',
  'rev-4020': 'Fees for use above what the subscription includes.',
  'rev-4030': 'Consulting and implementation work, billed as it is done.',
  grossMargin: 'Revenue left after the cost of goods sold, as a share of revenue.',
  byFunction: 'Every cost, by the part of the company that spends it.',
  'fn-COGS': 'Cost of goods sold: hosting, support and the people who deliver the service.',
  'fn-S&M': 'Sales and marketing, including commissions.',
  'fn-R&D': 'Research and development.',
  'fn-G&A': 'General and administrative: finance, HR, management, offices.',
  byType: 'The same costs again, split by what they are.',
  payroll: 'Salaries, on-costs and sales commissions.',
  nonPayroll: 'Everything else: hosting, software, marketing programs, travel, rent and fees.',
  totalCosts: 'Payroll plus non-payroll; also the four functions added up.',
  ebitda: 'Revenue minus all costs, before interest, tax, depreciation and amortisation.',
  ebitdaMargin: 'EBITDA as a share of revenue.',
  arr: 'Annual recurring revenue at the end of the period, at the last actual exchange rate.',
  headcount: 'People employed at the end of the period.',
  lowestCash: 'The lowest month-end cash balance in the period, and the month it happens.',
  cash: 'Cash in the bank at the end of the period.',
  fcf: `Cash generated after operating costs, working capital, taxes and capex, before interest (as on Home).\n${FCF_POWER_BI}`,
  interest: 'Interest earned on the cash balance.',
  fcfWithInterest: 'Free cash flow plus interest income. This is the free cash flow Power BI shows.',
  covenants:
    'The bank’s conditions, tested at each quarter end: minimum EBITDA over the last 12 months (actuals up to today, then this column), minimum cash and maximum net debt to EBITDA. Breach = any test fails. The tightest test is the one with the least room as a share of its limit.',
}
