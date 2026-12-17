import { IconArrowRight, IconDownload } from '@tabler/icons-react'
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { download } from '../api/client'
import type { Calc, Cash, Context } from '../api/types'
import { useCalc, useCash, useContextData } from '../app/data'
import { useDraft } from '../app/draft'
import { exportFileName, publishedKpis, recalculatedNote, viewParams } from '../app/view'
import { useToast } from '../app/toast'
import { cashLegend, cashLines, cashTiles, cashWaterfall } from '../cash/model'
import { quarterTip, ROW_TIPS, TIPS } from '../cash/tips'
import { isQuarterEnd } from '../fiscal'
import { formatEuroFull, formatEuroShort, formatThousands, monthLabel, scenarioPhrase } from '../format'
import { fiscalStarts } from '../home/model'
import { scenarioChartNote, signedEuro } from '../scenarios/model'
import { DataGate } from '../shell/DataGate'
import { Fold } from '../shell/Fold'
import { Legend, toggled } from '../shell/Legend'
import { LandingBar, useLanding } from '../shell/landing'
import { Tip } from '../shell/Tip'

const TimeChart = lazy(() => import('../charts/TimeChart'))
const BridgeChart = lazy(() => import('../charts/BridgeChart'))

export default function CashPage() {
  return (
    <DataGate skeleton={<div className="skel big" />}>
      <Loaded />
    </DataGate>
  )
}

function Loaded() {
  const context = useContextData()
  const calc = useCalc()
  const page = useCash()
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
      <View ctx={context.data} calc={calc.data} page={page.data} />
    </div>
  )
}

function View({ ctx, calc, page }: { ctx: Context; calc: Calc; page: Cash }) {
  return (
    <>
      <Header calc={calc} page={page} />
      <div className="kpis">
        {cashTiles(page).map((t, i) => (
          <div key={t.id} className="kpi" data-testid={`cash-${t.id}`}>
            <div className="lbl">
              {t.label} <Tip text={t.tip} left={i > 2} />
            </div>
            <div className={`kv ${t.tone === 'dn' && (t.id === 'lowest' || t.id === 'headroom') ? 'dn' : ''}`}>{t.value}</div>
            <div className={`lbl ${t.tone}`}>{t.sub}</div>
          </div>
        ))}
      </div>
      <Assumptions page={page} />
      <ChartCard ctx={ctx} calc={calc} page={page} />
      <WaterfallCard page={page} />
      <TableCard page={page} />
      {/* a new key when the page's scenario changes: the card's own choice starts from it again */}
      <Covenants key={page.scenario} page={page} />
    </>
  )
}

function Header({ calc, page }: { calc: Calc; page: Cash }) {
  const { draft, change, flush, viewing } = useDraft()
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const selected = draft.ui.selected
  const asPublished = publishedKpis(viewing, page.scenarioName)

  const onDownload = async () => {
    setBusy(true)
    try {
      await flush() // the server builds the file from the saved draft
      const params = new URLSearchParams({ scenario: selected, compare: 'budget', view: 'fn', ...viewParams(viewing) })
      await download(`/export/pl.xlsx?${params}`, exportFileName('xlsx', viewing))
      toast.say('Excel workbook downloaded')
    } catch (e) {
      toast.fail(e)
    } finally {
      setBusy(false)
    }
  }

  const n = page.adjustmentCount
  return (
    <div className="hrow plhead">
      <div className="titlefold">
        <div className="h1">
          Cash and covenants <Tip text={TIPS.page} />
        </div>
        <Fold>
          <div className="lbl">
            Step 5 of 7 · {scenarioPhrase(page.scenarioName)}
            {n > 0 && ` · includes your ${n} ${n === 1 ? 'adjustment' : 'adjustments'}`}
            {viewing && asPublished
              ? ` · recalculated with today's engine. As published in ${viewing.name}: cash ${formatEuroShort(asPublished.cashEnd)} at the end, lowest ${formatEuroShort(asPublished.lowestCash)} in ${monthLabel(calc.months[asPublished.lowestCashMonth])}`
              : recalculatedNote(viewing)}
          </div>
        </Fold>
      </div>
      <div className="sp" />
      <div className="seg" role="group" aria-label="Scenario">
        {calc.scenarios.map((s) => (
          <button key={s.id} type="button" className={s.id === selected ? 'on' : ''} aria-pressed={s.id === selected} onClick={() => change((d) => ({ ui: { ...d.ui, selected: s.id } }))}>
            {s.name}
          </button>
        ))}
      </div>
      <Tip text={TIPS.scenario} />
      <span className="withtip">
        <button type="button" className="btn" disabled={busy} onClick={() => void onDownload()}>
          <IconDownload size={16} aria-hidden /> Download Excel
        </button>
        <Tip text={TIPS.download} left />
      </span>
    </div>
  )
}

