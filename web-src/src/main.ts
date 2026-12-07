// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

// Minimal WebUI. One file, no framework.
// Every panel reads a real endpoint and renders it as readable rows, never raw JSON.

type Json = Record<string, any>;
type ViewName = "run" | "groups" | "bots" | "rules" | "docs";

const VIEWS: Array<[ViewName, string]> = [
  ["run", "运行"], ["groups", "群聊"], ["bots", "机器人"], ["rules", "规则"], ["docs", "说明"],
];

let view: ViewName = "run";
let bot = "default";
let group = "";
let mode: "chat" | "edit" = "chat";
let order: "asc" | "desc" = "asc";
let ov: any = null;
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

const num = (n: unknown): string => Number(n ?? 0).toLocaleString("en-US");
const sec = (s: unknown): string => {
  const v = Number(s ?? 0);
  if (v < 60) return `${v} 秒`;
  if (v < 3600) return `${Math.floor(v / 60)} 分 ${v % 60} 秒`;
  if (v < 86400) return `${Math.floor(v / 3600)} 时 ${Math.floor((v % 3600) / 60)} 分`;
  return `${Math.floor(v / 86400)} 天 ${Math.floor((v % 86400) / 3600)} 时`;
};
const clock = (ts: number): string => ts ? new Date(ts * 1000).toLocaleString("zh-CN", { hour12: false }) : "—";

async function req<T = Json>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { cache: "no-store", ...init });
  const text = await res.text();
  if (!res.ok) throw new Error(text.slice(0, 200) || `HTTP ${res.status}`);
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

// ---------- 运行 ----------

