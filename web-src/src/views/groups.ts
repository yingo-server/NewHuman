// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../api";
import { $, clock, dayLabel, delegate, dialog, esc, plain, toast } from "../dom";
import type { AppState, Meta } from "../state";
import type { MessageRecord, TurnDetail } from "../types";

function statusTag(rec: MessageRecord): string {
  if (rec.status === "replaced") return `<span class="tag warn">后处理改写</span>`;
  if (rec.status === "refused") return `<span class="tag bad">未发送</span>`;
  return "";
}

function renderRecord(rec: MessageRecord, index: number, prev: MessageRecord | null): string {
  const day = !prev || dayLabel(prev.ts) !== dayLabel(rec.ts)
    ? `<div class="day">${esc(dayLabel(rec.ts))}</div>`
    : "";

  if (rec.dir === "in") {
    const tail = (rec.sender_id ?? "").slice(-4);
    const name = rec.sender_name || rec.sender_id || "unknown";
    // the name often *is* the id tail when QQ gives no nickname; do not repeat it
    const showTail = tail && !name.includes(tail);
    return `${day}<div class="msg" data-idx="${index}">
      <div class="msg-who">
        <b>${esc(name)}</b>
        ${showTail ? `<span class="msg-id">${esc(tail)}</span>` : ""}
        ${rec.rate_limited ? `<span class="tag">限流</span>` : ""}
      </div>
      <div class="msg-text">${esc(plain(rec.raw_text))}</div>
    </div>`;
  }

  const refused = rec.status === "refused";
  const text = refused ? rec.reason || "未发送" : rec.post_text || rec.raw_text;
  const canExpand = Boolean(rec.turn_id);

  return `${day}<div class="msg out ${refused ? "refused" : ""} ${canExpand ? "click" : ""}"
       data-idx="${index}" data-turn="${esc(rec.turn_id ?? "")}">
    <div class="msg-who">
      <span class="msg-id">${clock(rec.ts)}</span>
      <b>我</b>
      ${statusTag(rec)}
    </div>
    <div class="msg-text">${esc(plain(text))}</div>
    ${
      canExpand
        ? `<div class="split" hidden>
             <div>
               <h4>原始输出</h4>
               <pre data-part="raw">${esc(plain(rec.raw_text))}</pre>
               <button class="linkbtn" data-act="trace" data-part="raw">查看过程</button>
             </div>
             <div>
               <h4>${refused ? "后处理判定" : "后处理输出"}</h4>
               <pre data-part="post">${esc(plain(rec.post_text || rec.reason || "—"))}</pre>
               <button class="linkbtn" data-act="trace" data-part="post">查看过程</button>
             </div>
           </div>`
        : ""
    }
  </div>`;
}

export async function renderGroups(state: AppState, force = false): Promise<void> {
  const list = $("gp-list");
  const thread = $("gp-thread");
  const nameEl = $("gp-name");
  const subEl = $("gp-sub");

  // show a placeholder only when there is nothing on screen yet
  if (!thread.innerHTML.trim()) {
    list.innerHTML = `<div class="skel" style="margin:10px 12px"></div>`;
    thread.innerHTML = `<div class="skel" style="margin:8px 0;width:60%"></div>
                        <div class="skel" style="margin:8px 0;width:45%;align-self:flex-end"></div>
                        <div class="skel" style="margin:8px 0;width:70%"></div>`;
  }

  try {
    const data = await api.overview(force);
    state.groups = data.groups;
    if (!state.groups.length) {
      list.innerHTML = `<div class="empty"><b>暂未接入群</b>把机器人拉进 QQ 群并 @ 它一次。</div>`;
      thread.innerHTML = "";
      nameEl.textContent = "—";
      subEl.textContent = "";
      return;
    }
    const current = state.groups.find((g) => g.group_id === state.group);
    if (!current) {
      const first = state.groups[0]!;
      state.group = first.group_id;
      state.bot = first.bot_id ?? "default";
    } else {
      state.bot = current.bot_id ?? "default";
    }

    list.innerHTML = state.groups
      .map(
        (g) => `
      <div class="row click ${g.group_id === state.group ? "on" : ""}"
           data-gid="${esc(g.group_id)}">
        <div class="row-main">
          <div class="row-name">${esc(g.note || g.group_id)}</div>
          <div class="row-meta">${g.out_count} 条回复</div>
        </div>
        <div class="row-side nowrap">${clock(g.last_active_at)}</div>
      </div>`,
      )
      .join("");

    await loadThread(state, force);
  } catch (err) {
    list.innerHTML = "";
    thread.innerHTML = `<div class="empty"><b>读取失败</b>${esc((err as Error).message)}</div>`;
  }
}

