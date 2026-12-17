import { describe, expect, it } from 'vitest'
import type { VersionRow } from '../api/types'
import { OWN_SHOWN, ownLine, ownPublished, ownShown } from './ownVersions'

const row = (id: number, name: string, publishedAt: string | null, official = false): VersionRow =>
  ({ id, name, official, asOf: '2026-11-30', months: '', publishedAt, case: 'Base', revenue: null, ebitda: null, closingArr: null, closingCash: null }) as VersionRow

describe('your own published versions', () => {
  const list = [
    row(1, 'FC Dec-26', '2026-12-01T05:00:00Z', true),
    row(7, 'Board case · v46', '2026-12-09T10:00:00Z'),
    row(9, 'Board case · v48', '2026-12-11T09:30:00Z'),
    row(8, 'Board case · v47', '2026-12-10T08:00:00Z'),
    row(10, 'Downside check', '2026-12-12T08:00:00Z'),
  ]

  it('leaves out the official versions and puts the newest first', () => {
    expect(ownPublished(list).map((v) => v.id)).toEqual([10, 9, 8, 7])
  })

  it('says the name and the day it was published', () => {
    expect(ownLine(list[2])).toBe('Board case · v48 (published 11 Dec 2026)')
    expect(ownLine(row(3, 'No date', null))).toBe('No date')
  })

  it('shows the newest three and counts the rest', () => {
    const own = ownPublished(list)
    expect(ownShown(own, false)).toEqual({ rows: own.slice(0, OWN_SHOWN), hidden: 1 })
    expect(ownShown(own, true)).toEqual({ rows: own, hidden: 0 })
    expect(ownShown(own.slice(0, 2), false).hidden).toBe(0)
  })
})
