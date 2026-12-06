// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

/** Display formatting. All functions return plain strings, never markup. */

export function num(n: number | undefined | null): string {
  return (n ?? 0).toLocaleString("en-US");
}

export function clock(ts: number | undefined): string {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  const p = (x: number) => String(x).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}`;
}

export function dateTime(ts: number | undefined): string {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  const p = (x: number) => String(x).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(
    d.getMinutes(),
  )}`;
}

/** Relative time for lists; falls back to a date once it is old. */
export function ago(ts: number | undefined): string {
  if (!ts) return "—";
  const delta = Math.floor(Date.now() / 1000) - ts;
  if (delta < 60) return "刚刚";
  if (delta < 3600) return `${Math.floor(delta / 60)} 分钟前`;
  if (delta < 86400) return `${Math.floor(delta / 3600)} 小时前`;
  if (delta < 86400 * 7) return `${Math.floor(delta / 86400)} 天前`;
  return dateTime(ts).slice(0, 10);
}

/** Day separator label used in transcripts. */
export function dayLabel(ts: number | undefined): string {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  const now = new Date();
  const same = (a: Date, b: Date) =>
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate();
  if (same(d, now)) return "今天";
  const yesterday = new Date(now.getTime() - 86400000);
  if (same(d, yesterday)) return "昨天";
  return `${d.getMonth() + 1} 月 ${d.getDate()} 日`;
}

/** Human duration: 3d 4h, 2h 15m, 45s. */
export function duration(seconds: number | undefined): string {
  const s = Math.max(0, Math.floor(seconds ?? 0));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${m}m`;
  if (m) return `${m}m ${s % 60}s`;
  return `${s}s`;
}

/** Precise ticking clock for the runtime counter: 1d 02:03:04 */
export function uptimeText(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const d = Math.floor(s / 86400);
  const h = String(Math.floor((s % 86400) / 3600)).padStart(2, "0");
  const m = String(Math.floor((s % 3600) / 60)).padStart(2, "0");
  const sec = String(s % 60).padStart(2, "0");
  return d ? `${d}d ${h}:${m}:${sec}` : `${h}:${m}:${sec}`;
}

export function percent(v: number | undefined): string {
  return `${((v ?? 0) * 100).toFixed(1)}%`;
}

export function ms(v: number | undefined): string {
  const n = Math.round(v ?? 0);
  return n >= 1000 ? `${(n / 1000).toFixed(1)}s` : `${n}ms`;
}

/** Clipboard with a graceful failure path on insecure origins. */
export async function copy(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch {
      return false;
    }
  }
}

export const plain = (v: unknown): string =>
  String(v ?? "").replace(/[*_`#~>]/g, "").trim();
export const pct = percent;
