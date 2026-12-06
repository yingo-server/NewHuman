// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "./api";
import { LiveSocket } from "./cache";
import { docsSeen, openDocs } from "./docmodal";
import { $, delegate, esc, on } from "./dom";
import { AppState, type Meta, type View } from "./state";
import {
  bindGroups,
  groupsActions,
  groupsMeta,
  onGroupsAction,
  renderGroups,
} from "./views/groups";
import {
  bindEdit,
  editActions,
  editMeta,
  renderEdit,
} from "./views/edit";
import { bindBots, botsActions, botsMeta, renderBots } from "./views/bots";
import { bindSecurity, renderSecurity, securityActions, securityMeta } from "./views/security";
import {
  bindMemos,
  memosActions,
  memosMeta,
  onMemosAction,
  renderMemos,
} from "./views/memos";
import {
  onOverviewAction,
  overviewActions,
  overviewMeta,
  renderOverview,
  setNavigator,
} from "./views/overview";
import {
  bindSettings,
  renderSettings,
  settingsActions,
  settingsMeta,
} from "./views/settings";

const NAV: Array<{ view: View; label: string; badge?: boolean }> = [
  { view: "overview", label: "概览" },
  { view: "groups", label: "群聊" },
  { view: "edit", label: "编辑" },
  { view: "memos", label: "备忘", badge: true },
  { view: "security", label: "安全" },
  { view: "bots", label: "机器人" },
  { view: "settings", label: "设置" },
];

const TEMPLATES: Record<View, string> = {
  overview: `
    <section class="view" id="view-overview">
      <div class="card" id="ov-setup" hidden style="margin-bottom:14px"></div>
      <div class="grid g4" id="ov-stats"></div>
      <div class="grid g2" style="margin-top:14px">
        <div class="card">
          <div class="card-head">
            <div class="card-title">运行</div>
            <div class="card-note">进程信息</div>
          </div>
          <div class="list" id="ov-runtime"></div>
        </div>
        <div class="card">
          <div class="card-head">
            <div class="card-title">群聊接入</div>
            <div class="card-note">点击进入只读记录</div>
          </div>
          <div class="list" id="ov-groups"></div>
        </div>
      </div>
    </section>`,
  groups: `
    <section class="view" id="view-groups">
      <div class="chat">
        <div class="glist" id="gp-list"></div>
        <div class="chatpanel">
          <div class="chathead">
            <div>
              <div class="chathead-name" id="gp-name">—</div>
              <div class="chathead-sub" id="gp-sub"></div>
            </div>
            <button class="btn sm" data-act="refresh">刷新</button>
          </div>
          <div class="thread" id="gp-thread"></div>
        </div>
      </div>
    </section>`,
  edit: `
    <section class="view" id="view-edit">
      <div class="card">
        <div class="card-head">
          <div class="row" style="gap:12px;flex-wrap:wrap">
            <select class="select" id="ed-group" style="max-width:280px"></select>
            <div class="seg" id="ed-modes">
              <button data-mode="chat" class="on">CHAT</button>
              <button data-mode="edit">EDIT</button>
            </div>
          </div>
          <div class="card-note" id="ed-hint">CHAT 只在本页演练，不会发送到 QQ。</div>
        </div>
        <div class="thread" id="ed-thread" style="max-height:54vh"></div>
        <div class="composer">
          <textarea id="ed-input" rows="2" placeholder="比如：小林：今天上班好累"></textarea>
          <div class="composer-foot">
            <span class="hint">Enter 发送 · Shift+Enter 换行</span>
            <button class="btn primary" id="ed-send">发送</button>
          </div>
        </div>
      </div>
    </section>`,
  security: `
    <section class="view" id="view-security">
      <div class="card">
        <div class="card-head">
          <div class="card-title">黑名单</div>
          <div class="card-note">按群隔离，解除后立即恢复</div>
        </div>
        <div class="row" style="gap:8px;margin-bottom:12px;flex-wrap:wrap">
          <select class="select" id="sec-scope" style="max-width:320px"></select>
        </div>
        <div class="row" style="gap:8px;margin-bottom:12px;flex-wrap:wrap">
          <input class="input grow" id="sec-sender" placeholder="用户 ID" style="max-width:320px">
          <select class="select" id="sec-hours" style="max-width:160px">
            <option value="0">永久</option>
            <option value="1">1 小时</option>
            <option value="6">6 小时</option>
            <option value="24">24 小时</option>
          </select>
          <button class="btn primary" id="sec-add">拉黑</button>
        </div>
        <div class="list" id="sec-list"></div>
      </div>
      <div class="card">
        <div class="card-head">
          <div class="card-title">处置记录</div>
          <div class="card-note">最近 50 条</div>
        </div>
        <div class="list" id="sec-events"></div>
      </div>
    </section>`,
  bots: `
    <section class="view" id="view-bots">
      <div class="card">
        <div class="card-head">
          <div class="card-title">已接入机器人</div>
          <div class="card-note">主动消息需要平台单独授权</div>
        </div>
        <div class="list" id="bt-list"></div>
      </div>
      <div class="card">
        <div class="card-head">
          <div class="card-title">添加机器人</div>
          <div class="card-note">密钥写进环境变量，不入库</div>
        </div>
        <div class="grid g2">
          <label class="field"><span>ID（字母数字与 - _）</span>
            <input class="input" id="bt-id" placeholder="bot_fanyou"></label>
          <label class="field"><span>显示名</span>
            <input class="input" id="bt-name" placeholder="氾忧"></label>
          <label class="field"><span>App ID</span>
            <input class="input mono" id="bt-appid" placeholder="1905424410"></label>
          <label class="field"><span>密钥环境变量名</span>
            <input class="input mono" id="bt-secret" placeholder="QQ_APP_SECRET_FANYOU"></label>
        </div>
        <div class="row" style="justify-content:flex-end">
          <button class="btn primary" id="bt-add">添加</button>
        </div>
      </div>
    </section>`,
  memos: `
    <section class="view" id="view-memos">
      <div class="card">
        <div class="card-head">
          <div class="card-title">待处理备忘</div>
          <div class="card-note">批准后写入主对话；驳回则丢弃</div>
        </div>
        <div id="mm-list"></div>
      </div>
    </section>`,
  settings: `
    <section class="view" id="view-settings">
      <div class="card">
        <div class="card-head">
          <div class="card-title">运行配置</div>
          <div class="card-note">由环境变量决定，只读</div>
        </div>
        <div id="st-info"></div>
      </div>
      <div class="card">
        <div class="card-head">
          <div class="row" style="gap:12px;flex-wrap:wrap">
            <div class="card-title">提示词</div>
            <div class="seg" id="st-tabs">
              <button data-name="main" class="on">main</button>
              <button data-name="post">post</button>
              <button data-name="edit">edit</button>
            </div>
          </div>
          <div class="card-note" id="st-prompt-note"></div>
        </div>
        <textarea class="textarea mono" id="st-prompt" style="min-height:340px;font-size:12.5px"></textarea>
        <div class="composer-foot" style="margin-top:12px">
          <span class="hint">保存后下一次生成立即生效，不需要重启</span>
          <div class="row" style="gap:8px">
            <button class="btn" id="st-reset">恢复默认</button>
            <button class="btn primary" id="st-save">保存</button>
          </div>
        </div>
      </div>
    </section>`,
};

