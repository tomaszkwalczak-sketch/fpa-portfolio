import { formatEuroFull, formatPercent, monthLabel } from '../format'
import { Tip } from '../shell/Tip'
import { NumberInput } from './inputs'
import { MAX_HIRES, peopleOutput } from './model'
import { OutputTable } from './OutputTable'
import { TIPS } from './tips'
import type { TabProps } from './types'

export default function PeopleTab({ ctx, calc, scenario, drivers, defaults, edit }: TabProps) {
  const people = drivers.people
  return (
    <>
      <div className="card" data-testid="hiring">
        <h3>
          Hiring plan <Tip text={TIPS.hires} />
        </h3>
        <div className="tw">
          <table className="t hires">
            <thead>
              <tr>
                <th className="st">Department</th>
                <th>Now</th>
                {ctx.months.map((m) => (
                  <th key={m}>{monthLabel(m)}</th>
                ))}
                <th>
                  Attrition, % a year <Tip text={TIPS.attrition} left />
                </th>
                <th>
                  Cost per head, € a month <Tip text={TIPS.cph} left />
                </th>
              </tr>
            </thead>
            <tbody>
              {ctx.dims.departments.map((dept, i) => {
                const p = people.depts[i]
                const was = defaults.people.depts[i]
                return (
                  <tr key={dept.name}>
                    <td className="st">{dept.name}</td>
                    <td data-label="Now">{dept.headcountNow.toFixed(1)}</td>
                    {ctx.months.map((m, k) => (
                      <td key={m} data-label={monthLabel(m)}>
                        <NumberInput
                          label={`Hires in ${dept.name}, ${monthLabel(m)}`}
                          value={p.hires[k]}
                          max={Math.max(MAX_HIRES, was.hires[k])}
                          digits={0}
                          integer
                          stepper
                          width="narrow"
                          onCommit={(v) => edit((d) => void (d.people.depts[i].hires[k] = v))}
                        />
                      </td>
                    ))}
                    <td data-label="Attrition, % a year">
                      <NumberInput label={`Attrition in ${dept.name}, % a year`} value={p.attrA} max={100} onCommit={(v) => edit((d) => void (d.people.depts[i].attrA = v))} />
                      <span className="ref">setting {formatPercent(was.attrA)}</span>
                    </td>
                    <td data-label="Cost per head, € a month">
                      <NumberInput label={`Cost per head in ${dept.name}, € a month`} value={p.cph} max={1e6} digits={0} width="wide" onCommit={(v) => edit((d) => void (d.people.depts[i].cph = v))} />
                      <span className="ref">today {formatEuroFull(was.cph)}</span>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        <div className="inrow">
          <span>
            Merit increase in January <Tip text={TIPS.merit} />
          </span>
          <NumberInput label="Merit increase in January, %" value={people.merit} max={100} onCommit={(v) => edit((d) => void (d.people.merit = v))} />
          <span>%</span>
          <span className="lbl">company setting {formatPercent(defaults.people.merit)}</span>
          <span className="gap" />
          <span>
            Sales commission, % of new and expansion ARR <Tip text={TIPS.commission} left />
          </span>
          <NumberInput label="Sales commission, % of new and expansion ARR" value={people.commission} max={100} onCommit={(v) => edit((d) => void (d.people.commission = v))} />
          <span>%</span>
          <span className="lbl">last 12 months {formatPercent(defaults.people.commission)}</span>
        </div>
      </div>
      <div className="card" data-testid="output">
        <h3>
          What this produces · headcount and people cost <Tip text={TIPS.output} />
        </h3>
        <OutputTable months={ctx.months} sections={peopleOutput(ctx, calc, scenario)} />
      </div>
    </>
  )
}
