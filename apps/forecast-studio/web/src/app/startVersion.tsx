// "Start again with…" and opening a saved draft replace the draft you are working on (milestones 4.9, 4.9b and 4.10f). When that draft
// has changes that exist nowhere else (the server says so: GET /drafts/saved) they are set aside as "Unsaved draft" in this browser;
// only when something is already set aside does the page ask "Save your current draft first?". "Save as…" is the same box without
// starting anything, usable at any time.
import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { getSavedDrafts, saveDraft } from '../api/client'
import type { NewVersionSource, SavedDrafts } from '../api/types'
import { useDraft } from './draft'
import { readParked, switchPlan } from './parked'
import { keptNote, mustAsk, replaceLead, SAVED_QUERY, saveProblem, suggestedName } from './saved'
import { useToast } from './toast'

type Start = (source: NewVersionSource, savedId?: number) => void
interface Pending {
  source: NewVersionSource
  savedId?: number
}
interface Api {
  start: Start
  saveAs: () => void
  /** Swaps in the draft set aside as "Unsaved draft". */
  openUnsaved: () => void
}

const Ctx = createContext<Api>({ start: () => undefined, saveAs: () => undefined, openUnsaved: () => undefined })
/** Starts again: straight away, or after the visitor has said what happens to the current draft. */
export const useStartVersion = () => useContext(Ctx).start
/** Opens "Save your draft as…". */
export const useSaveAs = () => useContext(Ctx).saveAs
/** Opens the draft set aside as "Unsaved draft"; the draft you are on is set aside in its place if it has changes. */
export const useOpenUnsaved = () => useContext(Ctx).openUnsaved

export function StartVersionProvider({ children }: { children: ReactNode }) {
  const { flush, newVersion, openParked } = useDraft()
  const client = useQueryClient()
  const toast = useToast()
  // pending is null for "Save as…": the same box, and nothing is started afterwards
  const [ask, setAsk] = useState<{ pending: Pending | null; saved: SavedDrafts } | null>(null)

  const go = useCallback(
    async (pending: Pending, park = false) => {
      await newVersion(pending.source, pending.savedId, park)
      await client.invalidateQueries({ queryKey: SAVED_QUERY })
    },
    [newVersion, client],
  )

  const start = useCallback<Start>(
    (source, savedId) => {
      void (async () => {
        try {
          await flush() // the server judges the stored draft
          const saved = await client.fetchQuery({ queryKey: SAVED_QUERY, queryFn: getSavedDrafts, staleTime: 0 })
          const plan = switchPlan(mustAsk(saved), readParked() !== null)
          if (plan === 'ask') setAsk({ pending: { source, savedId }, saved })
          else await go({ source, savedId }, plan === 'park')
        } catch (e) {
          toast.fail(e)
        }
      })()
    },
    [flush, client, go, toast],
  )

  const saveAs = useCallback(() => {
    void (async () => {
      try {
        await flush()
        const saved = await client.fetchQuery({ queryKey: SAVED_QUERY, queryFn: getSavedDrafts, staleTime: 0 })
        if (saved.available) setAsk({ pending: null, saved })
        else toast.say('Saving drafts is not available yet. Please try again in a few minutes.')
      } catch (e) {
        toast.fail(e)
      }
    })()
  }, [flush, client, toast])

  const openUnsaved = useCallback(() => {
    void (async () => {
      try {
        await openParked()
        await client.invalidateQueries({ queryKey: SAVED_QUERY })
      } catch (e) {
        toast.fail(e)
      }
    })()
  }, [openParked, client, toast])

  const api = useMemo<Api>(() => ({ start, saveAs, openUnsaved }), [start, saveAs, openUnsaved])
  return (
    <Ctx.Provider value={api}>
      {children}
      {ask && (
        <SaveFirst
          saved={ask.saved}
          starting={ask.pending !== null}
          lead={ask.pending ? replaceLead(ask.pending.source, ask.saved.drafts.find((d) => d.id === ask.pending?.savedId)?.name ?? null) : ''}
          setAside={readParked() !== null}
          onCancel={() => setAsk(null)}
          onContinue={async (savedName) => {
            setAsk(null)
            if (ask.pending) await go(ask.pending)
            else if (savedName) toast.say(`Saved “${savedName}”`)
          }}
        />
      )}
    </Ctx.Provider>
  )
}

function SaveFirst({
  saved,
  starting,
  lead,
  setAside,
  onCancel,
  onContinue,
}: {
  saved: SavedDrafts
  starting: boolean
  lead: string
  setAside: boolean
  onCancel: () => void
  onContinue: (savedName?: string) => Promise<void>
}) {
  const client = useQueryClient()
  const [name, setName] = useState(() => suggestedName(
    saved.fromSaved,
    saved.drafts.map((d) => d.name),
    new Date(),
  ))
  const [problem, setProblem] = useState<string | null>(null)
  const [replace, setReplace] = useState(false) // the name is used and the visitor was asked about overwriting it
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && !busy && onCancel()
    document.addEventListener('keydown', esc)
    return () => document.removeEventListener('keydown', esc)
  }, [busy, onCancel])

  const typed = (value: string) => {
    setName(value)
    setProblem(null) // the message was about the name as it was
    setReplace(false)
  }
  const save = async () => {
    setBusy(true)
    setProblem(null)
    try {
      await saveDraft(name, replace)
      await client.invalidateQueries({ queryKey: SAVED_QUERY })
    } catch (e) {
      const found = saveProblem(e)
      setReplace(found.kind === 'taken')
      setProblem(found.kind === 'taken' ? `You already have a saved draft called “${name.trim()}”. Replace it with this draft, or choose another name.` : found.message)
      setBusy(false)
      return
    }
    await onContinue(name.trim())
  }

  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && !busy && onCancel()}>
      <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="save-first-title" data-testid="save-first">
        <h3 id="save-first-title">{starting ? 'Save your current draft first?' : 'Save your draft as…'}</h3>
        <p className="lbl">
          {starting
            ? `${lead}${setAside ? ' You already have an “Unsaved draft” set aside, and there is room for only one.' : ''} Give this one a name to keep a copy you can open again.`
            : 'Keep a copy of your draft under a name. You can open it again from Work on in the version menu at the top.'}
        </p>
        <label>
          Name
          <input className="input" autoFocus maxLength={30} value={name} onChange={(e) => typed(e.target.value)} />
        </label>
        <p className="lbl">{keptNote(saved.limit)}</p>
        {problem && (
          <div className="notice err" role="alert">
            {problem}
          </div>
        )}
        <div className="inrow">
          {starting && (
            <button type="button" className="btn" disabled={busy} onClick={() => void onContinue()}>
              Replace without saving
            </button>
          )}
          <span className="sp" />
          <button type="button" className="btn" disabled={busy} onClick={onCancel}>
            Cancel
          </button>
          <button type="button" className="btn p" disabled={busy || !name.trim()} onClick={() => void save()}>
            {replace ? (starting ? 'Replace it and continue' : 'Replace it') : starting ? 'Save and continue' : 'Save'}
          </button>
        </div>
      </div>
    </div>
  )
}
