// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t } from "../i18n";
import { esc, kv, num } from "../core/dom";

function capTags(c: any): string {
  if (!c) return "";
  return [
    c.chat ? "chat" : "", c.vision ? "vision" : "",
    c.embedding ? "embed" : "", c.reasoning ? "reasoning" : "",
  ].filter(Boolean).map((x) => `<span class="cap">${esc(x)}</span>`).join(" ");
}

export function modelListHtml(models: any[]): string {
  return (models ?? []).map((m: any) =>
    `<div class="row"><div class="row-main"><div class="row-name mono" data-raw>${esc(m.id)}</div>
      <div class="row-meta">${capTags(m.capabilities) || "—"}</div></div></div>`).join("")
    || `<div class="notice">${t("providers.no_models")}</div>`;
}

export function refreshModelsHtml(data: any): string {
  const providers = data?.providers ?? {};
  const rows = Object.entries(providers).map(([pid, v]: [string, any]) => {
    if (v?.error) return `<div class="row"><div class="row-main"><b>${esc(pid)}</b><div class="row-meta bad">${esc(v.error)}</div></div></div>`;
    return `<div class="row"><div class="row-main"><b>${esc(pid)}</b>
      <div class="row-meta">${t("providers.model_count", { n: num(v?.model_count ?? 0) })}</div>
      <div class="row-meta mono" data-raw>${esc((v?.models ?? []).slice(0, 12).join(" · "))}${(v?.models ?? []).length > 12 ? " …" : ""}</div>
    </div></div>`;
  }).join("");
  return rows || `<div class="notice">${t("providers.no_returned")}</div>`;
}

export function diagnosticsHtml(r: any): string {
  const checks = Object.entries(r.checks ?? {}).map(([k, v]) =>
    `<div class="kv-row"><span class="${v ? "ok" : "bad"}">${v ? "✓" : "✗"}</span>${esc(k)}</div>`).join("");
  const models = Object.entries(r.models ?? {}).map(([k, v]) => [k, String(v ?? "—")] as [string, string]);
  return `<div class="kv">${checks}</div>${kv(models)}`;
}
