// The Adjust page (FORECAST_STUDIO.md 4.5 and 5.4): the form, its checks and the words that describe an adjustment.
// No money is calculated here: before, after and EBITDA come from the server.
import type { Adjustment, Calc, Context } from '../api/types'
import { checkInput, FUNCTION_NAMES } from '../drivers/model'
import { formatEuroFull, formatInteger, monthLabel } from '../format'

export const MAX_ADJUSTMENTS = 50
export const ALL_REGIONS = 'All regions'
export const ALL_DEPARTMENTS = 'All departments'

type Accounts = Context['dims']['accounts']

export type Kind = 'cost' | 'rev'
export type CostType = 'all' | 'pay' | 'np'

export interface Form {
  kind: Kind
  costType: CostType
  fn: string
  acc: string
  where: string
  /** Pick months one by one instead of a from–to range. */
  pick: boolean
  from: number
  to: number
  picked: number[]
  type: Adjustment['type']
  unit: Adjustment['unit']
  /** As typed. */
  amount: string
  spread: Adjustment['spread']
  target: number
  comment: string
}

/** The functions that have an account of this cost type, in the database's order. */
export function functionsFor(accounts: Accounts, costType: CostType): { id: string; name: string }[] {
  const costs = accounts.filter((a) => a.kind !== 'rev' && (costType === 'all' || a.kind === costType))
  return [...new Set(costs.map((a) => a.function ?? ''))].map((id) => ({ id, name: FUNCTION_NAMES[id] ?? id }))
}

/** Step 1: revenue accounts, or the cost accounts of the chosen function and cost type. */
export function accountsFor(accounts: Accounts, kind: Kind, costType: CostType, fn: string): Accounts {
  if (kind === 'rev') return accounts.filter((a) => a.kind === 'rev')
  return accounts.filter((a) => a.kind !== 'rev' && (a.function ?? '') === fn && (costType === 'all' || a.kind === costType))
}

/** A change to the form that keeps the function, the account and "Where" in step with what was chosen before them. */
export function updateForm(form: Form, patch: Partial<Form>, accounts: Accounts): Form {
  const next = { ...form, ...patch }
  if (next.kind === 'cost') {
    const functions = functionsFor(accounts, next.costType)
    if (!functions.some((f) => f.id === next.fn)) next.fn = functions[0]?.id ?? ''
  }
  const list = accountsFor(accounts, next.kind, next.costType, next.fn)
  if (!list.some((a) => a.code === next.acc)) next.acc = list[0]?.code ?? ''
  if (next.kind !== form.kind) next.where = next.kind === 'rev' ? ALL_REGIONS : ALL_DEPARTMENTS
  return next
}

export function newForm(accounts: Accounts): Form {
  const blank: Form = {
    kind: 'cost',
    costType: 'all',
    fn: 'S&M',
    acc: '',
    where: ALL_DEPARTMENTS,
    pick: false,
    from: 0,
    to: 0,
    picked: [],
    type: 'increase',
    unit: 'eur',
    amount: '',
    spread: 'perMonth',
    target: 1,
    comment: '',
  }
  return updateForm(blank, {}, accounts)
}

const range = (from: number, to: number) => (to < from ? [] : Array.from({ length: to - from + 1 }, (_, i) => from + i))
const sorted = (months: number[]) => [...months].sort((a, b) => a - b)
const isRange = (months: number[]) => months.length > 0 && months[months.length - 1] - months[0] === months.length - 1

export const formMonths = (form: Form): number[] => (form.pick ? sorted(form.picked) : range(form.from, form.to))

/** The form filled with a saved adjustment, for editing it. */
export function formOf(a: Adjustment, accounts: Accounts): Form {
  const account = accounts.find((x) => x.code === a.acc)
  const kind: Kind = account?.kind === 'rev' ? 'rev' : 'cost'
  const months = sorted(a.months)
  return {
    kind,
    costType: 'all',
    fn: account?.function ?? '',
    acc: a.acc,
    where: a.where === 'All' ? (kind === 'rev' ? ALL_REGIONS : ALL_DEPARTMENTS) : (a.where ?? ''),
    pick: !isRange(months),
    from: months[0],
    to: months[months.length - 1],
    picked: months,
    type: a.type,
    unit: a.unit ?? 'eur',
    amount: String(a.amount),
    spread: a.spread ?? 'perMonth',
    target: a.target ?? 0,
    comment: a.comment,
  }
}

