import { ARR_RATE_NOTE, formatPercent, monthLabel } from '../format'
import { Tip } from '../shell/Tip'
import { NumberInput } from './inputs'
import { fxOutput } from './model'
import { OutputTable } from './OutputTable'
import { TIPS } from './tips'
import type { TabProps } from './types'

export default function FxTab({ ctx, calc, scenario, drivers, defaults, edit }: TabProps) {
  const fx = drivers.fx
  const [first, last] = [monthLabel(ctx.months[0]), monthLabel(ctx.months[ctx.months.length - 1])]
  return (
    <>
      <div className="card" data-testid="fx">
        <h3>
          Exchange rates <Tip text={TIPS.fx} />
        </h3>
        <div className="inrow">
          <span className="f wide">
            EUR/USD in {first} <Tip text={TIPS.fxStart} />
          </span>
          <NumberInput label={`EUR/USD in ${first}`} value={fx.start} min={0.5} max={2} digits={3} pad onCommit={(v) => edit((d) => void (d.fx.start = v))} />
          <span className="gap" />
          <span>
            EUR/USD in {last} <Tip text={TIPS.fxEnd} />
          </span>
          <NumberInput label={`EUR/USD in ${last}`} value={fx.end} min={0.5} max={2} digits={3} pad onCommit={(v) => edit((d) => void (d.fx.end = v))} />
          <span className="lbl">
            Last actual rate {ctx.fxActualRate.toFixed(3)}
            {ctx.fxBudgetRate ? ` · Budget rate ${ctx.fxBudgetRate.toFixed(3)}` : ''}
          </span>
        </div>
        <div className="inrow">
          <span className="f wide">
            North America revenue billed in USD <Tip text={TIPS.naUsd} />
          </span>
          <NumberInput label="North America revenue billed in USD, %" value={fx.naUsd} max={100} onCommit={(v) => edit((d) => void (d.fx.naUsd = v))} />
          <span>%</span>
          <span className="lbl">company setting {formatPercent(defaults.fx.naUsd, 0)}</span>
        </div>
        <div className="inrow">
          <span className="f wide">
            Hosting cost paid in USD <Tip text={TIPS.hostUsd} />
          </span>
          <NumberInput label="Hosting cost paid in USD, %" value={fx.hostUsd} max={100} onCommit={(v) => edit((d) => void (d.fx.hostUsd = v))} />
          <span>%</span>
          <span className="lbl">company setting {formatPercent(defaults.fx.hostUsd, 0)}</span>
        </div>
        <div className="lbl" data-testid="arr-rate">
          {ARR_RATE_NOTE} ({ctx.fxActualRate.toFixed(3)}): the rates here change revenue and costs, not ARR.
        </div>
      </div>
      <div className="card" data-testid="output">
        <h3>
          What this produces · currency effects <Tip text={TIPS.fxOutput} />
        </h3>
        <OutputTable months={ctx.months} sections={fxOutput(ctx, calc, scenario)} />
      </div>
    </>
  )
}
