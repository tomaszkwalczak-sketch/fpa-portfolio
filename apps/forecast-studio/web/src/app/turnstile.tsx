import { useEffect, useRef } from 'react'

// Cloudflare Turnstile (the bot check at the start of a session). The site key is public; the secret stays on the server.
// Without VITE_TURNSTILE_SITE_KEY the page uses Cloudflare's published test key, which accepts every visitor (local development only).
const SITE_KEY = import.meta.env.VITE_TURNSTILE_SITE_KEY ?? '1x00000000000000000000AA'
const SCRIPT = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'

interface TurnstileApi {
  render: (el: HTMLElement, options: Record<string, unknown>) => string
  remove: (id: string) => void
}
declare global {
  interface Window {
    turnstile?: TurnstileApi
  }
}

let loading: Promise<TurnstileApi> | null = null
function load(): Promise<TurnstileApi> {
  if (window.turnstile) return Promise.resolve(window.turnstile)
  loading ??= new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = SCRIPT
    script.async = true
    script.onload = () => (window.turnstile ? resolve(window.turnstile) : reject(new Error('Turnstile did not start')))
    script.onerror = () => {
      loading = null
      reject(new Error('The bot check could not be loaded'))
    }
    document.head.appendChild(script)
  })
  return loading
}

interface Props {
  onToken: (token: string) => void
  onProblem: (message: string) => void
}

/** The widget is invisible unless Cloudflare needs the visitor to do something ("interaction-only"). */
export function TurnstileWidget({ onToken, onProblem }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const callbacks = useRef({ onToken, onProblem })
  callbacks.current = { onToken, onProblem }

  useEffect(() => {
    let widget: string | null = null
    let api: TurnstileApi | null = null
    let gone = false
    load()
      .then((turnstile) => {
        if (gone || !box.current) return
        api = turnstile
        widget = turnstile.render(box.current, {
          sitekey: SITE_KEY,
          appearance: 'interaction-only',
          callback: (token: string) => callbacks.current.onToken(token),
          'error-callback': () => callbacks.current.onProblem('The bot check could not finish. Please reload the page.'),
          'expired-callback': () => callbacks.current.onProblem('The bot check expired. Please reload the page.'),
        })
      })
      .catch((e: Error) => callbacks.current.onProblem(e.message))
    return () => {
      gone = true
      if (api && widget) api.remove(widget)
    }
  }, [])

  return <div ref={box} data-testid="turnstile" />
}
