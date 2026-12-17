import { describe, expect, it } from 'vitest'
import { amount, countChange, esc, money, percent, percentChange, scale } from './format'

describe('format', () => {
  it('writes money in millions and thousands', () => {
    expect(money(29_790_350)).toBe('€29.8M')
    expect(money(2_807_334)).toBe('€2.8M')
    expect(money(292_416)).toBe('€292k')
    expect(money(-1_500_000)).toBe('−€1.5M')
  })
  it('groups amounts with two decimals', () => {
    expect(amount(9144.52)).toBe('9,144.52')
    expect(amount(1234567.5)).toBe('1,234,567.50')
  })
  it('writes changes with a sign, using the typographic minus for a fall', () => {
    expect(percentChange(123, 100)).toEqual({ text: '+23%', down: false })
    expect(percentChange(97, 100)).toEqual({ text: '−3%', down: true })
    expect(countChange(183, 159)).toEqual({ text: '+24', down: false })
    expect(countChange(140, 142)).toEqual({ text: '−2', down: true })
  })
  it('writes a share as a whole percent', () => {
    expect(percent(0.95)).toBe('95%')
  })
  it('escapes text that goes into HTML', () => {
    expect(esc('Rent & <Facilities> "x"')).toBe('Rent &amp; &lt;Facilities&gt; &quot;x&quot;')
  })
  it('scales a value into a range, and a flat series to the middle', () => {
    expect(scale(5, 0, 10, 40, 74)).toBe(57)
    expect(scale(0, 0, 10, 40, 74)).toBe(40)
    expect(scale(7, 7, 7, 40, 74)).toBe(57)
  })
})
