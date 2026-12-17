import { describe, expect, it } from 'vitest'
import type { PlRow } from '../api/types'
import { cellKey, cellValue, columns, exportState, heads, indexRows, toggle, totalPositions, variance, visibleRows } from './model'

const actualMonths = Array.from({ length: 12 }, (_, i) => `2026-${String(i + 1).padStart(2, '0')}-28`)
const months = Array.from({ length: 12 }, (_, i) => `2027-${String(i + 1).padStart(2, '0')}-28`)

const row = (id: string, forecast: number[], extra: Partial<PlRow> = {}): PlRow => ({
  id,
  label: id,
  level: 0,
  parent: null,
  hasStatistics: false,
  bold: false,
  kind: 'amount',
  isCost: false,
  account: null,
  ratio: null,
  actual: forecast.map((v) => v / 2),
  forecast,
  compare: null,
  ...extra,
})
const ramp = (start: number) => Array.from({ length: 12 }, (_, i) => start + i)

const from = (year: number, month: number) =>
  Array.from({ length: 12 }, (_, i) => `${year + Math.floor((month - 1 + i) / 12)}-${String(((month - 1 + i) % 12) + 1).padStart(2, '0')}-28`)
// as of Nov-26: actual Dec 25 to Nov 26, forecast Dec 26 to Nov 27. Nine groups; the fifth (FY27 Q1) holds Oct, Nov (actual) and Dec (forecast).
const novActual = from(2025, 12)
const novForecast = from(2026, 12)
// as of Sep-26: the window is aligned with the fiscal year
const sepActual = from(2025, 10)
const sepForecast = from(2026, 10)
const timeline = [...Array(24).keys()]
const everyMonthOnce = (cols: { positions: number[] }[]) => expect(cols.flatMap((c) => c.positions).sort((a, b) => a - b)).toEqual(timeline)

describe('columns and folding', () => {
  it('shows every month of both sides when nothing is folded', () => {
    const c = columns(new Set(), actualMonths, months)
    expect(c).toHaveLength(24)
    expect(c[0]).toMatchObject({ side: 'A', positions: [0], label: 'Jan 26', folded: false, shade: 'A' })
    expect(c[23]).toMatchObject({ side: 'F', positions: [23], label: 'Dec 27', shade: 'F' })
  })
  it('folds one fiscal quarter into one sigma column', () => {
    // actual Jan 26 to Dec 26, forecast Jan 27 to Dec 27 (aligned to a quarter end): G4 = Jan to Mar 27 (the first forecast quarter)
    const c = columns(new Set(['G4']), actualMonths, months)
    expect(c).toHaveLength(22)
    expect(c.find((x) => x.key === 'G4')).toMatchObject({ folded: true, label: 'Σ', positions: [12, 13, 14], shade: 'F' })
    everyMonthOnce(c)
  })
  it('folds a whole side of twelve months into one column', () => {
    const c = columns(new Set(['A']), actualMonths, months)
    expect(c).toHaveLength(13)
    expect(c[0]).toMatchObject({ key: 'A', folded: true, positions: [...Array(12).keys()] })
    everyMonthOnce(c)
  })
  it('heads follow the folds', () => {
    const h = heads(new Set(['G4', 'A']), actualMonths, months)
    expect(h.years.map((y) => y.span)).toEqual([1, 10])
    expect(h.years[0].label).toBe('Actual · Jan 26 – Dec 26')
    expect(h.blocks.map((b) => b.span)).toEqual([1, 1, 3, 3, 3])
    expect(h.blocks[2].label).toBe('FY27 Q3')
    expect(h.blocks[2].sub).toBeNull()
  })
  it('toggles a key without touching the set it was given', () => {
    const start = new Set(['A'])
    expect([...toggle(start, 'G2')].sort()).toEqual(['A', 'G2'])
    expect([...toggle(start, 'A')]).toEqual([])
    expect([...start]).toEqual(['A'])
  })
})

