import { IconLock, IconPencil, IconPlus, IconTrash } from '@tabler/icons-react'
import { useEffect, useRef, useState } from 'react'
import AdjustForm from '../adjust/AdjustForm'
import {
  accountLabel,
  changeText,
  clashMessage,
  effects,
  MAX_ADJUSTMENTS,
  monthsText,
  negativeNote,
  overlaps,
  replaceClash,
  restoreAdjustment,
  saveAdjustment,
  signedEuro,
  touched,
} from '../adjust/model'
import { TIPS } from '../adjust/tips'
import { LandingBar, useLanding } from '../shell/landing'
import type { Adjustment, Calc, Context } from '../api/types'
import { useCalc, useContextData } from '../app/data'
import { useDraft, useLocked } from '../app/draft'
import { useToast } from '../app/toast'
import { DataGate } from '../shell/DataGate'
import { Tip } from '../shell/Tip'
import { recalculatedNote } from '../app/view'
import { scenarioPhrase } from '../format'

const UNDO_MS = 8_000

export default function AdjustPage() {
  return (
    <DataGate skeleton={<div className="skel big" />}>
      <Loaded />
    </DataGate>
  )
}

function Loaded() {
  const context = useContextData()
  const calc = useCalc()
  const { loaded } = useDraft()
  // the last good result stays on screen while a change cannot be calculated
  const [good, setGood] = useState<Calc | undefined>(undefined)
  useEffect(() => {
    if (calc.data) setGood(calc.data)
  }, [calc.data])
  const shown = calc.data ?? good
  const failed = context.error ?? calc.error
  const notice = failed && (
    <div className="notice err" role="alert">
      {shown ? 'The last change could not be calculated; the numbers below are the previous ones. ' : 'The numbers could not be loaded. '}
      {failed.message}
      <button type="button" className="btn sm" onClick={() => void Promise.all([context.refetch(), calc.refetch()])}>
        Try again
      </button>
    </div>
  )
  if (!context.data || !shown || !loaded) return notice || <div className="skel big" />
  return (
    <>
      {notice}
      <Page ctx={context.data} calc={shown} current={calc.current} />
    </>
  )
}

