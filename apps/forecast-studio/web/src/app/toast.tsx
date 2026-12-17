import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { ApiError } from '../api/client'

interface ToastItem {
  id: number
  text: string
  failed: boolean
  errorId?: string
  open: boolean
}
interface ToastApi {
  /** A short message (a confirmation). */
  say: (text: string) => void
  /** A plain-English error with a "Details" link that shows the error id to quote when reporting a problem. */
  fail: (error: unknown) => void
}

const Ctx = createContext<ToastApi>({ say: () => undefined, fail: () => undefined })
export const useToast = () => useContext(Ctx)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])

  const push = useCallback((item: Omit<ToastItem, 'id' | 'open'>, ms: number) => {
    const id = Date.now() + Math.random()
    setItems((list) => [...list.slice(-2), { ...item, id, open: false }])
    window.setTimeout(() => setItems((list) => list.filter((x) => x.id !== id)), ms)
  }, [])

  const api = useMemo<ToastApi>(
    () => ({
      say: (text) => push({ text, failed: false }, 3_000),
      fail: (error) => {
        const known = error instanceof ApiError
        push(
          {
            text: known ? error.message : 'Something went wrong. Please try again.',
            failed: true,
            errorId: known ? error.errorId : undefined,
          },
          9_000,
        )
      },
    }),
    [push],
  )

  return (
    <Ctx.Provider value={api}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`toast${t.failed ? ' err' : ''}`}>
            <div>
              <div>{t.text}</div>
              {t.errorId && t.open && <div style={{ opacity: 0.85, marginTop: 4 }}>Error id {t.errorId}. Quote it when you report a problem.</div>}
            </div>
            {t.errorId && !t.open && (
              <button type="button" onClick={() => setItems((list) => list.map((x) => (x.id === t.id ? { ...x, open: true } : x)))}>
                Details
              </button>
            )}
            <button type="button" aria-label="Close" onClick={() => setItems((list) => list.filter((x) => x.id !== t.id))}>
              ×
            </button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}
