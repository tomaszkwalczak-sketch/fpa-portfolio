import { IconPlus, IconTrash } from '@tabler/icons-react'
import { lazy, Suspense, useMemo, useState } from 'react'
import type { ArrSeriesId } from '../charts/ArrChart'
import { formatEuroFull, formatEuroShort, formatPercent, monthLabel } from '../format'
import { Landable, useLanding } from '../shell/landing'
import { Tip } from '../shell/Tip'
import { MonthInputs, NumberInput, SeasonRow } from './inputs'
import { MAX_DEALS, METHOD_NAMES, mixWarning, reaches, regionSummary, revenueOutput } from './model'
import { OutputTable } from './OutputTable'
import { TIPS } from './tips'
import type { TabProps } from './types'

const ArrChart = lazy(() => import('../charts/ArrChart'))

type Region = number | 'all'

export default function RevenueTab(props: TabProps & { region: Region; pickRegion: (r: Region) => void }) {
  const { ctx, calc, scenario, drivers, defaults, edit, region, pickRegion } = props
  const season = (
    <SeasonRow
      title="New business seasonality, all regions"
      tip={TIPS.season}
      months={ctx.months}
      values={drivers.seasNB}
      lastYear={defaults.seasNB}
      onSet={(v) => edit((d) => void (d.seasNB = v))}
    />
  )
  return (
    <>
      <div className="card">
        <div className="seg" role="group" aria-label="Region">
          {ctx.dims.regions.map((name, i) => (
            <button key={name} type="button" className={region === i ? 'on' : ''} aria-pressed={region === i} onClick={() => pickRegion(i)}>
              {name}
            </button>
          ))}
          <button type="button" className={region === 'all' ? 'on' : ''} aria-pressed={region === 'all'} onClick={() => pickRegion('all')}>
            All regions
          </button>
        </div>
        {region === 'all' ? (
          <>
            <Summary {...props} />
            {drivers.regions.some((g) => g.method === 'runrate') && season}
          </>
        ) : (
          <>
            <div className="grid2e">
              <NewBusiness key={`nb-${region}`} {...props} region={region} />
              <Retention key={`ret-${region}`} {...props} region={region} />
            </div>
            {drivers.regions[region].method === 'runrate' && season}
            {drivers.regions[region].method === 'pipeline' && <OpenDeals {...props} region={region} />}
            <NamedDeals {...props} region={region} />
          </>
        )}
      </div>
      <Company {...props} />
      <div className="card" data-testid="output">
        <h3>
          What this produces · {region === 'all' ? 'ARR and revenue, all regions' : `${ctx.dims.regions[region]} ARR (shaded) in company ARR, and company revenue`} <Tip text={TIPS.output} />
        </h3>
        <Chart ctx={ctx} calc={calc} scenario={scenario} region={region} />
        <OutputTable months={ctx.months} sections={revenueOutput(ctx, calc, scenario, region)} />
      </div>
    </>
  )
}

