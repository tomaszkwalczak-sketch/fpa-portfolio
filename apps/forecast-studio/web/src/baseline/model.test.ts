import { describe, expect, it } from 'vitest'
import { acknowledged, chooseMethod, formatRunTime, hiddenMethods, legendName, testCaption } from './model'

describe('method choice', () => {
  it('stores a different method and forgets it when the most accurate is chosen again', () => {
    const chosen = chooseMethod({}, '4010:EMEA', 'AutoARIMA', 'Theta')
    expect(chosen).toEqual({ '4010:EMEA': 'AutoARIMA' })
    expect(chooseMethod(chosen, '4010:EMEA', 'Theta', 'Theta')).toEqual({})
  })
})

describe('acknowledged items', () => {
  const acks = [
    { noteId: 'gap', text: 'Gap +4.3%', comment: 'new partners' },
    { noteId: 'overlap', text: 'Two adjustments overlap', comment: 'intended' },
  ]

  it('shows todays wording, remembers the old one, and marks an issue that has gone', () => {
    const [gap, overlap] = acknowledged(acks, [{ id: 'gap', severity: 'amber', text: 'Gap +8.0%', target: {} }])
    expect(gap).toEqual({ noteId: 'gap', text: 'Gap +8.0%', comment: 'new partners', gone: false, was: 'Gap +4.3%' })
    expect(overlap).toEqual({ noteId: 'overlap', text: 'Two adjustments overlap', comment: 'intended', gone: true, was: null })
  })
})

it('writes the run time the same way in every browser', () => {
  expect(formatRunTime('2026-12-07T22:49:53Z')).toBe('7 Dec 2026, 22:49 UTC')
})

describe('the chart legend', () => {
  const months = ['2026-03-01', '2026-04-01', '2026-05-01', '2026-06-01', '2026-07-01', '2026-08-01', '2026-09-01', '2026-10-01', '2026-11-01']
  it('says in plain words what the test period is', () => {
    expect(testCaption(months, months.slice(-6))).toBe('Test: each method forecast Jun–Nov 26 from data up to May 26; compared with the actuals')
    const across = ['2025-11-01', '2025-12-01', '2026-01-01', '2026-02-01', '2026-03-01', '2026-04-01', '2026-05-01']
    expect(testCaption(across, across.slice(-6))).toBe('Test: each method forecast Dec 25–May 26 from data up to Nov 25; compared with the actuals')
    expect(testCaption(months, [])).toBe('')
  })

  it('names what "Same as last year" repeats', () => {
    expect(legendName('SeasonalNaive', 'Same as last year')).toBe('Same as last year (last year’s values)')
    expect(legendName('Theta', 'Theta')).toBe('Theta')
  })

  it('draws every method until the visitor hides one, and always draws the selected one', () => {
    expect([...hiddenMethods('AutoARIMA', new Set())]).toEqual([])
    expect([...hiddenMethods('AutoARIMA', new Set(['Theta', 'SeasonalNaive']))]).toEqual(['Theta', 'SeasonalNaive'])
    expect(hiddenMethods('Theta', new Set(['Theta'])).has('Theta')).toBe(false)
  })
})
