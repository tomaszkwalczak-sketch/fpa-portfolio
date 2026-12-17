// The look of every line of the time charts, in one place, so a chart and its legend cannot disagree.

export interface LineLook {
  /** A colour variable of styles.css ("var(--ln-base)"): the legend uses it as it is, a chart reads its value with paint() (theme.ts). */
  color: string
  dash: number[]
  width: number
}

export type LineKind = 'actual' | 'draft' | 'published' | 'budget' | 'base' | 'up' | 'down' | 'custom' | 'custom2' | 'custom3' | 'custom4' | 'custom5' | 'limit'

export const LINE_STYLE: Record<LineKind, LineLook> = {
  actual: { color: 'var(--ln-actual)', dash: [], width: 2.5 },
  draft: { color: 'var(--ln-draft)', dash: [6, 4], width: 2.5 },
  published: { color: 'var(--ln-published)', dash: [10, 4, 2, 4], width: 2 },
  budget: { color: 'var(--ln-budget)', dash: [], width: 1.5 },
  // the Scenarios chart: forecasts are dashed, each with its own dash so they differ without colour too
  base: { color: 'var(--ln-base)', dash: [6, 4], width: 2.5 },
  up: { color: 'var(--ln-up)', dash: [2, 3], width: 2.5 },
  down: { color: 'var(--ln-down)', dash: [12, 4], width: 2.5 },
  custom: { color: 'var(--ln-custom)', dash: [4, 2], width: 2 }, // the visitor's own scenarios, one look each
  custom2: { color: 'var(--ln-custom2)', dash: [8, 3, 2, 3], width: 2 },
  custom3: { color: 'var(--ln-custom3)', dash: [1, 3], width: 2.5 },
  custom4: { color: 'var(--ln-custom4)', dash: [14, 3, 2, 3, 2, 3], width: 2 },
  custom5: { color: 'var(--ln-custom5)', dash: [8, 8], width: 2 },
  limit: { color: 'var(--ln-limit)', dash: [3, 3], width: 1.5 }, // the Cash chart: the minimum the bank requires
}

export interface ChartLine extends LineLook {
  id: string
  /** Which colour of the tooltip dot (styles.css, .tt-dot.l-…). */
  dot: LineKind
  name: string
  values: (number | null)[]
  /** Data labels at the quarter ends. */
  labelled: boolean
  /** Points on the line. */
  symbols: boolean
  /** The line starts at the last actual month only to join the solid one. */
  joined: boolean
}

export interface LegendEntry {
  id: string
  name: string
  color: string
  dash: string // an SVG stroke-dasharray: "" solid, "6 4" dashed
  width: number
  /** A tooltip for the legend entry (what the line is, or why it stops). */
  tip?: string
}

export const legendEntry = (id: string, kind: LineKind, name: string, tip?: string): LegendEntry => ({
  id,
  name,
  tip,
  color: LINE_STYLE[kind].color,
  dash: LINE_STYLE[kind].dash.join(' '),
  width: LINE_STYLE[kind].width,
})
