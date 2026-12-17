// Version history (FORECAST_STUDIO.md section 5.8): the official versions and your own, and Compare with your forecast.
// Every figure is read from the database views Power BI uses; the server makes the differences.
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { getVersion, getVersions } from '../api/client'
import type { VersionRow } from '../api/types'
import { requestOf } from '../app/data'
import { useDraft } from '../app/draft'
import { useSession } from '../app/session'
import { ARR_RATE_NOTE, scenarioPhrase } from '../format'
import { publishedDate } from '../home/model'
import { CompareTable } from '../scenarios/CompareTable'
import { Tip } from '../shell/Tip'
import { millions } from './model'
import SavedDrafts from './SavedDrafts'

export default function History() {
  const { ready } = useSession()
  const { workflow, viewing } = useDraft()
  const [chosen, setChosen] = useState<number | null>(null)
  const versions = useQuery({ queryKey: ['versions', workflow.status], queryFn: getVersions, enabled: ready, gcTime: 0 })

  if (versions.isError) return <Failed what="The version history" message={versions.error.message} again={() => void versions.refetch()} />
  if (!versions.data) return <div className="skel big" />
  const list = versions.data.versions
  const version = list.find((v) => v.id === chosen) ?? null

  return (
    <>
      <div className="card">
        <h3>
          Version history{' '}
          <Tip text="Official forecasts are made once a month by a scheduled job. Your own published versions are listed too. Versions of other visitors are not listed here; Power BI shows them." />
        </h3>
        {list.length === 0 ? (
          <p className="lbl">Nothing has been published yet.</p>
        ) : (
          <div className="tw">
            <table className="t versions" data-testid="versions">
              <thead>
                <tr>
                  <th className="st">Version</th>
                  <th>Months</th>
                  <th>Published</th>
                  <th>Scenario</th>
                  <th>Revenue</th>
                  <th>EBITDA</th>
                  <th>
                    ARR at end <Tip text={`Annual recurring revenue in the version's last month. ${ARR_RATE_NOTE}.`} left />
                  </th>
                  <th>Cash at end</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {list.map((v) => (
                  <Row
                    key={v.id}
                    version={v}
                    selected={v.id === chosen}
                    compare={() => setChosen(v.id === chosen ? null : v.id)}
                    off={viewing !== null}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="lbl">Each version’s figures cover its own 12 months. Compare puts one next to your forecast over the months both have.</p>
      </div>
      <SavedDrafts />
      {version && <Comparison key={version.id} version={version} />}
    </>
  )
}

function Row({ version: v, selected, compare, off }: { version: VersionRow; selected: boolean; compare: () => void; off: boolean }) {
  return (
    <tr data-testid={`version-${v.id}`}>
      <td className="st">
        {v.name} <span className={`tag ${v.official ? 't-pos' : 't-acc'}`}>{v.official ? 'Official' : 'Yours'}</span>
      </td>
      <td>{v.months}</td>
      <td>{v.publishedAt ? publishedDate(v.publishedAt) : '–'}</td>
      <td>{v.case ?? '–'}</td>
      <td>{millions(v.revenue)}</td>
      <td>{millions(v.ebitda)}</td>
      <td>{millions(v.closingArr)}</td>
      <td>{millions(v.closingCash)}</td>
      <td>
        <button
          type="button"
          className={`btn sm${selected ? ' p' : ''}`}
          aria-pressed={selected}
          aria-label={`Compare ${v.name}`}
          disabled={off}
          title={off ? 'Compare puts a version next to your own draft. Go back to your draft first.' : undefined}
          onClick={compare}
        >
          Compare
        </button>
      </td>
    </tr>
  )
}

function Comparison({ version }: { version: VersionRow }) {
  const { draft, loaded, flush } = useDraft()
  const selected = draft.ui.selected
  const box = useRef<HTMLDivElement>(null)
  const out = useQuery({
    queryKey: ['version', version.id, selected, JSON.stringify(requestOf(draft))],
    queryFn: async () => {
      await flush() // the comparison is made with the stored forecast
      return getVersion(version.id, selected)
    },
    enabled: loaded,
    gcTime: 0,
    placeholderData: keepPreviousData,
  })
  const shown = Boolean(out.data)
  useEffect(() => {
    if (shown) box.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [shown])

  if (out.isError) return <Failed what="The comparison" message={out.error.message} again={() => void out.refetch()} />
  if (!out.data) return <div className="skel big" />
  const { view, difference, name, scenarioName } = out.data
  return (
    <div className={`card${out.isPlaceholderData ? ' fade' : ''}`} ref={box} data-testid="comparison">
      <div className="crow">
        <h3>Your forecast next to {name}</h3>
        <div className="sp" />
        {view && <span className="lbl">{view.label} · € thousands</span>}
      </div>
      <p className="lbl">Your side is {scenarioPhrase(scenarioName) === scenarioName ? scenarioName : `the ${scenarioName} scenario`}. Change it with the version button at the top.</p>
      {view ? (
        <CompareTable view={view} difference={difference} mark={(c) => (c.id === 'version' ? 'a' : 'sel')} />
      ) : (
        <p className="lbl">The two have no month in common, so there is nothing to put side by side.</p>
      )}
    </div>
  )
}

function Failed({ what, message, again }: { what: string; message: string; again: () => void }) {
  return (
    <div className="notice err" role="alert">
      {what} could not be loaded. {message}
      <button type="button" className="btn sm" onClick={again}>
        Try again
      </button>
    </div>
  )
}
