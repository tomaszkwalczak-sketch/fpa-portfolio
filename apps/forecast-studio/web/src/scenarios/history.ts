// The last AI requests, kept in this browser only (milestone 4.10g1). The words a visitor types are never stored on the server
// (FS-51), so the list lives in localStorage: it is still there when the visitor comes back to the tab, and "Clear history" empties it.
// What is kept is the answer as it was shown (changes, what was left out, what it does), without the drivers that Apply needs: a past
// request is read, not applied again. No React here, so the rules are tested on their own.
import type { AiScenario } from '../api/types'

export const HISTORY_KEY = 'fs.aiHistory'
export const HISTORY_MAX = 5

export type Recorded = Omit<AiScenario, 'drivers'>
export interface Entry {
  id: string
  /** When it was asked (ISO). */
  at: string
  text: string
  out: Recorded
  /** The name of the scenario it became, or null while it was not applied. */
  appliedAs: string | null
  /** When the AI asked its one question (4.10g2): what it asked and the button that was clicked (null while unanswered). */
  asked?: { question: string; answer: string | null }
}

type Store = Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>
const browserStore = (): Store | null => {
  try {
    return typeof localStorage === 'undefined' ? null : localStorage
  } catch {
    return null // storage blocked by the browser
  }
}

const isEntry = (x: unknown): x is Entry => {
  const e = x as Partial<Entry> | null
  return (
    !!e &&
    typeof e.id === 'string' &&
    typeof e.at === 'string' &&
    typeof e.text === 'string' &&
    (e.appliedAs === null || typeof e.appliedAs === 'string') &&
    !!e.out &&
    typeof e.out === 'object' &&
    typeof (e.out as Recorded).status === 'string'
  )
}

export function readHistory(store: Store | null = browserStore()): Entry[] {
  try {
    const raw = store?.getItem(HISTORY_KEY)
    if (!raw) return []
    const found: unknown = JSON.parse(raw)
    return Array.isArray(found) ? found.filter(isEntry).slice(0, HISTORY_MAX) : []
  } catch {
    return []
  }
}

function write(list: Entry[], store: Store | null): void {
  try {
    store?.setItem(HISTORY_KEY, JSON.stringify(list))
  } catch {
    /* storage full or blocked: the list is then only kept until the page is closed */
  }
}

/** Puts a new request first and keeps the last five. Only an answer that could be read is kept (not "AI is resting"). */
export function record(
  list: Entry[],
  text: string,
  out: AiScenario,
  now: Date = new Date(),
  store: Store | null = browserStore(),
): { list: Entry[]; entry: Entry | null } {
  if (out.status !== 'ok') return { list, entry: null }
  const { drivers: _drivers, ...shown } = out
  void _drivers
  const entry: Entry = { id: `${now.getTime()}`, at: now.toISOString(), text, out: shown, appliedAs: null }
  if (out.question) entry.asked = { question: out.question.text, answer: null }
  const next = [entry, ...list.filter((e) => e.id !== entry.id)].slice(0, HISTORY_MAX)
  write(next, store)
  return { list: next, entry }
}

/** The visitor clicked an answer: the same entry now holds the answer that followed (when it could be read) and the button clicked. */
export function answerQuestion(list: Entry[], id: string, answer: string, out: AiScenario, store: Store | null = browserStore()): Entry[] {
  const { drivers: _drivers, ...shown } = out
  void _drivers
  const next = list.map((e) =>
    e.id === id && e.asked ? { ...e, out: out.status === 'ok' ? shown : e.out, asked: { ...e.asked, answer } } : e,
  )
  write(next, store)
  return next
}

export function markApplied(list: Entry[], id: string, name: string, store: Store | null = browserStore()): Entry[] {
  const next = list.map((e) => (e.id === id ? { ...e, appliedAs: name } : e))
  write(next, store)
  return next
}

export function clearHistory(store: Store | null = browserStore()): Entry[] {
  try {
    store?.removeItem(HISTORY_KEY)
  } catch {
    /* nothing to clear */
  }
  return []
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const two = (n: number) => String(n).padStart(2, '0')

/** "today 10:32" or "14 Dec 10:32", in the visitor's own time. */
export function whenText(iso: string, now: Date = new Date()): string {
  const d = new Date(iso)
  const clock = `${two(d.getHours())}:${two(d.getMinutes())}`
  const same = d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate()
  return same ? `today ${clock}` : `${d.getDate()} ${MONTHS[d.getMonth()]} ${clock}`
}

/** What happened to a request, in a few words. */
export function outcome(entry: Entry): string {
  if (entry.asked && entry.out.question) return entry.asked.answer ? 'Asked a question, answered' : 'Asked a question'
  if (entry.appliedAs) return `Applied as “${entry.appliedAs}”`
  return (entry.out.changes ?? []).length > 0 ? 'Not applied' : 'Nothing could be applied'
}
