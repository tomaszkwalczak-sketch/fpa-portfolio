import { IconArrowRight, IconRefresh } from '@tabler/icons-react'
import { lazy, Suspense, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { Attention, Calc, Context, StoredSeries } from '../api/types'
import { useCalc, useContextData } from '../app/data'
import { useDraft } from '../app/draft'
import { acknowledged } from '../baseline/model'
import { formatPercent, formatSignedEuroShort, monthLabel, scenarioPhrase } from '../format'
import { publishedKpis, publishedSeries, recalculatedNote } from '../app/view'
import {
  chartLegend,
  chartNote,
  chartSeries,
  chips,
  fiscalStarts,
  homeLines,
  homeSubtitle,
  METRICS,
  nextStep,
  STEPS,
  tiles,
  type Metric,
} from '../home/model'
import { fyView, monthsNote, type FyChange, type FyInput, type FySeries } from '../home/fy'
import { DataGate } from '../shell/DataGate'
import { Fold } from '../shell/Fold'
import { useIsLandscape, useIsMobile } from '../shell/useIsMobile'
import { Legend, toggled } from '../shell/Legend'
import { pageById } from '../shell/pages'
import { Tip } from '../shell/Tip'
import { useGoTo } from '../shell/landing'

const TimeChart = lazy(() => import('../charts/TimeChart')) // ECharts is loaded when this page needs it

type Maybe = (number | null)[]
const sumAccounts = (pl: Record<string, Maybe>, codes: string[], months: number): Maybe =>
  Array.from({ length: months }, (_, m) => {
    let total = 0
    for (const c of codes) {
      const v = pl[c]?.[m]
      if (v === null || v === undefined) return null
      total += v
    }
    return total
  })

/** The numbers of the fiscal-year table: the months before the window, the 12 actual months, then the selected scenario's 12 forecast months. */
function fyInput(ctx: Context, calc: Calc, stored: StoredSeries | null): FyInput | null {
  const lead = ctx.fyLead
  if (!lead) return null
  const picked = calc.scenarios.find((s) => s.id === calc.selected) ?? calc.scenarios[0]
  const selected = stored ? { ...picked, series: stored } : picked // a published version: the figures stored when it was published
  const cogs = ctx.dims.accounts.filter((a) => a.function === 'COGS').map((a) => a.code)
  const nLead = lead.months.length
  const values: FySeries = {
    revenue: [...lead.series.revenue, ...ctx.actual.series.revenue, ...selected.series.revenue],
    cogs: [...sumAccounts(lead.pl, cogs, nLead), ...sumAccounts(ctx.actual.pl, cogs, 12), ...(stored ? stored.cogs : sumAccounts(calc.detail.pl, cogs, 12))],
    ebitda: [...lead.series.ebitda, ...ctx.actual.series.ebitda, ...selected.series.ebitda],
    arr: [...lead.series.arr, ...ctx.actual.series.arr, ...selected.series.arr],
    headcount: [...lead.headcount, ...ctx.actual.headcount, ...(stored ? stored.headcount : calc.detail.headcountTotal)],
    cash: [...lead.series.cash, ...ctx.actual.series.cash, ...selected.series.cash],
  }
  const none: Maybe = Array<number | null>(nLead).fill(null) // the Budget starts with the window: no value before it
  const b = ctx.budget
  const budget: FySeries = {
    revenue: [...none, ...b.series.revenue],
    cogs: [...none, ...sumAccounts(b.pl, cogs, 24)],
    ebitda: [...none, ...b.series.ebitda],
    arr: [...none, ...b.series.arr],
    headcount: [...none, ...b.headcount],
    cash: [...none, ...b.series.cash],
  }
  return { actualMonths: [...lead.months, ...ctx.histMonths], months: ctx.months, values, budget }
}

const shadeClass = (shade: 'A' | 'M' | 'F') => (shade === 'A' ? 'a' : shade === 'M' ? 'mx' : '')

/** A comparison as two cells: the amount (or points) and the per cent. A dash when the row has nothing to compare with. */
/** `compact` (a phone's full-year view): one cell, the percent change where there is one, else the change itself (a margin moves in points). */
function ChangeCells({ value, compact }: { value: FyChange | null; compact?: boolean }) {
  if (compact) return <td className="tot chg">{value ? value.sub || value.text : '–'}</td>
  return (
    <>
      <td className="tot chg">{value ? value.text : '–'}</td>
      <td className="tot chg pc">{value?.sub ?? ''}</td>
    </>
  )
}

function Skeleton() {
  return (
    <>
      <div className="kpis">
        {Array.from({ length: 6 }, (_, i) => (
          <div key={i} className="skel tile" />
        ))}
      </div>
      <div className="card">
        <div className="skel big" />
      </div>
    </>
  )
}

export default function Home() {
  return (
    <DataGate skeleton={<Skeleton />}>
      <HomeLoaded />
    </DataGate>
  )
}

function HomeLoaded() {
  const context = useContextData()
  const calc = useCalc()
  if (context.isError || calc.isError) {
    return (
      <div className="notice err" role="alert">
        The numbers could not be loaded. {(calc.error ?? context.error)?.message}
        <button type="button" className="btn sm" style={{ marginLeft: 12 }} onClick={() => void Promise.all([context.refetch(), calc.refetch()])}>
          Try again
        </button>
      </div>
    )
  }
  if (!context.data || !calc.data) return <Skeleton />
  return <HomeView ctx={context.data} calc={calc.data} stale={calc.isPlaceholderData} />
}

function HomeView({ ctx, calc, stale }: { ctx: Context; calc: Calc; stale: boolean }) {
  const { draft, viewing } = useDraft()
  const navigate = useNavigate()
  const [metric, setMetric] = useState<Metric>('revenue')
  const selected = calc.scenarios.find((s) => s.id === calc.selected) ?? calc.scenarios[0]
  const published = ctx.lastPublished
  const doneSteps = draft.ui.stepsDone.filter((id) => STEPS.some((s) => s.id === id))
  const next = nextStep(doneSteps)
  const first = monthLabel(calc.months[0])
  const last = monthLabel(calc.months[11])
  const lastActual = monthLabel(ctx.histMonths[11])

  const none = viewing?.target === 'official' ? 'this is the last official forecast' : undefined
  // a published version shows the figures stored when it was published (the ones Power BI reads), not today's recalculation of its inputs
  const asPublished = publishedKpis(viewing, selected.name)
  const headline = asPublished ?? selected.kpis
  const storedCurves = publishedSeries(viewing, selected.name)
  const curves = storedCurves ?? selected.series // the chart and the year table follow: the figures as published, month by month
  const tileList = useMemo(() => tiles(headline, ctx, calc.months, none), [headline, ctx, calc.months, none])
  const fy = useMemo(() => {
    const input = fyInput(ctx, calc, storedCurves)
    return input ? fyView(input) : null
  }, [ctx, calc, storedCurves])
  const legend = useMemo(() => chartLegend(ctx, selected.name), [ctx, selected.name])
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set())
  const series = useMemo(() => chartSeries(ctx, curves[metric], metric), [ctx, curves, metric])
  const lines = useMemo(() => homeLines(series, legend, hidden), [series, legend, hidden])
  const starts = useMemo(() => fiscalStarts(ctx), [ctx])
  const metricDef = METRICS.find((m) => m.id === metric)!
  const chipList = chips(ctx.actual.series[metric], curves[metric])

  return (
    <div className={stale ? 'fade' : undefined}>
      <div className="hrow progrow">
        <div className="prog">
          <div className="lbl">{doneSteps.length} of 7 steps done</div>
          <div className="bar" role="progressbar" aria-valuemin={0} aria-valuemax={7} aria-valuenow={doneSteps.length}>
            <i style={{ width: `${(doneSteps.length / 7) * 100}%` }} />
          </div>
        </div>
        {next && (
          <button type="button" className="btn p" onClick={() => navigate(pageById(next.id)!.path)}>
            Continue: {next.label} <IconArrowRight size={16} aria-hidden />
          </button>
        )}
      </div>

      <section className="sec" aria-labelledby="sec-next" data-testid="section-next">
        <div className="sechead">
          <div className="h1" id="sec-next">
            Next 12 months forecast · {first} – {last}
          </div>
          <div className="lbl" data-testid="next-subtitle">
            <Fold>
              {homeSubtitle(selected.name, published, none)}
              {viewing &&
                (asPublished
                  ? ` · the tiles, the chart and the fiscal-year table show the figures as published in ${viewing.name}`
                  : recalculatedNote(viewing))}
            </Fold>
          </div>
        </div>

        <div className="kpis">
          {tileList.map((t) => (
            <div key={t.id} className="kpi" data-testid={`tile-${t.id}`}>
              <div className="lbl">
                {t.label} {t.tip && <Tip text={t.tip} left={t.id === 'fcf' || t.id === 'cash'} />}
              </div>
              <div className={`kv ${t.id === 'fcf' && t.tone === 'dn' ? 'dn' : ''}`}>{t.value}</div>
              <div className={`lbl ${t.tone}`}>{t.sub}</div>
              {t.note && <div className="lbl kpinote">{t.note}</div>}
            </div>
          ))}
        </div>

        <div className="card">
          <div className="crow">
            <div className="seg" role="group" aria-label="Metric">
              {METRICS.map((m) => (
                <button key={m.id} type="button" className={metric === m.id ? 'on' : ''} aria-pressed={metric === m.id} onClick={() => setMetric(m.id)}>
                  {m.label}
                </button>
              ))}
            </div>
            <div className="sp" />
            <div className="chips" data-testid="chips">
              {chipList.map((c) => (
                <span key={c.months} className="chip">
                  +{c.months}M{' '}
                  <b className={c.change >= 0 ? 'up' : 'dn'}>
                    {formatSignedEuroShort(c.change)} · {c.percent >= 0 ? '+' : '−'}
                    {formatPercent(Math.abs(c.percent))}
                  </b>
                </span>
              ))}
              <Tip
                text={
                  metricDef.flow
                    ? `Change of the monthly value 1, 3, 6 and 12 months ahead, compared with the last actual month (${lastActual}).`
                    : `Change of the balance 1, 3, 6 and 12 months ahead, compared with ${lastActual}.`
                }
              />
            </div>
          </div>
          <Suspense fallback={<div className="skel big" />}>
            <Legend items={legend} hidden={hidden} onToggle={(id) => setHidden((h) => toggled(h, id))} />
            <TimeChart
              months={series.months}
              lines={lines}
              labelAt={series.labelAt}
              fiscalStarts={starts}
              label={`${metricDef.label}: 12 actual months and 12 forecast months. The table below the chart has the same numbers by quarter.`}
            />
          </Suspense>
          <div className="lbl chartnote">
            <Fold>{chartNote(ctx)}</Fold>
          </div>
        </div>
      </section>

      <section className="sec" aria-labelledby="sec-fy" data-testid="section-fy">
        <div className="sechead">
          <div className="h1" id="sec-fy">
            {fy ? (
              <>
                Fiscal year {fy.currentName} outlook · {fy.range} <small>{monthsNote(fy.counts)}</small>
              </>
            ) : (
              'Fiscal year outlook'
            )}
            <Tip text={FY_TIP} />
          </div>
          {fy && (
            <div className="lbl" data-testid="fy-subtitle">
              <Fold>
                {scenarioPhrase(selected.name)} · {fy.title} · revenue and EBITDA are totals for the year; ARR, headcount and cash are balances at{' '}
                {fy.ends.current}
              </Fold>
            </div>
          )}
        </div>
        <div className="card">
          {fy ? (
            <FyTable fy={fy} />
          ) : (
            <p className="lbl" style={{ margin: 0 }}>
              The fiscal-year table needs the actual months of the previous fiscal year, and the database does not hold all of them.
            </p>
          )}
        </div>
      </section>

      <Attentions items={calc.attention} />

      <div className="foot">
        <IconRefresh size={14} aria-hidden />
        Power BI refreshes at {listTimes(ctx.refreshTimes)} CET. Published versions appear after the next refresh.
      </div>
    </div>
  )
}

