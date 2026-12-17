import { describe, expect, it } from 'vitest'
import type { Adjustment, Calc, Context } from '../api/types'
import { cellEffects } from '../pl/model'
import {
  accountsFor,
  ALL_DEPARTMENTS,
  ALL_REGIONS,
  amountOf,
  candidateOf,
  changeText,
  clashMessage,
  effects,
  formOf,
  functionsFor,
  MESSAGES,
  monthsText,
  negativeNote,
  newForm,
  nextId,
  overlaps,
  previewCell,
  problems,
  replaceClash,
  restoreAdjustment,
  saveAdjustment,
  signedEuro,
  updateForm,
  type Form,
} from './model'

const accounts: Context['dims']['accounts'] = [
  { code: '4010', name: 'Subscription Revenue', kind: 'rev', function: null },
  { code: '5010', name: 'Hosting', kind: 'np', function: 'COGS' },
  { code: '5020', name: 'Support Salaries', kind: 'pay', function: 'COGS' },
  { code: '6040', name: 'Marketing Programs', kind: 'np', function: 'S&M' },
  { code: '6010', name: 'Sales Salaries', kind: 'pay', function: 'S&M' },
  { code: '6220', name: 'Rent', kind: 'np', function: 'G&A' },
]
const months = ['2026-12-31', ...Array.from({ length: 11 }, (_, i) => `2027-${String(i + 1).padStart(2, '0')}-28`)]

const adj = (over: Partial<Adjustment> = {}): Adjustment => ({
  id: 1,
  acc: '6040',
  months: [3],
  type: 'increase',
  unit: 'eur',
  amount: 100,
  spread: 'perMonth',
  target: 0,
  where: ALL_DEPARTMENTS,
  comment: 'c',
  source: 'Manual',
  on: true,
  ...over,
})
const filled = (over: Partial<Form> = {}): Form => ({ ...newForm(accounts), amount: '5', comment: 'because', ...over })

describe('step 1: cost type, function, account (FS-27)', () => {
  it('narrows the account list at every choice', () => {
    expect(functionsFor(accounts, 'all').map((f) => f.id)).toEqual(['COGS', 'S&M', 'G&A'])
    expect(functionsFor(accounts, 'pay').map((f) => f.id)).toEqual(['COGS', 'S&M'])
    expect(accountsFor(accounts, 'cost', 'all', 'S&M').map((a) => a.code)).toEqual(['6040', '6010'])
    expect(accountsFor(accounts, 'cost', 'pay', 'S&M').map((a) => a.code)).toEqual(['6010'])
    expect(accountsFor(accounts, 'rev', 'all', '').map((a) => a.code)).toEqual(['4010'])
  })

  it('keeps the account and "Where" valid when an earlier choice changes', () => {
    const start = newForm(accounts)
    expect([start.fn, start.acc, start.where]).toEqual(['S&M', '6040', ALL_DEPARTMENTS])
    const rent = updateForm(start, { fn: 'G&A' }, accounts)
    expect(rent.acc).toBe('6220')
    const payroll = updateForm(rent, { costType: 'pay' }, accounts) // G&A has no payroll account here
    expect([payroll.fn, payroll.acc]).toEqual(['COGS', '5020'])
    const revenue = updateForm(payroll, { kind: 'rev' }, accounts)
    expect([revenue.acc, revenue.where]).toEqual(['4010', ALL_REGIONS])
    expect(updateForm(revenue, { where: 'DACH' }, accounts).where).toBe('DACH')
  })
})

