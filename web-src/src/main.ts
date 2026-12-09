// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

// Minimal WebUI. One file, no framework.
// Every panel reads a real endpoint and renders it as readable rows, never raw JSON.

import { applyI18n, lang, langPref, setLangPref, tf } from "./i18n";

type Json = Record<string, any>;
type ViewName = "run" | "groups" | "bots" | "providers" | "rules" | "docs";

const VIEWS: Array<[ViewName, string]> = [
  ["run", "概览"], ["groups", "会话"], ["bots", "机器人"], ["providers", "供应商"], ["rules", "设置"], ["docs", "说明"],
];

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
  const en = lang() === "en";
  if (v < 60) return en ? `${v}s` : `${v} 秒`;
  if (v < 3600) return en ? `${Math.floor(v / 60)}m ${v % 60}s` : `${Math.floor(v / 60)} 分 ${v % 60} 秒`;
  if (v < 86400) return en ? `${Math.floor(v / 3600)}h ${Math.floor((v % 3600) / 60)}m` : `${Math.floor(v / 3600)} 小时 ${Math.floor((v % 3600) / 60)} 分`;
  return en ? `${Math.floor(v / 86400)}d ${Math.floor((v % 86400) / 3600)}h` : `${Math.floor(v / 86400)} 天 ${Math.floor((v % 86400) / 3600)} 小时`;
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
    const pw = window.prompt(tf("这一步需要编辑口令。请输入：", "This action needs the edit password:"));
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
    let msg = `服务没有正常响应（HTTP ${res.status}）。稍后重试；还不行就看 newhuman-web 的日志。`;
    try {
      const body = JSON.parse(text);
      const detail = body?.detail ?? body;
      if (typeof detail === "string") msg = detail;
      else if (detail?.errors) msg = Object.values(detail.errors).join("；");
      else if (detail?.detail) msg = String(detail.detail);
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
    || `<div class="notice">没有模型。</div>`;
}

function refreshModelsHtml(data: any): string {
  const providers = data?.providers ?? {};
  const rows = Object.entries(providers).map(([pid, v]: [string, any]) => {
    if (v?.error) return `<div class="row"><div class="row-main"><b>${esc(pid)}</b><div class="row-meta bad">${esc(v.error)}</div></div></div>`;
    return `<div class="row"><div class="row-main"><b>${esc(pid)}</b>
      <div class="row-meta">${num(v?.model_count ?? 0)} 个模型</div>
      <div class="row-meta mono" data-raw>${esc((v?.models ?? []).slice(0, 12).join(" · "))}${(v?.models ?? []).length > 12 ? " …" : ""}</div>
    </div></div>`;
  }).join("");
  return rows || `<div class="notice">没有返回供应商。</div>`;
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
    : `<div class="notice">还没有运行过检查</div>`;

  return card("运行状态", `
    <div class="stats">
      <div class="stat">今日输入 Token<b data-ov="input_tokens">${num(us.input_tokens)}</b></div>
      <div class="stat">今日输出 Token<b data-ov="output_tokens">${num(us.output_tokens)}</b></div>
      <div class="stat">今日收到<b data-ov="in_count">${num(st.in_count)}</b></div>
      <div class="stat">今日发出<b data-ov="out_count">${num(st.out_count)}</b></div>
    </div>
    ${kv([
      ["本次运行时长", `<span data-rt="uptime">${sec(rt.uptime_seconds)}</span>`],
      ["首次启动", clock(rt.first_run_at)],
      ["自首次启动", `<span data-rt="age">${sec(rt.age_seconds)}</span>`],
      ["启动次数", `<span data-ov="starts">${num(rt.starts)}</span>`],
      ["接入群", `<span data-ov="groups">${tf(`${(data.groups ?? []).length} 个`, String((data.groups ?? []).length))}</span>`],
      ["机器人", `<span data-ov="bots">${tf(`${num(data.bots)} 个`, num(data.bots))}</span>`],
      ["待处理备忘", `<span data-ov="memos">${num(data.memos)}</span>`],
    ])}
    <div class="toolbar">
      <button data-act="refresh">刷新</button>
      <button data-act="probe">探测模型</button>
      <button data-act="health">健康检查</button>
    </div>
    <div id="run-health">${healthRows}</div>
    <pre id="run-probe" hidden></pre>
  `);
}

// ---------- 群聊 ----------

function picker(bots: any[] = [], groups: any[] = []): string {
  if (!bots.length) return `<div class="notice warn">还没有机器人。先去「机器人」页添加一个。</div>`;
  const mine = groups.filter((g: any) => (g.bot_id || "default") === bot);
  if (!mine.length) return `<div class="notice warn">这个机器人还没有会话。把它拉进 QQ 群并 @ 它一次。</div>`;
  return `<div class="toolbar" style="margin:0;gap:8px">
    <label class="field" style="margin:0;flex:0 0 150px"><span>机器人</span>
      <select id="bot-select">${bots.map((b: any) => `<option value="${esc(b.id)}"${b.id === bot ? " selected" : ""}>${esc(b.name || b.id)}</option>`).join("")}</select></label>
    <label class="field" style="margin:0;flex:1 1 auto"><span>会话</span>
      <select id="group-select" style="width:100%">${mine.map((g: any) => {
        const v = g.session_id || g.group_id;
        const label = (g.note ? `${g.note} · ` : "") + (g.kind === "private" ? "单聊 " : "群聊 ") + String(g.group_id).slice(-6);
        return `<option value="${esc(v)}"${v === group ? " selected" : ""} data-raw>${esc(label)}</option>`;
      }).join("")}</select></label>
    <button data-act="group-note">${tf("改备注", "Rename")}</button>
  </div>`;
}

function bubble(m: any): string {
  const out = m.dir === "out";
  if (!out) {
    const who = m.sender_name || m.sender_id || "群友";
    const last4 = m.sender_id ? String(m.sender_id).slice(-4) : "";
    const tail = last4 && who !== last4 ? last4 : "";
    return `<div class="msg in">
      <div class="msg-head"><b>${esc(who)}</b><span class="mono">${esc(tail)}</span><span>${clock(m.ts)}</span></div>
      <div class="msg-text" data-raw>${esc(m.raw_text)}</div>
    </div>`;
  }
  if (m.status === "refused") {
    return `<div class="msg out refused">
      <div class="msg-head"><b>已拦截</b><span>${clock(m.ts)}</span></div>
      <div class="msg-text" data-raw>${esc(m.reason || tf("后处理拒绝", "Rejected by post-check"))}</div>
      <details><summary>原始输出</summary><pre>${esc(m.raw_text || "")}</pre></details>
    </div>`;
  }
  return `<div class="msg out">
    <div class="msg-head"><b>机器人</b><span>${clock(m.ts)}</span></div>
    <div class="msg-text" data-raw>${esc(m.post_text || m.raw_text)}</div>
    <details><summary>原始输出与后处理结果</summary>
      <div class="muted">原始输出</div><pre>${esc(m.raw_text || "")}</pre>
      <div class="muted">后处理结果</div><pre>${esc(m.post_text || "")}</pre>
    </details>
    ${m.turn_id ? `<div class="toolbar" style="margin-top:6px"><button data-act="turn-detail" data-turn="${esc(m.turn_id)}">${tf("查看这一轮", "View this turn")}</button></div>` : ""}
  </div>`;
}

