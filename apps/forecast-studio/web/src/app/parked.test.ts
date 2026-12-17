import { describe, expect, it } from 'vitest'
import type { Draft } from './draft'
import { clearParked, IDLE_MS, isNewVisit, PARKED_KEY, parkedNote, readParked, readSeen, switchPlan, touchSeen, writeParked } from './parked'

function fakeStore() {
  const data = new Map<string, string>()
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
    data,
  }
}

const draft = (fromSaved?: string): Draft => ({
  drivers: null,
  overrides: {},
  custom: [],
  adjustments: [],
  acknowledgements: [],
  methods: {},
  align: {},
  ui: { selected: 'base', stepsDone: [], bannerDismissed: false, ...(fromSaved ? { fromSaved } : {}) },
})

describe('switchPlan', () => {
  it('replaces a draft with nothing to lose, whatever is set aside', () => {
    expect(switchPlan(false, false)).toBe('replace')
    expect(switchPlan(false, true)).toBe('replace')
  })
  it('sets a draft with changes aside when the place is free', () => {
    expect(switchPlan(true, false)).toBe('park')
  })
  it('asks only when both the draft and the one set aside have changes', () => {
    expect(switchPlan(true, true)).toBe('ask')
  })
})

describe('isNewVisit', () => {
  const now = Date.UTC(2026, 11, 14, 12, 0, 0)
  it('is a new visit only after more than two idle hours', () => {
    expect(isNewVisit(now - IDLE_MS + 60_000, now)).toBe(false)
    expect(isNewVisit(now - IDLE_MS - 60_000, now)).toBe(true)
  })
  it('is not a new visit the very first time (nothing was seen before)', () => {
    expect(isNewVisit(null, now)).toBe(false)
  })
})

describe('the place for the draft set aside', () => {
  it('keeps the draft with the time it was set aside, and gives it back unchanged after a reload', () => {
    const store = fakeStore()
    const when = new Date('2026-12-14T10:00:00Z')
    writeParked(draft('Board case'), when, store)
    const back = readParked(store)
    expect(back?.draft).toEqual(draft('Board case'))
    expect(back?.parkedAt).toBe(when.toISOString())
  })
  it('holds one draft: setting another aside replaces it', () => {
    const store = fakeStore()
    writeParked(draft('One'), new Date(), store)
    writeParked(draft('Two'), new Date(), store)
    expect(readParked(store)?.draft.ui.fromSaved).toBe('Two')
  })
  it('is empty after clearing, and ignores something that is not a draft', () => {
    const store = fakeStore()
    writeParked(draft(), new Date(), store)
    clearParked(store)
    expect(readParked(store)).toBeNull()
    store.setItem(PARKED_KEY, '{"nonsense":true}')
    expect(readParked(store)).toBeNull()
    store.setItem(PARKED_KEY, 'not json')
    expect(readParked(store)).toBeNull()
  })
  it('works without browser storage (the draft is then simply replaced, as before)', () => {
    expect(readParked(null)).toBeNull()
    expect(() => writeParked(draft(), new Date(), null)).not.toThrow()
    expect(readSeen(null)).toBeNull()
  })
})

describe('the time of the last visit', () => {
  it('is remembered', () => {
    const store = fakeStore()
    expect(readSeen(store)).toBeNull()
    touchSeen(1_800_000_000_000, store)
    expect(readSeen(store)).toBe(1_800_000_000_000)
  })
})

describe('parkedNote', () => {
  const at = new Date('2026-12-14T10:00:00Z')
  const aside = (from?: string) => writeParked(draft(from), at, fakeStore())
  it('says where the draft came from and how long ago it was set aside', () => {
    expect(parkedNote(aside(), new Date('2026-12-14T10:00:20Z'))).toBe('Not saved anywhere yet · set aside just now')
    expect(parkedNote(aside('Test'), new Date('2026-12-14T10:12:00Z'))).toBe('Changed from “Test” · set aside 12 min ago')
    expect(parkedNote(aside(), new Date('2026-12-14T13:00:00Z'))).toBe('Not saved anywhere yet · set aside 3 h ago')
  })
})