describe('the quarter that holds the last actual month (as of Nov-26)', () => {
  it('is one group in the header, across the actual/forecast boundary, with the A/F counts', () => {
    expect(novForecast[0]).toBe('2026-12-28')
    const h = heads(new Set(), novActual, novForecast)
    expect(h.blocks.map((b) => b.label)).toEqual(['FY26 Q1', 'FY26 Q2', 'FY26 Q3', 'FY26 Q4', 'FY27 Q1', 'FY27 Q2', 'FY27 Q3', 'FY27 Q4', 'FY28 Q1'])
    expect(h.blocks.map((b) => b.sub)).toEqual(['1 of 3 months', null, null, null, '2A + 1F', null, null, null, '2 of 3 months'])
    expect(h.blocks.map((b) => b.span)).toEqual([1, 3, 3, 3, 3, 3, 3, 3, 2])
    expect(h.blocks.map((b) => b.shade)).toEqual(['A', 'A', 'A', 'A', 'M', 'F', 'F', 'F', 'F'])
    expect(h.years.map((y) => y.span)).toEqual([12, 12]) // the sides are the 12 actual and the 12 forecast months; the quarter spans both
  })
  it('keeps all 24 months visible, with the mixed quarter shaded half and half', () => {
    const c = columns(new Set(), novActual, novForecast)
    expect(c.map((x) => x.shade).slice(9, 13)).toEqual(['A', 'A', 'A', 'F'])
    expect(c[10].label).toBe('Oct 26')
    expect(c[12].label).toBe('Dec 26')
    everyMonthOnce(c)
  })
  it('folds into one sigma column that covers Oct, Nov and Dec, shaded mixed', () => {
    const c = columns(new Set(['G4']), novActual, novForecast)
    const folded = c.find((x) => x.key === 'G4')!
    expect(folded).toMatchObject({ folded: true, label: 'Σ', positions: [10, 11, 12], shade: 'M', side: 'A' })
    expect(c).toHaveLength(22)
    everyMonthOnce(c)
    const h = heads(new Set(['G4']), novActual, novForecast)
    expect(h.blocks[4]).toMatchObject({ label: 'FY27 Q1', sub: '2A + 1F', span: 1, folded: true, foldable: true })
  })
  it('folds an edge stub by its position and keeps the other columns', () => {
    const c = columns(new Set(['G8']), novActual, novForecast)
    expect(c).toHaveLength(24 - 2 + 1)
    expect(c.find((x) => x.key === 'G8')).toMatchObject({ folded: true, positions: [22, 23], label: 'Σ' })
    expect(columns(new Set(['G0']), novActual, novForecast)).toHaveLength(24)
  })
  it('lets a folded side absorb all its months; the mixed quarter keeps its other months and has no fold button', () => {
    const a = columns(new Set(['A']), novActual, novForecast)
    expect(a.map((x) => x.label).slice(0, 3)).toEqual(['Σ', 'Dec 26', 'Jan 27'])
    expect(a).toHaveLength(1 + 12)
    everyMonthOnce(a)
    const ha = heads(new Set(['A']), novActual, novForecast)
    expect(ha.blocks[0]).toMatchObject({ label: '', folded: true })
    expect(ha.blocks[1]).toMatchObject({ label: 'FY27 Q1', sub: '2A + 1F', span: 1, foldable: false })
    const f = columns(new Set(['F']), novActual, novForecast)
    expect(f.filter((x) => !x.folded)).toHaveLength(12)
    expect(f.find((x) => x.key === 'F')).toMatchObject({ folded: true, positions: [12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23] })
    expect(f.map((x) => x.label).slice(10, 13)).toEqual(['Oct 26', 'Nov 26', 'Σ']) // the mixed quarter's actual months stay
    everyMonthOnce(f)
    // a quarter fold inside a folded side is ignored (the side wins); both sides folded leaves two columns
    everyMonthOnce(columns(new Set(['A', 'G4', 'G6']), novActual, novForecast))
    expect(columns(new Set(['A', 'F']), novActual, novForecast).map((x) => x.key)).toEqual(['A', 'F'])
  })
  it('puts every month in exactly one column whatever is folded', () => {
    const keys = ['A', 'F', ...Array.from({ length: 9 }, (_, g) => `G${g}`)]
    for (let mask = 0; mask < 1 << keys.length; mask += 7) {
      const fold = new Set(keys.filter((_, i) => mask & (1 << i)))
      everyMonthOnce(columns(fold, novActual, novForecast))
      const h = heads(fold, novActual, novForecast)
      expect(h.blocks.reduce((n, b) => n + b.span, 0)).toBe(columns(fold, novActual, novForecast).length)
      expect(h.years.reduce((n, y) => n + y.span, 0)).toBe(columns(fold, novActual, novForecast).length)
    }
  })
  it('has no mixed quarter and no stub as of Sep-26', () => {
    const h = heads(new Set(), sepActual, sepForecast)
    expect(h.blocks.map((b) => b.label)).toEqual(['FY26 Q1', 'FY26 Q2', 'FY26 Q3', 'FY26 Q4', 'FY27 Q1', 'FY27 Q2', 'FY27 Q3', 'FY27 Q4'])
    expect(h.blocks.every((b) => b.sub === null && b.span === 3 && b.shade !== 'M')).toBe(true)
    expect(h.years.map((y) => y.span)).toEqual([12, 12])
  })
  it('makes every quarter total equal the sum of its months, for a margin the ratio of the sums', () => {
    const rev = row('rev', ramp(100)) // forecast 100..111; actual is half of it
    const eb = row('eb', ramp(10))
    const em = row('ebm', Array(12).fill(0), { kind: 'ratio', ratio: ['eb', 'rev'] })
    const by = indexRows([rev, eb, em])
    const month = (p: number) => (p < 12 ? rev.actual[p] : rev.forecast[p - 12])
    for (const fold of [new Set<string>(), new Set(['G0', 'G4', 'G8']), new Set(['A']), new Set(['F', 'G4'])]) {
      const cols = columns(fold, novActual, novForecast)
      everyMonthOnce(cols)
      for (const c of cols) expect(cellValue(rev, by, c.positions)).toBeCloseTo(c.positions.reduce((t, p) => t + month(p), 0))
      expect(cols.reduce((t, c) => t + cellValue(rev, by, c.positions), 0)).toBeCloseTo(timeline.reduce((t, p) => t + month(p), 0))
    }
    // the mixed quarter: Oct and Nov (actual) plus Dec (forecast)
    const g = columns(new Set(['G4']), novActual, novForecast).find((c) => c.key === 'G4')!
    expect(cellValue(rev, by, g.positions)).toBe(rev.actual[10] + rev.actual[11] + rev.forecast[0])
    const fq = columns(new Set(['G5', 'G6', 'G7', 'G8']), novActual, novForecast).filter((c) => c.folded)
    expect(fq.map((c) => cellValue(rev, by, c.positions))).toEqual([101 + 102 + 103, 104 + 105 + 106, 107 + 108 + 109, 110 + 111])
    expect(cellValue(em, by, fq[3].positions)).toBeCloseTo(((20 + 21) / (110 + 111)) * 100)
  })
})

