// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t } from "../i18n";
import { cache } from "./state";
import { demoResponse, isDemo } from "./demo";

export function editPw(): string {
  try { return sessionStorage.getItem("newhuman.pw") ?? ""; } catch { return ""; }
}

export function rememberPw(v: string): void {
  try { sessionStorage.setItem("newhuman.pw", v); } catch { /* ignore */ }
}

export function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const pw = editPw();
  return pw ? { ...extra, "X-Edit-Password": pw } : extra;
}

let pwInflight: Promise<string> | null = null;

export function askPasswordOnce(): Promise<string> {
  if (pwInflight) return pwInflight;
  pwInflight = new Promise<string>((resolve) => {
    const pw = window.prompt(t("error.need_password"));
    if (pw) rememberPw(pw);
    resolve(pw ?? "");
    pwInflight = null;
  });
  return pwInflight;
}

export async function req<T = any>(path: string, init?: RequestInit): Promise<T> {
  if (isDemo()) return demoResponse(path) as T;
  const merged: RequestInit = { cache: "no-store", ...init,
    headers: authHeaders((init?.headers as Record<string, string>) ?? {}) };
  let res = await fetch(path, merged);
  if (res.status === 403) {
    const pw = await askPasswordOnce();
    if (pw) {
      res = await fetch(path, { ...merged, headers: authHeaders((init?.headers as Record<string, string>) ?? {}) });
    }
  }
  const text = await res.text();
  if (!res.ok) {
    let msg = t("error.http", { status: res.status });
    try {
      const body = JSON.parse(text);
      const code = body?.error?.code as string | undefined;
      const codeKey = code === "forbidden" || code === "unauthorized" ? "error.forbidden"
        : code === "too_many_requests" ? "error.too_many"
        : code === "not_found" ? "error.not_found" : null;
      if (codeKey) msg = t(codeKey);
      else {
        const detail = body?.detail ?? body;
        if (typeof detail === "string") msg = detail;
        else if (detail?.errors) msg = Object.values(detail.errors).join("; ");
        else if (detail?.detail) msg = String(detail.detail);
      }
    } catch { /* keep generic */ }
    throw new Error(msg);
  }
  try { return JSON.parse(text) as T; } catch { return text as unknown as T; }
}

export async function cached<T = any>(key: string, fn: () => Promise<T>, ttl = 8000): Promise<T> {
  const hit = cache.get(key);
  if (hit && Date.now() - hit.t < ttl) return hit.v as T;
  const v = await fn();
  cache.set(key, { t: Date.now(), v });
  return v;
}

export const post = <T = any>(path: string, body?: unknown): Promise<T> => {
  if (isDemo()) return Promise.resolve({ ok: true } as T);
  return req<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });
};
