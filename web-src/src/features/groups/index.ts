// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { ago, num } from "../../core/format";
import { esc } from "../../core/html";
import { store } from "../../core/store";
import type { Group } from "../../core/types";
import { button, empty, errorBox } from "../../ui/blocks";

/** Group list. One row per group. */
export async function renderGroupList(force = false): Promise<string> {
  let groups: Group[] = [];
  try {
    await store.ensureGroups(force);
    groups = store.groups;
  } catch (err) {
    return errorBox((err as Error).message);
  }

  if (!groups.length) {
    return `<div class="card">${empty(
      "还没有群接入",
      "把机器人拉进 QQ 群，然后 @ 它一次。之后这里会自动出现。",
      button("查看机器人", { act: "goto-bots", variant: "primary", size: "sm" }),
    )}</div>`;
  }

  return `<div class="card">
    <div class="card-head">
      <div class="card-title">已接入 ${groups.length} 个群</div>
      <div class="card-note">点进去看对话、改人格</div>
    </div>
    <div class="list">
      ${groups
        .map((g) => {
          const pending = g.memo_unread ?? 0;
          return `<div class="row click" data-open="${esc(g.group_id)}" data-bot="${esc(
            g.bot_id ?? "default",
          )}">
            <div class="row-main">
              <div class="row-name">${esc(g.note || g.group_id)}</div>
              <div class="row-meta">
                收 ${num(g.in_count)} · 发 ${num(g.out_count)} · 最后活动 ${esc(ago(g.last_active_at))}
              </div>
            </div>
            ${pending ? `<span class="tag bad">${pending}</span>` : ""}
            <div class="row-side nowrap">${esc(
              g.protocol === "qq_official" ? "@ 触发" : "全量",
            )}</div>
          </div>`;
        })
        .join("")}
    </div>
  </div>`;
}
