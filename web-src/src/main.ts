// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

// Minimal WebUI. One file, no framework.
// Every panel reads a real endpoint and renders it as readable rows, never raw JSON.

import { applyI18n, lang, langPref, setLangPref, t, type MsgKey } from "./i18n";

type Json = Record<string, any>;
type ViewName = "run" | "groups" | "bots" | "providers" | "rules" | "docs";

const VIEWS: ViewName[] = ["run", "groups", "bots", "providers", "rules", "docs"];

let view: ViewName = "run";
let bot = "default";
let group = "";
let mode: "chat" | "edit" = "chat";
let order: "asc" | "desc" = "asc";
let loadedPrompt: string | null = null;
let ov: any = null;
let subpane: "transcript" | "persona" | "security" | "stats" = "transcript";
let sending = false;
let liveBusy = false;
let lastView: ViewName | null = null;
const cache = new Map<string, { t: number; v: any }>();

// ---------- helpers ----------

const $ = <T extends HTMLElement = HTMLElement>(id: string): T => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`missing #${id}`);
  return el as T;
};

const esc = (v: unknown): string =>
  String(v ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[c] ?? c));

const num = (n: unknown): string => Number(n ?? 0).toLocaleString(lang() === "en" ? "en-US" : "zh-CN");
const sec = (s: unknown): string => {
  const v = Math.floor(Number(s ?? 0));
  if (v < 60) return t("time.seconds", { n: v });
  if (v < 3600) return t("time.minutes", { m: Math.floor(v / 60), s: v % 60 });
  if (v < 86400) return t("time.hours", { h: Math.floor(v / 3600), m: Math.floor((v % 3600) / 60) });
  return t("time.days", { d: Math.floor(v / 86400), h: Math.floor((v % 86400) / 3600) });
};
const clock = (ts: number): string => ts ? new Date(ts * 1000).toLocaleString(lang() === "en" ? "en-GB" : "zh-CN", { hour12: false }) : "—";

function editPw(): string {
  try { return sessionStorage.getItem("newhuman.pw") ?? ""; } catch { return ""; }
}
function rememberPw(v: string): void {
  try { sessionStorage.setItem("newhuman.pw", v); } catch { /* ignore */ }
}
function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const pw = editPw();
  return pw ? { ...extra, "X-Edit-Password": pw } : extra;
}

let pwInflight: Promise<string> | null = null;
function askPasswordOnce(): Promise<string> {
  if (pwInflight) return pwInflight;
  pwInflight = new Promise<string>((resolve) => {
    const pw = window.prompt(t("error.need_password"));
    if (pw) rememberPw(pw);
    resolve(pw ?? "");
    pwInflight = null;
  });
  return pwInflight;
}

async function req<T = Json>(path: string, init?: RequestInit): Promise<T> {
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
        else if (detail?.errors) msg = Object.values(detail.errors).join("；");
        else if (detail?.detail) msg = String(detail.detail);
      }
    } catch { /* keep generic message */ }
    throw new Error(msg);
  }
  try { return JSON.parse(text) as T; } catch { return text as unknown as T; }
}
async function cached<T = Json>(key: string, fn: () => Promise<T>, ttl = 8000): Promise<T> {
  const hit = cache.get(key);
  if (hit && Date.now() - hit.t < ttl) return hit.v as T;
  const v = await fn();
  cache.set(key, { t: Date.now(), v });
  return v;
}
const post = <T = Json>(path: string, body?: unknown): Promise<T> =>
  req<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body ?? {}) });

function toast(msg: string, bad = false): void {
  const box = $("toast");
  const el = document.createElement("div");
  el.className = bad ? "toast bad" : "toast";
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => el.remove(), 3000);
}

const card = (title: string, body: string): string =>
  `<section class="card"><h2>${esc(title)}</h2>${body}</section>`;

function promptLabel(name: string): string {
  if (name === "main") return t("settings.prompt_main");
  if (name === "post") return t("settings.prompt_post");
  if (name === "edit") return t("settings.prompt_edit");
  return name;
}

const kv = (rows: Array<[string, string]>): string =>
  `<div class="kv">${rows.map(([k, v]) =>
    `<div><span>${esc(k)}</span><b>${v}</b></div>`).join("")}</div>`;

function nearBottom(): boolean {
  const se = document.scrollingElement || document.documentElement;
  return se.scrollHeight - se.scrollTop - se.clientHeight < 180;
}

function scrollBottom(): void {
  const se = document.scrollingElement || document.documentElement;
  se.scrollTop = se.scrollHeight;
}

function capTags(c: any): string {
  if (!c) return "";
  return [
    c.chat ? "chat" : "", c.vision ? "vision" : "",
    c.embedding ? "embed" : "", c.reasoning ? "reasoning" : "",
  ].filter(Boolean).map((x) => `<span class="cap">${esc(x)}</span>`).join(" ");
}

function modelListHtml(models: any[]): string {
  return (models ?? []).map((m: any) =>
    `<div class="row"><div class="row-main"><div class="row-name mono" data-raw>${esc(m.id)}</div>
      <div class="row-meta">${capTags(m.capabilities) || "—"}</div></div></div>`).join("")
    || `<div class="notice">${t("providers.no_models")}</div>`;
}

