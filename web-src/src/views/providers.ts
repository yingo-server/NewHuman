// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t, type MsgKey } from "../i18n";
import { req } from "../core/api";
import { card, esc } from "../core/dom";

function providerName(p: any): string {
  return esc(p.name_key ? t(p.name_key as MsgKey) : (p.name || p.id));
}

export async function renderProviders(): Promise<string> {
  const data = await req<{ providers: any[] }>("/api/providers");
  const rows = (data.providers || []).length ? data.providers.map(p => `
    <div class="row">
      <div class="row-main" data-act="pv-detail" data-id="${esc(p.id)}" title="${esc(t("common.details"))}">
        <b>${providerName(p)}</b>
        <div class="row-meta">${esc(p.id)} · ${esc(p.base_url || t("providers.default_base"))} · ${p.has_api_key ? t("providers.key_set") : t("providers.key_unset")}${p.builtin ? " · " + t("providers.builtin") : ""}</div>
      </div>
      <button data-act="pv-test" data-id="${esc(p.id)}">${t("bots.test")}</button>
      <button data-act="pv-edit" data-id="${esc(p.id)}" aria-label="${t("common.edit")} ${esc(p.id)}">${t("common.edit")}</button>
    </div>`).join("") : `<div class="notice">${t("providers.no_providers")}</div>`;
  return card(t("providers.title"), `
    <div class="toolbar"><button id="pv-new">${t("providers.add")}</button></div>
    ${rows}
    <div class="toolbar"><button data-act="models-refresh">${t("providers.refresh_all")}</button></div>
    <div class="toolbar"><button data-act="qq-cap">${t("providers.qq_cap")}</button></div>
    <div id="provider-out" class="output"></div>
    <dialog id="provider-dialog" class="dialog">
      <h2>${t("providers.add")}<button class="dialog-close" data-act="provider-dialog-close" aria-label="${t("common.close")}">×</button></h2>
      <div class="dialog-body"><div class="form-grid">
        <label class="field"><span>${t("providers.id")}</span><input id="pv-id" placeholder="deepseek"></label>
        <label class="field"><span>${t("providers.name")}</span><input id="pv-name" placeholder="DeepSeek"></label>
        <label class="field"><span>Base URL</span><input id="pv-base" placeholder="https://api.example.com/v1"></label>
        <label class="field"><span>API Key</span><input id="pv-key" type="password" placeholder="${t("providers.key_ph")}"></label>
      </div>
      <div class="toolbar"><button id="pv-save" class="primary">${t("providers.save")}</button><button data-act="provider-dialog-close">${t("common.cancel")}</button></div></div>
    </dialog>`);
}

/** Provider detail for the drawer. Test / models / edit / delete reuse the
 *  verified data-act handlers; no save logic is duplicated here. */
export function providerDetailHtml(p: any): string {
  const pair = (k: string, v: string) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`;
  const name = providerName(p);
  return `<dl class="kv-list">
    ${pair(t("providers.id"), p.id || "")}
    ${pair(t("providers.name"), name)}
    ${pair("Base URL", p.base_url || t("providers.default_base"))}
    ${pair(t("providers.key_status"), p.has_api_key ? t("providers.key_set") : t("providers.key_unset"))}
    ${pair(t("common.status"), p.builtin ? t("providers.builtin") : t("common.add"))}
  </dl>
  <div class="toolbar">
    <button data-act="pv-edit" data-id="${esc(p.id)}" data-name="${esc(p.name || "")}" data-base="${esc(p.base_url || "")}" class="primary">${t("common.edit")}</button>
    <button data-act="pv-test" data-id="${esc(p.id)}">${t("bots.test")}</button>
    <button data-act="pv-models" data-id="${esc(p.id)}">${t("providers.models")}</button>
    ${p.builtin ? "" : `<button data-act="pv-del" data-id="${esc(p.id)}" class="danger">${t("common.delete")}</button>`}
  </div>
  <div id="drawer-out" class="output" style="margin-top:14px" hidden></div>`;
}
