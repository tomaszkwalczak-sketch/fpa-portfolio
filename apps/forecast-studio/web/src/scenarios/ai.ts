// The AI scenario as plain functions (milestone 4.8). The server asks Claude, checks every value and calculates the effect;
// here the page only keeps, adds and removes the visitor's own scenarios and words the counter.
import type { AiStatus, Drivers } from '../api/types'
import type { Draft } from '../app/draft'

export const MAX_OWN_SCENARIOS = 5
export const MAX_AI_TEXT = 500

/** The counter in the top bar. Nothing until the server has answered: a number the page made up would be wrong. */
export function counterText(status: AiStatus | undefined): string | null {
  if (!status) return null
  if (status.reason === 'off') return 'AI is off'
  if (status.reason === 'resting') return 'AI is resting for today'
  if (status.reason === 'network_limit') return 'No AI runs left today'
  return `${status.runsLeft} AI ${status.runsLeft === 1 ? 'run' : 'runs'} left this hour`
}

export const isOwn = (draft: Pick<Draft, 'custom'>, id: string) => draft.custom.some((c) => c.id === id)

/** A side of the bridge or a view that points at a scenario which is gone falls back to `fallback`. */
export const existingSide = (draft: Pick<Draft, 'custom'>, id: string, fallback: string) =>
  ['base', 'up', 'down', 'budget', 'published'].includes(id) || isOwn(draft, id) ? id : fallback

/** What a proposal was calculated from. When this changes, the proposal is out of date. */
export const proposalInputs = (draft: Pick<Draft, 'drivers' | 'adjustments'>) => JSON.stringify([draft.drivers, draft.adjustments])

export function addScenario(draft: Draft, id: string, name: string, drivers: Drivers): Partial<Draft> {
  return { custom: [...draft.custom.filter((c) => c.id !== id), { id, name, drivers }] }
}

/** Takes the scenario out together with everything that was about it, so a later scenario with the same id starts clean. */
export function removeScenario(draft: Draft, id: string): Partial<Draft> {
  const align = { ...draft.align }
  delete align[id]
  return {
    custom: draft.custom.filter((c) => c.id !== id),
    align,
    // a note about a scenario carries its id as one part of the note id (cov-ai1, drv-ai1-…, neg-ai1-…)
    acknowledgements: draft.acknowledgements.filter((a) => !a.noteId.split('-').includes(id)),
    ui: draft.ui.selected === id ? { ...draft.ui, selected: 'base' } : draft.ui,
  }
}