describe('values', () => {
  it('adds the months of a group for an amount and takes the ratio of the sums for a margin', () => {
    const rev = row('rev', Array(12).fill(100))
    const eb = row('eb', [10, 10, 10, 40, 40, 40, 0, 0, 0, 0, 0, 0])
    const em = row('ebm', Array(12).fill(0), { kind: 'ratio', ratio: ['eb', 'rev'] })
    const by = indexRows([rev, eb, em])
    expect(cellValue(rev, by, [12, 13, 14])).toBe(300)
    expect(cellValue(em, by, [12, 13, 14])).toBeCloseTo(10)
    expect(cellValue(em, by, [15, 16, 17])).toBeCloseTo(40)
    expect(cellValue(em, by, [12, 13, 14, 15, 16, 17])).toBeCloseTo(25) // not the average of 10 and 40 by accident: sums over sums
    expect(cellValue(rev, by, [0])).toBe(50)
  })
})

describe('comparison', () => {
  it('compares only the months the other version has, and shows euros and per cent', () => {
    const r = row('rev', Array(12).fill(110_000), { compare: [...Array<number | null>(10).fill(100_000), null, null] })
    const v = variance(r, indexRows([r]), [...Array(10).keys()])!
    expect(v.compared).toBe(1_000_000)
    expect(v.mine).toBe(1_100_000)
    expect(v.change).toBe(100_000)
    expect(v.percent).toBeCloseTo(10)
    expect(v.good).toBe(true)
  })
  it('counts a higher cost as unfavourable and a lower cost as favourable', () => {
    const cost = row('opex', Array(12).fill(120_000), { isCost: true, compare: Array(12).fill(100_000) })
    expect(variance(cost, indexRows([cost]), [...Array(12).keys()])!.good).toBe(false)
    const lower = row('opex', Array(12).fill(80_000), { isCost: true, compare: Array(12).fill(100_000) })
    expect(variance(lower, indexRows([lower]), [...Array(12).keys()])!.good).toBe(true)
  })
  it('compares a margin in points and gives no per cent', () => {
    const rev = row('rev', Array(12).fill(100), { compare: Array(12).fill(100) })
    const eb = row('eb', Array(12).fill(20), { compare: Array(12).fill(10) })
    const em = row('ebm', Array(12).fill(0), { kind: 'ratio', ratio: ['eb', 'rev'], compare: Array(12).fill(0) })
    const v = variance(em, indexRows([rev, eb, em]), [...Array(12).keys()])!
    expect(v.change).toBeCloseTo(10)
    expect(v.percent).toBeNull()
    expect(v.good).toBe(true)
  })
  it('has nothing to show without a comparison or without covered months', () => {
    const r = row('rev', ramp(1))
    expect(variance(r, indexRows([r]), [0, 1])).toBeNull()
    const c = row('rev', ramp(1), { compare: ramp(1) })
    expect(variance(c, indexRows([c]), [])).toBeNull()
  })
  it('gives no colour to a change that rounds to nothing', () => {
    const r = row('rev', Array(12).fill(100), { compare: Array(12).fill(100) })
    expect(variance(r, indexRows([r]), [0])!.good).toBeNull()
  })
})