function Assumptions({ page }: { page: Cash }) {
  const navigate = useNavigate()
  return (
    <div className="card">
      <div className="crow assumptions" data-testid="assumptions">
        <span className="lbl">
          From the data <Tip text={TIPS.assumptions} />
        </span>
        {page.tags.map((t) => (
          <span key={t.id} className="tag" data-testid={`tag-${t.id}`}>
            {t.text} <Tip text={t.tip} />
          </span>
        ))}
        <span className="sp" />
        <span className="withtip">
          <button type="button" className="btn sm" onClick={() => navigate('/drivers?tab=capex')}>
            Edit capex <IconArrowRight size={14} aria-hidden />
          </button>
          <Tip text={TIPS.editCapex} left />
        </span>
      </div>
    </div>
  )
}

function ChartCard({ ctx, calc, page }: { ctx: Context; calc: Calc; page: Cash }) {
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set())
  const legend = useMemo(() => cashLegend(ctx, calc, page.minLiquidity), [ctx, calc, page.minLiquidity])
  const lines = useMemo(() => cashLines(ctx, calc, page.minLiquidity, hidden), [ctx, calc, page.minLiquidity, hidden])
  const months = useMemo(() => [...ctx.histMonths, ...ctx.months], [ctx])
  const labelAt = useMemo(() => months.flatMap((m, i) => (isQuarterEnd(m) ? [i] : [])), [months])
  const starts = useMemo(() => fiscalStarts(ctx), [ctx])
  const names = useMemo(() => months.map(monthLabel), [months])
  return (
    <div className="card">
      <h3>
        Cash balance, end of month <Tip text={TIPS.chart} />
      </h3>
      <Legend items={legend} hidden={hidden} onToggle={(id) => setHidden((h) => toggled(h, id))} />
      <Suspense fallback={<div className="skel big" />}>
        <TimeChart
          months={names}
          lines={lines}
          labelAt={labelAt}
          fiscalStarts={starts}
          label="Month-end cash: 12 actual months, then every scenario, the last official forecast, the Budget and the minimum liquidity. The monthly table below has the selected scenario's figures."
        />
      </Suspense>
      <div className="lbl chartnote">
        <Fold>{scenarioChartNote(ctx, calc, 'cash')}</Fold>
      </div>
    </div>
  )
}

function WaterfallCard({ page }: { page: Cash }) {
  const bars = useMemo(() => cashWaterfall(page), [page])
  const w = page.waterfall
  const period = `${monthLabel(page.months[0])} – ${monthLabel(page.months[page.months.length - 1])}`
  return (
    <div className="card">
      <div className="crow">
        <h3>
          Where the cash comes from and goes <Tip text={TIPS.waterfall} />
        </h3>
        <div className="sp" />
        <span className="lbl">{period}</span>
      </div>
      <div className="bridgegrid cashgrid">
        <div>
          <ul className="legend" aria-label="Bar colours">
            {(
              [
                ['total', 'Cash balance'],
                ['up', 'Money in'],
                ['down', 'Money out'],
              ] as const
            ).map(([kind, name]) => (
              <li key={kind} className="legenditem">
                <span className={`swatch w-${kind}`} aria-hidden />
                {name}
              </li>
            ))}
          </ul>
          <Suspense fallback={<div className="skel big" />}>
            <BridgeChart bars={bars} label={`Cash from today to ${monthLabel(page.months[page.months.length - 1])}. The table beside it has the same steps.`} />
          </Suspense>
        </div>
        <table className="t bridgetable" data-testid="waterfall-table">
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
              <td className="st">Opening cash</td>
              <td>{formatEuroFull(w.fromValue)}</td>
            </tr>
            {w.steps.map((s) => (
              <tr key={s.id}>
                <td className="st">{s.label}</td>
                <td className={s.amount > 0 ? 'up' : s.amount < 0 ? 'dn' : ''}>{signedEuro(s.amount)}</td>
              </tr>
            ))}
            <tr className="b">
              <td className="st">Closing cash</td>
              <td>{formatEuroFull(w.toValue)}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  )
}

