// What the Baseline page and Home do to the draft, as plain functions (FORECAST_STUDIO.md sections 5.1 and 5.2).
// The server calculates every number; here the draft only remembers choices and what they replaced.
import type { Ack, Attention, MethodId } from '../api/types'
import type { Draft } from '../app/draft'
import { monthLabel } from '../format'

export const METHOD_COLOURS: Record<MethodId, string> = {
  AutoETS: 'var(--m-ets)',
  Ensemble: 'var(--m-ens)',
  Theta: 'var(--m-theta)',
  AutoARIMA: 'var(--m-arima)',
  SeasonalNaive: 'var(--m-naive)',
}

/** The name on the chart legend and in the tooltip; "Same as last year" says what it really repeats. */
export function legendName(method: MethodId, name: string): string {
  return method === 'SeasonalNaive' ? `${name} (last year’s values)` : name
}

/** The lines that are off: every method is drawn unless the visitor hid it in the legend; the selected method is always drawn. */
export function hiddenMethods(selected: MethodId, hiddenByVisitor: ReadonlySet<MethodId>): Set<MethodId> {
  return new Set([...hiddenByVisitor].filter((m) => m !== selected))
}

/** What the shaded test period means, in plain words: "Test: each method forecast Jun–Nov 26 from data up to May 26; compared with the actuals". */
export function testCaption(historyMonths: string[], testMonths: string[]): string {
  if (testMonths.length === 0) return ''
  const first = monthLabel(testMonths[0])
  const last = monthLabel(testMonths[testMonths.length - 1])
  const span = first.slice(-2) === last.slice(-2) ? `${first.slice(0, -3)}–${last}` : `${first}–${last}`
  const at = historyMonths.indexOf(testMonths[0])
  const trained = at > 0 ? ` from data up to ${monthLabel(historyMonths[at - 1])}` : ''
  return `Test: each method forecast ${span}${trained}; compared with the actuals`
}

/** The most accurate method is the default, so choosing it again forgets the choice (the series then follows future runs). */
export function chooseMethod(methods: Draft['methods'], series: string, method: MethodId, best: MethodId): Draft['methods'] {
  const next = { ...methods }
  if (method === best) delete next[series]
  else next[series] = method
  return next
}

export interface Acknowledged {
  noteId: string
  /** What the item says now, or what it said when it was acknowledged if it no longer fires. */
  text: string
  comment: string
  /** The issue has gone. */
  gone: boolean
  /** The sentence at the time of acknowledging, when it differs from today's. */
  was: string | null
}

export function acknowledged(acks: Ack[], items: Attention[]): Acknowledged[] {
  return acks.map((ack) => {
    const live = items.find((i) => i.id === ack.noteId)
    return {
      noteId: ack.noteId,
      text: live?.text ?? ack.text,
      comment: ack.comment,
      gone: !live,
      was: live && live.text !== ack.text ? ack.text : null,
    }
  })
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "2026-12-07T22:49:53Z" gives "7 Dec 2026, 22:49 UTC" (the same for every browser language). */
export function formatRunTime(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso)
  return m ? `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]} ${m[1]}, ${m[4]}:${m[5]} UTC` : iso
}
