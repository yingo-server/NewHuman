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

/** ---- Sessions & messages ---- */

export interface SessionView {
  id: string
  bot_id: string
  title: string
  kind: string
  /** UTC ISO-8601 string. */
  created_at: string
  /** UTC ISO-8601 string. */
  last_active_at: string
  in_count: number
  out_count: number
}

export interface SessionCreate {
  id?: string
  title?: string
  kind?: 'group' | 'private'
  bot_id?: string
}

export interface SessionMessage {
  id: string
  session_id: string
  /** UTC ISO-8601 string. */
  ts: string
  direction: string
  sender_id: string
  sender_name: string | null
  text: string
  status: string
}

export interface MessageListResponse extends ListResponse<SessionMessage> {
  limit: number
  offset: number
}

export interface MessageQuery {
  limit: number
  offset: number
  q: string
}

/** ---- Settings ---- */

export type SettingValue = string | number | boolean
export type SettingValues = Record<string, SettingValue>

export interface SettingSchemaItem {
  key: string
  type: string
  default: SettingValue
  enum?: Array<string | number> | null
  ge?: number | null
  le?: number | null
  secret?: boolean
}

export interface SettingsSchemaResponse {
  items: SettingSchemaItem[]
}

export interface SettingsPatchResponse {
  settings: SettingValues
  ignored: string[]
}

/** ---- Audit ---- */

export interface AuditEntry {
  id: number
  actor: string
  action: string
  target: string
  /** UTC ISO-8601 string. */
  created_at: string
  /** Presence of a value tied to a secret; never rendered verbatim. */
  secret_value: string | boolean | number | null
}

export interface AuditQuery {
  limit: number
  offset: number
}

/** ---- Turns (P2 drill/rehearsal) ---- */

export type TurnSource = 'web' | 'qq' | 'cli'
export type TurnMode = 'chat' | 'drill'

export interface TurnCreate {
  text: string
  source?: TurnSource
  mode?: TurnMode
  /** Async enqueue returns 202 {turn_id, state:"queued"} instead of a full turn. */
  async?: boolean
  external_id?: string
  media?: string[]
}

export interface MediaView {
  id: string
  kind: string
  source_url: string
  mime: string | null
  scope: string
  status: string
}

export interface MediaListResponse {
  items: MediaView[]
  total: number
}

/** Gate decision attached to a completed turn; null when no gate ran. */
export interface TurnGate {
  decision: string
  category: string
  recurrence: string
  reason: string
  final_text: string
}

/** Delivery outcome attached to a completed turn; null when nothing was delivered. */
export interface TurnDelivery {
  status: string
  /** Number of segments actually delivered. */
  sent: number
  total: number
  published: boolean
  /** Legacy alias accepted from older backends. */
  delivered_count?: number
}

export interface TurnResponse {
  turn_id: string
  state: string
  gate?: TurnGate | null
  delivery?: TurnDelivery | null
  reply_text?: string
  segments?: string[]
  /** Async/duplicate responses carry no turn body. */
  duplicate?: boolean
}

/** One entry in a turn's event timeline. */
export interface TurnEvent {
  seq: number
  ts: string
  type: string
  payload: unknown
}

export interface TurnEventsResponse {
  items: TurnEvent[]
  total: number
}

/** One `data:` frame on the SSE stream. Same wire shape as a timeline event. */
export type TurnStreamEvent = TurnEvent

/** ---- Memos (P2 approval queue) ---- */

export type MemoStatus = 'pending' | 'approved' | 'rejected'
export type MemoStatusFilter = MemoStatus | 'all'

export interface Memo {
  id: string
  session_id: string
  turn_id: string
  category: string
  reason: string
  suggestion: string
  status: MemoStatus
  read: boolean
  /** UTC ISO-8601 string. */
  created_at: string
  /** UTC ISO-8601 string; null while unresolved. */
  resolved_at: string | null
}

export type MemoListResponse = ListResponse<Memo>

export interface MemoActionResponse {
  ok: true
  memo: Memo
}
