import { useState, type ReactNode } from 'react'
import type { Adjustment, Context } from '../api/types'
import { useAdjustmentPreview } from '../app/data'
import { useDraft } from '../app/draft'
import { monthLabel, scenarioPhrase } from '../format'
import { Tip } from '../shell/Tip'
import {
  accountLabel,
  accountsFor,
  ALL_DEPARTMENTS,
  ALL_REGIONS,
  candidateOf,
  clashMessage,
  formMonths,
  formOf,
  functionsFor,
  MESSAGES,
  newForm,
  nextId,
  previewCell,
  problems,
  replaceClash,
  signedEuro,
  updateForm,
  type CostType,
  type Form,
} from './model'
import { TIPS } from './tips'

interface Props {
  ctx: Context
  scenarioName: string
  /** The adjustment being edited; absent for a new one. */
  editing?: Adjustment
  onSave: (a: Adjustment) => void
  onCancel: () => void
}

/** The five numbered steps, the live preview and the checks (FORECAST_STUDIO.md 5.4). */
export default function AdjustForm({ ctx, scenarioName, editing, onSave, onCancel }: Props) {
  const { draft } = useDraft()
  const accounts = ctx.dims.accounts
  const [form, setForm] = useState<Form>(() => (editing ? formOf(editing, accounts) : newForm(accounts)))
  const [tried, setTried] = useState(false)
  const set = (patch: Partial<Form>) => setForm((f) => updateForm(f, patch, accounts))

  const candidate = candidateOf(form, editing?.id ?? nextId(draft.adjustments), editing)
  // two "replace" values for one month contradict each other: no numbers are shown for that, only the message
  const clash = candidate ? replaceClash(draft.adjustments, { ...candidate, on: true }) : null
  const preview = useAdjustmentPreview(clash === null ? candidate : null, editing?.id ?? null)
  const open = problems(form)
  const blocked =
    candidate && clash !== null
      ? clashMessage(accounts.find((a) => a.code === candidate.acc)?.name ?? candidate.acc, ctx.months[clash])
      : preview.current
        ? (preview.data?.problem ?? null)
        : null
  // a missing month or a bad target is said at once; the amount and the reason only after "Add" was pressed
  const atOnce = open.find((p) => p === MESSAGES.months || p === MESSAGES.target)
  const message = blocked ?? (tried ? open[0] : atOnce) ?? null
  const monthNames = ctx.months.map(monthLabel)
  const where = form.kind === 'rev' ? [ALL_REGIONS, ...ctx.dims.regions] : [ALL_DEPARTMENTS, ...ctx.dims.departments.map((d) => d.name)]
  const toggleMonth = (m: number) => set({ picked: form.picked.includes(m) ? form.picked.filter((x) => x !== m) : [...form.picked, m] })

  const submit = () => {
    setTried(true)
    if (open.length > 0 || !candidate || !preview.current || preview.data?.problem) return
    onSave(candidate)
  }

  return (
    <form
      className="card"
      data-testid="adjust-form"
      noValidate
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <h3>{editing ? 'Edit adjustment' : 'New adjustment'}</h3>
      <div className="form">
        <Step n={1} title="What do you change?" tip={TIPS.what}>
          <Choice
            label="Revenue or cost"
            value={form.kind}
            options={[
              ['cost', 'Cost'],
              ['rev', 'Revenue'],
            ]}
            onPick={(kind) => set({ kind })}
          />
          {form.kind === 'cost' && (
            <>
              <select aria-label="Cost type" value={form.costType} onChange={(e) => set({ costType: e.target.value as CostType })}>
                <option value="all">All cost types</option>
                <option value="pay">Payroll</option>
                <option value="np">Non-payroll</option>
              </select>
              <select aria-label="Function" value={form.fn} onChange={(e) => set({ fn: e.target.value })}>
                {functionsFor(accounts, form.costType).map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name}
                  </option>
                ))}
              </select>
            </>
          )}
          <select aria-label="Account" value={form.acc} onChange={(e) => set({ acc: e.target.value })}>
            {accountsFor(accounts, form.kind, form.costType, form.fn).map((a) => (
              <option key={a.code} value={a.code}>
                {a.code} {a.name}
              </option>
            ))}
          </select>
        </Step>

        <Step n={2} title="Where?" tip={TIPS.where}>
          <select aria-label="Where" value={form.where} onChange={(e) => set({ where: e.target.value })}>
            {where.map((w) => (
              <option key={w} value={w}>
                {w}
              </option>
            ))}
          </select>
          <span className="lbl">A label only: the whole account changes.</span>
        </Step>

        <Step n={3} title="When?" tip={TIPS.when}>
          <Choice
            label="How to choose the months"
            value={form.pick ? 'pick' : 'range'}
            options={[
              ['range', 'Month range'],
              ['pick', 'Pick months'],
            ]}
            onPick={(mode) => set(mode === 'pick' ? { pick: true, picked: formMonths(form) } : { pick: false })}
          />
          {form.pick ? (
            <span className="chips">
              {monthNames.map((m, i) => (
                <button key={m} type="button" className={`mchip${form.picked.includes(i) ? ' on' : ''}`} aria-pressed={form.picked.includes(i)} onClick={() => toggleMonth(i)}>
                  {m}
                </button>
              ))}
            </span>
          ) : (
            <>
              <label>
                From <MonthSelect label="From month" months={monthNames} value={form.from} onPick={(from) => set({ from, to: Math.max(from, form.to) })} />
              </label>
              <label>
                to <MonthSelect label="To month" months={monthNames} value={form.to} onPick={(to) => set({ to, from: Math.min(to, form.from) })} />
              </label>
            </>
          )}
        </Step>

        <Step n={4} title="How?" tip={TIPS.how}>
          <Choice
            label="Type of change"
            value={form.type}
            options={[
              ['increase', 'Increase'],
              ['decrease', 'Decrease'],
              ['shift', 'Shift timing'],
              ['replace', 'Replace value'],
            ]}
            onPick={(type) => set({ type })}
          />
          {form.type !== 'replace' && (
            <span className="f">
              <Choice
                label="Unit"
                value={form.unit}
                options={[
                  ['eur', '€'],
                  ['pct', '%'],
                ]}
                onPick={(unit) => set({ unit })}
              />
              <Tip text={TIPS.unit} />
            </span>
          )}
          <span className="f">
            <input
              className={`num wide${tried && !candidate && form.amount.trim() !== '' ? ' err' : ''}`}
              aria-label={form.type === 'replace' ? 'New value in euro' : form.unit === 'pct' ? 'Amount in percent' : 'Amount in euro'}
              inputMode="decimal"
              placeholder={form.type !== 'replace' && form.unit === 'pct' ? '5' : '25000'}
              value={form.amount}
              onChange={(e) => set({ amount: e.target.value })}
            />
            <Tip text={TIPS.amount} />
          </span>
          {(form.type === 'increase' || form.type === 'decrease') && form.unit === 'eur' && (
            <span className="f">
              <Choice
                label="Per month or total"
                value={form.spread}
                options={[
                  ['perMonth', 'per month'],
                  ['total', 'total, spread evenly'],
                ]}
                onPick={(spread) => set({ spread })}
              />
              <Tip text={TIPS.spread} />
            </span>
          )}
          {form.type === 'shift' && (
            <span className="f">
              {form.unit === 'eur' ? 'from each month to' : 'of each month to'}
              <MonthSelect label="Target month" months={monthNames} value={form.target} onPick={(target) => set({ target })} />
              <Tip text={TIPS.target} />
            </span>
          )}
          {form.type === 'replace' && <span className="lbl">€ in each month chosen</span>}
        </Step>

        <Step n={5} title="Why? (required)" tip={TIPS.why}>
          <input
            className={`text reason${tried && !form.comment.trim() ? ' err' : ''}`}
            aria-label="Reason"
            maxLength={300}
            placeholder="Audit fee for the new subsidiary, confirmed with the CFO"
            value={form.comment}
            onChange={(e) => set({ comment: e.target.value })}
          />
        </Step>
      </div>

      <div className="preview" data-testid="adjust-preview">
        <div className="subhead">
          Preview{candidate ? ` · ${accountLabel(candidate.acc, accounts)} · ${scenarioPhrase(scenarioName)}` : ''} <Tip text={TIPS.preview} />
        </div>
        {!candidate ? (
          <p className="lbl">The preview appears when the months and the amount are in.</p>
        ) : clash !== null ? (
          <p className="lbl">No preview while another "replace" sets the same month.</p>
        ) : preview.data ? (
          <div className={preview.current ? undefined : 'fade'}>
            <div className="tw">
              <table className="t out">
                <thead>
                  <tr>
                    <th className="st">€ thousands</th>
                    {monthNames.map((m) => (
                      <th key={m}>{m}</th>
                    ))}
                    <th className="tot">12 months</th>
                  </tr>
                </thead>
                <tbody>
                  <PreviewRow id="before" label="Before" values={preview.data.before} />
                  <PreviewRow id="after" label="After" values={preview.data.after} bold />
                  <PreviewRow id="change" label="Change" values={preview.data.after.map((v, i) => v - preview.data.before[i])} />
                </tbody>
              </table>
            </div>
            <div className="inrow">
              <span className={`tag ${preview.data.ebitdaEffect >= 0 ? 't-pos' : 't-neg'}`} data-testid="preview-ebitda">
                EBITDA {signedEuro(preview.data.ebitdaEffect)} over 12 months
              </span>
              {editing?.on === false && <span className="lbl">This adjustment is switched off: it changes nothing until you switch it on.</span>}
            </div>
            {preview.data.warnings.map((w) => (
              <p key={w} className="amb" data-testid="preview-warning">
                {w}
              </p>
            ))}
          </div>
        ) : preview.error ? (
          <p className="dn" role="alert">
            The preview could not be calculated. {preview.error.message}
          </p>
        ) : (
          <div className="skel" />
        )}
        <div className="inrow">
          {message && (
            <span className="dn" role="alert" data-testid="form-problem">
              {message}
            </span>
          )}
          <div className="sp" />
          <button type="button" className="btn" onClick={onCancel}>
            Cancel
          </button>
          <button type="submit" className="btn p" disabled={Boolean(blocked) || (candidate !== null && !preview.current && !preview.error)}>
            {editing ? 'Save changes' : 'Add adjustment'}
          </button>
        </div>
      </div>
    </form>
  )
}

