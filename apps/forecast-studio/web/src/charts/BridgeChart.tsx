import type { CustomSeriesRenderItem } from 'echarts'
import { CustomChart } from 'echarts/charts'
import { GridComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useEffect, useRef } from 'react'
import { paint, useTheme } from '../theme'
import { formatEuroShort } from '../format'
import { bridgeRows, type WaterfallBar } from '../scenarios/model'
import { useIsMobile } from '../shell/useIsMobile'

echarts.use([CustomChart, GridComponent, CanvasRenderer])

export const BAR_COLORS: Record<WaterfallBar['kind'], string> = { total: 'var(--br-total)', up: 'var(--br-up)', down: 'var(--br-down)', flat: 'var(--br-flat)' }

/** A waterfall: floating bars, each labelled with its own amount. The table beside it has the figures. Euros unless `format` says
 *  otherwise (it must be a stable function). */
export default function BridgeChart({ bars, label, format = formatEuroShort }: { bars: WaterfallBar[]; label: string; format?: (v: number) => string }) {
  return useIsMobile() ? <BridgeList bars={bars} label={label} /> : <BridgeDrawing bars={bars} label={label} format={format} />
}

/** On a phone the waterfall is a list: one row per step, its name, its amount and a floating bar on a shared scale. Same bars, same colours. */
function BridgeList({ bars, label }: { bars: WaterfallBar[]; label: string }) {
  return (
    <ul className="bridgelist" aria-label={label}>
      {bridgeRows(bars).map((r, i) => (
        <li key={`${r.name}-${i}`} className={r.kind}>
          <span className="bn">{r.name}</span>
          <span className="bv">{r.label}</span>
          <span className="bt" aria-hidden>
            <i className={`k-${r.kind}`} style={{ left: `${r.left}%`, width: `${r.width}%` }} />
          </span>
        </li>
      ))}
    </ul>
  )
}

function BridgeDrawing({ bars, label, format }: { bars: WaterfallBar[]; label: string; format: (v: number) => string }) {
  const box = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const { resolved } = useTheme() // a new mode redraws the chart with the colours of that mode

  useEffect(() => {
    if (!box.current) return
    const instance = echarts.init(box.current)
    chart.current = instance
    const observer = new ResizeObserver(() => instance.resize())
    observer.observe(box.current)
    return () => {
      observer.disconnect()
      instance.dispose()
      chart.current = null
    }
  }, [])

  useEffect(() => {
    const draw: CustomSeriesRenderItem = (params, api) => {
      const bar = bars[params.dataIndex]
      const [x, top] = api.coord([api.value(0), api.value(2)])
      const bottom = api.coord([api.value(0), api.value(1)])[1]
      const width = (api.size!([1, 0]) as number[])[0] * 0.58
      return {
        type: 'group',
        children: [
          { type: 'rect', shape: { x: x - width / 2, y: top, width, height: Math.max(bottom - top, 1.5) }, style: { fill: paint(BAR_COLORS[bar.kind]) } },
          { type: 'text', style: { text: bar.label, x, y: top - 4, textAlign: 'center', textVerticalAlign: 'bottom', fill: paint('var(--ch-label)'), font: '11px Inter, sans-serif' } },
        ],
      }
    }
    chart.current?.setOption(
      {
        animation: false,
        textStyle: { fontFamily: 'Inter' },
        grid: { left: 64, right: 12, top: 24, bottom: 48 },
        xAxis: {
          type: 'category',
          data: bars.map((b) => b.name),
          axisTick: { show: false },
          axisLine: { onZero: false, lineStyle: { color: paint('var(--line2)') } },
          axisLabel: { color: paint('var(--tx2)'), interval: 0, fontSize: 11 },
        },
        yAxis: {
          type: 'value',
          min: (v: { min: number }) => Math.min(0, v.min), // totals are bars from zero
          axisLabel: { color: paint('var(--tx3)'), formatter: (v: number) => format(v) },
          splitLine: { lineStyle: { color: paint('var(--rule)') } },
        },
        series: [{ type: 'custom', renderItem: draw, encode: { x: 0, y: [1, 2] }, data: bars.map((b, i) => [i, b.low, b.high]) }],
      },
      true,
    )
  }, [bars, format, resolved])

  return <div ref={box} className="chart bridge" role="img" aria-label={label} />
}
