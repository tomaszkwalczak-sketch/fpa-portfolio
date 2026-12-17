// Guards for the site's rules (docs/DEPLOYMENT.md, Content-Security-Policy): nothing inline, nothing from a CDN, search engines let in, one canonical address.
import { describe, expect, it } from 'vitest'
import config from '../public/staticwebapp.config.json'
import html from '../index.html?raw'
import reportHtml from '../powerbi/index.html?raw'

// every stylesheet and every source file (not the tests) is checked, so a new file is covered without touching this list
const css = Object.values(import.meta.glob<string>('./styles/*.css', { query: '?raw', import: 'default', eager: true }))
const code = Object.values(import.meta.glob<string>(['./*.ts', '!./*.test.ts'], { query: '?raw', import: 'default', eager: true }))
const sources = [html, reportHtml, ...css, ...code]

describe('powerbi/index.html', () => {
  it('has no inline style, style attribute, inline script or handler, and has its canonical link and no noindex', () => {
    expect(reportHtml).not.toMatch(/<style/i)
    expect(reportHtml).not.toMatch(/\sstyle\s*=/i)
    for (const script of reportHtml.match(/<script[^>]*>/gi) ?? []) expect(script).toMatch(/\ssrc=/)
    expect(reportHtml).not.toMatch(/\son[a-z]+\s*=/i)
    expect(reportHtml).not.toContain('noindex')
    expect(reportHtml).toContain('<link rel="canonical" href="https://www.fpa-portfolio.com/powerbi/">')
  })
  it('has a frame with no address in the HTML (it is set in code, and only where the frame is shown)', () => {
    expect(reportHtml).toMatch(/<iframe[^>]*id="report-frame"/)
    expect(reportHtml).not.toMatch(/<iframe[^>]*\ssrc=/)
    expect(reportHtml).toContain('src="/src/main.ts"')
  })
  it('has the big button of the phone version, with the owner\'s words', () => {
    expect(reportHtml).toContain('Open the interactive report — best on a laptop or turned sideways')
  })
})

describe('index.html', () => {
  it('has no inline style block, no style attribute and no inline script', () => {
    expect(html).not.toMatch(/<style/i)
    expect(html).not.toMatch(/\sstyle\s*=/i)
    for (const script of html.match(/<script[^>]*>/gi) ?? []) expect(script).toMatch(/\ssrc=/)
    expect(html).not.toMatch(/\son[a-z]+\s*=/i) // no inline event handlers
  })
  it('lets the search engines in, names one canonical address, and has the title the smoke test looks for', () => {
    expect(html).not.toContain('noindex')
    expect(html).toContain('<link rel="canonical" href="https://www.fpa-portfolio.com/">')
    expect(html).toContain('FP&amp;A Portfolio')
  })
  it('loads the pre-warm script and the page script from this site', () => {
    expect(html).toContain('src="/prewarm.js"')
    expect(html).toContain('src="/src/main.ts"')
  })
  it('has every section the navigation links to', () => {
    for (const id of ['hero', 'data', 'tour', 'tools']) expect(html).toContain(`id="${id}"`)
  })
  it('has no placeholder text of its own: the frame is filled by src/tour.ts', () => {
    expect(html).not.toContain('Video placeholder')
    expect(html).toMatch(/<div class="frame" id="frame"><\/div>/)
  })
  it('has no mockup badge', () => {
    expect(html.toLowerCase()).not.toContain('mockup')
  })
})