describe('drill-down', () => {
  const rows = [
    row('rev', ramp(1)),
    row('sub', ramp(1), { parent: 'rev', level: 1 }),
    row('p0', ramp(1), { parent: 'sub', level: 2 }),
    row('opex', ramp(1)),
  ]
  it('hides the children of a closed row and of its closed descendants', () => {
    expect(visibleRows(rows, new Set(['rev'])).map((r) => r.id)).toEqual(['rev', 'sub', 'opex'])
    expect(visibleRows(rows, new Set(['rev', 'sub'])).map((r) => r.id)).toEqual(['rev', 'sub', 'p0', 'opex'])
    expect(visibleRows(rows, new Set()).map((r) => r.id)).toEqual(['rev', 'opex'])
  })
  it('hands the screen state to the Excel export', () => {
    expect(exportState(new Set(['G2', 'A']), new Set(['rev', 'opex']))).toEqual({ fold: 'A,G2', open: 'opex,rev' })
  })
  it('names the cell the detail panel asks for', () => {
    expect(cellKey(row('6040', ramp(1), { account: '6040' }), 3)).toBe('6040|3')
    expect(cellKey(row('rev', ramp(1)), 2)).toBe('rev|2')
  })
})

describe('the fiscal-year view (Budget): 2 actual + 10 forecast months of one fiscal year', () => {
  const fyActual = ['2026-10-31', '2026-11-30']
  const fyMonths = ['2026-12-31', '2027-01-31', '2027-02-28', '2027-03-31', '2027-04-30', '2027-05-31', '2027-06-30', '2027-07-31', '2027-08-31', '2027-09-30']
  const fyRow = (id: string, extra: Partial<PlRow> = {}): PlRow =>
    row(id, ramp(100).slice(0, 10), { actual: [50, 60], compareActual: [40, 70], compare: ramp(90).slice(0, 10), ...extra })

  it('has twelve columns, each month once, and an actual side of two months', () => {
    const c = columns(new Set(), fyActual, fyMonths)
    expect(c).toHaveLength(12)
    expect(c.map((x) => x.side)).toEqual(['A', 'A', ...Array(10).fill('F')])
    expect(c.flatMap((x) => x.positions)).toEqual([...Array(12).keys()])
    const h = heads(new Set(), fyActual, fyMonths)
    expect(h.years.map((y) => [y.label, y.span])).toEqual([
      ['Actual · Oct 26 – Nov 26', 2],
      ['Forecast · Dec 26 – Sep 27', 10],
    ])
    expect(h.blocks.map((b) => [b.label, b.sub])).toEqual([
      ['FY27 Q1', '2A + 1F'],
      ['FY27 Q2', null],
      ['FY27 Q3', null],
      ['FY27 Q4', null],
    ])
  })
  it('folds a side by its own length', () => {
    const c = columns(new Set(['A']), fyActual, fyMonths)
    expect(c.find((x) => x.key === 'A')).toMatchObject({ positions: [0, 1] })
    expect(c).toHaveLength(11)
    expect(columns(new Set(['F']), fyActual, fyMonths).find((x) => x.key === 'F')?.positions).toEqual([...Array(10).keys()].map((i) => i + 2))
  })
  it('has no actual side when the fiscal year starts at the first forecast month', () => {
    const h = heads(new Set(), [], ['2026-10-31', '2026-11-30'])
    expect(h.years.map((y) => y.side)).toEqual(['F'])
  })
  it('adds the actual months to the forecast months for the total and the variance', () => {
    const r = fyRow('rev')
    const by = indexRows([r])
    expect(cellValue(r, by, totalPositions('fy', 2, 10), 2)).toBe(50 + 60 + ramp(100).slice(0, 10).reduce((a, b) => a + b, 0))
    const v = variance(r, by, [...Array(10).keys()], 2)!
    expect(v.compared).toBe(40 + 70 + ramp(90).slice(0, 10).reduce((a, b) => a + b, 0))
    expect(v.mine).toBe(50 + 60 + ramp(100).slice(0, 10).reduce((a, b) => a + b, 0))
    expect(v.change).toBe(v.mine - v.compared)
    // the next-12-months view does not count the actual months
    expect(variance(r, by, [...Array(10).keys()])!.compared).toBe(ramp(90).slice(0, 10).reduce((a, b) => a + b, 0))
  })
  it('works a margin out of the sums of the whole year', () => {
    const rev = fyRow('rev')
    const eb = fyRow('eb', { actual: [5, 6], compareActual: [4, 7], forecast: ramp(10).slice(0, 10), compare: ramp(9).slice(0, 10) })
    const ebm = fyRow('ebm', { kind: 'ratio', ratio: ['eb', 'rev'] })
    const by = indexRows([rev, eb, ebm])
    const total = cellValue(ebm, by, totalPositions('fy', 2, 10), 2)
    expect(total).toBeCloseTo(((5 + 6 + 145) / (50 + 60 + 1045)) * 100, 6)
    const v = variance(ebm, by, [...Array(10).keys()], 2)!
    expect(v.mine).toBeCloseTo(total, 6)
  })
})
