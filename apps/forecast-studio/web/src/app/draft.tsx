import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { ApiError, getDraft, getSavedDrafts, getView, newDraft, putDraft } from '../api/client'
import type { DraftOut, DraftState, Kpis, NewVersionSource, StoredSeries, UiState, ViewRef, ViewTarget, WorkflowStatus } from '../api/types'
import { clearParked, isNewVisit, readParked, readSeen, touchSeen, writeParked, type Parked } from './parked'
import { useSession } from './session'
import { useToast } from './toast'
import { rememberView, storedView } from './view'

// The draft saves itself 1 s after the last change (FORECAST_STUDIO.md section 2). Pages that need the saved draft on the server
// (the Excel export) call flush() first.
export const AUTOSAVE_MS = 1_000

export type SaveState = 'idle' | 'saving' | 'saved' | 'error'

export type Draft = Required<Pick<DraftState, 'overrides' | 'custom' | 'adjustments' | 'acknowledgements' | 'methods' | 'align'>> &
  // asOf: the as-of month the draft's months count from; sent back on save, so a page left open over a monthly roll stays right
  // ui.moved: months that became actuals since the draft was saved (the notice); absent once there is nothing to tell
  Pick<DraftState, 'drivers' | 'asOf'> & { ui: Required<Omit<UiState, 'moved' | 'fromSaved'>> & Pick<UiState, 'moved' | 'fromSaved'> }

const EMPTY: Draft = {
  drivers: null,
  overrides: {},
  custom: [],
  adjustments: [],
  acknowledgements: [],
  ui: { selected: 'base', stepsDone: [], bannerDismissed: false },
  methods: {},
  align: {},
}

/** Where the version stands. Published: read-only, until "Start again with…". */
export interface Workflow {
  status: WorkflowStatus
  publishedName: string | null
  hasPublished: boolean
}

const FRESH: Workflow = { status: 'Draft', publishedName: null, hasPublished: false }

/** A published version shown read-only (4.9b): what the bar at the top says. The draft is kept on the server, untouched. */
export interface Viewing {
  /** What the server says it is: the last official forecast or one of your own. */
  target: ViewTarget
  /** What was asked for: that, or the number of one of your published versions. */
  ref: ViewRef
  name: string
  scenarioName: string
  publishedAt: string | null
  /** Recalculated totals against the stored ones: true agree, false differ, null not comparable. */
  matches: boolean | null
  note: string
  /** The headline numbers as published (the figures Power BI reads), when the version has them for today's months. */
  storedKpis: Kpis | null
  /** The same figures month by month, for Home's chart and fiscal-year table. */
  storedSeries: StoredSeries | null
}

export const viewLockedMessage = (name: string) => `You are looking at ${name}, which is read-only. Go back to your draft to make changes.`

export const LOCKED_MESSAGE = 'This version is published and read-only. Choose “Start again with…” to keep working.'

/** A change of anything but the page state (what is shown, steps opened, banner) edits the forecast. */
export const editsForecast = (patch: Partial<Draft>) => Object.keys(patch).some((key) => key !== 'ui')

function fromServer(d: DraftOut): { draft: Draft; workflow: Workflow } {
  return {
    draft: {
      asOf: d.asOf,
      drivers: d.drivers ?? null,
      overrides: d.overrides ?? {},
      custom: d.custom ?? [],
      adjustments: d.adjustments ?? [],
      acknowledgements: d.acknowledgements ?? [],
      methods: d.methods ?? {},
      align: d.align ?? {},
      ui: {
        selected: d.ui?.selected ?? 'base',
        stepsDone: d.ui?.stepsDone ?? [],
        bannerDismissed: d.ui?.bannerDismissed ?? false,
        ...(d.ui?.moved?.length ? { moved: d.ui.moved } : {}),
        ...(d.ui?.fromSaved ? { fromSaved: d.ui.fromSaved } : {}),
      },
    },
    workflow: { status: d.status ?? 'Draft', publishedName: d.publishedName ?? null, hasPublished: d.hasPublished ?? false },
  }
}

