// The phone layout must use Forecast Studio's rule, must sit inside ONE media query, and must leave a laptop untouched.
import { afterEach, describe, expect, it, vi } from 'vitest'
import phoneSource from './styles/phone.css?raw'
import baseSource from './styles/base.css?raw'
import studioHook from '../../forecast-studio/web/src/shell/useIsMobile.ts?raw'
import studioMobile from '../../forecast-studio/web/src/mobile.css?raw'
import { PHONE_QUERY, isPhone, isTouch } from './phone'

const strip = (text: string) => text.replace(/\r\n/g, '\n').replace(/\/\*[\s\S]*?\*\//g, '')
const phoneCss = strip(phoneSource)

/** The text inside the braces that follow `start` (which ends with the opening brace), and what is left of the text without it. */
function block(text: string, start: string): { inner: string; rest: string } {
  const at = text.indexOf(start)
  if (at < 0) throw new Error(`no ${start}`)
  let depth = 1
  let i = at + start.length
  for (; i < text.length && depth > 0; i++) depth += text[i] === '{' ? 1 : text[i] === '}' ? -1 : 0
  return { inner: text.slice(at + start.length, i - 1), rest: text.slice(0, at) + text.slice(i) }
}

describe('the phone rule', () => {
  it('is the same text as Forecast Studio uses (its code and its stylesheet)', () => {
    const hook = studioHook
    const mobile = strip(studioMobile)
    expect(hook).toContain('(max-width:${MOBILE_MAX}px), (max-height:500px) and (pointer:coarse)')
    expect(hook).toMatch(/MOBILE_MAX\s*=\s*767/)
    expect(PHONE_QUERY).toBe('(max-width:767px), (max-height:500px) and (pointer:coarse)')
    expect(mobile).toContain(`@media ${PHONE_QUERY}{`)
  })

  it('is the query of phone.css, which has that one media query and nothing outside it', () => {
    expect(phoneCss.split('@media (max-width').length - 1).toBe(1)
    expect(phoneCss).toContain(`@media ${PHONE_QUERY}{`)
    const { rest } = block(phoneCss, `@media ${PHONE_QUERY}{`)
    expect(rest.trim()).toBe('')
  })

  it('leaves a laptop alone: no other stylesheet has a size or touch query (only reduced motion)', () => {
    const others = Object.entries(import.meta.glob<string>(['./styles/*.css', '!./styles/phone.css'], { query: '?raw', import: 'default', eager: true }))
    expect(others.length).toBeGreaterThan(4)
    for (const [, text] of others) {
      for (const query of strip(text).match(/@media[^{]*/g) ?? []) expect(query).toBe('@media(prefers-reduced-motion:reduce)')
    }
  })

  it('keeps iOS from enlarging the text when the phone is turned sideways, as Forecast Studio does', () => {
    expect(strip(baseSource)).toMatch(/html\{[^}]*-webkit-text-size-adjust:100%;text-size-adjust:100%/)
  })

  it('hides the upright diagram outside the phone rule and shows only one diagram inside it', () => {
    const data = strip(Object.values(import.meta.glob<string>('./styles/data.css', { query: '?raw', import: 'default', eager: true }))[0])
    expect(data).toContain('#dia-phone{display:none}')
    expect(phoneCss).toMatch(/@media \(orientation:portrait\)\{\s*#dia\{display:none\}\s*#dia-phone\{display:block/)
  })
})

describe('the phone checks in code', () => {
  afterEach(() => vi.unstubAllGlobals())
  const stub = (matching: string[]) => vi.stubGlobal('matchMedia', (q: string) => ({ matches: matching.includes(q) }))

  it('isPhone asks for the phone rule, isTouch for a coarse pointer', () => {
    stub([PHONE_QUERY])
    expect(isPhone()).toBe(true)
    expect(isTouch()).toBe(false)
    stub(['(pointer: coarse)'])
    expect(isPhone()).toBe(false)
    expect(isTouch()).toBe(true)
  })
})
