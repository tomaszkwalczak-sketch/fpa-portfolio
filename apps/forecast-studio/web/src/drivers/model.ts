// The Drivers page as plain functions (FORECAST_STUDIO.md section 5.3). The server calculates every forecast number; here the
// draft is edited, inputs are checked, and the "What this produces" tables are laid out from the numbers the server sent.
import type { Calc, Context, Drivers, Kpis, Scenario } from '../api/types'
import type { Draft } from '../app/draft'
import { storedDrivers, withDrivers } from '../app/driverStore'
import { ARR_RATE_TIP, arrRateNote, formatEuroFull, formatEuroShort, formatPercent, formatSignedEuroShort, monthLabel } from '../format'

export const TABS = [
  { id: 'revenue', label: 'Revenue' },
  { id: 'people', label: 'People' },
  { id: 'costs', label: 'Costs' },
  { id: 'capex', label: 'Capex' },
  { id: 'fx', label: 'FX' },
] as const
export type TabId = (typeof TABS)[number]['id']
export const tabOf = (value: string | null): TabId => TABS.find((t) => t.id === value)?.id ?? 'revenue'

export const MAX_DEALS = 50
export const MAX_ONE_OFFS = 50
export const MAX_HIRES = 20

/** The region in the address (`?region=1`); 'all' or anything unknown but "all" falls back to the first region. */
export function regionOf(value: string | null, count: number): number | 'all' {
  if (value === 'all') return 'all'
  const n = Number(value)
  return value !== null && Number.isInteger(n) && n >= 0 && n < count ? n : 0
}

/** A typed number. A comma counts as the decimal mark when one or two digits follow it; "1,000" is not accepted (it is ambiguous). */
export function parseNumber(text: string): number | null {
  const t = text.trim().replace(/^(-?\d+),(\d{1,2})$/, '$1.$2')
  return /^-?(\d+(\.\d*)?|\.\d+)$/.test(t) ? Number(t) : null
}

/** The typed value if it is a number inside the limits, else null: the input turns red and the last valid value stays. */
export function checkInput(text: string, min: number, max: number, integer = false): number | null {
  const v = parseNumber(text)
  if (v === null || v < min || v > max || (integer && !Number.isInteger(v))) return null
  return v
}

/** How an input shows a stored value: no thousand separators (they get in the way of typing), at most `digits` decimals. */
export function inputText(value: number, digits = 2): string {
  const f = 10 ** digits
  return String(Math.round(value * f) / f)
}

/**
 * One change to a scenario's drivers. `from` is what the scenario is calculated with now and is only used when the draft stores
 * nothing for it yet (the default drivers for Base, the preset for Upside and Downside): the first change makes a copy.
 */
export function editDrivers(draft: Draft, scenario: string, from: Drivers, change: (d: Drivers) => void): Partial<Draft> {
  const next = structuredClone(storedDrivers(draft, scenario) ?? from)
  change(next)
  return withDrivers(draft, scenario, next)
}

/** Base: back to the default drivers. Upside and Downside: follow Base again. Either way there is no alignment left to undo. */
export function resetScenario(draft: Draft, scenario: string): Partial<Draft> {
  const align = { ...draft.align }
  delete align[scenario]
  return { ...withDrivers(draft, scenario, null), align }
}

/** A warning when the product split does not add up to 100, else null. */
export function mixWarning(prodMix: number[]): string | null {
  const total = prodMix.reduce((a, b) => a + b, 0)
  if (total === 0) return 'All shares are zero, so no new business is forecast (apart from open and named deals).'
  return Math.abs(total - 100) < 0.05 ? null : `The split adds up to ${total.toFixed(1)}%, so it is scaled to 100%.`
}

/** What a seasonality row that does not average 1.00 does to the year. */
export function seasonNote(season: number[], of: 'new business' | 'cost' = 'new business'): string | null {
  const average = season.reduce((a, b) => a + b, 0) / season.length
  if (Math.abs(average - 1) < 0.005) return null
  const side = average > 1 ? 'more' : 'less'
  return `The 12 values average ${average.toFixed(2)}, so the year has ${Math.abs((average - 1) * 100).toFixed(0)}% ${side} ${of} ${of === 'cost' ? 'than with flat seasonality' : 'than the monthly amount × 12'}.`
}

