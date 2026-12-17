import { IconLock, IconRefresh } from '@tabler/icons-react'
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { Calc, Context, Drivers } from '../api/types'
import { useCalc, useContextData, useDefaultDrivers } from '../app/data'
import { useDraft, useLocked } from '../app/draft'
import { storedDrivers } from '../app/driverStore'
import { editDrivers, kpiStrip, regionOf, resetScenario, TABS, tabOf, type TabId } from '../drivers/model'
import CapexTab from '../drivers/CapexTab'
import CostsTab from '../drivers/CostsTab'
import FxTab from '../drivers/FxTab'
import PeopleTab from '../drivers/PeopleTab'
import RevenueTab from '../drivers/RevenueTab'
import { TIPS } from '../drivers/tips'
import { DataGate } from '../shell/DataGate'
import { LandingBar, useLanding } from '../shell/landing'
import { Tip } from '../shell/Tip'
import { recalculatedNote } from '../app/view'
import { scenarioPhrase } from '../format'

export default function DriversPage() {
  return (
    <DataGate skeleton={<div className="skel big" />}>
      <Loaded />
    </DataGate>
  )
}

function Loaded() {
  const context = useContextData()
  const defaults = useDefaultDrivers()
  const calc = useCalc()
  const { loaded } = useDraft()
  // the last good result stays on screen while a change cannot be calculated
  const [good, setGood] = useState<Calc | undefined>(undefined)
  useEffect(() => {
    if (calc.data) setGood(calc.data)
  }, [calc.data])
  const shown = calc.data ?? good
  const failed = context.error ?? defaults.error ?? calc.error
  const retry = () => void Promise.all([context.refetch(), defaults.refetch(), calc.refetch()])
  const notice = failed && (
    <div className="notice err" role="alert">
      {shown ? 'The last change could not be calculated; the numbers below are the previous ones. ' : 'The numbers could not be loaded. '}
      {failed.message}
      <button type="button" className="btn sm" onClick={retry}>
        Try again
      </button>
    </div>
  )
  if (!context.data || !defaults.data || !shown || !loaded) return notice || <div className="skel big" />
  return (
    <>
      {notice}
      <Page ctx={context.data} defaults={defaults.data} calc={shown} current={calc.current} />
    </>
  )
}

function Page({ ctx, defaults, calc, current }: { ctx: Context; defaults: Drivers; calc: Calc; current: boolean }) {
  const { draft, change, viewing } = useDraft()
  const { locked, note } = useLocked()
  const landing = useLanding()
  const [params, setParams] = useSearchParams()
  const tab = tabOf(params.get('tab'))
  const region = regionOf(params.get('region'), ctx.dims.regions.length)
  const selected = draft.ui.selected
  const scenario = calc.scenarios.find((s) => s.id === selected) ?? calc.scenarios[0]
  const stored = storedDrivers(draft, selected)
  // what a first change starts from: the default drivers for Base; for the others what the server calculated them with
  const from = selected === 'base' ? defaults : current && calc.selected === selected ? calc.drivers : null
  const drivers = stored ?? from ?? calc.drivers
  const edit = (apply: (d: Drivers) => void) => {
    const start = stored ?? from
    if (start) change((d) => editDrivers(d, selected, start, apply))
  }
  const props = { ctx, calc, scenario, drivers, defaults, edit }
  const go = (next: { tab?: TabId; region?: number | 'all' }) =>
    setParams({ tab: next.tab ?? tab, region: String(next.region ?? region) }, { replace: true })

  return (
    <>
      <div className="hrow">
        <div>
          <div className="h1">
            Drivers <Tip text={TIPS.page} />
          </div>
          <div className="lbl">
            Step 2 of 7 · {scenarioPhrase(scenario.name)}
            {recalculatedNote(viewing)}
          </div>
        </div>
        <div className="sp" />
        <div className="seg" role="tablist" aria-label="Drivers">
          {TABS.map((t) => (
            <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} className={tab === t.id ? 'on' : ''} onClick={() => go({ tab: t.id })}>
              {t.label}
            </button>
          ))}
        </div>
        {selected === 'base' && <Reset disabled={!stored || locked} onReset={() => change((d) => resetScenario(d, 'base'))} />}
      </div>

      <LandingBar landing={landing} />

      <ScenarioNote selected={selected} name={scenario.name} presetText={calc.selected === selected ? (calc.presetText ?? null) : null} />

      <div className="kpis kstrip" data-testid="kpi-strip">
        {kpiStrip(scenario.kpis, calc.reference, ctx.months, ctx.histMonths[ctx.histMonths.length - 1]).map((k) => (
          <div key={k.id} className="kpi" data-testid={`kpi-${k.id}`}>
            <div className="lbl">
              {k.label} {k.tip && <Tip text={k.tip} />}
            </div>
            <div className="kv">{k.value}</div>
            <div className={`lbl ${k.tone}`}>{k.delta}</div>
            {k.extra && <div className="lbl">{k.extra}</div>}
          </div>
        ))}
      </div>

      {scenario.flags.includes('arr_clamped') && <div className="notice err">ARR would fall below zero in some months; it is held at zero.</div>}
      {scenario.flags.includes('headcount_clamped') && <div className="notice err">Headcount would fall below zero in some months; it is held at zero.</div>}

      {note && (
        <div className="notice wait" role="status" data-testid="readonly-note">
          <IconLock size={16} aria-hidden /> {note}
        </div>
      )}
      <fieldset className={`plain${locked ? ' ro' : ''}`} disabled={locked || (!stored && !from)}>
        {tab === 'revenue' && <RevenueTab {...props} region={region} pickRegion={(r) => go({ region: r })} />}
        {tab === 'people' && <PeopleTab {...props} />}
        {tab === 'costs' && <CostsTab {...props} />}
        {tab === 'capex' && <CapexTab {...props} />}
        {tab === 'fx' && <FxTab {...props} />}
      </fieldset>
    </>
  )
}

