import { describe, expect, it } from 'vitest'
import { PAGES, REPORT_PAGE, REPORT_URL, imageUrl, reportUrl } from './content/report'
import { navHtml } from './content/nav'
import { capturedOn, shotHtml } from './report'

describe('the report config', () => {
  it('uses the public address with English formats, opened on the first page', () => {
    expect(REPORT_URL.startsWith('https://app.powerbi.com/view?r=')).toBe(true)
    expect(REPORT_URL.endsWith('&language=en-US')).toBe(true)
    expect(reportUrl()).toBe(`${REPORT_URL}&pageName=${PAGES[0].pageName}`)
  })
  it('has the four pages in the owner\'s order, each with a picture size', () => {
    expect(PAGES.map((p) => p.title)).toEqual(['Executive Overview', 'P&L Analysis', 'Forecast & Scenarios', 'Full-Year Outlook'])
    for (const p of PAGES) {
      expect(p.pageName).toMatch(/^[0-9a-f]{20}$/)
      expect(p.width).toBeGreaterThan(0)
      expect(p.height).toBeGreaterThan(0)
    }
  })
  it('sends the tile to the page of this site', () => {
    expect(REPORT_PAGE).toBe('/powerbi/')
  })
})

describe('the phone pictures', () => {
  it('give every page a title, a WebP with a JPEG fallback, its size and a link to the larger picture', () => {
    const html = shotHtml(PAGES[1], 1)
    expect(html).toContain('<h3>P&amp;L Analysis</h3>')
    expect(html).toContain(`<source type="image/webp" srcset="${imageUrl(PAGES[1], 'webp')}">`)
    expect(html).toContain(`<img src="${imageUrl(PAGES[1], 'jpg')}" width="${PAGES[1].width}" height="${PAGES[1].height}"`)
    expect(html).toContain(`href="${imageUrl(PAGES[1], 'jpg')}"`)
    expect(html).toContain('loading="lazy"')
  })
})

describe('the capture note', () => {
  it('writes the date out', () => {
    expect(capturedOn('2026-12-16')).toBe('16 Dec 2026')
  })
})

describe('the navigation on /powerbi/', () => {
  it('points back at the sections of the landing page', () => {
    expect(navHtml('/')).toBe('<a href="/#data">How it fits</a><a href="/#tour">Tour</a><a href="/#tools">Tools</a>')
    expect(navHtml()).toContain('<a href="#tools">Tools</a>')
  })
})