function threadHtml(records: any[]): string {
  const recs = [...(records ?? [])];
  if (order === "desc") recs.reverse();
  return recs.map(bubble).join("") || `<div class="notice">这个群还没有消息。把机器人拉进群并 @ 它一次，对话就会出现在这里。</div>`;
}

async function renderGroups(): Promise<string> {
  const [allGroups, botList] = await Promise.all([
    req<any>("/api/groups").catch(() => ({ groups: [] })),
    req<any>("/api/bots").catch(() => ({ bots: [] })),
  ]);
  const gs = allGroups.groups ?? [];
  const bs = botList.bots ?? [];
  if (!bs.length) return card("会话", `${picker(bs, gs)}`);
  if (!bs.some((b: any) => b.id === bot)) bot = bs[0].id;
  const mine = gs.filter((g: any) => (g.bot_id || "default") === bot);
  if (!mine.some((g: any) => (g.session_id || g.group_id) === group)) {
    group = mine[0] ? (mine[0].session_id || mine[0].group_id) : "";
  }
  if (!group) return card("会话", `${picker(bs, gs)}`);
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
      <div class="msg-head"><b>${esc(e.role === "operator" ? "你" : "机器人")}</b><span>${clock(e.ts)}</span></div>
      <div class="msg-text" data-raw>${esc(e.text)}</div>
    </div>`).join("") || `<div class="notice">还没有人格。切到「改人格」，用一句话描述你想要的人设。</div>`;

  const blocked = (sc.filtered ?? []).map((f: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name mono" data-raw>${esc(f.sender_id)}</div>
      <div class="row-meta">${esc(f.level)} · ${f.until ? clock(f.until) : "永久"}</div>
    </div><button data-act="unblock" data-user="${esc(f.sender_id)}">解除限制</button></div>`).join("")
    || `<div class="notice">没有被拦截的群友。</div>`;
  const events = (sc.events ?? []).slice(-20).reverse().map((e: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name">${esc(e.kind)}</div>
      <div class="row-meta mono">${esc(e.sender_id || "")} ${esc(e.action || "")} ${esc(e.note || "")}</div>
    </div></div>`).join("") || `<div class="notice">最近没有安全事件。</div>`;

  const per = an || {};
  const statsHtml = kv([
    ["总轮次", num(per.turns)],
    ["通过", num(per.outcome?.pass)],
    ["改写", num(per.outcome?.replace)],
    ["拦截", num(per.outcome?.refuse)],
    ["通过率", per.pass_rate != null ? `${(per.pass_rate * 100).toFixed(1)}%` : "—"],
    ["拦截率", per.refuse_rate != null ? `${(per.refuse_rate * 100).toFixed(1)}%` : "—"],
    ["平均延迟", per.latency_ms?.avg ? `${per.latency_ms.avg} ms` : "—"],
    ["P95 延迟", per.latency_ms?.p95 ? `${per.latency_ms.p95} ms` : "—"],
  ]) + (per.by_model && Object.keys(per.by_model).length
    ? `<div class="muted" style="margin-top:10px">按模型</div>` + kv(Object.entries(per.by_model).map(([k, v]) => [k, num(v)]))
    : "");

  return card("会话", `${picker(bs, gs)}
    <div class="seg" style="margin-top:12px">
      <button data-sub="transcript" class="${subpane === "transcript" ? "on" : ""}">对话</button>
      <button data-sub="persona" class="${subpane === "persona" ? "on" : ""}">人格</button>
      <button data-sub="security" class="${subpane === "security" ? "on" : ""}">安全</button>
      <button data-sub="stats" class="${subpane === "stats" ? "on" : ""}">统计</button>
    </div>
    <div data-pane="transcript"${subpane === "transcript" ? "" : " hidden"}>
      <div class="toolbar">
        <button data-act="jump-latest">跳到最新</button>
        <button data-act="toggle-order">${order === "asc" ? "切换为倒序" : "切换为正序"}</button>
      </div>
      <div id="thread" data-live="thread">${transcript}</div>
    </div>
    <div data-pane="persona"${subpane === "persona" ? "" : " hidden"}>
      ${persona}
      <div class="toolbar" style="margin-top:14px">
        <button data-mode="edit" class="${mode === "edit" ? "primary" : ""}">改人格</button>
        <button data-mode="chat" class="${mode === "chat" ? "primary" : ""}">演练对话</button>
      </div>
      <label class="field"><span>${mode === "edit" ? "人格描述" : "模拟群友发言"}</span>
        <textarea id="turn-text" rows="3" placeholder="${mode === "edit" ? "例如：说话简短、爱吐槽、不说教" : "例如：今天上班好累"}"></textarea></label>
      <div class="toolbar"><button id="turn-send" class="primary">${mode === "edit" ? "写入人格" : "发送演练"}</button><span class="muted" id="turn-hint">${mode === "edit" ? "写入人格，不发布" : "演练，不发布"}</span></div>
      <pre id="turn-out" class="turn-out"></pre>
    </div>
    <div data-pane="security"${subpane === "security" ? "" : " hidden"}>
      <h3>手动封禁</h3>
      <label class="field"><span>群友 ID</span><input id="block-id" placeholder="sender_id"></label>
      <label class="field"><span>时长</span><select id="block-level">
        <option value="1">1 小时</option><option value="6">6 小时</option>
        <option value="24">24 小时</option><option value="0">永久</option></select></label>
      <div class="toolbar"><button data-act="block" class="danger">${tf("封禁", "Block")}</button></div>
      <h3>受限账号</h3>${blocked}<h3 style="margin-top:14px">最近事件</h3>${events}</div>
    <div data-pane="stats"${subpane === "stats" ? "" : " hidden"}>${statsHtml}</div>`);
}

// ---------- 机器人 ----------

function openDialog(title: string, body: string): void {
  const dlg = document.createElement("dialog");
  dlg.className = "dialog";
  dlg.innerHTML = `<h2>${title}<button class="dialog-close" data-act="dialog-close" aria-label="${tf("关闭", "Close")}">×</button></h2><div class="dialog-body">${body}</div>`;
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
      <div class="row-name"><span data-raw>${esc(b.name || b.id)}</span> ${b.enabled ? "" : '<span class="bad">（已停用）</span>'}</div>
      <div class="row-meta mono" data-raw>${esc(b.protocol)} · ${esc(b.app_id || "no app_id")} · ${b.active_message ? "主动消息开" : "仅被动"}</div>
    </div>
    <button data-act="bot-test" data-id="${esc(b.id)}" aria-label="测试机器人 ${esc(b.name || b.id)} 的连接">测试连接</button>
    <button data-act="bot-active" data-id="${esc(b.id)}" data-value="${b.active_message ? "0" : "1"}">${b.active_message ? "关闭主动消息" : "开启主动消息"}</button>
    <button data-act="bot-enabled" data-id="${esc(b.id)}" data-value="${b.enabled ? "0" : "1"}" aria-label="${b.enabled ? "停用机器人" : "启用机器人"} ${esc(b.name || b.id)}">${b.enabled ? "停用机器人" : "启用机器人"}</button>
    <button data-act="bot-edit" data-id="${esc(b.id)}" data-name="${esc(b.name || "")}" data-appid="${esc(b.app_id || "")}" data-env="${esc(b.secret_env || "")}" aria-label="编辑机器人 ${esc(b.name || b.id)}">编辑</button>
    <button class="danger" data-act="bot-delete" data-id="${esc(b.id)}" aria-label="删除机器人 ${esc(b.name || b.id)}">删除</button>
    </div>`).join("") || `<div class="notice">还没有机器人。用上面的「添加机器人」开始。</div>`;

  const listCard = card("已接入的机器人", `
    <div class="toolbar"><button data-act="bot-new" class="primary">添加机器人</button></div>
    ${rows}
    <div id="bot-out" class="notice" hidden style="margin-top:10px"></div>`);
  return listCard;
}
let editingBot: any = null;

