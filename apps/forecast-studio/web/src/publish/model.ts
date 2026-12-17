// The Publish page's words and small sums (FORECAST_STUDIO.md section 5.8). No React here, so it is tested directly.
import type { AccuracyStep, Calc, Check, CompareRow, Totals, WorkflowStatus } from '../api/types'
import { formatInteger, formatPoints, formatThousands, scenarioPhrase } from '../format'
import type { WaterfallBar } from '../scenarios/model'

export const STATUS_CLASS: Record<WorkflowStatus, string> = { Draft: 'amb', Submitted: 'acctx', Approved: 'acctx', Published: 'up' }

export const STEPS: { status: WorkflowStatus; label: string; /** Said in brackets after the label on a laptop; a phone leaves it out. */ detail?: string; tip: string }[] = [
  { status: 'Draft', label: 'Draft', tip: 'You are still working on the forecast. It saves itself and only you can see it.' },
  { status: 'Submitted', label: 'Submitted', tip: 'You say the forecast is ready for review. All checks must pass first.' },
  {
    status: 'Approved',
    label: 'Approved',
    detail: 'you act as CFO',
    tip: 'In a company the CFO approves. In this demo you play that role too. Changing the forecast sends it back to Draft.',
  },
  {
    status: 'Published',
    label: 'Published',
    tip: 'The version is stored in the shared database and Power BI shows it after its next refresh. It cannot be changed any more.',
  },
]

export const stepIndex = (status: WorkflowStatus) => STEPS.findIndex((s) => s.status === status)

