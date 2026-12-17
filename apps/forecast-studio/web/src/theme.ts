// Colour mode: "dark" (the default, whatever the device says), "light", or "system" (shown as "Auto": follow the device). The choice is kept in localStorage and put on <html data-mode> before the first
// paint by public/theme-init.js (same key). The stylesheet holds the colours; charts read them with paint() and redraw when the mode changes.
import { useSyncExternalStore } from 'react'

export type Mode = 'system' | 'light' | 'dark'
export type Resolved = 'light' | 'dark'

export const MODE_KEY = 'fs.theme'
/** A first visit is dark, whatever the device prefers. */
export const DEFAULT_MODE: Mode = 'dark'
const ORDER: Mode[] = ['dark', 'light', 'system']

/** What is stored becomes a mode; anything else (nothing, an old or damaged value) means the default, dark. */
export const parseMode = (value: string | null | undefined): Mode => (value === 'light' || value === 'dark' || value === 'system' ? value : DEFAULT_MODE)

/** The mode the toggle shows after a click: dark → light → auto (system) → dark. */
export const nextMode = (mode: Mode): Mode => ORDER[(ORDER.indexOf(mode) + 1) % ORDER.length]

export const resolveMode = (mode: Mode, systemDark: boolean): Resolved => (mode === 'system' ? (systemDark ? 'dark' : 'light') : mode)

/** The words on the button: what is on now and what a click does. */
export function modeLabel(mode: Mode): string {
  if (mode === 'system') return 'Auto: follows your device. Click for dark.'
  return `Colour mode: ${mode}. Click for ${nextMode(mode) === 'system' ? 'auto (follows your device)' : nextMode(mode)}.`
}

/** The short name of a mode on the screen: the choice in the phone menu says "Auto" where the code says "system". */
export const modeName = (mode: Mode): string => (mode === 'system' ? 'Auto' : mode === 'light' ? 'Light' : 'Dark')

const query = () => (typeof window === 'undefined' || !window.matchMedia ? null : window.matchMedia('(prefers-color-scheme: dark)'))

function stored(): Mode {
  try {
    return parseMode(window.localStorage.getItem(MODE_KEY))
  } catch {
    return DEFAULT_MODE
  }
}

let current: Mode = typeof window === 'undefined' ? DEFAULT_MODE : stored()
const listeners = new Set<() => void>()
const emit = () => listeners.forEach((l) => l())

/** Puts the mode on <html> and keeps it; a blocked storage only means the choice is not kept. */
export function setMode(mode: Mode): void {
  current = mode
  document.documentElement.setAttribute('data-mode', mode)
  try {
    window.localStorage.setItem(MODE_KEY, mode) // every choice is kept, the default one too
  } catch {
    /* not kept */
  }
  emit()
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  const media = query()
  media?.addEventListener('change', listener) // the device switched while the mode is "system"
  return () => {
    listeners.delete(listener)
    media?.removeEventListener('change', listener)
  }
}

const systemDark = () => query()?.matches ?? false

export function useTheme(): { mode: Mode; resolved: Resolved; cycle: () => void } {
  const mode = useSyncExternalStore(subscribe, () => current, () => DEFAULT_MODE)
  const dark = useSyncExternalStore(subscribe, systemDark, () => false)
  return { mode, resolved: resolveMode(mode, dark), cycle: () => setMode(nextMode(mode)) }
}

/** A colour as written in styles.css (#rgb, #rrggbb, rgb(r g b / a) or rgba(r, g, b, a)) as [r, g, b, a]; null if it is none of these. */
export function parseColour(text: string): [number, number, number, number] | null {
  const t = text.trim().toLowerCase()
  const hex = /^#([0-9a-f]{3}|[0-9a-f]{6})$/.exec(t)
  if (hex) {
    const h = hex[1].length === 3 ? [...hex[1]].map((c) => c + c).join('') : hex[1]
    return [parseInt(h.slice(0, 2), 16), parseInt(h.slice(2, 4), 16), parseInt(h.slice(4, 6), 16), 1]
  }
  const fn = /^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)(?:\s*[,/]\s*([\d.]+))?\s*\)$/.exec(t)
  if (fn) return [Number(fn[1]), Number(fn[2]), Number(fn[3]), fn[4] === undefined ? 1 : Number(fn[4])]
  return null
}

/** A colour for a canvas: "var(--x)" is read from the stylesheet as it is now (and written as rgba(), which the chart library reads);
 *  any other text is returned as it is. (ECharts draws on a canvas, which cannot use CSS variables itself.) */
export function paint(colour: string): string {
  const m = /^var\((--[\w-]+)\)$/.exec(colour)
  if (!m || typeof document === 'undefined') return colour
  const raw = getComputedStyle(document.documentElement).getPropertyValue(m[1]).trim()
  const rgba = parseColour(raw)
  return rgba ? `rgba(${rgba[0]}, ${rgba[1]}, ${rgba[2]}, ${rgba[3]})` : raw || colour
}