describe('what cannot be saved (FS-29)', () => {
  it('names each of the five problems the form can see', () => {
    expect(problems(filled())).toEqual([])
    expect(problems(filled({ pick: true, picked: [] }))).toEqual([MESSAGES.months])
    for (const amount of ['', '0', '-5', 'abc']) expect(problems(filled({ amount }))).toEqual([MESSAGES.amount])
    expect(problems(filled({ comment: '  ' }))).toEqual([MESSAGES.comment])
    expect(problems(filled({ type: 'shift', from: 2, to: 4, target: 3 }))).toEqual([MESSAGES.target])
    expect(problems(filled({ type: 'replace', amount: '0' }))).toEqual([]) // setting a month to nothing is allowed
    expect(problems(filled({ type: 'replace', amount: '' }))).toEqual([MESSAGES.value])
    expect(problems(filled({ pick: true, picked: [], amount: '', comment: '' }))).toEqual([MESSAGES.months, MESSAGES.amount, MESSAGES.comment])
  })

  it('refuses a second "replace" on the same account and month, and only that', () => {
    const first = adj({ type: 'replace', months: [2, 3] })
    expect(replaceClash([first], adj({ id: 2, type: 'replace', months: [4, 3] }))).toBe(3)
    expect(replaceClash([first], adj({ type: 'replace', months: [3] }))).toBeNull() // editing itself
    expect(replaceClash([first], adj({ id: 2, type: 'replace', months: [4] }))).toBeNull()
    expect(replaceClash([first], adj({ id: 2, acc: '6220', type: 'replace' }))).toBeNull()
    expect(replaceClash([first], adj({ id: 2, type: 'increase' }))).toBeNull()
    expect(replaceClash([{ ...first, on: false }], adj({ id: 2, type: 'replace' }))).toBeNull()
    expect(clashMessage('Marketing Programs', '2027-03-31')).toBe('Marketing Programs, Mar 27 already has a replace adjustment: edit or delete it first.')
  })
})

describe('the form and the adjustment it describes (FS-28)', () => {
  it('takes a range or picked months', () => {
    expect(candidateOf(filled({ from: 1, to: 3 }), 7)?.months).toEqual([1, 2, 3])
    expect(candidateOf(filled({ pick: true, picked: [9, 2] }), 7)?.months).toEqual([2, 9])
  })

  it('keeps only what the type uses', () => {
    const total = candidateOf(filled({ spread: 'total' }), 7)
    expect(total).toMatchObject({ id: 7, unit: 'eur', spread: 'total', target: 0, comment: 'because', source: 'Manual', on: true })
    expect(candidateOf(filled({ unit: 'pct', spread: 'total' }), 7)).toMatchObject({ unit: 'pct', spread: 'perMonth' })
    expect(candidateOf(filled({ type: 'replace', unit: 'pct', amount: '2500' }), 7)).toMatchObject({ unit: 'eur', amount: 2500, spread: 'perMonth' })
    expect(candidateOf(filled({ type: 'shift', spread: 'total', target: 6 }), 7)).toMatchObject({ target: 6, spread: 'perMonth' })
  })

  it('previews before the reason is typed, but not without months or amount', () => {
    expect(candidateOf(filled({ comment: '' }), 7)?.comment).toBe('(no reason yet)')
    expect(candidateOf(filled({ amount: '' }), 7)).toBeNull()
  })

  it('reads the amount as typed, to the cent', () => {
    expect(amountOf(filled({ amount: '25,000' }))).toBe(25000)
    expect(amountOf(filled({ amount: '1,234,567.891' }))).toBe(1234567.89)
    expect(amountOf(filled({ amount: '2,5', unit: 'pct' }))).toBe(2.5)
    expect(amountOf(filled({ amount: '25 000' }))).toBe(25000)
    expect(amountOf(filled({ amount: '1500', unit: 'pct' }))).toBeNull() // over 1,000%
  })

  it('refills the form for editing and gives the same adjustment back', () => {
    for (const a of [
      adj({ months: [1, 2, 3], spread: 'total', where: 'Marketing' }),
      adj({ months: [0, 5], type: 'shift', unit: 'pct', amount: 20, target: 8, source: 'AI', on: false }),
      adj({ acc: '4010', type: 'replace', amount: 0, where: 'DACH' }),
    ]) {
      expect(candidateOf(formOf(a, accounts), a.id, a)).toEqual(a)
    }
  })
})

