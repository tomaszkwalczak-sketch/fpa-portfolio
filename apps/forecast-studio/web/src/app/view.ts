// Looking at a published version read-only (milestone 4.9b): the small rules the pages share. No React here.
import type { Context } from '../api/types'
import type { ViewRef } from '../api/types'
import type { Viewing } from './draft'

/** The fixed series as the pages should see them while a version is shown. The blue line and the labels are that version. The last
 *  official forecast is not offered as a comparison with itself; the Budget stays. */
export function contextFor(ctx: Context, viewing: Viewing | null): Context {
  if (!viewing) return ctx
  return { ...ctx, draftLabel: viewing.name, lastPublished: viewing.target === 'official' ? null : ctx.lastPublished }
}

/** The figures stored when the version was published, for the scenario it was published as. Another scenario was never published, so it
 *  is recalculated. null when nothing is stored for today's months. */
export const publishedKpis = (viewing: Viewing | null, scenarioName: string) =>
  viewing && viewing.storedKpis && viewing.scenarioName === scenarioName ? viewing.storedKpis : null

/** The same, month by month (Home's chart and fiscal-year table). */
export const publishedSeries = (viewing: Viewing | null, scenarioName: string) =>
  viewing && viewing.storedSeries && viewing.scenarioName === scenarioName ? viewing.storedSeries : null

/** The words for the line under a page title that can only recalculate the version it shows (4.11c). */
export const recalculatedNote = (viewing: Viewing | null): string => (viewing ? ` · recalculated with today's engine, not the published figures` : '')

/** `version=` for the export, so the file holds the version on screen and not the draft stored on the server. */
export const viewParams = (viewing: Viewing | null): Record<string, string> => (viewing ? { version: String(viewing.ref) } : {})

/** "forecast-studio-pl-FC-Dec-26.xlsx": the file says which version it holds. */
export function exportFileName(kind: 'xlsx' | 'csv', viewing: Viewing | null): string {
  const name = viewing ? `-${viewing.name.replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '')}` : ''
  return `forecast-studio-pl${name}.${kind}`
}

/** What the bar at the top says about the comparisons, the same as the pages do: the last official forecast is not compared with itself
 *  (the Budget only); your own published version is compared with the last official forecast and the Budget. */
export function viewBarLead(viewing: Viewing, officialName: string | null): string {
  const shown = `Every page shows it as the ${viewing.scenarioName} scenario`
  if (viewing.target === 'official' || !officialName) return `${shown}, compared with the Budget. Your own draft is kept as it is.`
  return `${shown}, compared with the last official forecast (${officialName}) and the Budget. Your own draft is kept as it is.`
}

// The version being looked at survives a reload of the page (this tab only: a new visit starts on the draft).
const VIEW_KEY = 'fs.view'
export function storedView(): ViewRef | null {
  try {
    const value = window.sessionStorage.getItem(VIEW_KEY)
    if (value && /^[0-9]{1,9}$/.test(value)) return Number(value)
    return value === 'official' || value === 'mine' ? value : null
  } catch {
    return null
  }
}
export function rememberView(target: ViewRef | null): void {
  try {
    if (target !== null) window.sessionStorage.setItem(VIEW_KEY, String(target))
    else window.sessionStorage.removeItem(VIEW_KEY)
  } catch {
    // storage blocked: the view is simply not kept
  }
}

/** The first words of a sentence about the blue line: "your draft" in the middle of a sentence, a version's name as it is. */
export const inSentence = (label: string): string => (label === 'Your draft' ? 'your draft' : label)
