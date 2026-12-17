// What the Home page shows, worked out from what the API sent. Pure functions: no fetching, no React (tested in model.test.ts).
// Every number is computed by the server; this file only compares, adds and formats what it was given.
import {
  ARR_RATE_TIP,
  FCF_POWER_BI,
  arrRateNote,
  formatEuroShort,
  formatPercent,
  formatSignedEuroShort,
  formatSignedPercent,
  monthLabel,
  dayLabel,
  scenarioPhrase,
} from '../format'
import { inSentence } from '../app/view'
import type { Context, Kpis } from '../api/types'
import { fiscalYearName, isQuarterEnd } from '../fiscal'
import { LINE_STYLE, legendEntry, type ChartLine, type LegendEntry } from '../charts/lines'

export type Tone = 'up' | 'dn' | 'amb' | ''

export interface Tile {
  id: string
  label: string
  value: string
  sub: string
  tone: Tone
  tip?: string
  /** A second line under the comparison. */
  note?: string
}

/** Favourable change is green, unfavourable red (higher is good for every Home tile). */
export function toneOf(change: number, tolerance = 1): Tone {
  if (Math.abs(change) < tolerance) return ''
  return change > 0 ? 'up' : 'dn'
}

/** `none` is what a tile says when there is no official forecast to compare with. */
export function tiles(kpis: Kpis, ctx: Context, months: string[], none = 'no official forecast to compare with'): Tile[] {
  const lp = ctx.lastPublished?.kpis ?? null
  const name = ctx.lastPublished?.name ?? ''
  const last = monthLabel(months[months.length - 1])
  const versus = (now: number, then: number | undefined, kind: 'pct' | 'eur') =>
    then === undefined || lp === null
      ? { text: none, tone: '' as Tone }
      : kind === 'pct'
        ? { text: `${formatSignedPercent(then ? (now / then - 1) * 100 : 0)} vs ${name}`, tone: toneOf(now - then) }
        : { text: `${formatSignedEuroShort(now - then)} vs ${name}`, tone: toneOf(now - then) }

  const revenue = versus(kpis.revenue, lp?.revenue, 'pct')
  const ebitda = versus(kpis.ebitda, lp?.ebitda, 'eur')
  const arr = versus(kpis.arrEnd, lp?.arrEnd, 'eur')
  const cash = versus(kpis.cashEnd, lp?.cashEnd, 'eur')
  const burning = kpis.fcf < 0
  return [
    { id: 'revenue', label: 'Revenue', value: formatEuroShort(kpis.revenue), sub: revenue.text, tone: revenue.tone },
    {
      id: 'ebitda',
      label: 'EBITDA',
      value: formatEuroShort(kpis.ebitda),
      sub: `${formatPercent(kpis.ebitdaMargin)} margin${lp ? ` · ${ebitda.text}` : ''}`,
      tone: ebitda.tone,
    },
    {
      id: 'arr',
      label: `ARR at ${last}`,
      value: formatEuroShort(kpis.arrEnd),
      sub: arr.text,
      tone: arr.tone,
      note: arrRateNote(ctx.histMonths[ctx.histMonths.length - 1]),
      tip: ARR_RATE_TIP,
    },
    {
      id: 'lowest',
      label: 'Lowest cash point',
      value: formatEuroShort(kpis.lowestCash),
      sub: `in ${monthLabel(months[kpis.lowestCashMonth])}`,
      tone: kpis.lowestCash < 0 ? 'dn' : '',
      tip: 'The lowest month-end cash balance in the next 12 months, and the month it happens. Annual upfront billing makes cash peak in January and dip before it.',
    },
    { id: 'cash', label: `Cash at ${last}`, value: formatEuroShort(kpis.cashEnd), sub: cash.text, tone: cash.tone },
    burning
      ? {
          id: 'fcf',
          label: 'Cash burn before interest',
          value: formatEuroShort(-kpis.fcf),
          sub: 'next 12 months · cash goes out faster than it comes in',
          tone: 'dn',
          tip: `Cash used after operating costs, working capital, taxes and capex, before interest. This tile switches to free cash flow when it turns positive.\n${FCF_POWER_BI}`,
        }
      : {
          id: 'fcf',
          label: 'Free cash flow before interest',
          value: formatEuroShort(kpis.fcf),
          sub: `next 12 months${kpis.fcfPctOfEbitda === null ? '' : ` · ${formatPercent(kpis.fcfPctOfEbitda, 0)} of EBITDA`}`,
          tone: '',
          tip: `Cash generated after operating costs, working capital, taxes and capex, before interest. If it turns negative, this tile switches to cash burn.\n${FCF_POWER_BI}`,
        },
  ]
}

