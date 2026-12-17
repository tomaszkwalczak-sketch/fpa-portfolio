// Forecast value added (FORECAST_STUDIO.md section 5.8). The server calculates the errors and writes the sentence.
import { useQuery } from '@tanstack/react-query'
import { lazy, Suspense, useMemo, useState } from 'react'
import { getAccuracy } from '../api/client'
import type { Accuracy as AccuracyData } from '../api/types'
import { useSession } from '../app/session'
import { Tip } from '../shell/Tip'
import { errorBars, missText, STEP_TIPS, verdict } from './model'

const BridgeChart = lazy(() => import('../charts/BridgeChart'))
const percentAxis = (v: number) => `${Math.round(v * 10) / 10}%`

export default function Accuracy() {
  const { ready } = useSession()
  const data = useQuery({ queryKey: ['accuracy'], queryFn: getAccuracy, enabled: ready })

  if (data.isError) {
    return (
      <div className="notice err" role="alert">
        The accuracy could not be loaded. {data.error.message}
        <button type="button" className="btn sm" onClick={() => void data.refetch()}>
          Try again
        </button>
      </div>
    )
  }
  if (!data.data) return <div className="skel big" />
  return <ValueAdded data={data.data} />
}

function ValueAdded({ data }: { data: AccuracyData }) {
  const [chosen, setChosen] = useState('Revenue')
  const metric = data.metrics.find((m) => m.metric === chosen) ?? data.metrics[0]
  const bars = useMemo(() => (metric ? errorBars(metric.steps) : []), [metric])

  return (
    <div className="card" data-testid="accuracy">
      <div className="crow">
        <h3>
          Forecast value added{' '}
          <Tip text="Did each step make the forecast more accurate? Measured on a past version against what actually happened. The average miss (WAPE) is the sum of the misses divided by the sum of the actuals, so lower is better. A red step made the forecast worse." />
        </h3>
        <div className="sp" />
        {data.metrics.length > 1 && (
          <div className="seg" role="group" aria-label="Measure">
            {data.metrics.map((m) => (
              <button key={m.metric} type="button" className={m === metric ? 'on' : ''} aria-pressed={m === metric} onClick={() => setChosen(m.metric)}>
                {m.metric}
              </button>
            ))}
          </div>
        )}
      </div>
      {!data.version || !metric ? (
        <p className="lbl">No official forecast has three actual months yet, so there is nothing to score.</p>
      ) : (
        <>
          <p className="lbl">
            {data.version} against the actual months {data.months}: the latest official forecast with at least three of them.
          </p>
          <div className="bridgegrid">
            <Suspense fallback={<div className="skel big" />}>
              <BridgeChart bars={bars} format={percentAxis} label={`Average miss of ${metric.metric}, step by step. ${metric.summary}`} />
            </Suspense>
            <table className="t figures steps">
              <thead>
                <tr>
                  <th className="st">Step</th>
                  <th>Average miss</th>
                  <th>Effect</th>
                </tr>
              </thead>
              <tbody>
                {metric.steps.map((s) => (
                  <tr key={s.id} data-testid={`step-${s.id}`}>
                    <td className="st">
                      {s.label} <Tip text={STEP_TIPS[s.id]} up />
                    </td>
                    <td>{missText(s.wape)}</td>
                    <td className={verdict(s.change).tone}>{verdict(s.change).text}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p data-testid="accuracy-summary">{metric.summary}</p>
          {data.sampleEngine && (
            <p className="lbl">
              {data.version} was made by the earlier sample engine, not by this app. A forecast made by this app can be scored once three of its months
              are actual.
            </p>
          )}
          <p className="lbl">The Power BI page Forecast Versions uses the same error measure.</p>
        </>
      )}
    </div>
  )
}