const FY_TIP =
  'Fiscal years run October to September (Q1 = October to December). Whole quarters and whole years only. The quarter that holds the last actual month is one quarter with actual and forecast months. Revenue and EBITDA add up the months; ARR, headcount and cash are the value at the end of the period; margins are worked out from the totals. The outlook is the selected scenario.'

function FyTable({ fy }: { fy: NonNullable<ReturnType<typeof fyView>> }) {
  // a phone shows the full-year columns first (last year, this year's outlook, the changes); the quarters are one tap away
  const mobile = useIsMobile()
  const landscape = useIsLandscape() // held sideways, the quarters fit as well
  const [byQuarter, setByQuarter] = useState(false)
  const quarters = !mobile || byQuarter || landscape
  const balance = (id: string) => {
    const r = fy.rows.find((x) => x.id === id)!
    return r.format(r.current)
  }
  return (
    <>
      {mobile && !landscape && (
        <div className="seg wide" role="group" aria-label="Columns">
          <button type="button" className={byQuarter ? '' : 'on'} aria-pressed={!byQuarter} onClick={() => setByQuarter(false)}>
            Full year
          </button>
          <button type="button" className={byQuarter ? 'on' : ''} aria-pressed={byQuarter} onClick={() => setByQuarter(true)}>
            By quarter
          </button>
        </div>
      )}
      <div className="tw">
        <table className="t qt">
          <thead>
            <tr>
              <th className="st" />
              {quarters && fy.spans.actual > 0 && (
                <th colSpan={fy.spans.actual} className="ctr a">
                  Actual quarters
                </th>
              )}
              {quarters && fy.spans.mixed > 0 && (
                <th colSpan={fy.spans.mixed} className="ctr mx">
                  <span className="wrap">Current quarter</span>
                </th>
              )}
              {quarters && fy.spans.forecast > 0 && (
                <th colSpan={fy.spans.forecast} className="ctr">
                  Forecast quarters
                </th>
              )}
              <th colSpan={quarters ? 6 : 4} className="ctr tot">
                Full year
              </th>
            </tr>
            <tr>
              <th className="st" />
              {(quarters ? fy.columns : []).map((c) => (
                <th key={c.group.name} className={shadeClass(c.shade)}>
                  {c.group.name}
                  {c.group.note && (
                    <span className="sub">
                      {c.group.note}
                      {c.tip && <Tip text={c.tip} />}
                    </span>
                  )}
                </th>
              ))}
              <th className="tot">
                <Tip text={fy.tips.prior} /> <span className="wrap">{fy.priorName} total</span>
              </th>
              <th className="tot">
                <Tip text={fy.tips.current} /> <span className="wrap">{fy.currentName} outlook</span>
              </th>
              <th colSpan={quarters ? 2 : 1} className="tot">
                <Tip text={fy.tips.vsPrior} /> {quarters ? `${fy.currentName} vs ${fy.priorName}` : `vs ${fy.priorName}`}
              </th>
              <th colSpan={quarters ? 2 : 1} className="tot">
                <Tip text={fy.tips.vsBudget} /> {quarters ? `${fy.currentName} vs Budget` : 'vs Budget'}
              </th>
            </tr>
          </thead>
          <tbody>
            {fy.rows.map((r) => (
              <tr key={r.id}>
                <td className="st">{r.label}</td>
                {quarters &&
                  r.values.map((v, i) => (
                    <td key={fy.columns[i].group.name} className={shadeClass(fy.columns[i].shade)}>
                      {r.format(v)}
                    </td>
                  ))}
                <td className="tot">{r.format(r.prior)}</td>
                <td className="tot b">{r.format(r.current)}</td>
                <ChangeCells value={r.vsPrior} compact={!quarters} />
                <ChangeCells value={r.vsBudget} compact={!quarters} />
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="lbl" style={{ marginTop: 10 }} data-testid="fy-end">
        End of {fy.currentName} ({fy.ends.current}): ARR {balance('arr')} · Headcount {balance('hc')} · Cash {balance('cash')}
      </div>
      <div className="lbl">
        <Fold>
          ARR, headcount and cash are balances at the end of each period: {fy.ends.prior} for {fy.priorName}, {fy.ends.current} for {fy.currentName}.
        </Fold>
      </div>
    </>
  )
}

/** 08:00, 10:00 and 23:00 */
function listTimes(times: string[]): string {
  if (times.length < 2) return times.join('')
  return `${times.slice(0, -1).join(', ')} and ${times[times.length - 1]}`
}

const DOT = { red: 'var(--d-neg)', amber: 'var(--d-amb)', info: 'var(--d-info)' } as const

function Attentions({ items }: { items: Attention[] }) {
  const { draft, change } = useDraft()
  const [open, setOpen] = useState<string | null>(null)
  const [comment, setComment] = useState('')
  const [missing, setMissing] = useState(false)
  const [showDone, setShowDone] = useState(false)
  // a comment written on the Publish page for a covenant breach does not hide the red note here
  const done = acknowledged(
    draft.acknowledgements.filter((a) => !a.noteId.startsWith('cov-')),
    items,
  )
  const visible = items.filter((i) => !done.some((a) => a.noteId === i.id))
  const undo = (noteId: string) => change((d) => ({ acknowledgements: d.acknowledgements.filter((a) => a.noteId !== noteId) }))

  const goTo = useGoTo()
  const go = (target: Attention['target'], id: string) => goTo(target, id)

  const save = (item: Attention) => {
    const text = comment.trim()
    if (!text) {
      setMissing(true)
      return
    }
    change((d) => ({
      acknowledgements: [...d.acknowledgements.filter((a) => a.noteId !== item.id), { noteId: item.id, text: item.text, comment: text }],
    }))
    setOpen(null)
    setComment('')
    setMissing(false)
  }

  return (
    <section className="sec" aria-labelledby="sec-attn" data-testid="section-attention">
      <div className="sechead">
        <div className="h1" id="sec-attn">
          Needs attention
          <Tip text="Recalculated after every change. Click an item to go where you fix it. Amber items can be acknowledged with a comment; they then appear in the Publish checks." />
        </div>
        <div className="lbl">
          {visible.length === 0 ? 'Nothing to fix right now' : `${visible.length} ${visible.length === 1 ? 'item' : 'items'} · click one to go where you fix it`}
        </div>
      </div>
      <div className="card">
        {visible.length === 0 && <div className="lbl">Nothing needs attention.</div>}
        {visible.map((item) => (
          <div key={item.id}>
            <div className="nrow" role="link" tabIndex={0} onClick={() => go(item.target, item.id)} onKeyDown={(e) => e.key === 'Enter' && go(item.target, item.id)}>
              <span className="dot" style={{ background: DOT[item.severity] }} aria-label={item.severity} />
              <span style={{ flex: 1 }}>{item.text}</span>
              {item.severity === 'amber' && (
                <button
                  type="button"
                  className="btn sm"
                  onClick={(e) => {
                    e.stopPropagation()
                    setOpen(open === item.id ? null : item.id)
                    setComment('')
                    setMissing(false)
                  }}
                >
                  Acknowledge
                </button>
              )}
              <IconArrowRight size={16} className="mut" aria-hidden />
            </div>
            {open === item.id && (
              <div className="inrow" style={{ padding: '4px 4px 10px' }}>
                <input
                  className={`input${missing ? ' err' : ''}`}
                  style={{ flex: 1 }}
                  autoFocus
                  aria-label="Why is this acceptable?"
                  placeholder="Why is this acceptable? It is shown in the Publish checks."
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && save(item)}
                />
                <button type="button" className="btn sm p" onClick={() => save(item)}>
                  Save
                </button>
              </div>
            )}
          </div>
        ))}
        {done.length > 0 && (
          <div className="foot">
            <button type="button" className="clk" aria-expanded={showDone} onClick={() => setShowDone(!showDone)}>
              {done.length} acknowledged · {showDone ? 'hide' : 'show'}
            </button>
          </div>
        )}
        {showDone &&
          done.map((a) => (
            <div key={a.noteId} className="ackrow">
              <span style={{ flex: 1 }}>
                <span>{a.text}</span> {a.gone && <span className="tag">no longer applies</span>}
                {a.was && <span className="lbl block">Acknowledged when it said: {a.was}</span>}
                <span className="lbl block">Comment: {a.comment}</span>
              </span>
              <button type="button" className="btn sm" onClick={() => undo(a.noteId)}>
                Undo
              </button>
            </div>
          ))}
      </div>
    </section>
  )
}
