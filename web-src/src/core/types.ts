// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

/** Shapes returned by the backend. Keep in sync with src/newhuman/store/repo.py */

export interface Usage {
  input_tokens: number;
  output_tokens: number;
}

export interface Group {
  group_id: string;
  bot_id?: string;
  note: string;
  protocol: string;
  connected_at: number;
  last_active_at: number;
  in_count: number;
  out_count: number;
  usage?: Usage;
  enabled?: boolean;
  memo_unread?: number;
}

export interface GroupMeta {
  group_id: string;
  note: string;
  protocol: string;
  enabled: boolean;
  connected_at: number;
  memo_unread: number;
}

export type MessageStatus = "sent" | "replaced" | "refused";

export interface Message {
  id: string;
  ts: number;
  turn_id: string | null;
  dir: "in" | "out";
  status?: MessageStatus;
  kind?: "chat" | "command";
  sender_id?: string;
  sender_name?: string;
  raw_text: string;
  post_text?: string | null;
  reason?: string;
  rate_limited?: boolean;
  trigger_ids?: string[];
}

export interface TurnStep {
  kind: string;
  [key: string]: unknown;
}

export interface Turn {
  id: string;
  ts: number;
  source?: string;
  mode?: string;
  steps: TurnStep[];
}

export interface DialogueEntry {
  id: string;
  ts: number;
  role: "operator" | "assistant" | "system";
  text: string;
  memo_id?: string | null;
}

export interface Memo {
  schema: number;
  id: string;
  bot_id: string;
  group_id: string;
  group_note: string;
  ts: number;
  severity: string;
  category: string;
  reason: string;
  suggested: string;
  status: string;
  read: boolean;
  turn_id: string | null;
}

export interface Bot {
  id: string;
  name: string;
  protocol: string;
  app_id: string;
  secret_env: string;
  active_message: boolean;
  enabled: boolean;
  groups?: number;
}

export interface Blocked {
  sender_id: string;
  level: string;
  until: number;
  permanent: boolean;
  expired: boolean;
  remaining: number | null;
}

export interface SecurityEvent {
  id: string;
  ts: number;
  sender_id?: string;
  kind?: string;
  action?: string;
  note?: string;
}

export interface SecurityInfo {
  filtered: Blocked[];
  events: SecurityEvent[];
}

export interface Analytics {
  turns: number;
  outcome: { pass: number; replace: number; refuse: number };
  pass_rate: number;
  refuse_rate: number;
  latency_ms: { avg: number; p50: number; p95: number };
  hourly: number[];
  by_model: Record<string, number>;
  by_category: Record<string, number>;
}

export interface Stats {
  schema: number;
  day: string;
  in_count: number;
  out_count: number;
  usage: Usage;
  groups?: Record<string, unknown>;
  updated_at?: number;
}

export interface Runtime {
  first_run_at: number;
  last_start_at: number;
  starts: number;
  uptime_seconds: number;
  age_seconds: number;
}

export interface SettingsInfo {
  base_url: string;
  has_password: boolean;
  main_model: string;
  post_model: string;
  edit_model: string;
  model_fallbacks?: string;
  thinking: { main: string; post: string; edit: string };
  max_tokens: { main: number; post: number; edit: number };
  debounce: number;
  embed_model: string;
  memory_mode: string;
  rate: { user_window: number; user_limit: number; user_minute: number; group_minute: number };
}

export interface ProcessInfo {
  uptime_seconds: number;
  memory_mb?: number;
  threads?: number;
  cpu_seconds?: number;
  disk_total_gb?: number;
  disk_used_pct?: number;
  load?: number[];
}

export interface HealthInfo {
  ok: boolean;
  checks: Record<string, boolean | number>;
  process?: ProcessInfo;
}

export interface OverviewData {
  stats: Stats;
  groups: Group[];
  runtime: Runtime;
  memos: number;
  bots: number;
}

export interface PromptInfo {
  name: string;
  text: string;
  custom: boolean;
}

export interface VersionInfo {
  version: string;
  display: string;
  author: string;
  copyright: string;
  license: string;
}

export type StreamEvent =
  | { type: "open" }
  | { type: "stage"; stage: string }
  | { type: "delta"; stage?: string; text: string }
  | {
      type: "final";
      decision: string;
      final_text: string;
      segments?: string[];
      reason?: string;
      category?: string;
      published?: boolean;
    }
  | { type: "error"; message?: string }
  | { type: "done" };
