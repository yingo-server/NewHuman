// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

export type Json = Record<string, any>;
export type ViewName = "run" | "groups" | "bots" | "providers" | "rules" | "docs";
export type SubPane = "transcript" | "persona" | "security" | "stats";
export type Mode = "chat" | "edit";

export interface AppState {
  view: ViewName;
  bot: string;
  group: string;
  mode: Mode;
  order: "asc" | "desc";
  subpane: SubPane;
  loadedPrompt: string | null;
  ov: any;
  sending: boolean;
  liveBusy: boolean;
  lastView: ViewName | null;
  editingBot: any;
  settingsTab: string;
  editingProvider: any;
  profiles: any[];
  activeProfile: string;
  msgQuery: string;
  msgOffset: number;
  msgLimit: number;
}

export const state: AppState = {
  view: "run",
  bot: "default",
  group: "",
  mode: "chat",
  order: "asc",
  subpane: "transcript",
  loadedPrompt: null,
  ov: null,
  sending: false,
  liveBusy: false,
  lastView: null,
  editingBot: null,
  settingsTab: (() => {
    try { return localStorage.getItem("newhuman.settingsTab") || "profiles"; }
    catch { return "profiles"; }
  })(),
  editingProvider: null,
  profiles: [],
  activeProfile: "default",
  msgQuery: "",
  msgOffset: 0,
  msgLimit: 50,
};

export const VIEWS: ViewName[] = ["run", "groups", "bots", "providers", "rules", "docs"];

export const cache = new Map<string, { t: number; v: any }>();
export const viewCache = new Map<ViewName, { html: string; t: number }>();

/** Reflect the current chats selection in the URL hash so a session can be
 *  bookmarked / refreshed / shared. Other views keep their plain #/view form. */
export function syncHash(): void {
  try {
    if (state.view === "groups" && state.group) {
      const b = encodeURIComponent(state.bot);
      const g = encodeURIComponent(state.group);
      history.replaceState(null, "", `#/groups/${b}/${g}/${state.subpane}`);
    } else {
      const m = /^#\/([a-z]+)/.exec(location.hash);
      const base = m ? m[1] : state.view;
      history.replaceState(null, "", `#/${base}`);
    }
  } catch { /* history not available */ }
}

/** Filled by app.ts so actions can request a re-render without importing the router. */
export const appHooks: {
  render: (force?: boolean) => Promise<void>;
} = {
  render: async () => {},
};
