import { describe, expect, it } from 'vitest'
import type { AiStatus, Drivers } from '../api/types'
import type { Draft } from '../app/draft'
import { addScenario, counterText, existingSide, proposalInputs, removeScenario } from './ai'

const status = (reason: string | null, runsLeft: number): AiStatus => ({ available: reason === null, reason, message: null, runsLeft, runsPerHour: 10 })
const drivers = { marker: 1 } as unknown as Drivers

const draft = {
  drivers: null,
  adjustments: [],
  custom: [
    { id: 'ai1', name: 'AI scenario 1', drivers },
    { id: 'ai2', name: 'AI scenario 2', drivers },
  ],
  align: { base: { month: 1 }, ai1: { month: 2 } },
  acknowledgements: [{ noteId: 'cov-ai1' }, { noteId: 'drv-ai1-EMEA-churn' }, { noteId: 'neg-ai2-6010' }, { noteId: 'gap' }],
  ui: { selected: 'ai1', stepsDone: ['drivers'], bannerDismissed: true },
} as unknown as Draft

describe('the counter in the top bar', () => {
  it('shows the runs left, or why there are none', () => {
    expect(counterText(status(null, 10))).toBe('10 AI runs left this hour')
    expect(counterText(status(null, 1))).toBe('1 AI run left this hour')
    expect(counterText(status('session_limit', 0))).toBe('0 AI runs left this hour')
    expect(counterText(status('network_limit', 0))).toBe('No AI runs left today')
    expect(counterText(status('resting', 0))).toBe('AI is resting for today')
    expect(counterText(status('off', 0))).toBe('AI is off')
  })

  it('shows nothing before the server has answered', () => {
    expect(counterText(undefined)).toBeNull()
  })
})

describe('the visitor’s own scenarios', () => {
  it('adds one after the others and leaves the rest of the draft alone', () => {
    const patch = addScenario(draft, 'ai3', 'AI scenario 3', drivers)
    expect(patch.custom!.map((c) => c.id)).toEqual(['ai1', 'ai2', 'ai3'])
    expect(Object.keys(patch)).toEqual(['custom'])
  })

  it('removes one with everything that was about it', () => {
    const patch = removeScenario(draft, 'ai1')
    expect(patch.custom!.map((c) => c.id)).toEqual(['ai2'])
    expect(Object.keys(patch.align!)).toEqual(['base'])
    expect(patch.acknowledgements!.map((a) => a.noteId)).toEqual(['neg-ai2-6010', 'gap'])
    expect(patch.ui!.selected).toBe('base')
  })

  it('keeps the scenario shown when another one is removed', () => {
    expect(removeScenario(draft, 'ai2').ui!.selected).toBe('ai1')
  })

  it('moves a side of the bridge off a scenario that is gone', () => {
    expect(existingSide(draft, 'ai2', 'down')).toBe('ai2')
    expect(existingSide(draft, 'ai4', 'down')).toBe('down')
    expect(existingSide(draft, 'published', 'base')).toBe('published')
  })

  it('sees a proposal as out of date when the drivers or adjustments change, not the page state', () => {
    const before = proposalInputs(draft)
    expect(proposalInputs({ ...draft, ui: { ...draft.ui, selected: 'up' } } as Draft)).toBe(before)
    expect(proposalInputs({ ...draft, drivers })).not.toBe(before)
    expect(proposalInputs({ ...draft, adjustments: [{}] } as unknown as Draft)).not.toBe(before)
  })
})
