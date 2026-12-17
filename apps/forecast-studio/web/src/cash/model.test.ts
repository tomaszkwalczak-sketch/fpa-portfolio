import { describe, expect, it } from 'vitest'
import type { Calc, Cash, Context } from '../api/types'
import { cashLegend, cashLines, cashTiles, cashWaterfall } from './model'

const iso = (i: number) => `${2025 + Math.floor((11 + i) / 12)}-${String(((11 + i) % 12) + 1).padStart(2, '0')}-28`
const histMonths = Array.from({ length: 12 }, (_, i) => iso(i)) // Dec 25 to Nov 26
const months = Array.from({ length: 12 }, (_, i) => iso(12 + i))
const metric = (v: number) => ({ revenue: Array(12).fill(v), arr: Array(12).fill(v), ebitda: Array(12).fill(v), cash: Array(12).fill(v) })

const ctx = {
  histMonths,
  months,
  actual: { series: metric(19e6) },
  // the Budget's last month is read from its revenue
  budget: {
    name: 'Budget',
    series: { revenue: [...Array<number | null>(22).fill(90), null, null], cash: [...Array<number | null>(22).fill(22e6), null, null] },
  },
  lastPublished: { name: 'FC Dec-26', publishedAt: '2026-12-01T09:30:00Z', series: metric(24e6) },
} as unknown as Context

const calc = {
  selected: 'base',
  scenarios: [
    { id: 'base', name: 'Base', series: metric(25e6) },
    { id: 'up', name: 'Upside', series: metric(26e6) },
    { id: 'down', name: 'Downside', series: metric(23e6) },
  ],
} as unknown as Calc

const cash = {
  asOf: '2026-11-30',
  months,
  minLiquidity: 5e6,
  facility: 5e6,
  kpis: {
    today: 19_737_319,
    lowest: 20_103_990,
    lowestMonth: 0,
    end: 24_836_349,
    publishedName: 'FC Dec-26',
    publishedEnd: 24_818_491,
    fcf: 4_577_315,
    publishedFcf: 4_556_525,
    ebitda: 4_482_416,
    conversion: 102.1,
    headroom: 15_103_990,
    headroomText: '€15.10M',
    headroomMonth: 0,
    headroomTested: true,
  },
  waterfall: {
    fromValue: 100,
    toValue: 130,
    steps: [
      { id: 'rc-sub', label: 'Subscriptions', amount: 80 },
      { id: 'sup-COGS', label: 'Suppliers COGS', amount: -50 },
    ],
  },
} as unknown as Cash

const tile = (page: Cash, id: string) => cashTiles(page).find((t) => t.id === id)!
const withKpis = (changes: Partial<Cash['kpis']>): Cash => ({ ...cash, kpis: { ...cash.kpis, ...changes } })

describe('the six figures', () => {
  it('has them all, each with its (?)', () => {
    const tiles = cashTiles(cash)
    expect(tiles.map((t) => t.id)).toEqual(['today', 'lowest', 'end', 'fcf', 'conversion', 'headroom'])
    expect(tiles.every((t) => t.tip.length > 20)).toBe(true)
  })

  it('writes the headroom as the server wrote it for the covenant table, and says what it counts', () => {
    expect(tile(cash, 'headroom')).toMatchObject({ value: '€15.10M', sub: 'in Dec 26', tone: '' })
    expect(tile(cash, 'headroom').tip).toContain('Cash only')
    expect(tile(cash, 'headroom').tip).toContain('the undrawn €5.0M credit facility is not counted')
    expect(tile(withKpis({ headroomMonth: 11, headroomTested: false }), 'headroom').sub).toBe('in Nov 27, after the last test date')
    expect(tile(withKpis({ headroom: -1, headroomText: '−€1K' }), 'headroom').tone).toBe('dn')
  })

  it('compares the end and the cash flow with the last official forecast', () => {
    expect(tile(cash, 'end')).toMatchObject({ value: '€24.8M', sub: '+€18K vs FC Dec-26', tone: 'up' })
    expect(tile(cash, 'fcf')).toMatchObject({ label: 'Free cash flow before interest', value: '€4.6M' })
    expect(tile(withKpis({ publishedEnd: null }), 'end').sub).toBe('no official figure to compare with')
    expect(tile(withKpis({ fcf: -2e6 }), 'fcf')).toMatchObject({ label: 'Cash burn before interest', value: '€2.0M' })
  })

  it('shows no conversion without a positive EBITDA', () => {
    expect(tile(cash, 'conversion')).toMatchObject({ value: '102%', sub: 'of €4.5M EBITDA' })
    expect(tile(withKpis({ conversion: null }), 'conversion').value).toBe('–')
  })
})

describe('the cash chart', () => {
  it('adds the minimum liquidity to every line of the scenarios chart, all on by default', () => {
    const legend = cashLegend(ctx, calc, 5e6)
    expect(legend.map((l) => l.name)).toEqual([
      'Actual',
      'Base',
      'Upside',
      'Downside',
      'Last official · FC Dec-26',
      'Budget FY26–FY27',
      'Minimum liquidity €5.0M',
    ])
    expect(new Set(legend.map((l) => `${l.color} ${l.dash}`)).size).toBe(legend.length)
    const lines = cashLines(ctx, calc, 5e6, new Set())
    expect(lines.map((l) => l.id)).toEqual(legend.map((l) => l.id))
    expect(lines.at(-1)!.values).toEqual(Array(24).fill(5e6))
  })

  it('hides the limit like any other line', () => {
    expect(cashLines(ctx, calc, 5e6, new Set(['limit'])).map((l) => l.id)).not.toContain('limit')
  })
})

describe('the waterfall', () => {
  it('runs from opening to closing cash with the steps on top of each other', () => {
    const bars = cashWaterfall(cash)
    expect(bars.map((b) => b.name)).toEqual(['Opening', 'Subs', 'Suppliers\nCOGS', 'Closing'])
    expect(bars.map((b) => [b.low, b.high, b.kind])).toEqual([
      [0, 100, 'total'],
      [100, 180, 'up'],
      [130, 180, 'down'],
      [0, 130, 'total'],
    ])
  })
})
