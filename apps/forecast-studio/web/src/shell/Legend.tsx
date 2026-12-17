import type { LegendEntry } from '../charts/lines'

/** The legend above a chart: each entry shows the style of its line (solid, dashed, dash-dot). A click shows or hides the line. */
export function Legend({ items, hidden, onToggle }: { items: LegendEntry[]; hidden: ReadonlySet<string>; onToggle: (id: string) => void }) {
  return (
    <ul className="legend" aria-label="Chart lines">
      {items.map((l) => (
        <li key={l.id}>
          <button type="button" className={hidden.has(l.id) ? 'off' : ''} aria-pressed={!hidden.has(l.id)} onClick={() => onToggle(l.id)} title={l.tip}>
            <svg width="30" height="10" viewBox="0 0 30 10" aria-hidden>
              <line x1="1" y1="5" x2="29" y2="5" style={{ stroke: l.color }} strokeWidth={l.width} strokeDasharray={l.dash || undefined} />
            </svg>
            {l.name}
          </button>
        </li>
      ))}
    </ul>
  )
}

/** The set with `id` added or taken out. */
export const toggled = (set: ReadonlySet<string>, id: string): ReadonlySet<string> =>
  set.has(id) ? new Set([...set].filter((x) => x !== id)) : new Set([...set, id])
