// Publish (FORECAST_STUDIO.md section 5.8): checks, Submit, Approve as CFO, Publish, and the success card.
// Every check and every published figure comes from the API; the page only shows them.
import { IconAlertTriangle, IconCircleCheck, IconCircleX, IconExternalLink } from '@tabler/icons-react'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { approveVersion, getPublish, publishVersion, submitVersion } from '../api/client'
import type { Calc, Check, Context, PublishPage } from '../api/types'
import { requestOf, useCalc, useContextData } from '../app/data'
import { useDraft } from '../app/draft'
import { useStartVersion } from '../app/startVersion'
import { useSession } from '../app/session'
import { useToast } from '../app/toast'
import { formatRunTime } from '../baseline/model'
import { monthLabel, scenarioPhrase } from '../format'
import Accuracy from '../publish/Accuracy'
import History from '../publish/History'
import { figureRows, freeCashFlows, millions, orderChecks, publishedLine, publishLine, readiness, refreshSentence, shownTotals, stepIndex, STEPS, suggestedName } from '../publish/model'
import { DataGate } from '../shell/DataGate'
import { Fold } from '../shell/Fold'
import { useGoTo } from '../shell/landing'
import { Tip } from '../shell/Tip'
import { useIsMobile } from '../shell/useIsMobile'

const TABS = [
  { id: 'publish', label: 'Publish' },
  { id: 'history', label: 'History' },
  { id: 'accuracy', label: 'Accuracy' },
] as const

export default function Publish() {
  return (
    <DataGate>
      <Tabs />
    </DataGate>
  )
}

function Tabs() {
  const [params, setParams] = useSearchParams()
  const tab = TABS.find((t) => t.id === params.get('tab'))?.id ?? 'publish'
  const calc = useCalc()
  const { viewing, leaveView } = useDraft()
  const scenario = calc.data?.scenarios.find((s) => s.id === calc.data?.selected)?.name
  return (
    <div>
      <div className="hrow plhead">
        <div className="titlefold">
          <div className="h1">Publish</div>
          <Fold>
            <div className="lbl">Step 7 of 7{scenario ? ` · ${scenarioPhrase(scenario)}` : ''}</div>
          </Fold>
        </div>
        <div className="sp" />
        <div className="seg" role="group" aria-label="Part of the page">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              className={t.id === tab ? 'on' : ''}
              aria-pressed={t.id === tab}
              onClick={() => setParams(t.id === 'publish' ? {} : { tab: t.id }, { replace: true })}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>
      {tab === 'history' ? (
        <History />
      ) : tab === 'accuracy' ? (
        <Accuracy />
      ) : viewing ? (
        <div className="notice wait" role="status" data-testid="publish-blocked">
          You are looking at {viewing.name}, which is read-only, so there is nothing to publish. Go back to your draft to check and publish it.
          <button type="button" className="btn sm" onClick={() => void leaveView()}>
            Back to your draft
          </button>
        </div>
      ) : (
        <PublishLoaded />
      )}
    </div>
  )
}

function usePublishPage() {
  const { ready } = useSession()
  const { draft, loaded, workflow, flush, setWorkflow } = useDraft()
  const selected = draft.ui.selected
  return useQuery({
    queryKey: ['publish', selected, workflow.status, JSON.stringify(requestOf(draft)), JSON.stringify(draft.acknowledgements)],
    queryFn: async () => {
      await flush() // the checks are made on the stored draft
      const page = await getPublish(selected)
      setWorkflow({ status: page.status, publishedName: page.published?.name ?? null })
      return page
    },
    enabled: ready && loaded,
    gcTime: 0, // an old answer must never come back as the current state
    placeholderData: keepPreviousData,
  })
}

function PublishLoaded() {
  const page = usePublishPage()
  const calc = useCalc()
  const context = useContextData()
  if (page.isError || calc.isError || context.isError) {
    return (
      <div className="notice err" role="alert">
        The page could not be loaded. {(page.error ?? calc.error ?? context.error)?.message}
        <button type="button" className="btn sm" onClick={() => void Promise.all([page.refetch(), calc.refetch(), context.refetch()])}>
          Try again
        </button>
      </div>
    )
  }
  if (!page.data || !calc.data || !context.data) return <div className="skel big" />
  return <PublishView page={page.data} calc={calc.data} ctx={context.data} settled={!page.isPlaceholderData && calc.current} />
}

