// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t, type MsgKey } from "../i18n";
import { req } from "../core/api";
import { state } from "../core/state";
import { card, esc } from "../core/dom";

function opsHtml(ops: any, health: any, crashes: any): string {
  const crash = crashes
    ? Object.entries(crashes).map(([u, s]: any) => esc(t("settings.crash_line", { unit: u, crashes: s.crashes, starts: s.starts }))).join("<br>")
    : esc(t("common.none"));
  const checks = Object.entries(health.checks ?? {})
    .map(([k, ok]) => esc(t("settings.check_line", { key: k, ok: ok ? t("health.pass") : t("health.fail") })))
    .join("<br>");
  return [
    `<div><span>${t("settings.version")}</span><b>${esc(ops.display)}</b></div>`,
    `<div><span>${t("settings.license")}</span><b>${esc(ops.license)}</b></div>`,
    `<div><span>${t("settings.self_check")}</span><b>${checks}</b></div>`,
    `<div><span>${t("settings.stability")}</span><b>${crash}</b></div>`,
  ].join("");
}

export async function renderSettings(): Promise<string> {
  const [settings, memos, modelData, initialPrompt, ops, health, crashes, profiles, providerList, registry] = await Promise.all([
    req<any>("/api/settings"),
    req<any>("/api/memos").catch(() => ({ memos: [] })),
    req<any>("/api/models?provider=all").catch(() => ({ providers: [] })),
    req<any>("/api/prompts/main").catch(() => ({ text: "" })),
    req<any>("/api/ops").catch(() => ({ display: t("common.unknown"), license: t("common.unknown") })),
    req<any>("/api/health").catch(() => ({ checks: {} })),
    req<any>("/api/crashes").catch(() => null),
    req<any>("/api/profiles").catch(() => ({ active: "default", profiles: [] })),
    req<any>("/api/providers").catch(() => ({ providers: [] })),
    req<any>("/api/model-registry").catch(() => ({ models: [] })),
  ]);
  state.profiles = profiles.profiles ?? [];
  state.activeProfile = profiles.active ?? "default";
  state.loadedPrompt = "main";
  const registryRows: any[] = registry.models ?? [];
  const registryIds: string[] = registryRows.map((m: any) => m.id);
  const modelIds: string[] = [];
  for (const pv of (modelData.providers ?? [])) {
    for (const m of (pv.models ?? [])) {
      if (m.id && !modelIds.includes(m.id)) modelIds.push(m.id);
    }
  }
  const datalist = `<datalist id="model-options">${registryIds.map((m) => `<option value="${esc(m)}"></option>`).join("")}</datalist>`;
  const memoRows = (memos.memos ?? []).map((m: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name" data-raw>${esc(m.reason || m.category || m.memo_id)}</div>
      <div class="row-meta mono" data-raw>${esc(m.group_id)} · ${esc(m.suggested || "")}</div>
    </div>
    <button data-act="memo-approve" data-memo="${esc(m.memo_id || m.id)}" data-bot="${esc(m.bot_id || "default")}" data-group="${esc(m.group_id)}" data-suggested="${esc(m.suggested || "")}">${t("settings.memo_approve")}</button>
    <button data-act="memo-reject" data-memo="${esc(m.memo_id || m.id)}" data-bot="${esc(m.bot_id || "default")}" data-group="${esc(m.group_id)}">${t("settings.memo_reject")}</button>
    <button data-act="memo-read" data-memo="${esc(m.memo_id || m.id)}" data-bot="${esc(m.bot_id || "default")}" data-group="${esc(m.group_id)}">${t("settings.memo_read")}</button>
    </div>`).join("") || `<div class="notice">${t("settings.no_memos")}</div>`;

  const fields: any[] = settings.fields ?? [];
  const byGroup = (g: string) => fields.filter((x) => x.group === g);

  const SOURCE: Record<string, string> = {
    override: t("settings.source_override"),
    env: t("settings.source_env"),
    default: t("settings.source_default"),
  };

  const tabDefs = [
    ["profiles", t("settings.tab_profiles")],
    ["prompts", t("settings.tab_prompts")],
    ["models", t("settings.tab_models")],
    ["registry", t("settings.tab_registry")],
    ["memory", t("settings.tab_memory")],
    ["ops", t("settings.tab_ops")],
  ];
  if (!tabDefs.some(([id]) => id === state.settingsTab)) state.settingsTab = "profiles";

  const MODEL_REF_KEYS = new Set(["main_model", "post_model", "edit_model", "flame_model", "debate_model", "vision_model", "embed_model"]);
  const fieldRow = (x: any): string => {
    const badge = `<span class="src src-${x.source}">${SOURCE[x.source] ?? x.source}</span>`;
    const restart = x.restart ? `<span class="src src-restart">${t("settings.restart_badge")}</span>` : "";
    const unitText = x.unit_key ? t(x.unit_key as MsgKey) : x.unit;
    const unit = unitText ? `<span class="unit">${esc(unitText)}</span>` : "";
    const reset = x.source === "override"
      ? `<button class="link" data-act="field-reset" data-key="${esc(x.key)}">${t("settings.reset_default")}</button>` : "";
    const input = x.type === "bool"
      ? `<input data-key="${esc(x.key)}" data-orig="${x.value ? "true" : "false"}" type="checkbox"${x.value ? " checked" : ""}>`
      : (x.type === "select" || x.type === "enum")
      ? `<select data-key="${esc(x.key)}" data-orig="${esc(String(x.value ?? ""))}">${(x.options ?? x.enum ?? []).map((o: any) => {
          const val = typeof o === "string" ? o : o.value;
          const label = typeof o === "string" ? o : (o.label ?? o.value);
          return `<option value="${esc(val)}"${String(val) === String(x.value) ? " selected" : ""}>${esc(label)}</option>`;
        }).join("")}</select>`
      : `<input data-key="${esc(x.key)}" data-orig="${esc(String(x.value ?? ""))}" value="${esc(x.value ?? "")}" type="${x.secret ? "password" : "text"}"${MODEL_REF_KEYS.has(x.key) ? ' list="model-options" placeholder="模型库 ID"' : ""}>`;
    const label = x.label_key ? t(x.label_key as MsgKey) : (x.label ?? x.key);
    const help = x.help_key ? t(x.help_key as MsgKey) : x.help;
    return `<label class="field"><span>${esc(label)} ${badge} ${restart}</span>
      <div class="with-unit">${input}${unit}</div>
      ${help ? `<small>${esc(help)}</small>` : ""}${reset}</label>`;
  };

  const groupCard = (title: string, g: string, extra = ""): string => {
    const rows = byGroup(g);
    if (!rows.length && !extra) return "";
    return card(title, `<div class="form-grid">${rows.map(fieldRow).join("")}</div>${extra}`);
  };

  const passwordCard = card(t("settings.security"), `
    <div class="kv">
      <div><span>${t("lock.password")}</span><b>${settings.has_password ? t("settings.pw_set") : t("settings.pw_unset")}</b></div>
      <div><span>API Key</span><b>${settings.has_api_key ? t("settings.key_set") : t("settings.key_unset")}</b></div>
    </div>
    <div class="toolbar"><button data-act="password-cli-hint">${t("settings.pw_change")}</button></div>
    ${settings.has_password ? "" : `<div class="notice warn" style="margin-top:10px">${t("settings.no_pw_warning")}</div>`}`);

  const profileCard = card(t("settings.profiles"), `
    <p class="muted">${t("settings.profiles_help")}</p>
    <div class="profile-tree">
      <div class="tree-node root"><span>default</span><small>root</small></div>
      ${state.profiles.map((p: any) => `<div class="tree-node ${p.id === state.activeProfile ? "active" : ""}">
        <span>${esc(p.name || p.id)}</span>
        <button class="link" data-act="profile-use" data-id="${esc(p.id)}">${t("settings.profile_use")}</button>
        ${p.id === "default" ? "" : `<button class="link" data-act="profile-delete" data-id="${esc(p.id)}">${t("settings.profile_delete")}</button>`}
      </div>`).join("")}
    </div>
    <div class="toolbar"><button id="profile-new">${t("settings.profile_new")}</button><button id="profile-save">${t("settings.profile_save")}</button></div>`);

  const promptsCard = card(t("settings.prompts"), `
      <label class="field"><span>${t("settings.choose_prompt")}</span><select id="prompt-name">
        <option value="main">${t("settings.prompt_main")}</option><option value="post">${t("settings.prompt_post")}</option><option value="edit">${t("settings.prompt_edit")}</option>
      </select></label>
      <p class="muted">${t("settings.prompt_help")}</p>
      <label class="field"><span>${t("settings.prompt_content")}</span>
      <textarea id="prompt-text" rows="14">${esc(initialPrompt.text ?? "")}</textarea></label>
      <div class="toolbar"><button id="prompt-load">${t("settings.load_prompt")}</button><button id="prompt-save" class="primary">${t("settings.save_prompt")}</button><button id="prompt-reset" class="danger">${t("settings.reset_prompt")}</button></div>`);

  const modelsPanel = groupCard(t("settings.models_api"), "models",
        `<div class="toolbar"><button id="settings-save" class="primary">${t("settings.save_params")}</button><button data-act="probe-model">${t("settings.test_model")}</button></div><div id="settings-probe" class="output" hidden></div>`)
    + groupCard(t("settings.modes"), "modes",
        `<p class="muted">${t("settings.modes_help")}</p>
        <div class="toolbar"><button id="settings-save-3">${t("settings.save_params")}</button></div>`)
    + groupCard(t("settings.chat_behavior"), "chat",
        `<div class="toolbar"><button id="settings-save-2">${t("settings.save_params")}</button></div>`);

  const memoryPanel = groupCard(t("settings.memory"), "memory", `
        <p class="muted">${t("settings.memory_help")}</p>
        <div class="toolbar"><button data-act="memprobe">${t("settings.test_embedding")}</button><button data-act="memrebuild">${t("settings.rebuild_index")}</button></div>`);

  const opsPanel = passwordCard
    + card(t("settings.ops"), `<div id="ops-body" class="kv">${opsHtml(ops, health, crashes)}</div>
        <div class="toolbar"><button data-act="ops-load">${t("common.refresh")}</button><button data-act="logs-peek">${t("settings.logs")}</button>
          <button data-act="diagnostics">${t("settings.diagnostics")}</button><button data-act="audit">${t("settings.audit")}</button>
          <button data-act="config-export">${t("settings.export")}</button></div>
        <label class="field"><span>${t("settings.import")}</span><input id="config-file" type="file" accept="application/json"><small>${t("settings.import_help")}</small></label>
        <div class="toolbar"><button data-act="config-import">${t("settings.import")}</button></div>
        <div class="toolbar"><button data-act="restart-web" class="danger">${t("settings.restart_web")}</button>
          <button data-act="restart-qq" class="danger">${t("settings.restart_qq")}</button></div>
        <pre id="ops-log" hidden></pre><div id="ops-extra" class="output" hidden></div>`)
    + card(t("settings.pending_memos"), memoRows)
    + card(t("settings.danger"), `<div class="toolbar"><button class="danger" data-act="settings-reset-all">${t("settings.clear_overrides")}</button></div>`);

  const providerOpts = (providerList.providers ?? []).map((p: any) =>
    `<option value="${esc(p.id)}">${esc(p.name || p.id)}</option>`).join("")
    || `<option value="default">default</option>`;
  const registryList = registryRows.length ? registryRows.map((m: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name mono" data-raw>${esc(m.id)}</div>
      <div class="row-meta" data-raw>${esc(m.model)} · ${esc(m.provider)}${m.label ? " · " + esc(m.label) : ""}</div>
    </div><button class="danger" data-act="mr-del" data-id="${esc(m.id)}">${t("common.delete")}</button></div>`).join("")
    : `<div class="notice">${t("settings.model_registry_empty")}</div>`;
  const modelRegistryPanel = card(t("settings.model_registry"), `
      <p class="muted">${t("settings.model_registry_help")}</p>
      <div class="form-grid">
        <label class="field"><span>${t("settings.model_provider")}</span><select id="mr-provider">${providerOpts}</select></label>
        <label class="field"><span>${t("settings.model_name")}</span><input id="mr-model" placeholder="gpt-4o-mini"></label>
        <label class="field"><span>${t("settings.model_id")}</span><input id="mr-id" placeholder="${esc(t("settings.model_id_ph"))}"></label>
        <label class="field"><span>${t("settings.model_label")}</span><input id="mr-label" placeholder="${esc(t("settings.model_label_ph"))}"></label>
      </div>
      <div class="toolbar"><button id="mr-add" class="primary">${t("settings.model_add")}</button></div>
      ${registryList}`);

  const panels: Record<string, string> = {
    profiles: profileCard,
    prompts: promptsCard,
    models: modelsPanel,
    registry: modelRegistryPanel,
    memory: memoryPanel,
    ops: opsPanel,
  };
  const tabBar = `<nav class="subtabs settings-nav" aria-label="${esc(t("settings.title"))}">${tabDefs.map(([id, label]) =>
    `<button data-stab="${id}" class="${state.settingsTab === id ? "on" : ""}">${esc(label)}</button>`).join("")}</nav>`;
  const panelHtml = `<div class="settings-panels">${tabDefs.map(([id]) =>
    `<section class="settings-panel" data-spanel="${id}"${state.settingsTab === id ? "" : " hidden"}>${panels[id ?? "profiles"]}</section>`).join("")}</div>`;
  return card(t("settings.title"), `<div class="settings-layout">${tabBar}${panelHtml}</div>`) + datalist;

}
