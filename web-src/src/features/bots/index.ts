// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../../core/api";
import { esc } from "../../core/html";
import { confirm, toast } from "../../ui/feedback";
import { empty, errorBox } from "../../ui/blocks";

export async function renderBots(force = false): Promise<string> {
  try {
    const bots = await api.bots(force);
    const rows = bots.length
      ? bots.map((b: import("../../core/types").Bot) => b)
          .map(
            (b: import("../../core/types").Bot) => `<div class="row" data-bot-row="${esc(b.id)}">
              <div class="row-main">
                <div class="row-name">${esc(b.name || b.id)}</div>
                <div class="row-meta">
                  ${esc(b.protocol)} · ${esc(b.app_id || "app_id 未填")}
                  ${b.active_message ? " · active_message on" : ""}
                  ${b.enabled ? "" : " · disabled"}
                </div>
              </div>
              <button class="switch ${b.enabled ? "on" : ""}" data-act="toggle-bot" data-bot="${esc(b.id)}"
                      aria-label="启用 ${esc(b.name || b.id)}" aria-pressed="${b.enabled}">
                <span></span>
              </button>
              <button class="btn sm" data-act="test-bot" data-bot="${esc(b.id)}">测试</button>
              <button class="btn sm ghost" data-act="delete-bot" data-bot="${esc(b.id)}">删除</button>
            </div>`,
          )
          .join("")
      : empty("还没有机器人", "添加一个 QQ 官方机器人，填 app_id 与 app_secret。");

    return `<div class="stack">
      <div class="card">
        <div class="card-head">
          <div class="card-title">机器人</div>
          <div class="card-note">一个群可以接入多个机器人，数据互相隔离</div>
        </div>
        <div class="list">${rows}</div>
      </div>
      <div class="card">
        <div class="card-head"><div class="card-title">添加机器人</div></div>
        <form id="bot-form" class="form-grid">
          <label class="field"><span>标识</span><input id="bf-id" placeholder="fanyou" /><small>英文，小写，唯一</small></label>
          <label class="field"><span>显示名</span><input id="bf-name" placeholder="氾忧" /><small>只影响界面</small></label>
          <label class="field"><span>app_id</span><input id="bf-appid" placeholder="190..." /><small>QQ 开放平台</small></label>
          <label class="field"><span>app_secret</span><input id="bf-secret" type="password" /><small>留空沿用环境变量</small></label>
          <label class="field"><span>主动消息</span>
            <span class="row" style="padding:0;border:0">
              <button type="button" id="bf-active" class="switch" aria-pressed="false"><span></span></button>
              <small style="margin:0">超出被动额度时改走主动接口</small>
            </span>
          </label>
          <div class="form-actions"><button class="btn primary" data-act="create-bot">添加</button></div>
        </form>
      </div>
    </div>`;
  } catch (err) {
    return errorBox((err as Error).message);
  }
}

export async function onCreateBot(root: HTMLElement): Promise<void> {
  const val = (id: string): string =>
    (root.querySelector<HTMLInputElement>(`#${id}`)?.value ?? "").trim();
  const active = root.querySelector<HTMLElement>("#bf-active")?.getAttribute("aria-pressed") === "true";
  if (!val("bf-id") || !val("bf-appid")) {
    toast("标识和 app_id 必填", true);
    return;
  }
  try {
    await api.saveBot({
      id: val("bf-id"),
      name: val("bf-name") || val("bf-id"),
      app_id: val("bf-appid"),
      app_secret: val("bf-secret"),
      protocol: "qq_official",
      active_message: active,
      enabled: true,
    });
    toast("已添加");
  } catch (err) {
    toast(`添加失败：${(err as Error).message}`, true);
  }
}

export async function onToggleBot(botId: string, on: boolean): Promise<void> {
  try {
    await api.setBotEnabled(botId, on);
    toast(on ? "已启用" : "已停用");
  } catch (err) {
    toast(`失败：${(err as Error).message}`, true);
  }
}

export async function onTestBot(botId: string): Promise<void> {
  try {
    const r = await api.testBot(botId, {});
    toast(r.ok ? `连接正常${r.expires_in ? ` · token ${r.expires_in}s` : ""}` : `失败：${r.error ?? "未知"}`, !r.ok);
  } catch (err) {
    toast(`测试失败：${(err as Error).message}`, true);
  }
}

export async function onDeleteBot(botId: string): Promise<void> {
  const yes = await confirm({
    title: `删除机器人 ${botId}`,
    body: "配置会移除，磁盘上的群数据保留。",
    confirmLabel: "删除",
    danger: true,
  });
  if (!yes) return;
  try {
    await api.deleteBot(botId);
    toast("已删除");
  } catch (err) {
    toast(`删除失败：${(err as Error).message}`, true);
  }
}
