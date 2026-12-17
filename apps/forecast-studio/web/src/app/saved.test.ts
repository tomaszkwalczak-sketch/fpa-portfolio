import { describe, expect, it } from 'vitest'
import { ApiError } from '../api/client'
import type { SavedDrafts } from '../api/types'
import { keptNote, mustAsk, replaceLead, saveProblem, suggestedName } from './saved'

const list = (over: Partial<SavedDrafts> = {}): SavedDrafts => ({ available: true, limit: 5, drafts: [], unsaved: false, fromSaved: null, ...over })

describe('suggestedName', () => {
  it('offers the name of the saved draft the work came from', () => {
    expect(suggestedName('Board case', [], new Date(2026, 11, 12))).toBe('Board case')
  })
  it('otherwise a short dated name that fits the 30 characters', () => {
    expect(suggestedName(null, [], new Date(2026, 11, 12))).toBe('Draft 12 Dec')
    expect(suggestedName(undefined, ['Other'], new Date(2027, 0, 3))).toBe('Draft 3 Jan')
  })
  it('is never a name that is already used: a number is added, and counted on', () => {
    const today = new Date(2026, 11, 15)
    expect(suggestedName('Test', ['Test', 'Other'], today)).toBe('Test (2)')
    expect(suggestedName('Test', ['test', 'Test (2)'], today)).toBe('Test (3)')
    expect(suggestedName('Test (2)', ['Test', 'Test (2)'], today)).toBe('Test (3)')
    expect(suggestedName(null, ['Draft 15 Dec'], today)).toBe('Draft 15 Dec (2)')
  })
  it('keeps the 30 characters of a name', () => {
    const long = 'A'.repeat(30)
    const name = suggestedName(long, [long], new Date(2026, 11, 15))
    expect(name).toBe(`${'A'.repeat(26)} (2)`)
    expect(name.length).toBeLessThanOrEqual(30)
  })
})

describe('mustAsk', () => {
  it('asks only when there are unsaved changes and saving is possible', () => {
    expect(mustAsk(list({ unsaved: true }))).toBe(true)
    expect(mustAsk(list({ unsaved: false }))).toBe(false)
  })
  it('never asks before the database can keep saved drafts', () => {
    expect(mustAsk(list({ available: false, unsaved: true }))).toBe(false)
  })
})

describe('saveProblem', () => {
  it('tells a used name, a full list and a refused text apart', () => {
    expect(saveProblem(new ApiError('You already have one', 409, 'name_taken')).kind).toBe('taken')
    expect(saveProblem(new ApiError('You can keep 5', 409, 'saved_limit')).kind).toBe('full')
    expect(saveProblem(new ApiError('No links', 422, 'refused_text'))).toEqual({ kind: 'text', message: 'No links' })
  })
  it('keeps the server’s sentence for anything else and has its own for non-API errors', () => {
    expect(saveProblem(new ApiError('Not ready', 503, 'saved_unavailable'))).toEqual({ kind: 'other', message: 'Not ready' })
    expect(saveProblem(new Error('boom')).message).toBe('Saving did not work. Please try again.')
  })
})

describe('keptNote', () => {
  it('says how long and how many, and where they are', () => {
    expect(keptNote(5)).toContain('30 days')
    expect(keptNote(5)).toContain('up to 5')
    expect(keptNote(5)).toContain('Work on')
    expect(keptNote(5)).not.toContain('Publish')
  })
})

describe('replaceLead', () => {
  it('names the action that was taken', () => {
    expect(replaceLead('saved', 'Test')).toBe('Opening “Test” replaces the draft you are working on.')
    expect(replaceLead('saved', null)).toBe('Opening a saved draft replaces the draft you are working on.')
    expect(replaceLead('defaults', null)).toBe('Starting again with the default drivers replaces the draft you are working on.')
    expect(replaceLead('official', null)).toContain('last official forecast')
    expect(replaceLead('mine', null)).toContain('your published version')
  })
})