/** The month a pipeline-created input reaches the forecast, or null when that is after the window. */
export function reaches(month: number, cycle: number, months: string[]): string | null {
  return month + cycle < months.length ? monthLabel(months[month + cycle]) : null
}

// ----------------------------------------------------------------------------- costs

export type CostMethod = Drivers['costs']['acc'][string]['method']
export const COST_METHODS: Record<CostMethod, string> = { pctRev: '% of revenue', perHead: 'Per employee', fixed: 'Fixed monthly' }
const HOSTING = '5010' // "% of revenue" means subscription and usage revenue here, and part of it is paid in US dollars

export const FUNCTION_NAMES: Record<string, string> = {
  COGS: 'Cost of goods sold',
  'S&M': 'Sales and marketing',
  'R&D': 'Research and development',
  'G&A': 'General and administrative',
}

/** The cost accounts grouped by function, functions and accounts in the database's order. */
export function costGroups(accounts: Context['dims']['accounts']) {
  const costs = accounts.filter((a) => a.kind !== 'rev')
  const functions = [...new Set(costs.map((a) => a.function ?? ''))]
  return functions.map((f) => ({ id: f, name: FUNCTION_NAMES[f] ?? f, accounts: costs.filter((a) => (a.function ?? '') === f) }))
}

/** What the value of a cost account means, and its largest allowed number. */
export function costBasis(code: string, fn: string | null | undefined, method: CostMethod): { text: string; max: number } {
  if (method === 'pctRev') return { text: code === HOSTING ? '% of subscription and usage revenue' : '% of total revenue', max: 100 }
  if (method === 'perHead') return { text: fn === 'R&D' ? '€ per R&D employee a month' : '€ per employee a month', max: 1e6 }
  return { text: '€ a month', max: 1e9 }
}

/** The last 12 months, written the way the method's unit reads: 8.61%, €139.31, €34,126. */
export function costReference(method: CostMethod, value: number): string {
  if (method === 'pctRev') return formatPercent(value, 2)
  return method === 'perHead' ? `€${value.toFixed(2)}` : formatEuroFull(value)
}

export function seasonTag(cost: { seas: number[]; py: number[] }): 'Flat' | 'Last year' | 'Custom' {
  if (cost.seas.every((v) => v === 1)) return 'Flat'
  return cost.seas.every((v, i) => Math.abs(v - cost.py[i]) < 1e-9) ? 'Last year' : 'Custom'
}

/** A new method starts from the last 12 months: its value and its seasonality (the old ones mean nothing under another method). */
export function setCostMethod(d: Drivers, code: string, method: CostMethod, history: Context['costHistory']): void {
  const ref = history[code][method]
  d.costs.acc[code] = { method, val: ref.val, seas: [...ref.seas], py: [...ref.seas] }
}

/** A one-off or a project as typed: an amount above zero and a description, else null. */
export function oneOffOf(amount: string, description: string): { amt: number; desc: string } | null {
  const amt = checkInput(amount, 0, 1e9)
  const desc = description.trim()
  return amt !== null && amt > 0 && desc ? { amt, desc } : null
}

// ----------------------------------------------------------------------------- the KPI strip

export interface Kpi {
  id: string
  label: string
  value: string
  delta: string
  tone: 'up' | 'dn' | ''
  extra?: string
  tip?: string
}

