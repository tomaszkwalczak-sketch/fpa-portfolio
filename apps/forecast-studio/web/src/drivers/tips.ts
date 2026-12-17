// The (?) texts of the Drivers page: for every driver, what it does and its unit, in plain English.
export const TIPS = {
  page: 'The business view of the forecast. Every number below drives the P&L, ARR and cash. Each tab shows a 12-month table of what your inputs produce.',
  newBusiness:
    'New business is the annual value (ARR) of new customers signed in a month. A contract adds half a month of revenue in the month it is signed (1/24 of its annual value) and 1/12 of it every month after that.\n\nRun-rate: an average month × seasonality. Monthly entry: you type each month. From pipeline: open deals first, then pipeline created × win rate.',
  nb: 'Unit: € thousands of ARR signed in an average month. Each month is this amount × its seasonality value.',
  monthly: 'Unit: € thousands of ARR signed in that month. Seasonality is not applied.',
  created: 'Unit: € thousands of qualified pipeline created in that month. It becomes new ARR (× win rate) one sales cycle later, shown under each box.',
  win: 'Unit: %. The share of created pipeline that turns into new ARR.',
  cycle: 'Unit: months between creating pipeline and signing. Until one cycle has passed, new business comes from the open deals below (ARR × probability).',
  openDeals:
    'Open deals from the sales system, read-only. A deal counts (ARR × probability) when it is expected to close within one sales cycle; later months use pipeline created × win rate.',
  namedDeals:
    'Deals you add yourself. Each adds its ARR × probability in its close month, on top of whichever method the region uses.\n\nARR in € thousands of annual value; probability in %.',
  expansion: 'Unit: % a year of the ARR at the start of each month (applied as 1/12 a month). Upsell to existing customers.',
  contraction: 'Unit: % a year of the ARR at the start of each month (applied as 1/12 a month). Downgrades by existing customers.',
  churn: 'Unit: % a year of the ARR at the start of each month (applied as 1/12 a month). Customers lost.',
  note: 'A note for this region. It is needed when a rate is more than 25% from its reference: without it Home flags the rate.',
  retention: 'What happens to existing customers. The grey figure is the last 12 months of actuals.',
  uplift:
    'Unit: %. A price increase on the contracts that renew in January: one twelfth of the ARR at the start of that month, in every region. The history shows the same, a price bump in January only. The expansion rate taken from the last 12 months already holds one such bump, so the increase is counted a little twice: about €0.1M of revenue at most over 12 months.',
  usage: 'Unit: % of subscription revenue. Usage and overage revenue is subscription revenue × this.',
  psRate:
    'Unit: € per Professional Services employee a month. Services revenue = that department’s average headcount (People tab) × this × last year’s utilisation pattern.',
  prodMix:
    'Unit: %. How new business is split across the products; it should add up to 100. Open deals keep their own product and are not split.',
  season:
    'A multiplier for each month, without a unit: 1.00 is an average month, 1.50 is half as much again. It applies to every region that uses Run-rate. Default: the pattern of the same months last year.',
  hires:
    'Unit: people joining in that month (whole numbers, 0 to 20). Leavers come from the attrition rate. Default: follows the Budget’s headcount path and replaces expected leavers.',
  attrition: 'Unit: % of headcount a year (applied as 1/12 a month). Default: the company setting.',
  cph: 'Unit: € per person a month, fully loaded (salary, taxes, benefits). Payroll = average headcount in the month × this. Default: today’s level.',
  merit: 'Unit: %. A salary increase applied to cost per head from January. Default: the company setting.',
  commission: 'Unit: % of the new and expansion ARR signed in the month, paid as Sales Commissions.',
  costs:
    'Payroll accounts come from the People tab and are read-only here. Every other account has a method: a share of revenue, an amount per employee, or a fixed monthly amount; each month is then multiplied by its seasonality, and one-off items are added.',
  method:
    'How the account is forecast: % of revenue (hosting: of subscription and usage revenue), an amount per employee (R&D tooling: per R&D employee) or a fixed monthly amount. Changing the method fills in the value and seasonality of the last 12 months for the new method.',
  value: 'The number the method uses; its unit is written next to it (%, or € a month). The grey figure is the last 12 months.',
  costSeason:
    'A multiplier for each month, without a unit: 1.00 is an average month, 1.50 is half as much again. Default: the pattern of the same months last year.',
  oneOffs:
    'A single extra cost in one month, added to its account on top of the method. Unit: € (the full amount, above zero). A saving is entered as an adjustment instead.',
  capex: 'Capital expenditure is cash spent on assets. It does not reduce EBITDA; it reduces free cash flow and the cash balance.',
  capexPct: 'Unit: % of total revenue of the month. Equipment and software that keep the business running.',
  perHire: 'Unit: € per new hire, spent in the month the person joins (laptop, screen, licences). It follows the hiring plan of the People tab.',
  projects: 'A single investment in one month, for example an office fit-out. Unit: € (the full amount, above zero).',
  fx: 'The reporting currency is the euro. EUR/USD is how many US dollars one euro buys: a higher rate means a stronger euro, so dollar revenue and dollar costs are worth fewer euros. ARR stays at the last actual rate, so it shows what customers did, not what the dollar did.',
  fxStart: 'Unit: US dollars per euro, in the first forecast month. The rate moves in a straight line to the rate of the last month.',
  fxEnd: 'Unit: US dollars per euro, in the last forecast month.',
  naUsd: 'Unit: %. The share of North America subscription revenue billed in US dollars; usage revenue follows subscription revenue.',
  hostUsd: 'Unit: %. The share of the hosting cost paid in US dollars.',
  fxOutput:
    'In € thousands unless the line says otherwise. EBITDA at constant currency is the same forecast with the rate held at the last actual one; the three effects lead from it to EBITDA. The Budget rate is shown for comparison and is not used in any calculation.',
  reset: 'Back to the default drivers: the last 12 months of actuals, with the company settings and the Budget’s hiring path.',
  output: 'What the drivers on this tab produce, month by month, in € thousands. The last column adds up the months; ARR, headcount and cash show the value at the end; cost per head shows the monthly average.',
}
