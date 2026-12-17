// Smooth scrolling (Lenis, bundled locally, same settings as the mockup) and the in-page links. Nothing is loaded from a CDN.
import Lenis from 'lenis'

export interface Smooth {
  scrollTo(y: number, duration?: number): void
}

/** Starts Lenis unless the visitor prefers reduced motion. Returns a scroller that works either way. */
export function startSmoothScroll(reduce: boolean): Smooth {
  let lenis: Lenis | null = null
  if (!reduce) {
    try {
      lenis = new Lenis({ lerp: 0.085, wheelMultiplier: 0.95 })
      const frame = (time: number) => {
        lenis?.raf(time)
        requestAnimationFrame(frame)
      }
      requestAnimationFrame(frame)
    } catch {
      lenis = null
    }
  }
  return {
    scrollTo(y, duration = 1.6) {
      if (lenis) lenis.scrollTo(y, { duration })
      else scrollTo({ top: y, behavior: reduce ? 'auto' : 'smooth' })
    },
  }
}

/**
 * Where a link to `#id` must scroll to: the top of the element's own slot in the page, worked out from the heights of what comes before it.
 * Reading the element's current position would be wrong for the layers that pin (position: sticky): once pinned they always report 0.
 */
export function anchorTop(target: HTMLElement): number {
  let top = 0
  for (let before = target.previousElementSibling; before; before = before.previousElementSibling) {
    const style = getComputedStyle(before)
    top += (before as HTMLElement).offsetHeight + parseFloat(style.marginTop) + parseFloat(style.marginBottom)
  }
  top += parseFloat(getComputedStyle(target).marginTop)
  const parent = target.parentElement
  return (parent ? parent.getBoundingClientRect().top + scrollY : 0) + top
}

/** Makes every in-page link scroll smoothly to its target. */
export function wireAnchors(smooth: Smooth): void {
  document.querySelectorAll<HTMLAnchorElement>('a[href^="#"]').forEach((a) => {
    a.addEventListener('click', (event) => {
      const id = a.getAttribute('href') ?? ''
      if (id.length < 2) return
      const target = document.querySelector<HTMLElement>(id)
      if (!target) return
      event.preventDefault()
      smooth.scrollTo(anchorTop(target))
    })
  })
}
