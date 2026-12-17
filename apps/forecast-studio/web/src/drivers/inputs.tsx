import { useState } from 'react'
import { monthLabel } from '../format'
import { checkInput, inputText, seasonNote } from './model'
import { Tip } from '../shell/Tip'

interface NumberProps {
  /** The stored value; the box shows value / scale (for example € shown in thousands). */
  value: number
  onCommit: (value: number) => void
  label: string
  scale?: number
  min?: number
  max: number
  digits?: number
  /** Always show `digits` decimals (an exchange rate: 1.070, not 1.07). */
  pad?: boolean
  integer?: boolean
  /** Arrows to step by one (whole numbers). */
  stepper?: boolean
  width?: 'narrow' | 'wide'
}

/**
 * A number box that only ever passes on valid values: anything else turns it red and the last valid result stays. Showing a value
 * (rounded) never changes it; only typing does.
 */
export function NumberInput({ value, onCommit, label, scale = 1, min = 0, max, digits = 2, pad, integer, stepper, width }: NumberProps) {
  const [typed, setTyped] = useState<{ text: string; value: number } | null>(null)
  const live = typed && typed.value === value ? typed : null // a value changed from outside (reset, undo) replaces what was typed
  const bad = live !== null && checkInput(live.text, min, max, integer) === null
  return (
    <input
      className={`num${bad ? ' err' : ''}${width ? ` ${width}` : ''}`}
      type={stepper ? 'number' : 'text'}
      inputMode={integer ? 'numeric' : 'decimal'}
      min={stepper ? min : undefined}
      max={stepper ? max : undefined}
      step={stepper ? 1 : undefined}
      aria-label={label}
      aria-invalid={bad}
      title={bad ? `Enter ${integer ? 'a whole number' : 'a number'} from ${min} to ${max}` : undefined}
      value={live ? live.text : pad ? (value / scale).toFixed(digits) : inputText(value / scale, digits)}
      onChange={(e) => {
        const text = e.target.value
        const parsed = checkInput(text, min, max, integer)
        if (parsed === null) {
          setTyped({ text, value })
          return
        }
        const next = parsed * scale
        setTyped({ text, value: next })
        if (next !== value) onCommit(next)
      }}
      onBlur={() => !bad && setTyped(null)}
    />
  )
}

/** Twelve boxes, one per forecast month, with an optional line of text under each. */
export function MonthInputs({
  months,
  values,
  onCommit,
  label,
  scale,
  max,
  under,
  muted,
}: {
  months: string[]
  values: number[]
  onCommit: (month: number, value: number) => void
  label: string
  scale?: number
  max: number
  under?: (month: number) => string
  muted?: (month: number) => boolean
}) {
  return (
    <div className="months">
      {months.map((m, i) => (
        <span key={m} className={`mi${muted?.(i) ? ' out' : ''}`}>
          {monthLabel(m)}
          <NumberInput label={`${label}, ${monthLabel(m)}`} value={values[i]} scale={scale} max={max} onCommit={(v) => onCommit(i, v)} />
          {under && <span>{under(i)}</span>}
        </span>
      ))}
    </div>
  )
}

/** A seasonality row: 12 multipliers with "Reset to last year" and "Flat". */
export function SeasonRow({
  title,
  tip,
  months,
  values,
  lastYear,
  onSet,
  of,
}: {
  title: string
  tip: string
  months: string[]
  values: number[]
  lastYear: number[]
  onSet: (values: number[]) => void
  /** What the multipliers scale, for the note under the row. */
  of?: 'new business' | 'cost'
}) {
  const note = seasonNote(values, of)
  return (
    <div className="season" data-testid="season">
      <div className="subhead">
        {title} <Tip text={tip} />
        <button type="button" className="btn sm" onClick={() => onSet([...lastYear])}>
          Reset to last year
        </button>
        <button type="button" className="btn sm" onClick={() => onSet(Array<number>(values.length).fill(1))}>
          Flat
        </button>
      </div>
      <MonthInputs months={months} values={values} max={20} label={title} onCommit={(i, v) => onSet(values.map((x, j) => (j === i ? v : x)))} />
      {note && <div className="lbl">{note}</div>}
    </div>
  )
}
