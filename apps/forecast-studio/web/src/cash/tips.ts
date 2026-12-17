// Every (?) of the Cash page, in plain English.
import type { Cash } from '../api/types'
import { FCF_POWER_BI, formatEuroShort } from '../format'

export const TIPS = {
  page: 'Cash is calculated from the P&L, ARR and capex. When money comes in and goes out follows the actuals, so you change cash by changing revenue, cost or capex.',
  scenario: 'Which scenario the page shows. It is the same choice as on the other pages.',
  download: 'The P&L workbook of this scenario, with a sheet "Capex and cash": capex by type, the monthly cash flow and the covenant tests.',
  assumptions: 'How the forecast turns the P&L into cash. These come from the data and are not inputs.',
  editCapex: 'Capex is a driver: it is changed on Drivers, Capex.',
  chart: 'Month-end cash: 12 actual months, then every scenario, the last official forecast, the Budget and the minimum the bank requires. Click a name in the legend to hide or show its line.',
  waterfall: 'From the cash today to the cash after 12 months: what came in raises the bar, what was paid lowers it.',
  rounding: 'Opening and closing cash are rounded to the euro, and the steps are rounded so that they add up exactly. No step moves by as much as €1.',
  table: 'Each month: opening cash, what came in, what was paid, interest and closing cash. In € thousands, each cell rounded on its own, so a total can differ by 1 from the cells shown. Payments are negative.',
  total: 'The 12 months added up. For opening cash the first month, for closing cash the last.',
  covenants:
    'The bank lends through a revolving credit facility and tests three covenants every quarter. EBITDA is measured over the last 12 months (actuals and forecast). Net debt is negative while the company holds net cash, so leverage passes.',
  view: 'One scenario, or Worst case: for each quarter and each test the worst value across all scenarios, with the scenario it comes from.',
}

export const ROW_TIPS: Record<string, string> = {
  opening: 'Cash at the start of the month: the closing cash of the month before.',
  'rc-sub': 'Subscription invoices collected. Annual contracts are billed in advance, mostly around January.',
  'rc-usage': 'Usage and overage invoices collected.',
  'rc-ps': 'Professional services invoices collected.',
  'received-total': 'All money received from customers.',
  payroll: 'Salaries, benefits and commissions, paid in the month they are earned.',
  'sup-COGS': 'Non-payroll cost of goods sold (hosting and the like), paid one or two months later.',
  'sup-S&M': 'Non-payroll sales and marketing costs, paid one or two months later.',
  'sup-R&D': 'Non-payroll research and development costs, paid one or two months later.',
  'sup-G&A': 'Non-payroll general and administrative costs, paid one or two months later.',
  tax: 'Cash tax on the month’s EBITDA, when it is positive.',
  capex: 'Equipment and projects bought: the Capex tab of Drivers. It is not in EBITDA.',
  'paid-total': 'Everything paid out, interest not included.',
  fcf: `What is received minus what is paid, before interest.\n${FCF_POWER_BI}`,
  interest: 'Interest earned on the cash.',
  net: 'Free cash flow before interest plus interest: how much the cash balance changes. It is what Power BI calls free cash flow.',
  closing: 'Cash at the end of the month: the line on the chart.',
  ltm: 'EBITDA of the 12 months up to the test date. It must reach the minimum for that date, which rises step by step.',
  liquidity: 'The lowest month-end cash of the quarter. It must stay at or above the minimum. For the quarter now running only its forecast months count.',
  headroom: 'How far the lowest month-end cash of the quarter is above the minimum. Cash only: the undrawn credit facility is not counted.',
  leverage: 'Debt minus cash, divided by 12 months of EBITDA. With more cash than debt it reads "net cash".',
  status: 'Pass only when all three tests of the quarter pass. A breach here is the red note on Home.',
}

export const quarterTip = (label: string) => `The test at the end of ${label}.`

export function kpiTips(cash: Cash) {
  const limit = formatEuroShort(cash.minLiquidity)
  return {
    today: 'Cash at the end of the last actual month.',
    lowest: 'The lowest month-end cash balance in the next 12 months, and the month it happens.',
    end: 'Month-end cash after the 12 forecast months, against the last official forecast.',
    fcf: `Cash left after operating costs, working capital, taxes and capex, before interest, over 12 months.\n${FCF_POWER_BI}`,
    conversion: 'Free cash flow before interest as a share of EBITDA over the same 12 months. Above 100% means more cash comes in than the profit shows.',
    headroom: `The lowest month-end cash minus the ${limit} the bank requires. Cash only, as in the covenant test: the undrawn ${formatEuroShort(cash.facility)} credit facility is not counted. The covenant table shows the same figure for that month.`,
  }
}
