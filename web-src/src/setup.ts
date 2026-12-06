// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { $, esc } from "./dom";

/**
 * First-run guide. Shown until the operator has a working setup, then
 * dismissed for good. Each step links to the view that fixes it.
 */
interface Step {
  key: string;
  title: string;
  body: string;
  action: string;
  view: string;
  done: (ctx: SetupContext) => boolean;
}

export interface SetupContext {
  bots: number;
  groups: number;
  hasModel: boolean;
  hasPassword: boolean;
  persona: boolean;
}

const STEPS: Step[] = [
  {
    key: "bot",
    title: "接入机器人",
    body: "登记 QQ 机器人的 App ID 和密钥。密钥写在环境变量里，不会入库。",
    action: "去添加",
    view: "bots",
    done: (c) => c.bots > 0,
  },
  {
    key: "group",
    title: "拉进群并 @ 一次",
    body: "QQ 官方机器人只能收到 @ 它的消息。把机器人拉进群，@ 它说一句话。",
    action: "查看群聊",
    view: "groups",
    done: (c) => c.groups > 0,
  },
  {
    key: "model",
    title: "确认模型可用",
    body: "在设置页顶部确认端点和模型名。模型不可用时机器人会静默。",
    action: "打开设置",
    view: "settings",
    done: (c) => c.hasModel,
  },
  {
    key: "password",
    title: "设置编辑口令",
    body: "编辑模式会改写机器人的人格，需要口令保护。写在 NEWHUMAN_EDIT_PASSWORD。",
    action: "打开设置",
    view: "settings",
    done: (c) => c.hasPassword,
  },
  {
    key: "persona",
    title: "建立人格",
    body: "在编辑页用自然语言描述你想要的说话风格。这是唯一的人格来源。",
    action: "去编辑",
    view: "edit",
    done: (c) => c.persona,
  },
];

const DISMISS_KEY = "nh.setup.dismissed";

export function setupDismissed(): boolean {
  try {
    return localStorage.getItem(DISMISS_KEY) === "1";
  } catch {
    return false;
  }
}

export function dismissSetup(): void {
  try {
    localStorage.setItem(DISMISS_KEY, "1");
  } catch {
    /* storage unavailable */
  }
}

export function renderSetup(ctx: SetupContext, onGo: (view: string) => void): void {
  const host = $("ov-setup");
  if (!host) return;

  const remaining = STEPS.filter((s) => !s.done(ctx));
  if (!remaining.length || setupDismissed()) {
    host.innerHTML = "";
    host.hidden = true;
    return;
  }

  host.hidden = false;
  host.innerHTML = `
    <div class="card-head">
      <div class="card-title">完成配置</div>
      <div class="card-note">${STEPS.length - remaining.length} / ${STEPS.length} 已完成</div>
    </div>
    <div class="progress"><span style="width:${Math.round(
      ((STEPS.length - remaining.length) / STEPS.length) * 100,
    )}%"></span></div>
    <div class="steps">
      ${STEPS.map((s) => {
        const ok = s.done(ctx);
        return `<div class="step ${ok ? "done" : ""}" data-view="${s.view}">
          <div class="step-mark">${ok ? "✓" : ""}</div>
          <div class="step-main">
            <div class="step-title">${esc(s.title)}</div>
            <div class="step-body">${esc(s.body)}</div>
          </div>
          ${ok ? "" : `<button class="btn sm" data-go="${s.view}">${esc(s.action)}</button>`}
        </div>`;
      }).join("")}
    </div>
    <div class="row" style="justify-content:flex-end;margin-top:12px">
      <button class="btn ghost sm" id="setup-dismiss">不再显示</button>
    </div>`;

  host.querySelectorAll<HTMLElement>("[data-go]").forEach((b) => {
    b.addEventListener("click", (ev) => {
      ev.stopPropagation();
      onGo(b.dataset.go ?? "overview");
    });
  });
  host.querySelector("#setup-dismiss")?.addEventListener("click", () => {
    dismissSetup();
    host.hidden = true;
    host.innerHTML = "";
  });
}
