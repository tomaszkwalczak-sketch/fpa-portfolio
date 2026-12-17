// The P&L page's columns, folding, drill-down and comparison, worked out from the rows the API sent (pure functions, tested in
// model.test.ts). The same rules build the Excel workbook on the server (api/app/export.py), so a number on the screen and in the file agree.
import { fiscalGroups, type FiscalGroup } from '../fiscal'
import { monthLabel } from '../format'
import type { PlRow } from '../api/types'

export type Side = 'A' | 'F'
export type Shade = 'A' | 'F' | 'M' // actual, forecast, or a quarter that holds both ("mixed")

/**
 * The timeline is the actual months, then the forecast months. In the "next 12 months" view that is 12 + 12 (positions 0 to 11 are
 * actual, 12 to 23 forecast); in the fiscal-year view it is the months of one fiscal year (for example 2 actual + 10 forecast), so
 * every function that needs to know where the actual months end takes `nActual`.
 */
export const N = 12
export const sideOf = (position: number, nActual: number = N): Side => (position < nActual ? 'A' : 'F')

export interface Column {
  key: string
  side: Side // the header region it sits in: the side of its first month
  shade: Shade
  positions: number[] // the months it covers, on the timeline
  label: string
  folded: boolean // one column that stands for a group (shown as "Σ")
  group: number // the fiscal group it belongs to (position in `fiscalGroups`), -1 for the Σ of a whole side
}

export interface GroupHead {
  key: string // the fold key: "A", "F" (a side) or "G0", "G1".. (a fiscal group, in order)
  label: string // "FY27 Q1"
  sub: string | null // "2A + 1F" for a mixed quarter, "1 of 3 months" for a window edge
  span: number
  side: Side
  shade: Shade
  folded: boolean
  foldable: boolean // false for a quarter that a folded side has partly absorbed
}

/** Fold state is a set of keys: "A"/"F" folds a whole 12-month side, "G0".."G8" folds one fiscal group (quarter). */
export type Fold = ReadonlySet<string>

const shadeOf = (group: FiscalGroup, nActual: number): Shade => (group.mixed ? 'M' : sideOf(group.positions[0], nActual))

/**
 * The columns, in timeline order. Every month is in exactly one column:
 *  - a folded side (A or F) absorbs all of its months into one Σ column; it takes precedence over a quarter fold;
 *  - a quarter the side fold only partly absorbs (the mixed quarter) keeps its remaining months and has no fold button of its own;
 *  - otherwise a folded quarter is one Σ column (for the mixed quarter: Oct + Nov actual and Dec forecast together).
 */
export function columns(fold: Fold, actualMonths: string[], months: string[]): Column[] {
  const all = [...actualMonths, ...months]
  const n = actualMonths.length
  const out: Column[] = []
  const done = new Set<string>()
  fiscalGroups(actualMonths, months).forEach((group, g) => {
    const touched = group.positions.some((i) => fold.has(sideOf(i, n)))
    for (const i of group.positions) {
      const side = sideOf(i, n)
      if (fold.has(side)) {
        if (!done.has(side)) {
          done.add(side)
          const positions = side === 'A' ? [...Array(n).keys()] : [...Array(months.length).keys()].map((k) => k + n)
          out.push({ key: side, side, shade: side, positions, label: 'Σ', folded: true, group: -1 })
        }
      } else if (!touched && fold.has(`G${g}`)) {
        if (!done.has(`G${g}`)) {
          done.add(`G${g}`)
          out.push({ key: `G${g}`, side: sideOf(group.positions[0], n), shade: shadeOf(group, n), positions: group.positions, label: 'Σ', folded: true, group: g })
        }
      } else {
        out.push({ key: `m${i}`, side, shade: side, positions: [i], label: monthLabel(all[i]), folded: false, group: g })
      }
    }
  })
  return out
}

/** The two header rows above the month labels: the sides (the actual and the forecast months), and the fiscal quarters. */
export function heads(fold: Fold, actualMonths: string[], months: string[]) {
  const cols = columns(fold, actualMonths, months)
  const groups = fiscalGroups(actualMonths, months)
  const n = actualMonths.length
  const years: GroupHead[] = []
  for (const [side, list] of [
    ['A', actualMonths],
    ['F', months],
  ] as const) {
    if (list.length === 0) continue // a fiscal year that starts at the first forecast month has no actual side
    const label = `${side === 'A' ? 'Actual' : 'Forecast'} · ${monthLabel(list[0])} – ${monthLabel(list[list.length - 1])}`
    const span = cols.filter((c) => c.side === side).length
    years.push({ key: side, label, sub: null, span, side, shade: side, folded: fold.has(side), foldable: true })
  }
  // one head per run of columns that belong to the same group; the Σ of a whole side has an empty head
  const blocks: GroupHead[] = []
  for (const c of cols) {
    const last = blocks[blocks.length - 1]
    if (last && c.group >= 0 && last.key === `G${c.group}`) {
      last.span += 1
      continue
    }
    if (c.group < 0) {
      blocks.push({ key: c.key, label: '', sub: null, span: 1, side: c.side, shade: c.shade, folded: true, foldable: true })
      continue
    }
    const group = groups[c.group]
    const absorbed = group.positions.some((i) => fold.has(sideOf(i, n)))
    blocks.push({
      key: `G${c.group}`,
      label: group.name,
      sub: group.note,
      span: 1,
      side: c.side,
      shade: shadeOf(group, n),
      folded: c.folded,
      foldable: !absorbed,
    })
  }
  return { years, blocks }
}

export function toggle(fold: Fold, key: string): Set<string> {
  const next = new Set(fold)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  return next
}

// ----------------------------------------------------------------------------- values

