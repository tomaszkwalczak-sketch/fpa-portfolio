import { IconChevronDown, IconChevronRight, IconDownload, IconMinus, IconPlus } from '@tabler/icons-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { accountLabel, changeText, monthsText } from '../adjust/model'
import { download } from '../api/client'
import type { Pl, PlRow } from '../api/types'
import { requestOf, useCalc, useContextData, usePl } from '../app/data'
import { useDraft } from '../app/draft'
import { fiscalYearName } from '../fiscal'
import { exportFileName, publishedKpis, recalculatedNote, viewParams } from '../app/view'
import { useToast } from '../app/toast'
import { formatEuroFull, formatPercent, formatPoints, formatSignedPercent, formatThousands, monthLabel, scenarioPhrase } from '../format'
import {
  cellEffects,
  cellKey,
  cellValue,
  columns,
  DEFAULT_OPEN,
  exportState,
  hasChildren,
  heads,
  indexRows,
  isDetailCell,
  toggle,
  totalPositions,
  variance,
  visibleRows,
  type Column,
  type RowIndex,
} from '../pl/model'
import { Commentary } from '../pl/Commentary'
import { DataGate } from '../shell/DataGate'
import { Fold } from '../shell/Fold'
import { useIsLandscape, useIsMobile } from '../shell/useIsMobile'
import { LandingBar, useLanding } from '../shell/landing'
import { Tip } from '../shell/Tip'

type View = 'fn' | 'type'

function Skeleton() {
  return (
    <div className="card">
      {Array.from({ length: 10 }, (_, i) => (
        <div key={i} className="skel" />
      ))}
    </div>
  )
}

export default function PLPage() {
  return (
    <DataGate skeleton={<Skeleton />}>
      <PLLoaded />
    </DataGate>
  )
}

