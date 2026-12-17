import { describe, expect, it } from 'vitest'
import { fiscalGroups, fiscalOf, fiscalYearName, isQuarterEnd } from './fiscal'

// 12 month ends starting at the given year and month, like the dates the API sends
function months(year: number, month: number): string[] {
  return Array.from({ length: 12 }, (_, i) => {
    const m = month - 1 + i
    const y = year + Math.floor(m / 12)
    const mm = (m % 12) + 1
    const last = new Date(Date.UTC(y, mm, 0)).getUTCDate()
    return `${y}-${String(mm).padStart(2, '0')}-${last}`
  })
}

describe('fiscal quarters (fiscal year October to September, as in Power BI)', () => {
  it('names the fiscal year after the year it ends in and starts Q1 in October', () => {
    expect(fiscalOf('2026-10-31')).toEqual({ fy: 27, q: 1 })
    expect(fiscalOf('2026-12-31')).toEqual({ fy: 27, q: 1 })
    expect(fiscalOf('2027-01-31')).toEqual({ fy: 27, q: 2 })
    expect(fiscalOf('2027-09-30')).toEqual({ fy: 27, q: 4 })
    expect(fiscalOf('2027-10-31')).toEqual({ fy: 28, q: 1 })
    expect(fiscalYearName('2027-09-30')).toBe('FY27')
  })

  // the same cases are tested on the server: api tests/test_pl_export.py
  it('as of November: the current quarter is one group and the window edges are stubs', () => {
    const g = fiscalGroups(months(2025, 12), months(2026, 12))
    expect(g.map((x) => x.label)).toEqual([
      'FY26 Q1 (1 of 3 months)',
      'FY26 Q2',
      'FY26 Q3',
      'FY26 Q4',
      'FY27 Q1 (2A + 1F)',
      'FY27 Q2',
      'FY27 Q3',
      'FY27 Q4',
      'FY28 Q1 (2 of 3 months)',
    ])
    expect(g.map((x) => x.positions)).toEqual([[0], [1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11, 12], [13, 14, 15], [16, 17, 18], [19, 20, 21], [22, 23]])
    expect(g[4]).toMatchObject({ actual: 2, forecast: 1, mixed: true, complete: true })
    expect(g.filter((x) => x.complete).map((x) => x.name)).toEqual(['FY26 Q2', 'FY26 Q3', 'FY26 Q4', 'FY27 Q1', 'FY27 Q2', 'FY27 Q3', 'FY27 Q4'])
  })

  it('as of September the window is aligned: no mixed quarter and no stub', () => {
    const g = fiscalGroups(months(2025, 10), months(2026, 10))
    expect(g.map((x) => x.label)).toEqual(['FY26 Q1', 'FY26 Q2', 'FY26 Q3', 'FY26 Q4', 'FY27 Q1', 'FY27 Q2', 'FY27 Q3', 'FY27 Q4'])
    expect(g.every((x) => !x.mixed && x.complete && x.note === null)).toBe(true)
  })

  it('takes the A and F counts from the as-of month, never from a fixed number', () => {
    expect(fiscalGroups(months(2026, 1), months(2027, 1)).filter((x) => x.mixed)).toEqual([]) // as of Dec 26: a quarter ends there
    expect(fiscalGroups(months(2025, 11), months(2026, 11)).filter((x) => x.mixed).map((x) => x.label)).toEqual(['FY27 Q1 (1A + 2F)']) // as of Oct 26
  })

  it('puts every month in exactly one group, in order, for any starting month', () => {
    for (let month = 1; month <= 12; month++) {
      const g = fiscalGroups(months(2025, month), months(2026, month))
      expect(g.flatMap((x) => x.positions)).toEqual([...Array(24).keys()])
      expect(g.slice(1, -1).every((x) => x.complete)).toBe(true)
      expect(g.reduce((n, x) => n + x.actual, 0)).toBe(12)
      expect(g.reduce((n, x) => n + x.forecast, 0)).toBe(12)
    }
  })

  it('knows the quarter-end months', () => {
    expect(['2026-12-31', '2027-03-31', '2027-06-30', '2027-09-30'].every(isQuarterEnd)).toBe(true)
    expect(isQuarterEnd('2027-01-31')).toBe(false)
  })
})
