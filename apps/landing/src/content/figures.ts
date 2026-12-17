// The one place the page's numbers enter the code: figures.json, written by tools/refresh_figures.py (read-only, run by hand) and committed.
// Where every figure comes from is in that script's docstring and in docs/LANDING.md.
import raw from './figures.json'

export type Figures = typeof raw
export const figures: Figures = raw
