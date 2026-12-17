import { IconChevronDown, IconCloudCheck, IconCloudOff, IconDeviceDesktop, IconDeviceFloppy, IconDots, IconHelpCircle, IconLoader2, IconLock, IconMoon, IconPlus, IconSparkles, IconSun } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useAiStatus, useCalc, useContextData } from '../app/data'
import { useDraft, type SaveState } from '../app/draft'
import { getSavedDrafts, getVersions } from '../api/client'
import { SAVED_QUERY } from '../app/saved'
import { ownLine, ownPublished, ownShown } from '../app/ownVersions'
import { useSession } from '../app/session'
import { CLEAN_START, parkedNote } from '../app/parked'
import { useOpenUnsaved, useSaveAs, useStartVersion } from '../app/startVersion'
import { publishedDate } from '../home/model'
import { movedNotice } from './moved'
import { STATUS_CLASS } from '../publish/model'
import { viewBarLead } from '../app/view'
import { useRestoreScenario } from './landing'
import { Tour } from './Tour'
import type { NewVersionSource, ViewRef } from '../api/types'
import { PAGES } from './pages'
import { Tip } from './Tip'
import { counterText } from '../scenarios/ai'
import { modeLabel, modeName, setMode, useTheme, type Mode } from '../theme'
import { useIsMobile } from './useIsMobile'

export const SCENARIO_NAMES: Record<string, string> = { base: 'Base', up: 'Upside', down: 'Downside' }

function Rail() {
  return (
    <nav className="rail" aria-label="Pages">
      <div className="logo" aria-hidden>
        FS
      </div>
      {PAGES.map((p) => (
        <NavLink key={p.id} to={p.path} end={p.path === '/'} data-tour={p.id} className={({ isActive }) => `ri${isActive ? ' on' : ''}`}>
          <p.icon size={22} aria-hidden />
          <span>{p.label}</span>
        </NavLink>
      ))}
    </nav>
  )
}

/** The phone's tab bar: every page, in the order of the work, in a row that scrolls sideways. The open page is scrolled into view and a soft
 *  fade at an edge shows that there is more behind it. Hidden on a laptop, where the rail does this. */
