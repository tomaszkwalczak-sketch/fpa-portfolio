import { IconHelpCircle } from '@tabler/icons-react'

/** The (?) next to a title or a tile. The text shows on hover and on keyboard focus. `left`: for a (?) near the right edge; `up`: near the bottom of a table. */
export function Tip({ text, left, up }: { text: string; left?: boolean; up?: boolean }) {
  return (
    <span className={`q${left ? ' left' : ''}${up ? ' up' : ''}`} tabIndex={0} aria-label={`Help: ${text}`}>
      <IconHelpCircle size={16} aria-hidden />
      <span className="tip" role="tooltip">
        {text}
      </span>
    </span>
  )
}