export function kpiStrip(now: Kpis, reference: Kpis, months: string[], lastActual: string): Kpi[] {
  const last = monthLabel(months[months.length - 1])
  const item = (id: string, label: string, value: number, was: number, extra?: string, tip?: string): Kpi => {
    const change = value - was
    const flat = Math.abs(change) < 50
    return { id, label, value: formatEuroShort(value), delta: `${formatSignedEuroShort(change)} vs default drivers`, tone: flat ? '' : change > 0 ? 'up' : 'dn', extra, tip }
  }
  return [
    item('arr', `ARR at ${last}`, now.arrEnd, reference.arrEnd, arrRateNote(lastActual), ARR_RATE_TIP),
    item('revenue', 'Revenue, 12 months', now.revenue, reference.revenue),
    item('ebitda', 'EBITDA, 12 months', now.ebitda, reference.ebitda),
    item('cash', `Cash at ${last}`, now.cashEnd, reference.cashEnd, `lowest ${formatEuroShort(now.lowestCash)} in ${monthLabel(months[now.lowestCashMonth])}`),
  ]
}

// ----------------------------------------------------------------------------- "What this produces"

export interface Row {
  id: string
  label: string
  values: number[]
  /** The 12-month column: the sum for flows, the first month for an opening balance, the last for a closing one. */
  total: number
  kind: 'thousands' | 'heads' | 'euro' | 'percent' | 'rate'
  bold?: boolean
  /** A short label after the name, for example where a read-only line comes from. */
  tag?: string
}
export interface Section {
  title: string
  rows: Row[]
}

const sum = (v: number[]) => v.reduce((a, b) => a + b, 0)
const add = (series: number[][]) => Array.from({ length: 12 }, (_, m) => series.reduce((a, s) => a + s[m], 0))
const flow = (id: string, label: string, values: number[], bold?: boolean): Row => ({ id, label, values, total: sum(values), kind: 'thousands', bold })
const closing = (id: string, label: string, values: number[], bold?: boolean): Row => ({ id, label, values, total: values[values.length - 1], kind: 'thousands', bold })

/** What the adjustments (after the drivers) add to these accounts, month by month; null when they add nothing. */
function adjustmentRow(calc: Calc, codes: string[]): Row | null {
  const values = add(codes.map((c) => calc.detail.pl[c].map((v, m) => v - calc.detail.plBeforeAdjustments[c][m])))
  return values.some((v) => Math.abs(v) > 0.5) ? flow('adjustments', 'Adjustments', values) : null
}

export function revenueOutput(ctx: Context, calc: Calc, scenario: Scenario, region: number | 'all'): Section[] {
  const bridge = region === 'all' ? calc.detail.arrBridge : calc.detail.arrBridgeByRegion[region]
  const negated = (v: number[]) => v.map((x) => (x === 0 ? 0 : -x))
  const [sub, usage, services] = ['4010', '4020', '4030']
  const before = calc.detail.plBeforeAdjustments
  const adjustments = adjustmentRow(calc, [sub, usage, services])
  return [
    {
      title: `${region === 'all' ? 'All regions' : ctx.dims.regions[region]} · ARR bridge`,
      rows: [
        { id: 'open', label: 'Opening ARR', values: bridge.open, total: bridge.open[0], kind: 'thousands' },
        flow('nb', '+ New business', bridge.nb),
        flow('exp', '+ Expansion', bridge.exp),
        flow('up', '+ Price increase', bridge.up),
        flow('con', '− Contraction', negated(bridge.con)),
        flow('churn', '− Churn', negated(bridge.churn)),
        closing('close', 'Closing ARR', bridge.close, true),
      ],
    },
    {
      title: 'Company revenue by product and stream',
      rows: [
        ...ctx.dims.products.map((p, j) => flow(`product-${j}`, `Subscription · ${p}`, calc.detail.subscriptionByProduct[j])),
        flow('subscription', 'Subscription revenue', before[sub], true),
        flow('usage', 'Usage and overage', before[usage]),
        flow('services', 'Professional services', before[services]),
        ...(adjustments ? [adjustments] : []),
        flow('revenue', 'Total revenue', add([sub, usage, services].map((c) => calc.detail.pl[c])), true),
      ],
    },
    {
      title: 'Company result',
      rows: [flow('ebitda', 'EBITDA', scenario.series.ebitda, true), closing('cash', 'Cash balance, end of month', scenario.series.cash)],
    },
  ]
}

