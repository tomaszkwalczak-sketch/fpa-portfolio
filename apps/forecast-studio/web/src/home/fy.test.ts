import { describe, expect, it } from 'vitest'
import { fyView, monthsNote, type FyInput, type FySeries } from './fy'

// n month ends starting at the given year and month, like the dates the API sends
function monthsFrom(year: number, month: number, n: number): string[] {
  return Array.from({ length: n }, (_, i) => {
    const m = month - 1 + i
    const y = year + Math.floor(m / 12)
    const mm = (m % 12) + 1
    return `${y}-${String(mm).padStart(2, '0')}-${new Date(Date.UTC(y, mm, 0)).getUTCDate()}`
  })
}

const flat = (n: number, v: number) => Array<number>(n).fill(v)
const none = (n: number) => Array<number | null>(n).fill(null)

/**
 * Flat numbers, so every total can be checked by hand. `lead` actual months before the 12-month window, then 12 actual months, then 12 forecast
 * months. Actual: revenue 100K, cost of goods 30K, EBITDA 10K a month, ARR 1,000 + 10 a month, headcount 150, cash 1.0M.
 * Forecast: 110K, 30K, 20K, ARR 1,500 + 10 a month, headcount 165, cash 1.5M. Budget for the months from the start of the current fiscal year.
 */
function build(actualMonths: string[], months: string[], budgetFrom: number): FyInput {
  const a = actualMonths.length
  const series = (actual: (i: number) => number, forecast: (k: number) => number): number[] => [
    ...Array.from({ length: a }, (_, i) => actual(i)),
    ...Array.from({ length: 12 }, (_, k) => forecast(k)),
  ]
  const values: FySeries = {
    revenue: flat(a, 100_000).concat(flat(12, 110_000)),
    cogs: flat(a, 30_000).concat(flat(12, 30_000)),
    ebitda: flat(a, 10_000).concat(flat(12, 20_000)),
    arr: series((i) => 1_000 + 10 * i, (k) => 1_500 + 10 * k),
    headcount: flat(a, 150).concat(flat(12, 165)),
    cash: flat(a, 1_000_000).concat(flat(12, 1_500_000)),
  }
  const total = a + 12
  const budgeted = (v: number) => [...none(budgetFrom), ...flat(total - budgetFrom, v)]
  return {
    actualMonths,
    months,
    values,
    budget: { revenue: budgeted(105_000), cogs: budgeted(30_000), ebitda: budgeted(15_000), arr: budgeted(2_000), headcount: none(total), cash: budgeted(1_800_000) },
  }
}

// as of Nov-26: the window is Dec 25 to Nov 26 and Dec 26 to Nov 27; the previous fiscal year starts in Oct 25, so two lead months are read
const novActual = monthsFrom(2025, 10, 14) // Oct 25 to Nov 26
const novForecast = monthsFrom(2026, 12, 12) // Dec 26 to Nov 27
// as of Sep-26: the fiscal year just closed; no lead months
const sepActual = monthsFrom(2025, 10, 12)
const sepForecast = monthsFrom(2026, 10, 12)

const nov = fyView(build(novActual, novForecast, 12))! // the budget starts at Oct 26, position 12
const sep = fyView(build(sepActual, sepForecast, 12))!
const row = (v: NonNullable<typeof nov>, id: string) => v.rows.find((r) => r.id === id)!

describe('the months note of the fiscal-year section', () => {
  it('counts actual and forecast months, and leaves a count out when it is zero', () => {
    expect(monthsNote({ actual: 2, forecast: 10 })).toBe('(2 actual + 10 forecast months)')
    expect(monthsNote({ actual: 0, forecast: 12 })).toBe('(12 forecast months)')
  })
})