const usesPercent = (form: Form) => form.type !== 'replace' && form.unit === 'pct'

/** The typed amount, to the cent (what the database keeps); "25,000" is twenty-five thousand and "2,5" two and a half. */
export function amountOf(form: Form): number | null {
  const text = form.amount.replace(/\s/g, '')
  const plain = /^\d{1,3}(,\d{3})+(\.\d+)?$/.test(text) ? text.replace(/,/g, '') : text
  const v = checkInput(plain, 0, usesPercent(form) ? 1_000 : 1_000_000_000)
  return v === null ? null : Math.round(v * 100) / 100
}

export const MESSAGES = {
  months: 'Pick at least one month.',
  amount: 'Enter an amount above zero.',
  value: 'Enter the new value (zero or more).',
  target: 'The target month cannot be one of the months you move from.',
  comment: 'Add a reason. Every adjustment needs one.',
}

/** What stops the numbers from being previewed (no month, no amount, a bad shift target). */
function inputProblems(form: Form): string[] {
  const months = formMonths(form)
  const amount = amountOf(form)
  const out: string[] = []
  if (months.length === 0) out.push(MESSAGES.months)
  if (form.type === 'replace') {
    if (amount === null) out.push(MESSAGES.value)
  } else if (amount === null || amount <= 0) {
    out.push(MESSAGES.amount)
  }
  if (form.type === 'shift' && months.includes(form.target)) out.push(MESSAGES.target)
  return out
}

/** Everything that stops saving, in the order of the five steps. The server adds "below zero" and the replace conflict. */
export function problems(form: Form): string[] {
  return form.comment.trim() ? inputProblems(form) : [...inputProblems(form), MESSAGES.comment]
}

/** The adjustment the form describes, or null while it cannot be calculated. The preview does not wait for the reason. */
export function candidateOf(form: Form, id: number, editing?: Adjustment): Adjustment | null {
  const amount = amountOf(form)
  if (!form.acc || amount === null || inputProblems(form).length > 0) return null
  const euroChange = (form.type === 'increase' || form.type === 'decrease') && form.unit === 'eur'
  return {
    id,
    acc: form.acc,
    months: formMonths(form),
    type: form.type,
    unit: form.type === 'replace' ? 'eur' : form.unit,
    amount,
    spread: euroChange ? form.spread : 'perMonth',
    target: form.type === 'shift' ? form.target : 0,
    where: form.where,
    comment: form.comment.trim().slice(0, 300) || '(no reason yet)',
    source: editing?.source ?? 'Manual',
    on: editing?.on ?? true,
  }
}

/** The months whose value an adjustment changes: its months, and for a shift also the target. */
export function touched(a: Adjustment): number[] {
  return sorted([...new Set(a.type === 'shift' ? [...a.months, a.target ?? 0] : a.months)])
}

/** For every switched-on adjustment that shares a cell with another one: the months they share. */
export function overlaps(list: Adjustment[]): Map<number, number[]> {
  const on = list.filter((a) => a.on !== false)
  const out = new Map<number, number[]>()
  for (const a of on) {
    const others = on.filter((b) => b !== a && b.acc === a.acc).flatMap(touched)
    const shared = touched(a).filter((m) => others.includes(m))
    if (shared.length > 0) out.set(a.id, shared)
  }
  return out
}

/** The first month that another switched-on "replace" already sets on the same account (two of those contradict each other). */
export function replaceClash(list: Adjustment[], candidate: Adjustment): number | null {
  if (candidate.type !== 'replace') return null
  const taken = list.filter((a) => a.id !== candidate.id && a.on !== false && a.type === 'replace' && a.acc === candidate.acc).flatMap((a) => a.months)
  return sorted(candidate.months).find((m) => taken.includes(m)) ?? null
}

