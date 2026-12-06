// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { DataCache } from "./cache";
import type { Group, StreamEvent } from "./types";

export type View =
  | "docs"
  | "overview"
  | "groups"
  | "edit"
  | "memos"
  | "security"
  | "bots"
  | "stats"
  | "logs"
  | "settings";

export const VIEWS: View[] = [
  "docs",
  "overview",
  "groups",
  "edit",
  "memos",
  "security",
  "bots",
  "stats",
  "logs",
  "settings",
];

export interface Meta {
  title: string;
  subtitle: string;
}

export class AppState {
  view: View = "overview";
  bot = "";
  group = "";
  mode: "chat" | "edit" = "chat";
  prompt = "main";
  streaming = false;
  cache = new DataCache();
  live = false;
  overview: unknown = null;
  groups: Group[] = [];
  memoCount = 0;
  setupCtx: import("./setup").SetupContext | null = null;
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
    return "docs";
  }

  setMemoCount(n: number): void {
    this.memoCount = n;
    const badge = document.getElementById("memoBadge");
    if (!badge) return;
    badge.textContent = String(n);
    badge.dataset.zero = n === 0 ? "1" : "0";
  }
}
