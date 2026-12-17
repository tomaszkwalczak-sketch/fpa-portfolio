// The Scenarios page as plain functions (FORECAST_STUDIO.md section 5.5). The server calculates every number and writes every
// sentence of the cards, the compare table and the bridge; here they are only drawn and formatted.
import type { Bridge, Calc, CompareRow, Context } from '../api/types'
import { LINE_STYLE, legendEntry, type ChartLine, type LegendEntry, type LineKind } from '../charts/lines'
import { ARR_RATE_NOTE, formatEuroFull, formatEuroShort, formatInteger, formatPercent, formatSignedEuroShort, formatThousands, monthLabel } from '../format'
import { budgetName, budgetTip, chartSeries, lastBudgetMonth, publishedDate, type Metric } from '../home/model'

// ----------------------------------------------------------------------------- the chart of all scenarios

const OWN_KINDS: Record<string, LineKind> = { ai2: 'custom2', ai3: 'custom3', ai4: 'custom4', ai5: 'custom5' }
// by id, not by position, so removing one scenario does not repaint the others
const kindOf = (scenarioId: string): LineKind =>
  scenarioId === 'base' || scenarioId === 'up' || scenarioId === 'down' ? scenarioId : (OWN_KINDS[scenarioId] ?? 'custom')

/** Every line the chart has: actual, every scenario, the last official version and the Budget. */
export function scenarioLegend(ctx: Context, calc: Calc): LegendEntry[] {
  return [
    legendEntry('actual', 'actual', 'Actual'),
    ...calc.scenarios.map((s) => legendEntry(s.id, kindOf(s.id), s.name)),
    ...(ctx.lastPublished ? [legendEntry('published', 'published', `Last official · ${ctx.lastPublished.name}`)] : []),
    legendEntry('budget', 'budget', budgetName(ctx), budgetTip(ctx)),
  ]
}

/** The lines to draw. Figures are printed on the actuals and on the scenario shown on all pages (more would sit on top of each other). */
export function scenarioLines(ctx: Context, calc: Calc, metric: Metric, hidden: ReadonlySet<string>): ChartLine[] {
  // the same series Home draws; the forecast of each scenario takes the place of the draft's
  const of = (values: number[]) => chartSeries(ctx, values, metric)
  const fixed = of(calc.scenarios[0].series[metric])
  return scenarioLegend(ctx, calc)
    .filter((l) => !hidden.has(l.id))
    .map((l) => {
      const scenario = calc.scenarios.find((s) => s.id === l.id)
      const kind: LineKind = scenario ? kindOf(scenario.id) : (l.id as LineKind)
      const values = scenario ? of(scenario.series[metric]).forecast : l.id === 'actual' ? fixed.actual : l.id === 'budget' ? fixed.budget : fixed.published
      return {
        ...LINE_STYLE[kind],
        id: l.id,
        dot: kind,
        name: l.name,
        values,
        labelled: l.id === 'actual' || l.id === calc.selected,
        symbols: l.id === 'actual' || l.id === calc.selected,
        joined: l.id !== 'actual' && l.id !== 'budget',
      }
    })
}

export function scenarioChartNote(ctx: Context, calc: Calc, metric: Metric): string {
  const selected = calc.scenarios.find((s) => s.id === calc.selected) ?? calc.scenarios[0]
  const parts = [`Figures are printed on the actuals and on ${selected.name}, the scenario shown on all pages; hover for every line.`]
  const published = ctx.lastPublished
  if (published?.publishedAt) parts.push(`${published.name} was published ${publishedDate(published.publishedAt)}.`)
  const budgetEnd = lastBudgetMonth(ctx)
  if (budgetEnd) parts.push(`The Budget ends in ${monthLabel(budgetEnd)}.`)
  if (metric === 'arr') parts.push(`${ARR_RATE_NOTE}.`)
  return parts.join(' ')
}

// ----------------------------------------------------------------------------- cards and table

/** "+€452K vs Base", or "same as Base" when the difference would print as nothing. */
export function versusBase(value: number, base: number): { text: string; tone: 'up' | 'dn' | '' } {
  const change = value - base
  if (Math.abs(change) < 500) return { text: 'same as Base', tone: '' }
  return { text: `${formatSignedEuroShort(change)} vs Base`, tone: change > 0 ? 'up' : 'dn' }
}

/** A cell of the compare table: € thousands, per cent or people; a dash where there is nothing. */
export function cellText(kind: CompareRow['kind'], value: number | null): string {
  if (kind === 'head') return ''
  if (value === null) return '–'
  if (kind === 'pct') return formatPercent(value)
  return kind === 'count' ? formatInteger(value) : formatThousands(value)
}

// ----------------------------------------------------------------------------- the bridge

/** +€627,576, −€76,425, €0 (the bridge table, to the euro). */
export const signedEuro = (value: number) => `${value > 0 ? '+' : ''}${formatEuroFull(value)}`

export interface WaterfallBar {
  name: string
  low: number
  high: number
  kind: 'total' | 'up' | 'down' | 'flat'
  label: string
}

export interface BridgeRow {
  name: string
  label: string
  kind: WaterfallBar['kind']
  /** Where the bar starts and how wide it is, in percent of the whole scale (the lowest bar bottom to the highest bar top, zero included). */
  left: number
  width: number
}

/** The waterfall as rows for a phone: the same bars on one shared scale, each at least a sliver wide so that a small step can be seen. */
export function bridgeRows(bars: WaterfallBar[]): BridgeRow[] {
  if (bars.length === 0) return []
  const low = Math.min(0, ...bars.map((b) => b.low))
  const span = Math.max(...bars.map((b) => b.high)) - low || 1
  return bars.map((b) => ({
    name: b.name.replace(/\n/g, ' '),
    label: b.label,
    kind: b.kind,
    left: ((b.low - low) / span) * 100,
    width: Math.max(((b.high - b.low) / span) * 100, 1),
  }))
}

const SHORT: Record<string, string> = { Subscriptions: 'Subs', 'Usage and overage': 'Usage', 'Professional services': 'Services' }

/** The bars of the waterfall: the From total, each step from where the last one ended, the To total. */
export function waterfall(bridge: Pick<Bridge, 'fromName' | 'toName' | 'fromValue' | 'toValue' | 'steps'>): WaterfallBar[] {
  if (bridge.fromValue === null || bridge.toValue === null) return []
  const total = (name: string, value: number): WaterfallBar => ({
    name,
    low: Math.min(0, value),
    high: Math.max(0, value),
    kind: 'total',
    label: formatEuroShort(value),
  })
  let running = bridge.fromValue
  const steps = bridge.steps.map((s): WaterfallBar => {
    const before = running
    running += s.amount
    return {
      name: SHORT[s.label] ?? s.label.replace(/^(Non-payroll|Suppliers) /, '$1\n'),
      low: Math.min(before, running),
      high: Math.max(before, running),
      kind: s.amount > 0 ? 'up' : s.amount < 0 ? 'down' : 'flat',
      label: formatSignedEuroShort(s.amount),
    }
  })
  return [total(bridge.fromName, bridge.fromValue), ...steps, total(bridge.toName, bridge.toValue)]
}