interface DraftApi {
  draft: Draft
  loaded: boolean
  saveState: SaveState
  /** Changes the draft; it is saved 1 s later. */
  change: (patch: Partial<Draft> | ((d: Draft) => Partial<Draft>)) => void
  /** Sends any unsaved change now and waits for it. */
  flush: () => Promise<void>
  workflow: Workflow
  /** What the server said after Submit, Approve or Publish. */
  setWorkflow: (next: Partial<Workflow>) => void
  /** A new version from the default drivers, the last official version, your own published one or one of your saved drafts.
   *  With park, the draft being replaced is first set aside as "Unsaved draft" (4.10f). */
  newVersion: (source: NewVersionSource, savedId?: number, park?: boolean) => Promise<void>
  /** The draft set aside in this browser, or null. */
  parked: Parked | null
  /** Swaps the draft set aside with the one being worked on (the one worked on is set aside if it has changes). */
  openParked: () => Promise<void>
  /** True after a new visit started from a clean Base and said so; cleared by dismissCleanStart. */
  cleanStart: boolean
  dismissCleanStart: () => void
  /** Saves the draft as it is, even without a change (publishing needs it stored). */
  persist: () => Promise<void>
  /** The published version being looked at read-only, or null when you are on your own draft. */
  viewing: Viewing | null
  /** Shows the last official forecast or your own published version, read-only, on every page. Your draft is saved first. */
  enterView: (target: ViewRef, quiet?: boolean) => Promise<boolean>
  /** Back to your own draft. */
  leaveView: () => Promise<void>
}

const Ctx = createContext<DraftApi | null>(null)
export function useDraft(): DraftApi {
  const value = useContext(Ctx)
  if (!value) throw new Error('useDraft needs a DraftProvider')
  return value
}

/** Whether the inputs are read-only now (a published version is on screen, or the draft itself is published), and the line that says why. */
export function useLocked(): { locked: boolean; note: string | null } {
  const { viewing, workflow } = useDraft()
  if (viewing) return { locked: true, note: `Read-only: you are looking at ${viewing.name}. Go back to your draft to change anything.` }
  if (workflow.status === 'Published') {
    return { locked: true, note: `Read-only: ${workflow.publishedName ?? 'this version'} is published. Choose “Start again with…” to keep working.` }
  }
  return { locked: false, note: null }
}