describe('fiscal-year view, as of Nov-26', () => {
  it('has the previous year by quarter, the current quarter with actual and forecast months, and the forecast quarters', () => {
    expect(nov.title).toBe('FY26 actual vs FY27 outlook')
    expect(nov.columns.map((c) => c.group.name)).toEqual(['FY26 Q1', 'FY26 Q2', 'FY26 Q3', 'FY26 Q4', 'FY27 Q1', 'FY27 Q2', 'FY27 Q3', 'FY27 Q4'])
    expect(nov.columns.map((c) => c.shade)).toEqual(['A', 'A', 'A', 'A', 'M', 'F', 'F', 'F'])
    expect(nov.columns.map((c) => c.group.note)).toEqual([null, null, null, null, '2A + 1F', null, null, null])
    expect(nov.spans).toEqual({ actual: 4, mixed: 1, forecast: 3 })
    expect(nov.rows.map((r) => r.id)).toEqual(['revenue', 'gm', 'ebitda', 'em', 'arr', 'hc', 'cash'])
    expect(nov.rows.every((r) => r.values.length === 8)).toBe(true)
  })
  it('says which months the current fiscal year has, how many are actual, and the month its balances are dated', () => {
    expect(nov.range).toBe('Oct 26 – Sep 27')
    expect(nov.counts).toEqual({ actual: 2, forecast: 10 })
    expect(nov.ends).toEqual({ prior: 'Sep 26', current: 'Sep 27' })
    expect(sep.counts).toEqual({ actual: 0, forecast: 12 })
    expect(sep.ends.current).toBe('Sep 27')
  })
  it('takes the months of the previous fiscal year that the window does not hold (Oct 25 and Nov 25)', () => {
    // FY26 Q1 is Oct, Nov, Dec 25: two lead months and the first window month, all actual
    expect(row(nov, 'revenue').values[0]).toBe(300_000)
    expect(row(nov, 'revenue').prior).toBe(1_200_000)
  })
  it('makes the current quarter two actual months plus one forecast month, and its balances the forecast value of Dec 26', () => {
    expect(row(nov, 'revenue').values[4]).toBe(100_000 + 100_000 + 110_000)
    expect(row(nov, 'ebitda').values[4]).toBe(10_000 + 10_000 + 20_000)
    expect(row(nov, 'arr').values[4]).toBe(1_500) // Dec 26 is the first forecast month
    expect(row(nov, 'hc').values[4]).toBe(165)
    expect(row(nov, 'cash').values[4]).toBe(1_500_000)
    expect(nov.columns[4].tip).toBe(
      'FY27 Q1 holds Oct 26 and Nov 26 (actual) and Dec 26 (forecast). Revenue and EBITDA add up all 3 months. ARR, headcount and cash are the Dec 26 forecast value.',
    )
  })
  it('FY27 outlook is the sum of its four quarter columns, FY26 total the sum of its four', () => {
    const wobble = (n: number, seed: number) => Array.from({ length: n }, (_, i) => 100_000 + ((i * 7 + seed) % 13) * 1_000)
    const input = build(novActual, novForecast, 12)
    const withWobble = { ...input, values: { ...input.values, revenue: wobble(26, 3), ebitda: wobble(26, 5) } }
    const view = fyView(withWobble)!
    for (const id of ['revenue', 'ebitda']) {
      const r = row(view, id)
      expect(r.prior).toBe(r.values.slice(0, 4).reduce((t, v) => t + v, 0))
      expect(r.current).toBe(r.values.slice(4).reduce((t, v) => t + v, 0))
    }
    // and each is the plain sum of the months the year holds (positions 0..11 and 12..23)
    const rev = wobble(26, 3)
    expect(row(view, 'revenue').current).toBe(rev.slice(12, 24).reduce((t, v) => t + v, 0))
    expect(row(view, 'revenue').prior).toBe(rev.slice(0, 12).reduce((t, v) => t + v, 0))
  })
  it('recomputes margins from the totals and takes the last month for balances', () => {
    expect(row(nov, 'gm').values[0]).toBeCloseTo(70)
    expect(row(nov, 'gm').values[4]).toBeCloseTo(((310_000 - 90_000) / 310_000) * 100)
    expect(row(nov, 'gm').current).toBeCloseTo(((1_300_000 - 360_000) / 1_300_000) * 100)
    expect(row(nov, 'em').prior).toBeCloseTo(10)
    expect(row(nov, 'arr').prior).toBe(1_110) // Sep 26: position 11 of the actual months
    expect(row(nov, 'arr').current).toBe(1_590) // Sep 27: the tenth forecast month
    expect(row(nov, 'cash').current).toBe(1_500_000)
  })
  it('compares FY27 with FY26 as an amount and per cent, in points for margins, end against end for balances', () => {
    expect(row(nov, 'revenue').vsPrior).toEqual({ text: '+€100K', sub: '+8.3%' }) // 1.3M against 1.2M
    expect(row(nov, 'gm').vsPrior).toEqual({ text: '+2.3pp', sub: null })
    expect(row(nov, 'arr').vsPrior).toEqual({ text: '+€480', sub: '+43.2%' })
    expect(row(nov, 'hc').vsPrior).toEqual({ text: '+15', sub: '+10.0%' })
  })
  it('compares FY27 with the Budget, and leaves a dash for a row the Budget has no value for', () => {
    expect(row(nov, 'revenue').vsBudget).toEqual({ text: '+€40K', sub: '+3.2%' }) // 1.3M against 12 x 105K
    expect(row(nov, 'ebitda').vsBudget).toEqual({ text: '+€40K', sub: '+22.2%' }) // 220K (2 x 10K actual + 10 x 20K forecast) against 12 x 15K
    expect(row(nov, 'arr').vsBudget).toEqual({ text: '−€410', sub: '−20.5%' }) // 1,590 against 2,000
    expect(row(nov, 'cash').vsBudget).toEqual({ text: '−€300K', sub: '−16.7%' }) // 1.5M against 1.8M
    expect(row(nov, 'hc').vsBudget).toBeNull()
  })
  it('names its months from the data', () => {
    expect(nov.tips.prior).toContain('Oct 25 – Sep 26 actual')
    expect(nov.tips.current).toContain('Oct 26 – Nov 26 actual + Dec 26 – Sep 27 forecast')
    expect(nov.tips.vsPrior).toContain('end of FY27 (Sep 27) with the end of FY26 (Sep 26)')
    expect(nov.tips.vsBudget).toContain('Oct 26 – Sep 27')
  })
})

describe('fiscal-year view, as of Sep-26 (the fiscal year is closed)', () => {
  it('shows FY26 actual against FY27 forecast: eight whole quarters, no current quarter', () => {
    expect(sep.title).toBe('FY26 actual vs FY27 outlook')
    expect(sep.columns.map((c) => c.shade)).toEqual(['A', 'A', 'A', 'A', 'F', 'F', 'F', 'F'])
    expect(sep.columns.every((c) => c.tip === null && c.group.note === null)).toBe(true)
    expect(sep.spans).toEqual({ actual: 4, mixed: 0, forecast: 4 })
    expect(row(sep, 'revenue').values).toEqual([300_000, 300_000, 300_000, 300_000, 330_000, 330_000, 330_000, 330_000])
    expect(row(sep, 'revenue').prior).toBe(1_200_000)
    expect(row(sep, 'revenue').current).toBe(1_320_000)
    expect(sep.tips.current).toContain('Oct 26 – Sep 27 forecast')
  })
})

describe('fiscal-year view, when months are missing', () => {
  it('returns nothing when the months before the window are missing, instead of a wrong total', () => {
    const noLead = build(monthsFrom(2025, 12, 12), novForecast, 10) // as of Nov-26 but without Oct 25 and Nov 25
    expect(fyView(noLead)).toBeNull()
  })
})