export function peopleOutput(ctx: Context, calc: Calc, scenario: Scenario): Section[] {
  const depts = calc.detail.departments
  const heads = (id: string, label: string, values: number[], bold?: boolean): Row => ({ id, label, values, total: values[values.length - 1], kind: 'heads', bold })
  const payAccounts = ctx.dims.accounts.filter((a) => a.kind === 'pay')
  const payroll = add(payAccounts.map((a) => calc.detail.pl[a.code]))
  const adjustments = adjustmentRow(
    calc,
    payAccounts.map((a) => a.code),
  )
  const revenue = scenario.series.revenue
  return [
    {
      title: 'Headcount, end of month',
      rows: [...depts.map((d, i) => heads(`hc-${i}`, d.name, d.close)), heads('hc', 'Total headcount', calc.detail.headcountTotal, true)],
    },
    {
      title: 'Joiners and leavers',
      rows: [
        { id: 'hires', label: 'Hires', values: add(depts.map((d) => d.hires)), total: sum(add(depts.map((d) => d.hires))), kind: 'heads' },
        { id: 'leavers', label: 'Leavers', values: add(depts.map((d) => d.leavers)), total: sum(add(depts.map((d) => d.leavers))), kind: 'heads' },
      ],
    },
    {
      title: 'Cost per head a month, €',
      rows: depts.map((d, i): Row => ({ id: `cph-${i}`, label: d.name, values: d.costPerHead, total: sum(d.costPerHead) / 12, kind: 'euro' })),
    },
    {
      title: 'Payroll cost by account, € thousands',
      rows: [
        ...payAccounts.map((a) => flow(`pay-${a.code}`, `${a.code} ${a.name}`, calc.detail.plBeforeAdjustments[a.code])),
        ...(adjustments ? [adjustments] : []),
        flow('payroll', 'Total payroll', payroll, true),
        {
          id: 'payroll-share',
          label: 'Payroll, % of revenue',
          values: payroll.map((v, m) => (revenue[m] ? (v / revenue[m]) * 100 : 0)),
          total: sum(revenue) ? (sum(payroll) / sum(revenue)) * 100 : 0,
          kind: 'percent',
        },
      ],
    },
  ]
}

export interface RegionRow {
  name: string
  method: string
  arrNow: number
  newBusiness: number
  expA: number
  contrA: number
  churnA: number
  arrEnd: number
}

export const METHOD_NAMES: Record<string, string> = { runrate: 'Run-rate', monthly: 'Monthly entry', pipeline: 'From pipeline' }

/** The "All regions" summary: one line per region. */
export function regionSummary(ctx: Context, calc: Calc): RegionRow[] {
  return ctx.dims.regions.map((name, r) => {
    const bridge = calc.detail.arrBridgeByRegion[r]
    const g = calc.drivers.regions[r]
    return {
      name,
      method: METHOD_NAMES[g.method],
      arrNow: bridge.open[0],
      newBusiness: sum(bridge.nb),
      expA: g.expA,
      contrA: g.contrA,
      churnA: g.churnA,
      arrEnd: bridge.close[bridge.close.length - 1],
    }
  })
}

export function costsOutput(ctx: Context, calc: Calc, scenario: Scenario): Section[] {
  const before = calc.detail.plBeforeAdjustments
  const total = (codes: string[]) => add(codes.map((c) => calc.detail.pl[c]))
  const accounts = ctx.dims.accounts.filter((a) => a.kind !== 'rev')
  const ofKind = (kind: string) => accounts.filter((a) => a.kind === kind).map((a) => a.code)
  const byFunction = costGroups(ctx.dims.accounts).map((g): Section => {
    const codes = g.accounts.map((a) => a.code)
    const adjustments = adjustmentRow(calc, codes)
    return {
      title: g.name,
      rows: [
        ...g.accounts.map((a): Row => ({ ...flow(`cost-${a.code}`, `${a.code} ${a.name}`, before[a.code]), tag: a.kind === 'pay' ? 'from People' : undefined })),
        ...(adjustments ? [{ ...adjustments, id: `adjustments-${g.id}` }] : []),
        flow(`function-${g.id}`, `Total ${g.name.toLowerCase()}`, total(codes), true),
      ],
    }
  })
  return [
    ...byFunction,
    {
      title: 'By cost type',
      rows: [
        flow('type-pay', 'Payroll costs', total(ofKind('pay'))),
        flow('type-np', 'Non-payroll costs', total(ofKind('np'))),
        flow('costs', 'Total costs', total(accounts.map((a) => a.code)), true),
      ],
    },
    {
      title: 'Company result',
      rows: [flow('revenue', 'Total revenue', scenario.series.revenue), flow('ebitda', 'EBITDA', scenario.series.ebitda, true)],
    },
  ]
}