export const clashMessage = (accountName: string, monthEnd: string) =>
  `${accountName}, ${monthLabel(monthEnd)} already has a replace adjustment: edit or delete it first.`

export function monthsText(indexes: number[], months: string[]): string {
  const list = sorted(indexes)
  if (list.length === months.length) return `all ${months.length} months`
  if (list.length > 1 && isRange(list)) return `${monthLabel(months[list[0]])} – ${monthLabel(months[list[list.length - 1]])}`
  return list.map((m) => monthLabel(months[m])).join(', ')
}

/** The change in words: "−5%", "+€5,000 a month", "set to €20,000 a month", "move 20% to Jun 27". */
export function changeText(a: Adjustment, months: string[]): string {
  if (a.type === 'replace') return `set to ${formatEuroFull(a.amount)} a month`
  const size = a.unit === 'pct' ? `${a.amount}%` : `${formatEuroFull(a.amount)} ${a.spread === 'total' ? 'in total' : 'a month'}`
  if (a.type === 'shift') return `move ${size} to ${monthLabel(months[a.target ?? 0])}`
  return `${a.type === 'increase' ? '+' : '−'}${size}`
}

export const accountLabel = (code: string, accounts: Accounts) => `${code} ${accounts.find((a) => a.code === code)?.name ?? ''}`.trim()

/** +€12,500, −€800, €0. */
export function signedEuro(value: number): string {
  if (Math.round(value) === 0) return '€0'
  return `${value > 0 ? '+' : ''}${formatEuroFull(value)}`
}

/** What each switched-on adjustment does to 12 months of EBITDA in the scenario shown: more revenue adds, more cost takes away. */
export function effects(calc: Calc, accounts: Accounts): Map<number, number> {
  const revenue = new Set(accounts.filter((a) => a.kind === 'rev').map((a) => a.code))
  const out = new Map<number, number>()
  for (const [key, entries] of Object.entries(calc.detail.adjustmentCells)) {
    const sign = revenue.has(key.split('|')[0]) ? 1 : -1
    for (const e of entries) out.set(e.id, (out.get(e.id) ?? 0) + sign * e.amount)
  }
  return out
}

/** "Below zero in Mar 27 (Downside)": a later driver change can leave a saved adjustment taking more than there is. */
export function negativeNote(calc: Calc, a: Adjustment, months: string[]): string | null {
  if (a.on === false) return null
  const cells = (calc.negatives ?? []).filter((n) => n.account === a.acc && touched(a).includes(n.month))
  if (cells.length === 0) return null
  const scenarios = [...new Set(cells.map((n) => n.scenarioName))].join(', ')
  const when = monthsText([...new Set(cells.map((n) => n.month))], months)
  return `Below zero in ${when} (${scenarios}). Reduce or switch off an adjustment of this account.`
}

export const nextId = (list: Adjustment[]) => list.reduce((max, a) => Math.max(max, a.id), 0) + 1

/** A new adjustment goes to the top; an edited one stays where it was. */
export function saveAdjustment(list: Adjustment[], a: Adjustment): Adjustment[] {
  return list.some((x) => x.id === a.id) ? list.map((x) => (x.id === a.id ? a : x)) : [a, ...list]
}

/** Puts a deleted adjustment back where it was. */
export function restoreAdjustment(list: Adjustment[], a: Adjustment, index: number): Adjustment[] {
  const id = list.some((x) => x.id === a.id) ? nextId(list) : a.id // the number may have been used again in the meantime
  return [...list.slice(0, index), { ...a, id }, ...list.slice(index)]
}

/** The preview table: € thousands with one decimal, so that a change of a few hundred euro is still visible. */
export function previewCell(value: number): string {
  const tenths = Math.round(value / 100) / 10
  if (tenths === 0) return '0.0'
  const [whole, part] = Math.abs(tenths).toFixed(1).split('.')
  return `${tenths < 0 ? '−' : ''}${formatInteger(Number(whole))}.${part}`
}