function botFormHtml(): string {
  const e = editingBot ?? {};
  const ro = editingBot ? " readonly" : "";
  return `<div class="form-grid">
      <label class="field"><span>机器人 ID</span><input id="nb-id" value="${esc(e.id ?? "")}" placeholder="bot_1"${ro}><small>只用小写字母、数字和 - _${editingBot ? "，创建后不能改" : ""}</small></label>
      <label class="field"><span>显示名</span><input id="nb-name" value="${esc(e.name ?? "")}" placeholder="群里显示的名字，如 小助手"></label>
      <label class="field"><span>协议</span><select id="nb-protocol">
        <option value="qq_official"${(e.protocol ?? "qq_official") === "qq_official" ? " selected" : ""}>QQ 官方</option>
        <option value="onebot_v11"${e.protocol === "onebot_v11" ? " selected" : ""}>OneBot v11</option>
      </select></label>
      <label class="field"><span>App ID</span><input id="nb-appid" value="${esc(e.app_id ?? "")}"><small>QQ 开放平台的机器人 AppID</small></label>
      <label class="field"><span>App Secret</span><input id="nb-secret" type="password" placeholder="${editingBot ? "留空则不改" : ""}"><small>留空则从下面填的环境变量读取</small></label>
      <label class="field"><span>环境变量名</span><input id="nb-env" value="${esc(e.secret_env ?? "")}" placeholder="QQ_APP_SECRET_BOT_1"><small>服务器上存 Secret 的变量名</small></label>
    </div>
    <div class="toolbar"><button id="bot-add" class="primary">${editingBot ? "保存修改" : "添加"}</button><button data-act="bot-cancel">取消</button></div>`;
}

// ---------- 规则 ----------

async function renderProviders(): Promise<string> {
  const data = await req<{ providers: any[] }>("/api/providers");
  const rows = (data.providers || []).length ? data.providers.map(p => `
    <div class="row">
      <div class="row-main">
        <b>${esc(p.name || p.id)}</b>
        <div class="row-meta">${esc(p.id)} · ${esc(p.base_url || "默认接口")} · ${p.has_api_key ? "已配置密钥" : "未配置密钥"}${p.builtin ? " · 内置" : ""}</div>
      </div>
      <button data-act="pv-test" data-id="${esc(p.id)}">测试连接</button>
      <button data-act="pv-models" data-id="${esc(p.id)}">模型列表</button>
      ${p.builtin ? "" : `<button data-act="pv-del" data-id="${esc(p.id)}" class="danger">删除</button>`}
    </div>`).join("") : `<div class="notice">${tf("还没有供应商。用下面的表单添加第一个。", "No providers yet. Add the first one below.")}</div>`;
  return card(tf("AI 供应商", "AI providers"), `
    <div class="toolbar"><button id="pv-new">${tf("添加供应商", "Add provider")}</button></div>
    ${rows}
    <div class="toolbar"><button data-act="models-refresh">${tf("刷新全部模型列表", "Refresh all model lists")}</button></div>
    <div class="toolbar"><button data-act="qq-cap">${tf("QQ 官方能力", "QQ official capabilities")}</button></div>
    <div id="provider-out" class="output"></div>
    <dialog id="provider-dialog" class="dialog">
      <h2>${tf("添加供应商", "Add provider")}<button class="dialog-close" data-act="provider-dialog-close" aria-label="${tf("关闭", "Close")}">×</button></h2>
      <div class="dialog-body"><div class="form-grid">
        <label class="field"><span>Provider ID</span><input id="pv-id" placeholder="deepseek"></label>
        <label class="field"><span>${tf("显示名", "Name")}</span><input id="pv-name" placeholder="DeepSeek"></label>
        <label class="field"><span>Base URL</span><input id="pv-base" placeholder="https://api.example.com/v1"></label>
        <label class="field"><span>API Key</span><input id="pv-key" type="password" placeholder="${tf("留空则读取环境变量", "Leave blank to use env")}"></label>
        <label class="field"><span>Key 环境变量名</span><input id="pv-env" placeholder="PROVIDER_API_KEY"></label>
      </div>
      <div class="toolbar"><button id="pv-save" class="primary">${tf("保存供应商", "Save provider")}</button><button data-act="provider-dialog-close">${tf("取消", "Cancel")}</button></div></div>
    </dialog>`);
}

