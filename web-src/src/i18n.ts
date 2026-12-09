// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

// Semantic i18n: components ask for a key such as "nav.overview".
// The source text lives only in locales/zh.ts and locales/en.ts.
// Language = saved preference, else browser language (zh* → zh, everything else → en).

import { EN } from "./locales/en";
import { ZH } from "./locales/zh";

export type Lang = "zh" | "en";
export type MsgKey = keyof typeof ZH;

// Compile-time guarantee that every Chinese key has an English counterpart.
const _sameKeys: Record<MsgKey, string> = EN;
void _sameKeys;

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

/** Look up a semantic key and interpolate {name} placeholders. */
export function t(key: MsgKey, vars?: Record<string, string | number>): string {
  const table = lang() === "en" ? EN : ZH;
  let text = (table as Record<string, string>)[key] ?? (ZH as Record<string, string>)[key] ?? key;
  if (vars) {
    for (const [name, value] of Object.entries(vars)) {
      text = text.replace(new RegExp(`\\{${name}\\}`, "g"), String(value));
    }
  }
  return text;
}

/**
 * Data-driven translation for static markup. Prefer t() at render time;
 * these helpers exist for markup that must stay language-neutral.
 */
export function applyI18n(root: ParentNode): void {
  const all = (root as Element).querySelectorAll?.("*") ?? [];
  all.forEach((el) => {
    const key = el.getAttribute("data-i18n");
    if (key) el.textContent = t(key as MsgKey);
    for (const a of ["data-i18n-placeholder", "data-i18n-title", "data-i18n-aria-label"]) {
      const k = el.getAttribute(a);
      if (!k) continue;
      const attr = a.replace("data-i18n-", "");
      el.setAttribute(attr, t(k as MsgKey));
    }
  });
}
