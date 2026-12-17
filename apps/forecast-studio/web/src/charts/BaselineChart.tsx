import { LineChart } from 'echarts/charts'
import { GridComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useEffect, useRef } from 'react'
import { paint, useTheme } from '../theme'
import type { BaselineSeries, MethodId } from '../api/types'
import { legendName, METHOD_COLOURS } from '../baseline/model'
import { formatEuroShort, monthLabel } from '../format'
import { useIsMobile } from '../shell/useIsMobile'

echarts.use([LineChart, GridComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent, CanvasRenderer])

const escape = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
const BAND_LOW = '80% range low'

interface TipItem {
  seriesName?: string
  seriesId?: string
  axisValueLabel?: string
  value?: number | null
}

interface Props {
  data: BaselineSeries
  selected: MethodId
  hidden: ReadonlySet<MethodId>
}

/** History, the shaded 6-month test, every method's blind backtest and forecast, and the selected method's 80% range. */
export default function BaselineChart({ data, selected, hidden }: Props) {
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
    const nHistory = data.history.length
    const categories = [...data.historyMonths, ...data.months].map(monthLabel)
    const beforeTest: null[] = Array(nHistory - data.testMonths.length).fill(null)
    const beforeForecast: null[] = Array(nHistory).fill(null)
    const afterHistory: null[] = Array(data.months.length).fill(null)
    const lines = data.methods
      .filter((m) => !hidden.has(m.method))
      .map((m) => {
        const chosen = m.method === selected
        return {
          id: m.method,
          name: legendName(m.method, m.name),
          type: 'line' as const,
          data: [...beforeTest, ...m.backtest, ...m.forecast],
          lineStyle: { width: chosen ? 3 : 1.3, color: paint(METHOD_COLOURS[m.method]), opacity: chosen ? 1 : 0.75 },
          itemStyle: { color: paint(METHOD_COLOURS[m.method]) },
          symbol: chosen ? 'circle' : 'none',
          symbolSize: 4,
          z: chosen ? 5 : 2,
        }
      })
    const pick = data.methods.find((m) => m.method === selected)
    const BAND = `80% range (${pick?.name ?? ''})`
    const band =
      pick && !hidden.has(pick.method)
        ? [
            { id: 'low', name: BAND_LOW, type: 'line' as const, data: [...beforeForecast, ...pick.low], lineStyle: { opacity: 0 }, symbol: 'none', stack: 'band' },
            {
              id: 'band',
              name: BAND,
              type: 'line' as const,
              data: [...beforeForecast, ...pick.high.map((v, i) => v - pick.low[i])],
              lineStyle: { opacity: 0 },
              symbol: 'none',
              stack: 'band',
              areaStyle: { color: paint(METHOD_COLOURS[pick.method]), opacity: 0.15 },
            },
          ]
        : []

    // Built with classes, never style="" attributes: the site's Content-Security-Policy allows no inline styles.
    const tooltip = (params: TipItem | TipItem[]) => {
      const list = (Array.isArray(params) ? params : [params]).filter((p) => p.value !== null && p.value !== undefined)
      const at = list[0]?.axisValueLabel ?? ''
      const rows = list
        .filter((p) => p.seriesId !== 'low' && p.seriesId !== 'band')
        .map(
          (p) =>
            `<div class="tt-row"><span class="tt-dot m-${p.seriesId}"></span><span>${escape(p.seriesName ?? '')}</span><b>${formatEuroShort(p.value as number)}</b></div>`,
        )
      const index = categories.indexOf(at) - nHistory
      const range =
        pick && index >= 0 && !hidden.has(pick.method)
          ? `<div class="tt-row"><span>${BAND}</span><b>${formatEuroShort(pick.low[index])} to ${formatEuroShort(pick.high[index])}</b></div>`
          : ''
      return `<div class="tt-head">${escape(at)}</div>${rows.join('')}${range}`
    }

    chart.current?.setOption(
      {
        animation: false,
        textStyle: { fontFamily: 'Inter' },
        grid: mobile ? { left: 46, right: 12, top: 28, bottom: 26 } : { left: 70, right: 20, top: 36, bottom: 36 },
        tooltip: { trigger: 'axis', confine: true, formatter: tooltip, backgroundColor: paint('var(--pop)'), borderColor: paint('var(--line2)'), textStyle: { color: paint('var(--tx)') } },
        xAxis: {
          type: 'category',
          data: categories,
          boundaryGap: false,
          axisLine: { lineStyle: { color: paint('var(--line2)') } },
          axisTick: { show: false },
          axisLabel: mobile ? { color: paint('var(--tx3)'), hideOverlap: true } : { color: paint('var(--tx3)'), interval: 2 },
        },
        yAxis: {
          type: 'value',
          scale: true,
          axisLabel: { color: paint('var(--tx3)'), formatter: (v: number) => formatEuroShort(v) },
          splitLine: { lineStyle: { color: paint('var(--rule)') } },
        },
        series: [
          {
            id: 'actual',
            name: 'Actual',
            type: 'line',
            data: [...data.history, ...afterHistory],
            lineStyle: { width: 2.5, color: paint('var(--ln-actual)') },
            itemStyle: { color: paint('var(--ln-actual)') },
            areaStyle: { color: paint('var(--ch-test)') },
            symbolSize: 4,
            z: 6,
            markArea: {
              silent: true,
              itemStyle: { color: paint('var(--ch-test)') },
              label: { show: true, position: 'insideTop', color: paint('var(--tx3)'), formatter: 'Test period' },
              data: [[{ xAxis: categories[nHistory - data.testMonths.length] }, { xAxis: categories[nHistory - 1] }]],
            },
            markLine: {
              silent: true,
              symbol: 'none',
              lineStyle: { color: paint('var(--ch-ink)'), type: 'dashed', width: 1 },
              label: { show: true, position: 'end', color: paint('var(--ch-ink)'), fontWeight: 600, formatter: mobile ? 'Last actual' : `Last actual: ${categories[nHistory - 1]}` },
              data: [{ xAxis: categories[nHistory - 1] }],
            },
          },
          ...lines,
          ...band,
        ],
      },
      true,
    )
  }, [data, selected, hidden, resolved, mobile])

  return (
    <div
      ref={box}
      className="chart"
      role="img"
      aria-label={`${data.label}: ${data.history.length} months of history, the 6-month test and a 12-month forecast by each method. The list below has the test results.`}
    />
  )
}
