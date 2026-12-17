// Number and text formatting for the previews. Fixed to en-US so the page reads the same on every device.
const MINUS = '−' // the typographic minus the mockup uses

const grouped = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** 29790350 -> "€29.8M"; 292416 -> "€292k" */
export function money(value: number): string {
  const abs = Math.abs(value)
  const sign = value < 0 ? MINUS : ''
  if (abs >= 1e6) return `${sign}€${(abs / 1e6).toFixed(1)}M`
  return `${sign}€${Math.round(abs / 1e3)}k`
}

/** 9144.52 -> "9,144.52" */
export function amount(value: number): string {
  return grouped.format(value)
}

export interface Delta {
  text: string
  down: boolean
}

/** Change of `now` against `before` in whole percent: "+23%" or "−3%". */
export function percentChange(now: number, before: number): Delta {
  const change = Math.round((now / before - 1) * 100)
  return { text: `${change < 0 ? MINUS : '+'}${Math.abs(change)}%`, down: change < 0 }
}

/** Change in a count: "+24" or "−3". */
export function countChange(now: number, before: number): Delta {
  const change = Math.round(now - before)
  return { text: `${change < 0 ? MINUS : '+'}${Math.abs(change)}`, down: change < 0 }
}

/** 0.95 -> "95%" */
export function percent(value: number): string {
  return `${Math.round(value * 100)}%`
}

/** Escapes text that goes into an HTML string. */
export function esc(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

/** Maps `value` from the range [lo, hi] to [outLo, outHi]; a flat range maps to the middle. */
export function scale(value: number, lo: number, hi: number, outLo: number, outHi: number): number {
  if (hi === lo) return (outLo + outHi) / 2
  return outLo + ((value - lo) / (hi - lo)) * (outHi - outLo)
}