function PublishView({ page, calc, ctx, settled }: { page: PublishPage; calc: Calc; ctx: Context; settled: boolean }) {
  const { draft, workflow, flush, persist, setWorkflow } = useDraft()
  const mobile = useIsMobile() // a phone puts "as CFO" on a second, smaller line
  const client = useQueryClient()
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const [dialog, setDialog] = useState(false)
  const status = workflow.status
  const published = status === 'Published' ? page.published : null
  const idle = !busy && settled

  /** Saves what is unsaved, runs one step on the server and takes its answer as the new state. Errors are thrown. */
  const step = async (action: (id: number) => Promise<PublishPage>) => {
    setBusy(true)
    try {
      await flush()
      let id = page.versionId
      if (!id) {
        await persist()
        id = (await getPublish(draft.ui.selected)).versionId
      }
      if (!id) throw new Error('Your forecast could not be saved. Please try again.')
      const next = await action(id)
      setWorkflow({ status: next.status, publishedName: next.published?.name ?? null, ...(next.published ? { hasPublished: true } : {}) })
    } finally {
      setBusy(false)
      void client.invalidateQueries({ queryKey: ['publish'] })
    }
  }
  const run = (action: (id: number) => Promise<PublishPage>) => void step(action).catch(toast.fail)

  return (
    <div>
      <div className="card">
        <div className="flow" aria-label="Workflow">
          {STEPS.map((s, i) => {
            const done = i < stepIndex(status) || status === 'Published'
            const stamp = [null, page.submittedAt, page.approvedAt, page.publishedAt][i]
            return (
              <div key={s.status} className="step" data-testid={`step-${s.status}`}>
                <span className={`tag ${done ? 't-pos' : s.status === status ? 't-acc' : ''}`} aria-current={s.status === status ? 'step' : undefined}>
                  {done && <IconCircleCheck size={15} aria-hidden />}
                  <span>
                    {s.label}
                    {s.detail && <span className="cfo"> ({s.detail})</span>}
                  </span>
                </span>{' '}
                <Tip text={s.tip} left={i === 3} />
                <span className="lbl">{i <= stepIndex(status) && stamp ? formatRunTime(stamp) : ' '}</span>
              </div>
            )
          })}
        </div>
      </div>

      {published ? (
        <SuccessCard page={page} ctx={ctx} />
      ) : (
        <>
          <Checks page={page} calc={calc} />
          <Figures calc={calc} stale={!settled} />
          <div className="card">
            <div className="inrow actions">
              <button
                type="button"
                className={`btn${status === 'Draft' ? ' p' : ''}`}
                disabled={!idle || status !== 'Draft' || !page.ready}
                onClick={() => run((id) => submitVersion(id, draft.ui.selected))}
              >
                Submit
              </button>
              <button
                type="button"
                className={`btn${status === 'Submitted' ? ' p' : ''}`}
                disabled={!idle || status !== 'Submitted'}
                onClick={() => run((id) => approveVersion(id, draft.ui.selected))}
              >
                {mobile ? (
                  <span>
                    Approve<span className="cfo"> as CFO</span>
                  </span>
                ) : (
                  'Approve as CFO'
                )}
              </button>
              <button
                type="button"
                className={`btn${status === 'Approved' ? ' p' : ''}`}
                disabled={!idle || status !== 'Approved' || page.publishesLeft === 0}
                onClick={() => setDialog(true)}
              >
                Publish
              </button>
              <span className="lbl">
                {page.publishesLeft} of {page.publishesPerDay} publishes left today{' '}
                <Tip text="This is a public demo, so each visitor can publish a few times a day. The count starts again at midnight UTC." up />
              </span>
            </div>
            <div className="lbl" data-testid="readiness">
              {status === 'Draft' ? readiness(page.checks) : status === 'Submitted' ? 'Waiting for the approval.' : 'Approved. Publish it when you are ready.'}
            </div>
            {page.publishesLeft === 0 && (
              <div className="lbl dn">
                You have published {page.publishesPerDay} versions today, the most one visitor can. You can publish again after midnight UTC.
              </div>
            )}
          </div>
        </>
      )}

      {dialog && !published && (
        <PublishDialog
          page={page}
          calc={calc}
          busy={busy}
          settled={settled}
          onClose={() => setDialog(false)}
          onPublish={async (texts) => {
            const totals = shownTotals(calc)
            if (!totals) return
            await step((id) => publishVersion(id, { scenario: calc.selected, totals, ...texts }))
            setDialog(false)
          }}
        />
      )}
    </div>
  )
}

const ICONS = {
  pass: <IconCircleCheck size={18} className="up" aria-label="Passed" />,
  warning: <IconAlertTriangle size={18} className="amb" aria-label="Warning" />,
  fail: <IconCircleX size={18} className="dn" aria-label="Failed" />,
}

