import { Fragment, useEffect, useState } from 'react'
import { formatThousands } from '../format'
import { useLanding } from '../shell/landing'
import { Tip } from '../shell/Tip'
import { NumberInput, SeasonRow } from './inputs'
import { COST_METHODS, costBasis, costGroups, costReference, costsOutput, seasonTag, setCostMethod, type CostMethod } from './model'
import { OneOffs } from './OneOffs'
import { OutputTable } from './OutputTable'
import { TIPS } from './tips'
import type { TabProps } from './types'

export default function CostsTab({ ctx, calc, scenario, drivers, edit }: TabProps) {
  const costs = drivers.costs
  const editable = ctx.dims.accounts.filter((a) => a.kind === 'np')
  const [picked, setPicked] = useState(editable[0].code)
  const account = editable.find((a) => a.code === picked) ?? editable[0]
  const cost = costs.acc[account.code]
  const names = Object.fromEntries(ctx.dims.accounts.map((a) => [a.code, a.name]))
  const total = (code: string) => formatThousands(calc.detail.pl[code].reduce((a, b) => a + b, 0))
  const landing = useLanding()
  const place = landing.id !== null ? landing.param('acc') : null // the account the Baseline pointed at
  useEffect(() => {
    if (place) document.querySelector(`[data-testid="account-${place}"]`)?.scrollIntoView({ block: 'center' })
  }, [place])
  return (
    <>
      <div className="card" data-testid="costs">
        <h3>
          Costs by account <Tip text={TIPS.costs} />
        </h3>
        <div className="tw">
          <table className="t costs">
            <thead>
              <tr>
                <th className="st">Account</th>
                <th className="l">
                  Method <Tip text={TIPS.method} />
                </th>
                <th>
                  Value <Tip text={TIPS.value} />
                </th>
                <th className="l">Unit</th>
                <th>
                  Seasonality <Tip text={TIPS.costSeason} left />
                </th>
                <th>12 months, € thousands</th>
              </tr>
            </thead>
            <tbody>
              {costGroups(ctx.dims.accounts).map((group) => (
                <Fragment key={group.id}>
                  <tr className="sep">
                    <td className="st">{group.name}</td>
                    <td colSpan={5} />
                  </tr>
                  {group.accounts.map((a) => {
                    if (a.kind === 'pay')
                      return (
                        <tr key={a.code} className="off" data-testid={`account-${a.code}`}>
                          <td className="st">{a.name}</td>
                          <td colSpan={4} className="l" data-label="Set in">
                            <span className="tag">from People</span>
                          </td>
                          <td data-label="12 months, € thousands">{total(a.code)}</td>
                        </tr>
                      )
                    const c = costs.acc[a.code]
                    const basis = costBasis(a.code, a.function, c.method)
                    return (
                      <tr
                        key={a.code}
                        className={[a.code === account.code ? 'picked' : '', a.code === place ? 'landed' : ''].filter(Boolean).join(' ') || undefined}
                        data-landed={a.code === place ? 'true' : undefined}
                        data-testid={`account-${a.code}`}
                      >
                        <td className="st">{a.name}</td>
                        <td className="l" data-label="Method">
                          <select
                            aria-label={`Method for ${a.name}`}
                            value={c.method}
                            onChange={(e) => edit((d) => setCostMethod(d, a.code, e.target.value as CostMethod, ctx.costHistory))}
                          >
                            {Object.entries(COST_METHODS).map(([id, name]) => (
                              <option key={id} value={id}>
                                {name}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td data-label="Value">
                          <NumberInput
                            label={`${a.name}, ${basis.text}`}
                            value={c.val}
                            max={Math.max(basis.max, c.val)}
                            width="wide"
                            digits={c.method === 'fixed' ? 0 : 2}
                            onCommit={(v) => edit((d) => void (d.costs.acc[a.code].val = v))}
                          />
                          <span className="ref">last 12 months {costReference(c.method, ctx.costHistory[a.code][c.method].val)}</span>
                        </td>
                        <td className="l lbl unit" data-label="Measured as">{basis.text}</td>
                        <td data-label="Seasonality">
                          <button
                            type="button"
                            className="tag pick"
                            aria-pressed={a.code === account.code}
                            aria-label={`Edit seasonality of ${a.name}`}
                            onClick={() => setPicked(a.code)}
                          >
                            {seasonTag(c)} · edit
                          </button>
                        </td>
                        <td data-label="12 months, € thousands">{total(a.code)}</td>
                      </tr>
                    )
                  })}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
        <SeasonRow
          key={account.code}
          title={`Seasonality · ${account.name}`}
          tip={TIPS.costSeason}
          months={ctx.months}
          values={cost.seas}
          lastYear={cost.py}
          of="cost"
          onSet={(v) => edit((d) => void (d.costs.acc[account.code].seas = v))}
        />
        <div className="season" data-testid="one-offs">
          <div className="subhead">
            One-off costs <Tip text={TIPS.oneOffs} />
          </div>
          {!costs.oneoffs?.length && <div className="lbl">None yet.</div>}
          <OneOffs
            months={ctx.months}
            items={(costs.oneoffs ?? []).map((o) => ({ ...o, account: names[o.acc] ?? o.acc }))}
            accounts={editable}
            placeholder="What is it for?"
            add="Add one-off"
            missing="Enter an amount above zero (digits only) and a description."
            onAdd={(o) => edit((d) => void (d.costs.oneoffs = [...(d.costs.oneoffs ?? []), o]))}
            onDelete={(i) => edit((d) => void d.costs.oneoffs?.splice(i, 1))}
          />
        </div>
      </div>
      <div className="card" data-testid="output">
        <h3>
          What this produces · costs by function and by type <Tip text={TIPS.output} />
        </h3>
        <OutputTable months={ctx.months} sections={costsOutput(ctx, calc, scenario)} />
      </div>
    </>
  )
}
