// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

export interface Usage {
  input_tokens: number;
  output_tokens: number;
}

export interface Stats {
  schema: number;
  day: string;
  in_count: number;
  out_count: number;
  usage: Usage;
  groups?: Record<string, { in_count: number; out_count: number; usage: Usage }>;
  updated_at: number;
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
}

export interface GroupMeta {
  group_id: string;
  note: string;
  protocol: string;
  enabled: boolean;
  connected_at: number;
  memo_unread: number;
}

export type RecordDir = "in" | "out";
export type RecordStatus = "sent" | "replaced" | "refused";
export type RecordKind = "chat" | "command";

export interface MessageRecord {
  id: string;
  ts: number;
  turn_id: string | null;
  dir: RecordDir;
  // in
  sender_id?: string;
  sender_name?: string;
  raw_text: string;
  rate_limited?: boolean;
  kind: RecordKind;
  // out
  status?: RecordStatus;
  trigger_ids?: string[];
  post_text?: string | null;
  reason?: string;
}

export interface DialogueEntry {
  id: string;
  ts: number;
  role: "operator" | "assistant" | "system";
  text: string;
  memo_id: string | null;
}

export interface Step {
  kind: string;
  [key: string]: unknown;
}

export interface TurnDetail {
  id: string;
  ts: number;
  source: string;
  mode: string;
  steps: Step[];
}

export type Decision = "pass" | "replace" | "refuse";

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

export interface VersionInfo {
  version: string;
  display: string;
  author: string;
  copyright: string;
  license: string;
}

export interface SettingsInfo {
  base_url: string;
  has_password: boolean;
  main_model: string;
  post_model: string;
  edit_model: string;
  thinking: { main: string; post: string; edit: string };
  max_tokens: { main: number; post: number; edit: number };
  debounce: number;
  rate: {
    user_window: number;
    user_limit: number;
    user_minute: number;
    group_minute: number;
  };
}

export interface PromptInfo {
  name: string;
  text: string;
  custom: boolean;
}

export interface OverviewResponse {
  stats: Stats;
  groups: Group[];
  memos: number;
  bots: number;
  runtime: RuntimeInfo;
  settings?: SettingsInfo;
}

/** SSE event payloads emitted by POST /api/groups/{id}/chat. */
export type StreamEvent =
  | { type: "stage"; stage: "main" | "post" | "edit" }
  | { type: "delta"; stage: string; text: string }
  | {
      type: "final";
      decision: Decision | "edit";
      final_text: string;
      segments?: string[];
      reason: string;
      category: string;
      published?: boolean;
    }
  | { type: "error"; message: string }
  | { type: "done" };


export interface BlockedSender {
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
  turn_id?: string | null;
}

export interface SecurityResponse {
  filtered: BlockedSender[];
  events: SecurityEvent[];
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

export interface RuntimeInfo {
  first_run_at: number;
  last_start_at: number;
  starts: number;
  uptime_seconds: number;
  age_seconds: number;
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
