import { formatEuroFull, formatPercent } from '../format'
import { Tip } from '../shell/Tip'
import { NumberInput } from './inputs'
import { capexOutput } from './model'
import { OneOffs } from './OneOffs'
import { OutputTable } from './OutputTable'
import { TIPS } from './tips'
import type { TabProps } from './types'

export default function CapexTab({ ctx, calc, scenario, drivers, defaults, edit }: TabProps) {
  const capex = drivers.capex
  return (
    <>
      <div className="card" data-testid="capex">
        <h3>
          Capex <Tip text={TIPS.capex} />
        </h3>
        <div className="inrow">
          <span className="f wide">
            Maintenance capex, % of revenue <Tip text={TIPS.capexPct} />
          </span>
          <NumberInput label="Maintenance capex, % of revenue" value={capex.pct} max={100} onCommit={(v) => edit((d) => void (d.capex.pct = v))} />
          <span>%</span>
          <span className="lbl">last 12 months {formatPercent(defaults.capex.pct, 2)}</span>
        </div>
        <div className="inrow">
          <span className="f wide">
            Equipment per new hire <Tip text={TIPS.perHire} />
          </span>
          <NumberInput label="Equipment per new hire, €" value={capex.perHire} max={1e6} digits={0} width="wide" onCommit={(v) => edit((d) => void (d.capex.perHire = v))} />
          <span>€</span>
          <span className="lbl">last 12 months {formatEuroFull(defaults.capex.perHire)}</span>
        </div>
        <div className="season" data-testid="projects">
          <div className="subhead">
            Projects <Tip text={TIPS.projects} />
          </div>
          {!capex.oneoffs?.length && <div className="lbl">None yet.</div>}
          <OneOffs
            months={ctx.months}
            items={capex.oneoffs ?? []}
            placeholder="Project name"
            add="Add project"
            missing="Enter an amount above zero (digits only) and a project name."
            onAdd={({ month, amt, desc }) => edit((d) => void (d.capex.oneoffs = [...(d.capex.oneoffs ?? []), { month, amt, desc }]))}
            onDelete={(i) => edit((d) => void d.capex.oneoffs?.splice(i, 1))}
          />
        </div>
      </div>
      <div className="card" data-testid="output">
        <h3>
          What this produces · capex and cash <Tip text={TIPS.output} />
        </h3>
        <OutputTable months={ctx.months} sections={capexOutput(calc, scenario)} />
      </div>
    </>
  )
}
