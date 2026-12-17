// The /powerbi/ page: the embedded report on a laptop, four phone-sized images on a phone. Nothing is inline; the frame's address is set here
// (the Content-Security-Policy of this route allows frames from app.powerbi.com only).
import { esc } from './format'
import { navHtml } from './content/nav'
import { CAPTURED, DATA_AS_OF, PAGES, imageUrl, reportUrl, type ReportPage } from './content/report'
import { PHONE_QUERY } from './phone'

/** One image of a report page: WebP with a JPEG fallback; a tap opens the larger picture. */
export function shotHtml(page: ReportPage, index: number): string {
  const alt = `${page.title} page of the Management report: key visuals, English number formats`
  return (
    `<figure class="shot reveal"><figcaption><span class="mono">${index + 1} / ${PAGES.length}</span><h3>${esc(page.title)}</h3></figcaption>` +
    `<a href="${imageUrl(page, 'jpg')}" target="_blank" rel="noopener" aria-label="Open the ${esc(page.title)} image larger">` +
    `<picture><source type="image/webp" srcset="${imageUrl(page, 'webp')}">` +
    `<img src="${imageUrl(page, 'jpg')}" width="${page.width}" height="${page.height}" alt="${esc(alt)}" loading="lazy" decoding="async"></picture></a></figure>`
  )
}

/** "2026-12-16" as "16 Dec 2026". */
export function capturedOn(iso: string = CAPTURED): string {
  const [y, m, d] = iso.split('-').map(Number)
  return `${d} ${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][m - 1]} ${y}`
}

export function mountReport(root: ParentNode): void {
  const link = reportUrl()
  const nav = root.querySelector('#nav-links')
  if (nav) nav.innerHTML = navHtml('/')
  root.querySelectorAll<HTMLAnchorElement>('[data-report-link]').forEach((a) => (a.href = link))
  const list = root.querySelector('#shots')
  if (list) list.innerHTML = PAGES.map(shotHtml).join('')
  const note = root.querySelector('#shots-note')
  if (note) note.textContent = `Pictures of the public report in English formats, captured ${capturedOn()}, data to ${DATA_AS_OF.split(' (')[0]}. Tap one to open it larger.`

  // the report itself loads only where it is shown: not on a phone (the phone rule is the one of Forecast Studio)
  const frame = root.querySelector<HTMLIFrameElement>('#report-frame')
  const phone = matchMedia(PHONE_QUERY)
  const load = () => {
    if (frame && !frame.getAttribute('src') && !phone.matches) frame.src = link
  }
  load()
  phone.addEventListener('change', load)
}
