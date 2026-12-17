// The Home table "FY26 actual vs FY27 outlook": the previous fiscal year (actual) next to the current one (the outlook), by fiscal quarter,
// with the two full-year columns and the comparison with the previous year and with the Budget. Pure functions, tested in fy.test.ts.
//
// The timeline is the actual months (the months of the previous fiscal year that the 12-month window does not hold, then the 12 actual
// months) followed by the 12 forecast months. Nothing names a month: the fiscal years come from the first forecast month. Every column is
// a complete fiscal quarter or a complete fiscal year. The quarter that holds the last actual month is one quarter (2A + 1F); when the
// as-of month is a September there is none. Every number is a sum of months the server sent or computed; this file only adds and compares.
import { fiscalGroups, fiscalOf, fiscalYearName, type FiscalGroup } from '../fiscal'
import { formatEuroShort, formatInteger, formatPercent, formatPoints, formatSignedEuroShort, formatSignedPercent, monthLabel } from '../format'

export type RowKind = 'flow' | 'pct' | 'stock'
type Maybe = (number | null)[]

export interface FySeries {
  revenue: Maybe
  cogs: Maybe
  ebitda: Maybe
  arr: Maybe
  headcount: Maybe
  cash: Maybe
}

export interface FyInput {
  actualMonths: string[] // the lead months, then the 12 actual months
  months: string[] // the 12 forecast months
  values: FySeries // one value per month of `actualMonths` then `months`
  budget: FySeries // the same positions; null where the Budget has no month (and for the months before the Budget starts)
}

export interface FyColumn {
  group: FiscalGroup
  shade: 'A' | 'M' | 'F' // actual, the quarter that holds both, forecast
  tip: string | null // only for the quarter that holds both: which months are actual and which are forecast
}

export interface FyChange {
  text: string // "+€1.2M", "+3pp", "+18"
  sub: string | null // the change in per cent, for amounts and balances
}

export interface FyRow {
  id: string
  label: string
  kind: RowKind
  values: number[] // one per column of `columns`
  prior: number // the previous fiscal year in total (a balance: its last month)
  current: number // the current fiscal year, the outlook (a balance: its last month)
  vsPrior: FyChange | null
  vsBudget: FyChange | null // null for a row the Budget has no value for
  format: (value: number) => string
}

export interface FyView {
  title: string // "FY26 actual vs FY27 outlook"
  priorName: string
  currentName: string
  columns: FyColumn[]
  spans: { actual: number; mixed: number; forecast: number }
  rows: FyRow[]
  /** The current fiscal year's months for the section title: "Oct 26 – Sep 27", and how many are actual and how many forecast. */
  range: string
  counts: { actual: number; forecast: number }
  /** The month each fiscal year ends in ("Sep 26", "Sep 27"): the date of its balances. */
  ends: { prior: string; current: string }
  tips: { prior: string; current: string; vsPrior: string; vsBudget: string }
}

const MINUS = '−'
const sumOf = (values: Maybe, at: number[]): number | null => {
  let total = 0
  for (const i of at) {
    const v = values[i]
    if (v === null || v === undefined) return null
    total += v
  }
  return total
}
const endOf = (values: Maybe, at: number[]): number | null => values[at[at.length - 1]] ?? null
const ratio = (top: number | null, bottom: number | null) => (top === null || bottom === null ? null : bottom ? (top / bottom) * 100 : 0)
const minus = (a: number | null, b: number | null) => (a === null || b === null ? null : a - b)
const signedCount = (v: number) => (Math.round(v) === 0 ? '0' : `${v > 0 ? '+' : MINUS}${formatInteger(Math.abs(v))}`)

interface Spec {
  id: string
  label: string
  kind: RowKind
  unit: 'eur' | 'count'
  of: (s: FySeries, at: number[]) => number | null
  format: (value: number) => string
}

const SPECS: Spec[] = [
  { id: 'revenue', label: 'Revenue', kind: 'flow', unit: 'eur', of: (s, at) => sumOf(s.revenue, at), format: formatEuroShort },
  {
    id: 'gm',
    label: 'Gross margin',
    kind: 'pct',
    unit: 'eur',
    of: (s, at) => ratio(minus(sumOf(s.revenue, at), sumOf(s.cogs, at)), sumOf(s.revenue, at)),
    format: (v) => formatPercent(v),
  },
  { id: 'ebitda', label: 'EBITDA', kind: 'flow', unit: 'eur', of: (s, at) => sumOf(s.ebitda, at), format: formatEuroShort },
  { id: 'em', label: 'EBITDA margin', kind: 'pct', unit: 'eur', of: (s, at) => ratio(sumOf(s.ebitda, at), sumOf(s.revenue, at)), format: (v) => formatPercent(v) },
  { id: 'arr', label: 'ARR, end of period', kind: 'stock', unit: 'eur', of: (s, at) => endOf(s.arr, at), format: formatEuroShort },
  { id: 'hc', label: 'Headcount, end of period', kind: 'stock', unit: 'count', of: (s, at) => endOf(s.headcount, at), format: formatInteger },
  { id: 'cash', label: 'Cash, end of period', kind: 'stock', unit: 'eur', of: (s, at) => endOf(s.cash, at), format: formatEuroShort },
]

