// Where a click on a Needs attention item lands (milestone 4.10d): the page, the place on it, and a bar that says why you are here.
// The item is named in the address (`flag=<item id>`), so a reload or a shared link lands in the same place. The bar's words come from
// the item as it reads now, so once the problem is fixed the bar says so instead of showing an old sentence.
import { useCallback, useEffect, useRef, type ReactNode } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import type { Attention } from '../api/types'
import { useCalc } from '../app/data'
import { useDraft } from '../app/draft'
import { landingTarget, targetLocation, type Target } from './target'

/** The address parameters of a landing. */
export const LANDING_PARAMS = ['flag', 'field', 'acc', 'at', 'view', 'back'] as const

export interface Landing {
  /** The item the visitor came from, or null when nobody did. */
  id: string | null
  /** That item as it reads now; null while the numbers load or when it no longer applies. */
  item: Attention | null
  loading: boolean
  /** Takes the bar away and forgets the place (the rest of the address stays). */
  close: () => void
  /** Another address parameter of the landing: `field`, `acc`, `at`. */
  param: (name: (typeof LANDING_PARAMS)[number]) => string | null
}

/** Where the Baseline card sends you: not a Needs-attention item, so the bar's words are fixed here (never taken from the address). */
export const FROM_BASELINE = 'from-baseline'
const FROM_BASELINE_ITEM: Attention = {
  id: FROM_BASELINE,
  severity: 'info',
  text: 'You came from the Baseline: this is the driver that would have to change for your drivers to match statistics.',
  target: { page: 'drivers' },
}

export function useLanding(): Landing {
  const [params, setParams] = useSearchParams()
  const calc = useCalc()
  const id = params.get('flag')
  const item = id === FROM_BASELINE ? FROM_BASELINE_ITEM : id ? (calc.data?.attention.find((a) => a.id === id) ?? null) : null
  const close = useCallback(() => {
    setParams(
      (was) => {
        const next = new URLSearchParams(was)
        for (const name of LANDING_PARAMS) next.delete(name)
        return next
      },
      { replace: true },
    )
  }, [setParams])
  return { id, item, loading: id !== null && !calc.data, close, param: (name) => params.get(name) }
}

/** Goes where a note or a check points. The scenario shown on every page is never changed silently (see `landingTarget`). */
export function useGoTo(): (target: Target, flag?: string) => void {
  const { draft, change } = useDraft()
  const navigate = useNavigate()
  return (target, flag) => {
    const next = landingTarget(target, draft.ui.selected, flag)
    const to = next.switchTo
    if (to) change((d) => ({ ui: { ...d.ui, selected: to } }))
    const location = targetLocation(next.target)
    if (location) navigate(location)
  }
}

/** Mounted once, in the shell: a scenario that was switched for a visit comes back when the visit ends, by Close or by going elsewhere. */
export function useRestoreScenario(): void {
  const { draft, change } = useDraft()
  const { search } = useLocation()
  const back = useRef<string | null>(null)
  const selected = useRef(draft.ui.selected)
  selected.current = draft.ui.selected
  useEffect(() => {
    const params = new URLSearchParams(search)
    const was = params.get('back')
    if (params.get('flag') && was) {
      back.current = was
      return
    }
    const restore = back.current
    back.current = null
    if (restore && restore !== selected.current) change((d) => ({ ui: { ...d.ui, selected: restore } }))
  }, [search, change])
}

export const NO_LONGER = 'This is no longer flagged: nothing needs fixing here any more.'

/** "You are here because …" with a Close button. `text` replaces the item's sentence (a page that can say more); `children` follow it. */
export function LandingBar({ landing, text, children }: { landing: Landing; text?: string; children?: ReactNode }) {
  const scenarios = useCalc().data?.scenarios ?? []
  const { draft } = useDraft()
  if (!landing.id) return null
  const said = text ?? landing.item?.text ?? (landing.loading ? 'Loading…' : NO_LONGER)
  const nameOf = (id: string | null) => scenarios.find((s) => s.id === id)?.name ?? id
  const back = landing.param('back')
  return (
    <div className="notice wait landing" role="status" data-testid="landing-bar">
      <span className="landtext">
        <strong>{said}</strong>
        {children}
        {back && (
          <span className="lbl block" data-testid="landing-scenario">
            Showing the {nameOf(draft.ui.selected)} scenario for this. Close puts {nameOf(back)} back.
          </span>
        )}
      </span>
      <button type="button" className="btn sm" onClick={landing.close}>
        Close
      </button>
    </div>
  )
}

/** A block that is the place a landing points at: marked, and scrolled into view when it becomes the place. */
export function Landable({ active, className, testId, children }: { active: boolean; className?: string; testId?: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (active) ref.current?.scrollIntoView({ block: 'center' })
  }, [active])
  return (
    <div ref={ref} className={`${className ?? ''}${active ? ' landed' : ''}`.trim() || undefined} data-landed={active ? 'true' : undefined} data-testid={testId}>
      {children}
    </div>
  )
}