function refreshModelsHtml(data: any): string {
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

function diagnosticsHtml(r: any): string {
  const checks = Object.entries(r.checks ?? {}).map(([k, v]) =>
    `<div class="kv-row"><span class="${v ? "ok" : "bad"}">${v ? "✓" : "✗"}</span>${esc(k)}</div>`).join("");
  const models = Object.entries(r.models ?? {}).map(([k, v]) => [k, String(v ?? "—")] as [string, string]);
  return `<div class="kv">${checks}</div>${kv(models)}`;
}

// ---------- 运行 ----------

function renderRun(data: any): string {
  const st = data.stats ?? {};
  const us = st.usage ?? {};
  const rt = data.runtime ?? {};
  const healthy = st.health ?? {};

  const healthRows = Object.keys(healthy).length
    ? Object.entries(healthy).map(([k, v]) =>
        `<div class="kv-row"><span class="${v ? "ok" : "bad"}">${v ? "✓" : "✗"}</span>${esc(k)}</div>`).join("")
    : `<div class="notice">${t("run.health_none")}</div>`;

  return card(t("run.title"), `
    <div class="stats">
      <div class="stat">${t("run.input_tokens")}<b data-ov="input_tokens">${num(us.input_tokens)}</b></div>
      <div class="stat">${t("run.output_tokens")}<b data-ov="output_tokens">${num(us.output_tokens)}</b></div>
      <div class="stat">${t("run.in_count")}<b data-ov="in_count">${num(st.in_count)}</b></div>
      <div class="stat">${t("run.out_count")}<b data-ov="out_count">${num(st.out_count)}</b></div>
    </div>
    ${kv([
      [t("run.uptime"), `<span data-rt="uptime">${sec(rt.uptime_seconds)}</span>`],
      [t("run.first_start"), clock(rt.first_run_at)],
      [t("run.since_first"), `<span data-rt="age">${sec(rt.age_seconds)}</span>`],
      [t("run.starts"), `<span data-ov="starts">${num(rt.starts)}</span>`],
      [t("run.groups"), `<span data-ov="groups">${num((data.groups ?? []).length)}</span>`],
      [t("run.bots"), `<span data-ov="bots">${num(data.bots)}</span>`],
      [t("run.memos"), `<span data-ov="memos">${num(data.memos)}</span>`],
    ])}
    <div class="toolbar">
      <button data-act="refresh">${t("common.refresh")}</button>
      <button data-act="probe">${t("run.probe")}</button>
      <button data-act="health">${t("run.health")}</button>
    </div>
    <div id="run-health">${healthRows}</div>
    <pre id="run-probe" hidden></pre>
  `);
}
// ---------- 群聊 ----------

function picker(bots: any[] = [], groups: any[] = []): string {
  if (!bots.length) return `<div class="notice warn">${t("chats.no_bots")}</div>`;
  const mine = groups.filter((g: any) => (g.bot_id || "default") === bot);
  if (!mine.length) return `<div class="notice warn">${t("chats.no_sessions")}</div>`;
  return `<div class="toolbar" style="margin:0;gap:8px">
    <label class="field" style="margin:0;flex:0 0 150px"><span>${t("chats.bot")}</span>
      <select id="bot-select">${bots.map((b: any) => `<option value="${esc(b.id)}"${b.id === bot ? " selected" : ""}>${esc(b.name || b.id)}</option>`).join("")}</select></label>
    <div class="field" style="margin:0;flex:1 1 auto"><span class="label-line">${t("chats.session")}
      <button class="link picker-rename" data-act="group-note">${t("chats.rename")}</button></span>
      <select id="group-select" style="width:100%">${mine.map((g: any) => {
        const v = g.session_id || g.group_id;
        const kind = g.kind === "private" ? t("chats.private") : t("chats.group");
        const label = (g.note ? `${g.note} · ` : "") + kind + " " + String(g.group_id).slice(-6);
        return `<option value="${esc(v)}"${v === group ? " selected" : ""} data-raw>${esc(label)}</option>`;
      }).join("")}</select></div>
  </div>`;
}

function bubble(m: any): string {
  const out = m.dir === "out";
  if (!out) {
    const who = m.sender_name || m.sender_id || t("chats.member");
    const last4 = m.sender_id ? String(m.sender_id).slice(-4) : "";
    const tail = last4 && who !== last4 ? last4 : "";
    return `<div class="msg in">
      <div class="msg-head"><b>${esc(who)}</b><span class="mono">${esc(tail)}</span><span>${clock(m.ts)}</span></div>
      <div class="msg-text${String(m.raw_text || "").length > 160 ? " clamp" : ""}" data-raw>${esc(m.raw_text)}</div>
      ${String(m.raw_text || "").length > 160 ? `<button class="link msg-more" data-act="msg-more">${t("chats.more")}</button>` : ""}
    </div>`;
  }
  if (m.status === "refused") {
    return `<div class="msg out refused">
      <div class="msg-head"><b>${t("chats.blocked")}</b><span>${clock(m.ts)}</span></div>
      <div class="msg-text" data-raw>${esc(m.reason || t("chats.blocked"))}</div>
      <details><summary>${t("chats.raw")}</summary><pre>${esc(m.raw_text || "")}</pre></details>
    </div>`;
  }
  return `<div class="msg out">
    <div class="msg-head"><b>${t("chats.bot")}</b><span>${clock(m.ts)}</span></div>
    <div class="msg-text${String(m.post_text || m.raw_text || "").length > 160 ? " clamp" : ""}" data-raw>${esc(m.post_text || m.raw_text)}</div>
    ${String(m.post_text || m.raw_text || "").length > 160 ? `<button class="link msg-more" data-act="msg-more">${t("chats.more")}</button>` : ""}
    <details><summary>${t("chats.raw_and_post")}</summary>
      <div class="muted">${t("chats.raw")}</div><pre>${esc(m.raw_text || "")}</pre>
      <div class="muted">${t("chats.post_result")}</div><pre>${esc(m.post_text || "")}</pre>
    </details>
    ${m.turn_id ? `<div class="toolbar" style="margin-top:6px"><button data-act="turn-detail" data-turn="${esc(m.turn_id)}">${t("chats.view_turn")}</button></div>` : ""}
  </div>`;
}

function threadHtml(records: any[]): string {
  const recs = [...(records ?? [])];
  if (order === "desc") recs.reverse();
  return recs.map(bubble).join("") || `<div class="notice">${t("chats.no_messages")}</div>`;
}
async function renderGroups(): Promise<string> {
  const [allGroups, botList] = await Promise.all([
    req<any>("/api/groups").catch(() => ({ groups: [] })),
    req<any>("/api/bots").catch(() => ({ bots: [] })),
  ]);
  const gs = allGroups.groups ?? [];
  const bs = botList.bots ?? [];
  if (!bs.length) return card(t("chats.title"), `${picker(bs, gs)}`);
  if (!bs.some((b: any) => b.id === bot)) bot = bs[0].id;
  const mine = gs.filter((g: any) => (g.bot_id || "default") === bot);
  if (!mine.some((g: any) => (g.session_id || g.group_id) === group)) {
    group = mine[0] ? (mine[0].session_id || mine[0].group_id) : "";
  }
  if (!group) return card(t("chats.title"), `${picker(bs, gs)}`);
  const B = encodeURIComponent(bot), G = encodeURIComponent(group);
  const [msgs, dlg, sc, an] = await Promise.all([
    req<any>(`/api/groups/${B}/${G}/messages?limit=200`).catch(() => ({ records: [] })),
    req<any>(`/api/dialogue/${B}/${G}?limit=100`).catch(() => ({ entries: [] })),
    req<any>(`/api/security/${B}/${G}`).catch(() => ({ filtered: [], events: [] })),
    req<any>(`/api/analytics/${B}/${G}`).catch(() => ({})),
  ]);

  const transcript = threadHtml(msgs.records ?? []);

  const persona = (dlg.entries ?? []).map((e: any) =>
    `<div class="msg ${e.role === "operator" ? "in" : "out"}">
      <div class="msg-head"><b>${e.role === "operator" ? t("chats.member") : t("chats.bot")}</b><span>${clock(e.ts)}</span></div>
      <div class="msg-text" data-raw>${esc(e.text)}</div>
    </div>`).join("") || `<div class="notice">${t("chats.no_persona")}</div>`;

  const blocked = (sc.filtered ?? []).map((f: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name mono" data-raw>${esc(f.sender_id)}</div>
      <div class="row-meta">${esc(f.level)} · ${f.until ? clock(f.until) : t("common.permanent")}</div>
    </div><button data-act="unblock" data-user="${esc(f.sender_id)}">${t("chats.unblock")}</button></div>`).join("")
    || `<div class="notice">${t("chats.no_blocked")}</div>`;
  const events = (sc.events ?? []).slice(-20).reverse().map((e: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name">${esc(e.kind)}</div>
      <div class="row-meta mono">${esc(e.sender_id || "")} ${esc(e.action || "")} ${esc(e.note || "")}</div>
    </div></div>`).join("") || `<div class="notice">${t("chats.no_events")}</div>`;

  const per = an || {};
  const statsHtml = kv([
    [t("chats.turns"), num(per.turns)],
    [t("chats.pass"), num(per.outcome?.pass)],
    [t("chats.replace"), num(per.outcome?.replace)],
    [t("chats.refuse"), num(per.outcome?.refuse)],
    [t("chats.pass_rate"), per.pass_rate != null ? `${(per.pass_rate * 100).toFixed(1)}%` : t("common.none")],
    [t("chats.refuse_rate"), per.refuse_rate != null ? `${(per.refuse_rate * 100).toFixed(1)}%` : t("common.none")],
    [t("chats.avg_latency"), per.latency_ms?.avg ? `${per.latency_ms.avg} ms` : t("common.none")],
    [t("chats.p95_latency"), per.latency_ms?.p95 ? `${per.latency_ms.p95} ms` : t("common.none")],
  ]) + (per.by_model && Object.keys(per.by_model).length
    ? `<div class="muted" style="margin-top:10px">${t("chats.by_model")}</div>` + kv(Object.entries(per.by_model).map(([k, v]) => [k, num(v)]))
    : "");

  return card(t("chats.title"), `${picker(bs, gs)}
    <div class="seg" style="margin-top:12px">
      <button data-sub="transcript" class="${subpane === "transcript" ? "on" : ""}">${t("chats.tab_transcript")}</button>
      <button data-sub="persona" class="${subpane === "persona" ? "on" : ""}">${t("chats.tab_persona")}</button>
      <button data-sub="security" class="${subpane === "security" ? "on" : ""}">${t("chats.tab_security")}</button>
      <button data-sub="stats" class="${subpane === "stats" ? "on" : ""}">${t("chats.tab_stats")}</button>
    </div>
    <div data-pane="transcript"${subpane === "transcript" ? "" : " hidden"}>
      <div class="toolbar">
        <button class="small" data-act="jump-latest">${t("chats.jump_latest")}</button>
        <button class="small" data-act="toggle-order">${order === "asc" ? t("chats.newest_first") : t("chats.oldest_first")}</button>
      </div>
      <div id="thread" data-live="thread">${transcript}</div>
    </div>
    <div data-pane="persona"${subpane === "persona" ? "" : " hidden"}>
      <div class="composer">
        <div class="seg" style="margin-bottom:10px">
          <button data-mode="edit" class="${mode === "edit" ? "on" : ""}">${t("chats.edit_persona")}</button>
          <button data-mode="chat" class="${mode === "chat" ? "on" : ""}">${t("chats.test_reply")}</button>
        </div>
        <label class="field"><span>${mode === "edit" ? t("chats.persona_desc") : t("chats.simulate")}</span>
          <textarea id="turn-text" rows="3" placeholder="${mode === "edit" ? t("chats.persona_ph") : t("chats.simulate_ph")}"></textarea></label>
        <div class="toolbar"><button id="turn-send" class="primary">${mode === "edit" ? t("chats.save_persona") : t("chats.send_test")}</button><span class="muted" id="turn-hint">${mode === "edit" ? t("chats.persona_hint") : t("chats.test_hint")}</span></div>
        <pre id="turn-out" class="turn-out"></pre>
      </div>
      <div class="persona-history">${persona}</div>
    </div>
    <div data-pane="security"${subpane === "security" ? "" : " hidden"}>
      <h3>${t("chats.manual_block")}</h3>
      <label class="field"><span>${t("chats.member_id")}</span><input id="block-id" placeholder="sender_id"></label>
      <label class="field"><span>${t("chats.duration")}</span><select id="block-level">
        <option value="1">${t("chats.hour1")}</option><option value="6">${t("chats.hour6")}</option>
        <option value="24">${t("chats.hour24")}</option><option value="0">${t("common.permanent")}</option></select></label>
      <div class="toolbar"><button data-act="block" class="danger">${t("chats.block")}</button></div>
      <h3>${t("chats.blocked_accounts")}</h3>${blocked}<h3 style="margin-top:14px">${t("chats.recent_events")}</h3>${events}</div>
    <div data-pane="stats"${subpane === "stats" ? "" : " hidden"}>${statsHtml}</div>`);
}
// ---------- 机器人 ----------

function openDialog(title: string, body: string): void {
  const dlg = document.createElement("dialog");
  dlg.className = "dialog";
  dlg.innerHTML = `<h2>${title}<button class="dialog-close" data-act="dialog-close" aria-label="${t("common.close")}">×</button></h2><div class="dialog-body">${body}</div>`;
  document.body.appendChild(dlg);
  dlg.addEventListener("close", () => dlg.remove());
  dlg.addEventListener("click", (e) => {
    if ((e.target as HTMLElement).dataset.act === "dialog-close") dlg.close();
  });
  dlg.showModal();
  applyI18n(dlg);
  dlg.id = "app-dialog";
}

async function renderBots(): Promise<string> {
  const data = await req<any>("/api/bots");
  const rows = (data.bots ?? []).map((b: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name"><span data-raw>${esc(b.name || b.id)}</span> ${b.enabled ? "" : `<span class="bad">${t("bots.disabled")}</span>`}</div>
      <div class="row-meta mono" data-raw>${esc(b.protocol)} · ${esc(b.app_id || "no app_id")} · ${b.active_message ? t("bots.active_on") : t("bots.passive_only")}</div>
    </div>
    <button data-act="bot-test" data-id="${esc(b.id)}" aria-label="${t("bots.test")} ${esc(b.name || b.id)}">${t("bots.test")}</button>
    <button data-act="bot-active" data-id="${esc(b.id)}" data-value="${b.active_message ? "0" : "1"}">${b.active_message ? t("bots.disable_active") : t("bots.enable_active")}</button>
    <button data-act="bot-enabled" data-id="${esc(b.id)}" data-value="${b.enabled ? "0" : "1"}" aria-label="${b.enabled ? t("bots.disable") : t("bots.enable")} ${esc(b.name || b.id)}">${b.enabled ? t("bots.disable") : t("bots.enable")}</button>
    <button data-act="bot-edit" data-id="${esc(b.id)}" data-name="${esc(b.name || "")}" data-appid="${esc(b.app_id || "")}" data-env="${esc(b.secret_env || "")}" aria-label="${t("common.edit")} ${esc(b.name || b.id)}">${t("common.edit")}</button>
    <button class="danger" data-act="bot-delete" data-id="${esc(b.id)}" aria-label="${t("common.delete")} ${esc(b.name || b.id)}">${t("common.delete")}</button>
    </div>`).join("") || `<div class="notice">${t("bots.no_bots")}</div>`;

  return card(t("bots.connected"), `
    <div class="toolbar"><button data-act="bot-new" class="primary">${t("bots.add")}</button></div>
    ${rows}
    <div id="bot-out" class="notice" hidden style="margin-top:10px"></div>`);
}
let editingBot: any = null;

function botFormHtml(): string {
  const e = editingBot ?? {};
  const ro = editingBot ? " readonly" : "";
  return `<div class="form-grid">
      <label class="field"><span>${t("bots.id")}</span><input id="nb-id" value="${esc(e.id ?? "")}" placeholder="bot_1"${ro}><small>${t("bots.id_hint")}</small></label>
      <label class="field"><span>${t("bots.name")}</span><input id="nb-name" value="${esc(e.name ?? "")}" placeholder="${t("bots.name_ph")}"></label>
      <label class="field"><span>${t("bots.protocol")}</span><select id="nb-protocol">
        <option value="qq_official"${(e.protocol ?? "qq_official") === "qq_official" ? " selected" : ""}>${t("bots.qq_official")}</option>
        <option value="onebot_v11"${e.protocol === "onebot_v11" ? " selected" : ""}>OneBot v11</option>
      </select></label>
      <label class="field"><span>${t("bots.app_id")}</span><input id="nb-appid" value="${esc(e.app_id ?? "")}"><small>${t("bots.appid_hint")}</small></label>
      <label class="field"><span>${t("bots.app_secret")}</span><input id="nb-secret" type="password" placeholder="${editingBot ? t("bots.secret_keep") : ""}"><small>${t("bots.secret_hint")}</small></label>
      <label class="field"><span>${t("bots.env")}</span><input id="nb-env" value="${esc(e.secret_env ?? "")}" placeholder="QQ_APP_SECRET_BOT_1"><small>${t("bots.env_hint")}</small></label>
    </div>
    <div class="toolbar"><button id="bot-add" class="primary">${editingBot ? t("bots.save_changes") : t("common.add")}</button><button data-act="bot-cancel">${t("common.cancel")}</button></div>`;
}
// ---------- 规则 ----------

async function renderProviders(): Promise<string> {
  const data = await req<{ providers: any[] }>("/api/providers");
  const rows = (data.providers || []).length ? data.providers.map(p => `
    <div class="row">
      <div class="row-main">
        <b>${esc(p.name_key ? t(p.name_key as MsgKey) : (p.name || p.id))}</b>
        <div class="row-meta">${esc(p.id)} · ${esc(p.base_url || t("providers.default_base"))} · ${p.has_api_key ? t("providers.key_set") : t("providers.key_unset")}${p.builtin ? " · " + t("providers.builtin") : ""}</div>
      </div>
      <button data-act="pv-test" data-id="${esc(p.id)}">${t("bots.test")}</button>
      <button data-act="pv-models" data-id="${esc(p.id)}">${t("providers.models")}</button>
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
        <label class="field"><span>${t("providers.key_env")}</span><input id="pv-env" placeholder="PROVIDER_API_KEY"></label>
      </div>
      <div class="toolbar"><button id="pv-save" class="primary">${t("providers.save")}</button><button data-act="provider-dialog-close">${t("common.cancel")}</button></div></div>
    </dialog>`);
}
async function renderRules(): Promise<string> {
  const [settings, memos, modelData, initialPrompt] = await Promise.all([
    req<any>("/api/settings"),
    req<any>("/api/memos").catch(() => ({ memos: [] })),
    req<any>("/api/models?provider=all").catch(() => ({ providers: [] })),
    req<any>("/api/prompts/main").catch(() => ({ text: "" })),
  ]);
  loadedPrompt = "main";
  const modelIds: string[] = [];
  for (const pv of (modelData.providers ?? [])) {
    for (const m of (pv.models ?? [])) {
      if (m.id && !modelIds.includes(m.id)) modelIds.push(m.id);
    }
  }
  const datalist = `<datalist id="model-options">${modelIds.map((m) => `<option value="${esc(m)}"></option>`).join("")}</datalist>`;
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

  const fieldRow = (x: any): string => {
    const badge = `<span class="src src-${x.source}">${SOURCE[x.source] ?? x.source}</span>`;
    const restart = x.restart ? `<span class="src src-restart">${t("settings.restart_badge")}</span>` : "";
    const unitText = x.unit_key ? t(x.unit_key as MsgKey) : x.unit;
    const unit = unitText ? `<span class="unit">${esc(unitText)}</span>` : "";
    const reset = x.source === "override"
      ? `<button class="link" data-act="field-reset" data-key="${esc(x.key)}">${t("settings.reset_default")}</button>` : "";
    const input = x.type === "select"
      ? `<select data-key="${esc(x.key)}">${(x.options ?? []).map((o: any) => {
          const val = typeof o === "string" ? o : o.value;
          const label = typeof o === "string" ? o : (o.label ?? o.value);
          return `<option value="${esc(val)}"${String(val) === String(x.value) ? " selected" : ""}>${esc(label)}</option>`;
        }).join("")}</select>`
      : `<input data-key="${esc(x.key)}" value="${esc(x.value ?? "")}" type="${x.secret ? "password" : "text"}">`;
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
    ${settings.has_password ? "" : `<div class="notice warn" style="margin-top:10px">${t("settings.no_pw_warning")}</div>`}`);

  return card(t("settings.prompts"), `
      <label class="field"><span>${t("settings.choose_prompt")}</span><select id="prompt-name">
        <option value="main">${t("settings.prompt_main")}</option><option value="post">${t("settings.prompt_post")}</option><option value="edit">${t("settings.prompt_edit")}</option>
      </select></label>
      <p class="muted">${t("settings.prompt_help")}</p>
      <label class="field"><span>${t("settings.prompt_content")}</span>
      <textarea id="prompt-text" rows="10">${esc(initialPrompt.text ?? "")}</textarea></label>
      <div class="toolbar"><button id="prompt-load">${t("settings.load_prompt")}</button><button id="prompt-save" class="primary">${t("settings.save_prompt")}</button><button id="prompt-reset" class="danger">${t("settings.reset_prompt")}</button></div>`)
    + groupCard(t("settings.models_api"), "models",
        `<div class="toolbar"><button id="settings-save" class="primary">${t("settings.save_params")}</button><button data-act="probe-model">${t("settings.test_model")}</button></div><div id="settings-probe" class="output" hidden></div>`)
    + groupCard(t("settings.memory"), "memory", `
        <p class="muted">${t("settings.memory_help")}</p>
        <div class="toolbar"><button data-act="memprobe">${t("settings.test_embedding")}</button><button data-act="memrebuild">${t("settings.rebuild_index")}</button></div>`)
    + groupCard(t("settings.chat_behavior"), "chat",
        `<div class="toolbar"><button id="settings-save-2">${t("settings.save_params")}</button></div>`)
    + passwordCard
    + card(t("settings.ops"), `<div id="ops-body" class="kv"><div><span>${t("settings.status")}</span><b>${t("settings.ops_click")}</b></div></div>
        <div class="toolbar"><button data-act="ops-load">${t("settings.load_ops")}</button><button data-act="logs-peek">${t("settings.logs")}</button>
          <button data-act="diagnostics">${t("settings.diagnostics")}</button><button data-act="audit">${t("settings.audit")}</button>
          <button data-act="config-export">${t("settings.export")}</button></div>
        <div class="toolbar"><button data-act="restart-web" class="danger">${t("settings.restart_web")}</button>
          <button data-act="restart-qq" class="danger">${t("settings.restart_qq")}</button></div>
        <pre id="ops-log" hidden></pre><div id="ops-extra" class="output" hidden></div>`)
    + card(t("settings.pending_memos"), memoRows)
    + card(t("settings.danger"), `<div class="toolbar"><button class="danger" data-act="settings-reset-all">${t("settings.clear_overrides")}</button></div>`) + datalist;
}
// ---------- 说明 ----------

function renderDocs(): string {
  return card(t("guide.title"), `<div class="doc">
    <p><b>${t("settings.prompt_main")}</b>${t("common.colon")}${t("guide.p1")}</p>
    <p><b>${t("settings.prompt_post")}</b>${t("common.colon")}${t("guide.p2")}</p>
    <p><b>${t("chats.test_reply")}</b>${t("common.colon")}${t("guide.p3")}</p>
    <p><b>${t("chats.edit_persona")}</b>${t("common.colon")}${t("guide.p4")}</p>
    <p>${t("guide.p5")}</p><p>${t("guide.p6")}</p><p>${t("guide.p7")}</p><p>${t("guide.p8")}</p><p>${t("guide.p9")}</p>
  </div>`);
}
// ---------- 路由 ----------

const NAV_LABEL: Record<ViewName, "nav.overview" | "nav.chats" | "nav.bots" | "nav.providers" | "nav.settings" | "nav.guide"> = {
  run: "nav.overview", groups: "nav.chats", bots: "nav.bots", providers: "nav.providers",
  rules: "nav.settings", docs: "nav.guide",
};

function nav(): void {
  $("nav").innerHTML = VIEWS.map((id) =>
    `<button data-nav="${id}" class="${id === view ? "on" : ""}">${t(NAV_LABEL[id])}</button>`).join("");
}

async function loadOverview(force = false): Promise<void> {
  if (force) cache.delete("overview");
  ov = await cached("overview", () => req<any>("/api/overview"));
  if (!group && ov.groups?.[0]) {
    bot = ov.groups[0].bot_id || "default";
    group = ov.groups[0].session_id || ov.groups[0].group_id;
  }
}

let renderGen = 0;
const viewCache = new Map<ViewName, { html: string; t: number }>();

function lockCard(): string {
  return card(t("lock.title"), `<p class="muted">${t("lock.desc")}</p>
    <label class="field"><span>${t("lock.password")}</span><input id="unlock-pw" type="password" autocomplete="current-password" placeholder="NEWHUMAN_EDIT_PASSWORD"></label>
    <div class="toolbar"><button id="unlock" class="primary">${t("lock.enter")}</button></div>
    <div id="unlock-msg" class="notice bad" hidden></div>`);
}
function skeleton(): string {
  return `<section class="card"><h2>${t("common.loading")}</h2>
    <div class="stats">${'<div class="stat skel"></div>'.repeat(4)}</div>
    <div class="skel skel-line"></div><div class="skel skel-line"></div><div class="skel skel-line"></div>
  </section>`;
}

function setLoading(on: boolean): void {
  let el = document.getElementById("loading-dot");
  if (!el) {
    el = document.createElement("span");
    el.id = "loading-dot";
    el.className = "loading-dot";
    document.querySelector("header")?.appendChild(el);
  }
  el.hidden = !on;
}

async function buildViewFor(target: ViewName): Promise<string> {
  if (target === "run") { await loadOverview(); return renderRun(ov); }
  if (target === "groups") { await loadOverview(); return renderGroups(); }
  if (target === "bots") return renderBots();
  if (target === "providers") return renderProviders();
  if (target === "rules") return renderRules();
  return renderDocs();
}

async function render(force = false): Promise<void> {
  const gen = ++renderGen;
  nav();
  const host = $("view");
  const se = document.scrollingElement || document.documentElement;
  const keepY = se.scrollTop;
  const enterGroups = view === "groups" && lastView !== view && subpane === "transcript";
  const keepBottom = view === "groups" && subpane === "transcript" && (nearBottom() || enterGroups);
  if (!editPw()) {
    host.innerHTML = lockCard();
    applyI18n(document.body);
    setLoading(false);
    return;
  }

  // 1) 立即绘制：有缓存就显示上次内容，否则显示骨架
  const cached = viewCache.get(view);
  if (cached && !force) { host.innerHTML = cached.html; applyI18n(document.body); }
  else host.innerHTML = skeleton();

  // 2) 后台刷新
  setLoading(true);
  const target = view;
  try {
    const html = await buildViewFor(target);
    if (target === "run" && ov?.runtime) (ov.runtime as any)._clientAt = Date.now();
    viewCache.set(target, { html, t: Date.now() });
    if (gen !== renderGen || view !== target) return; // 已切走：只存缓存，不覆盖屏幕
    host.innerHTML = html;
    applyI18n(document.body);
    lastView = view;
    if (keepBottom) { scrollBottom(); requestAnimationFrame(scrollBottom); }
    else if (keepY > 0) se.scrollTop = Math.min(keepY, se.scrollHeight);
  } catch (err) {
    if (gen !== renderGen) return;
    if (!cached) {
      host.innerHTML = card(t("error.load_title"), `<p>${t("error.load_body")}</p>
        <div class="toolbar"><button data-act="refresh">${t("common.retry")}</button></div>`);
    } else {
      toast(t("error.refresh_failed", { msg: (err as Error).message }), true);
    }
  } finally {
    if (gen === renderGen) setLoading(false);
  }
}

function overviewNumber(key: string, value: string): void {
  const el = document.querySelector(`[data-ov="${key}"]`);
  if (el) el.textContent = value;
}

async function refreshOverviewLive(): Promise<void> {
  if (view !== "run" || document.hidden || !ov || !editPw() || liveBusy) return;
  liveBusy = true;
  try {
    const data = await req<any>("/api/overview");
    ov = data;
    cache.set("overview", { t: Date.now(), v: data });
    const st = data.stats ?? {}, us = st.usage ?? {}, rt = data.runtime ?? {};
    (rt as any)._clientAt = Date.now();
    overviewNumber("input_tokens", num(us.input_tokens));
    overviewNumber("output_tokens", num(us.output_tokens));
    overviewNumber("in_count", num(st.in_count));
    overviewNumber("out_count", num(st.out_count));
    overviewNumber("starts", num(rt.starts));
    overviewNumber("groups", String((data.groups ?? []).length));
    overviewNumber("bots", num(data.bots));
    overviewNumber("memos", num(data.memos));
  } catch { /* 静默：保留上一屏 */ }
  finally { liveBusy = false; }
}

async function refreshThreadLive(force = false): Promise<void> {
  if (view !== "groups" || subpane !== "transcript" || !bot || !group || (sending && !force) || document.hidden || liveBusy) return;
  liveBusy = true;
  try {
    const msgs = await req<any>(`/api/groups/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/messages?limit=200`);
    const box = document.getElementById("thread");
    if (!box) return;
    if (box.querySelector("details[open], .msg-text.expanded")) return;
    const html = threadHtml(msgs.records ?? []);
    if (box.innerHTML === html) return;
    const stick = nearBottom();
    box.innerHTML = html;
    if (stick) scrollBottom();
  } catch { /* 静默：下一轮再试 */ }
  finally { liveBusy = false; }
}

async function streamTurn(text: string, turnMode: "chat" | "edit"): Promise<boolean> {
  const out = $("turn-out");
  out.hidden = false;
  out.textContent = "";
  const b = encodeURIComponent(bot), g = encodeURIComponent(group);
  const res = await fetch(`/api/groups/${b}/${g}/chat`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ text, mode: turnMode }),
  });
  if (!res.ok || !res.body) {
    let msg = t("error.http", { status: res.status });
    try {
      const body = JSON.parse(await res.text());
      const d = body?.detail ?? body;
      if (typeof d === "string") msg = d;
      else if (body?.error?.message) msg = String(body.error.message);
    } catch { /* keep generic */ }
    if (res.status === 403) {
      const pw = window.prompt(t("error.need_password"));
      if (pw) { rememberPw(pw); toast(t("error.password_saved")); }
    }
    out.textContent = msg;
    return false;
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  let sawFinal = false;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const blocks = buf.split("\n\n");
    buf = blocks.pop() ?? "";
    for (const blk of blocks) {
      const line = blk.split("\n").find((l) => l.startsWith("data: "));
      if (!line) continue;
      try {
        const ev = JSON.parse(line.slice(6));
        if (ev.type === "delta") out.textContent += ev.text ?? "";
        else if (ev.type === "final") {
          sawFinal = true;
          const tag = ev.decision ? `[${ev.decision}] ` : "";
          out.textContent += `\n\n${tag}${ev.final_text || ev.reason || ""}`;
        }
      } catch { /* partial line */ }
    }
  }
  return sawFinal || out.textContent.trim().length > 0;
}

