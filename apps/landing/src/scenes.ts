// The scroll-driven scenes: progress bar, hero text fading and shrinking, the fan of previews rising. Styles are set through CSSOM
// (element.style.x = ...), which the Content-Security-Policy allows; a style attribute in the HTML would not be allowed.
import { isPhone } from './phone'

export const clamp = (v: number, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v))

/** The fan cards' resting tilt and offset, as in the CSS (degrees, pixels). */
export const FAN = [
  { rotate: -5, drop: 30 },
  { rotate: -1.5, drop: 0 },
  { rotate: 1.5, drop: 0 },
  { rotate: 5, drop: 30 },
]

/** How far the cards have risen and straightened at scroll progress p (0 to 1 over the first screen). */
export function fanTransform(index: number, p: number): string {
  const { rotate, drop } = FAN[index]
  const rise = 120 + (index % 2) * 40
  return `translateY(${drop - p * rise}px) rotate(${rotate * (1 - p)}deg)`
}

export function heroTransform(p: number): { opacity: string; transform: string } {
  return { opacity: String(Math.max(0, 1 - p * 1.1)), transform: `translateY(${-p * 60}px) scale(${1 - p * 0.06})` }
}

const ease = (t: number) => 1 - Math.pow(1 - t, 3)

/** The tour frame: grows from 62% to full size while its layer rises and pins; `top` is the layer's distance from the top of the screen. */
export function frameState(top: number, vh: number): { scale: number; radius: number } {
  const t = ease(clamp((vh * 0.55 - top) / (vh * 1.05)))
  const scale = 0.62 + 0.38 * t
  return { scale, radius: (28 * (1 - t) + 4) / scale } // the radius is divided by the scale so the corners look the same size
}

/** Removes what the scroll scenes set, for when a window becomes a phone (a phone's sections are plain, un-pinned blocks). */
function clearScenes(elements: (HTMLElement | null)[]): void {
  for (const el of elements) {
    if (!el) continue
    el.style.removeProperty('transform')
    el.style.removeProperty('opacity')
    el.style.removeProperty('border-radius')
  }
}

export function startScenes(reduce: boolean): void {
  const heroText = document.querySelector<HTMLElement>('.hero-text')
  const cards = [...document.querySelectorAll<HTMLElement>('.fan-card')]
  const bar = document.querySelector<HTMLElement>('#bar')
  const tour = document.querySelector<HTMLElement>('#tour')
  const frame = document.querySelector<HTMLElement>('#frame')
  let queued = false
  let applied = false // the scenes have set styles that a phone must not keep

  const tick = () => {
    queued = false
    const y = scrollY
    const vh = innerHeight
    const room = document.documentElement.scrollHeight - vh
    if (bar) bar.style.width = `${room > 0 ? (y / room) * 100 : 0}%`
    // on a phone the page is plain blocks that scroll normally: no pinned hero, no rising fan, no growing frame
    if (isPhone()) {
      if (applied) clearScenes([heroText, frame, ...cards])
      applied = false
      return
    }
    applied = true
    if (y < vh * 1.4) {
      const p = clamp(y / vh)
      if (heroText) {
        const t = heroTransform(p)
        heroText.style.opacity = t.opacity
        // with reduced motion the text still fades, but nothing moves or scales
        if (!reduce) heroText.style.transform = t.transform
      }
      if (!reduce) cards.forEach((card, i) => (card.style.transform = fanTransform(i, p)))
    }
    // with reduced motion the frame simply stays at full size
    if (!reduce && tour && frame) {
      const state = frameState(tour.getBoundingClientRect().top, vh)
      frame.style.transform = `scale(${state.scale})`
      frame.style.borderRadius = `${state.radius}px`
    }
  }
  const request = () => {
    if (queued) return
    queued = true
    requestAnimationFrame(tick)
  }
  addEventListener('scroll', request, { passive: true })
  addEventListener('resize', request)
  tick()
}

/** Reveal on view: adds .in to every .reveal element once 20% of it is visible. */
export function startReveal(): void {
  const seen = new IntersectionObserver(
    (entries) =>
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('in')
          seen.unobserve(entry.target)
        }
      }),
    { threshold: 0.2 },
  )
  document.querySelectorAll('.reveal').forEach((el) => seen.observe(el))
}
