import { IconPlus, IconTrash } from '@tabler/icons-react'
import { useState } from 'react'
import { formatEuroFull, monthLabel } from '../format'
import { MAX_ONE_OFFS, oneOffOf } from './model'

export interface OneOffItem {
  month: number
  amt: number
  desc?: string
  /** The account name, for one-off costs. */
  account?: string
}

/** One-off costs and capex projects: the list, and a line to add one (an amount above zero and a description are required). */
export function OneOffs({
  months,
  items,
  accounts,
  placeholder,
  add,
  missing,
  onAdd,
  onDelete,
}: {
  months: string[]
  items: OneOffItem[]
  /** The accounts to choose from; none for capex projects. */
  accounts?: { code: string; name: string }[]
  placeholder: string
  add: string
  missing: string
  onAdd: (item: { acc: string; month: number; amt: number; desc: string }) => void
  onDelete: (index: number) => void
}) {
  const [acc, setAcc] = useState(accounts?.[0]?.code ?? '')
  const [month, setMonth] = useState(0)
  const [amount, setAmount] = useState('')
  const [desc, setDesc] = useState('')
  const [error, setError] = useState(false)
  const submit = () => {
    const item = oneOffOf(amount, desc)
    setError(!item)
    if (!item) return
    onAdd({ acc, month, ...item })
    setAmount('')
    setDesc('')
  }
  const full = items.length >= MAX_ONE_OFFS
  return (
    <>
      {items.map((o, i) => (
        <div className="inrow oneoff" key={`${i}-${o.month}-${o.amt}`} data-testid="one-off">
          {o.account && <span className="tag">{o.account}</span>}
          <span>{monthLabel(months[o.month])}</span>
          <b>{formatEuroFull(o.amt)}</b>
          <span className="lbl">{o.desc}</span>
          <button type="button" className="iconbtn" aria-label={`Delete ${o.desc || 'this item'}`} onClick={() => onDelete(i)}>
            <IconTrash size={16} aria-hidden />
          </button>
        </div>
      ))}
      <form
        className="inrow"
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        {accounts && (
          <select aria-label="Account" value={acc} onChange={(e) => setAcc(e.target.value)}>
            {accounts.map((a) => (
              <option key={a.code} value={a.code}>
                {a.name}
              </option>
            ))}
          </select>
        )}
        <select aria-label="Month" value={month} onChange={(e) => setMonth(Number(e.target.value))}>
          {months.map((m, i) => (
            <option key={m} value={i}>
              {monthLabel(m)}
            </option>
          ))}
        </select>
        <span>€</span>
        <input
          className={`num wide${error && !oneOffOf(amount, 'x') ? ' err' : ''}`}
          aria-label="Amount, €"
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
        <input
          className={`text${error && !desc.trim() ? ' err' : ''}`}
          aria-label={placeholder}
          placeholder={placeholder}
          maxLength={120}
          value={desc}
          onChange={(e) => setDesc(e.target.value)}
        />
        <button type="submit" className="btn sm" disabled={full}>
          <IconPlus size={14} aria-hidden /> {add}
        </button>
        {error && !oneOffOf(amount, desc) && (
          <span className="lbl dn" role="alert">
            {missing}
          </span>
        )}
        {full && <span className="lbl">At most {MAX_ONE_OFFS}.</span>}
      </form>
    </>
  )
}
