import { describe, expect, it } from 'vitest'
import { TOOLS, isLive, type Tool } from './content/tools'
import { tileHtml } from './tiles'

const byId = (id: string) => TOOLS.find((t) => t.id === id) as Tool

describe('tools config', () => {
  it('lists the four tools once each', () => {
    expect(TOOLS.map((t) => t.id)).toEqual(['report', 'studio', 'invoice', 'reconciliation'])
  })
  it('has the two live tools today and the other two in progress', () => {
    expect(TOOLS.map((t) => t.status)).toEqual(['live', 'live', 'soon', 'soon'])
  })
  it('links Forecast Studio relatively, so every address of the site works', () => {
    expect(byId('studio').href).toBe('/forecast/')
  })
  it("links the report to its own page on this site (/powerbi/), not to Power BI", () => {
    expect(byId('report').href).toBe('/powerbi/')
  })
  it('gives every live tool an address and every copy a title', () => {
    for (const tool of TOOLS) {
      expect(tool.title.length).toBeGreaterThan(0)
      expect(tool.description.length).toBeGreaterThan(0)
      if (isLive(tool)) expect(tool.href).not.toBe('')
    }
  })
})

describe('tiles', () => {
  it('opens a live tool in a new tab, with the Live pill and the primary button', () => {
    const html = tileHtml(byId('studio'))
    expect(html).toContain('class="tile live reveal"')
    expect(html).toContain('<span class="pill">Live</span>')
    expect(html).toContain('<a class="btn primary" target="_blank" rel="noopener" href="/forecast/">Open Forecast Studio ↗</a>')
    expect(html).toContain('data-ui="studio"')
  })
  it('shows a tool in progress dimmed, with no link at all', () => {
    const html = tileHtml(byId('reconciliation'))
    expect(html).toContain('class="tile soon reveal"')
    expect(html).toContain('<span class="pill soon">In progress</span>')
    expect(html).toContain('<span class="btn" aria-disabled="true">Coming soon</span>')
    expect(html).not.toContain('href=')
    expect(tileHtml(byId('invoice'))).not.toContain('href=') // its address is configured but not used until it is live
  })
  it('turns an in-progress tool into a live one by changing only its status', () => {
    const live = tileHtml({ ...byId('invoice'), status: 'live' })
    expect(live).toContain('class="tile live reveal"')
    expect(live).toContain('<span class="pill">Live</span>')
    expect(live).toContain('target="_blank" rel="noopener" href="/invoices/"')
    expect(live).not.toContain('soon')
    expect(live).not.toContain('aria-disabled')
  })
  it('never makes a live tool without an address clickable', () => {
    expect(tileHtml({ ...byId('reconciliation'), status: 'live' })).toContain('class="tile soon reveal"')
  })
  it('uses no style attribute and escapes the copy', () => {
    for (const tool of TOOLS) expect(tileHtml(tool)).not.toMatch(/\sstyle\s*=/i)
    expect(tileHtml({ ...byId('studio'), title: 'A & <B>' })).toContain('A &amp; &lt;B&gt;')
  })
})
