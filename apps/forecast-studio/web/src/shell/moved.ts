import { monthLabel } from '../format'

/** The line shown after a monthly roll moved the draft on, or null when there is nothing to say. */
export function movedNotice(moved: string[] | undefined): string | null {
  if (!moved?.length) return null
  const first = monthLabel(moved[0])
  if (moved.length === 1) return `Your draft moved to the new month: ${first} is now an actual.`
  return `Your draft moved to the new months: ${first} to ${monthLabel(moved[moved.length - 1])} are now actuals.`
}
