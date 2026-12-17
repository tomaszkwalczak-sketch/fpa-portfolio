import { describe, expect, it } from 'vitest'
import type { Kpis } from '../api/types'
import {
  checkInput,
  editDrivers,
  inputText,
  kpiStrip,
  mixWarning,
  parseNumber,
  peopleOutput,
  reaches,
  regionOf,
  regionSummary,
  resetScenario,
  revenueOutput,
  seasonNote,
  tabOf,
  type Row,
  type Section,
} from './model'
import { sampleAnswers, sampleDraft, sampleDrivers } from './testData'

const rows = (sections: Section[]): Record<string, Row> => Object.fromEntries(sections.flatMap((s) => s.rows).map((r) => [r.id, r]))

describe('typed numbers', () => {
  it('reads a number, taking a comma as the decimal mark only when it cannot be a thousands separator', () => {
    expect(parseNumber(' 12.5 ')).toBe(12.5)
    expect(parseNumber('3,5')).toBe(3.5)
    expect(parseNumber('-1')).toBe(-1)
    for (const bad of ['', 'abc', '1,000', '1 000', '12%', '1e3', '.']) expect(parseNumber(bad)).toBeNull()
  })

  it('rejects values outside the limits and fractions where a whole number is needed', () => {
    expect(checkInput('20', 0, 20, true)).toBe(20)
    expect(checkInput('21', 0, 20, true)).toBeNull()
    expect(checkInput('1.5', 0, 20, true)).toBeNull()
    expect(checkInput('-1', 0, 100)).toBeNull()
  })

  it('shows a stored value rounded, without separators', () => {
    expect(inputText(98.2214)).toBe('98.22')
    expect(inputText(12081.1, 0)).toBe('12081')
  })
})

describe('editing a scenario', () => {
  it('copies the starting drivers on the first change and builds on the copy afterwards', () => {
    const from = sampleDrivers()
    const first = { ...sampleDraft(), ...editDrivers(sampleDraft(), 'base', from, (d) => void (d.uplift = 5)) }
    expect(first.drivers?.uplift).toBe(5)
    expect(from.uplift).toBe(3) // the defaults are not touched
    const second = { ...first, ...editDrivers(first, 'base', from, (d) => void (d.usagePct = 9)) }
    expect([second.drivers?.uplift, second.drivers?.usagePct]).toEqual([5, 9])
  })

  it('gives Upside its own drivers without touching Base, and "follow Base again" removes them', () => {
    const edited = { ...sampleDraft(), ...editDrivers(sampleDraft(), 'up', sampleDrivers(), (d) => void (d.uplift = 5)) }
    expect(edited.drivers).toBeNull()
    expect(edited.overrides.up?.uplift).toBe(5)
    expect({ ...edited, ...resetScenario(edited, 'up') }.overrides).toEqual({})
  })

  it('reset clears the drivers and the alignment that could be undone, and nothing else', () => {
    const draft = sampleDraft({
      drivers: sampleDrivers(),
      overrides: { up: sampleDrivers() },
      align: { base: { factor: 0.5, appliedAt: 't' }, up: { factor: 0.9, appliedAt: 't' } },
      methods: { '4010:North': 'Theta' },
    })
    const after = { ...draft, ...resetScenario(draft, 'base') }
    expect(after.drivers).toBeNull()
    expect(Object.keys(after.align)).toEqual(['up'])
    expect(after.overrides.up).toBeDefined()
    expect(after.methods).toEqual(draft.methods)
  })
})

describe('the address', () => {
  it('opens the tab and region a Home note points to, and falls back otherwise', () => {
    expect(tabOf('people')).toBe('people')
    expect(tabOf('nonsense')).toBe('revenue')
    expect(regionOf('2', 4)).toBe(2)
    expect(regionOf('all', 4)).toBe('all')
    expect(regionOf('9', 4)).toBe(0)
    expect(regionOf(null, 4)).toBe(0)
  })
})

