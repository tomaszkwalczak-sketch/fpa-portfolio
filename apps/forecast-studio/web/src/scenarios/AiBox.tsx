import { IconSparkles } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { aiScenario } from '../api/client'
import type { AiScenario } from '../api/types'
import { requestOf, useAiStatus, useCalc } from '../app/data'
import { LOCKED_MESSAGE, useDraft, viewLockedMessage } from '../app/draft'
import { useToast } from '../app/toast'
import { formatEuroShort } from '../format'
import { Tip } from '../shell/Tip'
import { addScenario, isOwn, MAX_AI_TEXT, MAX_OWN_SCENARIOS, proposalInputs } from './ai'
import { answerQuestion, clearHistory, markApplied, outcome, readHistory, record, whenText, type Entry } from './history'
import { versusBase } from './model'
import { TIPS } from './tips'

/** "Describe a scenario": the words go to Claude, the proposal comes back checked and calculated, nothing changes until Apply. */
export function AiBox({ onApplied }: { onApplied: (id: string) => void }) {
  const { draft, loaded, workflow, change, viewing } = useDraft()
  const toast = useToast()
  const queries = useQueryClient()
  const status = useAiStatus().data
  const [text, setText] = useState('')
  const calc = useCalc()
  const [proposal, setProposal] = useState<{ out: AiScenario; inputs: string; entry: string | null; text: string } | null>(null)
  const [added, setAdded] = useState<{ id: string; name: string } | null>(null) // said after Apply, until the next request
  const [history, setHistory] = useState<Entry[]>(() => readHistory()) // this browser only, never on the server (FS-51)
  // `answer` is set when the visitor clicked an answer to the AI's one question: the same words go again, with the answer (a second run)
  const ask = useMutation({
    mutationFn: (sent: { text: string; inputs: string; answer?: { label: string; says: string; entry: string | null } }) =>
      aiScenario({ ...requestOf(draft), text: sent.text, clarification: sent.answer?.says ?? '' }),
    onSuccess: (out, sent) => {
      if (sent.answer?.entry) {
        setHistory(answerQuestion(history, sent.answer.entry, sent.answer.label, out))
        setProposal({ out, inputs: sent.inputs, entry: sent.answer.entry, text: sent.text })
        return
      }
      const kept = record(history, sent.text, out)
      setHistory(kept.list)
      setProposal({ out, inputs: sent.inputs, entry: kept.entry?.id ?? null, text: sent.text })
    },
    onSettled: () => queries.invalidateQueries({ queryKey: ['ai-status'] }),
  })

  const blocked = viewing
    ? viewLockedMessage(viewing.name)
    : workflow.status === 'Published'
      ? LOCKED_MESSAGE
      : draft.custom.length >= MAX_OWN_SCENARIOS
        ? `You have ${MAX_OWN_SCENARIOS} scenarios of your own. Remove one to make room.`
        : status && !status.available
          ? `${status.message} Everything else works as usual.`
          : null

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (blocked || !loaded || ask.isPending || !text.trim()) return
    setProposal(null)
    setAdded(null)
    ask.mutate({ text: text.trim(), inputs: proposalInputs(draft) })
  }

  return (
    <div className="card aibox" data-testid="ai-box">
      <h3>
        <IconSparkles size={18} aria-hidden /> Describe a scenario <Tip text={TIPS.ai} />
      </h3>
      <form className="inrow" onSubmit={submit}>
        <input
          type="text"
          className="input aitext"
          aria-label="Describe a scenario in plain English"
          placeholder="For example: EUR/USD at 1.20, EMEA churn up 2 points, hiring freeze in R&D for Q1"
          maxLength={MAX_AI_TEXT}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="submit" className="btn p" disabled={Boolean(blocked) || !loaded || ask.isPending || !text.trim()}>
          {ask.isPending ? 'Generating…' : 'Generate'}
        </button>
        <span className="lbl">uses 1 AI run</span>
      </form>
      <div className="lbl">
        Your description is sent to Claude, the AI made by Anthropic. Don’t type anything personal or confidential. The last five requests are
        kept in this browser only, not on our servers.
      </div>
      {blocked && (
        <div className="notice wait ainote" role="status" data-testid="ai-blocked">
          {blocked}
        </div>
      )}
      {ask.isError && (
        <div className="notice err ainote" role="alert">
          {ask.error.message}
        </div>
      )}
      <div role="status">
        {proposal?.out.question && (
          <Question
            question={proposal.out.question}
            busy={ask.isPending || Boolean(blocked)}
            onAnswer={(a) =>
              ask.mutate({ text: proposal.text, inputs: proposalInputs(draft), answer: { label: a.label, says: a.says, entry: proposal.entry } })
            }
            onDiscard={() => setProposal(null)}
          />
        )}
        {proposal && !proposal.out.question && (
          <Proposal
            out={proposal.out}
            stale={proposal.inputs !== proposalInputs(draft) || isOwn(draft, proposal.out.id)}
            locked={workflow.status === 'Published' || viewing !== null}
            onDiscard={() => setProposal(null)}
            onApply={() => {
              const { id, name, drivers } = proposal.out
              change((d) => addScenario(d, id, name, drivers!))
              onApplied(id)
              if (proposal.entry) setHistory(markApplied(history, proposal.entry, name))
              setAdded({ id, name })
              setProposal(null)
              setText('')
              toast.say(`${name} added`)
            }}
          />
        )}
        {added && !proposal && <Added id={added.id} name={added.name} scenarioName={calc.data?.scenarios.find((s) => s.id === draft.ui.selected)?.name ?? 'Base'} />}
      </div>
      {history.length > 0 && <History list={history} onUse={setText} onClear={() => setHistory(clearHistory())} />}
    </div>
  )
}

