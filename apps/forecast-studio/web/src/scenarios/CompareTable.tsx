// The compare table of the Scenarios page, also used to compare a published version with your forecast (History).
import type { CompareColumn, CompareView } from '../api/types'
import { differenceText } from '../publish/model'
import { Tip } from '../shell/Tip'
import { cellText } from './model'
import { COLUMN_TIPS, ROW_TIPS } from './tips'

interface Props {
  view: CompareView
  /** The class of a column: 'sel' for the one being followed, 'a' for one that is not a scenario. */
  mark: (column: CompareColumn) => string
  /** An extra last column, one value per row, made by the server. */
  difference?: (number | null)[]
}

export function CompareTable({ view, mark, difference }: Props) {
  return (
    <div className="tw">
      <table className="t cmp" data-testid="compare">
        <thead>
          <tr>
            <th className="st" />
            {view.columns.map((c) => (
              <th key={c.id} className={mark(c)}>
                <Tip text={COLUMN_TIPS[c.id] ?? 'A scenario with its own drivers, plus your adjustments.'} left /> {c.name}
                {c.note && <span className="sub amb">{c.note}</span>}
              </th>
            ))}
            {difference && (
              <th>
                <Tip text="Your forecast minus the version. For percentages, in percentage points." left /> Difference
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {view.rows.map((r, i) => (
            <tr key={r.id} className={r.kind === 'head' ? 'sep' : r.level === 0 ? 'b' : undefined} data-testid={`row-${r.id}`}>
              <td className={`st l${r.level}`}>
                {r.label} {ROW_TIPS[r.id] && <Tip text={ROW_TIPS[r.id]} up={i > 6} />}
              </td>
              {view.columns.map((c, j) => (
                <td key={c.id} className={r.kind === 'head' ? '' : mark(c)}>
                  {cellText(r.kind, r.values[j])}
                  {r.notes[j] && <span className="sub">{r.notes[j]}</span>}
                </td>
              ))}
              {difference && <td>{differenceText(r.kind, difference[i] ?? null)}</td>}
            </tr>
          ))}
          <tr className="covrow">
            <td className="st">
              Covenants <Tip text={ROW_TIPS.covenants} up />
            </td>
            {view.columns.map((c) => (
              <td key={c.id} className={mark(c)} data-testid={`covenant-${c.id}`}>
                <Covenant column={c} />
              </td>
            ))}
            {difference && <td />}
          </tr>
        </tbody>
      </table>
    </div>
  )
}

function Covenant({ column }: { column: CompareColumn }) {
  const c = column.covenant
  if (c.status === 'none') return <span className="lbl">–</span>
  return (
    <>
      <span className={`tag ${c.status === 'pass' ? 't-pos' : 't-neg'}`}>{c.status === 'pass' ? 'Pass' : 'Breach'}</span>
      {c.firstBreach && <span className="sub dn">first at {c.firstBreach}</span>}
      <span className="sub tight">
        Tightest: {c.tightestTest}
        <br />
        {c.tightestDetail}
      </span>
    </>
  )
}