// ----------------------------------------------------------------------------- chart

export type Metric = 'revenue' | 'arr' | 'ebitda' | 'cash'
export const METRICS: { id: Metric; label: string; flow: boolean }[] = [
  { id: 'revenue', label: 'Revenue', flow: true },
  { id: 'arr', label: 'ARR', flow: false },
  { id: 'ebitda', label: 'EBITDA', flow: true },
  { id: 'cash', label: 'Cash balance', flow: false },
]

export interface Chip {
  months: number
  change: number
  percent: number
}

/** Change of the value 1, 3, 6 and 12 months ahead against the last actual month (for balances: the last actual balance). */
export function chips(actual: (number | null)[], forecast: number[]): Chip[] {
  const base = actual[actual.length - 1]
  if (base === null || base === undefined) return []
  return [1, 3, 6, 12].map((months) => {
    const value = forecast[months - 1]
    return { months, change: value - base, percent: base ? (value / base - 1) * 100 : 0 }
  })
}

export interface ChartSeries {
  months: string[] // 24 month labels
  actual: (number | null)[]
  forecast: (number | null)[]
  budget: (number | null)[]
  published: (number | null)[]
  /** Positions (0..23) that get a data label: the last month of each fiscal quarter (Dec, Mar, Jun, Sep). */
  labelAt: number[]
}

export function chartSeries(ctx: Context, forecast: number[], metric: Metric): ChartSeries {
  const actual = ctx.actual.series[metric]
  const gap = Array<null>(11).fill(null)
  const join = actual[actual.length - 1]
  const allMonths = [...ctx.histMonths, ...ctx.months]
  return {
    months: allMonths.map(monthLabel),
    actual: [...actual, ...Array<null>(12).fill(null)],
    // the dashed line starts at the last actual month so it joins the solid one
    forecast: [...gap, join, ...forecast],
    budget: ctx.budget.series[metric],
    published: ctx.lastPublished ? [...gap, join, ...ctx.lastPublished.series[metric]] : [],
    labelAt: allMonths.flatMap((month, i) => (isQuarterEnd(month) ? [i] : [])),
  }
}

// ----------------------------------------------------------------------------- the legend and the line under the chart

export interface LegendItem extends LegendEntry {
  id: 'actual' | 'draft' | 'published' | 'budget'
}

/** The last month the budget has a value for (the end of its fiscal year), as an ISO date, or null when it has none. */
export function lastBudgetMonth(ctx: Context): string | null {
  const values = ctx.budget.series.revenue
  const all = [...ctx.histMonths, ...ctx.months]
  for (let i = Math.min(values.length, all.length) - 1; i >= 0; i--) {
    if (values[i] !== null && values[i] !== undefined) return all[i]
  }
  return null
}

/** The first month the budget has a value for (the start of its first fiscal year in the window), or null when it has none. */
export function firstBudgetMonth(ctx: Context): string | null {
  const values = ctx.budget.series.revenue
  const all = [...ctx.histMonths, ...ctx.months]
  for (let i = 0; i < Math.min(values.length, all.length); i++) {
    if (values[i] !== null && values[i] !== undefined) return all[i]
  }
  return null
}

/** "Budget FY26–FY27": the budget years the line really covers, from the data (never a fixed year). */
export function budgetName(ctx: Context): string {
  const first = firstBudgetMonth(ctx)
  const last = lastBudgetMonth(ctx)
  if (!first || !last) return ctx.budget.name
  const [a, b] = [fiscalYearName(first), fiscalYearName(last)]
  return a === b ? `${ctx.budget.name} ${b}` : `${ctx.budget.name} ${a}–${b}`
}

/** The tooltip of the Budget legend entry when the line stops before the end of the window ("ends Sep 27: no FY28 budget yet"). */
export function budgetTip(ctx: Context): string | undefined {
  const last = lastBudgetMonth(ctx)
  const all = [...ctx.histMonths, ...ctx.months]
  const at = last ? all.indexOf(last) : -1
  if (at < 0 || at === all.length - 1) return undefined
  return `The ${ctx.budget.name} line ends in ${monthLabel(last as string)}: there is no ${fiscalYearName(all[at + 1])} budget yet.`
}

