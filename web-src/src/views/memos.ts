// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../api";
import { $, busy, esc, plain, timeAgo, toast } from "../dom";
import type { AppState, Meta } from "../state";
import type { Memo } from "../types";

export async function renderMemos(state: AppState, force = false): Promise<void> {
  const host = $("mm-list");
  host.innerHTML = `<div class="skel" style="margin-bottom:10px"></div><div class="skel"></div>`;

  try {
    const data = await api.memos(force);
    const memos: Memo[] = data.memos;
    state.setMemoCount(memos.filter((m) => !m.read).length);

    if (!memos.length) {
      host.innerHTML = `<div class="empty"><b>没有待处理的备忘</b>后处理只有在认为问题会复发时才会写备忘。</div>`;
      return;
    }

    host.innerHTML = memos
      .map(
        (m) => `
      <div class="memo ${m.read ? "" : "unread"}" data-gid="${esc(m.group_id)}" data-bot="${esc(m.bot_id ?? "")}" data-mid="${esc(m.id)}">
        <div class="memo-head">
          <div class="row-main">
            <div class="row-name">${esc(m.group_note || m.group_id)}</div>
            <div class="row-meta">${esc(m.group_id)} · ${esc(m.category)} · ${timeAgo(m.ts)}</div>
          </div>
          <span class="tag ${m.severity === "serious" ? "bad" : "warn"}">${esc(m.severity)}</span>
        </div>
        <div class="memo-reason">${esc(plain(m.reason))}</div>
        <label class="field">
          <span>建议写入主对话的内容</span>
          <textarea class="textarea" data-role="suggest">${esc(m.suggested)}</textarea>
        </label>
        <div class="memo-foot">
          <button class="btn sm danger" data-act="reject">驳回</button>
          <button class="btn sm primary" data-act="approve">发送到主对话</button>
        </div>
      </div>`,
      )
      .join("");

    for (const m of memos.filter((x) => !x.read)) {
      void api.memoRead(m.bot_id, m.group_id, m.id);
    }
  } catch (err) {
    host.innerHTML = `<div class="empty"><b>读取失败</b>${esc((err as Error).message)}</div>`;
  }
}

export function memosActions(): string {
  return `<button class="btn" data-act="refresh">刷新</button>`;
}

export async function onMemosAction(act: string, state: AppState): Promise<void> {
  if (act === "refresh") await renderMemos(state);
}

export function memosMeta(): Meta {
  return { title: "备忘", subtitle: "后处理认为会复发的问题，确认后才写入主对话" };
}

export function bindMemos(state: AppState): void {
  const host = $("views");

  host.addEventListener("click", async (ev) => {
    const btn = (ev.target as HTMLElement).closest<HTMLButtonElement>("[data-act]");
    if (!btn) return;
    const card = btn.closest<HTMLElement>(".memo");
    if (!card) return;

    const groupId = card.dataset.gid ?? "";
    const botId = card.dataset.bot ?? "";
    const memoId = card.dataset.mid ?? "";
    const textarea = card.querySelector<HTMLTextAreaElement>('[data-role="suggest"]');
    const act = btn.dataset.act;

    if (act === "approve") {
      const suggested = textarea?.value.trim() ?? "";
      if (!suggested) {
        toast("内容不能为空", true);
        return;
      }
      busy(btn, true, "写入中");
      try {
        await api.memoApprove(botId, groupId, memoId, suggested);
        toast("已写入主对话");
        await renderMemos(state);
      } catch (err) {
        toast(`写入失败：${(err as Error).message}`, true);
        busy(btn, false);
      }
      return;
    }

    if (act === "reject") {
      busy(btn, true, "处理中");
      try {
        await api.memoReject(botId, groupId, memoId);
        toast("已驳回");
        await renderMemos(state);
      } catch (err) {
        toast(`驳回失败：${(err as Error).message}`, true);
        busy(btn, false);
      }
    }
  });
}