const joinNames = (names: readonly string[]) => (names.length <= 1 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`)

/** What goes to Power BI, in two sentences: the one scenario that is published and the ones that are not (4.10h). */
export function publishLine(scenarioNames: readonly string[], selected: string): { you: string; not: string } {
  const others = scenarioNames.filter((n) => n !== selected)
  return {
    you: `You publish: ${scenarioPhrase(selected)}.`,
    not: others.length === 0 ? '' : `${joinNames(others)} ${others.length === 1 ? 'is' : 'are'} not published.`,
  }
}

/** The name the publish window starts with: the scenario that is published, as the page words it ("Upside scenario", "AI scenario 1"). It
 * stays editable and goes through the same text filter. Cut to what the server accepts; the server's own suggestion when there is no name. */
export function suggestedName(scenario: string | undefined, max: number, fallback: string): string {
  const named = scenario?.trim()
  const words = named ? scenarioPhrase(named) : ''
  return words ? words.slice(0, max).trim() : fallback
}

/** The same after publishing. The scenarios that existed then may be gone from the draft now, so the others are not listed. */
export const publishedLine = (scenario: string) =>
  `You published: ${scenarioPhrase(scenario)}. Only this scenario is in Power BI; the other scenarios were not published.`

/** What has to be fixed first, then what needs a comment, then what was commented, then what passed. */
export function orderChecks(checks: Check[]): Check[] {
  const rank = (c: Check) => (c.blocks ? (c.status === 'fail' ? 0 : 1) : c.status === 'pass' && !c.comment ? 3 : 2)
  return [...checks].sort((a, b) => rank(a) - rank(b))
}

export function readiness(checks: Check[]): string {
  const fix = checks.filter((c) => c.blocks && c.status === 'fail').length
  const comment = checks.filter((c) => c.blocks && c.status === 'warning').length
  const parts: string[] = []
  if (fix) parts.push(`${fix} ${fix === 1 ? 'item has' : 'items have'} to be fixed`)
  if (comment) parts.push(`${comment} ${comment === 1 ? 'item needs' : 'items need'} your comment`)
  return parts.length ? `Not ready yet: ${parts.join(' and ')}.` : 'All checks passed.'
}

/** The four figures the page shows for the selected scenario; the server must arrive at the same ones. */
export function shownTotals(calc: Calc): Totals | null {
  const s = calc.scenarios.find((x) => x.id === calc.selected)
  if (!s) return null
  return { revenue: s.kpis.revenue, ebitda: s.kpis.ebitda, closingArr: s.kpis.arrEnd, closingCash: s.kpis.cashEnd }
}

/** Free cash flow in both definitions: the app leaves interest out, the database and Power BI count it in. */
export function freeCashFlows(calc: Calc): { fcf: number; withInterest: number } | null {
  const s = calc.scenarios.find((x) => x.id === calc.selected)
  if (!s) return null
  const interest = (calc.detail.cash.interest ?? []).reduce((total, v) => total + v, 0)
  return { fcf: s.kpis.fcf, withInterest: s.kpis.fcf + interest }
}

/** €35.63M, −€0.42M: one style for every figure of the page. */
export function millions(value: number | null | undefined): string {
  if (value === null || value === undefined) return '–'
  return `${value < 0 ? '−' : ''}€${(Math.abs(value) / 1_000_000).toFixed(2)}M`
}

export interface Figures {
  revenue: number | null
  ebitda: number | null
  closingArr: number | null
  closingCash: number | null
  fcf: number | null
  fcfWithInterest: number | null
}

export function figureRows(f: Figures, lastMonth: string) {
  return [
    { id: 'revenue', label: 'Revenue', value: millions(f.revenue), tip: 'All revenue of the 12 forecast months.' },
    { id: 'ebitda', label: 'EBITDA', value: millions(f.ebitda), tip: 'Earnings before interest, taxes, depreciation and amortisation, 12 months.' },
    {
      id: 'arr',
      label: `ARR at ${lastMonth}`,
      value: millions(f.closingArr),
      tip: 'Annual recurring revenue at the end of the forecast, at the last actual exchange rate.',
    },
    { id: 'cash', label: `Cash at ${lastMonth}`, value: millions(f.closingCash), tip: 'The cash balance at the end of the forecast.' },
    {
      id: 'fcf',
      label: 'Free cash flow before interest',
      value: millions(f.fcf),
      tip: 'The definition this app uses: cash generated after costs, working capital, taxes and capex.',
    },
    {
      id: 'fcfi',
      label: 'Free cash flow with interest',
      value: millions(f.fcfWithInterest),
      tip: 'The definition Power BI and the database use: the same, plus interest income.',
    },
  ]
}

// ---------------------------------------------------------------- when Power BI refreshes (times are Warsaw wall clock)

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const WARSAW = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Europe/Warsaw',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

function warsaw(when: Date): { day: string; time: string } {
  const part = Object.fromEntries(WARSAW.formatToParts(when).map((p) => [p.type, p.value]))
  return { day: `${part.year}-${part.month}-${part.day}`, time: `${part.hour}:${part.minute}` }
}

const dayAfter = (day: string) => new Date(Date.parse(`${day}T00:00:00Z`) + 86_400_000).toISOString().slice(0, 10)

/** The sentence of the success card: the first refresh after the publish, still to come or already past. */
export function refreshSentence(publishedAt: string | null | undefined, times: string[], now: Date): string {
  if (!publishedAt || times.length === 0) return 'Published. Visible in Power BI after the next refresh.'
  const sorted = [...times].sort()
  const published = warsaw(new Date(publishedAt))
  const later = sorted.find((t) => t > published.time)
  const first = later ? { day: published.day, time: later } : { day: dayAfter(published.day), time: sorted[0] }
  const today = warsaw(now)
  if (`${first.day} ${first.time}` > `${today.day} ${today.time}`) {
    const when = first.day === today.day ? '' : ' tomorrow'
    return `Published. Visible in Power BI after the next refresh at ${first.time} CET${when}.`
  }
  const [, month, day] = first.day.split('-').map(Number)
  return `Published. The first Power BI refresh after that was at ${first.time} CET on ${day} ${MONTHS[month - 1]}.`
}

// ----------------------------------------------------------------------------- History and Accuracy

/** The Difference column of Compare, in the units of its row: € thousands, percentage points or people. */
export function differenceText(kind: CompareRow['kind'], value: number | null): string {
  if (kind === 'head') return ''
  if (value === null) return '–'
  if (kind === 'pct') return formatPoints(value)
  const text = kind === 'count' ? formatInteger(value) : formatThousands(value)
  return value > 0 && text !== '0' ? `+${text}` : text
}

export const missText = (percent: number) => `${percent.toFixed(1)}%`

export const STEP_TIPS: Record<AccuracyStep['id'], string> = {
  naive: 'The simplest forecast there is: the last actual month repeated for every month. Every other step should beat it.',
  statistical: 'What the statistical models forecast from history alone.',
  driversOnly: 'The forecast from the business drivers, before any manual adjustment.',
  final: 'The version as published: the drivers plus the adjustments.',
}

/** What a step did to the error, in words and a tone; the colour is never the only sign. */
export function verdict(change: number | null): { text: string; tone: 'up' | 'dn' | '' } {
  if (change === null) return { text: 'the starting point', tone: '' }
  if (change === 0) return { text: 'no change', tone: '' }
  return { text: `${Math.abs(change).toFixed(1)}pp ${change < 0 ? 'better' : 'worse'}`, tone: change < 0 ? 'up' : 'dn' }
}

const MOVES = ['Statistical', 'Drivers', 'Adjustments']

/** Naive error, what each step added or took off, and the final error. Green ('up') is a step that made the error smaller. */
export function errorBars(steps: AccuracyStep[]): WaterfallBar[] {
  if (steps.length !== 4) return []
  const total = (name: string, value: number): WaterfallBar => ({ name, low: 0, high: value, kind: 'total', label: missText(value) })
  const moves = steps.slice(1).map((s, i): WaterfallBar => {
    const before = steps[i].wape
    const change = s.change ?? 0
    return {
      name: MOVES[i],
      low: Math.min(before, s.wape),
      high: Math.max(before, s.wape),
      kind: change < 0 ? 'up' : change > 0 ? 'down' : 'flat',
      label: formatPoints(change),
    }
  })
  return [total('Naive', steps[0].wape), ...moves, total('Final', steps[3].wape)]
}