async function loadThread(state: AppState, force = false): Promise<void> {
  const thread = $("gp-thread");
  const nameEl = $("gp-name");
  const subEl = $("gp-sub");
  if (!state.group) return;

  const data = await api.messages(state.bot, state.group, 200, force);
  nameEl.textContent = data.group.note || state.group;
  subEl.textContent = state.group;

  if (!data.records.length) {
    thread.innerHTML = `<div class="empty"><b>还没有消息</b>在群里 @ 机器人，或去编辑页演练。</div>`;
    return;
  }

  let html = "";
  let prev: MessageRecord | null = null;
  data.records.forEach((rec, index) => {
    html += renderRecord(rec, index, prev);
    prev = rec;
  });
  thread.innerHTML = html;
  thread.scrollTop = thread.scrollHeight;
}

export function groupsActions(): string {
  return `<button class="btn" data-act="refresh">刷新</button>`;
}

export async function onGroupsAction(act: string, state: AppState): Promise<void> {
  if (act === "refresh") await renderGroups(state);
}

export function groupsMeta(): Meta {
  return { title: "群聊", subtitle: "只读记录：群友说的话与机器人的回复" };
}

/** Wire delegated interactions inside the groups view. */
export function bindGroups(state: AppState): void {
  const root = $("views");

  delegate(root, "#gp-list [data-gid]", (target) => {
    state.group = target.dataset.gid ?? "";
    void renderGroups(state);
  });

  // long press / right click to edit the note
  let timer: number | undefined;
  const startPress = (ev: Event) => {
    const row = (ev.target as HTMLElement).closest<HTMLElement>("[data-gid]");
    if (!row) return;
    timer = window.setTimeout(() => editNote(state, row.dataset.gid ?? ""), 600);
  };
  const stopPress = () => {
    if (timer !== undefined) window.clearTimeout(timer);
  };
  root.addEventListener("pointerdown", startPress);
  root.addEventListener("pointerup", stopPress);
  root.addEventListener("pointercancel", stopPress);
  root.addEventListener("contextmenu", (ev) => {
    const row = (ev.target as HTMLElement).closest<HTMLElement>("[data-gid]");
    if (!row) return;
    ev.preventDefault();
    editNote(state, row.dataset.gid ?? "");
  });

  // Single handler: the trace button lives inside the clickable bubble, so a
  // second listener on the same root would still toggle the bubble.
  root.addEventListener("click", (ev) => {
    const target = ev.target as HTMLElement;

    const traceBtn = target.closest<HTMLElement>('#gp-thread [data-act="trace"]');
    if (traceBtn) {
      const msg = traceBtn.closest<HTMLElement>(".msg");
      if (!msg) return;
      const split = msg.querySelector<HTMLElement>(".split");
      if (split) split.hidden = false;   // make sure the panel stays open
      const part = traceBtn.dataset.part ?? "raw";
      const pre = msg.querySelector<HTMLElement>(`pre[data-part="${part}"]`);
      const turnId = msg.dataset.turn ?? "";
      if (!pre || !turnId) return;
      traceBtn.textContent = "加载中…";
      void loadTrace(state, turnId, pre).finally(() => {
        traceBtn.textContent = "查看过程";
      });
      return;
    }

    const msg = target.closest<HTMLElement>("#gp-thread .msg.out.click");
    if (!msg) return;
    const split = msg.querySelector<HTMLElement>(".split");
    if (split) split.hidden = !split.hidden;
  });
}

async function loadTrace(
  state: AppState,
  turnId: string,
  pre: HTMLElement,
): Promise<void> {
  const original = pre.textContent ?? "";
  pre.textContent = "加载中…";
  try {
    const detail: TurnDetail = await api.turn(state.bot, state.group, turnId);
    pre.textContent = detail.steps
      .map((s) => JSON.stringify(s, null, 2))
      .join("\n\n");
  } catch (err) {
    pre.textContent = `读取失败：${(err as Error).message}\n\n${original}`;
  }
}

function editNote(state: AppState, groupId: string): void {
  const current = state.groups.find((g) => g.group_id === groupId);
  dialog({
    title: "群备注",
    body: `给 ${groupId} 起一个你认得出的名字。留空则直接显示群 ID。`,
    confirmLabel: "保存",
    value: current?.note ?? "",
    placeholder: "例如：大学同学群",
    onConfirm: async (value) => {
      await api.setNote(state.bot, groupId, value);
      toast("备注已保存");
      state.group = groupId;
      await renderGroups(state);
    },
  });
}