const EXPLAIN: Record<View, { title: string; body: string }> = {
  overview: {
    title: "概览",
    body: "运行状态和累计消耗。下面那张清单会告诉你还差什么才能让机器人正常工作。",
  },
  groups: {
    title: "群聊",
    body: "只读。这里是群里真实发生过的对话。点开一条机器人消息，可以看到它原本想说什么、后处理改成了什么。",
  },
  edit: {
    title: "编辑",
    body: "EDIT 改人格：你说的话会写入这个群的人格设定。CHAT 演练：用当前人格模拟群聊看效果，不会发到 QQ。",
  },
  memos: {
    title: "备忘",
    body: "后处理发现某个问题下次还会犯时写在这里。你批准后它才进入人格，驳回则丢弃。",
  },
  security: {
    title: "安全",
    body: "被判定为注入的账号会进入黑名单。首次冻结 30 分钟并警告，再次触发长期锁定。",
  },
  bots: {
    title: "机器人",
    body: "登记多个 QQ 机器人。主动消息开关决定长回复能否分段发送，需要平台单独授权。",
  },
  settings: {
    title: "设置",
    body: "模型、提示词和运行参数。提示词可以直接改，改完下一次生成立即生效。",
  },
};

const META: Record<View, () => Meta> = {
  overview: overviewMeta,
  groups: groupsMeta,
  edit: editMeta,
  memos: memosMeta,
  security: securityMeta,
  bots: botsMeta,
  settings: settingsMeta,
};

const ACTIONS: Record<View, () => string> = {
  overview: () => overviewActions(),
  groups: () => groupsActions(),
  edit: () => editActions(),
  memos: () => memosActions(),
  security: () => securityActions(),
  bots: () => botsActions(),
  settings: () => settingsActions(),
};

const state = new AppState();
let bound = false;

function buildNav(): void {
  const nav = $("nav");
  nav.innerHTML = NAV.map(
    (item) => `
    <button class="navbtn" data-view="${item.view}">
      <span>${esc(item.label)}</span>
      ${item.badge ? `<span class="badge" id="memoBadge" data-zero="1">0</span>` : ""}
    </button>`,
  ).join("");
}

