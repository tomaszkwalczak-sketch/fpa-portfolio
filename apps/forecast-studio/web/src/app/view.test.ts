import { describe, expect, it } from 'vitest'
import type { Context } from '../api/types'
import type { Viewing } from './draft'
import type { Kpis } from '../api/types'
import { contextFor, exportFileName, inSentence, publishedKpis, recalculatedNote, viewBarLead, viewParams } from './view'

const ctx = { draftLabel: 'Your draft', lastPublished: { name: 'FC Dec-26' } } as unknown as Context
const view = (target: Viewing['target'], name: string): Viewing => ({ target, ref: target, name, scenarioName: 'Base', publishedAt: null, matches: true, note: 'ok', storedKpis: null, storedSeries: null })

describe('contextFor', () => {
  it('is the context as it is when nothing is being viewed', () => {
    expect(contextFor(ctx, null)).toBe(ctx)
  })
  it('puts the viewed version where the draft was and stops comparing the last official forecast with itself', () => {
    const out = contextFor(ctx, view('official', 'FC Dec-26'))
    expect(out.draftLabel).toBe('FC Dec-26')
    expect(out.lastPublished).toBeNull()
  })
  it('keeps the last official forecast as a comparison for your own published version', () => {
    const out = contextFor(ctx, view('mine', 'Board case · v12'))
    expect(out.draftLabel).toBe('Board case · v12')
    expect(out.lastPublished).toEqual({ name: 'FC Dec-26' })
  })
})

describe('export of a viewed version', () => {
  it('asks the server for that version, and the file says which one', () => {
    expect(viewParams(null)).toEqual({})
    expect(viewParams(view('mine', 'x'))).toEqual({ version: 'mine' })
    expect(viewParams({ ...view('mine', 'x'), ref: 48 })).toEqual({ version: '48' }) // one of your published versions, by its number
    expect(exportFileName('xlsx', null)).toBe('forecast-studio-pl.xlsx')
    expect(exportFileName('xlsx', view('official', 'FC Dec-26'))).toBe('forecast-studio-pl-FC-Dec-26.xlsx')
    expect(exportFileName('csv', view('mine', '  Board case · v12 '))).toBe('forecast-studio-pl-Board-case-v12.csv')
  })
})

describe('inSentence', () => {
  it('lowers "Your draft" and leaves a version name alone', () => {
    expect(inSentence('Your draft')).toBe('your draft')
    expect(inSentence('FC Dec-26')).toBe('FC Dec-26')
  })
})

describe('what the bar at the top says about the comparisons', () => {
  it('says the last official forecast is compared with the Budget only, as the pages do', () => {
    expect(viewBarLead(view('official', 'FC Dec-26'), 'FC Dec-26')).toBe(
      'Every page shows it as the Base scenario, compared with the Budget. Your own draft is kept as it is.',
    )
  })
  it('says your own version is compared with the last official forecast and the Budget', () => {
    expect(viewBarLead(view('mine', 'Board case · v12'), 'FC Dec-26')).toBe(
      'Every page shows it as the Base scenario, compared with the last official forecast (FC Dec-26) and the Budget. Your own draft is kept as it is.',
    )
  })
  it('compares with the Budget only when there is no official forecast to name', () => {
    expect(viewBarLead(view('mine', 'x'), null)).toContain('compared with the Budget.')
  })
})

describe('the figures as published (4.11c)', () => {
  const stored = { revenue: 36_600_000 } as Kpis
  it('are those stored for the scenario the version was published as, and nothing for another scenario', () => {
    const v = { ...view('mine', 'Board case · v48'), storedKpis: stored }
    expect(publishedKpis(v, 'Base')).toBe(stored)
    expect(publishedKpis(v, 'Downside')).toBeNull()
    expect(publishedKpis(view('mine', 'x'), 'Base')).toBeNull()
    expect(publishedKpis(null, 'Base')).toBeNull()
  })
  it('say on a page that can only recalculate that it does', () => {
    expect(recalculatedNote(null)).toBe('')
    expect(recalculatedNote(view('mine', 'x'))).toContain("recalculated with today's engine")
  })
})
