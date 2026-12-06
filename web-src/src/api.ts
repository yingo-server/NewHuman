// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import type {
  Analytics,
  Bot,
  DialogueEntry,
  Group,
  GroupMeta,
  Memo,
  OverviewResponse,
  MessageRecord,
  PromptInfo,
  SecurityResponse,
  SettingsInfo,
  StreamEvent,
  TurnDetail,
  VersionInfo,
} from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(path, {
    cache: "no-store",
    ...init,
    headers: { Accept: "application/json", ...(init?.headers ?? {}) },
  });
  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const body = (await resp.json()) as { detail?: string; error?: string };
      detail = body.detail ?? body.error ?? detail;
    } catch {
      /* keep status text */
    }
    throw new ApiError(resp.status, detail);
  }
  return (await resp.json()) as T;
}

function qs(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

import { DataCache } from "./cache";

/** Shared cache. Keys are prefixed so a change notice can drop just one group. */
export const cache = new DataCache(60_000);

export const api = {
  overview: (force = false): Promise<OverviewResponse> =>
    cache.resolve("overview", () => request("/api/overview"), force),

  bots: (force = false): Promise<{ bots: Bot[] }> =>
    cache.resolve("bots", () => request("/api/bots"), force),

  saveBot: async (bot: Partial<Bot>): Promise<{ ok: boolean; bot: Bot }> => {
    const out = await request<{ ok: boolean; bot: Bot }>("/api/bots", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(bot),
    });
    cache.drop("bots");
    return out;
  },

  botActive: async (id: string, enabled: boolean): Promise<{ ok: boolean }> => {
    const out = await request<{ ok: boolean }>(
      `/api/bots/${encodeURIComponent(id)}/active${qs({ enabled })}`,
      { method: "POST" },
    );
    cache.drop("bots");
    return out;
  },

  botEnabled: async (id: string, enabled: boolean): Promise<{ ok: boolean }> => {
    const out = await request<{ ok: boolean }>(
      `/api/bots/${encodeURIComponent(id)}/enabled${qs({ enabled })}`,
      { method: "POST" },
    );
    cache.drop("bots");
    return out;
  },

  deleteBot: async (id: string): Promise<{ ok: boolean }> => {
    const out = await request<{ ok: boolean }>(`/api/bots/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
    cache.drop("bots");
    return out;
  },

  security: (botId: string, groupId: string, force = false): Promise<SecurityResponse> =>
    cache.resolve(
      `security:${botId}:${groupId}`,
      () => request(`/api/security/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}`),
      force,
    ),

  block: (
    botId: string,
    groupId: string,
    senderId: string,
    hours: number,
  ): Promise<{ ok: boolean }> =>
    request(
      `/api/security/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}/block${qs({
        sender_id: senderId,
        hours,
      })}`,
      { method: "POST" },
    ),

  unblock: (botId: string, groupId: string, senderId: string): Promise<{ ok: boolean }> =>
    request(
      `/api/security/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}/unblock${qs({
        sender_id: senderId,
      })}`,
      { method: "POST" },
    ),
  version: (): Promise<VersionInfo> => request("/api/version"),
  settings: (force = false): Promise<SettingsInfo> =>
    cache.resolve("settings", () => request("/api/settings"), force),

  logs: (unit: string, lines = 300, level = "", q = ""): Promise<{ lines: string[]; count: number }> =>
    request(`/api/logs${qs({ unit, lines, level, q })}`),

  health: (): Promise<{
    ok: boolean;
    checks: Record<string, boolean | number>;
    process?: {
      uptime_seconds: number;
      memory_mb?: number;
      threads?: number;
      cpu_seconds?: number;
      disk_total_gb?: number;
      disk_used_pct?: number;
      load?: number[];
    };
  }> => request("/api/health"),

  crashes: (): Promise<Record<string, { crashes: number; starts: number }>> =>
    request("/api/crashes"),

  probe: (): Promise<{ ok: boolean; model?: string; reply?: string; error?: string }> =>
    request("/api/health/probe", { method: "POST" }),

  testBot: (
    id: string,
    payload: { app_id?: string; secret_env?: string; app_secret?: string },
  ): Promise<{ ok: boolean; message?: string; error?: string; expires_in?: number }> =>
    request(`/api/bots/${encodeURIComponent(id)}/test`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  analytics: (botId: string, groupId: string, force = false): Promise<Analytics> =>
    cache.resolve(
      `analytics:${botId}:${groupId}`,
      () =>
        request(
          `/api/analytics/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}`,
        ),
      force,
    ),

  saveSettings: (values: Record<string, string | number>): Promise<{ ok: boolean }> =>
    request("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    }),

  groups: (): Promise<{ groups: Group[] }> => request("/api/groups"),

  setNote: async (
    botId: string,
    groupId: string,
    note: string,
  ): Promise<{ ok: boolean }> => {
    const out = await request<{ ok: boolean }>(
      `/api/groups/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}/note${qs({ note })}`,
      { method: "POST" },
    );
    cache.drop("overview");
    return out;
  },

  messages: (
    botId: string,
    groupId: string,
    limit = 200,
    force = false,
  ): Promise<{ group: GroupMeta; records: MessageRecord[] }> =>
    cache.resolve(
      `messages:${botId}:${groupId}`,
      () =>
        request(
          `/api/groups/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}/messages${qs({ limit })}`,
        ),
      force,
    ),

  turn: (botId: string, groupId: string, turnId: string): Promise<TurnDetail> =>
    request(
      `/api/groups/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}/turn/${encodeURIComponent(turnId)}`,
    ),

  dialogue: (
    botId: string,
    groupId: string,
    limit = 30,
    force = false,
  ): Promise<{ entries: DialogueEntry[] }> =>
    cache.resolve(
      `dialogue:${botId}:${groupId}`,
      () =>
        request(
          `/api/dialogue/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}${qs({ limit })}`,
        ),
      force,
    ),

  memos: (force = false): Promise<{ memos: Memo[]; unread: number }> =>
    cache.resolve("memos", () => request("/api/memos"), force),

  memoRead: (botId: string, groupId: string, memoId: string): Promise<{ ok: boolean }> =>
    request(
      `/api/memos/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}/${encodeURIComponent(memoId)}/read`,
      { method: "POST" },
    ),

  memoApprove: (
    botId: string,
    groupId: string,
    memoId: string,
    suggested: string,
  ): Promise<{ ok: boolean }> =>
    request(
      `/api/memos/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}/${encodeURIComponent(memoId)}/approve`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ suggested }),
      },
    ),

  memoReject: (
    botId: string,
    groupId: string,
    memoId: string,
  ): Promise<{ ok: boolean }> =>
    request(
      `/api/memos/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}/${encodeURIComponent(memoId)}/reject`,
      { method: "POST" },
    ),

  prompt: (name: string, force = false): Promise<PromptInfo> =>
    cache.resolve(`prompt:${name}`, () => request(`/api/prompts/${encodeURIComponent(name)}`), force),

  savePrompt: (name: string, text: string): Promise<{ ok: boolean }> =>
    request(`/api/prompts/${encodeURIComponent(name)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }),

  resetPrompt: (name: string): Promise<{ ok: boolean }> =>
    request(`/api/prompts/${encodeURIComponent(name)}/reset`, { method: "POST" }),

  /** Streaming turn. Calls onEvent for each SSE payload. */
  async streamTurn(
    botId: string,
    groupId: string,
    text: string,
    mode: "chat" | "edit",
    onEvent: (ev: StreamEvent) => void,
    signal?: AbortSignal,
  ): Promise<void> {
    const resp = await fetch(
      `/api/groups/${encodeURIComponent(botId)}/${encodeURIComponent(groupId)}/chat`,
      {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
        body: JSON.stringify({ text, mode }),
        signal: signal ?? null,
      },
    );
    if (!resp.ok || !resp.body) {
      throw new ApiError(resp.status, `HTTP ${resp.status}`);
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";
      for (const frame of frames) {
        const line = frame.split("\n").find((l) => l.startsWith("data: "));
        if (!line) continue;
        try {
          onEvent(JSON.parse(line.slice(6)) as StreamEvent);
        } catch {
          /* ignore malformed frame */
        }
      }
    }
  },
};