// ---------- 事件 ----------

function mountLangPicker(): void {
  if (document.getElementById("lang-select")) return;
  const sel = document.createElement("select");
  sel.id = "lang-select";
  sel.className = "lang-select";
  sel.innerHTML = `<option value="auto">${t("lang.auto")}</option><option value="zh">${t("lang.zh")}</option><option value="en">${t("lang.en")}</option>`;
  sel.value = langPref();
  sel.addEventListener("change", () => {
    setLangPref(sel.value as "auto" | "zh" | "en");
    viewCache.clear();
    void render(true);
  });
  document.querySelector("header")?.appendChild(sel);
}

function prefetch(): void {
  if (!editPw()) return; // 未登录时不后台预取，避免一进页面就弹口令
  const rest: ViewName[] = [];
  for (const id of VIEWS) if (id !== view) rest.push(id);
  let i = 0;
  const step = () => {
    if (i >= rest.length) return;
    const target = rest[i++];
    if (!target) return;
    if (viewCache.has(target)) { step(); return; }
    buildViewFor(target)
      .then((html) => { if (target === "run" && ov?.runtime) (ov.runtime as any)._clientAt = Date.now();
    viewCache.set(target, { html, t: Date.now() }); })
      .catch(() => { /* 预取失败忽略，点击时会重试 */ })
      .finally(() => setTimeout(step, 120));
  };
  const idle = (window as any).requestIdleCallback;
  if (idle) idle(() => step(), { timeout: 2000 });
  else setTimeout(step, 1500);
}