async function render(view: View, force = false): Promise<void> {
  const meta = META[view]();
  $("title").textContent = meta.title;
  $("subtitle").textContent = meta.subtitle;
  $("crumb").innerHTML = `NewHuman <b>/ ${esc(meta.title)}</b>`;
  $("actions").innerHTML = ACTIONS[view]();

  document.querySelectorAll<HTMLElement>(".navbtn").forEach((b) => {
    b.classList.toggle("on", b.dataset.view === view);
  });

  const host = $("views");
  const ex = EXPLAIN[view];
  host.innerHTML = `
    <div class="explain">
      <div><b>${esc(ex.title)}</b>　${esc(ex.body)}</div>
      <button class="btn ghost sm" id="explain-doc">说明</button>
    </div>
    ${TEMPLATES[view]}`;

  if (!bound) {
    bindGroups(state);
    bindEdit(state);
    bindMemos(state);
    bindSecurity(state);
    bindBots(
      () => state.bot,
      (id) => {
        state.bot = id;
      },
    );
    bindSettings(state);
    // Header actions live outside #views, so delegate on the whole main column.
    delegate(document.querySelector<HTMLElement>(".main")!, "[data-act]", (target) =>
      void onAction(target.dataset.act ?? "", view),
    );
    $("views").addEventListener("click", (ev) => {
      if ((ev.target as HTMLElement).closest("#explain-doc")) openDocs();
    });
    delegate($("views"), "[data-gid]", (target) => {
      if (view !== "overview") return;
      state.group = target.dataset.gid ?? "";
      go("groups");
    });
    bound = true;
  }

  await loadView(view, force);
}

/**
 * Render a view. The views themselves read through the API cache, so a plain
 * tab switch costs no network; `force` refetches after a local write.
 */
async function loadView(view: View, force = false): Promise<void> {
  if (view === "overview") await renderOverview(state, force);
  if (view === "groups") await renderGroups(state, force);
  if (view === "edit") await renderEdit(state, force);
  if (view === "memos") await renderMemos(state, force);
  if (view === "security") await renderSecurity(state, force);
  if (view === "bots") await renderBots(force);
  if (view === "settings") await renderSettings(state, force);
}

/** Drop cached data and re-render the current view in place. */
export async function invalidate(prefix = ""): Promise<void> {
  state.cache.drop(prefix);
  await loadView(state.view, true);
}

async function onAction(act: string, view: View): Promise<void> {
  if (act === "docs") {
    openDocs();
    return;
  }
  if (act === "refresh") {
    await invalidate();
    return;
  }
  if (view === "overview") await onOverviewAction(act, state, go);
  if (view === "groups") await onGroupsAction(act, state);
  if (view === "memos") await onMemosAction(act, state);
}

function go(view: View): void {
  state.view = view;
  state.remember();
  void render(view);
}

/** Surface unexpected failures instead of leaving a dead panel. */
function installErrorBoundary(): void {
  const show = (what: string, detail: string) => {
    const host = $("views");
    if (host.querySelector(".fatal")) return;
    host.insertAdjacentHTML(
      "afterbegin",
      `<div class="card fatal" style="margin-bottom:14px;border-color:var(--danger-line);background:var(--danger-bg)">
         <div class="card-head">
           <div class="card-title" style="color:var(--danger)">${esc(what)}</div>
           <button class="btn sm" id="fatal-reload">重新加载</button>
         </div>
         <div class="card-note">${esc(detail.slice(0, 300))}</div>
       </div>`,
    );
    host.querySelector("#fatal-reload")?.addEventListener("click", () => location.reload());
  };

  window.addEventListener("error", (ev) => {
    show("界面出错", `${ev.message} @ ${ev.filename}:${ev.lineno}`);
  });
  window.addEventListener("unhandledrejection", (ev) => {
    const reason = ev.reason as Error | undefined;
    show("操作失败", reason?.stack ?? String(reason));
  });
}

/** Small status pill: shows whether the live stream is connected. */
function setLive(ok: boolean, note = ""): void {
  const el = document.getElementById("liveState");
  if (!el) return;
  el.className = `live ${ok ? "on" : "off"}`;
  el.textContent = ok ? "实时" : note || "重连中";
}

async function boot(): Promise<void> {
  installErrorBoundary();
  buildNav();
  setNavigator((view) => go(view as View));

  const foot = $("sidefoot");
  foot.innerHTML = `<span class="live off" id="liveState">连接中</span>
    <b>${esc(state.version?.display ?? "NewHuman")}</b><br>${esc(location.host)}<br>${esc(state.version?.license ?? "")}`;
  try {
    state.version = await api.version();
    foot.innerHTML = `<span class="live ${state.live ? "on" : "off"}" id="liveState">${
      state.live ? "实时" : "连接中"
    }</span><b>${esc(state.version.display)}</b><br>${esc(location.host)}<br>${esc(state.version.license)}`;
  } catch {
    /* keep the placeholder */
  }

  on($("nav"), "click", (ev) => {
    const btn = (ev.target as HTMLElement).closest<HTMLElement>(".navbtn");
    if (!btn) return;
    go((btn.dataset.view as View) ?? "overview");
  });

  go(state.restore());
  connectLive();

  if (!docsSeen()) {
    window.setTimeout(() => openDocs({ firstRun: true }), 350);
  }
}

/** WebSocket: the server pushes a notice when a group changes. */
function connectLive(): void {
  const socket = new LiveSocket(
    "/ws",
    (groupId) => {
      // only drop what actually changed; other groups stay cached
      if (!groupId || groupId === state.group) {
        state.cache.drop();
      } else {
        state.cache.drop("overview");
      }
      void loadView(state.view, true);
    },
    (ok) => {
      state.live = ok;
      setLive(ok);
    },
  );
  socket.connect();
}

void boot();
