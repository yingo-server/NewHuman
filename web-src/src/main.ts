// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api, cache } from "./core/api";
import { store, parseHash } from "./core/store";
import { renderFoot, registerSections, setNavigator, bindShell, paint, currentTab } from "./app/shell";
import { renderRun, runActions, probeModel } from "./features/run/overview";
import { renderLogs, logActions, fillLogs, bindLogs, copyLogs } from "./features/run/logs";
import { renderGroupList, } from "./features/groups";
import { detailHeader, renderGroupDetail } from "./features/groups/detail";
import { renderBots, onCreateBot, onToggleBot, onTestBot, onDeleteBot } from "./features/bots";
import { renderRules, onSaveSettings, onSavePrompt, onResetPrompt } from "./features/rules";
import { renderDocs } from "./features/docs/content";
import { maybeEl } from "./core/html";
import { renderNav } from "./app/shell";
import { errorBox } from "./ui/blocks";
import { toast } from "./ui/feedback";

/* ---------------- navigation ---------------- */

const SECTIONS = [
  {
    key: "run",
    label: "运行",
    title: "运行状态",
    subtitle: "连接、模型与消息处理",
    tabs: [
      { key: "overview", label: "总览" },
      { key: "logs", label: "日志" },
    ],
    render: (sub: string) => (sub === "logs" ? renderLogs() : renderRun()),
    actions: () => (currentTab() === "logs" ? logActions() : runActions()),
  },
  {
    key: "groups",
    label: "群聊",
    title: "群聊",
    subtitle: "只读记录与按群人格",
    render: async () => renderGroupList(),
  },
  {
    key: "bots",
    label: "机器人",
    title: "机器人",
    subtitle: "多账号、主动消息与连接测试",
    render: () => renderBots(),
  },
  {
    key: "rules",
    label: "规则",
    title: "规则",
    subtitle: "提示词、运行参数与备忘",
    render: () => renderRules(),
  },
  {
    key: "docs",
    label: "说明",
    title: "说明",
    subtitle: "架构、术语与首次配置",
    render: async () => renderDocs(),
  },
];

/* ---------------- routing ---------------- */

function go(path: string): void {
  location.hash = path.startsWith("/") ? path : `/${path}`;
}

function navigate(): void {
  void route();
}

async function route(): Promise<void> {
  const h = parseHash();
  const section = h.section || "run";
  const sub = h.view || "";
  // group detail uses #/groups/chat?bot=x&group=y
  if (section === "groups" && ["chat", "persona", "security", "stats"].includes(sub) && h.group) {
    store.select(h.bot, h.group);
    const content = maybeEl("content");
    if (!content) return;
    const crumb = maybeEl("crumb");
    const title = maybeEl("title");
    const subtitle = maybeEl("subtitle");
    const actions = maybeEl("actions");
    if (crumb) crumb.textContent = `NewHuman / 群聊 / ${store.label}`;
    if (title) title.textContent = store.label;
    if (subtitle) subtitle.textContent = "对话、人格与安全，按群隔离";
    if (actions) actions.innerHTML = "";
    renderNav();
    renderFoot();
    try {
      content.innerHTML =
        detailHeader(store.current ?? { group_id: h.group }, sub as never) +
        (await renderGroupDetail(sub as never));
    } catch (err) {
      content.innerHTML = errorBox((err as Error).message);
    }
    return;
  }
  await store.ensureGroups();
  await paint(section, sub);
  if (currentTab() === "logs") await fillLogs();
}

/* ---------------- actions ---------------- */

async function action(act: string, el: HTMLElement): Promise<void> {
  switch (act) {
    case "refresh":
      store.dropAll();
      await route();
      break;
    case "probe":
      await probeModel(el);
      return;
    case "probe-memory": {
      const res = await api.probeMemory();
      toast(
        res.ok ? `向量可用 · ${res.model} · ${res.dim} 维` : `向量不可用：${res.error ?? "未知原因"}`,
        !res.ok,
      );
      return;
    }
      break;
    case "copy":
      await copyLogs();
      break;
    case "create-bot": {
      const root = maybeEl("content");
      if (root) await onCreateBot(root);
      await route();
      break;
    }
    case "toggle-bot":
      await onToggleBot(el.dataset.bot ?? "", (el as HTMLInputElement).checked);
      break;
    case "test-bot":
      await onTestBot(el.dataset.bot ?? "");
      break;
    case "delete-bot":
      await onDeleteBot(el.dataset.bot ?? "");
      await route();
      break;
    case "save-settings": {
      const root = maybeEl("content");
      if (root) await onSaveSettings(root);
      break;
    }
    case "save-prompt": {
      const root = maybeEl("content");
      if (root) await onSavePrompt(root);
      break;
    }
    case "reset-prompt":
      await onResetPrompt();
      await route();
      break;
    default:
      toast(`未处理的操作：${act}`, true);
  }
}

function bindActions(): void {
  const main = document.querySelector<HTMLElement>("main");
  if (!main) return;
  main.addEventListener("click", (ev) => {
    const el = (ev.target as HTMLElement).closest<HTMLElement>("[data-act]");
    if (!el) return;
    const act = el.dataset.act;
    if (!act) return;
    void action(act, el);
  });
  main.addEventListener("change", async (ev) => {
    const el = (ev.target as HTMLElement).closest<HTMLElement>("[data-act]");
    if (!el) return;
    if (el.dataset.act === "toggle-bot") {
      await onToggleBot(el.dataset.bot ?? "", (el as HTMLInputElement).checked);
    }
  });
  main.addEventListener("click", (ev) => {
    const el = (ev.target as HTMLElement).closest<HTMLElement>("[data-open]");
    if (!el) return;
    go(`/groups/chat?bot=${encodeURIComponent(el.dataset.bot ?? "default")}&group=${encodeURIComponent(el.dataset.open ?? "")}`);
  });
}

/* ---------------- live connection ---------------- */

function connect(): void {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${scheme}://${location.host}/ws`);
  ws.onopen = () => {
    store.live = true;
    renderFoot();
  };
  ws.onclose = () => {
    store.live = false;
    renderFoot();
    window.setTimeout(connect, 3000);
  };
  ws.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data as string);
      if (msg?.type === "change") {
        cache.drop();
        void route();
      }
    } catch {
      /* ignore malformed frames */
    }
  };
}

/* ---------------- boot ---------------- */

async function boot(): Promise<void> {
  registerSections(SECTIONS);
  setNavigator(go);
  bindShell(document.querySelector<HTMLElement>(".app")!);
  bindActions();
  bindLogs();
  window.addEventListener("hashchange", navigate);

  await store.loadVersion();
  renderFoot();
  connect();
  await route();
}

void boot();
