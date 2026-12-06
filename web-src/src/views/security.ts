// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../api";
import { $, busy, esc, timeAgo, toast } from "../dom";
import type { AppState, Meta } from "../state";
import type { BlockedSender, SecurityEvent } from "../types";

export async function renderSecurity(state: AppState, force = false): Promise<void> {
  const host = $("sec-list");
  const log = $("sec-events");
  if (!state.bot || !state.group) {
    host.innerHTML = `<div class="empty"><b>未选择群</b>先在上方选择一个群。</div>`;
    log.innerHTML = "";
    return;
  }
  host.innerHTML = `<div class="skel"></div>`;
  log.innerHTML = `<div class="skel"></div>`;

  try {
    const data = await api.security(state.bot, state.group, force);
    const items: BlockedSender[] = data.filtered;

    host.innerHTML = items.length
      ? items
          .map((b) => {
            const state_ = b.permanent
              ? `<span class="tag bad">永久</span>`
              : b.expired
                ? `<span class="tag">已过期</span>`
                : `<span class="tag warn">剩余 ${Math.ceil((b.remaining ?? 0) / 60)} 分钟</span>`;
            return `<div class="row" data-sender="${esc(b.sender_id)}">
              <div class="row-main">
                <div class="row-name mono">${esc(b.sender_id)}</div>
                <div class="row-meta">${state_} · ${esc(b.level)}</div>
              </div>
              <button class="btn sm" data-act="unblock">解除</button>
            </div>`;
          })
          .join("")
      : `<div class="empty"><b>黑名单为空</b>被后处理判定为注入的账号会自动进入这里。</div>`;

    const events: SecurityEvent[] = data.events;
    log.innerHTML = events.length
      ? events
          .slice()
          .reverse()
          .map(
            (e) => `<div class="row">
              <div class="row-main">
                <div class="row-name mono" style="font-size:12.5px">${esc(e.action)}</div>
                <div class="row-meta">${esc(e.sender_id || "-")} · ${esc(e.kind || "")}${
                  e.note ? ` · ${esc(e.note)}` : ""
                }</div>
              </div>
              <div class="row-side nowrap">${timeAgo(e.ts)}</div>
            </div>`,
          )
          .join("")
      : `<div class="empty">没有安全事件</div>`;
  } catch (err) {
    host.innerHTML = `<div class="empty"><b>读取失败</b>${esc((err as Error).message)}</div>`;
    log.innerHTML = "";
  }
}

export function securityActions(): string {
  return `<button class="btn" data-act="refresh">刷新</button>`;
}

export function securityMeta(): Meta {
  return { title: "安全", subtitle: "黑名单与处置记录，按群隔离" };
}

export function bindSecurity(state: AppState): void {
  const root = $("views");

  root.addEventListener("click", async (ev) => {
    const target = ev.target as HTMLElement;

    const unblock = target.closest<HTMLElement>('[data-act="unblock"]');
    if (unblock) {
      const row = unblock.closest<HTMLElement>("[data-sender]");
      if (!row || !state.bot || !state.group) return;
      busy(unblock, true, "解除中");
      try {
        await api.unblock(state.bot, state.group, row.dataset.sender ?? "");
        toast("已解除");
        await renderSecurity(state);
      } catch (err) {
        toast(`解除失败：${(err as Error).message}`, true);
        busy(unblock, false);
      }
      return;
    }

    if (target.closest<HTMLElement>("#sec-add")) {
      const input = $<HTMLInputElement>("sec-sender");
      const hoursSel = $<HTMLSelectElement>("sec-hours");
      const sender = input.value.trim();
      if (!sender || !state.bot || !state.group) {
        toast("请填写用户 ID", true);
        return;
      }
      const btn = target.closest<HTMLElement>("#sec-add")!;
      busy(btn, true, "处理中");
      try {
        await api.block(state.bot, state.group, sender, Number(hoursSel.value));
        input.value = "";
        toast("已拉黑");
        await renderSecurity(state);
      } catch (err) {
        toast(`拉黑失败：${(err as Error).message}`, true);
      } finally {
        busy(btn, false);
      }
    }
  });
}
