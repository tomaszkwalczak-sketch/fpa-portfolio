// Your own published versions in the Work on menu (milestone 4.11b): one row each, newest first, the last few shown and the rest behind "Show all".
import type { VersionRow } from '../api/types'
import { publishedDate } from '../home/model'

export const OWN_SHOWN = 3

/** The visitor's own published versions (never the official ones), newest first. */
export function ownPublished(versions: VersionRow[]): VersionRow[] {
  return versions
    .filter((v) => !v.official)
    .sort((a, b) => (b.publishedAt ?? '').localeCompare(a.publishedAt ?? '') || b.id - a.id)
}

/** "Board case · v48 (published 11 Dec 2026)" */
export const ownLine = (v: Pick<VersionRow, 'name' | 'publishedAt'>): string =>
  v.publishedAt ? `${v.name} (published ${publishedDate(v.publishedAt)})` : v.name

/** What the menu lists: the newest few, or all of them, and how many are left out. */
export function ownShown(list: VersionRow[], all: boolean): { rows: VersionRow[]; hidden: number } {
  const rows = all ? list : list.slice(0, OWN_SHOWN)
  return { rows, hidden: list.length - rows.length }
}
