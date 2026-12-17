import { describe, expect, it } from 'vitest'
import type { Calc, Check } from '../api/types'
import { landingTarget, targetLocation } from '../shell/target'
import {
  figureRows,
  freeCashFlows,
  millions,
  orderChecks,
  publishedLine,
  publishLine,
  readiness,
  refreshSentence,
  shownTotals,
  suggestedName,
  differenceText,
  errorBars,
  verdict,
} from './model'

const TIMES = ['08:00', '10:00', '12:00', '14:00', '16:00', '18:00', '20:00', '23:00']
const check = (id: string, status: Check['status'], blocks: boolean, comment: string | null = null): Check => ({ id, status, blocks, comment, text: id })

describe('which scenario is published', () => {
  const all = ['Base', 'Upside', 'Downside', 'AI scenario 1 (Custom)']
  it('names the one scenario and the ones that are not published', () => {
    expect(publishLine(all, 'AI scenario 1 (Custom)')).toEqual({
      you: 'You publish: AI scenario 1 (Custom).',
      not: 'Base, Upside and Downside are not published.',
    })
    expect(publishLine(all, 'Base').you).toBe('You publish: Base scenario.')
    expect(publishLine(all, 'Base').not).toBe('Upside, Downside and AI scenario 1 (Custom) are not published.')
  })
  it('handles one other scenario and none', () => {
    expect(publishLine(['Base', 'Upside'], 'Base').not).toBe('Upside is not published.')
    expect(publishLine(['Base'], 'Base').not).toBe('')
  })
  it('says the same after publishing, without listing scenarios that may be gone', () => {
    expect(publishedLine('Downside')).toBe('You published: Downside scenario. Only this scenario is in Power BI; the other scenarios were not published.')
    expect(publishedLine('AI scenario 2 (Custom)')).toContain('You published: AI scenario 2 (Custom).')
  })
})

describe('checks', () => {
  const list = [check('ok', 'pass', false), check('seen', 'warning', false, 'fine'), check('warn', 'warning', true), check('bad', 'fail', true)]

  it('puts what stops the publish first', () => {
    expect(orderChecks(list).map((c) => c.id)).toEqual(['bad', 'warn', 'seen', 'ok'])
  })

  it('says in one sentence what is missing', () => {
    expect(readiness(list)).toBe('Not ready yet: 1 item has to be fixed and 1 item needs your comment.')
    expect(readiness([check('a', 'warning', true), check('b', 'warning', true)])).toBe('Not ready yet: 2 items need your comment.')
    expect(readiness([check('ok', 'pass', false)])).toBe('All checks passed.')
  })
})

describe('the figures', () => {
  const calc = {
    selected: 'up',
    scenarios: [
      { id: 'base', kpis: { revenue: 1, ebitda: 1, arrEnd: 1, cashEnd: 1, fcf: 1 } },
      { id: 'up', kpis: { revenue: 36_000_000, ebitda: 4_800_000, arrEnd: 35_000_000, cashEnd: 24_000_000, fcf: -420_000 } },
    ],
    detail: { cash: { interest: [10_000, 20_000] } },
  } as unknown as Calc

  it('are the selected scenario as the page shows it', () => {
    expect(shownTotals(calc)).toEqual({ revenue: 36_000_000, ebitda: 4_800_000, closingArr: 35_000_000, closingCash: 24_000_000 })
    expect(freeCashFlows(calc)).toEqual({ fcf: -420_000, withInterest: -390_000 })
  })

  it('use one style, with both free cash flow definitions', () => {
    expect([millions(36_630_696), millions(-420_000), millions(null)]).toEqual(['€36.63M', '−€0.42M', '–'])
    const rows = figureRows({ revenue: 1e6, ebitda: 2e6, closingArr: 3e6, closingCash: 4e6, fcf: 5e6, fcfWithInterest: 6e6 }, 'Sep 27')
    expect(rows.map((r) => `${r.label}: ${r.value}`)).toEqual([
      'Revenue: €1.00M',
      'EBITDA: €2.00M',
      'ARR at Sep 27: €3.00M',
      'Cash at Sep 27: €4.00M',
      'Free cash flow before interest: €5.00M',
      'Free cash flow with interest: €6.00M',
    ])
  })
})

describe('the next Power BI refresh', () => {
  // 11:30 UTC in December is 12:30 in Warsaw
  const published = '2026-12-11T11:30:00Z'

  it('is the first one after the publish', () => {
    expect(refreshSentence(published, TIMES, new Date('2026-12-11T11:31:00Z'))).toBe('Published. Visible in Power BI after the next refresh at 14:00 CET.')
  })

  it('can be tomorrow morning', () => {
    const late = '2026-12-11T22:30:00Z' // 23:30 in Warsaw
    expect(refreshSentence(late, TIMES, new Date('2026-12-11T22:31:00Z'))).toBe('Published. Visible in Power BI after the next refresh at 08:00 CET tomorrow.')
  })

  it('is told in the past tense once it is over, and follows summer time', () => {
    expect(refreshSentence(published, TIMES, new Date('2026-12-12T09:00:00Z'))).toBe('Published. The first Power BI refresh after that was at 14:00 CET on 11 Dec.')
    // 11:30 UTC in July is 13:30 in Warsaw
    expect(refreshSentence('2027-07-01T11:30:00Z', TIMES, new Date('2027-07-01T11:31:00Z'))).toContain('at 14:00 CET.')
  })
})

