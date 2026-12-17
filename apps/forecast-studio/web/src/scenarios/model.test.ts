import { describe, expect, it } from 'vitest'
import type { Bridge, Calc, Context } from '../api/types'
import { bridgeRows, cellText, scenarioChartNote, scenarioLegend, scenarioLines, signedEuro, versusBase, waterfall } from './model'

const iso = (i: number) => `${2025 + Math.floor((11 + i) / 12)}-${String(((11 + i) % 12) + 1).padStart(2, '0')}-28`
const histMonths = Array.from({ length: 12 }, (_, i) => iso(i)) // Dec 25 to Nov 26
const months = Array.from({ length: 12 }, (_, i) => iso(12 + i))
const metric = (v: number) => ({ revenue: Array(12).fill(v), arr: Array(12).fill(v * 12), ebitda: Array(12).fill(v / 10), cash: Array(12).fill(v * 5) })

const ctx = {
  histMonths,
  months,
  actual: { series: metric(100) },
  budget: { name: 'Budget', series: { revenue: [...Array<number | null>(22).fill(90), null, null] } },
  lastPublished: { name: 'FC Dec-26', publishedAt: '2026-12-06T09:30:00Z', series: metric(104) },
} as unknown as Context

const calc = {
  selected: 'down',
  scenarios: [
    { id: 'base', name: 'Base', series: metric(110) },
    { id: 'up', name: 'Upside', series: metric(120) },
    { id: 'down', name: 'Downside', series: metric(95) },
  ],
} as unknown as Calc

describe('the chart of all scenarios', () => {
  it('has a legend entry for every line, each look different', () => {
    const legend = scenarioLegend(ctx, calc)
    expect(legend.map((l) => l.name)).toEqual(['Actual', 'Base', 'Upside', 'Downside', 'Last official · FC Dec-26', 'Budget FY26–FY27'])
    expect(new Set(legend.map((l) => `${l.color} ${l.dash}`)).size).toBe(6)
  })

  it('gives each of the visitor’s own scenarios its own look, whichever others are there', () => {
    const own = (ids: string[]) =>
      scenarioLegend(ctx, { ...calc, scenarios: [...calc.scenarios, ...ids.map((id) => ({ id, name: id, series: metric(100) }))] } as unknown as Calc)
    const five = own(['ai1', 'ai2', 'ai3', 'ai4', 'ai5'])
    expect(new Set(five.map((l) => `${l.color} ${l.dash}`)).size).toBe(five.length)
    expect(own(['ai3']).find((l) => l.id === 'ai3')).toEqual(five.find((l) => l.id === 'ai3'))
  })

  it('draws every line by default and joins each forecast to the last actual month', () => {
    const lines = scenarioLines(ctx, calc, 'revenue', new Set())
    expect(lines.map((l) => l.id)).toEqual(['actual', 'base', 'up', 'down', 'published', 'budget'])
    for (const id of ['base', 'up', 'down', 'published']) {
      const line = lines.find((l) => l.id === id)!
      expect(line.values.slice(10, 13)).toEqual([null, 100, line.values[12]])
      expect(line.joined).toBe(true)
    }
    expect(lines.find((l) => l.id === 'up')!.values[23]).toBe(120)
    expect(lines.find((l) => l.id === 'budget')!.values[23]).toBeNull() // the Budget stops at its year end
  })

  it('prints figures on the actuals and on the scenario shown on all pages only', () => {
    const lines = scenarioLines(ctx, calc, 'revenue', new Set())
    expect(lines.filter((l) => l.labelled).map((l) => l.id)).toEqual(['actual', 'down'])
    expect(scenarioChartNote(ctx, calc, 'revenue')).toContain('on Downside, the scenario shown on all pages')
    expect(scenarioChartNote(ctx, calc, 'arr')).toContain('ARR at the last actual rate.')
  })

  it('leaves out only what was switched off', () => {
    expect(scenarioLines(ctx, calc, 'cash', new Set(['up', 'budget'])).map((l) => l.id)).toEqual(['actual', 'base', 'down', 'published'])
  })
})

describe('cards and table', () => {
  it('says how far a card is from Base, in colour', () => {
    expect(versusBase(4_934_600, 4_482_416)).toEqual({ text: '+€452K vs Base', tone: 'up' })
    expect(versusBase(2_882_720, 4_482_416)).toEqual({ text: '−€1.6M vs Base', tone: 'dn' })
    expect(versusBase(2_770_446, 2_770_446)).toEqual({ text: 'same as Base', tone: '' })
  })

  it('formats money in thousands, margins in per cent, people whole, and a dash for nothing', () => {
    expect(cellText('money', 4_482_416)).toBe('4,482')
    expect(cellText('money', -1_250_000)).toBe('−1,250')
    expect(cellText('pct', 12.24)).toBe('12.2%')
    expect(cellText('count', 201.4)).toBe('201')
    expect(cellText('money', null)).toBe('–')
    expect(cellText('head', null)).toBe('')
  })
})

