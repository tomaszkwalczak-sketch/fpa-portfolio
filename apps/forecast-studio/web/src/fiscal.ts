// Fiscal quarters of the 24-month timeline (12 actual months, then 12 forecast months). Fiscal year October to September, named after the
// year it ends in (Oct-26 to Sep-27 is FY27); Q1 is October to December, as in rpt.Date. The grouping runs ACROSS the actual/forecast
// boundary: a quarter that holds both actual and forecast months is one group ("FY27 Q1 (2A + 1F)"). A group with fewer than 3 months
// (only at the two edges of the window) says so ("FY26 Q1 (1 of 3 months)"). Same rule as api/app/plview.py fiscal_groups (both are
// tested with the same cases).

export interface FiscalGroup {
  fy: number // 27 for FY27
  q: number // 1 to 4
  positions: number[] // positions on the timeline: 0 to 11 are actual months, 12 to 23 forecast months
  actual: number // how many of its months are actual
  forecast: number // how many are forecast
  name: string // "FY27 Q1"
  mixed: boolean // holds actual and forecast months
  complete: boolean // holds the 3 months of the quarter
  note: string | null // "2A + 1F" when mixed, "1 of 3 months" at a window edge, null for a whole quarter
  label: string // "FY27 Q1", "FY27 Q1 (2A + 1F)" or "FY26 Q1 (1 of 3 months)"
}

/** The fiscal year (two digits) and quarter (1 to 4) of an ISO date such as "2026-12-31". */
export function fiscalOf(isoDate: string): { fy: number; q: number } {
  const year = Number(isoDate.slice(0, 4))
  const month = Number(isoDate.slice(5, 7))
  return { fy: (year + (month >= 10 ? 1 : 0)) % 100, q: Math.floor((((month - 10) % 12) + 12) % 12 / 3) + 1 }
}

/** Groups the 24 months (actual, then forecast) into fiscal quarters, in order. The A and F counts come from the two month lists. */
export function fiscalGroups(actualMonths: string[], forecastMonths: string[]): FiscalGroup[] {
  const all = [...actualMonths, ...forecastMonths]
  const raw: { fy: number; q: number; positions: number[] }[] = []
  all.forEach((month, i) => {
    const { fy, q } = fiscalOf(month)
    const last = raw[raw.length - 1]
    if (last && last.fy === fy && last.q === q) last.positions.push(i)
    else raw.push({ fy, q, positions: [i] })
  })
  return raw.map((g) => {
    const actual = g.positions.filter((i) => i < actualMonths.length).length
    const forecast = g.positions.length - actual
    const name = `FY${String(g.fy).padStart(2, '0')} Q${g.q}`
    const mixed = actual > 0 && forecast > 0
    const complete = g.positions.length === 3
    const note = mixed ? `${actual}A + ${forecast}F` : complete ? null : `${g.positions.length} of 3 months`
    return { ...g, actual, forecast, name, mixed, complete, note, label: note ? `${name} (${note})` : name }
  })
}

/** The fiscal year of a month ("FY27"), for the budget name in the chart legend. */
export function fiscalYearName(isoDate: string): string {
  return `FY${String(fiscalOf(isoDate).fy).padStart(2, '0')}`
}

/** True when the month is the last month of a fiscal quarter (December, March, June, September). */
export function isQuarterEnd(isoDate: string): boolean {
  return Number(isoDate.slice(5, 7)) % 3 === 0
}