/** Where a fiscal year starts on the 24-month timeline (October), so a chart can mark the boundary. The very first month is not a boundary. */
export function fiscalStarts(ctx: Context): { at: number; name: string }[] {
  return [...ctx.histMonths, ...ctx.months].flatMap((month, i) => (i > 0 && month.slice(5, 7) === '10' ? [{ at: i, name: fiscalYearName(month) }] : []))
}

/** The four legend entries. Names come from the data: the draft label and scenario, the last official version, the budget years. */
export function chartLegend(ctx: Context, scenarioName: string): LegendItem[] {
  const names: Record<LegendItem['id'], string | null> = {
    actual: 'Actual',
    draft: `${ctx.draftLabel} · ${scenarioName}`,
    published: ctx.lastPublished ? `Last official · ${ctx.lastPublished.name}` : null,
    budget: budgetName(ctx),
  }
  return (Object.keys(names) as LegendItem['id'][]).flatMap((id) => {
    const name = names[id]
    return name === null ? [] : [{ ...legendEntry(id, id, name, id === 'budget' ? budgetTip(ctx) : undefined), id }]
  })
}

/** The lines Home draws: those of the legend that the visitor has not switched off. */
export function homeLines(series: ChartSeries, legend: LegendItem[], hidden: ReadonlySet<string>): ChartLine[] {
  const values = { actual: series.actual, draft: series.forecast, budget: series.budget, published: series.published }
  return legend
    .filter((l) => !hidden.has(l.id))
    .map((l) => ({
      ...LINE_STYLE[l.id],
      id: l.id,
      dot: l.id,
      name: l.name,
      values: values[l.id],
      labelled: l.id === 'actual' || l.id === 'draft',
      symbols: l.id === 'actual' || l.id === 'draft',
      joined: l.id === 'draft' || l.id === 'published',
    }))
}

/** "Nov-26" for the line under the chart (the way the owner reads it); the tables use "Nov 26". */
const dashMonth = (isoDate: string) => monthLabel(isoDate).replace(' ', '-')

/** "6 Dec 2026" from an ISO time stamp (UTC). */
export function publishedDate(isoTime: string): string {
  const d = new Date(isoTime)
  if (Number.isNaN(d.getTime())) return isoTime
  return dayLabel(d)
}

/** The line under the title of the first section: the scenario, and what the changes are measured against.
 *  `none` is what to say when the last official forecast is the version on screen (it is not compared with itself). */
export function homeSubtitle(scenarioName: string, published: Context['lastPublished'], none?: string): string {
  const scenario = scenarioPhrase(scenarioName)
  if (none) return `${scenario} · ${none}`
  if (!published) return `${scenario} · no official forecast to compare with yet`
  const when = published.publishedAt ? `published ${publishedDate(published.publishedAt)}` : 'publication date not recorded'
  if (!published.kpis) {
    return `${scenario} · the latest official forecast, ${published.name} (${when}), covers other months, so there is nothing to compare with`
  }
  return `${scenario} · compared with ${published.name}, the latest official forecast (${when}) for the same 12 months`
}

/** One line that says what the purple, blue and grey lines are. Dates and months come from the data. */
export function chartNote(ctx: Context): string {
  const budgetEnd = lastBudgetMonth(ctx)
  const published = ctx.lastPublished
  const purple = published
    ? `Purple = the last official forecast (published ${published.publishedAt ? publishedDate(published.publishedAt) : 'date not recorded'}, actuals to ${dashMonth(published.asOf)}).`
    : 'There is no official forecast to compare with yet.'
  const budget = budgetEnd
    ? Number(budgetEnd.slice(5, 7)) === 9
      ? ` Budget ends at the fiscal year end (${dashMonth(budgetEnd)}).`
      : ` Budget ends in ${dashMonth(budgetEnd)}.`
    : ''
  return `${purple} Blue = ${inSentence(ctx.draftLabel)}.${budget}`
}

// ----------------------------------------------------------------------------- steps

export const STEPS = [
  { id: 'baseline', label: 'Baseline' },
  { id: 'drivers', label: 'Drivers' },
  { id: 'adjust', label: 'Adjustments' },
  { id: 'scenarios', label: 'Scenarios' },
  { id: 'cash', label: 'Cash' },
  { id: 'pl', label: 'P&L' },
  { id: 'publish', label: 'Publish' },
] as const

/** The first step the visitor has not opened yet, or null when all are done. */
export function nextStep(done: string[]) {
  return STEPS.find((s) => !done.includes(s.id)) ?? null
}