function renderRun(data: any): string {
  const st = data.stats ?? {};
  const us = st.usage ?? {};
  const rt = data.runtime ?? {};
  const healthy = st.health ?? {};

  const healthRows = Object.keys(healthy).length
    ? Object.entries(healthy).map(([k, v]) =>
        `<div class="kv-row"><span class="${v ? "ok" : "bad"}">${v ? "✓" : "✗"}</span>${esc(k)}</div>`).join("")
    : `<div class="notice">点「健康检查」运行检查</div>`;

  return card("运行状态", `
    <div class="stats">
      <div class="stat">今日输入 token<b>${num(us.input_tokens)}</b></div>
      <div class="stat">今日输出 token<b>${num(us.output_tokens)}</b></div>
      <div class="stat">今日收到<b>${num(st.in_count)}</b></div>
      <div class="stat">今日发出<b>${num(st.out_count)}</b></div>
    </div>
    ${kv([
      ["运行时长", sec(rt.uptime_seconds)],
      ["首次运行", clock(rt.first_run_at)],
      ["累计运行", sec(rt.age_seconds)],
      ["启动次数", num(rt.starts)],
      ["接入群", `${(data.groups ?? []).length} 个`],
      ["机器人", `${num(data.bots)} 个`],
      ["待批备忘", num(data.memos)],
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

function picker(): string {
  const groups = ov?.groups ?? [];
  if (!groups.length) return `<div class="notice warn">还没有群记录。让机器人进群并 @ 它一次。</div>`;
  return `<label class="field"><span>当前群</span><select id="group-select">
    ${groups.map((g: any) => {
      const v = `${g.bot_id || "default"}|${g.group_id}`;
      const label = g.note ? `${g.note}（${g.group_id.slice(-6)}）` : g.group_id;
      return `<option value="${esc(v)}"${v === `${bot}|${group}` ? " selected" : ""}>${esc(label)}</option>`;
    }).join("")}
  </select></label>`;
}

function bubble(m: any): string {
  const out = m.dir === "out";
  if (!out) {
    const who = m.sender_name || m.sender_id || "群友";
    const last4 = m.sender_id ? String(m.sender_id).slice(-4) : "";
    const tail = last4 && who !== last4 ? last4 : "";
    return `<div class="msg in">
      <div class="msg-head"><b>${esc(who)}</b><span class="mono">${esc(tail)}</span><span>${clock(m.ts)}</span></div>
      <div class="msg-text">${esc(m.raw_text)}</div>
    </div>`;
  }
  if (m.status === "refused") {
    return `<div class="msg out refused">
      <div class="msg-head"><b>未发送</b><span>${clock(m.ts)}</span></div>
      <div class="msg-text">${esc(m.reason || "后处理拒绝")}</div>
      <details><summary>原始输出</summary><pre>${esc(m.raw_text || "")}</pre></details>
    </div>`;
  }
  return `<div class="msg out">
    <div class="msg-head"><b>机器人</b><span>${clock(m.ts)}</span></div>
    <div class="msg-text">${esc(m.post_text || m.raw_text)}</div>
    <details><summary>原始输出 / 后处理</summary>
      <div class="muted">原始输出</div><pre>${esc(m.raw_text || "")}</pre>
      <div class="muted">后处理结果</div><pre>${esc(m.post_text || "")}</pre>
    </details>
  </div>`;
}

async function renderGroups(): Promise<string> {
  if (!group) return card("群聊", `${picker()}<div class="notice warn" style="margin-top:12px">还没有群记录。</div>`);
  const B = encodeURIComponent(bot), G = encodeURIComponent(group);
  const [msgs, dlg, sc, an] = await Promise.all([
    req<any>(`/api/groups/${B}/${G}/messages?limit=200`).catch(() => ({ records: [] })),
    req<any>(`/api/dialogue/${B}/${G}?limit=100`).catch(() => ({ entries: [] })),
    req<any>(`/api/security/${B}/${G}`).catch(() => ({ filtered: [], events: [] })),
    req<any>(`/api/analytics/${B}/${G}`).catch(() => ({})),
  ]);

  const recs = [...(msgs.records ?? [])];
  if (order === "desc") recs.reverse();
  const transcript = recs.map(bubble).join("") || `<div class="notice">暂无消息</div>`;

  const persona = (dlg.entries ?? []).map((e: any) =>
    `<div class="msg ${e.role === "operator" ? "in" : "out"}">
      <div class="msg-head"><b>${esc(e.role === "operator" ? "你" : "机器人")}</b><span>${clock(e.ts)}</span></div>
      <div class="msg-text">${esc(e.text)}</div>
    </div>`).join("") || `<div class="notice">还没有人格记录。切到 EDIT 说第一句话。</div>`;

  const blocked = (sc.filtered ?? []).map((f: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name mono">${esc(f.sender_id)}</div>
      <div class="row-meta">${esc(f.level)} · ${f.until ? clock(f.until) : "永久"}</div>
    </div><button data-act="unblock" data-user="${esc(f.sender_id)}">解除</button></div>`).join("")
    || `<div class="notice">没有受限账号</div>`;
  const events = (sc.events ?? []).slice(-20).reverse().map((e: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name">${esc(e.kind)}</div>
      <div class="row-meta mono">${esc(e.sender_id || "")} ${esc(e.action || "")} ${esc(e.note || "")}</div>
    </div></div>`).join("") || `<div class="notice">没有安全事件</div>`;

  const per = an || {};
  const statsHtml = kv([
    ["总轮次", num(per.turns)],
    ["通过", num(per.outcome?.pass)],
    ["改写", num(per.outcome?.replace)],
    ["拒绝", num(per.outcome?.refuse)],
    ["通过率", per.pass_rate != null ? `${(per.pass_rate * 100).toFixed(1)}%` : "—"],
    ["拒绝率", per.refuse_rate != null ? `${(per.refuse_rate * 100).toFixed(1)}%` : "—"],
    ["平均延迟", per.latency_ms?.avg ? `${per.latency_ms.avg} ms` : "—"],
    ["P95 延迟", per.latency_ms?.p95 ? `${per.latency_ms.p95} ms` : "—"],
  ]) + (per.by_model && Object.keys(per.by_model).length
    ? `<div class="muted" style="margin-top:10px">按模型</div>` + kv(Object.entries(per.by_model).map(([k, v]) => [k, num(v)]))
    : "");

  return card("群聊", `${picker()}
    <div class="seg" style="margin-top:12px">
      <button data-sub="transcript" class="on">对话</button>
      <button data-sub="persona">人格</button>
      <button data-sub="security">安全</button>
      <button data-sub="stats">统计</button>
    </div>
    <div data-pane="transcript">
      <div class="toolbar">
        <button data-act="jump-latest">跳到最新</button>
        <button data-act="toggle-order">${order === "asc" ? "正序 · 点按倒序" : "倒序 · 点按正序"}</button>
      </div>
      <div id="thread">${transcript}</div>
    </div>
    <div data-pane="persona" hidden>
      ${persona}
      <div class="toolbar" style="margin-top:14px">
        <button data-mode="edit" class="${mode === "edit" ? "primary" : ""}">EDIT 改人格</button>
        <button data-mode="chat" class="${mode === "chat" ? "primary" : ""}">CHAT 演练</button>
      </div>
      <textarea id="turn-text" rows="3" placeholder="${mode === "edit" ? "描述想要的机器人人格" : "贴一句群友会说的话"}"></textarea>
      <div class="toolbar"><button id="turn-send" class="primary">发送</button><span class="muted">${mode === "edit" ? "写入人格，不发布" : "演练，不发布"}</span></div>
      <pre id="turn-out"></pre>
    </div>
    <div data-pane="security" hidden><h3>受限账号</h3>${blocked}<h3 style="margin-top:14px">最近事件</h3>${events}</div>
    <div data-pane="stats" hidden>${statsHtml}</div>`);
}

// ---------- 机器人 ----------

async function renderBots(): Promise<string> {
  const data = await req<any>("/api/bots");
  const rows = (data.bots ?? []).map((b: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name">${esc(b.name || b.id)} ${b.enabled ? "" : '<span class="bad">（已停用）</span>'}</div>
      <div class="row-meta mono">${esc(b.protocol)} · ${esc(b.app_id || "无 app_id")} · ${b.active_message ? "主动消息开" : "仅被动"}</div>
    </div>
    <button data-act="bot-test" data-id="${esc(b.id)}">测试</button>
    <button data-act="bot-active" data-id="${esc(b.id)}" data-value="${b.active_message ? "0" : "1"}">${b.active_message ? "关主动" : "开主动"}</button>
    <button data-act="bot-enabled" data-id="${esc(b.id)}" data-value="${b.enabled ? "0" : "1"}">${b.enabled ? "停用" : "启用"}</button>
    </div>`).join("") || `<div class="notice">还没有机器人</div>`;

  const listCard = card("已接入的机器人", `${rows}<div id="bot-out" class="notice" hidden style="margin-top:10px"></div>`);
  const addCard = card("添加机器人", `
    <div class="form-grid">
      <label class="field"><span>标识</span><input id="nb-id" placeholder="bot_1"><small>英文小写，唯一</small></label>
      <label class="field"><span>名称</span><input id="nb-name" placeholder="显示名"></label>
      <label class="field"><span>协议</span><select id="nb-protocol"><option value="qq_official">QQ 官方</option><option value="onebot_v11">OneBot v11</option></select></label>
      <label class="field"><span>app_id</span><input id="nb-appid"></label>
      <label class="field"><span>app_secret</span><input id="nb-secret" type="password"><small>留空则读环境变量</small></label>
      <label class="field"><span>环境变量名</span><input id="nb-env" placeholder="QQ_APP_SECRET_BOT_1"></label>
    </div>
    <div class="toolbar"><button id="bot-add" class="primary">添加</button></div>`);
  return listCard + addCard;
}

// ---------- 规则 ----------

async function renderRules(): Promise<string> {
  const [settings, memos] = await Promise.all([
    req<any>("/api/settings"),
    req<any>("/api/memos").catch(() => ({ memos: [] })),
  ]);
  const memoRows = (memos.memos ?? []).map((m: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name">${esc(m.reason || m.category || m.memo_id)}</div>
      <div class="row-meta mono">${esc(m.group_id)} · ${esc(m.suggested || "")}</div>
    </div>
    <button data-act="memo-approve" data-memo="${esc(m.memo_id || m.id)}" data-bot="${esc(m.bot_id || "default")}" data-group="${esc(m.group_id)}">批准</button>
    <button data-act="memo-reject" data-memo="${esc(m.memo_id || m.id)}" data-bot="${esc(m.bot_id || "default")}" data-group="${esc(m.group_id)}">驳回</button>
    </div>`).join("") || `<div class="notice">没有待处理备忘</div>`;

  const f = (label: string, id: string, value: any, hint = ""): string =>
    `<label class="field"><span>${esc(label)}</span><input id="${id}" value="${esc(value ?? "")}">${hint ? `<small>${esc(hint)}</small>` : ""}</label>`;

  return card("提示词", `
      <label class="field"><span>选择提示词</span><select id="prompt-name">
        <option value="main">主对话</option><option value="post">后处理</option><option value="edit">编辑</option>
      </select></label>
      <textarea id="prompt-text" rows="14" placeholder="点「加载」读取当前提示词"></textarea>
      <div class="toolbar"><button id="prompt-load">加载</button><button id="prompt-save" class="primary">保存</button><button id="prompt-reset">恢复默认</button></div>`)
    + card("运行参数", `
      <div class="form-grid">
        ${f("主对话模型", "s-main-model", settings.main_model)}
        ${f("后处理模型", "s-post-model", settings.post_model)}
        ${f("编辑模型", "s-edit-model", settings.edit_model)}
        ${f("主对话 token", "s-max-main", settings.max_tokens?.main, "上限")}
        ${f("后处理 token", "s-max-post", settings.max_tokens?.post, "上限")}
        ${f("防抖秒数", "s-debounce", settings.debounce, "合并连续消息")}
        ${f("向量模型", "s-embed-model", settings.embed_model, "留空则只用窗口")}
        ${f("记忆模式", "s-memory-mode", settings.memory_mode, "auto / vector / window / off")}
      </div>
      <div class="toolbar"><button id="settings-save" class="primary">保存参数</button><button data-act="memprobe">测试向量</button></div>`)
    + card("待处理备忘", memoRows);
}

// ---------- 说明 ----------

function renderDocs(): string {
  return card("说明", `<div class="doc">
    <p><b>主对话</b>：生成候选发言，同时保存人格。</p>
    <p><b>后处理</b>：审查候选，决定 pass 润色发布 / replace 改写 / refuse 拦截。</p>
    <p><b>CHAT</b>：演练一遍流程，结果不发布。</p>
    <p><b>EDIT</b>：修改人格，写进主对话，不经过后处理。</p>
    <p><b>被动 / 主动消息</b>：被动回复需被 @，且同一 msg_id 有次数与时效上限；开通主动消息后不受限。</p>
    <p><b>防抖</b>：连续消息合并为一轮，避免逐句狂回。</p>
    <p><b>限流</b>：超频消息仍入库并进入上下文，只是不触发回复。</p>
    <p><b>黑名单</b>：自动冻结 30 分钟，再犯锁定；可在群聊-安全页解除。</p>
    <p>群聊消息永远只进入 CHAT，不能改人格。<b>/help</b> 在任何上下文之前处理。</p>
  </div>`);
}

// ---------- 路由 ----------

function nav(): void {
  $("nav").innerHTML = VIEWS.map(([id, l]) =>
    `<button data-nav="${id}" class="${id === view ? "on" : ""}">${l}</button>`).join("");
}

async function loadOverview(force = false): Promise<void> {
  if (force) cache.delete("overview");
  ov = await cached("overview", () => req<any>("/api/overview"));
  if (!group && ov.groups?.[0]) {
    bot = ov.groups[0].bot_id || "default";
    group = ov.groups[0].group_id;
  }
}

let renderGen = 0;
const viewCache = new Map<ViewName, { html: string; t: number }>();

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
  if (target === "rules") return renderRules();
  return renderDocs();
}
const buildView = () => buildViewFor(view);

async function render(force = false): Promise<void> {
  const gen = ++renderGen;
  nav();
  const host = $("view");

  // 1) 立即绘制：有缓存就显示上次内容，否则显示骨架
  const cached = viewCache.get(view);
  if (cached && !force) host.innerHTML = cached.html;
  else host.innerHTML = skeleton();

  // 2) 后台刷新
  setLoading(true);
  const target = view;
  try {
    const html = await buildViewFor(target);
    viewCache.set(target, { html, t: Date.now() });
    if (gen !== renderGen || view !== target) return; // 已切走：只存缓存，不覆盖屏幕
    host.innerHTML = html;
  } catch (err) {
    if (gen !== renderGen) return;
    if (!cached) {
      host.innerHTML = card("加载失败", `<p>${esc((err as Error).message)}</p>
        <div class="toolbar"><button data-act="refresh">重试</button></div>`);
    } else {
      toast(`刷新失败：${(err as Error).message}`, true);
    }
  } finally {
    if (gen === renderGen) setLoading(false);
  }
}

async function streamTurn(text: string): Promise<void> {
  const out = $("turn-out");
  out.textContent = "…";
  const res = await fetch(`/api/groups/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, mode }),
  });
  if (!res.ok || !res.body) { out.textContent = `请求失败 ${res.status}`; return; }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  out.textContent = "";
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
          const tag = ev.decision ? `[${ev.decision}] ` : "";
          out.textContent += `\n\n${tag}${ev.final_text || ev.reason || ""}`;
        }
      } catch { /* partial line */ }
    }
  }
}

