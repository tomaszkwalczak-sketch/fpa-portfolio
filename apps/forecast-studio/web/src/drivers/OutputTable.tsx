import { Fragment } from 'react'
import { formatInteger, formatPercent, formatThousands, monthLabel } from '../format'
import type { Row, Section } from './model'

function cell(kind: Row['kind'], v: number): string {
  if (kind === 'heads') return v.toFixed(1)
  if (kind === 'euro') return formatInteger(v)
  if (kind === 'percent') return formatPercent(v)
  if (kind === 'rate') return v.toFixed(3)
  return formatThousands(v)
}

/** "What this produces": the 12 forecast months and their 12-month column. */
export function OutputTable({ months, sections }: { months: string[]; sections: Section[] }) {
  const span = `${monthLabel(months[0])} – ${monthLabel(months[months.length - 1])}`
  return (
    <div className="tw">
      <table className="t out">
        <thead>
          <tr>
            <th className="st">€ thousands</th>
            {months.map((m) => (
              <th key={m}>{monthLabel(m)}</th>
            ))}
            <th className="tot">
              12 months<span className="sub">{span}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {sections.map((s) => (
            <Fragment key={s.title}>
              <tr className="sep">
                <td className="st">{s.title}</td>
                <td colSpan={months.length + 1} />
              </tr>
              {s.rows.map((r) => (
                <tr key={r.id} className={r.bold ? 'b' : undefined} data-testid={`row-${r.id}`}>
                  <td className="st">
                    {r.label}
                    {r.tag && <> <span className="tag">{r.tag}</span></>}
                  </td>
                  {r.values.map((v, i) => (
                    <td key={months[i]}>{cell(r.kind, v)}</td>
                  ))}
                  <td className="tot">{cell(r.kind, r.total)}</td>
                </tr>
              ))}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  )
}
