import { BarChart, LineChart } from 'echarts/charts'
import { GridComponent, MarkLineComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useEffect, useRef } from 'react'
import { useIsMobile } from '../shell/useIsMobile'
import { paint, useTheme } from '../theme'
import { formatEuroShort, monthLabel } from '../format'

echarts.use([BarChart, LineChart, GridComponent, MarkLineComponent, TooltipComponent, CanvasRenderer])

export type ArrSeriesId = 'actual' | 'forecast' | 'region'

interface Props {
  actualMonths: string[]
  months: string[]
  actual: (number | null)[]
  forecast: number[]
  /** The selected region's closing ARR, null when all regions are shown. */
  region: number[] | null
  names: Record<ArrSeriesId, string>
  hidden: ReadonlySet<ArrSeriesId>
}

const escape = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

/** ARR at month end: 12 actual months, 12 forecast months, and the selected region's part as bars. */
export default function ArrChart({ actualMonths, months, actual, forecast, region, names, hidden }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const chart = useRef<echarts.ECharts | null>(null)
  const { resolved } = useTheme() // a new mode redraws the chart with the colours of that mode
  const mobile = useIsMobile()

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
    const n = actualMonths.length
    const categories = [...actualMonths, ...months].map(monthLabel)
    const today = categories[n - 1]
    const label = (at: number) => ({
      show: !mobile,
      position: 'top' as const,
      color: paint('var(--ch-label)'),
      formatter: (p: { dataIndex: number; value: unknown }) => (p.dataIndex === at ? formatEuroShort(p.value as number) : ''),
    })
    const series = [
      {
        id: 'actual',
        name: names.actual,
        type: 'line' as const,
        data: [...actual, ...Array<null>(months.length).fill(null)],
        lineStyle: { width: 2.5, color: paint('var(--ln-actual)') },
        itemStyle: { color: paint('var(--ln-actual)') },
        symbolSize: 4,
        label: { ...label(n - 1), offset: [-26, 0] }, // left of the "Last actual" line, not under it
        z: 4,
      },
      {
        id: 'forecast',
        name: names.forecast,
        type: 'line' as const,
        // starts at the last actual month so the two lines join
        data: [...Array<null>(n - 1).fill(null), actual[n - 1], ...forecast],
        lineStyle: { width: 2.5, color: paint('var(--ln-base)'), type: 'dashed' as const },
        itemStyle: { color: paint('var(--ln-base)') },
        symbolSize: 4,
        label: label(categories.length - 1),
        z: 4,
      },
      ...(region
        ? [
            {
              id: 'region',
              name: names.region,
              type: 'bar' as const,
              data: [...Array<null>(n).fill(null), ...region],
              itemStyle: { color: paint('var(--ch-bar)'), borderRadius: [4, 4, 0, 0] },
              barWidth: '55%',
              label: label(categories.length - 1),
              z: 2,
            },
          ]
        : []),
    ].filter((s) => !hidden.has(s.id as ArrSeriesId))

    // The "Last actual" line is its own empty series, so hiding "Actual" in the legend does not take it away.
    const marker = {
      id: 'today',
      type: 'line' as const,
      data: [],
      markLine: {
        silent: true,
        symbol: 'none',
        lineStyle: { color: paint('var(--ch-ink)'), type: 'dashed' as const, width: 1 },
        label: { show: true, position: 'end' as const, color: paint('var(--ch-ink)'), fontWeight: 600, formatter: mobile ? 'Last actual' : `Last actual: ${today}` },
        data: [{ xAxis: today }],
      },
    }

    // Built with classes, never style="" attributes: the site's Content-Security-Policy allows no inline styles.
    const tooltip = (params: { seriesId?: string; seriesName?: string; axisValueLabel?: string; value?: number | null }[]) => {
      const rows = params
        .filter((p) => p.value !== null && p.value !== undefined)
        // the forecast line repeats the last actual month only to join the two lines
        .filter((p) => !(p.seriesId === 'forecast' && p.axisValueLabel === today))
        .map(
          (p) =>
            `<div class="tt-row"><span class="tt-dot a-${p.seriesId}"></span><span>${escape(p.seriesName ?? '')}</span><b>${formatEuroShort(p.value as number)}</b></div>`,
        )
      return `<div class="tt-head">${escape(params[0]?.axisValueLabel ?? '')}</div>${rows.join('')}`
    }

    chart.current?.setOption(
      {
        animation: false,
        textStyle: { fontFamily: 'Inter' },
        grid: mobile ? { left: 46, right: 14, top: 28, bottom: 26 } : { left: 70, right: 28, top: 36, bottom: 30 },
        tooltip: { trigger: 'axis', confine: true, formatter: tooltip, backgroundColor: paint('var(--pop)'), borderColor: paint('var(--line2)'), textStyle: { color: paint('var(--tx)') } },
        xAxis: {
          type: 'category',
          data: categories,
          axisLine: { lineStyle: { color: paint('var(--line2)') } },
          axisTick: { show: false },
          axisLabel: { color: paint('var(--tx3)'), interval: mobile ? 5 : 2 },
        },
        yAxis: {
          type: 'value',
          min: 0, // bars start from zero
          axisLabel: { color: paint('var(--tx3)'), formatter: (v: number) => formatEuroShort(v) },
          splitLine: { lineStyle: { color: paint('var(--rule)') } },
        },
        series: [...series, marker],
      },
      true,
    )
  }, [actualMonths, months, actual, forecast, region, names, hidden, resolved, mobile])

  return (
    <div
      ref={box}
      className="chart short"
      role="img"
      aria-label="Annual recurring revenue at month end: 12 actual months and 12 forecast months. The table below has the numbers."
    />
  )
}
