import { describe, expect, it } from 'vitest'
import { dayLabel, formatEuroFull, formatEuroShort, formatMonth, formatInteger, formatPercent, formatPoints, formatSignedEuroShort, formatSignedPercent, formatThousands, monthLabel } from './format'

describe('formats', () => {
  it('short euro amounts', () => {
    expect(formatEuroShort(36_240_000)).toBe('€36.2M')
    expect(formatEuroShort(2_727_712.59)).toBe('€2.7M')
    expect(formatEuroShort(410_400)).toBe('€410K')
    expect(formatEuroShort(950)).toBe('€950')
    expect(formatEuroShort(-1_677_131)).toBe('−€1.7M')
  })
  it('full euro amounts use English separators', () => {
    expect(formatEuroFull(2_727_712.59)).toBe('€2,727,713')
    expect(formatEuroFull(-1200)).toBe('−€1,200')
  })
  it('months', () => {
    expect(formatMonth('2026-11')).toBe('Nov 26')
    expect(formatMonth('2027-01')).toBe('Jan 27')
    expect(formatMonth('nonsense')).toBe('nonsense')
  })
})

describe('changes and labels', () => {
  it('writes a signed change with a true minus', () => {
    expect(formatSignedEuroShort(1_240_000)).toBe('+€1.2M')
    expect(formatSignedEuroShort(-410_000)).toBe('−€410K')
    expect(formatSignedEuroShort(0)).toBe('€0')
    expect(formatSignedPercent(4.123)).toBe('+4.1%')
    expect(formatSignedPercent(-0.84)).toBe('−0.8%')
    expect(formatSignedPercent(0.01)).toBe('0.0%')
    expect(formatPoints(-1.24)).toBe('−1.2pp')
    expect(formatPoints(0.02)).toBe('0.0pp')
  })

  it('writes table cells in thousands with separators', () => {
    expect(formatThousands(41_380_400)).toBe('41,380')
    expect(formatThousands(-2_600)).toBe('−3')
    expect(formatThousands(0)).toBe('0')
    expect(formatPercent(-12.46)).toBe('−12.5%')
    expect(formatPercent(0)).toBe('0.0%')
    expect(formatInteger(1234.5)).toBe('1,235')
  })

  it('labels months from the dates, nothing typed', () => {
    expect(monthLabel('2026-12-31')).toBe('Dec 26')
  })
})

describe('small fixes after the 4.7 click test', () => {
  it('writes September as Sep in a date', () => {
    expect(dayLabel(new Date('2026-09-03T06:00:00Z'))).toBe('3 Sep 2026')
    expect(dayLabel(new Date('2026-12-31T23:30:00Z'))).toBe('31 Dec 2026')
  })

  it('never prints a minus in front of zero', () => {
    expect(formatInteger(-0.4)).toBe('0')
    expect(formatEuroFull(-0.4)).toBe('€0')
    expect(formatEuroShort(-0.4)).toBe('€0')
    expect(formatInteger(-0.6)).toBe('−1')
  })
})

