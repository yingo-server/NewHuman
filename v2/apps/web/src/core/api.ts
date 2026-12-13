import type {
  AuditEntry,
  HealthResponse,
  ListResponse,
  LoginRequest,
  LoginResponse,
  MessageListResponse,
  MessageQuery,
  ModelCreate,
  ModelView,
  ProblemDetail,
  ProviderCreate,
  ProviderView,
  SessionView,
  SettingValues,
  SettingsPatchResponse,
  SettingsSchemaResponse,
} from './types'
import { clearToken, getToken } from './store'

const BASE = '/api/v1'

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
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return '发生未知错误'
}
