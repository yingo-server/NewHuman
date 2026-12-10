// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t, type MsgKey } from "../i18n";
import { req } from "../core/api";
import { card, esc } from "../core/dom";

export async function renderProviders(): Promise<string> {
  const data = await req<{ providers: any[] }>("/api/providers");
  const rows = (data.providers || []).length ? data.providers.map(p => `
    <div class="row">
      <div class="row-main">
        <b>${esc(p.name_key ? t(p.name_key as MsgKey) : (p.name || p.id))}</b>
        <div class="row-meta">${esc(p.id)} · ${esc(p.base_url || t("providers.default_base"))} · ${p.has_api_key ? t("providers.key_set") : t("providers.key_unset")}${p.builtin ? " · " + t("providers.builtin") : ""}</div>
      </div>
      <button data-act="pv-test" data-id="${esc(p.id)}">${t("bots.test")}</button>
      <button data-act="pv-models" data-id="${esc(p.id)}">${t("providers.models")}</button>
      <button data-act="pv-edit" data-id="${esc(p.id)}" data-name="${esc(p.name || "")}" data-base="${esc(p.base_url || "")}">${t("common.edit")}</button>
      ${p.builtin ? "" : `<button data-act="pv-del" data-id="${esc(p.id)}" class="danger">${t("common.delete")}</button>`}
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
