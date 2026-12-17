import { LineChart } from 'echarts/charts'
import { GridComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useEffect, useRef } from 'react'
import { paint, useTheme } from '../theme'
import { formatEuroShort } from '../format'
import { useIsMobile } from '../shell/useIsMobile'
import type { ChartLine } from './lines'

// The chart of Home and of Scenarios: 12 actual months, 12 forecast months, a "Last actual" line, a shaded forecast, labels at quarter ends.
// Only the parts of ECharts it uses are loaded (this file is loaded when a page needs it, not with the shell).
echarts.use([LineChart, GridComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent, CanvasRenderer])

const axis = (v: number) => formatEuroShort(v)
const escape = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

interface TipItem {
  seriesId?: string
  seriesName?: string
  axisValueLabel?: string
  dataIndex?: number
  value?: number | null
}

interface Props {
  months: string[] // 24 month labels
  /** The lines to draw; a line the visitor switched off in the legend is simply not in the list. */
  lines: ChartLine[]
  /** Positions that get a data label (the fiscal quarter ends). */
  labelAt: number[]
  /** Where a fiscal year starts (a thin dotted line, so the end of a budget year is easy to see). */
  fiscalStarts?: { at: number; name: string }[]
  label: string
}

export default function TimeChart({ months, lines, labelAt, fiscalStarts = [], label }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const { resolved } = useTheme() // a new mode redraws the chart with the colours of that mode
  const mobile = useIsMobile() // a phone: no printed labels, four month names, a tooltip that stays on screen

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
    const today = 11 // the last actual month
    const labelled = new Set(labelAt)
    const series = lines.map((l) => ({
      id: l.id,
      name: l.name,
      type: 'line' as const,
      data: l.values,
      lineStyle: { width: l.width, type: l.dash.length ? l.dash : ('solid' as const), color: paint(l.color) },
      itemStyle: { color: paint(l.color) },
      symbol: l.symbols ? 'emptyCircle' : 'none',
      symbolSize: 5,
      label: l.labelled && !mobile
        ? {
            show: true,
            position: 'top' as const,
            fontSize: 11,
            color: paint('var(--ch-label)'),
            formatter: (p: { dataIndex: number; value: number | null }) =>
              // a forecast line repeats the last actual month only to join the two lines
              labelled.has(p.dataIndex) && !(l.joined && p.dataIndex === today) && p.value !== null && p.value !== undefined ? axis(p.value) : '',
          }
        : { show: false },
    }))

    // The "Last actual" line and the forecast shade are a series of their own, so hiding a line in the legend does not take them away.
    const marker = {
      id: 'today',
      type: 'line' as const,
      data: [],
      markArea: { silent: true, itemStyle: { color: paint('var(--ch-shade)') }, data: [[{ xAxis: months[today + 1] }, { xAxis: months[months.length - 1] }]] },
      markLine: {
        silent: true,
        symbol: 'none',
        lineStyle: { color: paint('var(--ch-ink)'), type: 'dashed' as const, width: 1 },
        label: { show: true, position: 'end' as const, color: paint('var(--ch-ink)'), fontWeight: 600, formatter: mobile ? 'Last actual' : `Last actual: ${months[today]}` },
        data: [
          { xAxis: months[today] },
          // the fiscal-year boundaries: thin, dotted and grey, named at the foot of the chart
          ...fiscalStarts.map((f) => ({
            xAxis: months[f.at],
            lineStyle: { color: paint('var(--d-mut)'), type: 'dotted' as const, width: 1 },
            label: { show: !mobile, position: 'insideStartTop' as const, color: paint('var(--tx3)'), fontWeight: 400, formatter: `${f.name} starts` },
          })),
        ],
      },
    }

    // Built with classes (styles.css), never with style="" attributes: the site's Content-Security-Policy allows no inline styles.
    const joined = new Set(lines.filter((l) => l.joined).map((l) => l.id))
    const tooltip = (params: TipItem | TipItem[]) => {
      const list = Array.isArray(params) ? params : [params]
      const rows = list
        .filter((p) => p.value !== null && p.value !== undefined && !(p.dataIndex === today && joined.has(p.seriesId ?? '')))
        .map((p) => {
          const dot = lines.find((l) => l.id === p.seriesId)?.dot ?? 'custom'
          return `<div class="tt-row"><span class="tt-dot l-${dot}"></span><span>${escape(p.seriesName ?? '')}</span><b>${axis(p.value as number)}</b></div>`
        })
      return `<div class="tt-head">${escape(list[0]?.axisValueLabel ?? '')}</div>${rows.join('')}`
    }

    chart.current?.setOption(
      {
        animation: false,
        textStyle: { fontFamily: 'Inter' },
        grid: mobile ? { left: 46, right: 14, top: 28, bottom: 26 } : { left: 70, right: 28, top: 36, bottom: 36 },
        tooltip: { trigger: 'axis', confine: true, formatter: tooltip, backgroundColor: paint('var(--pop)'), borderColor: paint('var(--line2)'), textStyle: { color: paint('var(--tx)') } },
        xAxis: {
          type: 'category',
          data: months,
          boundaryGap: false,
          axisLine: { lineStyle: { color: paint('var(--line2)') } },
          axisTick: { show: false },
          axisLabel: mobile ? { color: paint('var(--tx3)'), interval: 5 } : { color: paint('var(--tx3)') },
        },
        yAxis: { type: 'value', scale: true, axisLabel: { color: paint('var(--tx3)'), formatter: axis }, splitLine: { lineStyle: { color: paint('var(--rule)') } } },
        series: [...series, marker],
      },
      true,
    )
  }, [months, lines, labelAt, fiscalStarts, resolved, mobile])

  return <div ref={box} className="chart" role="img" aria-label={label} />
}