function MobileNav() {
  const location = useLocation()
  const tabs = useRef<HTMLDivElement>(null)
  const [edge, setEdge] = useState({ left: false, right: false })

  const measure = () => {
    const el = tabs.current
    if (el) setEdge({ left: el.scrollLeft > 4, right: el.scrollLeft + el.clientWidth < el.scrollWidth - 4 })
  }
  useEffect(() => {
    const el = tabs.current
    const on = el?.querySelector<HTMLElement>('.tb.on')
    if (el && on) el.scrollLeft = on.offsetLeft - (el.clientWidth - on.offsetWidth) / 2
    measure()
  }, [location.pathname])
  useEffect(() => {
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [])

  return (
    <nav className="tabbar" aria-label="Pages">
      <div className="tabscroll" ref={tabs} onScroll={measure} data-testid="tabs">
        {PAGES.map((p) => (
          <NavLink key={p.id} to={p.path} end={p.path === '/'} data-tour={p.id} className={({ isActive }) => `tb${isActive ? ' on' : ''}`}>
            <p.icon size={22} aria-hidden />
            <span>{p.label}</span>
          </NavLink>
        ))}
      </div>
      <span className={`edgefade l${edge.left ? ' show' : ''}`} aria-hidden />
      <span className={`edgefade r${edge.right ? ' show' : ''}`} aria-hidden />
    </nav>
  )
}

function SaveIndicator({ state, status }: { state: SaveState; status: string }) {
  if (state === 'saving')
    return (
      <span className="statev" role="status">
        <IconLoader2 size={16} aria-hidden /> Saving…
      </span>
    )
  if (state === 'error')
    return (
      <span className="statev dn" role="status">
        <IconCloudOff size={16} aria-hidden /> Not saved
      </span>
    )
  return (
    <span className="statev" role="status">
      <IconCloudCheck size={16} aria-hidden /> <span className="hide-s">{state === 'saved' ? 'Saved' : status}</span>
    </span>
  )
}

function VersionPill() {
  const { draft, change, workflow, viewing, enterView, leaveView, parked } = useDraft()
  const calc = useCalc()
  const context = useContextData(true)
  const { ready } = useSession()
  const startVersion = useStartVersion()
  const saveAs = useSaveAs()
  const openUnsaved = useOpenUnsaved()
  const [open, setOpen] = useState(false)
  const [again, setAgain] = useState(false)
  const [allOwn, setAllOwn] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const saved = useQuery({ queryKey: SAVED_QUERY, queryFn: getSavedDrafts, enabled: ready && open })
  const mine = useQuery({ queryKey: ['versions', 'menu', workflow.status], queryFn: getVersions, enabled: ready && open && workflow.hasPublished, gcTime: 0 })

  useEffect(() => {
    if (!open) return
    const away = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false)
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', away)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', away)
      document.removeEventListener('keydown', esc)
    }
  }, [open])

  const scenarios = calc.data?.scenarios.map((s) => ({ id: s.id, name: s.name })) ?? ['base', 'up', 'down'].map((id) => ({ id, name: SCENARIO_NAMES[id] }))
  const current = scenarios.find((s) => s.id === draft.ui.selected) ?? scenarios[0]
  const yourDraft = workflow.publishedName ?? context.data?.draftLabel ?? 'Your draft'
  const draftLabel = viewing ? viewing.name : yourDraft
  const status = viewing ? 'Read-only' : workflow.status
  const official = context.data?.lastPublished ?? null
  const budget = context.data?.budget.name ?? 'Budget'
  const savedList = saved.data?.available ? saved.data.drafts : []
  const own = ownShown(ownPublished(mine.data?.versions ?? []), allOwn)
  const close = () => {
    setAgain(false)
    setAllOwn(false)
    setOpen(false)
  }
  const start = (source: NewVersionSource) => {
    startVersion(source)
    close()
  }
  const openSaved = (id: number) => {
    startVersion('saved', id)
    close()
  }
  const look = (target: ViewRef) => {
    void enterView(target)
    close()
  }
  const canSave = !viewing && workflow.status !== 'Published'

  return (
    <div className="pillw" ref={box}>
      <button type="button" className="pill" aria-expanded={open} aria-haspopup="dialog" onClick={() => setOpen(!open)} data-testid="version-pill">
        <span className="hide-s">{draftLabel} ·</span> {current.name} · <span className={viewing ? 't-acc' : STATUS_CLASS[workflow.status]}>{status}</span>{' '}
        <IconChevronDown size={16} aria-hidden />
      </button>
      {open && <div className="scrim" aria-hidden onClick={() => setOpen(false)} />}
      {open && (
        <div className="pop" role="dialog" aria-label="Version and scenario">
          <div className="grab" aria-hidden />
          <div className="lbl">Scenario shown on every page</div>
          <div className="seg" style={{ margin: '6px 0 12px' }}>
            {scenarios.map((s) => (
              <button
                key={s.id}
                type="button"
                className={s.id === current.id ? 'on' : ''}
                onClick={() => change((d) => ({ ui: { ...d.ui, selected: s.id } }))}
              >
                {s.name}
              </button>
            ))}
          </div>

          <div className="lbl">
            Work on{' '}
            <Tip text="Your own draft and the drafts you saved. Click a saved draft to open a copy of it. If your current draft has changes that are not saved, they wait here as “Unsaved draft” and you can swap back at any time. Only one can wait; if one already does, you are asked whether to save the current draft first." />
          </div>
          <div className="pi" data-testid="work-draft" style={viewing ? undefined : { cursor: 'default' }}>
            <span className="dot" style={{ background: viewing || workflow.status !== 'Published' ? 'var(--d-amb)' : 'var(--d-pos)' }} />
            {viewing ? (
              <button type="button" className="linkish" onClick={() => void leaveView().then(close)}>
                {yourDraft} · back to it
              </button>
            ) : (
              <span>{workflow.status === 'Draft' ? yourDraft : `${yourDraft} · ${workflow.status}`}</span>
            )}
            <span className="sp" />
            <button
              type="button"
              className="btn sm"
              disabled={!canSave}
              title={canSave ? undefined : viewing ? 'Go back to your draft to save it.' : 'A published version is kept in Publish → History. Start again with it to get a draft you can save.'}
              onClick={() => {
                saveAs()
                close()
              }}
            >
              <IconDeviceFloppy size={14} aria-hidden /> Save as…
            </button>
          </div>
          {parked && (
            <button
              type="button"
              className="pi"
              data-testid="work-unsaved"
              onClick={() => {
                openUnsaved()
                close()
              }}
            >
              <span className="dot" style={{ background: 'var(--d-amb)' }} />
              <span>
                Unsaved draft
                <br />
                <span className="lbl">{parkedNote(parked)}</span>
              </span>
            </button>
          )}
          {savedList.map((d) => (
            <button key={d.id} type="button" className="pi" data-testid={`work-saved-${d.id}`} onClick={() => openSaved(d.id)}>
              <span className="dot" style={{ background: 'var(--d-mut)' }} />
              <span>{d.name}</span>
              <span className="sp" />
              <span className="lbl">{publishedDate(d.savedAt)}</span>
            </button>
          ))}
          {savedList.length === 0 && saved.data?.available && <div className="lbl" style={{ padding: '2px 8px' }}>No saved drafts yet.</div>}

          <div className="lbl" style={{ marginTop: 10 }}>
            Compare with{' '}
            <Tip text="Look at a published version on every page, read-only. Your draft is kept as it is and you come back to it with one click. The Budget is shown as a comparison column and cannot be opened as a version." />
          </div>
          {official && official.viewable === false && (
            <div
              className="pi"
              style={{ cursor: 'default', color: 'var(--tx3)' }}
              data-testid="compare-official"
              aria-disabled="true"
              title={`Viewable from ${official.viewableFrom ?? 'the next official forecast'}. ${official.name} was made by an earlier version of the engine, so its inputs cannot be shown; its figures are in Publish → History.`}
            >
              <span className="dot" style={{ background: 'var(--d-mut)' }} />
              <span>
                {official.name} · last official
                <br />
                <span className="lbl">viewable from {official.viewableFrom ?? 'the next one'}</span>
              </span>
              <span className="sp" />
              <IconLock size={14} aria-hidden />
            </div>
          )}
          {official && official.viewable !== false && (
            <button type="button" className="pi" data-testid="compare-official" aria-pressed={viewing?.target === 'official'} onClick={() => look('official')}>
              <span className="dot" style={{ background: 'var(--d-pos)' }} />
              {official.name} · last official
            </button>
          )}
          {workflow.hasPublished && own.rows.length === 0 && (
            <button type="button" className="pi" data-testid="compare-mine" aria-pressed={viewing?.target === 'mine'} onClick={() => look('mine')}>
              <span className="dot" style={{ background: 'var(--d-info)' }} />
              {workflow.publishedName ?? 'Your published version'}
            </button>
          )}
          {own.rows.map((v) => (
            <button
              key={v.id}
              type="button"
              className="pi"
              data-testid={`compare-mine-${v.id}`}
              aria-pressed={viewing?.ref === v.id}
              onClick={() => look(v.id)}
            >
              <span className="dot" style={{ background: 'var(--d-info)' }} />
              {ownLine(v)}
            </button>
          ))}
          {own.hidden > 0 && (
            <button type="button" className="pi linkish" data-testid="compare-mine-all" onClick={() => setAllOwn(true)}>
              Show all ({own.hidden} more)
            </button>
          )}
          {!official && !workflow.hasPublished && <div className="lbl" style={{ padding: '2px 8px' }}>No published version yet.</div>}
          <div
            className="pi"
            style={{ cursor: 'default', color: 'var(--tx3)' }}
            data-testid="compare-budget"
            title="The Budget is fixed for the fiscal year. It is shown as a comparison column on the pages and cannot be opened as a version."
          >
            <span className="dot" style={{ background: 'var(--d-mut)' }} />
            {budget} · locked <IconLock size={14} aria-hidden />
          </div>

          {!again ? (
            <button type="button" className="pi" style={{ marginTop: 6 }} onClick={() => setAgain(true)}>
              <IconPlus size={16} aria-hidden /> Start again with…
            </button>
          ) : (
            <div style={{ padding: '6px 8px' }}>
              <div className="lbl">Start again with</div>
              <button type="button" className="pi" onClick={() => start('defaults')}>
                The default drivers
              </button>
              {official && (
                <button type="button" className="pi" onClick={() => start('official')}>
                  {official.name} (last official)
                </button>
              )}
              {workflow.hasPublished && (
                <button type="button" className="pi" onClick={() => start('mine')}>
                  Your published version
                </button>
              )}
              <div className="lbl">
                {workflow.status === 'Published' && !viewing
                  ? 'Your published version stays as it is; you work on a new one.'
                  : 'This replaces your drivers, adjustments and acknowledgements. Unsaved changes wait under Work on as “Unsaved draft”.'}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

const AI_COUNTER_TIP = 'Each AI request uses one run. A visitor has a number of runs an hour, and there is a daily limit for everyone, because each run costs money. Everything else on the site works without them.'

function AiCounter() {
  const text = counterText(useAiStatus().data)
  if (!text) return null
  return (
    <span className="statev hide-s" data-testid="ai-counter">
      <IconSparkles size={16} aria-hidden /> {text} <Tip text={AI_COUNTER_TIP} left />
    </span>
  )
}

/** The colour mode: dark → light → auto, one click each. The icon shows the mode that is on (a moon, a sun, a screen for "auto"). */
function ThemeToggle() {
  const { mode, cycle } = useTheme()
  const Icon = mode === 'system' ? IconDeviceDesktop : mode === 'light' ? IconSun : IconMoon
  return (
    <button type="button" className="iconbtn" aria-label={modeLabel(mode)} title={modeLabel(mode)} data-testid="theme-toggle" data-mode-choice={mode} onClick={cycle}>
      <Icon size={20} aria-hidden />
    </button>
  )
}

const MODES: { id: Mode; label: string }[] = (['dark', 'light', 'system'] as const).map((id) => ({ id, label: modeName(id) }))

/** The colour mode on a phone: three plain choices side by side instead of one button that cycles. "Auto" follows the device. */
function ThemeChoice() {
  const { mode } = useTheme()
  const Icon = mode === 'system' ? IconDeviceDesktop : mode === 'light' ? IconSun : IconMoon
  return (
    <div className="mrow themerow" role="group" aria-label="Colour mode" data-testid="theme-choice" data-mode-choice={mode}>
      <Icon size={18} aria-hidden />
      <span>Colour</span>
      <div className="seg">
        {MODES.map((m) => (
          <button key={m.id} type="button" className={mode === m.id ? 'on' : ''} aria-pressed={mode === m.id} data-testid={`theme-${m.id}`} onClick={() => setMode(m.id)}>
            {m.label}
          </button>
        ))}
      </div>
    </div>
  )
}

/** On a phone the saved state, the AI runs, the colour mode and the tour live in one menu behind "…", so the top bar keeps room for the version. */
function PhoneMenu({ saveState, status, onTour }: { saveState: SaveState; status: string; onTour: () => void }) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const away = (e: Event) => !box.current?.contains(e.target as Node) && setOpen(false)
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('pointerdown', away)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('pointerdown', away)
      document.removeEventListener('keydown', esc)
    }
  }, [open])
  const ai = counterText(useAiStatus().data)
  const saved = saveState === 'saving' ? 'Saving…' : saveState === 'error' ? 'Not saved' : saveState === 'saved' ? 'Saved' : status
  return (
    <div className="pillw" ref={box}>
      <button type="button" className="iconbtn" aria-label="Menu" aria-expanded={open} aria-haspopup="menu" data-testid="phone-menu" onClick={() => setOpen(!open)}>
        <IconDots size={22} aria-hidden />
      </button>
      {open && (
        <div className="pop menu" role="menu" aria-label="Menu">
          <div className="mrow" role="status">
            {saveState === 'error' ? <IconCloudOff size={18} aria-hidden /> : saveState === 'saving' ? <IconLoader2 size={18} aria-hidden /> : <IconCloudCheck size={18} aria-hidden />}
            <span className={saveState === 'error' ? 'dn' : undefined}>{saved}</span>
          </div>
          {ai && (
            <div className="mrow" data-testid="ai-counter">
              <IconSparkles size={18} aria-hidden />
              <span>{ai}</span>
              <Tip text={AI_COUNTER_TIP} left />
            </div>
          )}
          <ThemeChoice />
          <button
            type="button"
            className="mrow btnrow"
            role="menuitem"
            onClick={() => {
              setOpen(false)
              onTour()
            }}
          >
            <IconHelpCircle size={18} aria-hidden />
            <span>Guided tour</span>
          </button>
        </div>
      )}
    </div>
  )
}

export function Shell({ children }: { children: ReactNode }) {
  const { saveState, draft, change, loaded, workflow, viewing, leaveView, cleanStart, dismissCleanStart } = useDraft()
  const context = useContextData(true) // as the server sent it: the last official forecast is still there while it is viewed
  useRestoreScenario()
  const startVersion = useStartVersion()
  const [tour, setTour] = useState(false)
  const mobile = useIsMobile()
  const location = useLocation()
  const navigate = useNavigate()
  const moved = loaded ? movedNotice(draft.ui.moved) : null

  // a step counts as done once its page was opened (only pages that exist count)
  useEffect(() => {
    const page = PAGES.find((p) => p.path === location.pathname)
    if (loaded && page && page.id !== 'home' && page.built && !draft.ui.stepsDone.includes(page.id)) {
      change((d) => ({ ui: { ...d.ui, stepsDone: [...d.ui.stepsDone, page.id] } }))
    }
  }, [location.pathname, loaded, draft.ui.stepsDone, change])

  return (
    <div className="app">
      {mobile ? <MobileNav /> : <Rail />}
      <div className="main">
        <header className="top">
          <span className="brand">{mobile ? <span className="logo sm" aria-label="Forecast Studio">FS</span> : 'Forecast Studio'}</span>
          <VersionPill />
          <span className="sp" />
          {mobile ? (
            <PhoneMenu saveState={saveState} status={workflow.status} onTour={() => setTour(true)} />
          ) : (
            <>
              <SaveIndicator state={saveState} status={workflow.status} />
              <AiCounter />
              <ThemeToggle />
              <button type="button" className="iconbtn" aria-label="Start the guided tour" title="Guided tour" onClick={() => setTour(true)}>
                <IconHelpCircle size={20} aria-hidden />
              </button>
              <span className="av hide-s" aria-label="Visitor">
                V
              </span>
            </>
          )}
        </header>
        <main className="page">
          {(location.pathname === '/baseline' || location.pathname === '/drivers') && <div className="small-note">Best on a laptop or desktop.</div>}
          {loaded && !draft.ui.bannerDismissed && (
            <div className="banner" role="note">
              <span>All data is synthetic. What you publish is visible to other visitors in Power BI.</span>
              <button type="button" className="btn sm" onClick={() => change((d) => ({ ui: { ...d.ui, bannerDismissed: true } }))}>
                Dismiss
              </button>
            </div>
          )}
          {viewing && (
            <div className="notice wait" role="status" data-testid="view-bar">
              <strong>
                Viewing {viewing.name}
                {viewing.publishedAt ? ` (published ${publishedDate(viewing.publishedAt)})` : ''} · read-only.
              </strong>{' '}
              {viewBarLead(viewing, context.data?.lastPublished?.name ?? null)}{' '}
              <span className={viewing.matches === false ? 'tag t-amb' : 'lbl'} data-testid="view-note">
                {viewing.note}
              </span>
              <button type="button" className="btn sm" onClick={() => void leaveView()}>
                Back to your draft
              </button>
            </div>
          )}
          {!viewing && workflow.status === 'Published' && location.pathname !== '/publish' && (
            <div className="notice wait" role="status" data-testid="locked-notice">
              {workflow.publishedName} is published, so it is read-only.
              <button type="button" className="btn sm" onClick={() => startVersion('mine')}>
                Start again with it
              </button>
              <button type="button" className="btn sm" onClick={() => navigate('/publish')}>
                See the publication
              </button>
            </div>
          )}
          {cleanStart && (
            <div className="notice wait" role="status" data-testid="clean-start-notice">
              {CLEAN_START}
              <button type="button" className="btn sm" onClick={dismissCleanStart}>
                Dismiss
              </button>
            </div>
          )}
          {moved && (
            <div className="notice wait" role="status" data-testid="moved-notice">
              {moved}
              <button type="button" className="btn sm" onClick={() => change((d) => ({ ui: { ...d.ui, moved: undefined } }))}>
                Dismiss
              </button>
            </div>
          )}
          {children}
        </main>
      </div>
      {tour && <Tour onClose={() => setTour(false)} />}
    </div>
  )
}