describe('warnings and hints', () => {
  it('warns when the product split is not 100', () => {
    expect(mixWarning([45.8, 31.7, 22.5])).toBeNull()
    expect(mixWarning([50, 40, 20])).toBe('The split adds up to 110.0%, so it is scaled to 100%.')
    expect(mixWarning([0, 0, 0])).toContain('no new business')
  })

  it('says what a season that does not average 1 does to the year', () => {
    expect(seasonNote(Array(12).fill(1))).toBeNull()
    expect(seasonNote(Array(12).fill(1.1))).toBe('The 12 values average 1.10, so the year has 10% more new business than the monthly amount × 12.')
  })

  it('says when pipeline created reaches the forecast', () => {
    const months = sampleAnswers().ctx.months
    expect(reaches(0, 3, months)).toBe('Apr 27')
    expect(reaches(9, 3, months)).toBeNull()
  })
})

describe('the KPI strip', () => {
  const kpis = { revenue: 36_500_000, ebitda: 4_400_000, arrEnd: 35_400_000, cashEnd: 24_800_000, lowestCash: 20_100_000, lowestCashMonth: 0 } as Kpis

  it('shows the change against the default drivers', () => {
    const strip = kpiStrip(kpis, { ...kpis, revenue: 36_000_000, ebitda: 4_900_000 }, sampleAnswers().ctx.months, '2026-11-30')
    expect(strip.map((k) => k.label)).toEqual(['ARR at Dec 27', 'Revenue, 12 months', 'EBITDA, 12 months', 'Cash at Dec 27'])
    expect(strip[0]).toMatchObject({ delta: '€0 vs default drivers', tone: '' })
    expect(strip[1]).toMatchObject({ value: '€36.5M', delta: '+€500K vs default drivers', tone: 'up' })
    expect(strip[2]).toMatchObject({ delta: '−€500K vs default drivers', tone: 'dn' })
    expect(strip[3].extra).toBe('lowest €20.1M in Jan 27')
    expect(strip[0].extra).toBe('end of forecast · USD at the Nov 26 rate')
    expect(strip[0].tip).toMatch(/without exchange-rate noise/)
  })
})

describe('what the revenue drivers produce', () => {
  it('lays out a bridge that closes in the 12-month column', () => {
    const { ctx, calc, scenario } = sampleAnswers()
    const r = rows(revenueOutput(ctx, calc, scenario, 0))
    const flows = r.nb.total + r.exp.total + r.up.total + r.con.total + r.churn.total
    expect(r.open.total).toBe(1_000) // the first month's opening, not a sum
    expect(r.con.total).toBe(-60)
    expect(r.open.total + flows).toBe(1_000 + 12 * (100 + 20 - 5 - 15))
    expect(r.close.total).toBe(1_100) // the last month's closing
  })

  it('adds up to total revenue, with the adjustments on a line of their own', () => {
    const plain = sampleAnswers()
    const a = rows(revenueOutput(plain.ctx, plain.calc, plain.scenario, 'all'))
    expect(a.adjustments).toBeUndefined()
    expect(a['product-0'].total + a['product-1'].total).toBe(a.subscription.total)
    expect(a.subscription.total + a.usage.total + a.services.total).toBe(a.revenue.total)

    const adjusted = sampleAnswers(-50)
    const b = rows(revenueOutput(adjusted.ctx, adjusted.calc, adjusted.scenario, 'all'))
    expect(b.adjustments.total).toBe(-600)
    expect(b.subscription.total + b.usage.total + b.services.total + b.adjustments.total).toBe(b.revenue.total)
  })

  it('summarises the regions', () => {
    const { ctx, calc } = sampleAnswers()
    expect(regionSummary(ctx, calc).map((r) => [r.name, r.newBusiness, r.arrEnd])).toEqual([
      ['North', 1_200, 1_100],
      ['South', 2_400, 2_200],
    ])
  })
})

describe('what the people drivers produce', () => {
  it('adds the payroll accounts to the total, adjustments on a line of their own', () => {
    const { ctx, calc, scenario } = sampleAnswers(25)
    const r = rows(peopleOutput(ctx, calc, scenario))
    expect(r['pay-6010'].total + r['pay-6020'].total + r.adjustments.total).toBe(r.payroll.total)
    expect(r.hires.total).toBe(12)
    expect(r.leavers.total).toBe(6)
    expect(r['cph-0'].total).toBe(30) // an average, not a sum
    expect(r['payroll-share'].total).toBeCloseTo((375 / 1_325) * 100)
  })
})