function PLLoaded() {
  const { draft, flush, viewing } = useDraft()
  const context = useContextData()
  const calc = useCalc()
  const toast = useToast()
  const landing = useLanding()
  const [view, setView] = useState<View>('fn')
  // the Budget is a fiscal year (its months stop in September), so it shows that year; a visitor who comes from a flagged forecast month
  // lands on the next 12 months, because that month may lie after the fiscal year
  const [compare, setCompare] = useState(() => (landing.id === 'anomaly' ? 'none' : 'budget'))
  const [fold, setFold] = useState<ReadonlySet<string>>(new Set())
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set(DEFAULT_OPEN.fn))
  const [exporting, setExporting] = useState(false)

  const selected = draft.ui.selected
  const scenarios = calc.data?.scenarios ?? []
  const published = context.data?.lastPublished ?? null
  // a published version shown with its stored figures is compared with figures that are stored too: the Budget, the last official forecast
  // or nothing; another scenario would be a recalculation next to a stored number
  const scenarioName = scenarios.find((s) => s.id === selected)?.name ?? ''
  const storedView = publishedKpis(viewing, scenarioName) !== null
  const scenarioCompare = !['budget', 'published', 'none'].includes(compare)
  // the scenario on screen cannot be compared with itself, nor can "last official" be chosen when there is none
  const effective = compare === selected || (compare === 'published' && !published) || (storedView && scenarioCompare) ? 'budget' : compare
  const pl = usePl(view, effective)

  if (pl.isError) {
    return (
      <div className="notice err" role="alert">
        The P&amp;L could not be loaded. {pl.error.message}
        <button type="button" className="btn sm" style={{ marginLeft: 12 }} onClick={() => void pl.refetch()}>
          Try again
        </button>
      </div>
    )
  }

  const onView = (next: View) => {
    setView(next)
    setOpen(new Set(DEFAULT_OPEN[next]))
  }

  const onExport = async (kind: 'xlsx' | 'csv') => {
    setExporting(true)
    try {
      await flush() // the server builds the file from the saved draft, or from the version on screen
      const params = new URLSearchParams({ scenario: selected, compare: effective, view, ...viewParams(viewing) })
      if (kind === 'xlsx') {
        const state = exportState(fold, open)
        params.set('fold', state.fold)
        params.set('open', state.open)
      }
      await download(`/export/pl.${kind}?${params.toString()}`, exportFileName(kind, viewing))
      toast.say(kind === 'xlsx' ? 'Excel workbook downloaded' : 'CSV downloaded')
    } catch (e) {
      toast.fail(e)
    } finally {
      setExporting(false)
    }
  }

  return (
    <div>
      <div className="hrow plhead">
        <div className="titlefold">
          <div className="h1">
            P&amp;L review{' '}
            <Tip text="Two views, never mixed. Compared with the Budget, the table is one fiscal year (October to September): the actual months so far, then the forecast months to September, then the year's outlook against the Budget of that year. Compared with anything else (or nothing), the table is the last 12 months of actuals and the next 12 months of forecast. The line under the title says which one you are looking at. Fiscal quarters: Q1 = October to December; the quarter that holds the last actual month has actual and forecast months (for example FY27 Q1 (2A + 1F)). Click − or + above a quarter or a side to fold its columns, like grouping in Excel. Click a row arrow to drill down. Click a forecast number to see what it is made of." />
          </div>
          <Fold>
            <div className="lbl">{scenarioPhrase(pl.data?.scenarioName ?? scenarios.find((s) => s.id === selected)?.name ?? '')}</div>
            {pl.data && (
              <div className="lbl" data-testid="pl-period">
                {pl.data.periodLine}
              </div>
            )}
            {pl.data && viewing && (
              <div className="lbl" data-testid="pl-source">
                {pl.data.storedName ? `Figures as published in ${pl.data.storedName}` : recalculatedNote(viewing).replace(/^ · /, '')}
              </div>
            )}
          </Fold>
        </div>
        <div className="sp" />
        <span className="lbl">Costs by</span>
        <div className="seg" role="group" aria-label="Costs by">
          <button type="button" className={view === 'fn' ? 'on' : ''} aria-pressed={view === 'fn'} onClick={() => onView('fn')}>
            Function
          </button>
          <button type="button" className={view === 'type' ? 'on' : ''} aria-pressed={view === 'type'} onClick={() => onView('type')}>
            Cost type
          </button>
        </div>
        <label className="lbl" htmlFor="compare">
          Compare with
        </label>
        <select id="compare" value={effective} onChange={(e) => setCompare(e.target.value)}>
          <option value="budget">
            {context.data?.budget.name ?? 'Budget'}
            {pl.data?.months[0] ? ` ${fiscalYearName(pl.data.months[0])}` : ''}
          </option>
          {published && <option value="published">{published.name} · last official</option>}
          {scenarios
            .filter((s) => s.id !== selected && !storedView)
            .map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          <option value="none">Nothing</option>
        </select>
        <ExportMenu busy={exporting} onPick={(kind) => void onExport(kind)} />
      </div>

      {pl.data?.notice && (
        <div className="notice" role="status" data-testid="pl-notice">
          {pl.data.notice}
        </div>
      )}
      {!pl.data ? (
        <Skeleton />
      ) : (
        <>
          <PlTable pl={pl.data} fold={fold} open={open} setFold={setFold} setOpen={setOpen} stale={pl.isPlaceholderData} />
          {/* the Function or Cost type view does not change the text, so it is not part of what the text belongs to */}
          <Commentary text={pl.data.commentary ?? null} compare={effective} request={{ ...requestOf(draft), view: 'fn', compare: effective }} stale={pl.isPlaceholderData} />
        </>
      )}
    </div>
  )
}

function ExportMenu({ busy, onPick }: { busy: boolean; onPick: (kind: 'xlsx' | 'csv') => void }) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const away = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false)
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', away)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', away)
      document.removeEventListener('keydown', esc)
    }
  }, [open])
  return (
    <div className="pillw" ref={box}>
      <button type="button" className="btn" aria-expanded={open} aria-haspopup="menu" disabled={busy} onClick={() => setOpen(!open)}>
        <IconDownload size={16} aria-hidden />
        {busy ? 'Preparing…' : 'Export'}
      </button>
      {open && (
        <div className="pop right" role="menu">
          <button
            type="button"
            role="menuitem"
            className="pi"
            onClick={() => {
              setOpen(false)
              onPick('xlsx')
            }}
          >
            Excel workbook, with the same groups
          </button>
          <button
            type="button"
            role="menuitem"
            className="pi"
            onClick={() => {
              setOpen(false)
              onPick('csv')
            }}
          >
            CSV, flat
          </button>
        </div>
      )}
    </div>
  )
}

