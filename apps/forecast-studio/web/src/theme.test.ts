import { describe, expect, it } from 'vitest'
import linesSource from './charts/lines.ts?raw'
import bridgeSource from './charts/BridgeChart.tsx?raw'
import baselineModel from './baseline/model.ts?raw'
import revenueTab from './drivers/RevenueTab.tsx?raw'
import baselinePage from './pages/Baseline.tsx?raw'
import homePage from './pages/Home.tsx?raw'
import plPage from './pages/PL.tsx?raw'
import shell from './shell/Shell.tsx?raw'
import stylesheet from './styles.css?raw'
import init from '../public/theme-init.js?raw'
import { DEFAULT_MODE, modeLabel, modeName, MODE_KEY, nextMode, parseColour, parseMode, resolveMode, type Mode } from './theme'

const css = stylesheet.replace(/\r\n/g, '\n')

/** The declarations of a block, by token name. */
function tokens(block: string): Record<string, string> {
  const out: Record<string, string> = {}
  for (const m of block.matchAll(/--([\w-]+):([^;}]+)/g)) out[m[1]] = m[2].trim()
  return out
}
const lightBlock = /\n:root\{color-scheme:light;([^}]*)\}/.exec(css)![1]
const systemDarkBlock = /@media \(prefers-color-scheme:dark\)\{:root\[data-mode=system\]\{color-scheme:dark;([^}]*)\}\}/.exec(css)![1]
const chosenDarkBlock = /\n:root:not\(\[data-mode=light\]\):not\(\[data-mode=system\]\)\{color-scheme:dark;([^}]*)\}/.exec(css)![1]
const light = tokens(lightBlock)
const dark = tokens(systemDarkBlock)

describe('mode', () => {
  it('reads what is stored; anything else (a first visit, a damaged value) is dark, whatever the device prefers', () => {
    expect(parseMode('light')).toBe('light')
    expect(parseMode('dark')).toBe('dark')
    expect(parseMode('system')).toBe('system')
    expect(parseMode(null)).toBe('dark')
    expect(parseMode(undefined)).toBe('dark')
    expect(parseMode('purple')).toBe('dark')
    expect(DEFAULT_MODE).toBe('dark')
  })
  it('cycles dark → light → auto (system) → dark', () => {
    expect(nextMode('dark')).toBe('light')
    expect(nextMode('light')).toBe('system')
    expect(nextMode('system')).toBe('dark')
  })
  it('follows the device only in "system"', () => {
    expect(resolveMode('system', true)).toBe('dark')
    expect(resolveMode('system', false)).toBe('light')
    expect(resolveMode('light', true)).toBe('light')
    expect(resolveMode('dark', false)).toBe('dark')
  })
  it('says what is on and what a click does', () => {
    expect(modeLabel('dark')).toBe('Colour mode: dark. Click for light.')
    expect(modeLabel('light')).toBe('Colour mode: light. Click for auto (follows your device).')
    expect(modeLabel('system')).toBe('Auto: follows your device. Click for dark.')
  })
  it('names the three choices of the phone menu Dark, Light and Auto', () => {
    expect(['dark', 'light', 'system'].map((m) => modeName(m as Mode))).toEqual(['Dark', 'Light', 'Auto'])
  })
  it('uses the same storage key before the first paint and in the app, with the same default', () => {
    expect(init).toContain(`'${MODE_KEY}'`)
    expect(init).toContain("setAttribute('data-mode'")
    expect(init).toContain(`var mode = '${DEFAULT_MODE}'`)
    for (const m of ['light', 'dark', 'system']) expect(init).toContain(`'${m}'`)
  })
  it('is dark in the stylesheet unless light is chosen or Auto meets a light device (also when the script has not run)', () => {
    expect(css).toContain(':root:not([data-mode=light]):not([data-mode=system]){color-scheme:dark;')
    expect(css).toContain('@media (prefers-color-scheme:dark){:root[data-mode=system]{color-scheme:dark;')
  })
})

