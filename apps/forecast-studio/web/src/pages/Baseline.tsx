import { IconCircle, IconCircleDot, IconList } from '@tabler/icons-react'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { Baseline as BaselineData, BaselineSeries, MethodId } from '../api/types'
import { useBaseline, useCompare } from '../app/data'
import { useDraft } from '../app/draft'
import { chooseMethod, formatRunTime, hiddenMethods, legendName, METHOD_COLOURS, testCaption } from '../baseline/model'
import { recalculatedNote } from '../app/view'
import { formatEuroShort, formatPercent, formatSignedPercent, scenarioPhrase } from '../format'
import { DataGate } from '../shell/DataGate'
import { LandingBar, useGoTo, useLanding } from '../shell/landing'
import { Tip } from '../shell/Tip'

const BaselineChart = lazy(() => import('../charts/BaselineChart'))

const CHART_TIP =
  'Black line: actual history, up to the dashed “Last actual” line. Coloured lines: each method’s forecast; in the shaded test period they ' +
  'show blind guesses next to reality. The band around the selected method is its 80% range: it widens because the further ahead, the ' +
  'less certain. All methods are drawn; click a name in the legend to hide or show its line.\n\n' +
  'For the Ensemble the band is the average of the three methods’ bands: an approximation, not a statistical interval.'
const METHODS_TIP =
  'We hid the last 6 months, asked each method to predict them blind, then compared with what really happened. The most accurate ' +
  'method is picked automatically; click another to use it for this series.\n\n' +
  'Average miss (WAPE): the total size of the misses as a % of the actual amount.\n\n' +
  'Against the benchmark (MASE): the method’s error divided by the error of repeating the last actual month, over the same 6 test ' +
  'months. 0.80× means a 20% smaller error. This is simpler than the textbook MASE.\n\n' +
  'Bias: whether the misses lean one way.'
const GAP_TIP =
  'Statistics only knows history. The business view (Drivers) is built from sales, churn, pricing and hiring assumptions, one driver for ' +
  'each series here. When both point to a similar number, the forecast is more credible. A gap above 3% is flagged.\n\n' +
  'The statistical range for the year adds up the monthly 80% ranges of the series: a deliberately wide approximation. Your drivers are ' +
  '“plausible” when they are further than 3% from statistics but still inside that range.\n\n' +
  'Adjustments you made on the P&L are not part of this: it holds statistics against the drivers only.'

export default function BaselinePage() {
  return (
    <DataGate skeleton={<div className="skel big" />}>
      <Loaded />
    </DataGate>
  )
}

function Loaded() {
  const [params, setParams] = useSearchParams()
  const query = useBaseline(params.get('series'))
  if (query.isError) {
    return (
      <div className="notice err" role="alert">
        The baseline could not be loaded. {query.error.message}
        <button type="button" className="btn sm" style={{ marginLeft: 12 }} onClick={() => void query.refetch()}>
          Try again
        </button>
      </div>
    )
  }
  if (!query.data) return <div className="skel big" />
  return <Page data={query.data} stale={query.isPlaceholderData} pick={(key) => setParams({ series: key })} />
}

