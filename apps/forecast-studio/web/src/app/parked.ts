// Draft switching (milestone 4.10f). The draft you work on lives on the server. When you open another draft while this one has changes
// that exist nowhere else, those changes are set aside in this browser as "Unsaved draft": one place only, so you can come back to it
// and swap. It is not in the database (it appears there only after "Save as…") and it is gone on a new visit, after two idle hours.
// No React here, so the rules are tested on their own.
import type { Draft } from './draft'

export const PARKED_KEY = 'fs.parked'
export const SEEN_KEY = 'fs.seen'
/** A visit that starts after this much idle time begins from a clean Base. */
export const IDLE_MS = 2 * 60 * 60 * 1000
export const CLEAN_START = 'Starting from a clean Base. Your saved drafts are under Work on.'

export interface Parked {
  draft: Draft
  /** When it was set aside (ISO). */
  parkedAt: string
}

type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>
const browserStore = (): Store | null => {
  try {
    return typeof localStorage === 'undefined' ? null : localStorage
  } catch {
    return null // storage blocked by the browser
  }
}

/** What happens to the draft being worked on when it is replaced by another one:
 *  replace = nothing to lose; park = set it aside (the place is free); ask = it has changes and the place is taken, so the visitor
 *  chooses (save it under a name, or replace it). */
export type SwitchPlan = 'replace' | 'park' | 'ask'
export function switchPlan(unsaved: boolean, hasParked: boolean): SwitchPlan {
  if (!unsaved) return 'replace'
  return hasParked ? 'ask' : 'park'
}

export const isNewVisit = (lastSeen: number | null, now: number): boolean => lastSeen !== null && now - lastSeen > IDLE_MS

export function readParked(store: Store | null = browserStore()): Parked | null {
  try {
    const raw = store?.getItem(PARKED_KEY)
    if (!raw) return null
    const found = JSON.parse(raw) as Partial<Parked>
    if (!found || typeof found.parkedAt !== 'string' || !found.draft || typeof found.draft !== 'object' || !found.draft.ui) return null
    return { draft: found.draft, parkedAt: found.parkedAt }
  } catch {
    return null
  }
}

export function writeParked(draft: Draft, now: Date = new Date(), store: Store | null = browserStore()): Parked {
  const parked: Parked = { draft, parkedAt: now.toISOString() }
  try {
    store?.setItem(PARKED_KEY, JSON.stringify(parked))
  } catch {
    /* storage full or blocked: the draft is then simply replaced, as before 4.10f */
  }
  return parked
}

export function clearParked(store: Store | null = browserStore()): void {
  try {
    store?.removeItem(PARKED_KEY)
  } catch {
    /* nothing to clear */
  }
}

export function readSeen(store: Store | null = browserStore()): number | null {
  try {
    const n = Number(store?.getItem(SEEN_KEY))
    return Number.isFinite(n) && n > 0 ? n : null
  } catch {
    return null
  }
}

export function touchSeen(now: number = Date.now(), store: Store | null = browserStore()): void {
  try {
    store?.setItem(SEEN_KEY, String(now))
  } catch {
    /* nothing to remember */
  }
}

/** The second line of the "Unsaved draft" row. */
export function parkedNote(parked: Parked, now: Date = new Date()): string {
  const minutes = Math.max(0, Math.round((now.getTime() - new Date(parked.parkedAt).getTime()) / 60_000))
  const ago = minutes < 1 ? 'just now' : minutes < 60 ? `${minutes} min ago` : `${Math.round(minutes / 60)} h ago`
  const from = parked.draft.ui.fromSaved
  return `${from ? `Changed from “${from}”` : 'Not saved anywhere yet'} · set aside ${ago}`
}
