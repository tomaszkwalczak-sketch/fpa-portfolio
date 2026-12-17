import type { ReactNode } from 'react'
import { useSession } from '../app/session'

/**
 * Shows the data areas only when the engine is awake and the visitor has a session. Until then: skeletons and
 * "Starting the forecast engine…"; after 30 s the text says it can take up to a minute, with a retry (FORECAST_STUDIO.md section 2).
 */
export function DataGate({ children, skeleton }: { children: ReactNode; skeleton?: ReactNode }) {
  const { ready, engine, access, problem, retry } = useSession()
  if (ready) return <>{children}</>
  const failed = engine === 'unreachable' || access === 'failed'
  return (
    <div data-testid="data-gate">
      {failed ? (
        <div className="notice err" role="alert">
          <div>{problem ?? 'The forecast engine did not answer. Please try again.'}</div>
          <button type="button" className="btn sm" style={{ marginTop: 8 }} onClick={retry}>
            Try again
          </button>
        </div>
      ) : (
        <div className="notice wait" role="status">
          {engine === 'slow'
            ? 'Still waking up, this takes up to a minute after a quiet period.'
            : access === 'none' || access === 'checking'
              ? engine === 'awake'
                ? 'Checking that you are a person…'
                : 'Starting the forecast engine…'
              : 'Starting the forecast engine…'}
          {engine === 'slow' && (
            <button type="button" className="btn sm" style={{ marginLeft: 12 }} onClick={retry}>
              Retry
            </button>
          )}
        </div>
      )}
      {skeleton ?? (
        <>
          <div className="skel" style={{ width: '40%' }} />
          <div className="skel" style={{ width: '70%' }} />
        </>
      )}
    </div>
  )
}

