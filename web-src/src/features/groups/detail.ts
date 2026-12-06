// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../../core/api";
import { ms, num, percent } from "../../core/format";
import { esc } from "../../core/html";
import { store } from "../../core/store";
import { button, empty, errorBox, segmented, skeleton } from "../../ui/blocks";
import { messageHtml } from "./bubble";

export type DetailTab = "chat" | "persona" | "security" | "stats";

const TABS: Array<{ id: DetailTab; label: string }> = [
  { id: "chat", label: "对话" },
  { id: "persona", label: "人格" },
  { id: "security", label: "安全" },
  { id: "stats", label: "统计" },
];

export function detailHeader(group: { group_id: string; note?: string }, tab: DetailTab): string {
  const name = group.note || group.group_id;
  return `<div class="detail-head">
    <div class="detail-title">
      <span class="back" data-act="goto-groups">‹</span>
      <b>${esc(name)}</b>
      <span class="mono muted">${esc(group.group_id.slice(-8))}</span>
    </div>
    <div class="seg" data-seg="detail-tab">${TABS.map((t) =>
      `<button data-value="${t.id}" class="${t.id === tab ? "on" : ""}">${t.label}</button>`).join("")}</div>
  </div>`;
}

export async function renderGroupDetail(tab: DetailTab, force = false): Promise<string> {
  const bot = store.bot || "default";
  const group = store.group;
  if (!group) return errorBox("没有选中群");

  try {
    if (tab === "chat") return await chatPanel(bot, group, force);
    if (tab === "persona") return await personaPanel(bot, group, force);
    if (tab === "security") return await securityPanel(bot, group, force);
    return await statsPanel(bot, group, force);
  } catch (err) {
    return errorBox((err as Error).message);
  }
}

/* ---------- 对话 ---------- */

async function chatPanel(bot: string, group: string, force: boolean): Promise<string> {
  const data = await api.messages(bot, group, 200, force);
  return `<div class="card flush">
    <div class="card-head">
      <div class="card-title">对话记录</div>
      <div class="card-note">点开机器人消息可看原始输出与后处理输出</div>
    </div>
    <div class="thread" id="thread">${messageHtml(data.records)}</div>
  </div>`;
}

/* ---------- 人格 ---------- */

async function personaPanel(bot: string, group: string, force: boolean): Promise<string> {
  const data = await api.dialogue(bot, group, 40, force);
  const entries = data.entries ?? [];
  const history = entries.length
    ? entries
        .map((e) => {
          const who = e.role === "operator" ? "你" : e.role === "system" ? "系统" : "机器人";
          const cls = e.role === "operator" ? "out" : "";
          return `<div class="msg ${cls}">
            <div class="msg-who"><b>${esc(who)}</b></div>
            <div class="msg-text">${esc(e.text)}</div>
          </div>`;
        })
        .join("")
    : `<div class="empty"><b>还没有人格设定</b>在下面说第一句话，比如「这个群爱抬杠，说话短一点，别当客服」。</div>`;

  return `<div class="card flush">
    <div class="card-head">
      <div class="card-title">人格与演练</div>
      <div class="card-note">EDIT 会改写人格，CHAT 只演练不发群</div>
    </div>
    <div class="thread" id="thread">${history}</div>
    <div class="composer">
      <div class="composer-modes" id="modes">${segmented("composer-mode", [
        { value: "chat", label: "CHAT 演练" },
        { value: "edit", label: "EDIT 改人格" },
      ], (store as unknown as { mode: "chat" | "edit" }).mode)}</div>
      <div class="composer-row">
        <textarea id="composer-input" rows="2"
          placeholder="${(store as unknown as { mode: "chat" | "edit" }).mode === "edit" ? "说你想让它变成什么样" : "贴一句群友会说的话，看它怎么接"}"></textarea>
        <button class="btn primary" id="composer-send" data-act="send">发送</button>
      </div>
      <div class="composer-foot">
        <span id="composer-hint">${
          (store as unknown as { mode: "chat" | "edit" }).mode === "edit"
            ? "EDIT 结果写入人格，不发到 QQ"
            : "CHAT 结果不发到 QQ，只在本页显示"
        }</span>
      </div>
    </div>
  </div>`;
}