export type RowIndex = Map<string, PlRow>
export const indexRows = (rows: PlRow[]): RowIndex => new Map(rows.map((r) => [r.id, r]))

const at = (row: PlRow, position: number, n: number) => (position < n ? row.actual[position] : row.forecast[position - n])
const add = (row: PlRow, positions: number[], n: number) => positions.reduce((total, i) => total + at(row, i, n), 0)
const addForecast = (values: number[], covered: number[]) => covered.reduce((total, i) => total + values[i], 0)
const addActual = (values: (number | null)[] | null | undefined, count: number) =>
  Array.from({ length: count }, (_, i) => values?.[i] ?? 0).reduce((total, v) => total + v, 0)

/** The positions of the forecast months on the timeline, and of the months the total column adds up: in the fiscal-year view
 * the whole year (its actual months too), in the next-12-months view the forecast months only. */
export const forecastPositions = (nActual: number, count: number) => [...Array(count).keys()].map((i) => i + nActual)
export const totalPositions = (mode: 'fy' | 'next12', nActual: number, count: number) =>
  mode === 'fy' ? [...Array(nActual + count).keys()] : forecastPositions(nActual, count)

/** An amount is the sum of its months. A ratio is the ratio of the sums of its two rows, so a folded margin is a real margin. */
export function cellValue(row: PlRow, by: RowIndex, positions: number[], nActual: number = N): number {
  if (row.kind === 'ratio' && row.ratio) {
    const num = by.get(row.ratio[0])
    const den = by.get(row.ratio[1])
    if (!num || !den) return 0
    const d = add(den, positions, nActual)
    return d ? (add(num, positions, nActual) / d) * 100 : 0
  }
  return add(row, positions, nActual)
}

export interface Variance {
  compared: number
  mine: number
  change: number // € for amounts, percentage points for ratios
  percent: number | null // null for ratios, and when the compared value is zero
  good: boolean | null // null: no change worth a colour
}

/**
 * This forecast against the compared version over the forecast months `covered` the comparison has. In the fiscal-year view the
 * first `actualCovered` actual months count as well (their compared values are `compareActual`), so the variance is for the whole year.
 * null when the comparison has no month.
 */
export function variance(row: PlRow, by: RowIndex, covered: number[], actualCovered = 0): Variance | null {
  if (!row.compare || covered.length === 0) return null
  const sum = (values: (number | null)[], list: number[]) => list.reduce((t, i) => t + (values[i] ?? 0), 0)
  let compared: number
  let mine: number
  if (row.kind === 'ratio' && row.ratio) {
    const num = by.get(row.ratio[0])
    const den = by.get(row.ratio[1])
    if (!num?.compare || !den?.compare) return null
    const theirsDen = sum(den.compare, covered) + addActual(den.compareActual, actualCovered)
    const theirsNum = sum(num.compare, covered) + addActual(num.compareActual, actualCovered)
    const mineDen = addForecast(den.forecast, covered) + addActual(den.actual, actualCovered)
    const mineNum = addForecast(num.forecast, covered) + addActual(num.actual, actualCovered)
    compared = theirsDen ? (theirsNum / theirsDen) * 100 : 0
    mine = mineDen ? (mineNum / mineDen) * 100 : 0
  } else {
    compared = sum(row.compare, covered) + addActual(row.compareActual, actualCovered)
    mine = addForecast(row.forecast, covered) + addActual(row.actual, actualCovered)
  }
  const change = mine - compared
  const tiny = row.kind === 'ratio' ? Math.abs(change) < 0.05 : Math.abs(change) < 500
  // higher is good for revenue and profit; for a cost, higher is bad
  const good = tiny ? null : row.kind === 'ratio' || !row.isCost ? change > 0 : change < 0
  return { compared, mine, change, percent: row.kind === 'ratio' || !compared ? null : (mine / compared - 1) * 100, good }
}

// ----------------------------------------------------------------------------- drill-down

export const DEFAULT_OPEN: Record<'fn' | 'type', string[]> = { fn: ['rev', 'opex'], type: ['pay', 'np'] }

/** The rows to show: a row is hidden while any of its ancestors is closed. */
export function visibleRows(rows: PlRow[], open: ReadonlySet<string>): PlRow[] {
  const by = indexRows(rows)
  return rows.filter((row) => {
    for (let parent = row.parent; parent; parent = by.get(parent)?.parent ?? null) {
      if (!open.has(parent)) return false
    }
    return true
  })
}

export const hasChildren = (rows: PlRow[], id: string) => rows.some((r) => r.parent === id)

/** Query parameters that make the Excel file open the way the screen looks (api/app/export.py reads `fold` and `open`). */
export function exportState(fold: Fold, open: ReadonlySet<string>) {
  return { fold: [...fold].sort().join(','), open: [...open].sort().join(',') }
}

/** A cell that can be clicked to see what it is made of: a forecast month of an account row, or of the revenue total. */
export const isDetailCell = (row: PlRow) => row.account !== null || row.id === 'rev'
export const cellKey = (row: PlRow, month: number) => `${row.account ?? row.id}|${month}`

/** The adjustments inside one clickable cell: those of its account, or for the Revenue total those of every revenue account. */
export function cellEffects(
  cells: Record<string, { id: number; amount: number }[]>,
  code: string,
  month: number,
  accounts: { code: string; kind: string }[],
): { account: string; id: number; amount: number }[] {
  const codes = code === 'rev' ? accounts.filter((a) => a.kind === 'rev').map((a) => a.code) : [code]
  return codes.flatMap((account) => (cells[`${account}|${month}`] ?? []).map((e) => ({ account, id: e.id, amount: e.amount })))
}