function Chart({ ctx, calc, scenario, region }: Pick<TabProps, 'ctx' | 'calc' | 'scenario'> & { region: Region }) {
  const [hidden, setHidden] = useState<ReadonlySet<ArrSeriesId>>(new Set())
  const names = useMemo<Record<ArrSeriesId, string>>(
    () => ({
      actual: 'Actual ARR, all regions',
      forecast: `Forecast ARR, all regions (${scenario.name})`,
      region: region === 'all' ? '' : `${ctx.dims.regions[region]} forecast ARR`,
    }),
    [ctx.dims.regions, region, scenario.name],
  )
  const bars = region === 'all' ? null : calc.detail.arrBridgeByRegion[region].close
  const toggle = (id: ArrSeriesId) =>
    setHidden((was) => {
      const next = new Set(was)
      if (!next.delete(id)) next.add(id)
      return next
    })
  const ids: ArrSeriesId[] = region === 'all' ? ['actual', 'forecast'] : ['actual', 'forecast', 'region']
  return (
    <>
      <ul className="legend" aria-label="Chart lines">
        {ids.map((id) => (
          <li key={id}>
            <button type="button" className={hidden.has(id) ? 'off' : ''} aria-pressed={!hidden.has(id)} onClick={() => toggle(id)}>
              <svg width="30" height="10" viewBox="0 0 30 10" aria-hidden>
                {id === 'region' ? (
                  <rect x="6" y="0" width="18" height="10" style={{ fill: 'var(--ln-base)' }} fillOpacity={0.18} />
                ) : (
                  <line x1="1" y1="5" x2="29" y2="5" style={{ stroke: id === 'actual' ? 'var(--ln-actual)' : 'var(--ln-base)' }} strokeWidth={2.5} strokeDasharray={id === 'forecast' ? '6 4' : undefined} />
                )}
              </svg>
              {names[id]}
            </button>
          </li>
        ))}
      </ul>
      <Suspense fallback={<div className="skel big" />}>
        <ArrChart
          actualMonths={ctx.histMonths}
          months={ctx.months}
          actual={ctx.actual.series.arr}
          forecast={scenario.series.arr}
          region={bars}
          names={names}
          hidden={hidden}
        />
      </Suspense>
    </>
  )
}

function NewBusiness({ ctx, drivers, defaults, edit, region }: TabProps & { region: number }) {
  const g = drivers.regions[region]
  const was = defaults.regions[region]
  const name = ctx.dims.regions[region]
  const set = (change: (r: (typeof drivers.regions)[number]) => void) => edit((d) => change(d.regions[region]))
  const landing = useLanding()
  return (
    <Landable active={landing.id !== null && landing.param('field') === 'newbiz'} testId="new-business">
      <div className="subhead">
        New business · {name} <Tip text={TIPS.newBusiness} />
      </div>
      <div className="seg" role="group" aria-label="New business method">
        {Object.entries(METHOD_NAMES).map(([id, label]) => (
          <button
            key={id}
            type="button"
            className={g.method === id ? 'on' : ''}
            aria-pressed={g.method === id}
            onClick={() => set((r) => void (r.method = id as typeof g.method))}
          >
            {label}
          </button>
        ))}
      </div>
      {g.method === 'runrate' && (
        <div className="inrow">
          <span className="f">
            New ARR signed per month <Tip text={TIPS.nb} />
          </span>
          <span>€</span>
          <NumberInput label={`New ARR signed per month in ${name}, € thousands`} value={g.nb} scale={1000} max={1e6} width="wide" onCommit={(v) => set((r) => void (r.nb = v))} />
          <span>K</span>
          <span className="lbl">last 12 months {formatEuroShort(was.nb)} a month</span>
        </div>
      )}
      {g.method === 'monthly' && (
        <>
          <div className="inrow">
            <span>
              New ARR signed, € thousands <Tip text={TIPS.monthly} />
            </span>
            <span className="lbl">12 months: {formatEuroShort(g.monthly.reduce((a, b) => a + b, 0))}</span>
          </div>
          <MonthInputs months={ctx.months} values={g.monthly} scale={1000} max={1e6} label={`New ARR in ${name}, € thousands`} onCommit={(i, v) => set((r) => void (r.monthly[i] = v))} />
        </>
      )}
      {g.method === 'pipeline' && (
        <>
          <div className="inrow">
            <span>
              Qualified pipeline created, € thousands <Tip text={TIPS.created} />
            </span>
            <span className="lbl">last 12 months {formatEuroShort(was.pipe.created[0])} a month</span>
          </div>
          <MonthInputs
            months={ctx.months}
            values={g.pipe.created}
            scale={1000}
            max={1e6}
            label={`Pipeline created in ${name}, € thousands`}
            onCommit={(i, v) => set((r) => void (r.pipe.created[i] = v))}
            under={(i) => (reaches(i, g.pipe.cycle, ctx.months) ? `→ ${reaches(i, g.pipe.cycle, ctx.months)}` : 'after')}
            muted={(i) => reaches(i, g.pipe.cycle, ctx.months) === null}
          />
          <div className="inrow">
            <span className="f">
              Win rate <Tip text={TIPS.win} />
            </span>
            <NumberInput label={`Win rate in ${name}, %`} value={g.pipe.win} max={100} onCommit={(v) => set((r) => void (r.pipe.win = v))} />
            <span>%</span>
            <span className="lbl">last 12 months {formatPercent(was.pipe.win)}</span>
          </div>
          <div className="inrow">
            <span className="f">
              Sales cycle <Tip text={TIPS.cycle} />
            </span>
            <select aria-label={`Sales cycle in ${name}, months`} value={g.pipe.cycle} onChange={(e) => set((r) => void (r.pipe.cycle = Number(e.target.value)))}>
              {[...new Set([...Array.from({ length: 13 }, (_, i) => i), g.pipe.cycle])].map((c) => (
                <option key={c} value={c}>
                  {c} {c === 1 ? 'month' : 'months'}
                </option>
              ))}
            </select>
            <span className="lbl">last 12 months {was.pipe.cycle} months</span>
          </div>
        </>
      )}
    </Landable>
  )
}

