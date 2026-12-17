import { describe, expect, it } from 'vitest'
import type { AiScenario } from '../api/types'
import { answerQuestion, clearHistory, HISTORY_KEY, HISTORY_MAX, markApplied, outcome, readHistory, record, whenText } from './history'

function fakeStore() {
  const data = new Map<string, string>()
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
    data,
  }
}

const answer = (over: Partial<AiScenario> = {}): AiScenario =>
  ({
    status: 'ok',
    id: 'ai1',
    name: 'AI scenario 1',
    changes: [{ label: 'Hires · Sales', before: '0', after: '20', months: 'Mar 27', reason: null, read: 'Set to 20 hires in Mar 27 only' }],
    ignored: [],
    notes: [],
    effect: [],
    drivers: { huge: 'object that Apply needs but history must not keep' },
    ...over,
  }) as unknown as AiScenario

describe('the history of AI requests', () => {
  it('keeps what was shown, without the drivers, and gives it back after a reload', () => {
    const store = fakeStore()
    const { list, entry } = record([], 'we hire 20 sales from March', answer(), new Date(2026, 11, 14, 10, 32), store)
    expect(entry?.appliedAs).toBeNull()
    expect(JSON.stringify(list)).not.toContain('huge')
    const back = readHistory(store)
    expect(back).toHaveLength(1)
    expect(back[0].text).toBe('we hire 20 sales from March')
    expect(back[0].out.changes?.[0].read).toBe('Set to 20 hires in Mar 27 only')
  })

  it('keeps the last five, newest first', () => {
    const store = fakeStore()
    let list = readHistory(store)
    for (let i = 1; i <= 7; i++) list = record(list, `request ${i}`, answer(), new Date(2026, 11, 14, 10, i), store).list
    expect(list).toHaveLength(HISTORY_MAX)
    expect(list.map((e) => e.text)).toEqual(['request 7', 'request 6', 'request 5', 'request 4', 'request 3'])
    expect(readHistory(store).map((e) => e.text)).toEqual(list.map((e) => e.text))
  })

  it('does not keep an answer that says the AI is unavailable', () => {
    const store = fakeStore()
    const { list, entry } = record([], 'hello', answer({ status: 'resting', message: 'AI is resting' }), new Date(), store)
    expect(entry).toBeNull()
    expect(list).toEqual([])
    expect(store.data.size).toBe(0)
  })

  it('remembers which request became which scenario', () => {
    const store = fakeStore()
    const first = record([], 'one', answer(), new Date(2026, 11, 14, 9, 0), store)
    const second = record(first.list, 'two', answer(), new Date(2026, 11, 14, 9, 5), store)
    const list = markApplied(second.list, first.entry!.id, 'AI scenario 1 (Custom)', store)
    expect(list.map((e) => outcome(e))).toEqual(['Not applied', 'Applied as “AI scenario 1 (Custom)”'])
    expect(readHistory(store).map((e) => e.appliedAs)).toEqual([null, 'AI scenario 1 (Custom)'])
    const empty = record([], 'nothing', answer({ changes: [] }), new Date(2026, 11, 14, 9, 9), fakeStore())
    expect(outcome(empty.entry!)).toBe('Nothing could be applied')
  })

  it('is emptied by "Clear history"', () => {
    const store = fakeStore()
    record([], 'one', answer(), new Date(), store)
    expect(clearHistory(store)).toEqual([])
    expect(store.getItem(HISTORY_KEY)).toBeNull()
    expect(readHistory(store)).toEqual([])
  })

  it('ignores anything in storage that is not a list of requests, and works without storage', () => {
    const store = fakeStore()
    store.setItem(HISTORY_KEY, 'not json')
    expect(readHistory(store)).toEqual([])
    store.setItem(HISTORY_KEY, JSON.stringify([{ id: 1 }, { nonsense: true }]))
    expect(readHistory(store)).toEqual([])
    expect(readHistory(null)).toEqual([])
    expect(() => record([], 'x', answer(), new Date(), null)).not.toThrow()
  })
})

describe('whenText', () => {
  it('says today with the time, or the date with the time', () => {
    const now = new Date(2026, 11, 14, 15, 0)
    expect(whenText(new Date(2026, 11, 14, 9, 5).toISOString(), now)).toBe('today 09:05')
    expect(whenText(new Date(2026, 11, 13, 18, 40).toISOString(), now)).toBe('13 Dec 18:40')
  })
})

describe('the AI\'s one question', () => {
  const asking = answer({
    changes: [],
    drivers: undefined,
    question: { text: 'Is the 20 for March only?', answers: [{ label: 'Only in March', says: '20 hires in March only' }] },
  })

  it('is kept with the request, as asked and not yet answered', () => {
    const store = fakeStore()
    const { list, entry } = record([], 'we hire 20 sales from March', asking, new Date(2026, 11, 14, 10, 32), store)
    expect(entry?.asked).toEqual({ question: 'Is the 20 for March only?', answer: null })
    expect(outcome(list[0])).toBe('Asked a question')
    expect(readHistory(store)[0].asked?.question).toBe('Is the 20 for March only?')
  })

  it('becomes the answer that followed, in the same entry, with the button that was clicked', () => {
    const store = fakeStore()
    const first = record([], 'we hire 20 sales from March', asking, new Date(2026, 11, 14, 10, 32), store)
    const next = answerQuestion(first.list, first.entry!.id, 'Only in March', answer(), store)
    expect(next).toHaveLength(1)
    expect(next[0].asked).toEqual({ question: 'Is the 20 for March only?', answer: 'Only in March' })
    expect(next[0].out.question).toBeFalsy()
    expect(next[0].out.changes).toHaveLength(1)
    expect(outcome(next[0])).toBe('Not applied')
    expect(JSON.stringify(readHistory(store))).not.toContain('huge')
  })

  it('keeps the question when the answer could not be read (AI resting)', () => {
    const first = record([], 'x', asking, new Date(2026, 11, 14, 10, 32), fakeStore())
    const next = answerQuestion(first.list, first.entry!.id, 'Only in March', answer({ status: 'resting', message: 'AI is resting for today.' }), fakeStore())
    expect(next[0].out.question).toBeTruthy()
    expect(next[0].asked?.answer).toBe('Only in March')
  })
})