$("nav").addEventListener("click", async (e) => {
  const el = (e.target as HTMLElement).closest<HTMLElement>("[data-nav]");
  if (!el) return;
  view = el.dataset.nav as ViewName;
  // 记住当前页，刷新后仍停在这里
  try { history.replaceState(null, "", "#/" + view); } catch { /* ignore */ }
  await render();
  if (view === "groups" && subpane === "transcript") {
    scrollBottom();
    setTimeout(scrollBottom, 80);
    setTimeout(scrollBottom, 300);
  }
});

$("view").addEventListener("change", (e) => {
  const el = e.target as HTMLSelectElement;
  if (el.id === "prompt-name") {
    loadedPrompt = null;
    void (async () => {
      try {
        const r = await req<any>(`/api/prompts/${el.value}`);
        const ta = document.getElementById("prompt-text") as HTMLTextAreaElement | null;
        if (ta) { ta.value = r.text ?? ""; loadedPrompt = el.value; }
      } catch (err) { toast((err as Error).message, true); }
    })();
    return;
  }
  if (el.id === "bot-select") {
    bot = el.value;
    group = "";
    viewCache.delete("groups");
    void render();
    return;
  }
  if (el.id === "group-select") {
    group = el.value;
    viewCache.delete("groups");
    void render();
  }
});

