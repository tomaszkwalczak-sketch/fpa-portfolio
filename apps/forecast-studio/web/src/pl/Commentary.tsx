import { IconCircleCheck, IconSparkles } from '@tabler/icons-react'
import { aiCommentary } from '../api/client'
import type { Commentary as Text, PlRequest } from '../api/types'
import { useAiText } from '../app/aiText'
import { useToast } from '../app/toast'
import { Tip } from '../shell/Tip'
import { copyText } from './copy'

const TIP =
  'The program writes these points from the figures of this table, over the months both versions have, in € thousands. “Write with AI” asks Claude to write them instead, from the same figures; its text is shown only if every figure and direction in it matches. It cannot check the reasoning, so read it before you use it.'

/** The text under the P&L. Only the figures it is written from are sent to Claude; the visitor types nothing. */
export function Commentary({ text, compare, request, stale }: { text: Text | null; compare: string; request: PlRequest; stale: boolean }) {
  const ai = useAiText(aiCommentary, request)
  const toast = useToast()
  const lines = ai.lines ?? text?.lines ?? []
  return (
    <div className="card" data-testid="commentary">
      <div className="crow">
        <h3>
          <IconSparkles size={18} aria-hidden /> Board commentary <Tip text={TIP} />
        </h3>
        {text && (
          <span className={`tag${ai.lines ? ' t-acc' : ''}`} data-testid="commentary-source">
            {ai.lines ? (
              <>
                <IconCircleCheck size={14} aria-hidden /> Written by AI, figures checked
              </>
            ) : (
              'Written by the program'
            )}
          </span>
        )}
        <div className="sp" />
        {text && (
          <>
            <button type="button" className="btn sm" disabled={ai.pending || stale || Boolean(ai.unavailable)} onClick={ai.write}>
              {ai.pending ? 'Writing…' : ai.lines ? 'Write again' : 'Write with AI'}
            </button>
            <span className="lbl">uses 1 AI run</span>
            <button type="button" className="btn sm" disabled={stale} onClick={() => void copyText(text.basis, lines).then(() => toast.say('Copied'), toast.fail)}>
              Copy
            </button>
          </>
        )}
      </div>
      {text ? (
        <>
          <div className="lbl">{text.basis}</div>
          <ul className="commentary">
            {lines.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </>
      ) : (
        <div className="lbl">{compare === 'none' ? 'Choose something under “Compare with” to see commentary.' : 'There is no difference to comment on.'}</div>
      )}
      <div role="status">
        {ai.note && <div className="notice wait ainote">{ai.note}</div>}
        {text && ai.unavailable && !ai.note && <div className="lbl">{ai.unavailable} Everything else works as usual.</div>}
      </div>
    </div>
  )
}
