import { IconSparkles } from '@tabler/icons-react'
import { Fragment, lazy, Suspense, useMemo, useState } from 'react'
import type { Bridge, Calc, CompareColumn, CompareView, Context, ScenarioCard, Scenarios } from '../api/types'
import { aiBridgeSummary } from '../api/client'
import { useAiText } from '../app/aiText'
import { requestOf, useCalc, useContextData, useScenarios } from '../app/data'
import { useDraft } from '../app/draft'
import { resetScenario } from '../drivers/model'
import { isQuarterEnd } from '../fiscal'
import { existingSide, isOwn, removeScenario } from '../scenarios/ai'
import { AiBox } from '../scenarios/AiBox'
import { recalculatedNote } from '../app/view'
import { formatEuroFull, formatEuroShort, formatPercent, formatSignedEuroShort, monthLabel } from '../format'
import { chips, fiscalStarts, METRICS, type Metric } from '../home/model'
import { scenarioChartNote, scenarioLegend, scenarioLines, signedEuro, versusBase, waterfall } from '../scenarios/model'
import { CompareTable } from '../scenarios/CompareTable'
import { TIPS } from '../scenarios/tips'
import { DataGate } from '../shell/DataGate'
import { Fold } from '../shell/Fold'
import { Legend, toggled } from '../shell/Legend'
import { Tip } from '../shell/Tip'

const TimeChart = lazy(() => import('../charts/TimeChart'))
const BridgeChart = lazy(() => import('../charts/BridgeChart'))

export default function ScenariosPage() {
  return (
    <DataGate skeleton={<div className="skel big" />}>
      <Loaded />
    </DataGate>
  )
}

function Loaded() {
  // what the bridge goes between is a way of looking, not part of the draft: it is not saved
  const [pickedFrom, setFrom] = useState('base')
  const [pickedTo, setTo] = useState('down')
  const { draft } = useDraft()
  // a scenario that was removed (or went with a new version) cannot stay on a side of the bridge
  const fromId = existingSide(draft, pickedFrom, 'base')
  const toId = existingSide(draft, pickedTo, 'down')
  const context = useContextData()
  const calc = useCalc()
  const page = useScenarios(fromId, toId)
  const failed = context.error ?? calc.error ?? page.error
  const notice = failed && (
    <div className="notice err" role="alert">
      The numbers could not be loaded. {failed.message}
      <button type="button" className="btn sm" onClick={() => void Promise.all([context.refetch(), calc.refetch(), page.refetch()])}>
        Try again
      </button>
    </div>
  )
  if (!context.data || !calc.data || !page.data) return notice || <div className="skel big" />
  return (
    <div className={page.isPlaceholderData || calc.isPlaceholderData ? 'fade' : undefined}>
      {notice}
      <View ctx={context.data} calc={calc.data} page={page.data} fromId={fromId} toId={toId} setFrom={setFrom} setTo={setTo} />
    </div>
  )
}

interface ViewProps {
  ctx: Context
  calc: Calc
  page: Scenarios
  fromId: string
  toId: string
  setFrom: (id: string) => void
  setTo: (id: string) => void
}

function View({ ctx, calc, page, fromId, toId, setFrom, setTo }: ViewProps) {
  const { viewing } = useDraft()
  const n = page.adjustmentCount
  return (
    <>
      <div className="hrow hfold">
        <div>
          <div className="h1">
            Scenarios <Tip text={TIPS.page} />
          </div>
          <div className="lbl">
            Step 4 of 7
            {recalculatedNote(viewing)}
          </div>
        </div>
        <div className="sp" />
        {n > 0 && (
          <div className="lbl" data-testid="adjustment-note">
            <Fold>
              Your {n} {n === 1 ? 'adjustment is' : 'adjustments are'} in every scenario, not in the Budget or the last official forecast.
            </Fold>
          </div>
        )}
      </div>

      <Cards cards={page.cards} months={page.months} />
      <AiBox onApplied={setTo} />
      <ChartCard ctx={ctx} calc={calc} />
      <Compare views={page.views} />
      <BridgeCard page={page} fromId={fromId} toId={toId} setFrom={setFrom} setTo={setTo} />
    </>
  )
}