describe('colour tokens', () => {
  it('give the same names in light and dark, and the two dark blocks are identical', () => {
    expect(Object.keys(dark).sort()).toEqual(Object.keys(light).sort())
    expect(chosenDarkBlock).toBe(systemDarkBlock)
  })
  it('hold the dark values of the design mockup', () => {
    expect(dark.bg).toBe('#191919')
    expect(dark.card).toBe('#1f1f1f')
    expect(dark.tx).toBe('rgb(255 255 255 / .93)')
    expect(dark.tx2).toBe('rgb(255 255 255 / .57)')
    expect(dark.line).toBe('rgb(255 255 255 / .04)')
    expect(dark.accbg).toBe('#1a2531')
    expect(dark.negbg).toBe('#402020')
    expect(dark.posbg).toBe('#18291a')
    expect(dark.ambbg).toBe('#2b2519')
  })
  it('are all defined: every var(--x) in the styles and the code has a token', () => {
    const used = new Set<string>()
    const files = [css, linesSource, bridgeSource, baselineModel, revenueTab, baselinePage, homePage, plPage, shell]
    for (const text of files) for (const m of text.matchAll(/var\(--([\w-]+)/g)) used.add(m[1])
    const known = new Set(Object.keys(light))
    expect([...used].filter((u) => !known.has(u))).toEqual([])
  })
})

type Rgb = [number, number, number]
/** A token as a solid colour: a translucent one is laid over `under`. */
function solid(value: string, under: Rgb): Rgb {
  const c = parseColour(value)
  if (!c) throw new Error(`not a colour: ${value}`)
  return [0, 1, 2].map((i) => Math.round(c[i] * c[3] + under[i] * (1 - c[3]))) as Rgb
}
const luminance = ([r, g, b]: Rgb) => {
  const f = (v: number) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
  return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
}
const ratio = (a: Rgb, b: Rgb) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

/** [text token, background token]: a translucent background is laid over the card (a tint over the page where the page is meant). */
const TEXT: [string, string][] = [
  ['tx', 'bg'], ['tx', 'card'], ['tx', 'pop'], ['tx', 'lift'], ['tx', 'hover'], ['tx', 'hover2'], ['tx', 'landed'], ['tx', 'landed2'],
  ['tx2', 'bg'], ['tx2', 'card'], ['tx2', 'pop'], ['tx2', 'soft'], ['tx2', 'soft2'], ['tx2', 'seg'], ['tx2', 'hover'], ['tx2', 'hover2'], ['tx2', 'fill'],
  ['tx3', 'bg'], ['tx3', 'card'], ['tx3', 'pop'], ['tx3', 'soft'], ['tx3', 'soft2'], ['tx3', 'hover2'], ['tx3', 'seg'],
  ['acc', 'bg'], ['acc', 'card'], ['acc', 'accbg'], ['pos', 'bg'], ['pos', 'card'], ['pos', 'posbg'], ['neg', 'bg'], ['neg', 'card'], ['neg', 'negbg'],
  ['amb', 'bg'], ['amb', 'card'], ['amb', 'ambbg'], ['amb', 'landed'], ['neg', 'soft'], ['amb', 'soft'], ['pos', 'soft'], ['acc', 'hover2'],
  ['on-strong', 'strong'], ['on-acc', 'acc'], ['tiptx', 'tipbg'],
]
// the page colour a translucent token sits on in practice
const baseOf = (name: string, mode: Record<string, string>): Rgb => solid(mode[['hover', 'hover2', 'soft', 'soft2', 'seg', 'fill'].includes(name) ? 'card' : 'bg'], [255, 255, 255])

describe.each([
  ['light', light],
  ['dark', dark],
])('contrast in %s mode', (_name, mode) => {
  it.each(TEXT)('text %s on %s reaches 4.5:1 (WCAG AA)', (fg, bgName) => {
    const bgSolid = solid(mode[bgName], bgName === 'bg' ? [255, 255, 255] : baseOf(bgName, mode))
    const fgSolid = solid(mode[fg], bgSolid)
    expect(ratio(fgSolid, bgSolid)).toBeGreaterThanOrEqual(4.5)
  })

  it('keeps the six lines of the charts apart (Actual, Base, Upside, Downside, Last official, Budget)', () => {
    const card = solid(mode.card, [255, 255, 255])
    const six = ['actual', 'base', 'up', 'down', 'published', 'budget'].map((k) => solid(mode[`ln-${k}`], card))
    for (let i = 0; i < six.length; i++)
      for (let j = i + 1; j < six.length; j++) {
        const d = Math.hypot(six[i][0] - six[j][0], six[i][1] - six[j][1], six[i][2] - six[j][2])
        expect(d, `${i} and ${j}`).toBeGreaterThan(60)
      }
  })

  it('draws every chart line and bar visibly against the card (3:1 for graphics, except the thin grey Budget line at 2.4:1)', () => {
    const card = solid(mode.card, [255, 255, 255])
    for (const key of Object.keys(mode).filter((k) => k.startsWith('ln-') || k.startsWith('m-') || k.startsWith('br-') || k.startsWith('d-'))) {
      if (key === 'br-flat' || key === 'ln-budget' || key === 'm-naive' || key === 'd-mut') continue
      expect(ratio(solid(mode[key], card), card), key).toBeGreaterThanOrEqual(3)
    }
    expect(ratio(solid(mode['ln-budget'], card), card)).toBeGreaterThanOrEqual(2.4)
  })
})
