import type {
  AuditEntry,
  HealthResponse,
  ListResponse,
  LoginRequest,
  LoginResponse,
  MemoActionResponse,
  MemoListResponse,
  MediaListResponse,
  MemoStatusFilter,
  MessageListResponse,
  MessageQuery,
  ModelCreate,
  ModelView,
  ProblemDetail,
  ProviderCreate,
  ProviderView,
  SessionCreate,
  SessionView,
  SettingValues,
  SettingsPatchResponse,
  SettingsSchemaResponse,
  TurnCreate,
  TurnEvent,
  TurnEventsResponse,
  TurnResponse,
} from './types'
import { clearToken, getToken } from './store'

const BASE = '/api/v1'

/**
 * SSE endpoint for one turn. `base` is injectable so this stays a pure function
 * in node tests (no `window`) and callers may pass an absolute origin.
 */
export function turnStreamUrl(
  turnId: string,
  afterSeq: number,
  base: string = BASE,
): string {
  // No token in the query string: credentials belong in the Authorization
  // header so they never land in proxy access logs or browser history.
  const params = new URLSearchParams({ after_seq: String(afterSeq) })
  return `${base}/turns/${encodeURIComponent(turnId)}/stream?${params.toString()}`
}

/** Stream a turn's SSE events with the Authorization header (fetch-based). */
export async function streamTurnEvents(
  turnId: string,
  afterSeq: number,
  onEvent: (event: TurnEvent) => void,
  signal?: AbortSignal,
  base: string = BASE,
): Promise<void> {
  const headers: Record<string, string> = { Accept: 'text/event-stream' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const url = turnStreamUrl(turnId, afterSeq, base)
  const response = await fetch(url, { headers, signal })
  if (!response.ok || !response.body) {
    throw new ApiError(response.status, `stream failed (${response.status})`, 'http_error', null)
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  const emitFrame = (frame: string): void => {
    // Per the SSE spec, multiple `data:` lines in one frame are joined by \n.
    const dataLines: string[] = []
    for (const line of frame.split('\n')) {
      if (line.startsWith('data:')) dataLines.push(line.slice(5).replace(/^ /, ''))
    }
    if (dataLines.length === 0) return
    try {
      const parsed = JSON.parse(dataLines.join('\n')) as Record<string, unknown>
      if (
        typeof parsed.seq === 'number' &&
        typeof parsed.ts === 'string' &&
        typeof parsed.type === 'string'
      ) {
        onEvent({ seq: parsed.seq, ts: parsed.ts, type: parsed.type, payload: parsed.payload })
      }
    } catch {
      /* ignore malformed frame / heartbeat */
    }
  }

  const drain = (flush: boolean): void => {
    // Normalise CRLF and lone CR so \n\n framing always matches.
    buffer = buffer.replace(/\r\n?/g, '\n')
    let boundary = buffer.indexOf('\n\n')
    while (boundary !== -1) {
      emitFrame(buffer.slice(0, boundary))
      buffer = buffer.slice(boundary + 2)
      boundary = buffer.indexOf('\n\n')
    }
    if (flush && buffer.trim()) {
      emitFrame(buffer)
      buffer = ''
    }
  }

  for (;;) {
    const { value, done } = await reader.read()
    if (done) {
      buffer += decoder.decode()
      drain(true)
      break
    }
    buffer += decoder.decode(value, { stream: true })
    drain(false)
  }
}

/** Thrown for every non-2xx response, carrying parsed problem+json details. */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string | null

  constructor(status: number, message: string, code: string, requestId: string | null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.requestId = requestId
  }
}

/** Subscribers (e.g. the root app) react to forced logouts. */
const unauthorizedListeners = new Set<() => void>()
export function onUnauthorized(listener: () => void): () => void {
  unauthorizedListeners.add(listener)
  return () => unauthorizedListeners.delete(listener)
}

function handleUnauthorized(): void {
  clearToken()
  for (const listener of unauthorizedListeners) listener()
}

async function parseError(response: Response): Promise<ApiError> {
  let detail: ProblemDetail | null = null
  try {
    detail = (await response.json()) as ProblemDetail
  } catch {
    /* non-JSON error body */
  }
  const problem = detail?.error
  return new ApiError(
    response.status,
    detail?.detail ?? problem?.message ?? `请求失败（${response.status}）`,
    problem?.code ?? 'http_error',
    problem?.request_id ?? response.headers.get('X-Request-ID'),
  )
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  body?: unknown
  /** Login has no token yet. */
  anonymous?: boolean
  signal?: AbortSignal
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {}
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  if (!options.anonymous) {
    const token = getToken()
    if (token) headers.Authorization = `Bearer ${token}`
  }

  let response: Response
  try {
    response = await fetch(`${BASE}${path}`, {
      method: options.method ?? 'GET',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    })
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === 'AbortError') throw cause
    throw new ApiError(0, '无法连接到服务，请检查网络后重试', 'network_error', null)
  }

  if (!response.ok) {
    if (response.status === 401) handleUnauthorized()
    throw await parseError(response)
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export const api = {
  streamTurnEvents,
  listMedia: (params: { session_id: string; tag?: string; include_drill?: boolean; limit?: number; offset?: number }, signal?: AbortSignal) => {
    const query = new URLSearchParams({ session_id: params.session_id })
    if (params.tag) query.set('tag', params.tag)
    if (params.include_drill) query.set('include_drill', 'true')
    if (params.limit !== undefined) query.set('limit', String(params.limit))
    if (params.offset !== undefined) query.set('offset', String(params.offset))
    const suffix = query.toString() ? `?${query.toString()}` : ''
    return request<MediaListResponse>(`/media${suffix}`, { signal })
  },
  addMediaTag: (assetId: string, tag: string) =>
    request<{ ok: boolean }>(`/media/${encodeURIComponent(assetId)}/tags`, {
      method: 'POST',
      body: { tag },
    }),
  login: (payload: LoginRequest, signal?: AbortSignal) =>
    request<LoginResponse>('/auth/login', {
      method: 'POST',
      body: payload,
      anonymous: true,
      signal,
    }),
  logout: () =>
    request<{ ok: boolean }>('/auth/logout', {
      method: 'POST',
      signal: AbortSignal.timeout(5_000),
    }),
  health: (signal?: AbortSignal) => request<HealthResponse>('/health', { signal }),
  listModels: (signal?: AbortSignal) => request<ListResponse<ModelView>>('/models', { signal }),
  createModel: (payload: ModelCreate) =>
    request<ModelView>('/models', { method: 'POST', body: payload }),
  deleteModel: (id: string) =>
    request<void>(`/models/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  listProviders: (signal?: AbortSignal) =>
    request<ListResponse<ProviderView>>('/providers', { signal }),
  createProvider: (payload: ProviderCreate) =>
    request<ProviderView>('/providers', { method: 'POST', body: payload }),
  deleteProvider: (id: string) =>
    request<void>(`/providers/${encodeURIComponent(id)}`, { method: 'DELETE' }),

  listSessions: (signal?: AbortSignal) =>
    request<ListResponse<SessionView>>('/sessions', { signal }),
  createSession: (payload: SessionCreate) =>
    request<SessionView>('/sessions', { method: 'POST', body: payload }),
  listMessages: (sessionId: string, query: MessageQuery, signal?: AbortSignal) => {
    const params = new URLSearchParams({
      limit: String(query.limit),
      offset: String(query.offset),
    })
    if (query.q.trim()) params.set('q', query.q.trim())
    return request<MessageListResponse>(
      `/sessions/${encodeURIComponent(sessionId)}/messages?${params.toString()}`,
      { signal },
    )
  },

  getSettings: (signal?: AbortSignal) => request<SettingValues>('/settings', { signal }),
  getSettingsSchema: (signal?: AbortSignal) =>
    request<SettingsSchemaResponse>('/settings/schema', { signal }),
  patchSettings: (payload: SettingValues, signal?: AbortSignal) =>
    request<SettingsPatchResponse>('/settings', {
      method: 'PATCH',
      body: payload,
      signal,
    }),

  listAudit: (limit: number, offset: number, signal?: AbortSignal) =>
    request<ListResponse<AuditEntry>>(
      `/audit?${new URLSearchParams({ limit: String(limit), offset: String(offset) }).toString()}`,
      { signal },
    ),

  /** Execute one turn synchronously; may be slow or return 409 when busy. */
  getTurn: (turnId: string, signal?: AbortSignal) =>
    request<TurnResponse>(`/turns/${encodeURIComponent(turnId)}`, { signal }),
  createTurn: (sessionId: string, payload: TurnCreate, signal?: AbortSignal) =>
    request<TurnResponse>(`/sessions/${encodeURIComponent(sessionId)}/turns`, {
      method: 'POST',
      body: payload,
      signal,
    }),
  /** Event timeline for a turn. The API may not implement this yet (404). */
  listTurnEvents: (turnId: string, afterSeq = 0, signal?: AbortSignal) =>
    request<TurnEventsResponse>(
      `/turns/${encodeURIComponent(turnId)}/events?${new URLSearchParams({ after_seq: String(afterSeq) }).toString()}`,
      { signal },
    ),

  listMemos: (status: MemoStatusFilter = 'pending', signal?: AbortSignal) =>
    request<MemoListResponse>(
      `/memos?${new URLSearchParams({ status }).toString()}`,
      { signal },
    ),
  approveMemo: (memoId: string, suggestion?: string, signal?: AbortSignal) =>
    request<MemoActionResponse>(`/memos/${encodeURIComponent(memoId)}/approve`, {
      method: 'POST',
      body: suggestion === undefined ? {} : { suggestion },
      signal,
    }),
  rejectMemo: (memoId: string, signal?: AbortSignal) =>
    request<MemoActionResponse>(`/memos/${encodeURIComponent(memoId)}/reject`, {
      method: 'POST',
      signal,
    }),
  readMemo: (memoId: string, signal?: AbortSignal) =>
    request<MemoActionResponse>(`/memos/${encodeURIComponent(memoId)}/read`, {
      method: 'POST',
      signal,
    }),
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return '发生未知错误'
}
