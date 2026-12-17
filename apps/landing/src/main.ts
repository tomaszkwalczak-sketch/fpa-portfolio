// Fonts are bundled (the Content-Security-Policy allows font-src 'self' only): the same Inter and JetBrains Mono as the mockup.
import '@fontsource/inter/latin-300.css'
import '@fontsource/inter/latin-400.css'
import '@fontsource/inter/latin-500.css'
import '@fontsource/inter/latin-600.css'
import '@fontsource/inter/latin-700.css'
import '@fontsource/jetbrains-mono/latin-400.css'
import '@fontsource/jetbrains-mono/latin-500.css'
import './styles/base.css'
import './styles/hero.css'
import './styles/previews.css'
import './styles/data.css'
import './styles/tour.css'
import './styles/tools.css'
import './styles/powerbi.css'
import './styles/phone.css' // last: it overrides the laptop layout, but only inside the phone query

import { figures } from './content/figures'
import { renderPreviews } from './previews'
import { startReveal, startScenes } from './scenes'
import { isPhone, isTouch } from './phone'
import { anchorTop, startSmoothScroll, wireAnchors } from './smooth'
import { NAV, navHtml } from './content/nav'
import { mountVideo } from './tour'
import { tourVideo } from './content/video'
import { mountReport } from './report'
import { TOOLS } from './content/tools'
import { applyStatus, renderTiles, wireTouchOpen } from './tiles'

document.body.classList.remove('nojs')

/** The landing page itself. */
function startLanding(): void {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches

  /** Links of the navigation and the hero buttons (the list is in src/content/nav.ts, shared with /powerbi/). */
  const nav = document.querySelector('#nav-links')
  if (nav) nav.innerHTML = navHtml()
  const cta = document.querySelector('#hero-cta')
  if (cta) {
    cta.innerHTML = '<a class="btn primary" href="#data">See how it fits ↓</a><a class="btn" href="#tools">Skip to the tools</a>'
  }

  const grid = document.querySelector('#tool-grid')
  if (grid) renderTiles(grid, TOOLS)
  applyStatus(document, TOOLS) // before the previews, which read the "In progress" tag
  renderPreviews(document, figures)
  wireTouchOpen(document)
  const frame = document.querySelector<HTMLElement>('#frame')
  if (frame) mountVideo(frame, tourVideo)
  // smooth scrolling (Lenis) only with a mouse wheel: on a touch screen the native scrolling is kept
  wireAnchors(startSmoothScroll(reduce || isTouch() || isPhone()))
  startScenes(reduce)
  startReveal()

  // a link from another page (/powerbi/ has "/#tools"): the browser would jump to the section's own position, which is wrong for the pinned
  // layers, so once the page has its final size the same landing spot as the in-page links is used
  const arrived = () => {
    const target = NAV.some((l) => `#${l.id}` === location.hash) ? document.querySelector<HTMLElement>(location.hash) : null
    if (target) scrollTo({ top: anchorTop(target), behavior: 'auto' })
  }
  if (location.hash) {
    if (document.readyState === 'complete') arrived()
    else addEventListener('load', arrived, { once: true })
  }
}

// one script and one stylesheet serve both pages: the landing page and /powerbi/ (powerbi/index.html), which says so in data-page
if (document.body.dataset.page === 'powerbi') {
  mountReport(document)
  startReveal()
} else {
  startLanding()
}
