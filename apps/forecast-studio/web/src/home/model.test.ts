import { describe, expect, it } from 'vitest'
import type { Context, Kpis } from '../api/types'
import { budgetName, budgetTip, chartLegend, chartNote, chartSeries, chips, fiscalStarts, homeSubtitle, nextStep, tiles, toneOf } from './model'

const months = Array.from({ length: 12 }, (_, i) => `2027-${String(i + 1).padStart(2, '0')}-28`)

const kpis: Kpis = {
  revenue: 36_240_000,
  ebitda: 5_100_000,
  ebitdaMargin: 14.07,
  arrEnd: 41_000_000,
  lowestCash: 9_400_000,
  lowestCashMonth: 3,
  cashEnd: 15_000_000,
  fcf: 3_000_000,
  fcfPctOfEbitda: 58.8,
  grossMargin: 71,
  headcountEnd: 170,
}

const ctx = (lp: boolean) =>
  ({
    histMonths: ['2026-10-31', '2026-11-30'],
    lastPublished: lp
      ? { name: 'FC Dec-26', kpis: { revenue: 35_000_000, ebitda: 5_500_000, arrEnd: 40_000_000, cashEnd: 15_000_000 } }
      : null,
  }) as unknown as Context

describe('Home tiles', () => {
  it('shows six tiles with the value, the change against the last official forecast and the right colour', () => {
    const t = tiles(kpis, ctx(true), months)
    expect(t.map((x) => x.id)).toEqual(['revenue', 'ebitda', 'arr', 'lowest', 'cash', 'fcf'])
    expect(t[0]).toMatchObject({ value: '€36.2M', sub: '+3.5% vs FC Dec-26', tone: 'up' })
    expect(t[1]).toMatchObject({ value: '€5.1M', tone: 'dn' }) // EBITDA fell: unfavourable
    expect(t[1].sub).toBe('14.1% margin · −€400K vs FC Dec-26')
    expect(t[2].label).toBe('ARR at Dec 27')
    expect(t[2].note).toBe('end of forecast · USD at the Nov 26 rate')
    expect(t[2].tip).toMatch(/without exchange-rate noise/)
    expect(t[4]).toMatchObject({ sub: '€0 vs FC Dec-26', tone: '' }) // no change: no colour
  })

  it('shows the month of the lowest cash point', () => {
    const t = tiles(kpis, ctx(true), months)
    expect(t[3]).toMatchObject({ label: 'Lowest cash point', value: '€9.4M', sub: 'in Apr 27' })
    expect(t[3].tip).toMatch(/lowest month-end cash balance/)
  })

  it('turns free cash flow into cash burn, in red, when it is negative', () => {
    expect(tiles(kpis, ctx(true), months)[5]).toMatchObject({ label: 'Free cash flow before interest', value: '€3.0M', sub: 'next 12 months · 59% of EBITDA' })
    const burn = tiles({ ...kpis, fcf: -1_200_000, fcfPctOfEbitda: -23.5 }, ctx(true), months)[5]
    expect(burn).toMatchObject({ label: 'Cash burn before interest', value: '€1.2M', tone: 'dn' })
    for (const tile of [burn, tiles(kpis, ctx(true), months)[5]]) expect(tile.tip).toMatch(/Power BI's free cash flow includes interest/)
  })

  it('says so, and does not invent a change, when there is no official forecast', () => {
    const t = tiles(kpis, ctx(false), months)
    expect(t[0].sub).toBe('no official forecast to compare with')
    expect(t[0].tone).toBe('')
  })

  it('treats tiny changes as no change', () => {
    expect(toneOf(0.4)).toBe('')
    expect(toneOf(5_000)).toBe('up')
    expect(toneOf(-5_000)).toBe('dn')
  })
})

describe('growth chips', () => {
  it('compare the value 1, 3, 6 and 12 months ahead with the last actual month', () => {
    const actual = [...Array<number | null>(11).fill(90), 100]
    const forecast = Array.from({ length: 12 }, (_, i) => 100 + (i + 1) * 10)
    const c = chips(actual, forecast)
    expect(c.map((x) => x.months)).toEqual([1, 3, 6, 12])
    expect(c[0].change).toBe(10)
    expect(c[0].percent).toBeCloseTo(10)
    expect(c[3].change).toBe(120)
    expect(c[3].percent).toBeCloseTo(120)
  })
  it('gives nothing when the last actual month is missing', () => {
    expect(chips([null], [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])).toEqual([])
  })
})

describe('chart series', () => {
  it('joins the dashed forecast to the last actual month and keeps the budget gaps', () => {
    const c = {
      histMonths: Array.from({ length: 12 }, (_, i) => `2026-${String(i + 1).padStart(2, '0')}-28`),
      months,
      actual: { series: { revenue: Array.from({ length: 12 }, (_, i) => i + 1) } },
      budget: { series: { revenue: [...Array<number | null>(23).fill(1), null] } },
      lastPublished: { series: { revenue: Array(12).fill(7) } },
    } as unknown as Context
    const s = chartSeries(c, Array(12).fill(50), 'revenue')
    expect(s.months).toHaveLength(24)
    expect(s.actual.slice(11, 13)).toEqual([12, null])
    expect(s.forecast[10]).toBeNull()
    expect(s.forecast[11]).toBe(12) // the join
    expect(s.forecast[12]).toBe(50)
    expect(s.budget[23]).toBeNull()
    expect(s.published[11]).toBe(12)
    expect(s.labelAt).toEqual([2, 5, 8, 11, 14, 17, 20, 23]) // Mar, Jun, Sep, Dec of both years: the fiscal quarter ends
  })
})

describe('chart legend and the line under the chart', () => {
  const histMonths = Array.from({ length: 12 }, (_, i) => `${2025 + Math.floor((11 + i) / 12)}-${String(((11 + i) % 12) + 1).padStart(2, '0')}-28`)
  const fcMonths = Array.from({ length: 12 }, (_, i) => `${2026 + Math.floor((11 + i) / 12)}-${String(((11 + i) % 12) + 1).padStart(2, '0')}-28`)
  const budget = [...Array<number | null>(22).fill(1), null, null] // 24 months from Dec 25: the budget ends at Sep 27
  const c = (published: boolean) =>
    ({
      draftLabel: 'Your draft',
      histMonths,
      months: fcMonths,
      budget: { name: 'Budget', series: { revenue: budget } },
      lastPublished: published ? { name: 'FC Dec-26', asOf: '2026-11-30', publishedAt: '2026-12-06T09:30:00Z' } : null,
    }) as unknown as Context

  it('names the lines from the data and gives each its own dash', () => {
    const legend = chartLegend(c(true), 'Base')
    expect(legend.map((l) => l.name)).toEqual(['Actual', 'Your draft · Base', 'Last official · FC Dec-26', 'Budget FY26–FY27'])
    expect(legend.map((l) => l.dash)).toEqual(['', '6 4', '10 4 2 4', ''])
    expect(legend.find((l) => l.id === 'published')!.width).toBe(2)
    expect(chartLegend(c(true), 'Downside')[1].name).toBe('Your draft · Downside') // follows the selected scenario
  })
  it('says why the budget line stops, and names the fiscal years it covers (from the data)', () => {
    expect(budgetName(c(true))).toBe('Budget FY26–FY27')
    expect(budgetTip(c(true))).toBe('The Budget line ends in Sep 27: there is no FY28 budget yet.')
    expect(chartLegend(c(true), 'Base').find((l) => l.id === 'budget')!.tip).toBe(budgetTip(c(true)))
    const full = { ...c(true), budget: { name: 'Budget', series: { revenue: Array<number>(24).fill(1) } } } as unknown as Context
    expect(budgetTip(full)).toBeUndefined() // it reaches the end of the window: nothing to explain
    const oneYear = { ...c(true), budget: { name: 'Budget', series: { revenue: [...Array<null>(10).fill(null), ...Array<number>(12).fill(1), null, null] } } } as unknown as Context
    expect(budgetName(oneYear)).toBe('Budget FY27')
  })
  it('marks where a fiscal year starts on the timeline', () => {
    expect(fiscalStarts(c(true))).toEqual([
      { at: 10, name: 'FY27' },
      { at: 22, name: 'FY28' },
    ])
  })
  it('leaves out the published line when nothing is published', () => {
    expect(chartLegend(c(false), 'Base').map((l) => l.id)).toEqual(['actual', 'draft', 'budget'])
  })
  it('explains the purple, blue and grey lines with dates and months from the data', () => {
    expect(chartNote(c(true))).toBe(
      'Purple = the last official forecast (published 6 Dec 2026, actuals to Nov-26). Blue = your draft. Budget ends at the fiscal year end (Sep-27).',
    )
    expect(chartNote(c(false))).toBe('There is no official forecast to compare with yet. Blue = your draft. Budget ends at the fiscal year end (Sep-27).')
  })
})

describe('progress', () => {
  it('continues with the first step not done yet', () => {
    expect(nextStep([])?.id).toBe('baseline')
    expect(nextStep(['baseline', 'drivers'])?.id).toBe('adjust')
    expect(nextStep(['baseline', 'drivers', 'adjust', 'scenarios', 'cash', 'pl', 'publish'])).toBeNull()
  })
})

describe('the line under the title of the next-12-months section', () => {
  const official = { name: 'FC Dec-26', publishedAt: '2026-12-02T05:10:00Z', kpis: {} } as unknown as Context['lastPublished']
  it('says what the changes are measured against, with the publication date and the same 12 months', () => {
    expect(homeSubtitle('Base', official)).toBe('Base scenario · compared with FC Dec-26, the latest official forecast (published 2 Dec 2026) for the same 12 months')
  })
  it('says plainly when the latest official forecast covers other months, so no comparison is made', () => {
    const other = { name: 'FC Sep-26', publishedAt: '2026-09-03T05:10:00Z', kpis: null } as unknown as Context['lastPublished']
    expect(homeSubtitle('Upside', other)).toBe(
      'Upside scenario · the latest official forecast, FC Sep-26 (published 3 Sep 2026), covers other months, so there is nothing to compare with',
    )
  })
  it('says so when there is no official forecast, or when it is the version on screen', () => {
    expect(homeSubtitle('Base', null)).toBe('Base scenario · no official forecast to compare with yet')
    expect(homeSubtitle('Base', official, 'this is the last official forecast')).toBe('Base scenario · this is the last official forecast')
  })
})