// ----------------------------------------------------------------------------- the cards

function Cards({ cards, months }: { cards: ScenarioCard[]; months: string[] }) {
  const { draft, change } = useDraft()
  const base = cards.find((c) => c.id === 'base')!
  return (
    <div className="cards">
      {cards.map((c) => {
        const shown = draft.ui.selected === c.id
        const lines = [
          { label: 'Revenue', value: c.revenue, base: base.revenue, extra: '' },
          { label: 'EBITDA', value: c.ebitda, base: base.ebitda, extra: '' },
          { label: 'Lowest cash', value: c.lowestCash, base: base.lowestCash, extra: ` in ${monthLabel(months[c.lowestCashMonth])}` },
        ]
        return (
          <div key={c.id} className={`card scard s-${c.id}${shown ? ' shown' : ''}`} data-testid={`card-${c.id}`}>
            <h3>
              {c.name} {c.id === 'base' && <Tip text={TIPS.cards} />}
              {shown && <span className="tag t-acc">on all pages</span>}
            </h3>
            <div className="lbl changes">{c.changes.join(' · ')}</div>
            <dl>
              {lines.map((l) => {
                const delta = c.id === 'base' ? null : versusBase(l.value, l.base)
                return (
                  <Fragment key={l.label}>
                    <dt>{l.label}</dt>
                    <dd>
                      <b>{formatEuroShort(l.value)}</b>
                      {l.extra}
                      {delta && <span className={`lbl ${delta.tone}`}>{delta.text}</span>}
                    </dd>
                  </Fragment>
                )
              })}
            </dl>
            <div className="cardfoot">
              {(c.follows || c.ownDrivers) && <span className="lbl">{c.follows ? 'Follows Base' : 'Does not follow Base'}</span>}
              <span className="sp" />
              {c.ownDrivers && (
                <span className="withtip">
                  <button type="button" className="btn sm" onClick={() => change((d) => resetScenario(d, c.id))}>
                    Follow Base again
                  </button>
                  <Tip text={TIPS.followBase} left />
                </span>
              )}
              {isOwn(draft, c.id) && <Remove name={c.name} onRemove={() => change((d) => removeScenario(d, c.id))} />}
              {!shown && (
                <span className="withtip">
                  <button type="button" className="btn sm" onClick={() => change((d) => ({ ui: { ...d.ui, selected: c.id } }))}>
                    Show on all pages
                  </button>
                  <Tip text={TIPS.showOnAll} left />
                </span>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}

/** Asked twice: a removed scenario cannot be brought back, and making it again costs an AI run. */
function Remove({ name, onRemove }: { name: string; onRemove: () => void }) {
  const [sure, setSure] = useState(false)
  return (
    <span className="withtip">
      <button type="button" className={`btn sm${sure ? ' p' : ''}`} aria-label={sure ? `Click again to remove ${name}` : `Remove ${name}`} onClick={() => (sure ? onRemove() : setSure(true))} onBlur={() => setSure(false)}>
        {sure ? 'Click again' : 'Remove'}
      </button>
      <Tip text={TIPS.remove} left />
    </span>
  )
}

// ----------------------------------------------------------------------------- the chart

function ChartCard({ ctx, calc }: { ctx: Context; calc: Calc }) {
  const [metric, setMetric] = useState<Metric>('revenue')
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set())
  const legend = useMemo(() => scenarioLegend(ctx, calc), [ctx, calc])
  const lines = useMemo(() => scenarioLines(ctx, calc, metric, hidden), [ctx, calc, metric, hidden])
  const months = useMemo(() => [...ctx.histMonths, ...ctx.months], [ctx])
  const labelAt = useMemo(() => months.flatMap((m, i) => (isQuarterEnd(m) ? [i] : [])), [months])
  const starts = useMemo(() => fiscalStarts(ctx), [ctx])
  const names = useMemo(() => months.map(monthLabel), [months])
  const selected = calc.scenarios.find((s) => s.id === calc.selected) ?? calc.scenarios[0]
  const label = METRICS.find((m) => m.id === metric)!.label
  return (
    <div className="card">
      <div className="crow">
        <h3>
          All scenarios <Tip text={TIPS.chart} />
        </h3>
        <div className="seg" role="group" aria-label="Metric">
          {METRICS.map((m) => (
            <button key={m.id} type="button" className={metric === m.id ? 'on' : ''} aria-pressed={metric === m.id} onClick={() => setMetric(m.id)}>
              {m.label}
            </button>
          ))}
        </div>
        <Tip text={TIPS.metric} />
        <div className="sp" />
        <div className="chips" data-testid="scenario-chips">
          <span className="lbl">{selected.name}:</span>
          {chips(ctx.actual.series[metric], selected.series[metric]).map((c) => (
            <span key={c.months} className="chip">
              +{c.months}M{' '}
              <b className={c.change >= 0 ? 'up' : 'dn'}>
                {formatSignedEuroShort(c.change)} · {c.percent >= 0 ? '+' : '−'}
                {formatPercent(Math.abs(c.percent))}
              </b>
            </span>
          ))}
          <Tip text={TIPS.chips} left />
        </div>
      </div>
      <Legend items={legend} hidden={hidden} onToggle={(id) => setHidden((h) => toggled(h, id))} />
      <Suspense fallback={<div className="skel big" />}>
        <TimeChart
          months={names}
          lines={lines}
          labelAt={labelAt}
          fiscalStarts={starts}
          label={`${label}: 12 actual months, then every scenario, the last official forecast and the Budget. The table below compares their totals.`}
        />
      </Suspense>
      <div className="lbl chartnote">
        <Fold>{scenarioChartNote(ctx, calc, metric)}</Fold>
      </div>
    </div>
  )
}

// ----------------------------------------------------------------------------- the compare table

function Compare({ views }: { views: CompareView[] }) {
  const { draft } = useDraft()
  const [viewId, setView] = useState<CompareView['id']>('next12')
  const view = views.find((v) => v.id === viewId) ?? views[0]
  const mark = (c: CompareColumn) => (c.id === draft.ui.selected ? 'sel' : c.kind === 'scenario' ? '' : 'a')
  return (
    <div className="card">
      <div className="crow">
        <h3>
          Compare <Tip text={TIPS.compare} />
        </h3>
        {views.length > 1 && (
          <>
            <div className="seg" role="group" aria-label="Months compared">
              {views.map((v) => (
                <button key={v.id} type="button" className={v.id === view.id ? 'on' : ''} aria-pressed={v.id === view.id} onClick={() => setView(v.id)}>
                  {v.label.split(' · ')[0]}
                </button>
              ))}
            </div>
            <Tip text={TIPS.viewSwitch} />
          </>
        )}
        <div className="sp" />
        <span className="lbl viewlabel">{view.label} · € thousands</span>
      </div>
      {view.note && (
        <div className="lbl" data-testid="compare-note">
          <Fold>{view.note}</Fold>
        </div>
      )}
      <CompareTable view={view} mark={mark} />
    </div>
  )
}

// ----------------------------------------------------------------------------- the EBITDA bridge

/** The program's sentence about the bridge, or the AI's one while it still belongs to what is drawn. */
function Sentence({ bridge, fromId, toId }: { bridge: Bridge; fromId: string; toId: string }) {
  const { draft } = useDraft()
  // the scenario shown on all pages does not change the bridge
  const ai = useAiText(aiBridgeSummary, { ...requestOf(draft), selected: 'base', fromId, toId })
  const drawn = bridge.fromId === fromId && bridge.toId === toId
  const worth = drawn && bridge.steps.some((s) => Math.abs(s.amount) >= 500)
  const written = drawn ? ai.lines : null
  return (
    <>
      <p className="chip summary" data-testid="bridge-sentence">
        {written ? written[0] : bridge.sentence} <Tip text={TIPS.sentence} />
      </p>
      {worth && (
        <div className="inrow">
          <button type="button" className="btn sm" disabled={ai.pending || Boolean(ai.unavailable)} onClick={ai.write}>
            <IconSparkles size={14} aria-hidden />
            {ai.pending ? 'Writing…' : written ? 'Write again' : 'Summarise with AI'}
          </button>
          <span className="lbl">uses 1 AI run</span>
          {written && <span className="tag t-acc">Written by AI, figures checked</span>}
          <span className="lbl" role="status">
            {ai.note ?? ai.unavailable}
          </span>
        </div>
      )}
    </>
  )
}

function BridgeCard({ page, fromId, toId, setFrom, setTo }: Omit<ViewProps, 'ctx' | 'calc'>) {
  const bridge: Bridge = page.bridge
  const bars = useMemo(() => waterfall(bridge), [bridge])
  const picker = (id: string, label: string, value: string, set: (v: string) => void, tip: string) => (
    <>
      <label htmlFor={id}>{label}</label>
      <select id={id} value={value} onChange={(e) => set(e.target.value)}>
        {page.options.map((o) => (
          <option key={o.id} value={o.id}>
            {o.name}
          </option>
        ))}
      </select>
      <Tip text={tip} />
    </>
  )
  return (
    <div className="card">
      <div className="crow bridgehead">
        <h3>
          EBITDA bridge <Tip text={TIPS.bridgeCard} />
        </h3>
        {picker('bridge-from', 'From', fromId, setFrom, TIPS.from)}
        {picker('bridge-to', 'To', toId, setTo, TIPS.to)}
        <div className="sp" />
        {bridge.monthsLabel && <span className="lbl viewlabel">{bridge.monthsLabel}</span>}
      </div>
      <Sentence bridge={bridge} fromId={fromId} toId={toId} />
      {bars.length > 0 && (
        <div className="bridgegrid">
          <div>
            <ul className="legend" aria-label="Bar colours">
              {(
                [
                  ['total', 'EBITDA total'],
                  ['up', 'Adds to EBITDA'],
                  ['down', 'Takes from EBITDA'],
                ] as const
              ).map(([kind, name]) => (
                <li key={kind} className="legenditem">
                  <span className={`swatch w-${kind}`} aria-hidden />
                  {name}
                </li>
              ))}
            </ul>
            <Suspense fallback={<div className="skel big" />}>
              <BridgeChart bars={bars} label={`EBITDA from ${bridge.fromName} to ${bridge.toName}. The table beside it has the same steps.`} />
            </Suspense>
          </div>
          <table className="t bridgetable" data-testid="bridge-table">
            <thead>
              <tr>
                <th className="st">Step</th>
                <th>
                  <Tip text={TIPS.rounding} left /> Euro
                </th>
              </tr>
            </thead>
            <tbody>
              <tr className="b">
                <td className="st">{bridge.fromName} EBITDA</td>
                <td>{formatEuroFull(bridge.fromValue!)}</td>
              </tr>
              {bridge.steps.map((s) => (
                <tr key={s.id}>
                  <td className="st">{s.label}</td>
                  <td className={s.amount > 0 ? 'up' : s.amount < 0 ? 'dn' : ''}>{signedEuro(s.amount)}</td>
                </tr>
              ))}
              <tr className="b">
                <td className="st">{bridge.toName} EBITDA</td>
                <td>{formatEuroFull(bridge.toValue!)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