describe('the bridge', () => {
  const bridge: Bridge = {
    fromId: 'base',
    toId: 'down',
    fromName: 'Base',
    toName: 'Downside',
    months: [0],
    monthsLabel: 'Dec 26',
    fromValue: 1_000_000,
    toValue: 850_000,
    steps: [
      { id: 'rev-4010', label: 'Subscription', amount: -200_000 },
      { id: 'rev-4030', label: 'Professional services', amount: 0 },
      { id: 'np-COGS', label: 'Non-payroll COGS', amount: 50_000 },
    ],
    sentence: '',
  }

  it('floats each step from where the last one ended and ends at the To total', () => {
    const bars = waterfall(bridge)
    expect(bars.map((b) => b.name)).toEqual(['Base', 'Subscription', 'Services', 'Non-payroll\nCOGS', 'Downside'])
    expect(bars.map((b) => [b.low, b.high])).toEqual([
      [0, 1_000_000],
      [800_000, 1_000_000],
      [800_000, 800_000],
      [800_000, 850_000],
      [0, 850_000],
    ])
    expect(bars.map((b) => b.kind)).toEqual(['total', 'down', 'flat', 'up', 'total'])
    expect(bars.map((b) => b.label)).toEqual(['€1.0M', '−€200K', '€0', '+€50K', '€850K'])
  })

  it('draws a negative total below zero', () => {
    const bars = waterfall({ ...bridge, toValue: -50_000 })
    expect(bars.at(-1)).toMatchObject({ low: -50_000, high: 0 })
  })

  it('draws nothing when there is no bridge', () => {
    expect(waterfall({ ...bridge, fromValue: null, toValue: null, steps: [] })).toEqual([])
  })

  it('writes the steps to the euro with their sign', () => {
    expect(signedEuro(627_576)).toBe('+€627,576')
    expect(signedEuro(-76_425)).toBe('−€76,425')
    expect(signedEuro(0)).toBe('€0')
  })
})

describe('bridgeRows (the phone shows the bridge as a list)', () => {
  const bar = (name: string, low: number, high: number, kind: 'total' | 'up' | 'down' | 'flat', label: string) => ({ name, low, high, kind, label })

  it('puts every bar on one scale, zero included, and keeps the labels and kinds', () => {
    const rows = bridgeRows([bar('Base', 0, 100, 'total', '€100'), bar('Subs', 60, 100, 'down', '−€40'), bar('Payroll', 60, 80, 'up', '+€20'), bar('Plan', 0, 80, 'total', '€80')])
    expect(rows.map((r) => [r.name, r.label, r.kind])).toEqual([
      ['Base', '€100', 'total'],
      ['Subs', '−€40', 'down'],
      ['Payroll', '+€20', 'up'],
      ['Plan', '€80', 'total'],
    ])
    expect(rows[0]).toMatchObject({ left: 0, width: 100 })
    expect(rows[1]).toMatchObject({ left: 60, width: 40 })
    expect(rows[2]).toMatchObject({ left: 60, width: 20 })
  })

  it('gives a bar that is nearly nothing a sliver so that it can be seen, and a step of zero too', () => {
    const rows = bridgeRows([bar('A', 0, 1000, 'total', '€1,000'), bar('Tiny', 1000, 1000.2, 'up', '+€0'), bar('None', 1000, 1000, 'flat', '€0')])
    expect(rows[1].width).toBe(1)
    expect(rows[2].width).toBe(1)
  })

  it('handles a negative total: the scale starts below zero', () => {
    const rows = bridgeRows([bar('Start', 0, 50, 'total', '€50'), bar('Loss', -50, 50, 'down', '−€100'), bar('End', -50, 0, 'total', '−€50')])
    expect(rows[1]).toMatchObject({ left: 0, width: 100 })
    expect(rows[2].left).toBe(0)
    expect(rows[2].width).toBe(50)
    expect(rows[0].left).toBe(50)
  })

  it('turns the line break of a chart label into a space, and gives nothing for nothing', () => {
    expect(bridgeRows([bar('Non-payroll\nCOGS', 0, 1, 'up', '+€1')])[0].name).toBe('Non-payroll COGS')
    expect(bridgeRows([])).toEqual([])
  })
})
