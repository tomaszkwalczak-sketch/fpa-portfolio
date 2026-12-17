import { useEffect, useState } from 'react'
import { PAGES } from './pages'

const STEPS = PAGES.filter((p) => p.tour)

/** The 7-step guided tour: one rail item highlighted at a time with one sentence (FORECAST_STUDIO.md section 2). */
export function Tour({ onClose }: { onClose: () => void }) {
  const [i, setI] = useState(0)
  const step = STEPS[i]
  const [top, setTop] = useState(80)

  useEffect(() => {
    const el = document.querySelector<HTMLElement>(`[data-tour="${step.id}"]`)
    el?.classList.add('tour')
    const tabs = el?.closest<HTMLElement>('.tabscroll') // the phone's tab bar scrolls sideways: bring the page the tour is talking about into view
    if (el && tabs) tabs.scrollLeft = el.offsetLeft - (tabs.clientWidth - el.offsetWidth) / 2
    if (el) setTop(Math.max(8, el.getBoundingClientRect().top - 8))
    return () => el?.classList.remove('tour')
  }, [step])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="tourcard" style={{ top }} role="dialog" aria-label="Guided tour">
      <div className="lbl">
        Step {i + 1} of {STEPS.length}
      </div>
      <p>{step.tour}</p>
      <div className="inrow" style={{ margin: 0 }}>
        <button type="button" className="btn sm" onClick={onClose}>
          Close
        </button>
        <span className="sp" />
        <button type="button" className="btn sm" disabled={i === 0} onClick={() => setI(i - 1)}>
          Back
        </button>
        <button type="button" className="btn sm p" onClick={() => (i === STEPS.length - 1 ? onClose() : setI(i + 1))}>
          {i === STEPS.length - 1 ? 'Done' : 'Next'}
        </button>
      </div>
    </div>
  )
}