function Checks({ page, calc }: { page: PublishPage; calc: Calc }) {
  const { change } = useDraft()
  const goTo = useGoTo()
  const [open, setOpen] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [missing, setMissing] = useState(false)

  const review = (check: Check) => {
    const target = check.target
    if (!target) return
    goTo(target)
  }
  const write = (check: Check) => {
    setOpen(open === check.id ? null : check.id)
    setText(check.comment ?? '')
    setMissing(false)
  }
  const save = (check: Check) => {
    const comment = text.trim()
    if (!comment) {
      setMissing(true)
      return
    }
    // the same acknowledgement Home stores, with the note's own sentence
    const said = calc.attention.find((i) => i.id === check.noteId)?.text ?? check.text
    change((d) => ({
      acknowledgements: [...d.acknowledgements.filter((a) => a.noteId !== check.noteId), { noteId: check.noteId!, text: said.slice(0, 400), comment }],
    }))
    setOpen(null)
  }

  return (
    <div className="card">
      <h3>
        Checks before publishing{' '}
        <Tip text="Green passed. Red has to be fixed first. Amber needs a short comment that says why it is acceptable. Your comments are listed here; they are not published to Power BI." />
      </h3>
      {orderChecks(page.checks).map((c) => (
        <div key={c.id} data-testid={`check-${c.id}`}>
          <div className="ckrow">
            {ICONS[c.status]}
            <span className="what">
              {c.text}
              {c.comment && <span className="lbl block">Your comment: {c.comment}</span>}
              {c.blocks && <span className="lbl block">{c.noteId ? 'Needs your comment.' : 'Has to be fixed before publishing.'}</span>}
            </span>
            <span className="ckbtns">
              {c.noteId && (
                <button type="button" className="btn sm" aria-expanded={open === c.id} onClick={() => write(c)}>
                  {c.comment ? 'Edit comment' : 'Comment'}
                </button>
              )}
              {c.target && (
                <button type="button" className="btn sm" onClick={() => review(c)}>
                  Review
                </button>
              )}
            </span>
          </div>
          {open === c.id && (
            <div className="inrow">
              <input
                className={`input note${missing ? ' err' : ''}`}
                autoFocus
                maxLength={400}
                aria-label="Why is this acceptable?"
                placeholder="Why is this acceptable?"
                value={text}
                onChange={(e) => setText(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && save(c)}
              />
              <button type="button" className="btn sm p" onClick={() => save(c)}>
                Save
              </button>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

function FigureTable({ rows }: { rows: ReturnType<typeof figureRows> }) {
  return (
    <table className="t figures">
      <tbody>
        {rows.map((r) => (
          <tr key={r.id} data-testid={`figure-${r.id}`}>
            <td className="st">
              {r.label} <Tip text={r.tip} up />
            </td>
            <td>{r.value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Which scenario goes to Power BI: exactly one. */
function YouPublish({ calc, testId }: { calc: Calc; testId: string }) {
  const line = publishLine(
    calc.scenarios.map((s) => s.name),
    calc.scenarios.find((s) => s.id === calc.selected)?.name ?? '',
  )
  return (
    <p data-testid={testId}>
      <b>{line.you}</b> {line.not}
    </p>
  )
}

function Figures({ calc, stale }: { calc: Calc; stale: boolean }) {
  const totals = shownTotals(calc)
  const flows = freeCashFlows(calc)
  if (!totals || !flows) return null
  return (
    <div className={`card${stale ? ' fade' : ''}`}>
      <h3>
        What you are about to publish{' '}
        <Tip text="The next 12 months of the selected scenario. The server works them out again from your saved forecast and publishes nothing if they differ by more than €1." />
      </h3>
      <YouPublish calc={calc} testId="you-publish" />
      <p className="lbl">
        <Fold>To publish another scenario, choose it in the version menu at the top (“Scenario shown on every page”) or in the publish window.</Fold>
      </p>
      <FigureTable rows={figureRows({ ...totals, fcf: flows.fcf, fcfWithInterest: flows.withInterest }, monthLabel(calc.months[11]))} />
    </div>
  )
}

function SuccessCard({ page, ctx }: { page: PublishPage; ctx: Context }) {
  const startVersion = useStartVersion()
  const out = page.published!
  return (
    <div className="card successcard" data-testid="success-card">
      <div className="h1">
        <IconCircleCheck size={20} aria-hidden />
        {out.visible ? refreshSentence(out.publishedAt, ctx.refreshTimes, new Date()) : 'This version is no longer shown in Power BI.'}
      </div>
      <p>
        <b>{out.name}</b> · {scenarioPhrase(out.case)} · by {out.publishedBy}
        {out.comment ? ` · “${out.comment}”` : ''}
      </p>
      <p data-testid="you-published">
        <b>{publishedLine(out.case)}</b>
      </p>
      {out.visible && (
        <>
          <p className="lbl">
            Read back from the database views that Power BI uses{' '}
            <Tip text="In the report, open the page Forecast Versions and choose this version's name. Power BI refreshes at fixed times, so a new version appears after the next one. Visitor versions are shown for 30 days." />
          </p>
          <FigureTable rows={figureRows(out, monthLabel(ctx.months[11]))} />
        </>
      )}
      {out.outdated && <p className="lbl">New actual months have arrived since you published.</p>}
      <div className="inrow">
        {out.visible && (
          <a className="btn p" href={page.reportUrl} target="_blank" rel="noopener noreferrer">
            Open Power BI <IconExternalLink size={16} aria-hidden />
          </a>
        )}
        <button type="button" className="btn" onClick={() => startVersion('mine')}>
          Start again with this version
        </button>
        <button type="button" className="btn" onClick={() => startVersion('defaults')}>
          Start again with the default drivers
        </button>
        <span className="lbl">
          {page.publishesLeft} of {page.publishesPerDay} publishes left today
        </span>
      </div>
    </div>
  )
}

function PublishDialog({
  page,
  calc,
  busy,
  settled,
  onClose,
  onPublish,
}: {
  page: PublishPage
  calc: Calc
  busy: boolean
  settled: boolean
  onClose: () => void
  onPublish: (texts: { name: string; comment: string; nickname: string }) => Promise<void>
}) {
  const { change } = useDraft()
  // the name starts as the scenario's name and follows the scenario switch until the visitor types their own
  const [typedName, setTypedName] = useState<string | null>(null)
  const name = typedName ?? suggestedName(calc.scenarios.find((s) => s.id === calc.selected)?.name, page.nameMax, page.defaultName)
  const [comment, setComment] = useState('')
  const [nickname, setNickname] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  const totals = shownTotals(calc)

  useEffect(() => {
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && !busy && onClose()
    document.addEventListener('keydown', esc)
    return () => document.removeEventListener('keydown', esc)
  }, [busy, onClose])

  const typed = (set: (value: string) => void, value: string) => {
    set(value)
    setProblem(null) // the message was about the text as it was
  }
  const send = () => {
    setProblem(null)
    onPublish({ name, comment, nickname }).catch((e: unknown) => setProblem(e instanceof Error ? e.message : 'Publishing did not work. Please try again.'))
  }

  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && !busy && onClose()}>
      <div className="dialog" role="dialog" aria-modal="true" aria-labelledby="publish-title">
        <h3 id="publish-title">Publish this version</h3>
        <div className="notice wait">This version will be visible to all visitors in Power BI. It stays there for 30 days.</div>
        <label>
          Name <Tip text="A number is added to your name, so no two versions are called the same. Letters, digits and common punctuation; no links, addresses or long numbers." />
          <input className="input" autoFocus maxLength={page.nameMax} value={name} onChange={(e) => typed(setTypedName, e.target.value)} />
          <span className="lbl">
            It will be called “{name.trim() || '…'}
            {page.nameSuffix}”.
          </span>
        </label>
        <div className="lbl">Scenario to publish</div>
        <div className="seg" role="group" aria-label="Scenario to publish" style={{ margin: '4px 0 6px' }}>
          {calc.scenarios.map((s) => (
            <button
              key={s.id}
              type="button"
              className={s.id === calc.selected ? 'on' : ''}
              aria-pressed={s.id === calc.selected}
              onClick={() => change((d) => ({ ui: { ...d.ui, selected: s.id } }))}
            >
              {s.name}
            </button>
          ))}
        </div>
        <YouPublish calc={calc} testId="dialog-you-publish" />
        <p className="lbl">
          {totals && settled
            ? `Revenue ${millions(totals.revenue)}, EBITDA ${millions(totals.ebitda)}, cash at the end ${millions(totals.closingCash)}.`
            : 'Recalculating…'}
        </p>
        <label>
          Comment (optional)
          <input className="input" maxLength={200} value={comment} onChange={(e) => typed(setComment, e.target.value)} />
        </label>
        <label>
          Your nickname (optional) <Tip text="Shown as “published by”. Do not use your real name or any contact details." up />
          <input className="input" maxLength={20} value={nickname} onChange={(e) => typed(setNickname, e.target.value)} />
        </label>
        {settled && !page.ready && <div className="notice err">{readiness(page.checks)} Close this window and settle it in the checks first.</div>}
        {problem && (
          <div className="notice err" role="alert">
            {problem}
          </div>
        )}
        <div className="inrow">
          <span className="sp" />
          <button type="button" className="btn" disabled={busy} onClick={onClose}>
            Cancel
          </button>
          <button type="button" className="btn p" disabled={busy || !settled || !page.ready || !name.trim()} onClick={send}>
            {busy ? 'Publishing…' : 'Publish'}
          </button>
        </div>
        {busy && (
          <div className="lbl" role="status">
            Publishing can take up to a minute. Please keep this page open.
          </div>
        )}
      </div>
    </div>
  )
}
