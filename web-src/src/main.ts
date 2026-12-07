// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

// Minimal WebUI. One file. No framework. No clever abstractions.
// Goal: operate every implemented backend endpoint reliably.

type Json = Record<string, any>;

const $ = <T extends HTMLElement = HTMLElement>(id: string): T => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`missing #${id}`);
  return el as T;
};

const esc = (v: unknown): string =>
  String(v ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" })[c] ?? c,
  );

const plain = (v: unknown): string => String(v ?? "");
const fmt = (n: unknown): string => Number(n ?? 0).toLocaleString("en-US");
const clock = (ts: number): string => new Date(ts * 1000).toLocaleTimeString("zh-CN", { hour12: false });
const day = (ts: number): string => new Date(ts * 1000).toLocaleDateString("zh-CN");

async function req<T = Json>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { cache: "no-store", ...init });
  const text = await res.text();
  if (!res.ok) throw new Error(text.slice(0, 200) || `HTTP ${res.status}`);
  try { return JSON.parse(text) as T; } catch { return text as unknown as T; }
}

function toast(msg: string, bad = false): void {
  const box = $("toast");
  const el = document.createElement("div");
  el.textContent = msg;
  if (bad) el.style.background = "#b42318";
  box.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

function card(title: string, body: string): string {
  return `<section class="card"><h2>${esc(title)}</h2>${body}</section>`;
}

type ViewName = "run" | "groups" | "bots" | "rules" | "docs";
const VIEWS: Array<[ViewName, string]> = [
  ["run", "运行"], ["groups", "群聊"], ["bots", "机器人"], ["rules", "规则"], ["docs", "说明"],
];
let view: ViewName = "run";
let bot = "default";
let group = "";
let personaMode: "chat" | "edit" = "chat";
let lastOverview: any = null;

function nav(): void {
  $("nav").innerHTML = VIEWS.map(([id, label]) =>
    `<button data-nav="${id}" class="${id === view ? "on" : ""}">${label}</button>`).join("");
}

async function overview(): Promise<any> {
  const data = await req<any>("/api/overview");
  lastOverview = data;
  if (!group && data.groups?.[0]) {
    bot = data.groups[0].bot_id || "default";
    group = data.groups[0].group_id;
  }
  return data;
}

function renderOverview(data: any): string {
  const s = data.stats ?? {};
  const health = s.health ?? {};
  return card("运行状态", `<div class="stats">
    <div class="stat">输入 token<b>${fmt(s.input_tokens)}</b></div>
    <div class="stat">输出 token<b>${fmt(s.output_tokens)}</b></div>
    <div class="stat">消息返回<b>${fmt(s.out_count)}</b></div>
    <div class="stat">群聊接入<b>${fmt((data.groups ?? []).length)}</b></div>
  </div>
  <div class="toolbar" style="margin-top:12px">
    <button data-act="refresh">刷新</button>
    <button data-act="probe">探测模型</button>
    <button data-act="health">健康检查</button>
  </div>
  <pre id="run-out">${esc(JSON.stringify(health, null, 2))}</pre>`);
}

async function renderRun(): Promise<string> {
  const data = await overview();
  return renderOverview(data);
}

function groupPicker(): string {
  const groups = lastOverview?.groups ?? [];
  if (!groups.length) return `<div class="notice warn">还没有群。让机器人进群并 @ 它一次。</div>`;
  return `<label class="field"><span>群</span><select id="group-select">
    ${groups.map((g: any) => {
      const v = `${g.bot_id || "default"}|${g.group_id}`;
      const sel = v === `${bot}|${group}` ? " selected" : "";
      return `<option value="${esc(v)}"${sel}>${esc(g.note || g.group_id)}</option>`;
    }).join("")}
  </select></label>`;
}

function msgHtml(m: any): string {
  const isOut = m.dir === "out";
  const refused = m.status === "refused";
  const text = isOut ? (refused ? (m.reason || "未发送") : (m.post_text || m.raw_text)) : m.raw_text;
  const cls = isOut ? (refused ? "msg out refused" : "msg out") : "msg in";
  const who = isOut ? "机器人" : (m.sender_name || m.sender_id || "群友");
  const tail = !isOut && m.sender_id ? ` · ${esc(String(m.sender_id).slice(-4))}` : "";
  return `<div class="${cls}">
    <div class="msg-head"><b>${esc(who)}</b><span>${tail}</span><span>${clock(m.ts)}</span></div>
    <div class="msg-text">${esc(plain(text))}</div>
    ${isOut ? `<details><summary>原始输出 / 后处理详情</summary>
      <pre>${esc(plain(m.raw_text))}</pre>
      <pre>${esc(plain(JSON.stringify({status: m.status, category: m.category, reason: m.reason}, null, 2)))}</pre>
    </details>` : ""}
  </div>`;
}

async function renderGroups(): Promise<string> {
  await overview();
  if (!group) return card("群聊", `<div class="notice warn">还没有群记录。</div>`);
  const gid = encodeURIComponent(group);
  const bid = encodeURIComponent(bot);
  const messages = await req<any>(`/api/groups/${bid}/${gid}/messages?limit=200`);
  const dialogue = await req<any>(`/api/dialogue/${bid}/${gid}?limit=100`);
  const sec = await req<any>(`/api/security/${bid}/${gid}`);
  const an = await req<any>(`/api/analytics/${bid}/${gid}`);

  const transcript = (messages.records ?? []).map(msgHtml).join("");
  const persona = (dialogue.entries ?? []).map((e: any) =>
    `<div class="msg"><div class="msg-head"><b>${esc(e.role)}</b><span>${clock(e.ts)}</span></div><div class="msg-text">${esc(plain(e.text))}</div></div>`).join("");
  const blocked = (sec.filtered ?? []).map((f: any) =>
    `<div class="row"><div class="row-main"><div class="row-name mono">${esc(f.sender_id)}</div><div class="row-meta">${esc(f.level)}</div></div><button data-act="unblock" data-user="${esc(f.sender_id)}">解除</button></div>`).join("") || `<div class="notice">没有限制账号</div>`;
  const events = (sec.events ?? []).slice(-20).map((e: any) =>
    `<div class="row"><div class="row-main"><div class="row-name">${esc(e.kind)}</div><div class="row-meta">${esc(e.sender_id || "")} ${esc(e.action || "")} ${esc(e.note || "")}</div></div></div>`).join("") || `<div class="notice">没有安全事件</div>`;

  return card("群聊", `${groupPicker()}
    <div class="seg" style="margin-top:12px">
      <button data-sub="transcript" class="on">对话</button>
      <button data-sub="persona">人格</button>
      <button data-sub="security">安全</button>
      <button data-sub="stats">统计</button>
    </div>
    <div id="group-body">
      <div data-pane="transcript">${transcript || `<div class="notice">暂无消息</div>`}</div>
      <div data-pane="persona" hidden>
        ${persona || `<div class="notice">还没有人格记录。切到 EDIT 说第一句话。</div>`}
        <div class="toolbar" style="margin-top:12px">
          <button data-mode="chat" class="${personaMode === "chat" ? "primary" : ""}">CHAT 演练</button>
          <button data-mode="edit" class="${personaMode === "edit" ? "primary" : ""}">EDIT 改人格</button>
        </div>
        <textarea id="turn-text" placeholder="${personaMode === "edit" ? "描述你想要的机器人人格" : "贴一句群友会说的话"}"></textarea>
        <div class="toolbar"><button id="turn-send" class="primary">发送</button></div>
        <pre id="turn-out"></pre>
      </div>
      <div data-pane="security" hidden>${blocked}${events}</div>
      <div data-pane="stats" hidden><pre>${esc(JSON.stringify(an, null, 2))}</pre></div>
    </div>`);
}

async function renderBots(): Promise<string> {
  const data = await req<any>("/api/bots");
  const rows = (data.bots ?? []).map((b: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name">${esc(b.name || b.id)}</div>
      <div class="row-meta mono">${esc(b.protocol)} · ${esc(b.app_id || "no app_id")} · ${b.active_message ? "主动消息开" : "被动消息"}</div>
    </div>
    <button data-act="bot-test" data-id="${esc(b.id)}">测试</button>
    <button data-act="bot-active" data-id="${esc(b.id)}" data-value="${b.active_message ? "0" : "1"}">${b.active_message ? "关主动" : "开主动"}</button>
    <button data-act="bot-enabled" data-id="${esc(b.id)}" data-value="${b.enabled ? "0" : "1"}">${b.enabled ? "停用" : "启用"}</button>
    </div>`).join("") || `<div class="notice">还没有机器人</div>`;

  return card("机器人", `${rows}
    <h2 style="margin-top:18px">添加机器人</h2>
    <div class="form-grid">
      <label class="field"><span>标识</span><input id="nb-id" placeholder="bot_1"></label>
      <label class="field"><span>名称</span><input id="nb-name" placeholder="可选"></label>
      <label class="field"><span>协议</span><select id="nb-protocol"><option value="qq_official">QQ 官方</option><option value="onebot_v11">OneBot v11</option></select></label>
      <label class="field"><span>app_id</span><input id="nb-appid"></label>
      <label class="field"><span>app_secret</span><input id="nb-secret" type="password"></label>
      <label class="field"><span>环境变量名</span><input id="nb-env" placeholder="QQ_APP_SECRET_BOT_1"></label>
    </div>
    <div class="toolbar"><button id="bot-add" class="primary">添加</button><button id="bots-refresh">刷新</button></div>
    <pre id="bot-out"></pre>`);
}

async function renderRules(): Promise<string> {
  const settings = await req<any>("/api/settings");
  const memos = await req<any>("/api/memos");
  const memoRows = (memos.memos ?? []).map((m: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name">${esc(m.reason || m.category || m.id)}</div>
      <div class="row-meta">${esc(m.group_id)} · ${esc(m.suggested || m.suggestion || "")}</div>
    </div>
    <button data-act="memo-approve" data-memo="${esc(m.id)}" data-bot="${esc(m.bot_id || "default")}" data-group="${esc(m.group_id)}">批准</button>
    <button data-act="memo-reject" data-memo="${esc(m.id)}" data-bot="${esc(m.bot_id || "default")}" data-group="${esc(m.group_id)}">驳回</button>
    </div>`).join("") || `<div class="notice">没有待处理备忘</div>`;

  const input = (label: string, id: string, value: any, hint = ""): string =>
    `<label class="field"><span>${esc(label)}</span><input id="${id}" value="${esc(value ?? "")}"><small>${esc(hint)}</small></label>`;

  return card("提示词", `<label class="field"><span>提示词</span>
      <select id="prompt-name"><option value="main">主对话</option><option value="post">后处理</option><option value="edit">编辑</option></select></label>
      <textarea id="prompt-text" rows="12"></textarea>
      <div class="toolbar"><button id="prompt-load">加载</button><button id="prompt-save" class="primary">保存</button><button id="prompt-reset">恢复默认</button></div>`)
    + card("运行参数", `<div class="form-grid">
      ${input("主对话模型", "s-main-model", settings.main_model)}
      ${input("后处理模型", "s-post-model", settings.post_model)}
      ${input("编辑模型", "s-edit-model", settings.edit_model)}
      ${input("主对话 token", "s-max-main", settings.max_tokens?.main)}
      ${input("后处理 token", "s-max-post", settings.max_tokens?.post)}
      ${input("防抖秒数", "s-debounce", settings.debounce)}
      ${input("向量模型", "s-embed-model", settings.embed_model, "留空则只用窗口")}
      ${input("记忆模式", "s-memory-mode", settings.memory_mode, "auto / vector / window / off")}
    </div><div class="toolbar"><button id="settings-save" class="primary">保存参数</button></div>`)
    + card("备忘", memoRows);
}

function renderDocs(): string {
  return card("说明", `<pre>${esc(`NewHuman v0.3.0\n\n主对话：生成候选发言\n后处理：审查、润色、决定发布\nCHAT：演练，不发布\nEDIT：改人格，写进主对话\n\n群聊消息默认进入 chat_mode，不能改人格。\n/help 在上下文之前处理。`)}</pre>`);
}

async function render(): Promise<void> {
  nav();
  try {
    if (view === "run") $("view").innerHTML = await renderRun();
    else if (view === "groups") $("view").innerHTML = await renderGroups();
    else if (view === "bots") $("view").innerHTML = await renderBots();
    else if (view === "rules") $("view").innerHTML = await renderRules();
    else $("view").innerHTML = renderDocs();
  } catch (err) {
    $("view").innerHTML = card("错误", `<pre>${esc((err as Error).message)}</pre><button data-act="refresh">重试</button>`);
  }
}

async function streamTurn(text: string): Promise<void> {
  const out = $("turn-out");
  out.textContent = "";
  const res = await fetch(`/api/groups/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, mode: personaMode }),
  });
  if (!res.body) throw new Error("stream unavailable");
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() ?? "";
    for (const chunk of chunks) {
      const line = chunk.split("\n").find((l) => l.startsWith("data: "));
      if (!line) continue;
      try {
        const ev = JSON.parse(line.slice(6));
        if (ev.type === "delta") out.textContent += ev.text ?? "";
        if (ev.type === "final") out.textContent += `\n\n[${ev.decision}] ${ev.final_text || ev.reason || ""}`;
      } catch { /* ignore */ }
    }
  }
}

$("nav").addEventListener("click", (ev) => {
  const el = (ev.target as HTMLElement).closest<HTMLButtonElement>("[data-nav]");
  if (!el) return;
  view = el.dataset.nav as ViewName;
  void render();
});

$("view").addEventListener("change", (ev) => {
  const el = ev.target as HTMLSelectElement;
  if (el.id === "group-select") {
    const [b, g] = el.value.split("|");
    bot = b || "default"; group = g || "";
    void render();
  }
});

$("view").addEventListener("click", async (ev) => {
  const t = ev.target as HTMLElement;
  const act = t.closest<HTMLElement>("[data-act]");
  if (act) {
    const name = act.dataset.act;
    try {
      if (name === "refresh") await render();
      else if (name === "probe") $("run-out").textContent = JSON.stringify(await req("/api/model/probe"), null, 2);
      else if (name === "health") $("run-out").textContent = JSON.stringify(await req("/api/health"), null, 2);
      else if (name === "unblock") { await req(`/api/security/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/unblock?user=${encodeURIComponent(act.dataset.user || "")}`, { method: "POST" }); await render(); }
      else if (name === "bot-test") $("bot-out").textContent = JSON.stringify(await req(`/api/bots/${encodeURIComponent(act.dataset.id || "")}/test`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }), null, 2);
      else if (name === "bot-active") { await req(`/api/bots/${encodeURIComponent(act.dataset.id || "")}/active?enabled=${act.dataset.value}`, { method: "POST" }); await render(); }
      else if (name === "bot-enabled") { await req(`/api/bots/${encodeURIComponent(act.dataset.id || "")}/enabled?enabled=${act.dataset.value}`, { method: "POST" }); await render(); }
      else if (name === "memo-approve") { await req(`/api/memos/${encodeURIComponent(act.dataset.bot || "default")}/${encodeURIComponent(act.dataset.group || "")}/${encodeURIComponent(act.dataset.memo || "")}/approve`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ suggested: "请按此规则调整。" }) }); await render(); }
      else if (name === "memo-reject") { await req(`/api/memos/${encodeURIComponent(act.dataset.bot || "default")}/${encodeURIComponent(act.dataset.group || "")}/${encodeURIComponent(act.dataset.memo || "")}/reject`, { method: "POST" }); await render(); }
    } catch (err) { toast((err as Error).message, true); }
    return;
  }

  const sub = t.closest<HTMLElement>("[data-sub]");
  if (sub) {
    document.querySelectorAll("[data-pane]").forEach((p) => (p as HTMLElement).hidden = p.getAttribute("data-pane") !== sub.dataset.sub);
    document.querySelectorAll("[data-sub]").forEach((b) => b.classList.toggle("on", b === sub));
    return;
  }

  const mode = t.closest<HTMLElement>("[data-mode]");
  if (mode) {
    personaMode = mode.dataset.mode as "chat" | "edit";
    await render();
    return;
  }

  if (t.id === "turn-send") {
    const text = $<HTMLTextAreaElement>("turn-text").value.trim();
    if (!text) return toast("请输入内容", true);
    try { await streamTurn(text); } catch (err) { toast((err as Error).message, true); }
    return;
  }
  if (t.id === "prompt-load") {
    const name = $<HTMLSelectElement>("prompt-name").value;
    const data = await req<any>(`/api/prompts/${name}`);
    $<HTMLTextAreaElement>("prompt-text").value = data.text || "";
    return;
  }
  if (t.id === "prompt-save") {
    const name = $<HTMLSelectElement>("prompt-name").value;
    const text = $<HTMLTextAreaElement>("prompt-text").value;
    await req(`/api/prompts/${name}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
    toast("已保存");
    return;
  }
  if (t.id === "prompt-reset") {
    const name = $<HTMLSelectElement>("prompt-name").value;
    await req(`/api/prompts/${name}/reset`, { method: "POST" });
    toast("已恢复");
    return;
  }
  if (t.id === "settings-save") {
    const val = (id: string) => $<HTMLInputElement>(id).value.trim();
    await req("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
      main_model: val("s-main-model"), post_model: val("s-post-model"), edit_model: val("s-edit-model"),
      max_tokens_main: Number(val("s-max-main")), max_tokens_post: Number(val("s-max-post")),
      debounce_seconds: Number(val("s-debounce")), embed_model: val("s-embed-model"), memory_mode: val("s-memory-mode"),
    }) });
    toast("已保存");
    return;
  }
  if (t.id === "bot-add") {
    const body = {
      id: $<HTMLInputElement>("nb-id").value.trim(), name: $<HTMLInputElement>("nb-name").value.trim(),
      protocol: $<HTMLSelectElement>("nb-protocol").value, app_id: $<HTMLInputElement>("nb-appid").value.trim(),
      app_secret: $<HTMLInputElement>("nb-secret").value.trim(), secret_env: $<HTMLInputElement>("nb-env").value.trim(),
    };
    await req("/api/bots", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    toast("已添加"); await render();
    return;
  }
  if (t.id === "bots-refresh") await render();
});

void render();
