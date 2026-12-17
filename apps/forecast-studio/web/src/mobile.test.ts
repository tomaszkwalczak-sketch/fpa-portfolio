import { describe, expect, it } from 'vitest'
import mobileSource from './mobile.css?raw'
import stylesheet from './styles.css?raw'
import { LANDSCAPE_QUERY, MOBILE_MAX, PHONE_QUERY } from './shell/useIsMobile'

const mobile = mobileSource.replace(/\r\n/g, '\n').replace(/\/\*[\s\S]*?\*\//g, '')
const styles = stylesheet.replace(/\r\n/g, '\n')

/** The text inside the braces that follow `start` (which ends with the opening brace). */
function block(text: string, start: string): { inner: string; rest: string } {
  const at = text.indexOf(start)
  if (at < 0) throw new Error(`no ${start}`)
  let depth = 1
  let i = at + start.length
  for (; i < text.length && depth > 0; i++) depth += text[i] === '{' ? 1 : text[i] === '}' ? -1 : 0
  return { inner: text.slice(at + start.length, i - 1), rest: text.slice(0, at) + text.slice(i) }
}

describe('the phone stylesheet', () => {
  const phone = `@media ${PHONE_QUERY}{`
  const sideways = '@media (orientation:landscape) and (max-height:500px) and (pointer:coarse){'

  it('has two media queries, a phone held either way and a phone held sideways, and the code uses the same text', () => {
    expect(mobile.split('@media').length - 1).toBe(2)
    expect(mobile).toContain(phone)
    expect(mobile).toContain(sideways)
    expect(PHONE_QUERY).toBe(`(max-width:${MOBILE_MAX}px), (max-height:500px) and (pointer:coarse)`)
  })

  it('the sideways query stays inside the phone query: a touch screen no taller than 500 px, and the code agrees', () => {
    expect(PHONE_QUERY).toContain('(max-height:500px) and (pointer:coarse)')
    expect(LANDSCAPE_QUERY).toContain('(max-height:500px) and (pointer:coarse)')
    expect(sideways).toContain('(max-height:500px) and (pointer:coarse)')
  })

  it('leaves a laptop alone: outside the media queries it only hides the parts that exist for a phone, or lets two wrappers dissolve', () => {
    const outside = block(block(mobile, phone).rest, sideways).rest.replace(/\s+/g, ' ').trim()
    expect(outside).toBe('.tabbar,.scrim,.fold,.grab{display:none} .ckbtns{display:contents}')
  })

  it('stops iOS from enlarging text on its own (a phone turned sideways)', () => {
    expect(styles).toMatch(/html\{[^}]*-webkit-text-size-adjust:100%;text-size-adjust:100%/)
  })

  it('keeps the blur of the top bar off every phone: a blur makes the bar the frame of the sheets that open from it', () => {
    const rule = styles.split('\n').find((l) => l.includes('backdrop-filter:blur'))
    expect(rule).toBeDefined()
    expect(rule).toContain('(min-width:768px) and (min-height:501px)')
    expect(rule).toContain('(min-width:768px) and (pointer:fine)')
  })

  it('uses only colours and sizes that exist: every var(--x) is a token of styles.css or is defined in the phone sheet itself', () => {
    const defined = new Set([...styles.matchAll(/--([\w-]+):/g), ...mobile.matchAll(/--([\w-]+):/g)].map((m) => m[1]))
    const used = [...mobile.matchAll(/var\(--([\w-]+)/g)].map((m) => m[1])
    expect(used.length).toBeGreaterThan(20)
    expect(used.filter((u) => !defined.has(u))).toEqual([])
  })
})