function Page({ ctx, calc, current }: { ctx: Context; calc: Calc; current: boolean }) {
  const { draft, change, viewing } = useDraft()
  const { locked, note } = useLocked()
  const landing = useLanding()
  const list_ = useRef<HTMLUListElement>(null)
  const toast = useToast()
  const [form, setForm] = useState<{ editing?: Adjustment } | null>(null)
  const [removed, setRemoved] = useState<{ a: Adjustment; index: number } | null>(null)
  const [refused, setRefused] = useState<string | null>(null)
  useEffect(() => {
    if (!removed) return
    const timer = window.setTimeout(() => setRemoved(null), UNDO_MS)
    return () => window.clearTimeout(timer)
  }, [removed])

  const list = draft.adjustments
  const accounts = ctx.dims.accounts
  const scenario = calc.scenarios.find((s) => s.id === draft.ui.selected) ?? calc.scenarios[0]
  const effect = effects(calc, accounts)
  const shared = overlaps(list)
  const total = list.filter((a) => a.on !== false).reduce((sum, a) => sum + (effect.get(a.id) ?? 0), 0)
  const full = list.length >= MAX_ADJUSTMENTS
  // arriving from Needs attention about two adjustments on one account and month: the ones that meet there are the place
  const atAcc = landing.id ? landing.param('acc') : null
  const atMonth = landing.id ? Number(landing.param('at')) : NaN
  const meets = (a: Adjustment) => a.on !== false && a.acc === atAcc && touched(a).includes(atMonth)
  useEffect(() => {
    if (landing.id) list_.current?.querySelector('.landed')?.scrollIntoView({ block: 'center' })
  }, [landing.id, list.length])

  /** The reason this "replace" cannot be switched on next to the others, or null. */
  const clashOf = (a: Adjustment) => {
    const month = replaceClash(list, { ...a, on: true })
    if (month === null) return null
    return clashMessage(accounts.find((x) => x.code === a.acc)?.name ?? a.acc, ctx.months[month])
  }
  const save = (a: Adjustment) => {
    change((d) => ({ adjustments: saveAdjustment(d.adjustments, a) }))
    toast.say(form?.editing ? 'Adjustment saved' : 'Adjustment added')
    setForm(null)
    setRefused(null)
  }
  const switchOnOff = (a: Adjustment) => {
    const clash = a.on === false ? clashOf(a) : null
    setRefused(clash)
    if (!clash) change((d) => ({ adjustments: d.adjustments.map((x) => (x.id === a.id ? { ...x, on: x.on === false } : x)) }))
  }
  const remove = (a: Adjustment) => {
    setRemoved({ a, index: list.findIndex((x) => x.id === a.id) })
    setRefused(null)
    if (form?.editing?.id === a.id) setForm(null)
    change((d) => ({ adjustments: d.adjustments.filter((x) => x.id !== a.id) }))
  }
  const undo = () => {
    if (!removed) return
    const clash = removed.a.on !== false ? replaceClash(list, { ...removed.a, id: -1 }) : null
    // brought back switched off when another "replace" took its month in the meantime
    change((d) => ({ adjustments: restoreAdjustment(d.adjustments, clash === null ? removed.a : { ...removed.a, on: false }, removed.index) }))
    if (clash !== null) setRefused(clashMessage(accounts.find((x) => x.code === removed.a.acc)?.name ?? removed.a.acc, ctx.months[clash]))
    setRemoved(null)
  }

  return (
    <>
      <div className="hrow">
        <div>
          <div className="h1">
            Adjustments <Tip text={TIPS.page} />
          </div>
          <div className="lbl">
            Step 3 of 7 · {scenarioPhrase(scenario.name)} · they apply to every scenario
            {recalculatedNote(viewing)}
          </div>
        </div>
        <div className="sp" />
        {full && <span className="lbl">{MAX_ADJUSTMENTS} adjustments is the most a draft can hold.</span>}
        <button type="button" className="btn p" disabled={(full && !form) || locked} onClick={() => setForm(form ? null : {})}>
          {!form && <IconPlus size={16} aria-hidden />}
          {form ? 'Close' : 'Add adjustment'}
        </button>
      </div>

      {note && (
        <div className="notice wait" role="status" data-testid="readonly-note">
          <IconLock size={16} aria-hidden /> {note}
        </div>
      )}
      <LandingBar landing={landing} />
      {form && <AdjustForm key={form.editing?.id ?? 'new'} ctx={ctx} scenarioName={scenario.name} editing={form.editing} onSave={save} onCancel={() => setForm(null)} />}

      {removed && (
        <div className="notice wait" role="status" data-testid="deleted">
          Deleted: {accountLabel(removed.a.acc, accounts)} {changeText(removed.a, ctx.months)}.
          <button type="button" className="btn sm" onClick={undo}>
            Undo
          </button>
        </div>
      )}
      {refused && (
        <div className="notice err" role="alert">
          {refused}
        </div>
      )}

      <div className="card" data-testid="adjust-list">
        {list.length === 0 ? (
          <p className="lbl">
            No adjustments yet: the forecast is what the drivers give. Add one for something the drivers cannot know, such as a signed contract, a
            one-off fee or a planned saving.
          </p>
        ) : (
          <>
            <ul className="adjlist" ref={list_}>
              {list.map((a) => {
                const on = a.on !== false
                const overlap = shared.get(a.id)
                const negative = current ? negativeNote(calc, a, ctx.months) : null
                const value = effect.get(a.id) ?? 0
                const name = accountLabel(a.acc, accounts)
                return (
                  <li key={a.id} className={`adjrow${overlap ? ' ov' : ''}${on ? '' : ' off'}${meets(a) ? ' landed' : ''}`} data-testid="adjustment">
                    <button
                      type="button"
                      role="switch"
                      aria-checked={on}
                      aria-label={`${name}: ${on ? 'switched on' : 'switched off'}`}
                      className={`sw${on ? '' : ' off'}`}
                      disabled={locked}
                      onClick={() => switchOnOff(a)}
                    />
                    <div className="what">
                      <div>
                        <b>{name}</b> · {changeText(a, ctx.months)} · {monthsText(a.months, ctx.months)} · {a.where}
                        {overlap && (
                          <>
                            {' '}
                            <span className="tag t-amb">overlaps another adjustment</span>
                          </>
                        )}
                      </div>
                      <div className="lbl">
                        <span className={`tag${a.source === 'AI' ? ' t-acc' : ''}`}>{a.source === 'AI' ? 'AI scenario' : 'Manual'}</span> “{a.comment}”
                      </div>
                      {overlap && <div className="lbl amb">Another adjustment also changes {monthsText(overlap, ctx.months)}.</div>}
                      {negative && <div className="lbl dn">{negative}</div>}
                    </div>
                    <div className={`eff ${!on ? 'mut' : value > 0 ? 'up' : value < 0 ? 'dn' : ''}${current ? '' : ' fade'}`} data-testid="effect">
                      {on ? `${signedEuro(value)} EBITDA` : 'switched off'}
                    </div>
                    <button type="button" className="iconbtn" aria-label={`Edit ${name}`} title="Edit" disabled={locked} onClick={() => setForm({ editing: a })}>
                      <IconPencil size={17} aria-hidden />
                    </button>
                    <button type="button" className="iconbtn" aria-label={`Delete ${name}`} title="Delete" disabled={locked} onClick={() => remove(a)}>
                      <IconTrash size={17} aria-hidden />
                    </button>
                  </li>
                )
              })}
            </ul>
            <div className={`total${current ? '' : ' fade'}`} data-testid="adjust-total">
              All switched-on adjustments: <b>{signedEuro(total)} EBITDA</b> over 12 months <Tip text={TIPS.total} />
            </div>
          </>
        )}
      </div>
    </>
  )
}
