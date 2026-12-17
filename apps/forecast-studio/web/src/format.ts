// Number and month formats of FORECAST_STUDIO.md section 2. Fixed to English, whatever the browser language is
// (a Polish browser would otherwise print "5,4 mln"; learned in milestone 3.2).
const MINUS = '−'
const full = new Intl.NumberFormat('en-US', { maximumFractionDigits: 0 })
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** The minus sign of a figure, left out when the figure prints as zero (there is no "−0"). */
const minusOf = (value: number) => (Math.round(value) < 0 ? MINUS : '')

/** "3 Sep 2026" from a date, in UTC. Not the browser's British month names, which print "Sept". */
export const dayLabel = (d: Date) => `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`

/** Said wherever a forecast ARR is a headline number: exchange rates move revenue, not ARR (FORECAST_STUDIO.md 4.6). */
export const ARR_RATE_NOTE = 'ARR at the last actual rate'

/** The line under an ARR tile: what the figure is and which exchange rate it uses ("end of forecast · USD at the Nov 26 rate"). */
export const arrRateNote = (lastActualMonth: string) => `end of forecast · USD at the ${monthLabel(lastActualMonth)} rate`

/** Its tooltip: why ARR ignores exchange-rate moves. */
export const ARR_RATE_TIP =
  'ARR is worked out at the last actual EUR/USD rate. Exchange-rate moves change revenue and costs, but not ARR, so its growth shows customers and prices without exchange-rate noise.'

/** Said wherever free cash flow is shown: the app leaves interest out, the database and Power BI count it in. */
export const FCF_POWER_BI = "Power BI's free cash flow includes interest income, so it differs from this by the interest."

/** €36.2M, €410K, €950 (tiles and charts). */
export function formatEuroShort(value: number): string {
  const sign = minusOf(value)
  const abs = Math.abs(value)
  if (abs >= 1_000_000) return `${sign}€${(abs / 1_000_000).toFixed(1)}M`
  if (abs >= 1_000) return `${sign}€${Math.round(abs / 1_000)}K`
  return `${sign}€${Math.round(abs)}`
}

/** €2,727,713 (exact amount, thousand separators). */
export function formatEuroFull(value: number): string {
  return `${minusOf(value)}€${full.format(Math.abs(Math.round(value)))}`
}

/** "2026-11" gives "Nov 26". */
export function formatMonth(yearMonth: string): string {
  const match = /^(\d{4})-(\d{2})$/.exec(yearMonth)
  if (!match) return yearMonth
  const month = Number(match[2])
  if (month < 1 || month > 12) return yearMonth
  return `${MONTHS[month - 1]} ${match[1].slice(2)}`
}

/** €36.2M with the sign always shown for a change: +€1.2M, −€0.4M, €0.0M. */
export function formatSignedEuroShort(value: number): string {
  if (Math.abs(value) < 50) return '€0'
  return `${value > 0 ? '+' : MINUS}${formatEuroShort(Math.abs(value))}`
}

/** 41,380 (a table cell in € thousands, thousand separators). */
export function formatThousands(value: number): string {
  const rounded = Math.round(value / 1_000)
  return `${rounded < 0 ? MINUS : ''}${full.format(Math.abs(rounded))}`
}

export const formatInteger = (value: number) => `${minusOf(value)}${full.format(Math.abs(Math.round(value)))}`

/** 12.5% (one decimal, true minus sign). */
export function formatPercent(value: number, digits = 1): string {
  const text = Math.abs(value).toFixed(digits)
  return `${value < 0 && Number(text) !== 0 ? MINUS : ''}${text}%`
}

/** +4.1%, −0.8%, 0.0% (a change). */
export function formatSignedPercent(value: number, digits = 1): string {
  const text = Math.abs(value).toFixed(digits)
  if (Number(text) === 0) return `${text}%`
  return `${value > 0 ? '+' : MINUS}${text}%`
}

/** +0.4pp, −1.2pp (a change of a margin, in percentage points). */
export function formatPoints(value: number): string {
  const text = Math.abs(value).toFixed(1)
  if (Number(text) === 0) return '0.0pp'
  return `${value > 0 ? '+' : MINUS}${text}pp`
}

/** "2026-12-31" gives "Dec 26". */
export function monthLabel(isoDate: string): string {
  const match = /^(\d{4})-(\d{2})/.exec(isoDate)
  return match ? formatMonth(`${match[1]}-${match[2]}`) : isoDate
}

/** "Base scenario", but "AI scenario 1": its name already says what it is. */
export const scenarioPhrase = (name: string) => (/\bscenario\b/i.test(name) ? name : `${name} scenario`)