function Retention({ ctx, calc, scenario, drivers, defaults, edit, region }: TabProps & { region: number }) {
  const g = drivers.regions[region]
  const was = defaults.regions[region]
  const name = ctx.dims.regions[region]
  // the flags are the server's (the same rule as Needs attention on Home); a scenario that follows Base shows Base's
  const flags = calc.attention.filter(
    (a) => a.target.page === 'drivers' && a.target.region === region && (a.target.scenario === scenario.id || a.target.scenario === 'base'),
  )
  const landing = useLanding()
  const place = landing.id !== null ? landing.param('field') : null // the field Needs attention pointed at
  const own = flags.filter((a) => a.target.scenario === scenario.id)
  const shown = own.length > 0 ? own : flags
  const rate = (key: 'expA' | 'contrA' | 'churnA', label: string, tip: string) => (
    <Landable className="inrow" active={place === key} testId={`rate-${key}`} key={key}>
      <span className="f">
        {label}, % a year <Tip text={tip} />
      </span>
      <NumberInput label={`${label} in ${name}, % a year`} value={g[key]} max={200} onCommit={(v) => edit((d) => void (d.regions[region][key] = v))} />
      <span className="lbl">last 12 months {formatPercent(was[key])}</span>
    </Landable>
  )
  return (
    <div data-testid="retention">
      <div className="subhead">
        Retention · {name} <Tip text={TIPS.retention} />
      </div>
      {rate('expA', 'Expansion', TIPS.expansion)}
      {rate('contrA', 'Contraction', TIPS.contraction)}
      {rate('churnA', 'Churn', TIPS.churn)}
      <div className="inrow">
        <span className="f">
          Comment on these assumptions <Tip text={TIPS.note} />
        </span>
        <input
          className="input note"
          aria-label={`Comment on the retention assumptions in ${name}`}
          maxLength={300}
          value={g.note}
          placeholder="Needed if a rate moves >25% from history"
          onChange={(e) => edit((d) => void (d.regions[region].note = e.target.value))}
        />
      </div>
      {shown.map((a) => (
        <div key={a.id} className="lbl amb" role="status">
          {a.text}.
        </div>
      ))}
    </div>
  )
}

