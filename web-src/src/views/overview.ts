// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../api";
import { $, esc, fmt, skeleton, timeAgo } from "../dom";
import { renderSetup } from "../setup";
import type { AppState, View } from "../state";
import type { Group } from "../types";

function duration(seconds: number | undefined): string {
  const s = Math.max(0, Math.floor(seconds ?? 0));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${m}m`;
  if (m) return `${m}m ${s % 60}s`;
  return `${s}s`;
}

function dateOf(ts: number | undefined): string {
  if (!ts) return "—";
  const d = new Date(ts * 1000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

export async function renderOverview(state: AppState, force = false): Promise<void> {
  // overview is fetched once per visit; the SSE stream pushes change notices
  // and invalidate() re-renders only then.
  const stats = $("ov-stats");
  const list = $("ov-groups");
  stats.innerHTML = skeleton(2);
  list.innerHTML = skeleton(4);

  try {
    const data = await api.overview(force);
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
        <div class="stat-m">${data.bots} 个机器人 · 待处理备忘 ${data.memos}</div>
      </div>`;

    const rt = data.runtime || {};
    const run = $("ov-runtime");
    if (run) {
      run.innerHTML = `
        <div class="row">
          <div class="row-main">
            <div class="row-name">运行时长</div>
            <div class="row-meta">本次启动至今</div>
          </div>
          <div class="row-side mono">${duration(rt.uptime_seconds)}</div>
        </div>
        <div class="row">
          <div class="row-main">
            <div class="row-name">首次运行</div>
            <div class="row-meta">${esc(dateOf(rt.first_run_at))}</div>
          </div>
          <div class="row-side mono">${rt.age_seconds ? duration(rt.age_seconds) : "—"}</div>
        </div>
        <div class="row">
          <div class="row-main">
            <div class="row-name">启动次数</div>
            <div class="row-meta">累计</div>
          </div>
          <div class="row-side mono">${fmt(rt.starts)}</div>
        </div>`;
    }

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

    const persona = await hasPersona(data.groups);
    renderSetup(
      {
        bots: data.bots,
        groups: data.groups.length,
        hasModel: Boolean(data.settings?.main_model),
        hasPassword: Boolean(data.settings?.has_password),
        persona,
      },
      (view) => onNavigate(view),
    );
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

/** True when any group already has persona dialogue entries. */
async function hasPersona(groups: Array<{ group_id: string; bot_id?: string }>): Promise<boolean> {
  for (const g of groups.slice(0, 3)) {
    try {
      const data = await api.dialogue(g.bot_id ?? "default", g.group_id, 1);
      if (data.entries.length) return true;
    } catch {
      /* ignore */
    }
  }
  return false;
}

let onNavigate: (view: string) => void = () => {};

export function setNavigator(fn: (view: string) => void): void {
  onNavigate = fn;
}

export function overviewMeta(): { title: string; subtitle: string } {
  return { title: "概览", subtitle: "运行状态、消耗与群接入" };
}

export { $ };
