// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t } from "../i18n";
import { req } from "../core/api";
import { state } from "../core/state";
import { card, esc } from "../core/dom";

export async function renderBots(): Promise<string> {
  const data = await req<any>("/api/bots");
  const rows = (data.bots ?? []).map((b: any) =>
    `<div class="row"><div class="row-main" data-act="bot-detail" data-id="${esc(b.id)}" title="${esc(t("common.details"))}">
      <div class="row-name"><span data-raw>${esc(b.name || b.id)}</span> ${b.enabled ? "" : `<span class="bad">${t("bots.disabled")}</span>`}</div>
      <div class="row-meta mono" data-raw>${esc(b.protocol)} · ${esc(b.app_id || "no app_id")} · ${b.active_message ? t("bots.active_on") : t("bots.passive_only")}</div>
    </div>
    <button data-act="bot-test" data-id="${esc(b.id)}" aria-label="${t("bots.test")} ${esc(b.name || b.id)}">${t("bots.test")}</button>
    <button data-act="bot-edit" aria-label="${t("common.edit")} ${esc(b.name || b.id)}">${t("common.edit")}</button>
    <button class="danger" data-act="bot-delete" data-id="${esc(b.id)}" aria-label="${t("common.delete")} ${esc(b.name || b.id)}">${t("common.delete")}</button>
    </div>`).join("") || `<div class="notice">${t("bots.no_bots")}</div>`;

  return card(t("bots.connected"), `
    <div class="toolbar"><button data-act="bot-new" class="primary">${t("bots.add")}</button></div>
    ${rows}
    <div id="bot-out" class="notice" hidden style="margin-top:10px"></div>`);
}

/** Full detail rendered in the right-side drawer. Actions reuse the verified
 *  data-act handlers (edit opens the same form dialog, delete/test/toggle work). */
export function botDetailHtml(b: any): string {
  const pair = (k: string, v: string) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`;
  return `<dl class="kv-list">
    ${pair(t("bots.id"), b.id || "")}
    ${pair(t("bots.name"), b.name || "")}
    ${pair(t("bots.protocol"), b.protocol || "")}
    ${pair(t("bots.app_id"), b.app_id || "")}
    ${pair(t("bots.active_on").replace(/\s.*$/, ""), b.active_message ? t("common.on") : t("common.off"))}
    ${pair(t("bots.all_group"), b.all_group_messages ? t("common.on") : t("common.off"))}
    ${pair(t("bots.group_admin"), b.group_admin ? t("common.on") : t("common.off"))}
    ${pair(t("common.status"), b.enabled ? t("common.on") : t("bots.disabled"))}
  </dl>
  <div class="toolbar">
    <button data-act="bot-edit" data-id="${esc(b.id)}" data-name="${esc(b.name || "")}" data-appid="${esc(b.app_id || "")}" data-protocol="${esc(b.protocol || "")}" data-all="${b.all_group_messages ? "1" : "0"}" data-admin="${b.group_admin ? "1" : "0"}" class="primary">${t("common.edit")}</button>
    <button data-act="bot-test" data-id="${esc(b.id)}">${t("bots.test")}</button>
    <button data-act="bot-active" data-id="${esc(b.id)}" data-value="${b.active_message ? "0" : "1"}">${b.active_message ? t("bots.disable_active") : t("bots.enable_active")}</button>
    <button data-act="bot-enabled" data-id="${esc(b.id)}" data-value="${b.enabled ? "0" : "1"}">${b.enabled ? t("bots.disable") : t("bots.enable")}</button>
    <button data-act="bot-delete" data-id="${esc(b.id)}" class="danger">${t("common.delete")}</button>
  </div>
  <div id="drawer-out" class="output" style="margin-top:14px" hidden></div>`;
}

export function botFormHtml(): string {
  const e = state.editingBot ?? {};
  const ro = state.editingBot ? " readonly" : "";
  return `<div class="form-grid">
      <label class="field"><span>${t("bots.id")}</span><input id="nb-id" value="${esc(e.id ?? "")}" placeholder="bot_1"${ro}><small>${t("bots.id_hint")}</small></label>
      <label class="field"><span>${t("bots.name")}</span><input id="nb-name" value="${esc(e.name ?? "")}" placeholder="${t("bots.name_ph")}"></label>
      <label class="field"><span>${t("bots.protocol")}</span><select id="nb-protocol">
        <option value="qq_official"${(e.protocol ?? "qq_official") === "qq_official" ? " selected" : ""}>${t("bots.qq_official")}</option>
        <option value="onebot_v11"${e.protocol === "onebot_v11" ? " selected" : ""}>OneBot v11</option>
      </select></label>
      <label class="field"><span>${t("bots.app_id")}</span><input id="nb-appid" value="${esc(e.app_id ?? "")}"><small>${t("bots.appid_hint")}</small></label>
      <label class="field"><span>${t("bots.app_secret")}</span><input id="nb-secret" type="password" placeholder="${state.editingBot ? t("bots.secret_keep") : ""}"><small>${t("bots.secret_hint")}</small></label>
      <label class="field check"><input id="nb-all" type="checkbox"${e.all_group_messages ? " checked" : ""}><span>${t("bots.all_group")}</span><small>${t("bots.all_group_hint")}</small></label>
      <label class="field check"><input id="nb-admin" type="checkbox"${e.group_admin ? " checked" : ""}><span>${t("bots.group_admin")}</span><small>${t("bots.group_admin_hint")}</small></label>
    </div>
    <div class="toolbar"><button id="bot-add" class="primary">${state.editingBot ? t("bots.save_changes") : t("common.add")}</button><button data-act="bot-cancel">${t("common.cancel")}</button></div>`;
}
