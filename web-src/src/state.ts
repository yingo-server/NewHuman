// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import type { StreamEvent } from "./types";

export type View =
  | "overview"
  | "groups"
  | "edit"
  | "memos"
  | "security"
  | "bots"
  | "settings";

export const VIEWS: View[] = [
  "overview",
  "groups",
  "edit",
  "memos",
  "security",
  "bots",
  "settings",
];

export interface Meta {
  title: string;
  subtitle: string;
}

export interface Group {
  group_id: string;
  note: string;
  protocol: string;
  connected_at: number;
  last_active_at: number;
  in_count: number;
  out_count: number;
}

interface CacheEntry {
  at: number;
  html: string;
}

/** Short-lived per-view cache. Avoids refetching on every tab switch. */
export class ViewCache {
  private readonly store = new Map<string, CacheEntry>();

  constructor(private readonly ttlMs = 8000) {}

  get(key: string): string | null {
    const hit = this.store.get(key);
    if (!hit) return null;
    if (Date.now() - hit.at > this.ttlMs) {
      this.store.delete(key);
      return null;
    }
    return hit.html;
  }

  set(key: string, html: string): void {
    this.store.set(key, { at: Date.now(), html });
  }

  drop(prefix = ""): void {
    if (!prefix) {
      this.store.clear();
      return;
    }
    for (const key of [...this.store.keys()]) {
      if (key.startsWith(prefix)) this.store.delete(key);
    }
  }
}

export class AppState {
  view: View = "overview";
  bot = "";
  group = "";
  mode: "chat" | "edit" = "chat";
  prompt = "main";
  streaming = false;
  cache = new ViewCache();
  live: EventSource | null = null;
  overview: unknown = null;
  groups: Group[] = [];
  memoCount = 0;
  version: { display: string; license: string } | null = null;
  onStream: ((ev: StreamEvent) => void) | null = null;

  private readonly storageKey = "nh.view";

  remember(): void {
    try {
      sessionStorage.setItem(this.storageKey, this.view);
    } catch {
      /* storage unavailable */
    }
  }

  restore(): View {
    try {
      const saved = sessionStorage.getItem(this.storageKey);
      if (saved && VIEWS.includes(saved as View)) {
        return saved as View;
      }
    } catch {
      /* ignore */
    }
    return "overview";
  }

  setMemoCount(n: number): void {
    this.memoCount = n;
    const badge = document.getElementById("memoBadge");
    if (!badge) return;
    badge.textContent = String(n);
    badge.dataset.zero = n === 0 ? "1" : "0";
  }
}