$("view").addEventListener("click", async (e) => {
  const el = e.target as HTMLElement;
  const target = el.closest<HTMLElement>("[data-act],[data-sub],[data-mode]");

  // 子标签切换
  if (target?.dataset.sub) {
    subpane = (target.dataset.sub as typeof subpane) ?? "transcript";
    const host = $("view");
    host.querySelectorAll("[data-pane]").forEach((p) => {
      (p as HTMLElement).hidden = p.getAttribute("data-pane") !== target.dataset.sub;
    });
    host.querySelectorAll("[data-sub]").forEach((b) => b.classList.toggle("on", b === target));
    return;
  }

  // 模式切换
  if (target?.dataset.mode) {
    mode = target.dataset.mode as "chat" | "edit";
    const host = $("view");
    host.querySelectorAll("[data-mode]").forEach((b) => {
      b.classList.toggle("on", (b as HTMLElement).dataset.mode === mode);
    });
    const ta = document.getElementById("turn-text") as HTMLTextAreaElement | null;
    if (ta) {
      ta.placeholder = mode === "edit" ? t("chats.persona_ph") : t("chats.simulate_ph");
      ta.focus();
    }
    const send = document.getElementById("turn-send");
    if (send) send.textContent = mode === "edit" ? t("settings.memo_approve") : t("chats.send_test");
    const hint = document.getElementById("turn-hint");
    if (hint) hint.textContent = mode === "edit" ? t("chats.persona_hint") : t("chats.test_hint");
    const out = document.getElementById("turn-out");
    if (out) out.textContent = "";
    return;
  }

  try {
    // ---- data-act ----
    if (target?.dataset.act) {
      const act = target.dataset.act;
      if (act === "refresh") { viewCache.delete(view); await render(true); return; }
      if (act === "jump-latest") {
        const thread = document.getElementById("thread");
        if (thread) thread.scrollIntoView({ block: order === "desc" ? "start" : "end" });
        return;
      }
      if (act === "toggle-order") {
        const box = document.getElementById("thread");
        if (box) {
          const kids = Array.from(box.children);
          kids.reverse().forEach((k) => box.appendChild(k));
        }
        order = order === "asc" ? "desc" : "asc";
        target.textContent = order === "asc" ? t("chats.newest_first") : t("chats.oldest_first");
        return;
      }
      if (act === "msg-more") {
        const box = target.closest(".msg")?.querySelector(".msg-text");
        if (box) {
          const open = box.classList.toggle("clamp");
          box.classList.toggle("expanded", !open);
          target.textContent = open ? t("chats.more") : t("chats.less");
        }
        return;
      }
      if (act === "probe-model") {
        const box = document.getElementById("settings-probe");
        if (box) { box.hidden = false; box.textContent = t("run.probe_running"); }
        const r = await post<any>("/api/health/probe");
        const msg = r.ok
          ? t("run.probe_ok", { model: r.model ?? "", reply: (r.reply ?? "").slice(0, 60) })
          : t("run.probe_fail", { error: r.error ?? t("common.unknown_reason") });
        if (box) box.innerHTML = `<div class="notice ${r.ok ? "ok" : "bad"}">${esc(msg)}</div>`;
        else toast(msg, !r.ok);
        return;
      }
      if (act === "probe") {
        const box = $("run-probe");
        box.hidden = false; box.textContent = t("run.probe_running");
        const r = await post<any>("/api/health/probe");
        box.textContent = r.ok ? t("run.probe_ok", { model: r.model ?? "", reply: (r.reply ?? "").slice(0, 40) }) : t("run.probe_fail", { error: r.error ?? t("common.unknown_reason") });
        return;
      }
      if (act === "health") {
        $("run-health").innerHTML = `<div class="notice">${t("run.health_checking")}</div>`;
        const r = await req<any>("/api/health");
        const LABEL: Record<string, string> = { model_configured: t("health.model_configured"), edit_password: t("health.edit_password"), bots: t("health.bots"), api_key: t("health.api_key") };
        const checks = Object.entries(r.checks ?? {}).map(([k, v]) =>
          `<div class="kv-row"><span class="muted">${esc(LABEL[k] ?? k)}</span><span class="${v ? "ok" : "bad"}">${v ? t("health.pass") : t("health.fail")}</span></div>`).join("");
        const pr = r.process ?? {};
        const proc = Object.keys(pr).length ? kv([
          [t("run.memory"), `${pr.memory_mb ?? t("common.none")} MB`], [t("run.threads"), num(pr.threads)],
          [t("run.cpu"), `${pr.cpu_seconds ?? t("common.none")} s`], [t("run.disk"), `${pr.disk_used_pct ?? t("common.none")}%`],
          [t("run.load"), Array.isArray(pr.load) ? pr.load.join(" / ") : t("common.none")],
        ]) : "";
        $("run-health").innerHTML = checks + proc || `<div class="notice">${t("run.no_checks")}</div>`;
        return;
      }
      if (act === "group-note") {
        const note = window.prompt(t("chats.note_prompt"), "");
        if (note === null) return;
        await post(`/api/groups/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/note?note=${encodeURIComponent(note)}`);
        toast(t("toast.note_saved")); viewCache.clear(); await render(true); return;
      }
      if (act === "block") {
        const sid = (document.getElementById("block-id") as HTMLInputElement | null)?.value.trim() || "";
        const hours = Number((document.getElementById("block-level") as HTMLSelectElement | null)?.value ?? "0");
        if (!sid) { toast(t("toast.need_member"), true); return; }
        await post(`/api/security/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/block?sender_id=${encodeURIComponent(sid)}&hours=${hours}`);
        toast(t("toast.blocked_user", { user: sid })); viewCache.delete(view); await render(true); return;
      }
      if (act === "turn-detail") {
        const r = await req<any>(`/api/groups/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/turn/${encodeURIComponent(target.dataset.turn || "")}`);
        openDialog(t("chats.trace_title"),
          `<pre style="max-height:60vh;overflow:auto">${esc(JSON.stringify(r.turn ?? r, null, 2))}</pre>`);
        return;
      }
      if (act === "diagnostics") {
        const box = $("ops-extra"); box.hidden = false;
        box.textContent = t("settings.diag_running"); box.className = "output";
        const r = await req<any>("/api/diagnostics");
        box.innerHTML = diagnosticsHtml(r);
        return;
      }
      if (act === "audit") {
        const r = await req<any>("/api/settings/audit");
        openDialog(t("settings.audit_title"),
          `<pre style="max-height:60vh;overflow:auto">${esc((r.events ?? []).map((e: any) => `${clock(e.ts)}  ${e.action ?? ""}  ${JSON.stringify(e.fields ?? {})}`).join("\n") || t("settings.audit_empty"))}</pre>`);
        return;
      }
      if (act === "config-export") {
        const r = await req<any>("/api/config/export");
        const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "newhuman-config.json";
        a.click();
        URL.revokeObjectURL(a.href);
        toast(t("settings.exported"));
        return;
      }
      if (act === "restart-web" || act === "restart-qq") {
        const unit = act === "restart-web" ? "newhuman-web" : "newhuman-qq";
        if (!window.confirm(t("settings.restart_confirm", { unit }))) return;
        const r = await post<any>(`/api/ops/restart?unit=${encodeURIComponent(unit)}`);
        toast(t("settings.restarted", { unit }));
        return r;
      }
      if (act === "memo-read") {
        await post(`/api/memos/${encodeURIComponent(target.dataset.bot || "default")}/${encodeURIComponent(target.dataset.group || "")}/${encodeURIComponent(target.dataset.memo || "")}/read`);
        toast(t("toast.memo_read")); viewCache.delete(view); await render(true); return;
      }
      if (act === "models-refresh") {
        const box = document.getElementById("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">${t("providers.refreshing")}</div>`; }
        const r = await post<any>("/api/models/refresh");
        if (box) box.innerHTML = refreshModelsHtml(r);
        toast(t("toast.models_refreshed"));
        return;
      }
      if (act === "pv-test") {
        const pid = target.dataset.id || "default";
        const box = document.getElementById("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">${t("providers.testing", { id: pid })}</div>`; }
        const r = await post<any>("/api/providers/" + encodeURIComponent(pid) + "/probe");
        if (box) box.innerHTML = r.ok
          ? `<div class="notice ok">${t("providers.test_ok", { id: pid, n: num(r.model_count ?? 0) })}</div>`
          : `<div class="notice bad">${t("providers.test_fail", { id: pid, error: r.error || t("common.unknown_reason") })}</div>`;
        return;
      }
      if (act === "pv-del") {
        const pid = target.dataset.id || "";
        if (!pid || !window.confirm(t("providers.delete_confirm", { id: pid }))) return;
        await req(`/api/providers/${encodeURIComponent(pid)}`, { method: "DELETE" });
        toast(t("providers.deleted"));
        viewCache.delete("providers"); await render(true); return;
      }
      if (act === "pv-models") {
        const pid = target.dataset.id || "default";
        const box = document.getElementById("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">${t("providers.loading_models")}</div>`; }
        try {
          const data = await req<{ models: any[] }>("/api/models?provider=" + encodeURIComponent(pid));
          if (box) box.innerHTML = modelListHtml(data.models);
        } catch (e) { if (box) box.innerHTML = `<div class="notice bad">${esc((e as Error).message)}</div>`; }
        return;
      }
      if (act === "qq-cap") {
        const box = document.getElementById("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">${t("providers.reading")}</div>`; }
        const d = await req<any>("/api/qq/capabilities");
        if (box) box.innerHTML = kv([
          [t("providers.qq_protocol"), esc(d.protocol)],
          [t("providers.qq_group_at"), d.group_at_messages ? t("common.yes") : t("common.no")],
          [t("providers.qq_all_group"), d.all_group_messages ? t("common.yes") : t("common.no")],
        ]) + `<div class="notice" style="margin-top:8px">${esc(d.note)}</div>`;
        return;
      }
      if (act === "unblock") {
        await post(`/api/security/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/unblock?sender_id=${encodeURIComponent(target.dataset.user || "")}`);
        toast(t("toast.unblocked", { user: target.dataset.user || t("chats.member") })); viewCache.delete(view); await render(true); return;
      }
      if (act === "bot-new") {
        editingBot = null;
        openDialog(t("bots.add"), botFormHtml()); return;
      }
      if (act === "bot-edit") {
        editingBot = { id: el.dataset.id, name: el.dataset.name,
                       app_id: el.dataset.appid, secret_env: el.dataset.env };
        openDialog(t("bots.edit_title"), botFormHtml()); return;
      }
      if (act === "bot-delete") {
        const id = el.dataset.id || "";
        if (!window.confirm(t("bots.delete_confirm", { id }))) return;
        const purge = window.confirm(t("bots.purge_confirm"));
        const r = await req<any>(`/api/bots/${encodeURIComponent(id)}?purge=${purge ? "true" : "false"}`, { method: "DELETE" });
        toast(r.ok ? t("bots.deleted") : t("bots.delete_failed"), !r.ok);
        viewCache.delete("bots"); await render(true); return;
      }
      if (act === "provider-dialog-close") { (document.getElementById("provider-dialog") as HTMLDialogElement | null)?.close(); return; }
      if (act === "dialog-close") { (document.getElementById("app-dialog") as HTMLDialogElement | null)?.close(); return; }
      if (act === "bot-cancel") { (document.getElementById("app-dialog") as HTMLDialogElement | null)?.close(); return; }
      if (act === "bot-test") {
        const box = $("bot-out");
        box.hidden = false; box.textContent = t("bots.testing");
        const r = await post<any>(`/api/bots/${encodeURIComponent(target.dataset.id || "")}/test`);
        box.textContent = r.ok ? t("bots.test_ok", { sec: r.expires_in ?? "?" }) : t("bots.test_fail", { msg: r.message || r.error || t("common.unknown_reason") });
        return;
      }
      if (act === "bot-active" || act === "bot-enabled") {
        const k = act === "bot-active" ? "active" : "enabled";
        const id = target.dataset.id || "";
        if (k === "enabled" && target.dataset.value === "0") {
          if (!window.confirm(t("bots.disable_confirm", { id }))) return;
        }
        await post(`/api/bots/${encodeURIComponent(id)}/${k}?enabled=${target.dataset.value}`);
        await render(); return;
      }
      if (act === "memo-approve" || act === "memo-reject") {
        const tail = act === "memo-approve" ? "approve" : "reject";
        await post(`/api/memos/${encodeURIComponent(target.dataset.bot || "default")}/${encodeURIComponent(target.dataset.group || "")}/${encodeURIComponent(target.dataset.memo || "")}/${tail}`,
          tail === "approve" ? { suggested: target.dataset.suggested || "" } : undefined);
        toast(tail === "approve" ? t("toast.memo_approved") : t("toast.memo_rejected")); viewCache.delete(view); await render(true); return;
      }
      if (act === "field-reset") {
        const key = el.dataset.key || "";
        await req(`/api/settings/${encodeURIComponent(key)}`, { method: "DELETE" });
        toast(t("toast.field_reset"));
        viewCache.delete("rules"); await render(true); return;
      }
      if (act === "settings-reset-all") {
        if (!window.confirm(t("settings.clear_confirm"))) return;
        await post("/api/settings/reset");
        toast(t("settings.cleared"));
        viewCache.delete("rules"); await render(true); return;
      }
      if (act === "memrebuild") {
        toast(t("settings.mem_rebuilding"));
        const r = await post<any>("/api/memory/rebuild");
        toast(r.ok ? t("settings.mem_rebuilt", { indexed: r.indexed, extra: r.failed ? t("settings.mem_failed_extra", { n: r.failed }) : "" }) : t("settings.mem_rebuild_failed"), !r.ok);
        return;
      }
      if (act === "ops-load") {
        const box = document.getElementById("ops-body");
        if (box) box.innerHTML = `<div><span>${t("settings.status")}</span><b>${t("common.loading")}</b></div>`;
        const extra = document.getElementById("ops-extra");
        if (extra) { extra.hidden = true; extra.textContent = ""; }
        const [v, h, c] = await Promise.all([
          req<any>("/api/ops"), req<any>("/api/health"), req<any>("/api/crashes").catch(() => null),
        ]);
        const crash = c ? Object.entries(c).map(([u, s]: any) => t("settings.crash_line", { unit: u, crashes: s.crashes, starts: s.starts })).join("<br>") : t("common.none");
        const checks = Object.entries(h.checks ?? {}).map(([k, ok]) => t("settings.check_line", { key: k, ok: ok ? t("health.pass") : t("health.fail") })).join("<br>");
        if (box) box.innerHTML = [
          `<div><span>${t("settings.version")}</span><b>${esc(v.display)}</b></div>`,
          `<div><span>${t("settings.license")}</span><b>${esc(v.license)}</b></div>`,
          `<div><span>${t("settings.self_check")}</span><b>${checks}</b></div>`,
          `<div><span>${t("settings.stability")}</span><b>${crash}</b></div>`,
        ].join("");
        return;
      }
      if (act === "logs-peek") {
        const pre = document.getElementById("ops-log");
        if (pre) { pre.hidden = false; pre.textContent = t("settings.logs_reading"); }
        const r = await req<any>("/api/logs?unit=newhuman-web&lines=40&level=all");
        if (pre) pre.textContent = (r.lines ?? []).join("\n") || t("settings.logs_empty");
        return;
      }
      if (act === "memprobe") {
        const r = await post<any>("/api/memory/probe");
        toast(r.ok
          ? t("settings.memory_ok", { model: r.model, dim: r.dim, indexed: r.indexed ?? 0, retrievable: r.retrievable ?? 0 })
          : t("settings.memory_fail", { error: r.error || t("common.unknown_reason") }), !r.ok);
        return;
      }
      return;
    }

    // ---- 按 id 的按钮 ----
    const id = el.id;
    if (id === "unlock") {
      const input = document.getElementById("unlock-pw") as HTMLInputElement | null;
      const msg = document.getElementById("unlock-msg");
      const pw = input?.value.trim() ?? "";
      if (!pw) { if (msg) { msg.hidden = false; msg.textContent = t("lock.required"); } return; }
      rememberPw(pw);
      try {
        await req("/api/health");
        toast(t("lock.unlocked"));
        viewCache.clear();
        await render(true);
      } catch (e) {
        rememberPw("");
        if (msg) { msg.hidden = false; msg.textContent = (e as Error).message; }
      }
      return;
    }
    if (id === "pv-new") {
      (document.getElementById("provider-dialog") as HTMLDialogElement | null)?.showModal();
      return;
    }
    if (id === "turn-send") {
      if (sending) return;
      const ta = document.getElementById("turn-text") as HTMLTextAreaElement | null;
      const btn = document.getElementById("turn-send") as HTMLButtonElement | null;
      const text = ta?.value.trim();
      if (!text) { toast(t("toast.type_first"), true); return; }
      const turnMode = mode;
      sending = true;
      if (ta) ta.value = "";
      const out = document.getElementById("turn-out");
      if (out) { out.hidden = false; out.textContent = ""; }
      const label = btn?.textContent ?? "";
      if (btn) { btn.disabled = true; btn.textContent = t("toast.working"); }
      try {
        const ok = await streamTurn(text, turnMode);
        if (!ok) {
          if (ta) ta.value = text;
        } else if (turnMode === "edit") {
          viewCache.delete("groups");
          await render(true);
        } else {
          await refreshThreadLive(true);
        }
      } catch (err) {
        if (ta) ta.value = text;
        toast((err as Error).message, true);
      } finally {
        sending = false;
        const again = document.getElementById("turn-send") as HTMLButtonElement | null;
        if (again) { again.disabled = false; again.textContent = label || (turnMode === "edit" ? t("chats.save_persona") : t("chats.send_test")); }
      }
      return;
    }
    if (id === "prompt-load") {
      const name = ($("prompt-name") as HTMLSelectElement).value;
      const r = await req<any>(`/api/prompts/${name}`);
      ($("prompt-text") as HTMLTextAreaElement).value = r.text ?? "";
      loadedPrompt = name;
      return;
    }
    if (id === "pv-save") {
      const body = {
        id: ($("pv-id") as HTMLInputElement).value.trim(),
        name: ($("pv-name") as HTMLInputElement).value.trim(),
        base_url: ($("pv-base") as HTMLInputElement).value.trim(),
        api_key: ($("pv-key") as HTMLInputElement).value.trim(),
        api_key_env: ($("pv-env") as HTMLInputElement).value.trim(),
      };
      try { await post("/api/providers", body); toast(t("toast.provider_saved")); (document.getElementById("provider-dialog") as HTMLDialogElement | null)?.close(); viewCache.clear(); await render(true); }
      catch (e) { toast((e as Error).message, true); }
      return;
    }
    if (id === "pv-del") {
      const pid = target!.dataset.id || "";
      if (!window.confirm(t("providers.delete_confirm", { id: pid }))) return;
      try { await fetch("/api/providers/" + encodeURIComponent(pid), { method: "DELETE" }); viewCache.clear(); await render(true); }
      catch (e) { toast((e as Error).message, true); }
      return;
    }
    if (id === "models-refresh") {
      const r = await post<any>("/api/models/refresh");
      const box = document.getElementById("provider-out");
      if (box) { box.hidden = false; box.textContent = JSON.stringify(r.providers ?? r, null, 2); }
      toast(t("toast.models_refreshed"));
      return;
    }
    if (id === "pv-test") {
      const pid = el.dataset.id || "default";
      const r = await post<any>("/api/providers/" + encodeURIComponent(pid) + "/probe");
      toast(r.ok ? t("providers.test_ok", { id: pid, n: r.model_count }) : t("providers.test_fail", { id: pid, error: r.error }), !r.ok);
      return;
    }
    if (id === "pv-models") {
      const pid = target!.dataset.id || "default";
      const out = $("provider-out");
      out.textContent = t("providers.loading_models");
      try {
        const data = await req<{ models: any[] }>("/api/models?provider=" + encodeURIComponent(pid));
        out.textContent = data.models.map(m => m.id + "  chat=" + m.capabilities.chat + " vision=" + m.capabilities.vision + " embed=" + m.capabilities.embedding + " reasoning=" + m.capabilities.reasoning).join("\n");
      } catch (e) { out.textContent = (e as Error).message; }
      return;
    }
    if (id === "qq-cap") {
      const out = $("provider-out");
      try { const d = await req<any>("/api/qq/capabilities"); out.textContent = JSON.stringify(d, null, 2); }
      catch (e) { out.textContent = (e as Error).message; }
      return;
    }
    if (id === "prompt-save") {
      const name = ($("prompt-name") as HTMLSelectElement).value;
      const text = ($("prompt-text") as HTMLTextAreaElement).value;
      if (loadedPrompt !== name) {
        toast(t("toast.prompt_wrong"), true); return;
      }
      const ok = window.confirm(t("prompt.save_confirm", { label: promptLabel(name) }));
      if (!ok) return;
      await post(`/api/prompts/${name}`, { text });
      toast(t("toast.prompt_saved")); return;
    }
    if (id === "prompt-reset") {
      const name = ($("prompt-name") as HTMLSelectElement).value;
      const label = promptLabel(name);
      if (!window.confirm(t("prompt.reset_confirm", { label }))) return;
      await post(`/api/prompts/${name}/reset`);
      const r = await req<any>(`/api/prompts/${name}`);
      ($("prompt-text") as HTMLTextAreaElement).value = r.text ?? "";
      toast(t("toast.prompt_reset")); return;
    }
    if (id === "settings-save" || id === "settings-save-2") {
      const saveBtns = document.querySelectorAll<HTMLButtonElement>("#settings-save, #settings-save-2");
      const oldLabels = Array.from(saveBtns).map((b) => b.textContent ?? "");
      saveBtns.forEach((b) => { b.disabled = true; b.textContent = t("settings.saving"); });
      const payload: Record<string, unknown> = {};
      document.querySelectorAll<HTMLInputElement | HTMLSelectElement>("[data-key]").forEach((el) => {
        const raw = el.value.trim();
        if (raw === "") return;
        payload[el.dataset.key as string] = raw;
      });
      const r = await post<any>("/api/settings", payload);
      if (Array.isArray(r.ignored) && r.ignored.length) {
        toast(t("settings.not_saved", { fields: r.ignored.join(", ") }), true); return;
      }
      toast(r.restart_required && r.restart_required.length
        ? t("settings.saved_restart")
        : t("toast.saved"));
      saveBtns.forEach((b, i) => { b.disabled = false; b.textContent = oldLabels[i] || t("settings.save_params"); });
      viewCache.delete("rules"); await render(true); return;
    }
    if (id === "bot-add") {
      const v = (k: string) => (document.getElementById(k) as HTMLInputElement | HTMLSelectElement | null)?.value ?? "";
      const body: Record<string, unknown> = { id: v("nb-id"), name: v("nb-name"), protocol: v("nb-protocol"), app_id: v("nb-appid") };
      const secret = v("nb-secret").trim();
      if (secret) body.app_secret = secret;            // blank means "keep existing"
      const env = v("nb-env").trim();
      if (env) body.secret_env = env;
      const r = await post<any>("/api/bots", body);
      editingBot = null;
      if (r.ok) { toast(t("toast.bot_added")); (document.getElementById("app-dialog") as HTMLDialogElement | null)?.close(); viewCache.delete("bots"); await render(true); } else toast(t("bots.add_failed", { error: r.error || t("common.unknown_reason") }), true); return;
    }
  } catch (err) {
    toast((err as Error).message, true);
  }
});