describe('Review', () => {
  it('goes to the page the check points at, with the place on it', () => {
    expect(targetLocation({ page: 'pl', row: 'rev', month: 3 })).toEqual({ pathname: '/pl', search: 'cell=rev%7C3' })
    expect(targetLocation({ page: 'drivers', tab: 'revenue', region: 2 })).toEqual({ pathname: '/drivers', search: 'tab=revenue&region=2' })
    expect(targetLocation({ page: 'drivers', tab: 'revenue', region: 1, field: 'churnA', flag: 'drv-1-churnA' })).toEqual({
      pathname: '/drivers',
      search: 'tab=revenue&region=1&field=churnA&flag=drv-1-churnA',
    })
    expect(targetLocation({ page: 'adjust', acc: '6040', at: 4, flag: 'ov-6040-4' })).toEqual({ pathname: '/adjust', search: 'acc=6040&at=4&flag=ov-6040-4' })
    expect(targetLocation({ page: 'nowhere' })).toBeNull()
  })

  it('never switches the scenario shown on every page for a covenant on Cash: the covenant card shows that scenario itself', () => {
    expect(landingTarget({ page: 'cash', scenario: 'down' }, 'base', 'cov-down')).toEqual({
      target: { page: 'cash', flag: 'cov-down', view: 'down' },
      switchTo: null,
    })
  })

  it('switches the scenario for a visit to another page only when it differs, and remembers the one to put back', () => {
    const drivers = { page: 'drivers', tab: 'revenue', region: 0, scenario: 'down', field: 'churnA' }
    expect(landingTarget(drivers, 'base', 'drv-down-0-churnA')).toEqual({
      target: { page: 'drivers', tab: 'revenue', region: 0, field: 'churnA', flag: 'drv-down-0-churnA', back: 'base' },
      switchTo: 'down',
    })
    expect(landingTarget(drivers, 'down', 'drv-down-0-churnA').switchTo).toBeNull()
    expect(landingTarget({ page: 'pl', scenario: 'base', row: 'rev', month: 2 }, 'base').switchTo).toBeNull()
  })
})

describe('Compare: the difference column', () => {
  it('uses the units of its row and signs a gain', () => {
    expect(differenceText('money', 1_234_000)).toBe('+1,234')
    expect(differenceText('money', -52_000)).toBe('−52')
    expect(differenceText('money', 300)).toBe('0')
    expect(differenceText('pct', 0.44)).toBe('+0.4pp')
    expect(differenceText('count', 3)).toBe('+3')
    expect(differenceText('money', null)).toBe('–')
    expect(differenceText('head', null)).toBe('')
  })
})

describe('Accuracy: the waterfall of the average miss', () => {
  const steps = [
    { id: 'naive' as const, label: 'Naive', wape: 5.1, change: null },
    { id: 'statistical' as const, label: 'Statistical', wape: 0.4, change: -4.7 },
    { id: 'driversOnly' as const, label: 'Drivers only', wape: 2.0, change: 1.6 },
    { id: 'final' as const, label: 'Final', wape: 2.0, change: 0 },
  ]

  it('starts at the naive miss, moves step by step and ends at the final one', () => {
    const bars = errorBars(steps)
    expect(bars.map((b) => [b.name, b.low, b.high, b.kind, b.label])).toEqual([
      ['Naive', 0, 5.1, 'total', '5.1%'],
      ['Statistical', 0.4, 5.1, 'up', '−4.7pp'],
      ['Drivers', 0.4, 2.0, 'down', '+1.6pp'],
      ['Adjustments', 2.0, 2.0, 'flat', '0.0pp'],
      ['Final', 0, 2.0, 'total', '2.0%'],
    ])
    expect(errorBars([])).toEqual([])
  })

  it('says in words whether a step helped', () => {
    expect(steps.map((s) => verdict(s.change).text)).toEqual(['the starting point', '4.7pp better', '1.6pp worse', 'no change'])
    expect(verdict(-1).tone).toBe('up')
  })
})

describe('the name the publish window starts with', () => {
  it('is the scenario as the page words it, so it follows the scenario that is published', () => {
    expect(suggestedName('Upside', 24, 'FC Jan-27')).toBe('Upside scenario')
    expect(suggestedName('Base', 24, 'FC Jan-27')).toBe('Base scenario')
    expect(suggestedName('AI scenario 1', 24, 'FC Jan-27')).toBe('AI scenario 1')
  })
  it('is cut to what the server accepts, and falls back to the server suggestion without a scenario', () => {
    expect(suggestedName('Downside', 8, 'FC Jan-27')).toBe('Downside')
    expect(suggestedName(undefined, 24, 'FC Jan-27')).toBe('FC Jan-27')
    expect(suggestedName('  ', 24, 'FC Jan-27')).toBe('FC Jan-27')
  })
})