// ---------- 事件 ----------

$("nav").addEventListener("click", (e) => {
  const el = (e.target as HTMLElement).closest<HTMLElement>("[data-nav]");
  if (!el) return;
  view = el.dataset.nav as ViewName;
  void render();

// 空闲时预热其他视图，首次点击也是秒开
function prefetch(): void {
  const rest: ViewName[] = [];
  for (const [id] of VIEWS) if (id !== view) rest.push(id);
  let i = 0;
  const step = () => {
    if (i >= rest.length) return;
    const target = rest[i++];
    if (!target) return;
    if (viewCache.has(target)) { step(); return; }
    buildViewFor(target)
      .then((html) => { viewCache.set(target, { html, t: Date.now() }); })
      .catch(() => { /* 预取失败忽略，点击时会重试 */ })
      .finally(() => setTimeout(step, 120));
  };
  const idle = (window as any).requestIdleCallback;
  if (idle) idle(() => step(), { timeout: 2000 });
  else setTimeout(step, 1500);
}
window.addEventListener("load", () => setTimeout(prefetch, 800));
});

$("view").addEventListener("change", (e) => {
  const el = e.target as HTMLSelectElement;
  if (el.id === "group-select") {
    const [b, g] = el.value.split("|");
    bot = b || "default"; group = g || "";
    void render();

// 空闲时预热其他视图，首次点击也是秒开
function prefetch(): void {
  const rest: ViewName[] = [];
  for (const [id] of VIEWS) if (id !== view) rest.push(id);
  let i = 0;
  const step = () => {
    if (i >= rest.length) return;
    const target = rest[i++];
    if (!target) return;
    if (viewCache.has(target)) { step(); return; }
    buildViewFor(target)
      .then((html) => { viewCache.set(target, { html, t: Date.now() }); })
      .catch(() => { /* 预取失败忽略，点击时会重试 */ })
      .finally(() => setTimeout(step, 120));
  };
  const idle = (window as any).requestIdleCallback;
  if (idle) idle(() => step(), { timeout: 2000 });
  else setTimeout(step, 1500);
}
window.addEventListener("load", () => setTimeout(prefetch, 800));
  }
});

