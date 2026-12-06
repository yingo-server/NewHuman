// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../api";
import { $, esc, fmt, skeleton, timeAgo } from "../dom";
import type { AppState, View } from "../state";
import type { Group } from "../types";

export async function renderOverview(state: AppState): Promise<void> {
  const stats = $("ov-stats");
  const list = $("ov-groups");
  stats.innerHTML = skeleton(2);
  list.innerHTML = skeleton(4);

  try {
    const data = await api.overview();
    state.overview = data;
    state.groups = data.groups;

    const usage = data.stats.usage;
    stats.innerHTML = `
      <div class="stat">
        <div class="stat-k">输入 tokens</div>
        <div class="stat-v">${fmt(usage.input_tokens)}</div>
        <div class="stat-m">累计 · ${esc(data.stats.day)}</div>
      </div>
      <div class="stat">
        <div class="stat-k">输出 tokens</div>
        <div class="stat-v">${fmt(usage.output_tokens)}</div>
        <div class="stat-m">累计 · ${esc(data.stats.day)}</div>
      </div>
      <div class="stat">
        <div class="stat-k">消息返回数</div>
        <div class="stat-v">${fmt(data.stats.out_count)}</div>
        <div class="stat-m">真实发送</div>
      </div>
      <div class="stat">
        <div class="stat-k">群聊接入</div>
        <div class="stat-v">${data.groups.length}</div>
        <div class="stat-m">待处理备忘 ${data.memos}</div>
      </div>`;

    list.innerHTML = data.groups.length
      ? data.groups
          .map((g: Group) => `
        <div class="row click" data-gid="${esc(g.group_id)}">
          <div class="row-main">
            <div class="row-name">${esc(g.note || g.group_id)}</div>
            <div class="row-meta">${esc(g.group_id)} · ${esc(g.protocol)} · 收 ${g.in_count} / 发 ${g.out_count}</div>
          </div>
          <div class="row-side nowrap">${timeAgo(g.last_active_at)}</div>
        </div>`,
          )
          .join("")
      : `<div class="empty"><b>还没有接入任何群</b>在 QQ 里把机器人拉进群并 @ 它，或用编辑页演练。</div>`;

    state.setMemoCount(data.memos);
  } catch (err) {
    stats.innerHTML = "";
    list.innerHTML = `<div class="empty"><b>读取失败</b>${esc((err as Error).message)}</div>`;
  }
}

export function overviewActions(): string {
  return `<button class="btn" data-act="refresh">刷新</button>
          <button class="btn primary" data-act="go-groups">查看群聊</button>`;
}

export async function onOverviewAction(
  act: string,
  state: AppState,
  go: (view: View) => void,
): Promise<void> {
  if (act === "refresh") await renderOverview(state);
  if (act === "go-groups") go("groups");
}

export function overviewMeta(): { title: string; subtitle: string } {
  return { title: "概览", subtitle: "运行状态、消耗与群接入" };
}

export { $ };