/** The change from `other` to `current`: an amount and its per cent, or points for a margin. null when either side has no value. */
function change(spec: Spec, current: number | null, other: number | null): FyChange | null {
  if (current === null || other === null) return null
  const delta = current - other
  if (spec.kind === 'pct') return { text: formatPoints(delta), sub: null }
  const percent = other ? (delta / Math.abs(other)) * 100 : null
  return { text: spec.unit === 'count' ? signedCount(delta) : formatSignedEuroShort(delta), sub: percent === null ? null : formatSignedPercent(percent) }
}

/** "(2 actual + 10 forecast months)" for the title of the fiscal-year section. */
export function monthsNote(counts: { actual: number; forecast: number }): string {
  const parts = [counts.actual > 0 ? `${counts.actual} actual` : null, counts.forecast > 0 ? `${counts.forecast} forecast` : null].filter(Boolean)
  return `(${parts.join(' + ')} months)`
}

const span = (months: string[]) => (months.length === 1 ? monthLabel(months[0]) : `${monthLabel(months[0])} – ${monthLabel(months[months.length - 1])}`)

/** The table, or null when the months of the two fiscal years are not all there (the page then says so). */
export function fyView(input: FyInput): FyView | null {
  const all = [...input.actualMonths, ...input.months]
  const current = fiscalOf(input.months[0]).fy
  const prior = (current + 99) % 100
  const groups = fiscalGroups(input.actualMonths, input.months).filter((g) => g.fy === current || g.fy === prior)
  const priorAt = groups.filter((g) => g.fy === prior).flatMap((g) => g.positions)
  const currentAt = groups.filter((g) => g.fy === current).flatMap((g) => g.positions)
  if (priorAt.length !== 12 || currentAt.length !== 12 || groups.length !== 8 || !groups.every((g) => g.complete)) return null
  if (Object.values(input.values).some((v) => v.length !== all.length)) return null

  const nActual = input.actualMonths.length
  const columns: FyColumn[] = groups.map((group) => {
    const shade = group.mixed ? 'M' : group.positions[0] < nActual ? 'A' : 'F'
    const actualOnes = group.positions.filter((p) => p < nActual).map((p) => monthLabel(all[p]))
    const forecastOnes = group.positions.filter((p) => p >= nActual).map((p) => monthLabel(all[p]))
    const end = monthLabel(all[group.positions[group.positions.length - 1]])
    const tip = group.mixed
      ? `${group.name} holds ${actualOnes.join(' and ')} (actual) and ${forecastOnes.join(' and ')} (forecast). Revenue and EBITDA add up all ${group.positions.length} months. ARR, headcount and cash are the ${end} forecast value.`
      : null
    return { group, shade, tip }
  })

  const rows: FyRow[] = SPECS.map((spec) => {
    const values = groups.map((g) => spec.of(input.values, g.positions) ?? 0)
    const priorValue = spec.of(input.values, priorAt) ?? 0
    const currentValue = spec.of(input.values, currentAt) ?? 0
    const budget = spec.of(input.budget, currentAt)
    return {
      id: spec.id,
      label: spec.label,
      kind: spec.kind,
      values,
      prior: priorValue,
      current: currentValue,
      vsPrior: change(spec, currentValue, priorValue),
      vsBudget: change(spec, currentValue, budget),
      format: spec.format,
    }
  })

  const priorName = fiscalYearName(all[priorAt[0]])
  const currentName = fiscalYearName(all[currentAt[0]])
  const sideOf = (at: number[]) => {
    const a = at.filter((p) => p < nActual).map((p) => all[p])
    const f = at.filter((p) => p >= nActual).map((p) => all[p])
    return [a.length ? `${span(a)} actual` : null, f.length ? `${span(f)} forecast` : null].filter(Boolean).join(' + ')
  }
  const priorEnd = monthLabel(all[priorAt[priorAt.length - 1]])
  const currentEnd = monthLabel(all[currentAt[currentAt.length - 1]])
  return {
    title: `${priorName} actual vs ${currentName} outlook`,
    priorName,
    currentName,
    columns,
    spans: {
      actual: columns.filter((c) => c.shade === 'A').length,
      mixed: columns.filter((c) => c.shade === 'M').length,
      forecast: columns.filter((c) => c.shade === 'F').length,
    },
    rows,
    range: span(currentAt.map((p) => all[p])),
    counts: { actual: currentAt.filter((p) => p < nActual).length, forecast: currentAt.filter((p) => p >= nActual).length },
    ends: { prior: priorEnd, current: currentEnd },
    tips: {
      prior: `${priorName} in total: ${sideOf(priorAt)}. The four quarter columns add up to it.`,
      current: `${currentName} outlook = its four quarter columns added up: ${sideOf(currentAt)}.`,
      vsPrior: `${currentName} outlook against the ${priorName} total, as an amount and in per cent; points for margins. For ARR, headcount and cash it compares the end of ${currentName} (${currentEnd}) with the end of ${priorName} (${priorEnd}).`,
      vsBudget: `${currentName} outlook against the ${currentName} Budget (${span(currentAt.map((p) => all[p]))}), as an amount and in per cent; points for margins. For ARR, headcount and cash it compares ${currentEnd}. A dash means the Budget has no value for that row.`,
    },
  }
}