function TableCard({ page }: { page: Cash }) {
  return (
    <div className="card">
      <div className="crow">
        <h3>
          Monthly cash flow <Tip text={TIPS.table} />
        </h3>
        <div className="sp" />
        <span className="lbl">{page.scenarioName} · € thousands</span>
      </div>
      <div className="tw">
        <table className="t cashflow" data-testid="cashflow">
          <thead>
            <tr>
              <th className="st" />
              {page.months.map((m) => (
                <th key={m}>{monthLabel(m)}</th>
              ))}
              <th className="total">
                <Tip text={TIPS.total} left /> 12 months
              </th>
            </tr>
          </thead>
          <tbody>
            {page.rows.map((r, i) => (
              <tr key={`${r.id}-${i}`} className={r.kind === 'head' ? 'sep' : r.bold ? 'b' : undefined}>
                <td className={`st l${r.level}`}>
                  {r.label} {ROW_TIPS[r.id] && <Tip text={ROW_TIPS[r.id]} up={i > 8} />}
                </td>
                {r.values.map((v, m) => (
                  <td key={page.months[m]}>{r.kind === 'head' ? '' : v === null ? '–' : formatThousands(v)}</td>
                ))}
                <td className="total">{r.total === null ? '' : formatThousands(r.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function Covenants({ page }: { page: Cash }) {
  // a way of looking, not part of the draft: it is not saved
  // arriving from Needs attention about a breach in another scenario: the card shows that one; the scenario of the page stays as it is
  const landing = useLanding()
  const [viewId, setView] = useState((landing.id && landing.param('view')) || page.scenario)
  const view = page.covenants.find((v) => v.id === viewId) ?? page.covenants[0]
  // this card is the place, and the quarters that breach are marked
  const here = landing.id !== null && landing.id.startsWith('cov-')
  const card = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (here) card.current?.scrollIntoView({ block: 'center' })
  }, [here])
  const status = view.rows.find((r) => r.id === 'status')
  const breaches = here && status ? status.cells.map((c, i) => (c.ok === false ? i : -1)).filter((i) => i >= 0) : []
  return (
    <div className={`card${here ? ' landed' : ''}`} ref={card} data-testid="covenants-card">
      {here && (
        <LandingBar landing={landing}>
          {breaches.length > 0 && ` · breach in ${breaches.map((i) => page.quarters[i]).join(', ')}`}
          {view.id !== page.scenario && (
            <span className="lbl block" data-testid="landing-covenant-scenario">
              Shown here for the {view.name} scenario only; the scenario shown on every page is still {page.scenarioName}.
            </span>
          )}
        </LandingBar>
      )}
      <div className="crow">
        <h3>
          Covenants by quarter <Tip text={TIPS.covenants} />
        </h3>
        <div className="sp" />
        <div className="seg" role="group" aria-label="Covenants of">
          {page.covenants.map((v) => (
            <button key={v.id} type="button" className={v.id === view.id ? 'on' : ''} aria-pressed={v.id === view.id} onClick={() => setView(v.id)}>
              {v.name}
            </button>
          ))}
        </div>
        <Tip text={TIPS.view} left />
      </div>
      <div className="tw">
        <table className="t cov" data-testid="covenants">
          <thead>
            <tr>
              <th className="st">{view.name}</th>
              {page.quarters.map((q, i) => (
                <th key={q} className={breaches.includes(i) ? 'landed' : undefined}>
                  <Tip text={quarterTip(q)} left /> {q}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {view.rows.map((r) => (
              <tr key={r.id} data-testid={`covenant-${r.id}`}>
                <td className="st">
                  {r.label} <Tip text={ROW_TIPS[r.id]} up />
                </td>
                {r.cells.map((c, i) => (
                  <td key={page.quarters[i]} className={breaches.includes(i) ? 'landed' : undefined}>
                    {r.id === 'status' ? (
                      <span className={`tag ${c.ok ? 't-pos' : 't-neg'}`}>{c.text}</span>
                    ) : (
                      <>
                        <b>{c.text}</b>
                        {c.ok !== null && <span className={`tag ${c.ok ? 't-pos' : 't-neg'}`}>{c.ok ? 'Pass' : 'Breach'}</span>}
                        {c.note && <span className="sub">{c.note}</span>}
                      </>
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
