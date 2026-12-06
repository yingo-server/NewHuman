// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "./api";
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
  { view: "settings", label: "设置" },
];

const TEMPLATES: Record<View, string> = {
  overview: `
    <section class="view" id="view-overview">
      <div class="grid g4" id="ov-stats"></div>
      <div class="card" style="margin-top:14px">
        <div class="card-head">
          <div class="card-title">群聊接入</div>
          <div class="card-note">点击进入只读记录</div>
        </div>
        <div class="list" id="ov-groups"></div>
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

const META: Record<View, () => Meta> = {
  overview: overviewMeta,
  groups: groupsMeta,
  edit: editMeta,
  memos: memosMeta,
  settings: settingsMeta,
};

const ACTIONS: Record<View, (state: AppState) => string> = {
  overview: overviewActions,
  groups: groupsActions,
  edit: editActions,
  memos: memosActions,
  settings: settingsActions,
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

async function render(view: View): Promise<void> {
  const meta = META[view]();
  $("title").textContent = meta.title;
  $("subtitle").textContent = meta.subtitle;
  $("crumb").innerHTML = `NewHuman <b>/ ${esc(meta.title)}</b>`;
  $("actions").innerHTML = ACTIONS[view](state);

  document.querySelectorAll<HTMLElement>(".navbtn").forEach((b) => {
    b.classList.toggle("on", b.dataset.view === view);
  });

  const host = $("views");
  host.innerHTML = TEMPLATES[view];

  if (!bound) {
    bindGroups(state);
    bindEdit(state);
    bindMemos(state);
    bindSettings(state);
    delegate($("views"), "[data-act]", (target) => void onAction(target.dataset.act ?? "", view));
    delegate($("views"), "[data-gid]", (target) => {
      if (view !== "overview") return;
      state.group = target.dataset.gid ?? "";
      go("groups");
    });
    bound = true;
  }

  await loadView(view);
}

/** Render a view, reusing the cached HTML when it is still fresh. */
async function loadView(view: View, force = false): Promise<void> {
  const key = view === "groups" || view === "edit" ? `${view}:${state.group}` : view;
  const cached = force ? null : state.cache.get(key);
  if (cached) {
    $("views").innerHTML = cached;
    return;
  }
  if (view === "overview") await renderOverview(state);
  if (view === "groups") await renderGroups(state);
  if (view === "edit") await renderEdit(state);
  if (view === "memos") await renderMemos(state);
  if (view === "settings") await renderSettings(state);
  state.cache.set(key, $("views").innerHTML);
}

/** Drop cached markup and re-render the current view in place. */
export async function invalidate(prefix = ""): Promise<void> {
  state.cache.drop(prefix);
  await loadView(state.view, true);
}

async function onAction(act: string, view: View): Promise<void> {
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

async function boot(): Promise<void> {
  buildNav();

  try {
    state.version = await api.version();
    $("sidefoot").innerHTML = `<b>${esc(state.version.display)}</b><br>${esc(location.host)}<br>${esc(state.version.license)}`;
  } catch {
    $("sidefoot").textContent = location.host;
  }

  on($("nav"), "click", (ev) => {
    const btn = (ev.target as HTMLElement).closest<HTMLElement>(".navbtn");
    if (!btn) return;
    go((btn.dataset.view as View) ?? "overview");
  });

  go(state.restore());
  void connectLive();
}

/** Server-sent events: the server pushes a notice when any group changes. */
async function connectLive(): Promise<void> {
  if (state.live) return;
  try {
    const src = new EventSource("/api/events");
    src.addEventListener("change", (ev) => {
      const data = (ev as MessageEvent).data as string;
      try {
        const payload = JSON.parse(data) as { group_id?: string };
        if (!payload.group_id || payload.group_id === state.group) {
          void invalidate();
        } else {
          state.cache.drop();
        }
      } catch {
        void invalidate();
      }
    });
    src.onerror = () => {
      src.close();
      state.live = null;
      window.setTimeout(() => void connectLive(), 4000);
    };
    state.live = src;
  } catch {
    window.setTimeout(() => void connectLive(), 4000);
  }
}

void boot();