function Page({ data, stale, pick }: { data: BaselineData; stale: boolean; pick: (key: string) => void }) {
  const { draft } = useDraft()
  const landing = useLanding()
  const [log, setLog] = useState(landing.id === 'fallback') // Needs attention about fallbacks opens the run log, where they are listed
  const title = (
    <div>
      <div className="h1">
        Statistical baseline{' '}
        <Tip text="Before anyone adjusts a number, statistics predicts the future from history alone. This neutral starting point is what human judgement is measured against." />
      </div>
      <div className="lbl">Step 1 of 7</div>
    </div>
  )
  const shown = data.selected
  if (!data.available || !shown) {
    return (
      <>
        <div className="hrow">{title}</div>
        <div className="card">{data.message}</div>
      </>
    )
  }
  const series = data.series ?? []
  const accounts = [...new Set(series.map((s) => s.accountName))]
  return (
    <>
      <div className="hrow">
        {title}
        <div className="sp" />
        <select aria-label="Series" value={shown.key} onChange={(e) => pick(e.target.value)}>
          {accounts.map((account) => (
            <optgroup key={account} label={account}>
              {series
                .filter((s) => s.accountName === account)
                .map((s) => (
                  <option key={s.key} value={s.key}>
                    {s.label}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
        <span className="lbl">
          Last run {data.runAt ? formatRunTime(data.runAt) : ''} · {data.seriesCount} series
        </span>
        <button type="button" className="btn" aria-expanded={log} onClick={() => setLog(!log)}>
          <IconList size={16} aria-hidden />
          {log ? 'Hide run log' : 'Show run log'}
        </button>
      </div>
      <LandingBar landing={landing} />
      {log && <RunLog data={data} landed={landing.id === 'fallback'} />}
      <div className={stale ? 'fade' : ''}>
        <SeriesCards key={shown.key} shown={shown} best={series.find((s) => s.key === shown.key)?.best} chosen={draft.methods[shown.key]} />
      </div>
      <CompareCard key={shown.key} series={shown.key} />
    </>
  )
}

function RunLog({ data, landed }: { data: BaselineData; landed: boolean }) {
  const { draft } = useDraft()
  const names = Object.fromEntries((data.selected?.methods ?? []).map((m) => [m.method, m.name]))
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (landed) box.current?.scrollIntoView({ block: 'center' })
  }, [landed])
  return (
    <div className={`card runlog${landed ? ' landed' : ''}`} ref={box} data-testid="run-log">
      <h3>Run log</h3>
      <div className="lbl">The statistics run every night; they recalculate when new actuals arrive.</div>
      <div className="tw scroll">
        <table className="t">
          <thead>
            <tr>
              <th className="st">Series</th>
              <th>Method used</th>
              <th>Fallbacks</th>
            </tr>
          </thead>
          <tbody>
            {(data.series ?? []).map((s) => (
              <tr key={s.key} className={landed && s.fallbacks.length > 0 ? 'landed' : undefined}>
                <td className="st">{s.label}</td>
                <td>
                  {names[draft.methods[s.key] ?? s.best]}
                  {draft.methods[s.key] ? ' (your choice)' : ''}
                </td>
                <td>{s.fallbacks.join(' ') || 'none'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function SeriesCards({ shown, best, chosen }: { shown: BaselineSeries; best: MethodId | undefined; chosen: MethodId | undefined }) {
  const { change } = useDraft()
  const [off, setOff] = useState<ReadonlySet<MethodId>>(new Set()) // lines the visitor hid in the legend; all methods are drawn at first
  const selected = chosen ?? best ?? shown.methods[0].method
  const hidden = hiddenMethods(selected, off)
  const current = shown.methods.find((m) => m.method === selected) ?? shown.methods[0]
  const widest = Math.max(...shown.methods.map((m) => m.wape ?? 0), 1)

  const toggle = (method: MethodId) =>
    setOff((was) => {
      const next = new Set(was)
      if (!next.delete(method)) next.add(method)
      return next
    })
  const select = (method: MethodId) => {
    setOff((was) => new Set([...was].filter((m) => m !== method))) // the selected method is drawn anyway; the other lines stay as they are
    change((d) => ({ methods: chooseMethod(d.methods, shown.key, method, best ?? method) }))
  }

  return (
    <>
      <div className="card">
        <h3>
          What does statistics expect? <Tip text={CHART_TIP} />
          {shown.shortHistory && <span className="tag t-amb">Short history: {shown.historyLength} months</span>}
        </h3>
        <ul className="legend" aria-label="Chart lines">
          <li>
            <span className="legenditem">
              <svg width="30" height="10" viewBox="0 0 30 10" aria-hidden>
                <line x1="1" y1="5" x2="29" y2="5" style={{ stroke: 'var(--ln-actual)' }} strokeWidth={2.5} />
              </svg>
              Actual
            </span>
          </li>
          {shown.methods.map((m) => {
            const isSelected = m.method === selected
            const on = !hidden.has(m.method)
            return (
              <li key={m.method}>
                <button
                  type="button"
                  className={`${on ? '' : 'off'}${isSelected ? ' sel' : ''}`}
                  aria-pressed={on}
                  title={isSelected ? 'The selected method is always shown. Choose another method below to change it.' : 'Show or hide this line'}
                  onClick={() => !isSelected && toggle(m.method)}
                >
                  <svg width="30" height="10" viewBox="0 0 30 10" aria-hidden>
                    <line x1="1" y1="5" x2="29" y2="5" style={{ stroke: METHOD_COLOURS[m.method] }} strokeWidth={isSelected ? 3 : 1.5} />
                  </svg>
                  {legendName(m.method, m.name)}
                </button>
              </li>
            )
          })}
          <li>
            <span className="legenditem">
              <svg width="30" height="10" viewBox="0 0 30 10" aria-hidden>
                <rect x="1" y="1" width="28" height="8" style={{ fill: METHOD_COLOURS[selected] }} fillOpacity={0.25} />
              </svg>
              80% range ({current.name})
            </span>
          </li>
        </ul>
        <div className="lbl chartnote testnote">
          <span className="testswatch" aria-hidden />
          {testCaption(shown.historyMonths, shown.testMonths)}
        </div>
        <Suspense fallback={<div className="skel big" />}>
          <BaselineChart data={shown} selected={selected} hidden={hidden} />
        </Suspense>
        <div className="chip summary" data-testid="summary">
          {current.summary}
          {shown.lumpyNote && <div className="amb">{shown.lumpyNote}</div>}
        </div>
      </div>
      <div className="card">
        <h3>
          Which method predicts best? <Tip text={METHODS_TIP} />
        </h3>
        <div role="radiogroup" aria-label="Method for this series">
          {shown.methods.map((m) => {
            const on = m.method === selected
            return (
              <button
                key={m.method}
                type="button"
                role="radio"
                aria-checked={on}
                className={`nrow method${on ? ' on' : ''}`}
                onClick={() => select(m.method)}
              >
                {on ? <IconCircleDot size={18} aria-hidden /> : <IconCircle size={18} aria-hidden />}
                <span className="what">
                  <span>
                    <span className="dot" style={{ background: METHOD_COLOURS[m.method], marginRight: 6 }} />
                    {m.name} {m.best && <span className="tag t-pos">Most accurate</span>}{' '}
                    {m.method === 'SeasonalNaive' && <span className="tag">Candidate</span>}{' '}
                    {m.fallbackSeries > 0 && <span className="tag t-amb">Fallback on {m.fallbackSeries} series</span>}
                  </span>
                  <span className="lbl">{m.description}</span>
                  {m.fallbackText && <span className="lbl amb">{m.fallbackText}</span>}
                </span>
                <span className="miss">
                  <span className="inrow">
                    <span className="bar">
                      <i style={{ width: `${((m.wape ?? 0) / widest) * 100}%`, background: METHOD_COLOURS[m.method] }} />
                    </span>
                    <span>{m.wape === null ? 'n/a' : formatPercent(m.wape)}</span>
                  </span>
                  <span className="lbl">{m.biasText}</span>
                </span>
                <span className="bench">
                  <span>{m.mase === null ? 'n/a' : `${m.mase.toFixed(2)}×`}</span>
                  <span className={`lbl${m.mase !== null && m.mase < 1 ? ' up' : ''}`}>{m.benchmarkText}</span>
                </span>
              </button>
            )
          })}
        </div>
      </div>
    </>
  )
}

function CompareCard({ series }: { series: string }) {
  const { viewing } = useDraft()
  const query = useCompare(series)
  const here = useLanding().id === 'gap' // arriving from Needs attention: this card is the place
  const goTo = useGoTo()
  const card = useRef<HTMLDivElement>(null)
  const data = query.data
  useEffect(() => {
    if (here && data) card.current?.scrollIntoView({ block: 'center' })
  }, [here, data !== undefined])
  if (query.isError) return null // the page above still says what statistics expect; the comparison is an addition
  if (!data) return <div className="skel big" />
  const widest = Math.max(data.statistics, data.drivers, 1)
  const bar = (label: string, value: number, colour: string) => (
    <div className="inrow">
      <span className="gaplabel">{label}</span>
      <span className="bar">
        <i style={{ width: `${(value / widest) * 90}%`, background: colour }} />
      </span>
      <b className="gapvalue">{formatEuroShort(value)}</b>
    </div>
  )
  const lever = data.lever
  return (
    <div className={`card${here ? ' landed' : ''}`} ref={card} data-testid="gap-card" data-verdict={data.verdict}>
      <h3>
        Does it agree with the business view? <Tip text={GAP_TIP} />
      </h3>
      <div className="lbl">
        {data.label.charAt(0).toUpperCase() + data.label.slice(1)}, next 12 months, {scenarioPhrase(data.scenarioName)}.
        {recalculatedNote(viewing)}
      </div>
      <p className={`verdict v-${data.verdict}`} data-testid="verdict">
        <b>{data.headline}</b>
      </p>
      {bar('Statistics', data.statistics, 'var(--ln-base)')}
      {bar('Business drivers', data.drivers, 'var(--ln-actual)')}
      <div className="inrow">
        <span className={`tag ${data.verdict === 'agree' ? 't-pos' : 't-amb'}`}>Gap {formatSignedPercent(data.gapPct)}</span>
        <span>{data.detail}</span>
      </div>
      {lever && (
        <div className="inrow lever" data-testid="lever">
          <span>{lever.sentence}</span>
          <div className="sp" />
          <button type="button" className="btn" onClick={() => goTo(lever.target, 'from-baseline')}>
            Open this driver
          </button>
        </div>
      )}
      {data.adjustmentsNote && <div className="lbl">{data.adjustmentsNote}</div>}
      <div className="lbl">{data.biasText}</div>
    </div>
  )
}
