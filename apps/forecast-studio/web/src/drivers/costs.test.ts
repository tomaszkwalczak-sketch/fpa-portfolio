import { describe, expect, it } from 'vitest'
import type { Calc, Context, Scenario } from '../api/types'
import { movedNotice } from '../shell/moved'
import { capexOutput, costBasis, costGroups, costReference, costsOutput, fxOutput, oneOffOf, seasonNote, seasonTag, setCostMethod, type Row, type Section } from './model'
import { sampleDrivers } from './testData'

const twelve = (v: number) => Array<number>(12).fill(v)
const rows = (sections: Section[]): Record<string, Row> => Object.fromEntries(sections.flatMap((s) => s.rows).map((r) => [r.id, r]))

const accounts = [
  { code: '4010', name: 'Subscription', kind: 'rev', function: null },
  { code: '5010', name: 'Hosting', kind: 'np', function: 'COGS' },
  { code: '5020', name: 'Support Payroll', kind: 'pay', function: 'COGS' },
  { code: '6040', name: 'Marketing', kind: 'np', function: 'S&M' },
]

/** One revenue account and three cost accounts; `adjust` is an adjustment on Marketing, already inside `pl`. */
function answers(adjust = 0, fxBudgetRate: number | null = 1.08) {
  const ctx = { dims: { accounts }, fxActualRate: 1.07, fxBudgetRate } as unknown as Context
  const before = { '4010': twelve(1_000), '5010': twelve(100), '5020': twelve(200), '6040': twelve(50) }
  const pl = { ...before, '6040': twelve(50 + adjust) }
  const calc = {
    detail: {
      pl,
      plBeforeAdjustments: before,
      capex: { pct: twelve(10), hire: twelve(5), one: twelve(0), tot: twelve(15) },
      cash: { freeCashFlow: twelve(400) },
      fx: { rate: twelve(1.1), naUsd: twelve(500), naEur: twelve(454) },
    },
    // at the last actual rate: 30 more revenue, 6 more hosting, 2 more marketing
    plConstantCurrency: { ...pl, '4010': twelve(1_030), '5010': twelve(106), '6040': twelve(52 + adjust) },
  } as unknown as Calc
  const scenario = { series: { revenue: twelve(1_000), ebitda: twelve(650 - adjust), cash: twelve(9_000) } } as unknown as Scenario
  return { ctx, calc, scenario }
}