$("view").addEventListener("click", async (e) => {
  const el = e.target as HTMLElement;
  const t = el.closest<HTMLElement>("[data-act],[data-sub],[data-mode]");

  // 子标签切换
  if (t?.dataset.sub) {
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
    if (ta) ta.placeholder = mode === "edit" ? "描述想要的机器人人格" : "贴一句群友会说的话";
    return;
  }

  try {
    // ---- data-act ----
    if (t?.dataset.act) {
      const act = t.dataset.act;
      if (act === "refresh") { viewCache.delete(view); await render(true); return; }
      if (act === "jump-latest") {
        const se = document.scrollingElement || document.documentElement;
        se.scrollTop = se.scrollHeight;
        return;
      }
      if (act === "toggle-order") {
        const box = document.getElementById("thread");
        if (box) {
          const kids = Array.from(box.children);
          kids.reverse().forEach((k) => box.appendChild(k));
        }
        order = order === "asc" ? "desc" : "asc";
        t.textContent = order === "asc" ? "正序 · 点按倒序" : "倒序 · 点按正序";
        return;
      }
      if (act === "probe") {
        const r = await post<any>("/api/health/probe");
        const box = $("run-probe"); box.hidden = false;
        box.textContent = r.ok ? `模型可用 · ${r.model ?? ""} · 回复：${(r.reply ?? "").slice(0, 40)}` : `不可用：${r.error ?? ""}`;
        return;
      }
      if (act === "health") {
        const r = await req<any>("/api/health");
        const LABEL: Record<string, string> = { model_configured: "模型已配置", edit_password: "编辑口令已设置", bots: "机器人已接入", api_key: "API 密钥已配置" };
        const checks = Object.entries(r.checks ?? {}).map(([k, v]) =>
          `<div class="kv-row"><span class="${v ? "ok" : "bad"}">${v ? "✓" : "✗"}</span>${esc(LABEL[k] ?? k)}${typeof v === "number" ? `：${v}` : ""}</div>`).join("");
        const pr = r.process ?? {};
        const proc = Object.keys(pr).length ? kv([
          ["内存", `${pr.memory_mb ?? "—"} MB`], ["线程", num(pr.threads)],
          ["CPU 时间", `${pr.cpu_seconds ?? "—"} s`], ["磁盘占用", `${pr.disk_used_pct ?? "—"}%`],
          ["负载", Array.isArray(pr.load) ? pr.load.join(" / ") : "—"],
        ]) : "";
        $("run-health").innerHTML = checks + proc || `<div class="notice">无检查项</div>`;
        return;
      }
      if (act === "unblock") {
        await post(`/api/security/${encodeURIComponent(bot)}/${encodeURIComponent(group)}/unblock?user=${encodeURIComponent(t.dataset.user || "")}`);
        toast("已解除"); viewCache.delete(view); await render(true); return;
      }
      if (act === "bot-test") {
        const r = await post<any>(`/api/bots/${encodeURIComponent(t.dataset.id || "")}/test`);
        const box = $("bot-out"); box.hidden = false;
        box.textContent = r.ok ? `凭据有效 · token ${r.expires_in ?? "?"} 秒` : `失败：${r.message || r.error || ""}`;
        return;
      }
      if (act === "bot-active" || act === "bot-enabled") {
        const k = act === "bot-active" ? "active" : "enabled";
        await post(`/api/bots/${encodeURIComponent(t.dataset.id || "")}/${k}?enabled=${t.dataset.value}`);
        await render(); return;
      }
      if (act === "memo-approve" || act === "memo-reject") {
        const tail = act === "memo-approve" ? "approve" : "reject";
        await post(`/api/memos/${encodeURIComponent(t.dataset.bot || "default")}/${encodeURIComponent(t.dataset.group || "")}/${encodeURIComponent(t.dataset.memo || "")}/${tail}`);
        toast(tail === "approve" ? "已写入人格" : "已驳回"); await render(); return;
      }
      if (act === "memprobe") {
        const r = await post<any>("/api/memory/probe");
        toast(r.ok ? `向量可用 · ${r.model} · ${r.dim} 维` : `向量不可用：${r.error ?? ""}`, !r.ok);
        return;
      }
      return;
    }

    // ---- 按 id 的按钮 ----
    const id = el.id;
    if (id === "turn-send") {
      const ta = document.getElementById("turn-text") as HTMLTextAreaElement | null;
      const text = ta?.value.trim();
      if (!text) { toast("先输入内容", true); return; }
      await streamTurn(text); return;
    }
    if (id === "prompt-load") {
      const name = ($("prompt-name") as HTMLSelectElement).value;
      const r = await req<any>(`/api/prompts/${name}`);
      ($("prompt-text") as HTMLTextAreaElement).value = r.text ?? "";
      toast("已加载"); return;
    }
    if (id === "prompt-save") {
      const name = ($("prompt-name") as HTMLSelectElement).value;
      const text = ($("prompt-text") as HTMLTextAreaElement).value;
      const ok = window.confirm("注意：这里保存的是系统提示词（主对话 / 后处理 / 编辑的指令模板），不是机器人的人格。\n\n人格在「群聊 → 人格」里用 EDIT 对话建立，改这里不会改变人格。\n\n仍要保存提示词？");
      if (!ok) return;
      await post(`/api/prompts/${name}`, { text });
      toast("已保存提示词（人格未改动）"); return;
    }
    if (id === "prompt-reset") {
      const name = ($("prompt-name") as HTMLSelectElement).value;
      await post(`/api/prompts/${name}/reset`);
      const r = await req<any>(`/api/prompts/${name}`);
      ($("prompt-text") as HTMLTextAreaElement).value = r.text ?? "";
      toast("已恢复默认"); return;
    }
    if (id === "settings-save") {
      const val = (k: string) => (document.getElementById(k) as HTMLInputElement | null)?.value ?? "";
      const r = await post<any>("/api/settings", {
        main_model: val("s-main-model"), post_model: val("s-post-model"), edit_model: val("s-edit-model"),
        debounce: Number(val("s-debounce")) || undefined, embed_model: val("s-embed-model"), memory_mode: val("s-memory-mode"),
        max_tokens: { main: Number(val("s-max-main")) || undefined, post: Number(val("s-max-post")) || undefined },
      });
      toast(r.restart_required ? "已保存，需重启服务生效" : "参数已保存"); return;
    }
    if (id === "bot-add") {
      const v = (k: string) => (document.getElementById(k) as HTMLInputElement | HTMLSelectElement | null)?.value ?? "";
      const r = await post<any>("/api/bots", { id: v("nb-id"), name: v("nb-name"), protocol: v("nb-protocol"), app_id: v("nb-appid"), app_secret: v("nb-secret"), secret_env: v("nb-env") });
      if (r.ok) { toast("已添加"); await render(); } else toast(r.error || "添加失败", true); return;
    }
  } catch (err) {
    toast((err as Error).message, true);
  }
});

// ---------- 启动 ----------

void render();

// 空闲时预热其他视图，首次点击也是秒开
function prefetch(): void {
  const rest: ViewName[] = [];
  for (const [id] of VIEWS) if (id !== view) rest.push(id);
  let i = 0;
  const step = () => {
    if (i >= rest.length) return;
    const target = rest[i++];
    if (!target) return;
    if (viewCache.has(target)) { step(); return; }
    buildViewFor(target)
      .then((html) => { viewCache.set(target, { html, t: Date.now() }); })
      .catch(() => { /* 预取失败忽略，点击时会重试 */ })
      .finally(() => setTimeout(step, 120));
  };
  const idle = (window as any).requestIdleCallback;
  if (idle) idle(() => step(), { timeout: 2000 });
  else setTimeout(step, 1500);
}
window.addEventListener("load", () => setTimeout(prefetch, 800));
