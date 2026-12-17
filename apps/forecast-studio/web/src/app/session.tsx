import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { ApiError, getToken, onSessionLost, startSession, waitForHealth } from '../api/client'
import { TurnstileWidget } from './turnstile'

// FORECAST_STUDIO.md section 2: the layout shows at once; data areas wait for /health ("Starting the forecast engine…"). After 30 s the
// text says it can take up to a minute, with a retry. A session starts with the bot check; nobody signs in.
export const SLOW_AFTER_MS = 30_000
const WAKE_LIMIT_MS = 90_000

export type Engine = 'waking' | 'slow' | 'awake' | 'unreachable'
export type Access = 'none' | 'checking' | 'ready' | 'failed'

interface SessionApi {
  engine: Engine
  access: Access
  /** True when the engine is awake and the visitor has a session: data can be fetched. */
  ready: boolean
  problem: string | null
  retry: () => void
}

const Ctx = createContext<SessionApi>({ engine: 'waking', access: 'none', ready: false, problem: null, retry: () => undefined })
export const useSession = () => useContext(Ctx)

export function SessionProvider({ children }: { children: ReactNode }) {
  const [engine, setEngine] = useState<Engine>('waking')
  const [access, setAccess] = useState<Access>(getToken() ? 'ready' : 'none')
  const [problem, setProblem] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  const awake = useRef<Promise<void> | null>(null)

  // 1. wake the engine (the landing page already asked once, so it is often awake by now)
  useEffect(() => {
    let cancelled = false
    setEngine('waking')
    const slow = window.setTimeout(() => !cancelled && setEngine((e) => (e === 'waking' ? 'slow' : e)), SLOW_AFTER_MS)
    const wake = waitForHealth(WAKE_LIMIT_MS)
    awake.current = wake.then(() => undefined)
    wake
      .then(() => !cancelled && setEngine('awake'))
      .catch((e: unknown) => {
        if (cancelled) return
        setEngine('unreachable')
        setProblem(e instanceof ApiError ? e.message : 'The forecast engine did not answer. Please try again.')
      })
      .finally(() => window.clearTimeout(slow))
    return () => {
      cancelled = true
      window.clearTimeout(slow)
    }
  }, [attempt])

  // 2. a session that the server no longer knows starts again with the bot check
  useEffect(() => onSessionLost(() => setAccess('none')), [])

  const onToken = useCallback((token: string) => {
    setAccess('checking')
    // the session call waits for the engine (a cold start can take a while); the token is valid for several minutes
    const ready = awake.current ?? Promise.resolve()
    ready
      .then(() => startSession(token))
      .then(() => {
        setProblem(null)
        setAccess('ready')
      })
      .catch((e: unknown) => {
        setAccess('failed')
        setProblem(e instanceof ApiError ? e.message : 'The session could not start. Please reload the page.')
      })
  }, [])

  const api = useMemo<SessionApi>(
    () => ({
      engine,
      access,
      ready: engine === 'awake' && access === 'ready',
      problem,
      retry: () => {
        setProblem(null)
        setAttempt((n) => n + 1)
        if (access === 'failed') window.location.reload()
      },
    }),
    [engine, access, problem],
  )

  return (
    <Ctx.Provider value={api}>
      {children}
      {access === 'none' && (
        <div style={{ position: 'fixed', bottom: 16, right: 16, zIndex: 45 }}>
          <TurnstileWidget onToken={onToken} onProblem={(m) => { setAccess('failed'); setProblem(m) }} />
        </div>
      )}
    </Ctx.Provider>
  )
}