export function DraftProvider({ children }: { children: ReactNode }) {
  const { ready } = useSession()
  const toast = useToast()
  const [draft, setDraft] = useState<Draft>(EMPTY)
  const [loaded, setLoaded] = useState(false)
  const [saveState, setSaveState] = useState<SaveState>('idle')
  const [workflow, setWorkflowState] = useState<Workflow>(FRESH)
  const [viewing, setViewing] = useState<Viewing | null>(null)
  const [parked, setParked] = useState<Parked | null>(() => readParked())
  const [cleanStart, setCleanStart] = useState(false)
  const viewRef = useRef<Viewing | null>(null) // the page state of a view is never saved
  const status = useRef<WorkflowStatus>('Draft')
  const latest = useRef(draft)
  const dirty = useRef(false)
  const timer = useRef<number | null>(null)
  const running = useRef<Promise<void> | null>(null)

  const setWorkflow = useCallback((next: Partial<Workflow>) => {
    if (next.status) status.current = next.status
    setWorkflowState((w) => ({ ...w, ...next }))
  }, [])

  useEffect(() => {
    if (!ready) return
    let cancelled = false
    // A visit that starts after two idle hours begins from a clean Base: the draft and the one set aside are dropped (saved drafts stay),
    // and the page says so once. A reload within the two hours keeps both.
    const open = async (): Promise<{ d: DraftOut; said: boolean }> => {
      const d = await getDraft()
      const idle = isNewVisit(readSeen(), Date.now())
      touchSeen()
      if (!idle || !d.exists) return { d, said: false }
      let said = readParked() !== null || !!d.ui?.fromSaved || (d.status ?? 'Draft') !== 'Draft'
      if (!said) {
        try {
          said = (await getSavedDrafts()).unsaved
        } catch {
          said = true
        }
      }
      try {
        const clean = await newDraft('defaults')
        clearParked()
        return { d: clean, said }
      } catch {
        return { d, said: false } // keep the draft rather than lose it halfway
      }
    }
    open()
      .then(({ d, said }) => {
        if (cancelled) return
        const next = fromServer(d)
        latest.current = next.draft
        setDraft(next.draft)
        setWorkflow(next.workflow)
        setParked(readParked())
        setCleanStart(said)
        setLoaded(true)
        setSaveState(d.exists ? 'saved' : 'idle')
      })
      .catch((e: unknown) => {
        if (cancelled) return
        toast.fail(e)
        setLoaded(true) // work from the starting point rather than a blank page
      })
    return () => {
      cancelled = true
    }
  }, [ready, toast, setWorkflow])

  const save = useCallback((): Promise<void> => {
    if (running.current) return running.current
    const run = async () => {
      while (dirty.current) {
        dirty.current = false
        if (viewRef.current) return
        setSaveState('saving')
        try {
          const saved = await putDraft(latest.current)
          setWorkflow({ status: saved.status })
          if (!dirty.current) setSaveState('saved')
        } catch (e) {
          dirty.current = false
          setSaveState('error')
          toast.fail(e)
        }
      }
    }
    running.current = run().finally(() => {
      running.current = null
    })
    return running.current
  }, [toast, setWorkflow])

  const change = useCallback(
    (patch: Partial<Draft> | ((d: Draft) => Partial<Draft>)) => {
      const part = typeof patch === 'function' ? patch(latest.current) : patch
      if (viewRef.current && editsForecast(part)) {
        toast.fail(new ApiError(viewLockedMessage(viewRef.current.name), 409))
        return
      }
      if (status.current === 'Published' && editsForecast(part)) {
        toast.fail(new ApiError(LOCKED_MESSAGE, 409))
        return
      }
      const next = { ...latest.current, ...part }
      latest.current = next
      setDraft(next)
      if (viewRef.current) return // choosing a scenario while looking is not saved
      dirty.current = true
      setSaveState('saving')
      if (timer.current !== null) window.clearTimeout(timer.current)
      timer.current = window.setTimeout(() => void save(), AUTOSAVE_MS)
    },
    [save, toast],
  )

  const flush = useCallback(async () => {
    if (timer.current !== null) window.clearTimeout(timer.current)
    timer.current = null
    if (dirty.current || running.current) await save()
  }, [save])

  // the draft the server holds is what the pages show now (and no published version is looked at)
  const show = useCallback(
    (next: { draft: Draft; workflow: Workflow }) => {
      viewRef.current = null
      rememberView(null)
      setViewing(null)
      latest.current = next.draft
      setDraft(next.draft)
      setWorkflow(next.workflow)
      setSaveState('saved')
    },
    [setWorkflow],
  )

  const newVersion = useCallback(
    async (source: NewVersionSource, savedId?: number, park = false) => {
      if (timer.current !== null) window.clearTimeout(timer.current)
      dirty.current = false
      await running.current
      setSaveState('saving')
      try {
        const aside = park ? fromServer(await getDraft()).draft : null // what the server holds, not a published version on screen
        const next = fromServer(await newDraft(source, savedId))
        if (aside) setParked(writeParked(aside))
        show(next)
      } catch (e) {
        setSaveState('error')
        toast.fail(e)
      }
    },
    [toast, show],
  )

  const openParked = useCallback(async () => {
    const slot = readParked()
    if (!slot) return
    await flush()
    if (timer.current !== null) window.clearTimeout(timer.current)
    dirty.current = false
    await running.current
    setSaveState('saving')
    let before: Draft | null = null
    let replaced = false
    try {
      before = fromServer(await getDraft()).draft
      const keep = (await getSavedDrafts()).unsaved // the draft being left has changes that exist nowhere else: it takes the place
      await newDraft('defaults')
      replaced = true
      await putDraft(slot.draft)
      const next = fromServer(await getDraft())
      if (keep) setParked(writeParked(before))
      else {
        clearParked()
        setParked(null)
      }
      show(next)
    } catch (e) {
      if (replaced) {
        // put the draft that was being worked on back; the one set aside stays where it is
        try {
          if (before) await putDraft(before)
          show(fromServer(await getDraft()))
        } catch {
          /* the error below is what the visitor sees */
        }
      }
      setSaveState('error')
      toast.fail(e)
    }
  }, [flush, show, toast])

  const dismissCleanStart = useCallback(() => setCleanStart(false), [])

  // Reloading within two hours keeps everything; the time of the last activity says when a visit is new.
  useEffect(() => {
    if (!loaded) return
    let last = 0
    const mark = () => {
      const now = Date.now()
      if (now - last < 30_000) return
      last = now
      touchSeen(now)
    }
    mark()
    window.addEventListener('pointerdown', mark)
    window.addEventListener('keydown', mark)
    return () => {
      window.removeEventListener('pointerdown', mark)
      window.removeEventListener('keydown', mark)
    }
  }, [loaded])

  // another tab of the same browser sets a draft aside or takes it back
  useEffect(() => {
    const sync = () => setParked(readParked())
    window.addEventListener('storage', sync)
    return () => window.removeEventListener('storage', sync)
  }, [])

  const enterView = useCallback(
    async (target: ViewRef, quiet = false) => {
      await flush() // your draft is safe on the server before the pages show something else
      try {
        const v = await getView(target)
        const info: Viewing = { target: v.target, ref: target, name: v.name, scenarioName: v.scenarioName, publishedAt: v.publishedAt ?? null, matches: v.matches ?? null, note: v.note, storedKpis: v.storedKpis ?? null, storedSeries: v.storedSeries ?? null }
        viewRef.current = info
        rememberView(target)
        latest.current = fromServer(v.draft).draft
        setDraft(latest.current)
        setViewing(info)
        return true
      } catch (e) {
        if (!quiet) toast.fail(e)
        return false
      }
    },
    [flush, toast],
  )

  // After a reload the version that was on screen comes back; if it cannot be shown any more, say so once and stay on the draft.
  const restored = useRef(false)
  useEffect(() => {
    if (!loaded || restored.current) return
    restored.current = true
    const target = storedView()
    if (!target) return
    void enterView(target, true).then((shown) => {
      if (shown) return
      rememberView(null)
      toast.say('The version you were looking at cannot be shown any more. You are back on your draft.')
    })
  }, [loaded, enterView, toast])

  const leaveView = useCallback(async () => {
    viewRef.current = null
    rememberView(null)
    setViewing(null)
    try {
      const d = await getDraft()
      const next = fromServer(d)
      latest.current = next.draft
      setDraft(next.draft)
      setWorkflow(next.workflow)
      setSaveState(d.exists ? 'saved' : 'idle')
    } catch (e) {
      toast.fail(e)
    }
  }, [toast, setWorkflow])

  const persist = useCallback(async () => {
    dirty.current = true
    await flush()
  }, [flush])

  const api = useMemo<DraftApi>(
    () => ({
      draft, loaded, saveState, workflow, change, flush, persist, setWorkflow, newVersion, viewing, enterView, leaveView,
      parked, openParked, cleanStart, dismissCleanStart,
    }),
    [draft, loaded, saveState, workflow, change, flush, persist, setWorkflow, newVersion, viewing, enterView, leaveView, parked, openParked, cleanStart, dismissCleanStart],
  )
  return <Ctx.Provider value={api}>{children}</Ctx.Provider>
}
