// Saved drafts (milestone 4.9): the rules the pages share. No React here, so they are tested on their own.
import { ApiError } from '../api/client'
import type { NewVersionSource, SavedDrafts } from '../api/types'

export const SAVED_QUERY = ['saved-drafts'] as const

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const NAME_MAX = 30

/** The name offered in the box, and always a free one (the server needs names to be unique): the draft you opened with " (2)" after it
 *  when that name is used, or "Draft 12 Dec", with " (2)" and so on when that is used too. */
export function suggestedName(fromSaved: string | null | undefined, taken: readonly string[], today: Date): string {
  const used = new Set(taken.map((n) => n.trim().toLowerCase()))
  const first = fromSaved || `Draft ${today.getDate()} ${MONTHS[today.getMonth()]}`
  if (!used.has(first.trim().toLowerCase())) return first
  const root = first.replace(/ \(\d+\)$/, '')
  for (let n = 2; n < 100; n++) {
    const tail = ` (${n})`
    const name = root.slice(0, NAME_MAX - tail.length).trimEnd() + tail
    if (!used.has(name.toLowerCase())) return name
  }
  return first
}

/** The first sentence of "Save your current draft first?", worded for the action that was taken. */
export function replaceLead(source: NewVersionSource, savedName: string | null): string {
  const what =
    source === 'saved'
      ? `Opening ${savedName ? `“${savedName}”` : 'a saved draft'}`
      : source === 'official'
        ? 'Starting again with the last official forecast'
        : source === 'mine'
          ? 'Starting again with your published version'
          : 'Starting again with the default drivers'
  return `${what} replaces the draft you are working on.`
}

/** The draft being worked on has changes that exist nowhere else (and saving is possible): replacing it needs a place for them. */
export const mustAsk = (saved: SavedDrafts): boolean => saved.available && saved.unsaved

export type SaveProblem =
  | { kind: 'taken'; message: string } // the name is used: offer to replace that saved draft
  | { kind: 'full'; message: string } // five saved drafts already
  | { kind: 'text'; message: string } // the text filter said no
  | { kind: 'other'; message: string }

export function saveProblem(error: unknown): SaveProblem {
  if (!(error instanceof ApiError)) return { kind: 'other', message: 'Saving did not work. Please try again.' }
  if (error.code === 'name_taken') return { kind: 'taken', message: error.message }
  if (error.code === 'saved_limit') return { kind: 'full', message: error.message }
  if (error.code === 'refused_text') return { kind: 'text', message: error.message }
  return { kind: 'other', message: error.message }
}

/** The note under the name box. */
export const keptNote = (limit: number) =>
  `Saved drafts are kept 30 days after your last visit, up to ${limit}. You find them under Work on in the version menu at the top.`
