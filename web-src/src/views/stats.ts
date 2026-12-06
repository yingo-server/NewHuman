// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../api";
import { $, esc } from "../dom";
import type { AppState, Meta } from "../state";

export function statsMeta(): Meta {
  return { title: "统计", subtitle: "成功率、延迟与时段分布" };
}

export function statsActions(): string {
  return `<button class="btn" data-act="refresh">刷新</button>`;
}

export async function renderStats(state: AppState, force = false): Promise<void> {
  const cards = $("stt-cards");
  const chart = $("stt-hourly");
  const tables = $("stt-tables");

  if (!state.bot || !state.group) {
    cards.innerHTML = `<div class="empty" style="grid-column:1/-1"><b>未选择群</b>先在上方选一个群。</div>`;
    chart.innerHTML = "";
    tables.innerHTML = "";
    return;
  }

  cards.innerHTML = `<div class="skel" style="grid-column:1/-1"></div>`;
  try {
    const d = await api.analytics(state.bot, state.group, force);

    cards.innerHTML = `
      ${card("总轮次", d.turns)}
      ${card("通过率", `${(d.pass_rate * 100).toFixed(1)}%`)}
      ${card("拒绝率", `${(d.refuse_rate * 100).toFixed(1)}%`)}
      ${card("平均延迟", `${d.latency_ms.avg} ms`)}
      ${card("P50", `${d.latency_ms.p50} ms`)}
      ${card("P95", `${d.latency_ms.p95} ms`)}`;

    const peak = Math.max(1, ...d.hourly);
    chart.innerHTML = `
      <div class="bars">
        ${d.hourly
          .map(
            (n, h) => `<div class="bar" title="${h}:00 · ${n} 轮">
              <span style="height:${Math.round((n / peak) * 100)}%"></span>
              <em>${h}</em>
            </div>`,
          )
          .join("")}
      </div>
      <div class="hint">今日各小时的对话轮次</div>`;

    const rows = (obj: Record<string, number>) =>
      Object.entries(obj)
        .sort((a, b) => b[1] - a[1])
        .map(([k, v]) => `<div class="row"><div class="row-main"><div class="row-name mono">${esc(k)}</div></div><div class="row-side mono">${v}</div></div>`)
        .join("") || `<div class="empty">暂无数据</div>`;

    tables.innerHTML = `
      <div class="card">
        <div class="card-head"><div class="card-title">判定结果</div></div>
        <div class="list">
          ${Object.entries(d.outcome)
            .map(([k, v]) => `<div class="row"><div class="row-main"><div class="row-name">${esc(k)}</div></div><div class="row-side mono">${v}</div></div>`)
            .join("")}
        </div>
      </div>
      <div class="card">
        <div class="card-head"><div class="card-title">拒绝类别</div></div>
        <div class="list">${rows(d.by_category)}</div>
      </div>
      <div class="card">
        <div class="card-head"><div class="card-title">模型调用</div></div>
        <div class="list">${rows(d.by_model)}</div>
      </div>`;
  } catch (err) {
    cards.innerHTML = `<div class="empty" style="grid-column:1/-1"><b>读取失败</b>${esc((err as Error).message)}</div>`;
  }
}

function card(k: string, v: string | number): string {
  return `<div class="stat"><div class="stat-k">${esc(k)}</div><div class="stat-v">${esc(String(v))}</div></div>`;
}
