// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { clock, dayLabel, plain } from "../../core/format";
import { esc } from "../../core/html";
import type { Message } from "../../core/types";

/** One inbound message. Read-only. */
export function inBubble(rec: Message, withDay: boolean): string {
  const day = withDay ? `<div class="day">${esc(dayLabel(rec.ts))}</div>` : "";
  const tail = (rec.sender_id ?? "").slice(-4);
  const name = rec.sender_name || rec.sender_id || "unknown";
  const showTail = Boolean(tail) && !name.includes(tail);
  return `${day}<div class="msg" data-msg="${esc(rec.id)}">
    <div class="msg-who">
      <b>${esc(name)}</b>
      ${showTail ? `<span class="mono">${esc(tail)}</span>` : ""}
      <span>${esc(clock(rec.ts))}</span>
      ${rec.rate_limited ? `<span class="tag">限流</span>` : ""}
    </div>
    <div class="msg-text">${esc(plain(rec.raw_text))}</div>
  </div>`;
}

/** One outbound message. Expandable when a turn id exists. */
export function outBubble(rec: Message, withDay: boolean): string {
  const day = withDay ? `<div class="day">${esc(dayLabel(rec.ts))}</div>` : "";
  const refused = rec.status === "refused";
  const replaced = rec.status === "replaced";
  const shown = refused ? rec.reason || "未发送" : rec.post_text || rec.raw_text;
  const canSplit = Boolean(rec.turn_id);

  return `${day}<div class="msg out ${refused ? "refused" : ""} ${canSplit ? "click" : ""}"
      data-msg="${esc(rec.id)}" data-turn="${esc(rec.turn_id ?? "")}">
    <div class="msg-who">
      <span>${esc(clock(rec.ts))}</span>
      <b>我</b>
      ${refused ? `<span class="tag bad">未发送</span>` : ""}
      ${replaced ? `<span class="tag warn">已改写</span>` : ""}
    </div>
    <div class="msg-text">${esc(plain(shown))}</div>
    ${
      canSplit
        ? `<div class="split" hidden>
            <div>
              <h4>原始输出</h4>
              <pre data-part="raw">${esc(plain(rec.raw_text))}</pre>
              <button class="btn ghost sm" data-trace="raw">查看过程</button>
            </div>
            <div>
              <h4>${refused ? "判定原因" : "后处理输出"}</h4>
              <pre data-part="post">${esc(plain(rec.post_text || rec.reason || "—"))}</pre>
              <button class="btn ghost sm" data-trace="post">查看过程</button>
            </div>
          </div>`
        : ""
    }
  </div>`;
}

export function messageHtml(records: Message[]): string {
  if (!records.length) {
    return `<div class="empty"><b>还没有消息</b>@ 一次机器人，或用「人格」页演练。</div>`;
  }
  let last = "";
  return records
    .map((rec) => {
      const day = dayLabel(rec.ts);
      const withDay = day !== last;
      last = day;
      return rec.dir === "in" ? inBubble(rec, withDay) : outBubble(rec, withDay);
    })
    .join("");
}
