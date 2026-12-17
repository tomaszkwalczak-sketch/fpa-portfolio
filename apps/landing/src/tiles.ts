// The tool tiles, and the status of every tool shown in the hero fan and in the diagram. All of it is driven by src/content/tools.ts.
import { esc } from './format'
import { isLive, type Tool } from './content/tools'

/** One tile. A live tool has the Live pill and a button that opens it in a new tab; one in progress is dimmed and has no link. */
export function tileHtml(tool: Tool): string {
  const live = isLive(tool) && tool.href !== ''
  const pill = live ? '<span class="pill">Live</span>' : '<span class="pill soon">In progress</span>'
  const button = live
    ? `<a class="btn primary" target="_blank" rel="noopener" href="${esc(tool.href)}">${esc(tool.openLabel)}</a>`
    : '<span class="btn" aria-disabled="true">Coming soon</span>'
  return (
    `<article class="tile ${live ? 'live' : 'soon'} reveal" tabindex="0" data-tool="${esc(tool.id)}">` +
    `<div class="tile-ui"><div data-ui="${esc(tool.id)}"></div></div>` +
    `<div class="top"><h3>${esc(tool.title)}</h3>${pill}</div>` +
    `<p class="desc">${esc(tool.description)}</p>${button}</article>`
  )
}

export function renderTiles(grid: Element, tools: Tool[]): void {
  grid.innerHTML = tools.map(tileHtml).join('')
}

/** Dims what is not live yet: its hero preview (with the "In progress" tag), its diagram node and its two lines. Safe to run again. */
export function applyStatus(root: ParentNode, tools: Tool[]): void {
  for (const tool of tools) {
    const soon = !isLive(tool)
    root.querySelectorAll<HTMLElement>(`.fan-card[data-ui="${tool.id}"]`).forEach((card) => {
      card.classList.toggle('soon', soon)
      if (soon) card.dataset.tag = 'In progress'
      else delete card.dataset.tag
    })
    root.querySelectorAll(`.dia [data-tool="${tool.id}"]`).forEach((el) => el.classList.toggle('soon', soon))
  }
}

/**
 * On a touch screen there is no hover, so a tap on a preview opens (zooms) its tile and a second tap closes it.
 * With a mouse the hover does it, and a click must not leave the tile zoomed.
 */
export function wireTouchOpen(root: ParentNode): void {
  if (!matchMedia('(hover: none)').matches) return
  root.querySelectorAll<HTMLElement>('.tile-ui').forEach((ui) => ui.addEventListener('click', () => ui.closest('.tile')?.classList.toggle('open')))
}
