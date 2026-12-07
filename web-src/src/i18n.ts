// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

// Minimal i18n: Chinese is the source text in markup, English is a lookup table.
// Language = saved preference, else browser language (zh* → zh, everything else → en).

import { EN as EN_DICT } from "./locales/en";

export type Lang = "zh" | "en";

const STORE_KEY = "newhuman.lang";
let pref: "auto" | Lang = "auto";

function detect(): Lang {
  const nav = (navigator.languages?.[0] || navigator.language || "en").toLowerCase();
  return nav.startsWith("zh") ? "zh" : "en";
}

export function lang(): Lang {
  return pref === "auto" ? detect() : pref;
}

export function langPref(): "auto" | Lang {
  return pref;
}

export function setLangPref(v: "auto" | Lang): void {
  pref = v;
  try { localStorage.setItem(STORE_KEY, v); } catch { /* private mode */ }
}

try {
  const saved = localStorage.getItem(STORE_KEY);
  if (saved === "zh" || saved === "en" || saved === "auto") pref = saved;
} catch { /* ignore */ }

// Exact-match table: key is the Chinese string as written in the markup.
export const EN: Record<string, string> = EN_DICT;


const ATTRS = ["placeholder", "aria-label", "title"];

/** Translate text nodes and known attributes in place. Skips [data-raw] subtrees. */
export function applyI18n(root: ParentNode): void {
  if (lang() !== "en") return;
  const walker = document.createTreeWalker(root as Node, NodeFilter.SHOW_TEXT);
  const hits: Text[] = [];
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = (n as Text).parentElement;
    if (!el || el.closest("[data-raw]")) continue;
    const key = (n.nodeValue || "").trim();
    if (key && EN[key]) hits.push(n as Text);
  }
  for (const node of hits) {
    const key = (node.nodeValue || "").trim();
    const raw = node.nodeValue || "";
    const lead = raw.slice(0, raw.indexOf(key));
    node.nodeValue = lead + EN[key];
  }
  const all = (root as Element).querySelectorAll?.("*") ?? [];
  all.forEach((el) => {
    if (el.closest("[data-raw]")) return;
    for (const a of ATTRS) {
      const v = el.getAttribute(a);
      if (v && EN[v]) el.setAttribute(a, EN[v]);
    }
  });
}

/** Inline pair for dynamic strings: Chinese when zh, English when en. */
export function tf(zh: string, en: string): string {
  return lang() === "en" ? en : zh;
}