async function renderRules(): Promise<string> {
  const [settings, memos, modelData] = await Promise.all([
    req<any>("/api/settings"),
    req<any>("/api/memos").catch(() => ({ memos: [] })),
    req<any>("/api/models?provider=all").catch(() => ({ providers: [] })),
  ]);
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
    <button data-act="memo-approve" data-memo="${esc(m.memo_id || m.id)}" data-bot="${esc(m.bot_id || "default")}" data-group="${esc(m.group_id)}" data-suggested="${esc(m.suggested || "")}">写入人格</button>
    <button data-act="memo-reject" data-memo="${esc(m.memo_id || m.id)}" data-bot="${esc(m.bot_id || "default")}" data-group="${esc(m.group_id)}">驳回备忘</button>
    <button data-act="memo-read" data-memo="${esc(m.memo_id || m.id)}" data-bot="${esc(m.bot_id || "default")}" data-group="${esc(m.group_id)}">标为已读</button>
    </div>`).join("") || `<div class="notice">没有待处理的备忘。后处理发现某个问题会反复出现时，会在这里等你决定。</div>`;

  const fields: any[] = settings.fields ?? [];
  const byGroup = (g: string) => fields.filter((x) => x.group === g);

  const SOURCE: Record<string, string> = {
    override: "界面覆盖", env: "环境变量", default: "默认值",
  };

  const fieldRow = (x: any): string => {
    const badge = `<span class="src src-${x.source}">${SOURCE[x.source] ?? x.source}</span>`;
    const restart = x.restart ? `<span class="src src-restart">需重启</span>` : "";
    const unit = x.unit ? `<span class="unit">${esc(x.unit)}</span>` : "";
    const reset = x.source === "override"
      ? `<button class="link" data-act="field-reset" data-key="${esc(x.key)}">恢复默认</button>` : "";
    const control = x.enum
      ? `<select data-key="${esc(x.key)}">${x.enum.map((v: string) =>
          `<option value="${esc(v)}"${String(x.value) === v ? " selected" : ""}>${esc(v)}</option>`).join("")}</select>`
      : `<input data-key="${esc(x.key)}" value="${esc(x.value ?? "")}"${/model|vision/.test(x.key) ? ' list="model-options"' : ""}>`;
    return `<label class="field" data-field="${esc(x.key)}">
      <span>${esc(x.label)} ${badge}${restart}${reset}</span>
      <div class="with-unit">${control}${unit}</div>
      ${x.help ? `<small>${esc(x.help)}</small>` : ""}
    </label>`;
  };

  const groupCard = (title: string, g: string, extra = ""): string => {
    const rows = byGroup(g);
    if (!rows.length && !extra) return "";
    return card(title, `<div class="form-grid">${rows.map(fieldRow).join("")}</div>${extra}`);
  };

  const passwordCard = card("安全与权限", `
    <div class="kv">
      <div><span>编辑口令</span><b>${settings.has_password ? "已设置" : "未设置"}</b></div>
      <div><span>接口密钥</span><b>${settings.has_api_key ? "已配置" : "未配置"}</b></div>
    </div>
    ${settings.has_password ? "" : `<div class="notice warn" style="margin-top:10px">还没有设置编辑口令：任何能打开这个页面的人都可以改人格、改提示词。在服务器的环境变量 <span class="mono">NEWHUMAN_EDIT_PASSWORD</span> 里设置后重启服务。</div>`}`);

  return card("提示词", `
      <label class="field"><span>选择提示词</span><select id="prompt-name">
        <option value="main">主对话</option><option value="post">后处理</option><option value="edit">改人格</option>
      </select></label>
      <p class="muted">点「读取提示词」载入当前内容；保存会覆盖服务器上的版本。改这里的提示词不会改变机器人的人格。</p>
      <label class="field"><span>提示词内容</span>
      <textarea id="prompt-text" rows="12"></textarea></label>
      <div class="toolbar"><button id="prompt-load">读取提示词</button><button id="prompt-save" class="primary">保存提示词</button><button id="prompt-reset" class="danger">恢复默认提示词</button></div>`)
    + groupCard("模型与接口", "models",
        `<div class="toolbar"><button id="settings-save" class="primary">保存参数</button><button data-act="probe-model">测试模型连接</button></div><div id="settings-probe" class="output" hidden></div>`)
    + groupCard("记忆（滚动窗口）", "memory", `
        <p class="muted">每轮都会带上最近若干条对话，这是记忆的底座。开启向量检索后，还会额外找出更早的相似对话。</p>
        <div class="toolbar"><button data-act="memprobe">测试向量模型</button><button data-act="memrebuild">重建历史索引</button></div>`)
    + groupCard("会话行为", "chat",
        `<div class="toolbar"><button id="settings-save-2">保存参数</button></div>`)
    + passwordCard
    + card("运维", `<div id="ops-body" class="kv"><div><span>状态</span><b>点「加载运维信息」</b></div></div>
        <div class="toolbar"><button data-act="ops-load">加载运维信息</button><button data-act="logs-peek">查看最近日志</button>
          <button data-act="diagnostics">一键体检</button><button data-act="audit">变更历史</button>
          <button data-act="config-export">导出配置</button></div>
        <div class="toolbar"><button data-act="restart-web" class="danger">重启 Web 服务</button>
          <button data-act="restart-qq" class="danger">重启 QQ 服务</button></div>
        <pre id="ops-log" hidden></pre><div id="ops-extra" class="output" hidden></div>`)
    + card("待处理备忘", memoRows)
    + card("危险操作", `<div class="toolbar"><button class="danger" data-act="settings-reset-all">清除所有界面覆盖（回到环境变量）</button></div>`) + datalist;
}

// ---------- 说明 ----------

function renderDocs(): string {
  return card("说明", `<div class="doc">
    <p><b>主对话</b>：生成要发的话，并把这一轮写进人格。</p>
    <p><b>后处理</b>：审查候选，决定「通过」（原样发）、「改写」（改了再发）、「拦截」（不发）。</p>
    <p><b>演练对话</b>：走一遍完整流程，结果不发布。</p>
    <p><b>改人格</b>：修改人格，写进主对话，不经过后处理。</p>
    <p><b>被动 / 主动消息</b>：被动回复需要被 @，同一条消息只能回固定次数，过了时限就不再回；开通主动消息后不受限。</p>
    <p><b>防抖</b>：连续消息合并为一轮，避免逐句狂回。</p>
    <p><b>限流</b>：超频消息仍入库并进入上下文，只是不触发回复。</p>
    <p><b>拦截名单</b>：被拦截的人 30 分钟内不会被回复，再犯会锁定；可在「群聊 → 安全」里解除。</p>
    <p>群里的消息只会走演练流程，不会改动人格。发 <b>/help</b> 会先被拦截处理，不进对话。</p>
  </div>`);
}

// ---------- 路由 ----------

const NAV_LABEL: Record<ViewName, [string, string]> = {
  run: ["概览", "Overview"], groups: ["会话", "Chats"], bots: ["机器人", "Bots"], providers: ["供应商", "Providers"],
  rules: ["设置", "Settings"], docs: ["说明", "Guide"],
};

function nav(): void {
  $("nav").innerHTML = VIEWS.map(([id]) =>
    `<button data-nav="${id}" class="${id === view ? "on" : ""}">${tf(NAV_LABEL[id][0], NAV_LABEL[id][1])}</button>`).join("");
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
  return card(tf("需要编辑口令", "Edit password required"), `<p class="muted">${tf("这个控制台会读写机器人的人格、提示词和会话记录。输入服务器上配置的编辑口令后继续。", "This console reads and writes personas, prompts and chat history. Enter the edit password configured on the server to continue.")}</p>
    <label class="field"><span>${tf("编辑口令", "Edit password")}</span><input id="unlock-pw" type="password" autocomplete="current-password" placeholder="NEWHUMAN_EDIT_PASSWORD"></label>
    <div class="toolbar"><button id="unlock" class="primary">${tf("进入控制台", "Enter console")}</button></div>
    <div id="unlock-msg" class="notice bad" hidden></div>`);
}

function skeleton(): string {
  return `<section class="card"><h2>加载中</h2>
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
  const keepBottom = view === "groups" && subpane === "transcript" && nearBottom();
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
    if (keepBottom) scrollBottom();
    else if (keepY > 0) se.scrollTop = Math.min(keepY, se.scrollHeight);
  } catch (err) {
    if (gen !== renderGen) return;
    if (!cached) {
      host.innerHTML = card("没能加载这个页面", `<p>服务没有返回数据。先点「重试」；还是不行就到服务器上看 newhuman-web 的日志。</p>
        <div class="toolbar"><button data-act="refresh">重试</button></div>`);
    } else {
      toast(tf(`刷新失败：${(err as Error).message}`, `Refresh failed: ${(err as Error).message}`), true);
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
    overviewNumber("groups", tf(`${(data.groups ?? []).length} 个`, String((data.groups ?? []).length)));
    overviewNumber("bots", tf(`${num(data.bots)} 个`, num(data.bots)));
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
    let msg = tf(`服务没有正常响应（HTTP ${res.status}）。`, `Service did not respond (HTTP ${res.status}).`);
    try {
      const body = JSON.parse(await res.text());
      const d = body?.detail ?? body;
      if (typeof d === "string") msg = d;
      else if (body?.error?.message) msg = String(body.error.message);
    } catch { /* keep generic */ }
    if (res.status === 403) {
      const pw = window.prompt(tf("这一步需要编辑口令。请输入：", "This action needs the edit password:"));
      if (pw) { rememberPw(pw); toast(tf("已记住口令，请再试一次。", "Password saved — try again.")); }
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
  sel.innerHTML = `<option value="auto">自动</option><option value="zh">中文</option><option value="en">English</option>`;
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
  for (const [id] of VIEWS) if (id !== view) rest.push(id);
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

$("nav").addEventListener("click", (e) => {
  const el = (e.target as HTMLElement).closest<HTMLElement>("[data-nav]");
  if (!el) return;
  view = el.dataset.nav as ViewName;
  // 记住当前页，刷新后仍停在这里
  try { history.replaceState(null, "", "#/" + view); } catch { /* ignore */ }
  void render();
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
  const t = el.closest<HTMLElement>("[data-act],[data-sub],[data-mode]");

  // 子标签切换
  if (t?.dataset.sub) {
    subpane = (t.dataset.sub as typeof subpane) ?? "transcript";
    const host = $("view");
    host.querySelectorAll("[data-pane]").forEach((p) => {
      (p as HTMLElement).hidden = p.getAttribute("data-pane") !== t.dataset.sub;
    });
    host.querySelectorAll("[data-sub]").forEach((b) => b.classList.toggle("on", b === t));
    return;
  }

  // 模式切换
  if (t?.dataset.mode) {
    mode = t.dataset.mode as "chat" | "edit";
    const host = $("view");
    host.querySelectorAll("[data-mode]").forEach((b) => {
      b.classList.toggle("primary", (b as HTMLElement).dataset.mode === mode);
    });
    const ta = document.getElementById("turn-text") as HTMLTextAreaElement | null;
    if (ta) {
      ta.placeholder = mode === "edit" ? tf("描述想要的机器人人格", "Describe the persona you want") : tf("贴一句群友会说的话", "Paste a message a member might send");
      ta.focus();
    }
    const send = document.getElementById("turn-send");
    if (send) send.textContent = mode === "edit" ? tf("写入人格", "Save persona") : tf("发送演练", "Run rehearsal");
    const hint = document.getElementById("turn-hint");
    if (hint) hint.textContent = mode === "edit" ? tf("写入人格，不发布", "Saves persona, does not publish") : tf("演练，不发布", "Rehearsal, does not publish");
    const out = document.getElementById("turn-out");
    if (out) out.textContent = "";
    return;
  }

  try {
    // ---- data-act ----
    if (t?.dataset.act) {
      const act = t.dataset.act;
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
        t.textContent = order === "asc" ? tf("切换为倒序", "Newest first") : tf("切换为正序", "Oldest first");
        return;
      }
      if (act === "probe-model") {
        const box = document.getElementById("settings-probe");
        if (box) { box.hidden = false; box.textContent = tf("正在探测模型…", "Probing model…"); }
        const r = await post<any>("/api/health/probe");
        const msg = r.ok
          ? tf(`模型可用 · ${r.model ?? ""} · 回复：${(r.reply ?? "").slice(0, 60)}`, `Model OK · ${r.model ?? ""} · reply: ${(r.reply ?? "").slice(0, 60)}`)
          : tf(`模型没有响应：${r.error ?? "未知原因"}`, `Model did not respond: ${r.error ?? "unknown reason"}`);
        if (box) box.innerHTML = `<div class="notice ${r.ok ? "ok" : "bad"}">${esc(msg)}</div>`;
        else toast(msg, !r.ok);
        return;
      }
      if (act === "probe") {
        const box = $("run-probe");
        box.hidden = false; box.textContent = tf("正在探测模型…", "Probing model…");
        const r = await post<any>("/api/health/probe");
        box.textContent = r.ok ? tf(`模型可用 · ${r.model ?? ""} · 回复：${(r.reply ?? "").slice(0, 40)}`, `Model OK · ${r.model ?? ""} · reply: ${(r.reply ?? "").slice(0, 40)}`) : tf(`模型没有响应：${r.error ?? "未知原因"}。检查模型名和 API 地址后重试。`, `Model did not respond: ${r.error ?? "unknown reason"}. Check the model name and API base URL, then retry.`);
        return;
      }
      if (act === "health") {
        $("run-health").innerHTML = `<div class="notice">检查中…</div>`;
        const r = await req<any>("/api/health");
        const LABEL: Record<string, string> = { model_configured: "模型配置", edit_password: "编辑口令", bots: "机器人接入", api_key: "API 密钥" };
        const checks = Object.entries(r.checks ?? {}).map(([k, v]) =>
          `<div class="kv-row"><span class="muted">${esc(LABEL[k] ?? k)}</span><span class="${v ? "ok" : "bad"}">${v ? "通过" : "未通过"}</span></div>`).join("");
        const pr = r.process ?? {};
        const proc = Object.keys(pr).length ? kv([
          ["内存", `${pr.memory_mb ?? "—"} MB`], ["线程", num(pr.threads)],
          ["CPU 时间", `${pr.cpu_seconds ?? "—"} s`], ["磁盘占用", `${pr.disk_used_pct ?? "—"}%`],
          ["负载", Array.isArray(pr.load) ? pr.load.join(" / ") : "—"],
        ]) : "";
        $("run-health").innerHTML = checks + proc || `<div class="notice">无检查项</div>`;
        return;
      }
      if (act === "group-note") {
        const note = window.prompt(tf("这个群的备注名", "Note for this group"), "");
        if (note === null) return;
        await post(`/api/groups/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/note?note=${encodeURIComponent(note)}`);
        toast(tf("备注已保存", "Note saved")); viewCache.clear(); await render(true); return;
      }
      if (act === "block") {
        const sid = (document.getElementById("block-id") as HTMLInputElement | null)?.value.trim() || "";
        const hours = Number((document.getElementById("block-level") as HTMLSelectElement | null)?.value ?? "0");
        if (!sid) { toast(tf("先填群友 ID", "Enter a member ID first"), true); return; }
        await post(`/api/security/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/block?sender_id=${encodeURIComponent(sid)}&hours=${hours}`);
        toast(tf(`已封禁 ${sid}`, `Blocked ${sid}`)); viewCache.delete(view); await render(true); return;
      }
      if (act === "turn-detail") {
        const r = await req<any>(`/api/groups/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/turn/${encodeURIComponent(t.dataset.turn || "")}`);
        openDialog(tf("这一轮的完整过程", "Full trace of this turn"),
          `<pre style="max-height:60vh;overflow:auto">${esc(JSON.stringify(r.turn ?? r, null, 2))}</pre>`);
        return;
      }
      if (act === "diagnostics") {
        const box = $("ops-extra"); box.hidden = false;
        box.textContent = "正在体检…"; box.className = "output";
        const r = await req<any>("/api/diagnostics");
        box.innerHTML = diagnosticsHtml(r);
        return;
      }
      if (act === "audit") {
        const r = await req<any>("/api/settings/audit");
        openDialog(tf("配置变更历史", "Settings change history"),
          `<pre style="max-height:60vh;overflow:auto">${esc((r.events ?? []).map((e: any) => `${clock(e.ts)}  ${e.action ?? ""}  ${JSON.stringify(e.fields ?? {})}`).join("\n") || "还没有记录")}</pre>`);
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
        toast(tf("已导出（密钥已脱敏）", "Exported (secrets redacted)"));
        return;
      }
      if (act === "restart-web" || act === "restart-qq") {
        const unit = act === "restart-web" ? "newhuman-web" : "newhuman-qq";
        if (!window.confirm(tf(`重启 ${unit}？期间服务会短暂中断。`, `Restart ${unit}? The service will blip.`))) return;
        const r = await post<any>(`/api/ops/restart?unit=${encodeURIComponent(unit)}`);
        toast(tf(`${unit} 已重启`, `${unit} restarted`));
        return r;
      }
      if (act === "memo-read") {
        await post(`/api/memos/${encodeURIComponent(t.dataset.bot || "default")}/${encodeURIComponent(t.dataset.group || "")}/${encodeURIComponent(t.dataset.memo || "")}/read`);
        toast(tf("已标为已读", "Marked as read")); viewCache.delete(view); await render(true); return;
      }
      if (act === "models-refresh") {
        const box = document.getElementById("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">正在刷新所有模型列表…</div>`; }
        const r = await post<any>("/api/models/refresh");
        if (box) box.innerHTML = refreshModelsHtml(r);
        toast(tf("模型列表已刷新", "Model lists refreshed"));
        return;
      }
      if (act === "pv-test") {
        const pid = t.dataset.id || "default";
        const box = document.getElementById("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">正在测试 ${esc(pid)}…</div>`; }
        const r = await post<any>("/api/providers/" + encodeURIComponent(pid) + "/probe");
        if (box) box.innerHTML = r.ok
          ? `<div class="notice ok">${esc(pid)} 可用 · ${num(r.model_count ?? 0)} 个模型</div>`
          : `<div class="notice bad">${esc(pid)} 不可用：${esc(r.error || "未知原因")}</div>`;
        return;
      }
      if (act === "pv-del") {
        const pid = t.dataset.id || "";
        if (!pid || !window.confirm(tf("删除供应商 " + pid + "？", "Delete provider " + pid + "?"))) return;
        await req(`/api/providers/${encodeURIComponent(pid)}`, { method: "DELETE" });
        toast(tf("供应商已删除", "Provider deleted"));
        viewCache.delete("providers"); await render(true); return;
      }
      if (act === "pv-models") {
        const pid = t.dataset.id || "default";
        const box = document.getElementById("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">正在读取模型…</div>`; }
        try {
          const data = await req<{ models: any[] }>("/api/models?provider=" + encodeURIComponent(pid));
          if (box) box.innerHTML = modelListHtml(data.models);
        } catch (e) { if (box) box.innerHTML = `<div class="notice bad">${esc((e as Error).message)}</div>`; }
        return;
      }
      if (act === "qq-cap") {
        const box = document.getElementById("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">读取中…</div>`; }
        const d = await req<any>("/api/qq/capabilities");
        if (box) box.innerHTML = kv([
          ["协议", esc(d.protocol)],
          ["群内 @ 消息", d.group_at_messages ? "支持" : "不支持"],
          ["普通群消息", d.all_group_messages ? "支持" : "不支持"],
        ]) + `<div class="notice" style="margin-top:8px">${esc(d.note)}</div>`;
        return;
      }
      if (act === "unblock") {
        await post(`/api/security/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/unblock?sender_id=${encodeURIComponent(t.dataset.user || "")}`);
        toast(tf(`已解除对 ${t.dataset.user || "该用户"} 的限制，下一轮起恢复回复`, `Unblocked ${t.dataset.user || "this user"}; replies resume next turn`)); viewCache.delete(view); await render(true); return;
      }
      if (act === "bot-new") {
        editingBot = null;
        openDialog(tf("添加机器人", "Add a bot"), botFormHtml()); return;
      }
      if (act === "bot-edit") {
        editingBot = { id: el.dataset.id, name: el.dataset.name,
                       app_id: el.dataset.appid, secret_env: el.dataset.env };
        openDialog(tf("编辑机器人", "Edit bot"), botFormHtml()); return;
      }
      if (act === "bot-delete") {
        const id = el.dataset.id || "";
        if (!window.confirm(tf(`删除机器人「${id}」？\n\n默认只从列表移除。历史对话和向量索引会保留在磁盘上。`,
                               `Delete bot "${id}"?\n\nThis only removes it from the list; history and vectors stay on disk.`))) return;
        const purge = window.confirm(tf("同时删除这个机器人的全部历史数据和向量索引？\n\n此操作不可撤销。",
                                        "Also delete all of this bot's history and vectors?\n\nThis cannot be undone."));
        const r = await req<any>(`/api/bots/${encodeURIComponent(id)}?purge=${purge ? "true" : "false"}`, { method: "DELETE" });
        toast(r.ok ? tf("已删除机器人", "Bot deleted") : tf("删除失败", "Delete failed"), !r.ok);
        viewCache.delete("bots"); await render(true); return;
      }
      if (act === "provider-dialog-close") { (document.getElementById("provider-dialog") as HTMLDialogElement | null)?.close(); return; }
      if (act === "dialog-close") { (document.getElementById("app-dialog") as HTMLDialogElement | null)?.close(); return; }
      if (act === "bot-cancel") { (document.getElementById("app-dialog") as HTMLDialogElement | null)?.close(); return; }
      if (act === "bot-test") {
        const box = $("bot-out");
        box.hidden = false; box.textContent = tf("正在测试连接…", "Testing connection…");
        const r = await post<any>(`/api/bots/${encodeURIComponent(t.dataset.id || "")}/test`);
        box.textContent = r.ok ? tf(`凭据有效 · Token 有效期 ${r.expires_in ?? "?"} 秒`, `Credentials OK · token valid for ${r.expires_in ?? "?"}s`) : tf(`凭据没通过：${r.message || r.error || "未知原因"}。检查 App ID 和 Secret，并确认服务器能访问 QQ 开放平台。`, `Credentials rejected: ${r.message || r.error || "unknown reason"}. Check App ID and Secret, and that the server can reach the QQ open platform.`);
        return;
      }
      if (act === "bot-active" || act === "bot-enabled") {
        const k = act === "bot-active" ? "active" : "enabled";
        const id = t.dataset.id || "";
        if (k === "enabled" && t.dataset.value === "0") {
          if (!window.confirm(`停用机器人「${id}」？\n\n停用后它不再回复任何群消息，配置会保留。`)) return;
        }
        await post(`/api/bots/${encodeURIComponent(id)}/${k}?enabled=${t.dataset.value}`);
        await render(); return;
      }
      if (act === "memo-approve" || act === "memo-reject") {
        const tail = act === "memo-approve" ? "approve" : "reject";
        await post(`/api/memos/${encodeURIComponent(t.dataset.bot || "default")}/${encodeURIComponent(t.dataset.group || "")}/${encodeURIComponent(t.dataset.memo || "")}/${tail}`,
          tail === "approve" ? { suggested: t.dataset.suggested || "" } : undefined);
        toast(tail === "approve" ? tf("已写入人格", "Saved to persona") : tf("已驳回备忘", "Memo dismissed")); viewCache.delete(view); await render(true); return;
      }
      if (act === "field-reset") {
        const key = el.dataset.key || "";
        await req(`/api/settings/${encodeURIComponent(key)}`, { method: "DELETE" });
        toast(tf("已恢复该字段的默认值", "Field reset to default"));
        viewCache.delete("rules"); await render(true); return;
      }
      if (act === "settings-reset-all") {
        if (!window.confirm(tf("清除所有界面覆盖？\n\n所有在界面上改过的参数都会回到环境变量的值，需要重启服务才完全生效。",
                               "Clear all console overrides? Every value changed here returns to its env value; a restart is needed to fully apply."))) return;
        await post("/api/settings/reset");
        toast(tf("已清除全部覆盖，重启后完全生效", "Overrides cleared; restart to apply"));
        viewCache.delete("rules"); await render(true); return;
      }
      if (act === "memrebuild") {
        toast(tf("正在重建索引，请稍候…", "Rebuilding index…"));
        const r = await post<any>("/api/memory/rebuild");
        toast(r.ok ? tf(`已重建 ${r.indexed} 条${r.failed ? `，失败 ${r.failed} 条` : ""}`, `Rebuilt ${r.indexed}${r.failed ? `, ${r.failed} failed` : ""}`) : tf("重建失败", "Rebuild failed"), !r.ok);
        return;
      }
      if (act === "ops-load") {
        const box = document.getElementById("ops-body");
        if (box) box.innerHTML = `<div><span>状态</span><b>加载中…</b></div>`;
        const extra = document.getElementById("ops-extra");
        if (extra) { extra.hidden = true; extra.textContent = ""; }
        const [v, h, c] = await Promise.all([
          req<any>("/api/ops"), req<any>("/api/health"), req<any>("/api/crashes").catch(() => null),
        ]);
        const crash = c ? Object.entries(c).map(([u, s]: any) => `${u}: 崩溃 ${s.crashes} / 启动 ${s.starts}`).join("<br>") : "—";
        const checks = Object.entries(h.checks ?? {}).map(([k, ok]) => `${k}: ${ok ? "通过" : "未通过"}`).join("<br>");
        if (box) box.innerHTML = [
          `<div><span>版本</span><b>${esc(v.display)}</b></div>`,
          `<div><span>许可</span><b>${esc(v.license)}</b></div>`,
          `<div><span>自检</span><b>${checks}</b></div>`,
          `<div><span>稳定性</span><b>${crash}</b></div>`,
        ].join("");
        return;
      }
      if (act === "logs-peek") {
        const pre = document.getElementById("ops-log");
        if (pre) { pre.hidden = false; pre.textContent = "读取中…"; }
        const r = await req<any>("/api/logs?unit=newhuman-web&lines=40&level=all");
        if (pre) pre.textContent = (r.lines ?? []).join("\n") || "（没有日志）";
        return;
      }
      if (act === "memprobe") {
        const r = await post<any>("/api/memory/probe");
        toast(r.ok
          ? tf(`记忆检索可用 · ${r.model} · ${r.dim} 维 · 已索引 ${r.indexed ?? 0} 条，可召回 ${r.retrievable ?? 0} 条`,
               `Memory search OK · ${r.model} · ${r.dim} dims · ${r.indexed ?? 0} indexed, ${r.retrievable ?? 0} retrievable`)
          : tf(`记忆检索不可用：${r.error || "未知原因"}`, `Memory search unavailable: ${r.error || "unknown reason"}`), !r.ok);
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
      if (!pw) { if (msg) { msg.hidden = false; msg.textContent = "请输入口令。"; } return; }
      rememberPw(pw);
      try {
        await req("/api/health");
        toast(tf("已进入控制台", "Console unlocked"));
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
      if (!text) { toast(tf("先写一句要发送的内容", "Type a message first"), true); return; }
      const turnMode = mode;
      sending = true;
      if (ta) ta.value = "";
      const out = document.getElementById("turn-out");
      if (out) { out.hidden = false; out.textContent = ""; }
      const label = btn?.textContent ?? "";
      if (btn) { btn.disabled = true; btn.textContent = tf("处理中…", "Working…"); }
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
        if (again) { again.disabled = false; again.textContent = label || (turnMode === "edit" ? "写入人格" : "发送演练"); }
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
      try { await post("/api/providers", body); toast(tf("供应商已保存", "Provider saved")); (document.getElementById("provider-dialog") as HTMLDialogElement | null)?.close(); viewCache.clear(); await render(true); }
      catch (e) { toast((e as Error).message, true); }
      return;
    }
    if (id === "pv-del") {
      const pid = t!.dataset.id || "";
      if (!window.confirm(tf("删除供应商 " + pid + "？", "Delete provider " + pid + "?"))) return;
      try { await fetch("/api/providers/" + encodeURIComponent(pid), { method: "DELETE" }); viewCache.clear(); await render(true); }
      catch (e) { toast((e as Error).message, true); }
      return;
    }
    if (id === "models-refresh") {
      const r = await post<any>("/api/models/refresh");
      const box = document.getElementById("provider-out");
      if (box) { box.hidden = false; box.textContent = JSON.stringify(r.providers ?? r, null, 2); }
      toast(tf("模型列表已刷新", "Model lists refreshed"));
      return;
    }
    if (id === "pv-test") {
      const pid = el.dataset.id || "default";
      const r = await post<any>("/api/providers/" + encodeURIComponent(pid) + "/probe");
      toast(r.ok ? tf(`${pid} 可用 · ${r.model_count} 个模型`, `${pid} OK · ${r.model_count} models`) : tf(`不可用：${r.error}`, `Unavailable: ${r.error}`), !r.ok);
      return;
    }
    if (id === "pv-models") {
      const pid = t!.dataset.id || "default";
      const out = $("provider-out");
      out.textContent = tf("正在读取模型…", "Loading models…");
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
        toast(tf("当前内容属于另一份提示词，请先点「读取提示词」。", "This content belongs to another prompt. Click Load first."), true); return;
      }
      const ok = window.confirm(`保存提示词？\n\n这会替换服务器上的「${({ main: "主对话", post: "后处理", edit: "改人格" } as Record<string, string>)[name] ?? name}」提示词，下一轮起生效。\n机器人的人格不受影响——人格在「群聊 → 人格」里改。`);
      if (!ok) return;
      await post(`/api/prompts/${name}`, { text });
      toast(tf("已保存提示词（人格未改动）", "Prompt saved (persona unchanged)")); return;
    }
    if (id === "prompt-reset") {
      const name = ($("prompt-name") as HTMLSelectElement).value;
      const label = ({ main: "主对话", post: "后处理", edit: "改人格" } as Record<string, string>)[name] ?? name;
      if (!window.confirm(`把「${label}」提示词恢复为默认？\n\n你改过的内容会丢失，无法撤销。`)) return;
      await post(`/api/prompts/${name}/reset`);
      const r = await req<any>(`/api/prompts/${name}`);
      ($("prompt-text") as HTMLTextAreaElement).value = r.text ?? "";
      toast(tf("已恢复默认提示词", "Reset to default prompt")); return;
    }
    if (id === "settings-save" || id === "settings-save-2") {
      const saveBtns = document.querySelectorAll<HTMLButtonElement>("#settings-save, #settings-save-2");
      const oldLabels = Array.from(saveBtns).map((b) => b.textContent ?? "");
      saveBtns.forEach((b) => { b.disabled = true; b.textContent = tf("保存中…", "Saving…"); });
      const payload: Record<string, unknown> = {};
      document.querySelectorAll<HTMLInputElement | HTMLSelectElement>("[data-key]").forEach((el) => {
        const raw = el.value.trim();
        if (raw === "") return;
        payload[el.dataset.key as string] = raw;
      });
      const r = await post<any>("/api/settings", payload);
      if (Array.isArray(r.ignored) && r.ignored.length) {
        toast(tf(`以下字段未保存：${r.ignored.join("、")}`, `Not saved: ${r.ignored.join(", ")}`), true); return;
      }
      toast(r.restart_required && r.restart_required.length
        ? tf("已保存。以下参数要重启服务才生效：systemctl restart newhuman-web", "Saved. These apply after a restart: systemctl restart newhuman-web")
        : tf("参数已保存", "Settings saved"));
      saveBtns.forEach((b, i) => { b.disabled = false; b.textContent = oldLabels[i] || "保存参数"; });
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
      if (r.ok) { toast(tf("机器人已添加", "Bot added")); (document.getElementById("app-dialog") as HTMLDialogElement | null)?.close(); viewCache.delete("bots"); await render(true); } else toast(tf(`没能添加机器人：${r.error || "未知原因"}。检查机器人 ID 是否重复、App ID 是否填写。`, `Could not add the bot: ${r.error || "unknown reason"}. Check that the Bot ID is unique and the App ID is filled in.`), true); return;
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