function OpenDeals({ ctx, drivers, region }: TabProps & { region: number }) {
  const cycle = drivers.regions[region].pipe.cycle
  const deals = ctx.openDeals.filter((d) => d.region === region).sort((a, b) => a.month - b.month)
  const counted = deals.filter((d) => d.month < cycle)
  return (
    <div className="season" data-testid="open-deals">
      <div className="subhead">
        Open deals · {ctx.dims.regions[region]} <Tip text={TIPS.openDeals} />
        <span className="lbl">
          {counted.length} of {deals.length} counted · {formatEuroShort(counted.reduce((a, d) => a + (d.arr * d.probPct) / 100, 0))} weighted
        </span>
      </div>
      {deals.length === 0 ? (
        <div className="lbl">No open deals in this region.</div>
      ) : (
        <div className="tw scroll">
          <table className="t">
            <thead>
              <tr>
                <th className="st">Deal</th>
                <th>Product</th>
                <th>Stage</th>
                <th>ARR</th>
                <th>Expected close</th>
                <th>Probability</th>
                <th>Counted</th>
              </tr>
            </thead>
            <tbody>
              {deals.map((d) => (
                <tr key={`${d.name}-${d.month}-${d.product}`} className={d.month < cycle ? undefined : 'off'}>
                  <td className="st">{d.name}</td>
                  <td>{ctx.dims.products[d.product]}</td>
                  <td>{d.stage}</td>
                  <td>{formatEuroFull(d.arr)}</td>
                  <td>{monthLabel(ctx.months[d.month])}</td>
                  <td>{formatPercent(d.probPct, 0)}</td>
                  <td>{d.month < cycle ? 'yes' : 'no'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function NamedDeals({ ctx, drivers, edit, region }: TabProps & { region: number }) {
  const all = drivers.deals ?? []
  const mine = all.map((deal, index) => ({ deal, index })).filter((x) => x.deal.region === region)
  const set = (index: number, change: (deal: (typeof all)[number]) => void) => edit((d) => change(d.deals![index]))
  return (
    <div className="season" data-testid="named-deals">
      <div className="subhead">
        Named deals · {ctx.dims.regions[region]} <Tip text={TIPS.namedDeals} />
        <button
          type="button"
          className="btn sm"
          disabled={all.length >= MAX_DEALS}
          onClick={() => edit((d) => void (d.deals = [...(d.deals ?? []), { name: 'New deal', region, product: 0, arr: 100_000, month: 5, prob: 50 }]))}
        >
          <IconPlus size={14} aria-hidden /> Add deal
        </button>
      </div>
      {mine.length === 0 ? (
        <div className="lbl">None. A deal you add counts on top of the method above.</div>
      ) : (
        <div className="tw">
          <table className="t">
            <thead>
              <tr>
                <th className="st">Deal</th>
                <th>Product</th>
                <th>ARR, € thousands</th>
                <th>Close month</th>
                <th>Probability, %</th>
                <th>Weighted</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {mine.map(({ deal, index }) => (
                <tr key={index}>
                  <td className="st">
                    <input className="input" aria-label="Deal name" maxLength={80} value={deal.name} onChange={(e) => set(index, (x) => void (x.name = e.target.value))} />
                  </td>
                  <td>
                    <select aria-label={`Product of ${deal.name}`} value={deal.product} onChange={(e) => set(index, (x) => void (x.product = Number(e.target.value)))}>
                      {ctx.dims.products.map((p, j) => (
                        <option key={p} value={j}>
                          {p}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <NumberInput label={`ARR of ${deal.name}, € thousands`} value={deal.arr} scale={1000} max={1e6} width="wide" onCommit={(v) => set(index, (x) => void (x.arr = v))} />
                  </td>
                  <td>
                    <select aria-label={`Close month of ${deal.name}`} value={deal.month} onChange={(e) => set(index, (x) => void (x.month = Number(e.target.value)))}>
                      {ctx.months.map((m, i) => (
                        <option key={m} value={i}>
                          {monthLabel(m)}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td>
                    <NumberInput label={`Probability of ${deal.name}, %`} value={deal.prob} max={100} onCommit={(v) => set(index, (x) => void (x.prob = v))} />
                  </td>
                  <td>{formatEuroShort((deal.arr * deal.prob) / 100)}</td>
                  <td>
                    <button type="button" className="iconbtn" aria-label={`Delete ${deal.name}`} onClick={() => edit((d) => void d.deals!.splice(index, 1))}>
                      <IconTrash size={16} aria-hidden />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function Summary({ ctx, calc, pickRegion }: TabProps & { pickRegion: (r: Region) => void }) {
  const rows = regionSummary(ctx, calc)
  const total = (pick: (r: (typeof rows)[number]) => number) => formatEuroShort(rows.reduce((a, r) => a + pick(r), 0))
  const last = monthLabel(ctx.months[ctx.months.length - 1])
  return (
    <div className="tw" data-testid="region-summary">
      <table className="t">
        <thead>
          <tr>
            <th className="st">Region</th>
            <th>New business method</th>
            <th>ARR today</th>
            <th>New ARR, 12 months</th>
            <th>Expansion, % a year</th>
            <th>Contraction, % a year</th>
            <th>Churn, % a year</th>
            <th>ARR at {last}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.name}>
              <td className="st">
                <button type="button" className="clk" onClick={() => pickRegion(i)}>
                  {r.name}
                </button>
              </td>
              <td>{r.method}</td>
              <td>{formatEuroShort(r.arrNow)}</td>
              <td>{formatEuroShort(r.newBusiness)}</td>
              <td>{formatPercent(r.expA)}</td>
              <td>{formatPercent(r.contrA)}</td>
              <td>{formatPercent(r.churnA)}</td>
              <td>{formatEuroShort(r.arrEnd)}</td>
            </tr>
          ))}
          <tr className="b">
            <td className="st">All regions</td>
            <td />
            <td>{total((r) => r.arrNow)}</td>
            <td>{total((r) => r.newBusiness)}</td>
            <td />
            <td />
            <td />
            <td>{total((r) => r.arrEnd)}</td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}

function Company({ ctx, drivers, defaults, edit }: TabProps) {
  const warning = mixWarning(drivers.prodMix)
  const landing = useLanding()
  const place = landing.id !== null ? landing.param('field') : null // the field the Baseline or Needs attention pointed at
  return (
    <div className="card" data-testid="company">
      <h3>All regions</h3>
      <div className="grid2e">
        <div>
          <div className="inrow">
            <span className="f">
              Price increase at January renewals <Tip text={TIPS.uplift} />
            </span>
            <NumberInput label="Price increase at January renewals, %" value={drivers.uplift} max={100} onCommit={(v) => edit((d) => void (d.uplift = v))} />
            <span>%</span>
            <span className="lbl">company setting {formatPercent(defaults.uplift)}</span>
          </div>
          <Landable className="inrow" active={place === 'usagePct'} testId="usage-pct">
            <span className="f">
              Usage revenue, % of subscription <Tip text={TIPS.usage} />
            </span>
            <NumberInput label="Usage revenue, % of subscription" value={drivers.usagePct} max={500} onCommit={(v) => edit((d) => void (d.usagePct = v))} />
            <span>%</span>
            <span className="lbl">last 12 months {formatPercent(defaults.usagePct)}</span>
          </Landable>
          <Landable className="inrow" active={place === 'psRate'} testId="services-rate">
            <span className="f">
              Services billing per consultant a month <Tip text={TIPS.psRate} />
            </span>
            <span>€</span>
            <NumberInput label="Services billing per consultant a month, €" value={drivers.psRate} max={1e6} digits={0} width="wide" onCommit={(v) => edit((d) => void (d.psRate = v))} />
            <span className="lbl">last 12 months {formatEuroFull(defaults.psRate)}</span>
          </Landable>
        </div>
        <div>
          <div className="subhead">
            New business split by product, % <Tip text={TIPS.prodMix} left />
          </div>
          {ctx.dims.products.map((p, j) => (
            <div key={p} className="inrow">
              <span className="f">{p}</span>
              <NumberInput label={`New business share of ${p}, %`} value={drivers.prodMix[j]} max={1000} onCommit={(v) => edit((d) => void (d.prodMix[j] = v))} />
              <span>%</span>
              <span className="lbl">last 12 months {formatPercent(defaults.prodMix[j])}</span>
            </div>
          ))}
          {warning && (
            <div className="lbl amb" role="status">
              {warning}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
