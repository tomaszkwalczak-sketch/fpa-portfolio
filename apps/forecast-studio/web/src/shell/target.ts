// "Go and look": where a note or a check points. Used by Home's Needs attention and by the Publish checks.
import { pageById } from './pages'

export type Target = Record<string, string | number>

/** What a click on a note or a check does with the scenario it is about, without ever changing the scenario shown on every page silently:
 *  - Cash: the covenant card has a scenario switch of its own, so the card shows that scenario (`view`) and the global choice stays;
 *  - another page that needs the scenario (Drivers of Downside): it is switched for the visit, the previous one goes into the address
 *    (`back`), the bar says so, and it is put back when the bar is closed or the visitor leaves. */
export function landingTarget(target: Target, selected: string, flag?: string): { target: Target; switchTo: string | null } {
  const { scenario, ...rest } = target
  const out: Target = flag === undefined ? rest : { ...rest, flag }
  if (typeof scenario !== 'string' || scenario === selected) return { target: out, switchTo: null }
  if (target.page === 'cash') return { target: { ...out, view: scenario }, switchTo: null }
  return { target: { ...out, back: selected }, switchTo: scenario }
}

export function targetLocation(target: Target): { pathname: string; search: string } | null {
  const page = pageById(String(target.page))
  if (!page) return null
  const search = new URLSearchParams()
  if (target.row !== undefined && target.month !== undefined) search.set('cell', `${target.row}|${target.month}`)
  if (target.tab !== undefined) search.set('tab', String(target.tab))
  if (target.region !== undefined) search.set('region', String(target.region))
  if (target.series !== undefined) search.set('series', String(target.series)) // a Baseline series, for the gap rule
  // the place on the page, and which item it came from (milestone 4.10d)
  for (const key of ['field', 'acc', 'at', 'flag', 'view', 'back'] as const) if (target[key] !== undefined) search.set(key, String(target[key]))
  return { pathname: page.path, search: search.toString() }
}
