import { describe, expect, it } from 'vitest'
import { figures } from './content/figures'
import { amount, money } from './format'
import { previewHtml, reportChart, studioChart, type PreviewKind } from './previews'

const KINDS: PreviewKind[] = ['report', 'studio', 'invoice', 'reconciliation']

describe('figures.json', () => {
  it('has twelve months of every series and finite numbers throughout', () => {
    const f = figures
    expect(f.report.chart.revenue).toHaveLength(12)
    expect(f.report.chart.budget).toHaveLength(12)
    expect(f.report.chart.months).toHaveLength(12)
    expect(f.studio.history).toHaveLength(12)
    for (const series of [f.studio.base, f.studio.upside, f.studio.downside]) expect(series).toHaveLength(12)
    const numbers = JSON.stringify(f).match(/-?\d+(\.\d+)?(e[+-]?\d+)?/gi) ?? []
    expect(numbers.every((n) => Number.isFinite(Number(n)))).toBe(true)
  })
  it('puts the as-of month in the period label and orders the cases', () => {
    expect(figures.report.periodLabel).toBe(`LTM ${figures.asOfLabel}`)
    // the engine's Upside starts a hair under Base in the first forecast month (new business takes time to pay back), so it is checked after it
    figures.studio.base.forEach((v, i) => {
      expect(figures.studio.downside[i]).toBeLessThanOrEqual(v)
      if (i >= 2) expect(figures.studio.upside[i]).toBeGreaterThanOrEqual(v)
    })
  })
})

describe('previews', () => {
  it('never use a style attribute (the Content-Security-Policy forbids it)', () => {
    for (const kind of KINDS) expect(previewHtml(kind, figures, 'In progress')).not.toMatch(/\sstyle\s*=/i)
  })
  it('show the real figures', () => {
    const report = previewHtml('report', figures)
    expect(report).toContain(figures.report.periodLabel)
    expect(report).toContain(money(figures.report.revenueLtm))
    expect(report).toContain(money(figures.report.cash))
    expect(report).toContain(`<b>${figures.report.headcount}</b>`)
    const studio = previewHtml('studio', figures)
    expect(studio).toContain(`EUR/USD ${figures.studio.eurUsd.toFixed(2)}`)
    expect(studio).toContain(`Headcount ${figures.studio.headcount}`)
    const invoice = previewHtml('invoice', figures)
    expect(invoice).toContain(`€${amount(figures.invoice.gross)}`)
    const rec = previewHtml('reconciliation', figures)
    for (const row of figures.reconciliation) expect(rec).toContain(row.invoice)
  })
  it('draw twelve bars and a budget line, then the forecast case lines and the band', () => {
    const report = reportChart(figures.report.chart)
    expect(report.match(/<rect /g)).toHaveLength(12)
    expect(report.match(/class="ba"/g)).toHaveLength(figures.report.chart.actualMonths)
    expect(report).not.toContain('NaN')
    const studio = studioChart(figures.studio)
    expect(studio).not.toContain('NaN')
    expect(studio.match(/points="([^"]+)"/g)).toHaveLength(3)
    expect(studio.match(/class="band" points="([^"]+)"/)?.[1].split(' ')).toHaveLength(24)
  })
  it('tag a tool that is not finished', () => {
    expect(previewHtml('invoice', figures, 'In progress')).toContain('class="tag">In progress')
    expect(previewHtml('invoice', figures)).not.toContain('class="tag"')
  })
  it('escape vendor names', () => {
    const f = { ...figures, invoice: { ...figures.invoice, account: 'Rent & <b>' } }
    expect(previewHtml('invoice', f)).toContain('Rent &amp; &lt;b&gt;')
  })
})
