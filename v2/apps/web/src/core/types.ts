/** API contract types — mirrors v2/apps/api domain entities / route responses. */

export interface LoginRequest {
  password: string
}

export interface LoginResponse {
  token: string
  /** UTC ISO-8601 string. */
  expires_at: string
}

export interface HealthResponse {
  status: string
  db: string
}

/** problem+json error body returned by the API. */
export interface ProblemDetail {
  detail: string
  error?: {
    code: string
    message: string
    request_id: string
    [key: string]: unknown
  }
}

export type ProviderKind = 'openai' | 'anthropic' | 'gemini' | 'azure' | 'custom'

export const PROVIDER_KINDS: readonly ProviderKind[] = [
  'openai',
  'anthropic',
  'gemini',
  'azure',
  'custom',
]

export interface ModelView {
  id: string
  name: string
  provider_id: string
  label: string | null
  context_window: number | null
  status: string
}

export interface ModelCreate {
  id?: string | null
  name: string
  provider_id: string
  label?: string | null
  context_window?: number | null
}

export interface ProviderView {
  id: string
  name: string
  base_url: string
  kind: ProviderKind
  has_api_key: boolean
  status: string
}

export interface ProviderCreate {
  id?: string | null
  name: string
  base_url: string
  api_key: string
  kind?: ProviderKind
}

export interface ListResponse<T> {
  items: T[]
  total: number
}