/* ---------- 安全 ---------- */

async function securityPanel(bot: string, group: string, force: boolean): Promise<string> {
  const data = await api.security(bot, group, force);
  const rows = data.filtered ?? [];
  const events = data.events ?? [];

  const blocked = rows.length
    ? `<div class="list">${rows
        .map(
          (b) => `<div class="row">
            <div class="row-main">
              <div class="row-name mono">${esc(b.sender_id)}</div>
              <div class="row-meta">${esc(
                b.permanent ? "长期锁定" : b.expired ? "已过期" : `剩余 ${ms((b.remaining ?? 0) * 1000)}`,
              )}</div>
            </div>
            ${
              b.expired
                ? ""
                : button("解除", {
                    act: "unblock",
                    variant: "ghost",
                    size: "sm",
                    data: { user: b.sender_id },
                  })
            }
          </div>`,
        )
        .join("")}</div>`
    : empty("没有账号被限制", "注入或越权尝试会被记录在这里。");

  const log = events.length
    ? `<div class="list">${events
        .slice(-20)
        .reverse()
        .map(
          (e) => `<div class="row">
            <div class="row-main">
              <div class="row-name">${esc(e.kind ?? "event")}</div>
              <div class="row-meta">${esc(e.note ?? e.action ?? "")}</div>
            </div>
            <div class="row-side mono nowrap">${esc(new Date(e.ts * 1000).toLocaleString())}</div>
          </div>`,
        )
        .join("")}</div>`
    : empty("没有安全事件", "一切正常。");

  return `<div class="stack">
    <div class="card">
      <div class="card-head"><div class="card-title">限制中的账号</div></div>
      ${blocked}
    </div>
    <div class="card">
      <div class="card-head"><div class="card-title">处置记录</div></div>
      ${log}
    </div>
  </div>`;
}

/* ---------- 统计 ---------- */

async function statsPanel(bot: string, group: string, force: boolean): Promise<string> {
  const d = await api.analytics(bot, group, force);
  const total = d.turns || 0;
  const bars = (d.hourly ?? []).map((n, i) => ({ n, i }));
  const peak = Math.max(1, ...bars.map((b) => b.n));

  const cards = [
    { k: "总轮次", v: num(total) },
    { k: "通过率", v: total ? percent(d.pass_rate ?? 0) : "—" },
    { k: "拒绝率", v: total ? percent(d.refuse_rate ?? 0) : "—" },
    { k: "平均延迟", v: d.latency_ms?.avg ? ms(d.latency_ms.avg) : "—" },
  ]
    .map(
      (c) => `<div class="stat"><div class="stat-k">${esc(c.k)}</div><div class="stat-v">${esc(
        String(c.v),
      )}</div></div>`,
    )
    .join("");

  const byModel = Object.entries(d.by_model ?? {})
    .sort((a, b) => b[1] - a[1])
    .map(
      ([k, v]) => `<div class="row">
        <div class="row-main"><div class="row-name mono">${esc(k)}</div></div>
        <div class="row-side">${num(v)}</div>
      </div>`,
    )
    .join("");

  return `<div class="stack">
    <div class="g4">${cards}</div>
    <div class="card">
      <div class="card-head">
        <div class="card-title">24 小时分布</div>
        <div class="card-note">峰值 ${peak}</div>
      </div>
      <div class="chart">${bars
        .map(
          (b) =>
            `<div class="bar" style="height:${Math.round((b.n / peak) * 100)}%" title="${b.i} 点：${b.n}"></div>`,
        )
        .join("")}</div>
      <div class="chart-axis"><span>0</span><span>6</span><span>12</span><span>18</span><span>23</span></div>
    </div>
    ${byModel ? `<div class="card"><div class="card-head"><div class="card-title">按模型</div></div><div class="list">${byModel}</div></div>` : ""}
  </div>`;
}

export const __skeleton = skeleton;
export { button };