/** "Reset all to last 12 months", asked twice: one click would throw away everything typed on every tab. */
function Reset({ disabled, onReset }: { disabled: boolean; onReset: () => void }) {
  const [sure, setSure] = useState(false)
  const timer = useRef<number | null>(null)
  useEffect(() => () => window.clearTimeout(timer.current ?? undefined), [])
  return (
    <button
      type="button"
      className={`btn${sure ? ' p' : ''}`}
      disabled={disabled}
      title={TIPS.reset}
      onClick={() => {
        if (!sure) {
          setSure(true)
          timer.current = window.setTimeout(() => setSure(false), 8000)
          return
        }
        window.clearTimeout(timer.current ?? undefined)
        setSure(false)
        onReset()
      }}
    >
      <IconRefresh size={16} aria-hidden />
      {sure ? 'Click again to reset' : 'Reset all to last 12 months'}
    </button>
  )
}

/** Says what editing this scenario does: Upside and Downside follow Base until they are given drivers of their own. */
function ScenarioNote({ selected, name, presetText }: { selected: string; name: string; presetText: string | null }) {
  const { draft, change } = useDraft()
  if (selected === 'base') {
    const own = (['up', 'down'] as const).filter((id) => draft.overrides[id]).map((id) => (id === 'up' ? 'Upside' : 'Downside'))
    if (own.length === 0) return null
    return (
      <div className="notice wait">
        {own.join(' and ')} {own.length > 1 ? 'have their own drivers and do' : 'has its own drivers and does'} not follow your Base changes.
      </div>
    )
  }
  if (selected !== 'up' && selected !== 'down') {
    if (!draft.custom.some((c) => c.id === selected)) return null
    return (
      <div className="notice wait" data-testid="scenario-note">
        {name} has its own drivers: Base as it was when you added it, plus the proposed changes. Later changes to Base do not reach it.
      </div>
    )
  }
  const own = Boolean(draft.overrides[selected])
  return (
    <div className="notice wait" data-testid="scenario-note">
      {own ? (
        <>
          {name} has its own drivers and no longer follows Base.
          <button type="button" className="btn sm" onClick={() => change((d) => resetScenario(d, selected))}>
            Follow Base again
          </button>
        </>
      ) : (
        <>
          {presetText} Your first change here gives {name} its own drivers; it then stops following Base.
        </>
      )}
    </div>
  )
}
