// Calls to the Forecast Studio API. The base address is a build-time value (not a secret).
// The session token lives in localStorage so a returning visitor finds the same draft (the server keeps visitor data for 30 days).
import type {
  Accuracy,
  AiScenario,
  AiScenarioRequest,
  AiStatus,
  AiText,
  Baseline,
  Calc,
  Cash,
  CalcRequest,
  Compare,
  CompareRequest,
  Context,
  DraftOut,
  DraftState,
  Drivers,
  NewVersionSource,
  Pl,
  PlRequest,
  Preview,
  SavedDrafts,
  View,
  ViewRef,
  VersionCompare,
  VersionRow,
  PreviewRequest,
  PublishPage,
  PublishRequest,
  Scenarios,
  ScenariosRequest,
  WorkflowStatus,
} from './types'

const BASE = (import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000').replace(/\/$/, '')
const PREFIX = '/api/forecast'
const TOKEN_KEY = 'fs-session'

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
    readonly errorId?: string,
    readonly retryAfter?: number,
  ) {
    super(message)
  }
}

let token: string | null = typeof localStorage === 'undefined' ? null : localStorage.getItem(TOKEN_KEY)
const lostListeners = new Set<() => void>()

export const getToken = () => token
export function setToken(value: string | null) {
  token = value
  if (value) localStorage.setItem(TOKEN_KEY, value)
  else localStorage.removeItem(TOKEN_KEY)
}
/** The page is told when the server no longer knows the session (it expired or was cleaned up). */
export function onSessionLost(listener: () => void) {
  lostListeners.add(listener)
  return () => {
    lostListeners.delete(listener)
  }
}

async function failure(response: Response): Promise<ApiError> {
  let body: { message?: string; errorId?: string; code?: string } = {}
  try {
    body = await response.json()
  } catch {
    // not JSON: keep the generic text
  }
  const retry = Number(response.headers.get('Retry-After'))
  return new ApiError(
    body.message ?? 'The forecast engine did not answer as expected.',
    response.status,
    body.code,
    body.errorId,
    Number.isFinite(retry) && retry > 0 ? retry : undefined,
  )
}

async function send(method: string, path: string, body: unknown, timeoutMs: number): Promise<Response> {
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (token) headers.Authorization = `Bearer ${token}`
  let response: Response
  try {
    response = await fetch(`${BASE}${PREFIX}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    })
  } catch {
    throw new ApiError('The forecast engine did not answer. It may still be waking up, please try again.', 0, 'network')
  }
  if (!response.ok) {
    const error = await failure(response)
    if (response.status === 401 && error.code === 'session_required') {
      setToken(null)
      lostListeners.forEach((listener) => listener())
    }
    throw error
  }
  return response
}

async function json<T>(method: string, path: string, body?: unknown, timeoutMs = 30_000): Promise<T> {
  return (await (await send(method, path, body, timeoutMs)).json()) as T
}

/** Answers as soon as the app is awake. Waits at most `timeoutMs` (a cold start takes up to a minute). */
export const waitForHealth = (timeoutMs: number) => json<{ status: string }>('GET', '/health', undefined, timeoutMs)

export async function startSession(turnstileToken: string, timeoutMs = 60_000): Promise<string> {
  const { sessionToken } = await json<{ sessionToken: string }>('POST', '/session', { turnstileToken }, timeoutMs)
  setToken(sessionToken)
  return sessionToken
}

export const getContext = () => json<Context>('GET', '/context')
export const getDefaultDrivers = () => json<Drivers>('GET', '/drivers/default')
export const calculate = (request: CalcRequest) => json<Calc>('POST', '/calculate', request)
export const previewAdjustment = (request: PreviewRequest) => json<Preview>('POST', '/adjustments/preview', request)
export const getPl = (request: PlRequest) => json<Pl>('POST', '/pl', request)
export const getScenarios = (request: ScenariosRequest) => json<Scenarios>('POST', '/scenarios', request)
export const getCash = (request: CalcRequest) => json<Cash>('POST', '/cash', request)
export const getBaseline = (series: string | null) => json<Baseline>('GET', series ? `/baseline?series=${encodeURIComponent(series)}` : '/baseline')
export const compareSeries = (request: CompareRequest) => json<Compare>('POST', '/baseline/compare', request)
export const getDraft = () => json<DraftOut>('GET', '/drafts/current')
export const putDraft = (state: DraftState) => json<{ versionName: string; updatedAt: string; status: WorkflowStatus }>('PUT', '/drafts/current', state)
export const newDraft = (source: NewVersionSource, savedId?: number) =>
  json<DraftOut>('POST', '/drafts', savedId === undefined ? { source } : { source, savedId })
/** A published version's inputs, to show it read-only, with the check of its recalculated totals (4.9b). */
export const getView = (target: ViewRef) => json<View>('GET', `/view/${target}`)
export const getSavedDrafts = () => json<SavedDrafts>('GET', '/drafts/saved')
export const saveDraft = (name: string, replace = false) => json<SavedDrafts>('POST', '/drafts/saved', { name, replace })
export const deleteSavedDraft = (id: number) => json<SavedDrafts>('DELETE', `/drafts/saved/${id}`)
export const getPublish = (scenario: string) => json<PublishPage>('GET', `/publish?scenario=${encodeURIComponent(scenario)}`)
export const submitVersion = (id: number, scenario: string) => json<PublishPage>('POST', `/versions/${id}/submit`, { scenario })
export const approveVersion = (id: number, scenario: string) => json<PublishPage>('POST', `/versions/${id}/approve`, { scenario })
// longer than usual: the database allocates and checks every published row
export const publishVersion = (id: number, request: PublishRequest) => json<PublishPage>('POST', `/versions/${id}/publish`, request, 90_000)
export const getVersions = () => json<{ versions: VersionRow[] }>('GET', '/versions')
export const getVersion = (id: number, scenario: string) => json<VersionCompare>('GET', `/versions/${id}?scenario=${encodeURIComponent(scenario)}`)
export const getAccuracy = () => json<Accuracy>('GET', '/accuracy')
export const getAiStatus = () => json<AiStatus>('GET', '/ai/status')
// longer than usual: Claude has to answer before the server can check and calculate
export const aiScenario = (request: AiScenarioRequest) => json<AiScenario>('POST', '/ai/scenario', request, 60_000)
// longer still: a text that fails the checks is asked for once more
export const aiCommentary = (request: PlRequest) => json<AiText>('POST', '/ai/commentary', request, 90_000)
export const aiBridgeSummary = (request: ScenariosRequest) => json<AiText>('POST', '/ai/bridge-summary', request, 90_000)

/** Downloads a file the server builds (the Authorization header cannot go on a plain link, so it is fetched and saved as a blob). */
export async function download(path: string, fallbackName: string): Promise<void> {
  const response = await send('GET', path, undefined, 60_000)
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallbackName
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