const shadeClass = (shade: 'A' | 'F' | 'M') => (shade === 'A' ? ' a' : shade === 'M' ? ' mx' : '')
const isForecastMonth = (c: Column, nActual: number) => !c.folded && c.positions[0] >= nActual
const isRatio = (row: PlRow) => row.kind === 'ratio'
const format = (row: PlRow, value: number) => (isRatio(row) ? formatPercent(value) : formatThousands(value))

interface TableProps {
  pl: Pl
  fold: ReadonlySet<string>
  open: ReadonlySet<string>
  setFold: (f: ReadonlySet<string>) => void
  setOpen: (o: ReadonlySet<string>) => void
  stale: boolean
}

function PlTable({ pl, fold, open, setFold, setOpen, stale }: TableProps) {
  const [params, setParams] = useSearchParams()
  const by: RowIndex = useMemo(() => indexRows(pl.rows), [pl.rows])
  const rows = useMemo(() => visibleRows(pl.rows, open), [pl.rows, open])
  const cols = useMemo(() => columns(fold, pl.actualMonths, pl.months), [fold, pl.actualMonths, pl.months])
  const head = useMemo(() => heads(fold, pl.actualMonths, pl.months), [fold, pl.actualMonths, pl.months])
  const anomalies = new Set(pl.anomalyMonths)
  const selected = params.get('cell')
  const landing = useLanding()
  const nA = pl.actualMonths.length // 12 in the next-12-months view, the actual months of the fiscal year in the other
  const fy = pl.mode === 'fy'
  const flagged = landing.id === 'anomaly' ? [...pl.anomalyMonths].sort((a, b) => a - b) : []
  const box = useRef<HTMLDivElement>(null)
  const covered = pl.compareMonths
  const total = totalPositions(pl.mode, nA, pl.months.length)
  const partial = !fy && pl.compareName !== null && covered.length < pl.months.length
  const compareHead = pl.compareName ? (fy ? pl.compareName : `vs ${pl.compareName}${partial ? ` (${covered.length} of 12 months)` : ''}`) : null
  const compareCols = fy ? 3 : 2 // the fiscal year shows the Budget's own figure, then the variance and its percent
  // a phone opens on the summary (the year's total, the comparison, the variance); the months are one tap away
  const mobile = useIsMobile()
  const landscape = useIsLandscape() // a phone held sideways has room for the months
  const [monthsOn, setMonthsOn] = useState(selected !== null || flagged.length > 0)
  const showMonths = !mobile || monthsOn || landscape
  const arrivedForMonths = flagged.length > 0
  useEffect(() => {
    if (arrivedForMonths) setMonthsOn(true) // coming from "Needs attention": the flagged months are columns
  }, [arrivedForMonths])

  const pick = (key: string | null) => {
    const next = new URLSearchParams(params)
    if (key) next.set('cell', key)
    else next.delete('cell')
    setParams(next, { replace: true })
  }

  /** Scrolls the table sideways so that forecast month `m` shows with the month before it, next to the fixed label column. */
  const showMonth = (m: number) => {
    const table = box.current
    const column = table?.querySelector<HTMLElement>(`th[data-pos="${nA + m}"]`)
    if (!table || !column) return
    const before = table.querySelector<HTMLElement>(`th[data-pos="${nA + m - 1}"]`) ?? column
    const fixed = table.querySelector<HTMLElement>('th.st')?.offsetWidth ?? 0
    const left = before.getBoundingClientRect().left - table.getBoundingClientRect().left + table.scrollLeft
    table.scrollLeft = Math.max(0, left - fixed)
    table.scrollIntoView({ block: 'nearest' })
  }

  // arriving from Needs attention: every quarter is unfolded so the flagged months are columns, then the first one is brought into view
  const first = flagged[0]
  useEffect(() => {
    if (first === undefined) return
    setFold(new Set())
    const frame = window.requestAnimationFrame(() => showMonth(first))
    return () => window.cancelAnimationFrame(frame)
    // once per landing, not on every change of the table
  }, [landing.id, first === undefined])

  const revenue = pl.rows.find((r) => r.id === 'rev')
  const goTo = (m: number) => {
    if (revenue) pick(cellKey(revenue, m))
    showMonth(m)
  }

  return (
    <>
      {landing.id === 'anomaly' && (
        <LandingBar
          landing={landing}
          text={
            flagged.length === 0
              ? 'No forecast month is outside the statistical range any more.'
              : `${flagged.length} forecast ${flagged.length === 1 ? 'month is' : 'months are'} outside the statistical range:`
          }
        >
          {flagged.map((m, i) => (
            <span key={m}>
              {i > 0 && ' · '}
              <button type="button" className="clk" aria-label={`Show ${monthLabel(pl.months[m])}`} onClick={() => goTo(m)}>
                {monthLabel(pl.months[m])}
              </button>
            </span>
          ))}
        </LandingBar>
      )}
      <div className={`card${stale ? ' fade' : ''}`}>
        {mobile && !landscape && (
          <div className="seg wide" role="group" aria-label="Columns">
            <button type="button" className={showMonths ? '' : 'on'} aria-pressed={!showMonths} onClick={() => setMonthsOn(false)}>
              Summary
            </button>
            <button type="button" className={showMonths ? 'on' : ''} aria-pressed={showMonths} onClick={() => setMonthsOn(true)}>
              Months
            </button>
          </div>
        )}
        <div className="tw" ref={box}>
          <table className="t" data-testid="pl-table">
            <thead>
              {showMonths && <tr>
                <th className="st" />
                {head.years.map((g) => (
                  <th key={g.key} colSpan={g.span} className={`ctr${shadeClass(g.shade)}`}>
                    <button type="button" className="grp" aria-label={`${g.folded ? 'Unfold' : 'Fold'} ${g.label}`} onClick={() => setFold(toggle(fold, g.key))}>
                      {g.folded ? <IconPlus size={13} aria-hidden /> : <IconMinus size={13} aria-hidden />} {g.label}
                    </button>
                  </th>
                ))}
                <th className="tot" />
                {compareHead && <th className="tot" colSpan={compareCols} />}
              </tr>}
              {showMonths && <tr>
                <th className="st" />
                {head.blocks.map((g) =>
                  g.label === '' ? (
                    <th key={g.key} className={shadeClass(g.shade).trim()} />
                  ) : (
                    <th key={`${g.key}-${g.span}`} colSpan={g.span} className={`ctr${shadeClass(g.shade)}`}>
                      {g.foldable ? (
                        <button
                          type="button"
                          className="grp"
                          aria-label={`${g.folded ? 'Unfold' : 'Fold'} ${g.label}${g.sub ? ` (${g.sub})` : ''}`}
                          onClick={() => setFold(toggle(fold, g.key))}
                        >
                          {g.folded ? <IconPlus size={13} aria-hidden /> : <IconMinus size={13} aria-hidden />}
                          <span>
                            {g.label}
                            {g.sub && <span className="sub">{g.sub}</span>}
                          </span>
                        </button>
                      ) : (
                        <span className="grp static">
                          {g.label}
                          {g.sub && <span className="sub">{g.sub}</span>}
                        </span>
                      )}
                    </th>
                  ),
                )}
                <th className="tot" />
                {compareHead && <th className="tot" colSpan={compareCols} />}
              </tr>}
              <tr>
                <th className="st">€ thousands</th>
                {(showMonths ? cols : []).map((c) => (
                  <th
                    key={c.key}
                    data-pos={c.positions.length === 1 ? c.positions[0] : undefined}
                    className={`${shadeClass(c.shade).trim()}${flagged.length > 0 && isForecastMonth(c, nA) && flagged.includes(c.positions[0] - nA) ? ' landed' : ''}`.trim()}
                  >
                    {c.label}
                  </th>
                ))}
                <th className="tot">{pl.totalLabel}</th>
                {compareHead && (
                  <>
                    <th className="tot">{compareHead}</th>
                    {fy && <th className="tot">Var</th>}
                    <th className="tot">%</th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const rowTotal = cellValue(row, by, total, nA)
                const v = compareHead ? variance(row, by, covered, fy ? nA : 0) : null
                const tone = v?.good === null || v === null ? '' : v.good ? 'up' : 'dn'
                return (
                  <tr key={row.id} className={row.bold ? 'b' : ''}>
                    <td className="st">
                      <span className="rl">
                      <span style={{ paddingLeft: row.level * 16 }} />
                      {hasChildren(pl.rows, row.id) && (
                        <button
                          type="button"
                          className="iconbtn"
                          style={{ padding: 0, verticalAlign: 'middle' }}
                          aria-expanded={open.has(row.id)}
                          aria-label={`${open.has(row.id) ? 'Collapse' : 'Expand'} ${row.label}`}
                          onClick={() => setOpen(toggle(open, row.id))}
                        >
                          {open.has(row.id) ? <IconChevronDown size={15} aria-hidden /> : <IconChevronRight size={15} aria-hidden />}
                        </button>
                      )}{' '}
                      <span className="rt">{row.label}</span>
                      </span>
                    </td>
                    {(showMonths ? cols : []).map((c) => (
                      <Cell key={c.key} row={row} col={c} by={by} months={pl.months} nActual={nA} anomalous={row.id === 'rev' && isForecastMonth(c, nA) && anomalies.has(c.positions[0] - nA)} landed={row.id === 'rev' && flagged.length > 0 && isForecastMonth(c, nA) && flagged.includes(c.positions[0] - nA)} selected={selected} onPick={pick} />
                    ))}
                    <td className="tot">{format(row, rowTotal)}</td>
                    {compareHead && (
                      <>
                        {fy && <td className="tot">{v ? format(row, v.compared) : '–'}</td>}
                        <td className={`tot ${tone}`}>{v ? (isRatio(row) ? formatPoints(v.change) : formatThousands(v.change)) : '–'}</td>
                        <td className={`tot ${tone}`}>{v && v.percent !== null ? formatSignedPercent(v.percent) : '–'}</td>
                      </>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <div className="foot">
          <Fold>
            <span className="dot" style={{ background: 'var(--d-amb)' }} /> forecast revenue outside the statistical range · Σ = folded group
            {partial && ` · the comparison covers ${covered.length} of 12 months: the variance uses only those months`}
            {fy && ` · ${pl.totalLabel} = the ${nA} actual and ${pl.months.length} forecast months of the year`}
          </Fold>
        </div>
      </div>
      {selected && <CellDetail pl={pl} cell={selected} onClose={() => pick(null)} />}
    </>
  )
}

function Cell({ row, col, by, months, nActual, anomalous, landed, selected, onPick }: { row: PlRow; col: Column; by: RowIndex; months: string[]; nActual: number; anomalous: boolean; landed: boolean; selected: string | null; onPick: (key: string | null) => void }) {
  const value = format(row, cellValue(row, by, col.positions, nActual))
  const clickable = isForecastMonth(col, nActual) && isDetailCell(row)
  const month = col.positions[0] - nActual // the forecast month it is
  const key = clickable ? cellKey(row, month) : ''
  return (
    <td className={`${shadeClass(col.shade).trim()}${key && key === selected ? ' cellsel' : ''}${landed ? ' landed' : ''}`.trim()}>
      {clickable ? (
        <button type="button" className="clk" aria-label={`${row.label}, ${monthLabel(months[month])}: ${value}. Show what it is made of`} onClick={() => onPick(key)}>
          {value}
        </button>
      ) : (
        value
      )}
      {anomalous && <span className="dot" style={{ background: 'var(--d-amb)', marginLeft: 4 }} aria-label="Outside the statistical range" />}
    </td>
  )
}

type Tab = 'made' | 'adjustments' | 'history'

function CellDetail({ pl, cell, onClose }: { pl: Pl; cell: string; onClose: () => void }) {
  const { draft } = useDraft()
  const accounts = useContextData().data?.dims.accounts ?? []
  const [tab, setTab] = useState<Tab>('made')
  const [code, monthText] = cell.split('|')
  const month = Number(monthText)
  const row = pl.rows.find((r) => (r.account ?? r.id) === code)
  const detail = pl.cells[cell]
  if (!row || !detail || !Number.isInteger(month) || month < 0 || month >= pl.months.length) return null
  const effects = cellEffects(pl.adjustmentCells, code, month, accounts)
  const amount = row.forecast[month]
  return (
    <div className="card cellbox" data-testid="cell-detail">
      <div className="crow">
        <h3 style={{ margin: 0 }}>
          {row.label} · {monthLabel(pl.months[month])} · {formatEuroFull(amount)}
        </h3>
        <div className="sp" />
        <button type="button" className="btn sm" onClick={onClose}>
          Close
        </button>
      </div>
      <div className="seg tabs" role="tablist">
        {(
          [
            ['made', 'What it is made of'],
            ['adjustments', `Adjustments${effects.length ? ` (${effects.length})` : ''}`],
            ['history', 'History'],
          ] as [Tab, string][]
        ).map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={tab === id} className={tab === id ? 'on' : ''} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </div>
      {tab === 'made' && <p style={{ margin: 0 }}>{detail.madeOf}</p>}
      {tab === 'adjustments' &&
        (effects.length === 0 ? (
          <p className="lbl" style={{ margin: 0 }}>
            No adjustment touches this cell.
          </p>
        ) : (
          <>
            <table className="t">
              <tbody>
                {effects.map((e) => {
                  const adj = draft.adjustments.find((a) => a.id === e.id)
                  return (
                    <tr key={`${e.account}-${e.id}`} data-testid="cell-adjustment">
                      <td className="st">
                        {adj ? `${accountLabel(adj.acc, accounts)} · ${changeText(adj, pl.months)} · ${monthsText(adj.months, pl.months)} · ${adj.where}` : `Adjustment ${e.id}`}
                        {adj && (
                          <div className="lbl">
                            <span className="tag">{adj.source === 'AI' ? 'AI scenario' : 'Manual'}</span> “{adj.comment}”
                          </div>
                        )}
                      </td>
                      <td>{`${e.amount >= 0 ? '+' : '−'}${formatEuroFull(Math.abs(e.amount))}`}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
            <Link to="/adjust">Open Adjustments</Link>
          </>
        ))}
      {tab === 'history' && (
        <table className="t">
          <tbody>
            <tr>
              <td className="st">Same month last year</td>
              <td>{formatEuroFull(detail.sameMonthLastYear)}</td>
            </tr>
            <tr>
              <td className="st">Last actual month{pl.actualMonths.length > 0 ? ` (${monthLabel(pl.actualMonths[pl.actualMonths.length - 1])})` : ''}</td>
              <td>{formatEuroFull(detail.lastActual)}</td>
            </tr>
            <tr>
              <td className="st">Statistical forecast ({detail.statistical?.method ?? 'baseline'})</td>
              {detail.statistical ? (
                <td>{formatEuroFull(detail.statistical.forecast)}</td>
              ) : (
                <td className="mut">
                  {row.hasStatistics
                    ? "not available yet: tonight's baseline run has not happened for this month"
                    : 'no statistical forecast for this account (not one of the baseline series)'}
                </td>
              )}
            </tr>
            {detail.statistical && (
              <tr>
                <td className="st">80% likely range</td>
                <td>
                  {formatEuroFull(detail.statistical.lo)} to {formatEuroFull(detail.statistical.hi)}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      )}
    </div>
  )
}
