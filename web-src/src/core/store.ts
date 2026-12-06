// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api, cache } from "./api";
import type { Group, VersionInfo } from "./types";

/** Single source of app state. Views read it, actions mutate it through here. */
class Store {
  bot = "";
  group = "";
  mode: "chat" | "edit" = "chat";
  prompt = "main";
  groups: Group[] = [];
  memoUnread = 0;
  version: VersionInfo | null = null;
  live = false;
  private loading: Promise<void> | null = null;

  get current(): Group | null {
    return this.groups.find((g) => g.group_id === this.group) ?? null;
  }

  get label(): string {
    const g = this.current;
    if (!g) return this.group || "未选择群";
    return g.note || g.group_id;
  }

  /** Groups are needed by several views; load once per session. */
  async ensureGroups(force = false): Promise<void> {
    if (this.groups.length && !force) return;
    if (this.loading) return this.loading;

    this.loading = (async () => {
      try {
        const data = await api.overview(force);
        this.groups = data.groups;
        this.memoUnread = data.memos;
        this.pickDefault();
      } catch {
        /* the view renders its own error */
      } finally {
        this.loading = null;
      }
    })();
    return this.loading;
  }

  /** Restore the group from the URL, else keep the current one, else take the first. */
  pickDefault(): void {
    const fromHash = parseHash();
    const wanted = fromHash.group
      ? this.groups.find(
          (g) => g.group_id === fromHash.group && (!fromHash.bot || g.bot_id === fromHash.bot),
        )
      : undefined;

    const keep = this.groups.find((g) => g.group_id === this.group);
    const target = wanted ?? keep ?? this.groups[0];
    if (target) {
      this.bot = target.bot_id ?? "default";
      this.group = target.group_id;
    }
  }

  select(bot: string, group: string): void {
    this.bot = bot || "default";
    this.group = group;
  }

  async loadVersion(): Promise<void> {
    try {
      this.version = await api.version();
    } catch {
      /* footer falls back to a placeholder */
    }
  }

  dropAll(): void {
    cache.drop();
  }
}

export const store = new Store();

/* ---------- hash routing ---------- */

export interface HashState {
  section: string;
  view: string;
  bot: string;
  group: string;
}

export function parseHash(): HashState {
  const raw = location.hash.replace(/^#\/?/, "");
  const [path = "", query = ""] = raw.split("?");
  const parts = path.split("/").filter(Boolean);
  const params = new URLSearchParams(query);
  return {
    section: parts[0] ?? "",
    view: parts[1] ?? "",
    bot: params.get("bot") ?? "",
    group: params.get("group") ?? "",
  };
}

export function writeHash(
  section: string,
  view = "",
  target?: { bot: string; group_id: string },
): void {
  const params = new URLSearchParams();
  if (target) {
    params.set("bot", target.bot);
    params.set("group", target.group_id);
  }
  const q = params.toString();
  const path = [section, view].filter(Boolean).join("/");
  const next = `#/${path}${q ? `?${q}` : ""}`;
  if (location.hash !== next) history.replaceState(null, "", next);
}
