import { describe, expect, it } from 'vitest'
import { scenarioPhrase } from '../format'
import { asPlainText } from './copy'

describe('copying the commentary', () => {
  it('keeps what is compared and one bullet a line', () => {
    expect(asPlainText('Base against Budget', ['Revenue is higher.', 'EBITDA is lower.'])).toBe('Base against Budget\n• Revenue is higher.\n• EBITDA is lower.')
  })
})

describe('the name of a scenario in a heading', () => {
  it('adds the word only where the name does not have it', () => {
    expect(scenarioPhrase('Base')).toBe('Base scenario')
    expect(scenarioPhrase('AI scenario 1')).toBe('AI scenario 1')
  })
})
