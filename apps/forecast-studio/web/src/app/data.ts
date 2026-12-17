import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useCallback, useEffect, useState } from 'react'
import { calculate, compareSeries, getAiStatus, getBaseline, getCash, getContext, getDefaultDrivers, getPl, getScenarios, previewAdjustment } from '../api/client'
import type { Adjustment, CalcRequest, CompareRequest, Context, PlRequest, PreviewRequest, ScenariosRequest } from '../api/types'
import { useDraft, type Draft } from './draft'
import { useSession } from './session'
import { contextFor } from './view'

/** What /calculate and /pl need from the draft. The scenario shown is `ui.selected`. */
export function requestOf(draft: Draft): CalcRequest {
  return {
    selected: draft.ui.selected,
    drivers: draft.drivers,
    overrides: draft.overrides,
    custom: draft.custom,
    adjustments: draft.adjustments,
    methods: draft.methods,
  }
}

/** The fixed series (actuals, budget, last published): the same for every visitor, so it is fetched once. */
export function useContextData(raw = false) {
  const { ready } = useSession()
  const { viewing } = useDraft()
  // while a published version is shown, the labels and the "last published" comparison follow it (app/view.ts); the version
  // button asks for the context as it is (`raw`), because it must still offer the last published forecast
  const select = useCallback((ctx: Context) => (raw ? ctx : contextFor(ctx, viewing)), [raw, viewing])
  return useQuery({ queryKey: ['context'], queryFn: getContext, enabled: ready, staleTime: 5 * 60_000, select })
}

/**
 * Whether the AI can be used and how many runs are left (the counter in the top bar). Asked again after every AI run and when
 * the window is looked at again; on a timer only while the hour's runs are used up, so an open tab does not keep the database awake.
 */
export function useAiStatus() {
  const { ready } = useSession()
  return useQuery({
    queryKey: ['ai-status'],
    queryFn: getAiStatus,
    enabled: ready,
    staleTime: 60_000,
    refetchInterval: (query) => (query.state.data?.reason === 'session_limit' ? 5 * 60_000 : false),
  })
}

/** How long typing has to stop before the forecast is recalculated (FS-26 reports the request time with and without it). */
export const RECALC_PAUSE_MS = 150

/** The value as it was when it last stayed unchanged for the pause. The first value is used at once. */
function useSettled(value: string, active: boolean): string {
  const [settled, setSettled] = useState<string | null>(null)
  useEffect(() => {
    if (!active) return
    const timer = window.setTimeout(() => setSettled(value), RECALC_PAUSE_MS)
    return () => window.clearTimeout(timer)
  }, [value, active])
  return settled ?? value
}

/**
 * The four scenarios with their KPIs and the Needs-attention items; recalculated shortly after the draft changes.
 * `current` says that the answer on hand belongs to the draft as it is now (not to the one a moment ago).
 */
export function useCalc() {
  const { ready } = useSession()
  const { draft, loaded } = useDraft()
  const now = JSON.stringify(requestOf(draft))
  const asked = useSettled(now, loaded)
  const query = useQuery({
    queryKey: ['calc', asked],
    queryFn: () => calculate(JSON.parse(asked) as CalcRequest),
    enabled: ready && loaded,
    placeholderData: keepPreviousData,
  })
  return { ...query, current: asked === now && !query.isPlaceholderData && query.data !== undefined }
}

/** The cards, the compare table and the bridge between the two chosen sides; recalculated with the draft. */
export function useScenarios(fromId: string, toId: string) {
  const { ready } = useSession()
  const { draft, loaded } = useDraft()
  const now = JSON.stringify({ ...requestOf(draft), fromId, toId })
  const asked = useSettled(now, loaded)
  return useQuery({
    queryKey: ['scenarios', asked],
    queryFn: () => getScenarios(JSON.parse(asked) as ScenariosRequest),
    enabled: ready && loaded,
    placeholderData: keepPreviousData,
  })
}

/** The Cash page's numbers for the selected scenario; recalculated with the draft. */
export function useCash() {
  const { ready } = useSession()
  const { draft, loaded } = useDraft()
  const now = JSON.stringify(requestOf(draft))
  const asked = useSettled(now, loaded)
  return useQuery({
    queryKey: ['cash', asked],
    queryFn: () => getCash(JSON.parse(asked) as CalcRequest),
    enabled: ready && loaded,
    placeholderData: keepPreviousData,
  })
}

/** One adjustment before it is saved: the account before and after, the EBITDA effect, and whether it may be saved. */
export function useAdjustmentPreview(candidate: Adjustment | null, replacing: number | null) {
  const { ready } = useSession()
  const { draft, loaded } = useDraft()
  // the reason does not change a number, so typing it does not ask the server again
  const now = candidate ? JSON.stringify({ ...requestOf(draft), candidate: { ...candidate, comment: 'preview' }, replacing }) : ''
  const asked = useSettled(now, loaded)
  const query = useQuery({
    queryKey: ['adjustment-preview', asked],
    queryFn: () => previewAdjustment(JSON.parse(asked) as PreviewRequest),
    enabled: ready && loaded && asked !== '' && now !== '',
    placeholderData: keepPreviousData,
  })
  return { ...query, current: now !== '' && asked === now && !query.isPlaceholderData && query.data !== undefined }
}

/** The default drivers (the last 12 months): the grey reference values of the Drivers page, and where a new draft starts. */
export function useDefaultDrivers() {
  const { ready } = useSession()
  return useQuery({ queryKey: ['defaults'], queryFn: getDefaultDrivers, enabled: ready, staleTime: 5 * 60_000 })
}

/** One series of the statistical baseline (the same for every visitor; the draft only says which method it uses). */
export function useBaseline(series: string | null) {
  const { ready } = useSession()
  return useQuery({
    queryKey: ['baseline', series],
    queryFn: () => getBaseline(series),
    enabled: ready,
    staleTime: 5 * 60_000,
    placeholderData: keepPreviousData,
  })
}

/** One series against the drivers behind it, for the scenario shown: recalculated when the draft changes (the series page, 4.10e2). */
export function useCompare(series: string) {
  const { ready } = useSession()
  const { draft, loaded } = useDraft()
  const now = JSON.stringify({ ...requestOf(draft), series })
  const asked = useSettled(now, loaded)
  return useQuery({
    queryKey: ['compare', asked],
    queryFn: () => compareSeries(JSON.parse(asked) as CompareRequest),
    enabled: ready && loaded,
    placeholderData: keepPreviousData,
  })
}

export function usePl(view: PlRequest['view'], compare: string) {
  const { ready } = useSession()
  const { draft, loaded, viewing } = useDraft()
  // looking at a published version: its stored figures are shown as published where it has them (the server decides)
  const request: PlRequest = { ...requestOf(draft), view, compare, ...(viewing ? { version: String(viewing.ref), versionName: viewing.name } : {}) }
  return useQuery({
    queryKey: ['pl', request],
    queryFn: () => getPl(request),
    enabled: ready && loaded,
    placeholderData: keepPreviousData,
  })
}
