// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../api";
import { $, busy, confirmDialog, esc, toast } from "../dom";
import type { Meta } from "../state";
import type { Bot } from "../types";

export async function renderBots(force = false): Promise<void> {
  const host = $("bt-list");
  host.innerHTML = `<div class="skel"></div>`;

  try {
    const data = await api.bots(force);
    const bots: Bot[] = data.bots;

    host.innerHTML = bots.length
      ? bots
          .map(
            (b) => `
        <div class="row" data-bot="${esc(b.id)}">
          <div class="row-main">
            <div class="row-name">${esc(b.name || b.id)}</div>
            <div class="row-meta">${esc(b.id)} · ${esc(b.protocol)} · app ${esc(b.app_id || "-")} · ${b.groups ?? 0} 个群</div>
          </div>
          <label class="switch" title="主动消息">
            <input type="checkbox" data-act="active" ${b.active_message ? "checked" : ""}>
            <span>主动消息</span>
          </label>
          <label class="switch" title="启用">
            <input type="checkbox" data-act="enabled" ${b.enabled ? "checked" : ""}>
            <span>启用</span>
          </label>
          <button class="btn sm" data-act="test">测试连接</button>
          <button class="btn sm danger" data-act="delete">删除</button>
        </div>`,
          )
          .join("")
      : `<div class="empty"><b>还没有机器人</b>在下方添加，或在 .env 里配置 QQ_APP_ID。</div>`;
  } catch (err) {
    host.innerHTML = `<div class="empty"><b>读取失败</b>${esc((err as Error).message)}</div>`;
  }
}

export function botsActions(): string {
  return `<button class="btn" data-act="refresh">刷新</button>`;
}

export function botsMeta(): Meta {
  return { title: "机器人", subtitle: "多机器人接入与主动消息开关" };
}

let currentBot = (): string => "";
let setCurrentBot = (_id: string): void => {};

export function bindBots(bot: () => string, setBot: (id: string) => void): void {
  currentBot = bot;
  setCurrentBot = setBot;
  const root = $("views");

  root.addEventListener("change", async (ev) => {
    const target = ev.target as HTMLElement;
    if (target.tagName !== "INPUT") return;
    const act = target.dataset.act;
    const row = target.closest<HTMLElement>("[data-bot]");
    if (!row || !act) return;
    const botId = row.dataset.bot ?? "";
    const checked = (target as HTMLInputElement).checked;

    try {
      if (act === "active") {
        await api.botActive(botId, checked);
        toast(checked ? "已开启主动消息" : "已关闭主动消息");
      } else if (act === "enabled") {
        await api.botEnabled(botId, checked);
        toast(checked ? "已启用" : "已停用");
      }
      await renderBots();
    } catch (err) {
      toast(`操作失败：${(err as Error).message}`, true);
      (target as HTMLInputElement).checked = !checked;
    }
  });

  root.addEventListener("click", async (ev) => {
    const target = ev.target as HTMLElement;

    const test = target.closest<HTMLElement>('[data-act="test"]');
    if (test) {
      const row = test.closest<HTMLElement>("[data-bot]");
      if (!row) return;
      busy(test, true, "测试中");
      try {
        const out = await api.testBot(row.dataset.bot ?? "", {});
        toast(out.ok ? out.message ?? "连接成功" : `连接失败：${out.error}`, !out.ok);
      } catch (err) {
        toast(`测试失败：${(err as Error).message}`, true);
      } finally {
        busy(test, false);
      }
      return;
    }

    const del = target.closest<HTMLElement>('[data-act="delete"]');
    if (del) {
      const row = del.closest<HTMLElement>("[data-bot]");
      if (!row) return;
      const botId = row.dataset.bot ?? "";
      const ok = await confirmDialog({
        title: `删除机器人 ${botId}`,
        body: "登记信息会被移除，磁盘上的群数据保留。删除后需要重启 newhuman-qq 才完全生效。",
        confirmLabel: "删除",
        danger: true,
      });
      if (!ok) return;
      busy(del, true, "删除中");
      try {
        await api.deleteBot(botId);
        toast("已删除");
        if (currentBot() === botId) setCurrentBot("");
        await renderBots();
      } catch (err) {
        toast(`删除失败：${(err as Error).message}`, true);
        busy(del, false);
      }
      return;
    }

    if (target.closest<HTMLElement>("#bt-add")) {
      const id = $<HTMLInputElement>("bt-id").value.trim();
      const name = $<HTMLInputElement>("bt-name").value.trim();
      const appId = $<HTMLInputElement>("bt-appid").value.trim();
      const secretEnv = $<HTMLInputElement>("bt-secret").value.trim();
      if (!id) {
        toast("ID 不能为空", true);
        return;
      }
      const btn = target.closest<HTMLElement>("#bt-add")!;
      busy(btn, true, "添加中");
      try {
        await api.saveBot({
          id,
          name: name || id,
          protocol: "qq_official",
          app_id: appId,
          secret_env: secretEnv || `QQ_APP_SECRET_${id.toUpperCase()}`,
          active_message: false,
          enabled: true,
        });
        toast("已添加，重启 newhuman-qq 后生效");
        $<HTMLInputElement>("bt-id").value = "";
        $<HTMLInputElement>("bt-name").value = "";
        $<HTMLInputElement>("bt-appid").value = "";
        $<HTMLInputElement>("bt-secret").value = "";
        await renderBots();
      } catch (err) {
        toast(`添加失败：${(err as Error).message}`, true);
      } finally {
        busy(btn, false);
      }
    }
  });
}
