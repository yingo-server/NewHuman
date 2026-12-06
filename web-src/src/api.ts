// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import type {
  DialogueEntry,
  Group,
  GroupMeta,
  Memo,
  MessageRecord,
  OverviewResponse,
  PromptInfo,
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

function qs(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const api = {
  overview: (): Promise<OverviewResponse> => request("/api/overview"),
  version: (): Promise<VersionInfo> => request("/api/version"),
  settings: (): Promise<SettingsInfo> => request("/api/settings"),

  groups: (): Promise<{ groups: Group[] }> => request("/api/groups"),

  setNote: (groupId: string, note: string): Promise<{ ok: boolean }> =>
    request(`/api/groups/${encodeURIComponent(groupId)}/note${qs({ note })}`, {
      method: "POST",
    }),

  messages: (
    groupId: string,
    limit = 200,
  ): Promise<{ group: GroupMeta; records: MessageRecord[] }> =>
    request(`/api/groups/${encodeURIComponent(groupId)}/messages${qs({ limit })}`),

  turn: (groupId: string, turnId: string): Promise<TurnDetail> =>
    request(
      `/api/groups/${encodeURIComponent(groupId)}/turn/${encodeURIComponent(turnId)}`,
    ),

  dialogue: (groupId: string, limit = 30): Promise<{ entries: DialogueEntry[] }> =>
    request(`/api/dialogue/${encodeURIComponent(groupId)}${qs({ limit })}`),

  memos: (): Promise<{ memos: Memo[]; unread: number }> => request("/api/memos"),

  memoRead: (groupId: string, memoId: string): Promise<{ ok: boolean }> =>
    request(
      `/api/memos/${encodeURIComponent(groupId)}/${encodeURIComponent(memoId)}/read`,
      { method: "POST" },
    ),

  memoApprove: (
    groupId: string,
    memoId: string,
    suggested: string,
  ): Promise<{ ok: boolean }> =>
    request(
      `/api/memos/${encodeURIComponent(groupId)}/${encodeURIComponent(memoId)}/approve`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ suggested }),
      },
    ),

  memoReject: (groupId: string, memoId: string): Promise<{ ok: boolean }> =>
    request(
      `/api/memos/${encodeURIComponent(groupId)}/${encodeURIComponent(memoId)}/reject`,
      { method: "POST" },
    ),

  prompt: (name: string): Promise<PromptInfo> =>
    request(`/api/prompts/${encodeURIComponent(name)}`),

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
    groupId: string,
    text: string,
    mode: "chat" | "edit",
    onEvent: (ev: StreamEvent) => void,
    signal?: AbortSignal,
  ): Promise<void> {
    const resp = await fetch(`/api/groups/${encodeURIComponent(groupId)}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify({ text, mode }),
      signal: signal ?? null,
    });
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