describe('costs', () => {
  it('groups the cost accounts by function and leaves revenue out', () => {
    expect(costGroups(accounts as Context['dims']['accounts']).map((g) => [g.name, g.accounts.map((a) => a.code)])).toEqual([
      ['Cost of goods sold', ['5010', '5020']],
      ['Sales and marketing', ['6040']],
    ])
  })

  it('names the unit of every method', () => {
    expect(costBasis('5010', 'COGS', 'pctRev').text).toBe('% of subscription and usage revenue')
    expect(costBasis('6040', 'S&M', 'pctRev')).toEqual({ text: '% of total revenue', max: 100 })
    expect(costBasis('6120', 'R&D', 'perHead').text).toBe('€ per R&D employee a month')
    expect(costBasis('6240', 'G&A', 'perHead').text).toBe('€ per employee a month')
    expect(costBasis('6220', 'G&A', 'fixed').text).toBe('€ a month')
  })

  it('writes the last 12 months in the unit of the method', () => {
    expect([costReference('pctRev', 8.6123), costReference('perHead', 139.314), costReference('fixed', 34_125.8)]).toEqual(['8.61%', '€139.31', '€34,126'])
  })

  it('fills in the last 12 months of the new method when the method changes', () => {
    const d = sampleDrivers()
    d.costs.acc = { '6040': { method: 'pctRev', val: 99, seas: twelve(1), py: twelve(1) } }
    const history = { '6040': { fixed: { val: 5_000, seas: twelve(1.2) } } } as unknown as Context['costHistory']
    setCostMethod(d, '6040', 'fixed', history)
    expect(d.costs.acc['6040']).toEqual({ method: 'fixed', val: 5_000, seas: twelve(1.2), py: twelve(1.2) })
    expect(d.costs.acc['6040'].seas).not.toBe(history['6040'].fixed.seas) // a copy
    expect(seasonTag(d.costs.acc['6040'])).toBe('Last year')
  })

  it('says whether the seasonality is last year, flat or typed', () => {
    const py = [1.5, ...Array<number>(11).fill(0.9)]
    expect(seasonTag({ seas: [...py], py })).toBe('Last year')
    expect(seasonTag({ seas: twelve(1), py })).toBe('Flat')
    expect(seasonTag({ seas: [2, ...py.slice(1)], py })).toBe('Custom')
    expect(seasonNote(twelve(1.1), 'cost')).toBe('The 12 values average 1.10, so the year has 10% more cost than with flat seasonality.')
  })

  it('accepts a one-off only with an amount above zero and a description', () => {
    expect(oneOffOf(' 25000 ', ' Conference ')).toEqual({ amt: 25_000, desc: 'Conference' })
    for (const [amount, text] of [['', 'x'], ['0', 'x'], ['-5', 'x'], ['25,000', 'x'], ['100', '  ']]) expect(oneOffOf(amount, text)).toBeNull()
  })

  it('adds up by function, by type and to EBITDA, with adjustments on their own line', () => {
    const { ctx, calc, scenario } = answers(7)
    const out = costsOutput(ctx, calc, scenario)
    const r = rows(out)
    expect(r['cost-5020'].tag).toBe('from People')
    expect(r['cost-6040'].values[0]).toBe(50) // before the adjustment
    expect(r['adjustments-S&M'].values[0]).toBe(7)
    expect(r['function-S&M'].values[0]).toBe(57)
    expect(r['adjustments-COGS']).toBeUndefined()
    expect(r['function-COGS'].total).toBe(12 * 300)
    expect(r['type-pay'].total + r['type-np'].total).toBe(r.costs.total)
    expect(r.costs.total).toBe(r['function-COGS'].total + r['function-S&M'].total)
    expect(r.revenue.total - r.costs.total).toBe(12 * 643)
    expect(r.ebitda.total).toBe(12 * 643)
  })
})

describe('capex and FX tables', () => {
  it('shows capex by category and its effect, with cash at the end of the year', () => {
    const { calc, scenario } = answers()
    const r = rows(capexOutput(calc, scenario))
    expect(r['capex-pct'].total + r['capex-hire'].total + r['capex-one'].total).toBe(r.capex.total)
    expect(r.fcf.total).toBe(4_800)
    expect(r.cash.total).toBe(9_000) // the balance, not a sum
  })

  it('leads from EBITDA at constant currency to EBITDA, line by line', () => {
    const { ctx, calc, scenario } = answers()
    const r = rows(fxOutput(ctx, calc, scenario))
    expect([r['fx-revenue'].values[0], r['fx-hosting'].values[0], r['fx-other'].values[0]]).toEqual([-30, 6, 2])
    expect(r['ebitda-constant'].values[0]).toBe(1_030 - 106 - 200 - 52)
    expect(r['ebitda-constant'].total + r['fx-revenue'].total + r['fx-hosting'].total + r['fx-other'].total).toBe(r.ebitda.total)
    expect(r.rate.total).toBeCloseTo(1.1) // an average, not a sum
    expect(r['rate-actual'].total).toBeCloseTo(1.07)
    expect(r['rate-budget'].values).toEqual(twelve(1.08))
  })

  it('leaves the Budget rate out when the database has none', () => {
    const { ctx, calc, scenario } = answers(0, null)
    expect(rows(fxOutput(ctx, calc, scenario))['rate-budget']).toBeUndefined()
  })
})

describe('the notice after a monthly roll', () => {
  it('names the month, or the months', () => {
    expect(movedNotice(undefined)).toBeNull()
    expect(movedNotice([])).toBeNull()
    expect(movedNotice(['2026-12-31'])).toBe('Your draft moved to the new month: Dec 26 is now an actual.')
    expect(movedNotice(['2026-12-31', '2027-01-31', '2027-02-28'])).toBe('Your draft moved to the new months: Dec 26 to Feb 27 are now actuals.')
  })
})