$("view").addEventListener("keydown", (e) => {
  const el = e.target as HTMLElement;
  if (el.id === "unlock-pw" && e.key === "Enter") {
    e.preventDefault();
    (document.getElementById("unlock") as HTMLButtonElement | null)?.click();
    return;
  }
  if (el.id === "turn-text" && e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    (document.getElementById("turn-send") as HTMLButtonElement | null)?.click();
  }
});

// ---------- 启动 ----------

window.addEventListener("hashchange", () => {
  const m = /^#\/([a-z]+)/.exec(location.hash);
  const valid: ViewName[] = ["run", "groups", "bots", "providers", "rules", "docs"];
  if (m && valid.includes(m[1] as ViewName) && m[1] !== view) {
    view = m[1] as ViewName;
    void render();
  }
});

mountLangPicker();
// 深链接：刷新 / 收藏 / 分享后停留在同一页
(function restoreViewFromHash() {
  const m = /^#\/([a-z]+)/.exec(location.hash);
  const valid = ["run", "groups", "bots", "providers", "rules", "docs"];
  if (m && valid.includes(m[1] ?? "")) view = m[1] as ViewName;
})();
void render();
window.addEventListener("load", () => setTimeout(prefetch, 800));
// Keep runtime counters live without hitting the server.
window.setInterval(() => {
  if (view !== "groups" || document.hidden) return;
  void refreshThreadLive();
}, 6000);
window.setInterval(() => {
  if (view !== "run" || document.hidden) return;
  void refreshOverviewLive();
}, 10000);
window.setInterval(() => {
  if (view !== "run") return;
  const rt = ov?.runtime;
  if (!rt) return;
  const t0 = Number((rt as any)._clientAt ?? Date.now());
  const up = document.querySelector("[data-rt=\"uptime\"]");
  const age = document.querySelector("[data-rt=\"age\"]");
  if (up) up.textContent = sec(Math.max(0, rt.uptime_seconds + (Date.now() - t0) / 1000));
  if (age) age.textContent = sec(Math.max(0, rt.age_seconds + (Date.now() - t0) / 1000));
}, 1000);


