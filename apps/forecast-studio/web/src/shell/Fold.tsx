import { IconInfoCircle } from '@tabler/icons-react'
import { useId, useState, type ReactNode } from 'react'
import { useIsMobile } from './useIsMobile'

/**
 * A line of explanation. On a laptop it is shown as it is. On a phone it sits behind a small ⓘ that opens on a tap, so the
 * figures come first and the reading is one tap away.
 */
export function Fold({ children, label = 'What is this?', className }: { children: ReactNode; label?: string; className?: string }) {
  const mobile = useIsMobile()
  const [open, setOpen] = useState(false)
  const id = useId()
  if (!mobile) return <>{children}</>
  return (
    <span className={`fold${className ? ` ${className}` : ''}`}>
      <button type="button" className="foldbtn" aria-expanded={open} aria-controls={id} aria-label={label} onClick={() => setOpen(!open)}>
        <IconInfoCircle size={18} aria-hidden />
      </button>
      {open && (
        <span id={id} className="foldtext" role="note">
          {children}
        </span>
      )}
    </span>
  )
}
