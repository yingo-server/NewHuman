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
};

export const VIEWS: ViewName[] = ["run", "groups", "bots", "providers", "rules", "docs"];

export const cache = new Map<string, { t: number; v: any }>();
export const viewCache = new Map<ViewName, { html: string; t: number }>();

/** Filled by app.ts so actions can request a re-render without importing the router. */
export const appHooks: {
  render: (force?: boolean) => Promise<void>;
} = {
  render: async () => {},
};
