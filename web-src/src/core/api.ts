// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { Cache } from "./cache";
import type {
  Analytics,
  Blocked,
  Bot,
  DialogueEntry,
  Group,
  GroupMeta,
  HealthInfo,
  Memo,
  Message,
  OverviewData,
  PromptInfo,
  SecurityInfo,
  SettingsInfo,
  StreamEvent,
  Turn,
  VersionInfo,
} from "./types";

/** Shared cache instance. Keys are prefixed so a change can drop one group. */
export const cache = new Cache(60_000);

class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(path, { cache: "no-store", ...init });
  } catch (e) {
    throw new ApiError(`网络不可用：${(e as Error).message}`, 0);
  }
  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const body = (await resp.json()) as { detail?: string };
      if (body?.detail) detail = body.detail;
    } catch {
      /* non-json error body */
    }
    throw new ApiError(detail || `HTTP ${resp.status}`, resp.status);
  }
  if (resp.status === 204) return undefined as T;
  return (await resp.json()) as T;
}

function qs(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") search.set(k, String(v));
  }
  const out = search.toString();
  return out ? `?${out}` : "";
}

const seg = encodeURIComponent;

export const api = {
  /* ---------- overview ---------- */
  overview: (force = false): Promise<OverviewData> =>
    cache.load("overview", () => request<OverviewData>("/api/overview"), force),

  version: (): Promise<VersionInfo> => cache.load("version", () => request("/api/version")),

  /* ---------- bots ---------- */
  bots: (force = false): Promise<Bot[]> =>
    cache.load("bots", async () => (await request<{ bots: Bot[] }>("/api/bots")).bots, force),

  saveBot: async (bot: Partial<Bot> & { app_secret?: string }): Promise<{ ok: boolean; bot: Bot }> => {
    const out = await request<{ ok: boolean; bot: Bot }>("/api/bots", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(bot),
    });
    cache.drop("bots");
    cache.drop("overview");
    return out;
  },

  setBotActive: async (id: string, on: boolean): Promise<void> => {
    await request(`/api/bots/${seg(id)}/active${qs({ enabled: on })}`, { method: "POST" });
    cache.drop("bots");
  },

  setBotEnabled: async (id: string, on: boolean): Promise<void> => {
    await request(`/api/bots/${seg(id)}/enabled${qs({ enabled: on })}`, { method: "POST" });
    cache.drop("bots");
  },

  deleteBot: async (id: string): Promise<void> => {
    await request(`/api/bots/${seg(id)}`, { method: "DELETE" });
    cache.drop("bots");
    cache.drop("overview");
  },

  testBot: (
    id: string,
    payload: { app_id?: string; secret_env?: string; app_secret?: string },
  ): Promise<{ ok: boolean; message?: string; error?: string; expires_in?: number }> =>
    request(`/api/bots/${seg(id)}/test`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  /* ---------- groups ---------- */
  groups: (force = false): Promise<{ groups: Group[] }> =>
    cache.load("groups", () => request("/api/groups"), force),

  setNote: async (botId: string, groupId: string, note: string): Promise<void> => {
    await request(`/api/groups/${seg(botId)}/${seg(groupId)}/note${qs({ note })}`, {
      method: "POST",
    });
    cache.drop("groups");
    cache.drop("overview");
    cache.drop(`messages:${botId}:${groupId}`);
  },

  messages: (
    botId: string,
    groupId: string,
    limit = 200,
    force = false,
  ): Promise<{ group: GroupMeta; records: Message[] }> =>
    cache.load(
      `messages:${botId}:${groupId}`,
      () => request(`/api/groups/${seg(botId)}/${seg(groupId)}/messages${qs({ limit })}`),
      force,
    ),

  turn: (botId: string, groupId: string, turnId: string): Promise<Turn> =>
    request(`/api/groups/${seg(botId)}/${seg(groupId)}/turn/${seg(turnId)}`),

  dialogue: (
    botId: string,
    groupId: string,
    limit = 60,
    force = false,
  ): Promise<{ entries: DialogueEntry[] }> =>
    cache.load(
      `dialogue:${botId}:${groupId}`,
      () => request(`/api/dialogue/${seg(botId)}/${seg(groupId)}${qs({ limit })}`),
      force,
    ),

  /* ---------- security ---------- */
  security: (botId: string, groupId: string, force = false): Promise<SecurityInfo> =>
    cache.load(
      `security:${botId}:${groupId}`,
      () => request(`/api/security/${seg(botId)}/${seg(groupId)}`),
      force,
    ),

  block: async (botId: string, groupId: string, senderId: string, hours: number): Promise<void> => {
    await request(
      `/api/security/${seg(botId)}/${seg(groupId)}/block${qs({ sender_id: senderId, hours })}`,
      { method: "POST" },
    );
    cache.drop(`security:${botId}:${groupId}`);
  },

  unblock: async (botId: string, groupId: string, senderId: string): Promise<void> => {
    await request(
      `/api/security/${seg(botId)}/${seg(groupId)}/unblock${qs({ sender_id: senderId })}`,
      { method: "POST" },
    );
    cache.drop(`security:${botId}:${groupId}`);
  },

  /* ---------- analytics ---------- */
  analytics: (botId: string, groupId: string, force = false): Promise<Analytics> =>
    cache.load(
      `analytics:${botId}:${groupId}`,
      () => request(`/api/analytics/${seg(botId)}/${seg(groupId)}`),
      force,
    ),

  /* ---------- memos ---------- */
  memos: (force = false): Promise<{ memos: Memo[]; unread: number }> =>
    cache.load("memos", () => request("/api/memos"), force),

  memoRead: async (botId: string, groupId: string, memoId: string): Promise<void> => {
    await request(`/api/memos/${seg(botId)}/${seg(groupId)}/${seg(memoId)}/read`, {
      method: "POST",
    });
    cache.drop("memos");
  },

  memoApprove: async (
    botId: string,
    groupId: string,
    memoId: string,
    suggested: string,
  ): Promise<void> => {
    await request(`/api/memos/${seg(botId)}/${seg(groupId)}/${seg(memoId)}/approve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ suggested }),
    });
    cache.drop("memos");
    cache.drop(`dialogue:${botId}:${groupId}`);
  },

  memoReject: async (botId: string, groupId: string, memoId: string): Promise<void> => {
    await request(`/api/memos/${seg(botId)}/${seg(groupId)}/${seg(memoId)}/reject`, {
      method: "POST",
    });
    cache.drop("memos");
  },

  /* ---------- prompts & settings ---------- */
  prompt: (name: string, force = false): Promise<PromptInfo> =>
    cache.load(`prompt:${name}`, () => request(`/api/prompts/${seg(name)}`), force),

  savePrompt: async (name: string, text: string): Promise<void> => {
    await request(`/api/prompts/${seg(name)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    cache.drop(`prompt:${name}`);
  },

  resetPrompt: async (name: string): Promise<void> => {
    await request(`/api/prompts/${seg(name)}/reset`, { method: "POST" });
    cache.drop(`prompt:${name}`);
  },

  settings: (force = false): Promise<SettingsInfo> =>
    cache.load("settings", () => request("/api/settings"), force),

  saveSettings: async (values: Record<string, string | number>): Promise<void> => {
    await request("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(values),
    });
    cache.drop("settings");
    cache.drop("overview");
  },

  /* ---------- runtime ---------- */
  health: (force = false): Promise<HealthInfo> =>
    cache.load("health", () => request("/api/health"), force),

  probeMemory: (): Promise<{ ok: boolean; model?: string; dim?: number; error?: string }> =>
    request("/api/memory/probe", { method: "POST" }),

  probe: (): Promise<{ ok: boolean; model?: string; reply?: string; error?: string }> =>
    request("/api/health/probe", { method: "POST" }),

  crashes: (): Promise<Record<string, { crashes: number; starts: number }>> =>
    request("/api/crashes"),

  reloadBots: () => cache.drop("bots"),
  createBot: (bot: Partial<Bot> & { app_secret?: string }) => api.saveBot(bot),
  updateBot: (id: string, patch: Partial<Bot>) => api.saveBot({ ...patch, id }),
  prompts: async (force = false) => ({
    main: (await api.prompt("main", force)).text,
    post: (await api.prompt("post", force)).text,
    edit: (await api.prompt("edit", force)).text,
  }),
  reloadMemos: () => cache.drop("memos"),
  logs: (unit: string, lines = 300, level = "", q = ""): Promise<{ lines: string[]; count: number }> =>
    request(`/api/logs${qs({ unit, lines, level, q })}`),

  /* ---------- streaming turn ---------- */
  async turnStream(
    botId: string,
    groupId: string,
    text: string,
    mode: "chat" | "edit",
    onEvent: (ev: StreamEvent) => void,
    signal?: AbortSignal,
  ): Promise<void> {
    const resp = await fetch(`/api/groups/${seg(botId)}/${seg(groupId)}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, mode }),
      signal: signal ?? null,
    });
    if (!resp.ok || !resp.body) {
      let detail = `HTTP ${resp.status}`;
      try {
        const body = (await resp.json()) as { detail?: string };
        if (body?.detail) detail = body.detail;
      } catch {
        /* ignore */
      }
      throw new ApiError(detail, resp.status);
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
        for (const line of frame.split("\n")) {
          if (!line.startsWith("data:")) continue;
          const payload = line.slice(5).trim();
          if (!payload || payload === "{}") continue;
          try {
            onEvent(JSON.parse(payload) as StreamEvent);
          } catch {
            /* ignore malformed frame */
          }
        }
      }
    }
    // the turn changed server state
    cache.drop(`messages:${botId}:${groupId}`);
    cache.drop(`dialogue:${botId}:${groupId}`);
    cache.drop("overview");
  },
};

export type { Blocked };