export function capexOutput(calc: Calc, scenario: Scenario): Section[] {
  const capex = calc.detail.capex
  return [
    {
      title: 'Capex by category',
      rows: [
        flow('capex-pct', 'Maintenance capex (% of revenue)', capex.pct),
        flow('capex-hire', 'Equipment for new hires', capex.hire),
        flow('capex-one', 'Projects', capex.one),
        flow('capex', 'Total capex', capex.tot, true),
      ],
    },
    {
      title: 'Effect',
      rows: [
        flow('ebitda', 'EBITDA (capex does not change it)', scenario.series.ebitda),
        flow('fcf', 'Free cash flow before interest', calc.detail.cash.freeCashFlow, true),
        closing('cash', 'Cash balance, end of month', scenario.series.cash),
      ],
    },
  ]
}

/** Revenue less costs of a P&L by account, month by month. */
function ebitdaOf(accounts: Context['dims']['accounts'], pl: Record<string, number[]>): number[] {
  const revenue = add(accounts.filter((a) => a.kind === 'rev').map((a) => pl[a.code]))
  const costs = add(accounts.filter((a) => a.kind !== 'rev').map((a) => pl[a.code]))
  return revenue.map((v, m) => v - costs[m])
}

/**
 * The rate, the Budget's rate for comparison, and EBITDA from constant currency to the forecast: the difference between the two
 * P&Ls the server calculated, split into revenue, hosting and the other costs that follow revenue, so the lines add up.
 */
export function fxOutput(ctx: Context, calc: Calc, scenario: Scenario): Section[] {
  const { accounts } = ctx.dims
  const flat = calc.plConstantCurrency
  const effect = (codes: string[], sign: 1 | -1) => add(codes.map((c) => calc.detail.pl[c].map((v, m) => sign * (v - flat[c][m]) || 0)))
  const revenue = accounts.filter((a) => a.kind === 'rev').map((a) => a.code)
  const otherCosts = accounts.filter((a) => a.kind !== 'rev' && a.code !== HOSTING).map((a) => a.code)
  const rate = (id: string, label: string, values: number[]): Row => ({ id, label, values, total: sum(values) / values.length, kind: 'rate' })
  const month = (v: number) => Array<number>(12).fill(v)
  return [
    {
      title: 'EUR/USD, US dollars per euro (12 months: the average)',
      rows: [
        rate('rate', 'Forecast rate', calc.detail.fx.rate),
        rate('rate-actual', 'Last actual rate (the reference)', month(ctx.fxActualRate)),
        ...(ctx.fxBudgetRate ? [rate('rate-budget', 'Budget rate (comparison only)', month(ctx.fxBudgetRate))] : []),
      ],
    },
    {
      title: 'North America subscription revenue',
      rows: [flow('na-usd', 'In US dollars, thousands', calc.detail.fx.naUsd), flow('na-eur', 'In euro at the forecast rate', calc.detail.fx.naEur)],
    },
    {
      title: 'From constant currency to the forecast',
      rows: [
        flow('ebitda-constant', 'EBITDA at constant currency', ebitdaOf(accounts, flat), true),
        flow('fx-revenue', '+ Currency effect on revenue', effect(revenue, 1)),
        flow('fx-hosting', '+ Currency effect on hosting cost', effect([HOSTING], -1)),
        flow('fx-other', '+ Currency effect on other costs that follow revenue', effect(otherCosts, -1)),
        flow('ebitda', 'EBITDA', scenario.series.ebitda, true),
      ],
    },
  ]
}
