// The Cash page as plain functions (FORECAST_STUDIO.md section 5.6). The server calculates every number, writes the assumption tags
// and the covenant cells; here they are only drawn and formatted.
import type { Calc, Cash, Context } from '../api/types'
import { LINE_STYLE, legendEntry, type ChartLine, type LegendEntry } from '../charts/lines'
import { formatEuroShort, formatPercent, formatSignedEuroShort, monthLabel } from '../format'
import { scenarioLegend, scenarioLines, waterfall, type WaterfallBar } from '../scenarios/model'
import { kpiTips } from './tips'

export interface CashTile {
  id: 'today' | 'lowest' | 'end' | 'fcf' | 'conversion' | 'headroom'
  label: string
  value: string
  sub: string
  tone: 'up' | 'dn' | ''
  tip: string
}

/** The six figures at the top. */
export function cashTiles(cash: Cash): CashTile[] {
  const k = cash.kpis
  const tips = kpiTips(cash)
  const month = (i: number) => monthLabel(cash.months[i])
  const last = month(cash.months.length - 1)
  const against = (now: number, then: number | null): { text: string; tone: CashTile['tone'] } => {
    if (then === null || k.publishedName === null) return { text: 'no official figure to compare with', tone: '' }
    const change = now - then
    if (Math.abs(change) < 500) return { text: `same as ${k.publishedName}`, tone: '' }
    return { text: `${formatSignedEuroShort(change)} vs ${k.publishedName}`, tone: change > 0 ? 'up' : 'dn' }
  }
  const end = against(k.end, k.publishedEnd)
  const fcf = against(k.fcf, k.publishedFcf)
  return [
    { id: 'today', label: 'Cash today', value: formatEuroShort(k.today), sub: `end of ${monthLabel(cash.asOf)} (actual)`, tone: '', tip: tips.today },
    {
      id: 'lowest',
      label: 'Lowest cash point',
      value: formatEuroShort(k.lowest),
      sub: `in ${month(k.lowestMonth)}`,
      tone: k.lowest < cash.minLiquidity ? 'dn' : '',
      tip: tips.lowest,
    },
    { id: 'end', label: `Cash at ${last}`, value: formatEuroShort(k.end), sub: end.text, tone: end.tone, tip: tips.end },
    {
      id: 'fcf',
      label: k.fcf < 0 ? 'Cash burn before interest' : 'Free cash flow before interest',
      value: formatEuroShort(Math.abs(k.fcf)),
      sub: fcf.text,
      tone: fcf.tone,
      tip: tips.fcf,
    },
    {
      id: 'conversion',
      label: 'Cash conversion',
      value: k.conversion === null ? '–' : formatPercent(k.conversion, 0),
      sub: k.conversion === null ? 'no positive EBITDA to measure against' : `of ${formatEuroShort(k.ebitda)} EBITDA`,
      tone: '',
      tip: tips.conversion,
    },
    {
      id: 'headroom',
      label: 'Headroom over minimum liquidity',
      value: k.headroomText,
      sub: `in ${month(k.headroomMonth)}${k.headroomTested ? '' : ', after the last test date'}`,
      tone: k.headroom < 0 ? 'dn' : '',
      tip: tips.headroom,
    },
  ]
}

// ----------------------------------------------------------------------------- the chart: the Scenarios chart on cash, plus the limit

const limitName = (limit: number) => `Minimum liquidity ${formatEuroShort(limit)}`

export function cashLegend(ctx: Context, calc: Calc, limit: number): LegendEntry[] {
  return [...scenarioLegend(ctx, calc), legendEntry('limit', 'limit', limitName(limit))]
}

export function cashLines(ctx: Context, calc: Calc, limit: number, hidden: ReadonlySet<string>): ChartLine[] {
  const lines = scenarioLines(ctx, calc, 'cash', hidden)
  if (hidden.has('limit')) return lines
  const months = ctx.histMonths.length + ctx.months.length
  return [
    ...lines,
    {
      ...LINE_STYLE.limit,
      id: 'limit',
      dot: 'limit',
      name: limitName(limit),
      values: Array.from({ length: months }, () => limit),
      labelled: false,
      symbols: false,
      joined: false,
    },
  ]
}

// ----------------------------------------------------------------------------- the waterfall

export function cashWaterfall(cash: Cash): WaterfallBar[] {
  const w = cash.waterfall
  return waterfall({ fromName: 'Opening', toName: 'Closing', fromValue: w.fromValue, toValue: w.toValue, steps: w.steps })
}