/** After Apply: Base is untouched, and where the new scenario is and how to see it everywhere. */
function Added({ id, name, scenarioName }: { id: string; name: string; scenarioName: string }) {
  const { draft, change } = useDraft()
  const shown = draft.ui.selected === id
  return (
    <div className="notice wait ainote" data-testid="ai-added">
      {shown ? (
        <>
          <b>{name}</b> was added as a new scenario and is now shown on every page. Base is unchanged.
        </>
      ) : (
        <>
          <b>{name}</b> was added as a new scenario below. Base is unchanged, and every page still shows {scenarioName}. To see {name} on every page, use
          “Show on all pages” on its card, the button here, or the scenario switch in the version menu.
          <button type="button" className="btn sm" onClick={() => change((d) => ({ ui: { ...d.ui, selected: id } }))}>
            Show on all pages
          </button>
        </>
      )}
    </div>
  )
}

/** The last requests: a click opens the answer as it was shown, and says whether it became a scenario. */
function History({ list, onUse, onClear }: { list: Entry[]; onUse: (text: string) => void; onClear: () => void }) {
  const [open, setOpen] = useState<string | null>(null)
  return (
    <div className="aihist" data-testid="ai-history">
      <h4>
        Your last requests <Tip text={TIPS.aiHistory} />
        <span className="sp" />
        <button type="button" className="btn sm" onClick={onClear}>
          Clear history
        </button>
      </h4>
      <ul>
        {list.map((e) => (
          <li key={e.id}>
            <button type="button" className="hist-row" aria-expanded={open === e.id} onClick={() => setOpen(open === e.id ? null : e.id)}>
              <span className="hist-text">{e.text}</span>
              <span className="lbl">
                {whenText(e.at)} · {outcome(e)}
              </span>
            </button>
            {open === e.id && (
              <div className="hist-body" data-testid="ai-history-entry">
                {e.asked && (
                  <p className="lbl" data-testid="ai-history-asked">
                    You were asked: {e.asked.question} {e.asked.answer ? `You answered: ${e.asked.answer}.` : 'You did not answer.'}
                  </p>
                )}
                {!e.out.question && <Proposal out={e.out as AiScenario} record stale={false} locked onApply={() => undefined} onDiscard={() => undefined} />}
                <button type="button" className="btn sm" onClick={() => onUse(e.text)}>
                  Use this text again
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** The AI's one question about an ambiguous description: the answers are buttons, and the one you click goes back as a second run. */
function Question({
  question,
  busy,
  onAnswer,
  onDiscard,
}: {
  question: NonNullable<AiScenario['question']>
  busy: boolean
  onAnswer: (answer: { label: string; says: string }) => void
  onDiscard: () => void
}) {
  return (
    <div className="airesult" data-testid="ai-question">
      <h4>One question before anything is proposed</h4>
      <p>{question.text}</p>
      <div className="inrow aianswers">
        {question.answers.map((a) => (
          <button key={a.label} type="button" className="btn aianswer" data-testid="ai-answer" disabled={busy} onClick={() => onAnswer(a)}>
            <b>{a.label}</b>
            <span className="lbl">{a.says}</span>
          </button>
        ))}
      </div>
      <div className="lbl">Answering uses 1 AI run. Your description is sent again with the answer you click. Nothing changes until you press Apply.</div>
      <div className="inrow">
        <button type="button" className="btn" onClick={onDiscard}>
          Close
        </button>
      </div>
    </div>
  )
}

interface ProposalProps {
  out: AiScenario
  /** A past request in the history: read-only, so no Apply and no Discard. */
  record?: boolean
  stale: boolean
  locked: boolean
  onApply: () => void
  onDiscard: () => void
}

export function Proposal({ out, record = false, stale, locked, onApply, onDiscard }: ProposalProps) {
  if (out.status !== 'ok')
    return (
      <div className="notice wait ainote" data-testid="ai-unavailable">
        {out.message} Your forecast is unchanged.
      </div>
    )
  const changes = out.changes ?? []
  const ignored = out.ignored ?? []
  const effect = out.effect ?? []
  const months = changes.some((c) => c.months)
  const usable = changes.length > 0 && (record || Boolean(out.drivers))
  return (
    <div className="airesult" data-testid="ai-result">
      {usable ? (
        <>
          <h4>Proposed changes to Base</h4>
          <div className="scrollx">
            <table className="t">
              <thead>
                <tr>
                  <th className="st">Driver</th>
                  <th>Base now</th>
                  <th>New</th>
                  {months && <th>Months</th>}
                </tr>
              </thead>
              <tbody>
                {changes.map((c, i) => (
                  <tr key={i}>
                    <td className="st">
                      {c.label}
                      {c.read && (
                        <div className="lbl" data-testid="ai-read">
                          Read as: {c.read}
                        </div>
                      )}
                      {c.reason && <div className="lbl">{c.reason}</div>}
                    </td>
                    <td>{c.before}</td>
                    <td>
                      <b>{c.after}</b>
                    </td>
                    {months && <td>{c.months}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <div className="notice wait ainote">Nothing in that description could be applied. Your forecast is unchanged.</div>
      )}
      {ignored.length > 0 && (
        <>
          <h4>
            Left out <Tip text={TIPS.aiLeftOut} />
          </h4>
          <ul data-testid="ai-ignored">
            {ignored.map((x, i) => (
              <li key={i}>
                <b>{x.what}</b>: {x.why}
              </li>
            ))}
          </ul>
        </>
      )}
      {(out.notes ?? []).map((note, i) => (
        <p key={i} className="lbl">
          {note}
        </p>
      ))}
      {effect.length > 0 && (
        <>
          <h4>
            What it does <Tip text={TIPS.aiEffect} />
          </h4>
          <div className="scrollx">
            <table className="t" data-testid="ai-effect">
              <thead>
                <tr>
                  <th className="st">Measure</th>
                  <th>Base</th>
                  <th>With these changes</th>
                  <th>Difference</th>
                </tr>
              </thead>
              <tbody>
                {effect.map((e) => {
                  const delta = versusBase(e.proposed, e.base)
                  return (
                    <tr key={e.id}>
                      <td className="st">{e.label}</td>
                      <td>{formatEuroShort(e.base)}</td>
                      <td>{formatEuroShort(e.proposed)}</td>
                      <td className={delta.tone}>{delta.text}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
      {!record && usable && stale && <div className="notice wait ainote">Your drivers, adjustments or scenarios changed after this was generated. Generate it again.</div>}
      {!record && (
        <div className="inrow">
          {usable && (
            <>
              <button type="button" className="btn p" disabled={stale || locked} onClick={onApply}>
                Apply as new scenario
              </button>
              <Tip text={TIPS.aiApply} />
            </>
          )}
          <button type="button" className="btn" onClick={onDiscard}>
            {usable ? 'Discard' : 'Close'}
          </button>
        </div>
      )}
    </div>
  )
}
