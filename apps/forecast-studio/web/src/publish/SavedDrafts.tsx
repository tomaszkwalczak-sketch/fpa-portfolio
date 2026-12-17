// "Your saved drafts" (milestone 4.9): copies of your draft kept under a name. Open puts a copy back as the draft you work on (the saved
// one stays); Delete removes it. They are yours alone, kept 30 days after your last visit.
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { deleteSavedDraft, getSavedDrafts } from '../api/client'
import type { SavedDraft } from '../api/types'
import { useDraft } from '../app/draft'
import { SAVED_QUERY } from '../app/saved'
import { useSession } from '../app/session'
import { useStartVersion } from '../app/startVersion'
import { useToast } from '../app/toast'
import { publishedDate } from '../home/model'
import { Tip } from '../shell/Tip'

export default function SavedDrafts() {
  const { ready } = useSession()
  const { draft } = useDraft()
  const start = useStartVersion()
  const client = useQueryClient()
  const toast = useToast()
  const [asking, setAsking] = useState<number | null>(null)
  const [busy, setBusy] = useState<number | null>(null)
  const saved = useQuery({ queryKey: SAVED_QUERY, queryFn: getSavedDrafts, enabled: ready })

  if (!saved.data?.available) return null // before the database has the feature, or still loading: nothing to show
  const { drafts, limit } = saved.data

  const remove = async (id: number) => {
    setBusy(id)
    try {
      client.setQueryData(SAVED_QUERY, await deleteSavedDraft(id))
    } catch (e) {
      toast.fail(e)
      void client.invalidateQueries({ queryKey: SAVED_QUERY })
    } finally {
      setBusy(null)
      setAsking(null)
    }
  }

  return (
    <div className="card" data-testid="saved-drafts">
      <h3>
        Your saved drafts{' '}
        <Tip text={`When you start a new version you can keep your current draft under a name. You may keep ${limit}. They are private to this browser and are removed 30 days after your last visit.`} />
      </h3>
      {drafts.length === 0 ? (
        <p className="lbl">Nothing saved yet. Starting a new version asks whether to save your current draft first.</p>
      ) : (
        <div className="tw">
          <table className="t">
            <thead>
              <tr>
                <th className="st">Name</th>
                <th>Saved</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {drafts.map((d) => (
                <tr key={d.id} data-testid={`saved-${d.id}`}>
                  <td className="st">
                    {d.name} {draft.ui.fromSaved === d.name && <span className="tag t-acc">Opened</span>}
                  </td>
                  <td>{publishedDate(d.savedAt)}</td>
                  <td>
                    <Actions
                      saved={d}
                      asking={asking === d.id}
                      busy={busy === d.id}
                      open={() => start('saved', d.id)}
                      ask={() => setAsking(d.id)}
                      cancel={() => setAsking(null)}
                      remove={() => void remove(d.id)}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="lbl">
        {drafts.length} of {limit} saved. Open puts a copy in front of you as your draft; the saved one stays as it is.
      </p>
    </div>
  )
}

function Actions({ saved, asking, busy, open, ask, cancel, remove }: { saved: SavedDraft; asking: boolean; busy: boolean; open: () => void; ask: () => void; cancel: () => void; remove: () => void }) {
  if (asking) {
    return (
      <span className="inrow">
        <span className="lbl">Delete “{saved.name}”?</span>
        <button type="button" className="btn sm" disabled={busy} onClick={remove}>
          Yes, delete
        </button>
        <button type="button" className="btn sm" disabled={busy} onClick={cancel}>
          Keep
        </button>
      </span>
    )
  }
  return (
    <span className="inrow">
      <button type="button" className="btn sm p" aria-label={`Open ${saved.name}`} onClick={open}>
        Open
      </button>
      <button type="button" className="btn sm" aria-label={`Delete ${saved.name}`} onClick={ask}>
        Delete
      </button>
    </span>
  )
}