function Step({ n, title, tip, children }: { n: number; title: string; tip: string; children: ReactNode }) {
  return (
    <>
      <div className="stepn" aria-hidden>
        {n}
      </div>
      <div data-testid={`step-${n}`}>
        <div className="lbl">
          {title} <Tip text={tip} />
        </div>
        <div className="inrow">{children}</div>
      </div>
    </>
  )
}

function Choice<T extends string>({ label, value, options, onPick }: { label: string; value: T; options: [T, string][]; onPick: (value: T) => void }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map(([id, text]) => (
        <button key={id} type="button" className={value === id ? 'on' : ''} aria-pressed={value === id} onClick={() => onPick(id)}>
          {text}
        </button>
      ))}
    </div>
  )
}

function MonthSelect({ label, months, value, onPick }: { label: string; months: string[]; value: number; onPick: (month: number) => void }) {
  return (
    <select aria-label={label} value={value} onChange={(e) => onPick(Number(e.target.value))}>
      {months.map((m, i) => (
        <option key={m} value={i}>
          {m}
        </option>
      ))}
    </select>
  )
}

function PreviewRow({ id, label, values, bold }: { id: string; label: string; values: number[]; bold?: boolean }) {
  return (
    <tr className={bold ? 'b' : undefined} data-testid={`preview-${id}`}>
      <td className="st">{label}</td>
      {values.map((v, i) => (
        <td key={i}>{previewCell(v)}</td>
      ))}
      <td className="tot">{previewCell(values.reduce((a, b) => a + b, 0))}</td>
    </tr>
  )
}