describe('no outside resources', () => {
  it('mentions no web address that the page would load from', () => {
    // the exceptions: the Power BI report's public address, which is only ever a link the visitor follows (src/content/tools.ts),
    // and the site's own canonical address
    for (const text of sources) expect(text).not.toMatch(/https?:\/\/(?!www\.w3\.org|www\.fpa-portfolio\.com\/|app\.powerbi\.com\/view\?r=)/)
  })
  it('imports no stylesheet by address', () => {
    for (const text of css) expect(text).not.toMatch(/@import|url\(\s*['"]?https?:/)
  })
})

describe('the routes of staticwebapp.config.json', () => {
  const routes = config.routes as { route: string; headers?: Record<string, string>; redirect?: string }[]
  /** Azure ignores a trailing slash and the closing "*" when it compares routes, and refuses the deploy when two rules come out the same. */
  const key = (route: string) => route.replace(/\*$/, '').replace(/\/+$/, '')
  /** Which paths a rule matches, as the Azure documentation describes a rule that ends in "*": every path that starts with the text before it. */
  const matches = (route: string, path: string) => (route.endsWith('*') ? path.startsWith(route.slice(0, -1)) : path === route)
  const policy = (route: string) => routes.find((r) => r.route === route)?.headers?.['Content-Security-Policy'] ?? ''

  it('has no two rules for the same route (with or without the trailing slash or the star)', () => {
    const keys = routes.map((r) => key(r.route))
    expect(keys.filter((k, i) => keys.indexOf(k) !== i)).toEqual([])
  })
  it('would notice the mistake that stopped the deploy of 7.5: "/powerbi" and "/powerbi/" are one route', () => {
    expect(key('/powerbi')).toBe(key('/powerbi/'))
    expect(key('/powerbi/*')).toBe(key('/powerbi'))
    expect(key('/powerbi*')).toBe(key('/powerbi/'))
  })
  it('has no redirect rule (the folder is served at /powerbi and /powerbi/ by Azure itself; a redirect between the two would loop)', () => {
    for (const r of routes) expect(r.redirect).toBeUndefined()
  })
  it('lets only /powerbi and the files under it frame app.powerbi.com, and nothing else on the site', () => {
    expect(config.globalHeaders['Content-Security-Policy']).not.toContain('powerbi')
    const framing = routes.filter((r) => r.headers?.['Content-Security-Policy']?.includes('frame-src https://app.powerbi.com'))
    expect(framing.map((r) => r.route)).toEqual(['/powerbi*'])
    for (const path of ['/powerbi', '/powerbi/', '/powerbi/index.html']) expect(matches('/powerbi*', path)).toBe(true)
    for (const path of ['/', '/index.html', '/forecast/', '/forecast/index.html', '/assets/main.js', '/media/powerbi/executive.webp', '/robots.txt']) {
      expect(routes.filter((r) => matches(r.route, path))).toEqual([])
    }
  })
  it('gives that route a policy that is the usual one plus the one frame source, and no other address', () => {
    const rule = policy('/powerbi*')
    expect(rule).toContain('frame-src https://app.powerbi.com;')
    expect(rule).toContain("default-src 'self'")
    expect(rule).not.toContain('unsafe-inline')
    expect(rule).toContain("frame-ancestors 'none'")
    expect(rule.match(/https?:\/\/[^\s;]+/g)).toEqual(['https://app.powerbi.com'])
  })
  it('leaves our own pages unframeable', () => {
    expect(config.globalHeaders['X-Frame-Options']).toBe('DENY')
    expect(config.globalHeaders['Content-Security-Policy']).toContain("frame-ancestors 'none'")
  })
})

describe('static web app settings', () => {
  const csp = config.globalHeaders['Content-Security-Policy']
  it('keeps the policy the page was written for', () => {
    expect(csp).toContain("default-src 'self'")
    expect(csp).toContain("style-src 'self'")
    expect(csp).toContain("font-src 'self'")
    expect(csp).not.toContain('unsafe-inline')
  })
  it('lets the page play its own video and show its own poster: media and images come from this site only', () => {
    const policy = Object.fromEntries(csp.split(';').map((d) => d.trim().split(/\s+(.*)/s)))
    expect(policy['media-src'] ?? policy['default-src']).toBe("'self'") // media-src is not set, so default-src 'self' applies
    expect(policy['img-src']).toBe("'self' data:")
  })
  it('sends no header that keeps search engines out, and keeps the /forecast/ fallback', () => {
    expect(Object.keys(config.globalHeaders)).not.toContain('X-Robots-Tag')
    expect(config.navigationFallback.rewrite).toBe('/forecast/index.html')
  })
})