describe('the list', () => {
  it('describes an adjustment in words', () => {
    expect(changeText(adj({ type: 'decrease', unit: 'pct', amount: 5 }), months)).toBe('−5%')
    expect(changeText(adj({ amount: 5000 }), months)).toBe('+€5,000 a month')
    expect(changeText(adj({ amount: 15000, spread: 'total' }), months)).toBe('+€15,000 in total')
    expect(changeText(adj({ type: 'replace', amount: 20000 }), months)).toBe('set to €20,000 a month')
    expect(changeText(adj({ type: 'shift', unit: 'pct', amount: 20, target: 6 }), months)).toBe('move 20% to Jun 27')
    expect(monthsText([1, 2, 3], months)).toBe('Jan 27 – Mar 27')
    expect(monthsText([3, 1], months)).toBe('Jan 27, Mar 27')
    expect(monthsText(months.map((_, i) => i), months)).toBe('all 12 months')
  })

  it('finds overlaps in the same account, a shift target included, switched-off ones left out', () => {
    const list = [adj({ id: 1, months: [3, 4] }), adj({ id: 2, type: 'shift', months: [0], target: 4 }), adj({ id: 3, acc: '6220' })]
    expect([...overlaps(list)]).toEqual([
      [1, [4]],
      [2, [4]],
    ])
    expect(overlaps([list[0], { ...list[1], on: false }]).size).toBe(0)
  })

  it('reads the EBITDA effect of each one from the engine cells: revenue adds, cost takes away', () => {
    const calc = {
      detail: {
        adjustmentCells: { '4010|0': [{ id: 1, amount: 100 }], '4010|1': [{ id: 1, amount: 50 }], '6040|0': [{ id: 2, amount: 30 }, { id: 3, amount: -10 }] },
      },
    } as unknown as Calc
    expect([...effects(calc, accounts)]).toEqual([
      [1, 150],
      [2, -30],
      [3, 10],
    ])
    expect(signedEuro(150)).toBe('+€150')
    expect(signedEuro(-12500)).toBe('−€12,500')
    expect(signedEuro(0.2)).toBe('€0')
    expect(previewCell(500)).toBe('0.5')
    expect(previewCell(-1234567)).toBe('−1,234.6')
  })

  it('warns on a saved adjustment that now takes its line below zero', () => {
    const calc = { negatives: [{ scenario: 'down', scenarioName: 'Downside', account: '6040', month: 3 }] } as unknown as Calc
    expect(negativeNote(calc, adj(), months)).toBe('Below zero in Mar 27 (Downside). Reduce or switch off an adjustment of this account.')
    expect(negativeNote(calc, adj({ months: [4] }), months)).toBeNull()
    expect(negativeNote(calc, adj({ on: false }), months)).toBeNull()
    expect(negativeNote({} as Calc, adj(), months)).toBeNull() // an older API without the field
  })

  it('adds on top, edits in place, and undo puts a deleted one back where it was', () => {
    const list = [adj({ id: 2 }), adj({ id: 1 })]
    expect(nextId(list)).toBe(3)
    expect(saveAdjustment(list, adj({ id: 3 })).map((a) => a.id)).toEqual([3, 2, 1])
    expect(saveAdjustment(list, adj({ id: 1, amount: 9 })).map((a) => a.amount)).toEqual([100, 9])
    expect(restoreAdjustment([list[1]], list[0], 0)).toEqual(list)
    expect(restoreAdjustment([adj({ id: 2, amount: 7 })], list[0], 0).map((a) => a.id)).toEqual([3, 2]) // the number was used again
  })

  it('shows in a P&L cell the adjustments of its account, and in the Revenue total those of all revenue accounts', () => {
    const cells = { '4010|2': [{ id: 1, amount: 100 }], '6040|2': [{ id: 2, amount: 5 }] }
    expect(cellEffects(cells, '6040', 2, accounts)).toEqual([{ account: '6040', id: 2, amount: 5 }])
    expect(cellEffects(cells, 'rev', 2, accounts)).toEqual([{ account: '4010', id: 1, amount: 100 }])
    expect(cellEffects(cells, 'rev', 3, accounts)).toEqual([])
  })
})
