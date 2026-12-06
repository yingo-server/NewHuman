// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../api";
import { $, busy, esc, plain, toast } from "../dom";
import type { AppState, Meta } from "../state";
import type { DialogueEntry, StreamEvent } from "../types";

function modeTag(mode: "chat" | "edit"): string {
  return mode === "edit"
    ? `<span class="tag warn">EDIT</span>`
    : `<span class="tag">CHAT</span>`;
}

function bubble(who: string, text: string, extraClass = "", mode?: "chat" | "edit"): string {
  return `<div class="msg ${extraClass}">
    <div class="msg-who"><b>${esc(who)}</b>${mode ? modeTag(mode) : ""}</div>
    <div class="msg-text">${esc(plain(text))}</div>
  </div>`;
}

function postBox(): string {
  return `<details class="postbox live">
    <summary><span class="dot"></span><span data-role="label">等待生成</span></summary>
    <div class="body" data-role="body"></div>
  </details>`;
}

export async function renderEdit(state: AppState, force = false): Promise<void> {
  const select = $<HTMLSelectElement>("ed-group");
  const thread = $("ed-thread");

  try {
    const data = await api.overview(force);
    state.groups = data.groups;
    if (!state.groups.length) {
      select.innerHTML = `<option value="">暂无群</option>`;
      thread.innerHTML = `<div class="empty"><b>还没有群</b>把机器人拉进 QQ 群，或先在群里 @ 它一次。</div>`;
      return;
    }
    if (!state.group || !state.groups.some((g) => g.group_id === state.group)) {
      state.group = state.groups[0]!.group_id;
    }
    select.innerHTML = state.groups
      .map(
        (g) =>
          `<option value="${esc(g.group_id)}" ${g.group_id === state.group ? "selected" : ""}>${esc(g.note || g.group_id)}</option>`,
      )
      .join("");
    await loadHistory(state, force);
  } catch (err) {
    thread.innerHTML = `<div class="empty"><b>读取失败</b>${esc((err as Error).message)}</div>`;
  }
}

async function loadHistory(state: AppState, force = false): Promise<void> {
  const thread = $("ed-thread");
  if (!state.group) return;
  if (!thread.dataset.loaded) {
    thread.innerHTML = `<div class="skel" style="margin:8px 0;width:55%"></div>
                        <div class="skel" style="margin:8px 0;width:40%;align-self:flex-end"></div>`;
  }
  const data = await api.dialogue(state.bot, state.group, 30, force);
  thread.dataset.loaded = "1";
  const entries: DialogueEntry[] = data.entries;
  thread.innerHTML = entries.length
    ? entries
        .map((e) => {
          const who = e.role === "operator" ? "你" : e.role === "system" ? "系统" : "编辑模型";
          return bubble(who, e.text, e.role === "operator" ? "out" : "", "edit");
        })
        .join("")
    : `<div class="empty"><b>还没有人格记录</b>切到 EDIT 说第一句话，比如「这个群爱抬杠，说话短一点，别当客服」。</div>`;
  thread.scrollTop = thread.scrollHeight;
}

export function editActions(): string {
  return "";
}

export function editMeta(): Meta {
  return { title: "编辑", subtitle: "按群调整人格，先在这里演练" };
}

function setMode(state: AppState, mode: "chat" | "edit"): void {
  state.mode = mode;
  document.querySelectorAll<HTMLElement>("#ed-modes button").forEach((b) => {
    b.classList.toggle("on", b.dataset.mode === mode);
  });
  const hint = $("ed-hint");
  const input = $<HTMLTextAreaElement>("ed-input");
  if (mode === "edit") {
    hint.textContent = "EDIT 会写入这个群的人格设定，不发送到 QQ。";
    input.placeholder = "比如：说话短一点，别当客服，偶尔可以损人";
  } else {
    hint.textContent = "CHAT 只在本页演练，不会发送到 QQ。";
    input.placeholder = "比如：小林：今天上班好累";
  }
}

export function bindEdit(state: AppState): void {
  const root = $("views");

  root.addEventListener("change", (ev) => {
    const el = ev.target as HTMLElement;
    if (el.id !== "ed-group") return;
    state.group = (el as HTMLSelectElement).value;
    void loadHistory(state, true);
  });

  root.addEventListener("click", (ev) => {
    const target = ev.target as HTMLElement;
    const modeBtn = target.closest<HTMLElement>("#ed-modes button");
    if (modeBtn) {
      setMode(state, (modeBtn.dataset.mode as "chat" | "edit") ?? "chat");
      return;
    }
    if (target.closest<HTMLElement>("#ed-send")) void send(state);
  });

  root.addEventListener("keydown", (ev) => {
    const el = ev.target as HTMLElement;
    if (el.id !== "ed-input") return;
    const e = ev as KeyboardEvent;
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send(state);
    }
  });
}

async function send(state: AppState): Promise<void> {
  if (state.streaming || !state.group) return;
  const input = $<HTMLTextAreaElement>("ed-input");
  const sendBtn = $<HTMLButtonElement>("ed-send");
  const thread = $("ed-thread");
  const text = input.value.trim();
  if (!text) return;

  input.value = "";
  state.streaming = true;
  busy(sendBtn, true, "处理中");

  const empty = thread.querySelector(".empty");
  if (empty) empty.remove();

  thread.insertAdjacentHTML("beforeend", bubble("你", text, "out", state.mode));

  const reply = document.createElement("div");
  reply.className = "msg";
  reply.innerHTML = `<div class="msg-who"><b>${state.mode === "edit" ? "编辑模型" : "主对话"}</b>${modeTag(state.mode)}</div>
                    <div class="msg-text"></div>`;
  thread.appendChild(reply);
  const replyText = reply.querySelector<HTMLElement>(".msg-text")!;

  // visible send receipt, replaced by the reply once it arrives
  const receipt = document.createElement("div");
  receipt.className = "msg-status";
  receipt.innerHTML = `<span class="spinner"></span>已发送 · 等待模型响应`;
  thread.appendChild(receipt);

  let post: HTMLDetailsElement | null = null;
  let postLabel: HTMLElement | null = null;
  let postBody: HTMLElement | null = null;
  if (state.mode === "chat") {
    thread.insertAdjacentHTML("beforeend", postBox());
    post = thread.querySelector<HTMLDetailsElement>(".postbox.live");
    postLabel = post?.querySelector<HTMLElement>('[data-role="label"]') ?? null;
    postBody = post?.querySelector<HTMLElement>('[data-role="body"]') ?? null;
  }
  thread.scrollTop = thread.scrollHeight;

  const finish = () => {
    state.streaming = false;
    busy(sendBtn, false);
  };

  try {
    await api.streamTurn(state.bot, state.group, text, state.mode, (ev: StreamEvent) => {
      if (ev.type === "delta") {
        if (receipt.isConnected) receipt.remove();
        replyText.textContent = (replyText.textContent ?? "") + ev.text;
      } else if (ev.type === "stage") {
        if (postLabel) {
          postLabel.textContent =
            ev.stage === "post" ? "后处理中…" : ev.stage === "edit" ? "生成中…" : "生成中…";
        }
      } else if (ev.type === "final") {
        if (receipt.isConnected) {
          receipt.className = "msg-status ok";
          receipt.innerHTML = ev.decision === "refuse"
            ? `已发送 · 后处理拒绝，未发布`
            : state.mode === "edit"
              ? `已发送 · 已写入人格`
              : `已发送 · 后处理通过`;
        }
        if (state.mode === "edit") {
          post?.remove();
          if (ev.final_text) replyText.textContent = ev.final_text;
        } else {
          const refused = ev.decision === "refuse";
          replyText.textContent = ev.final_text || "（未发送）";
          if (refused) reply.classList.add("refused");
          if (post) {
            post.classList.remove("live");
            post.classList.toggle("refuse", refused);
            post.open = refused;
            if (postLabel) {
              postLabel.textContent = refused
                ? `未发送 · ${ev.category}${ev.reason ? ` · ${ev.reason}` : ""}`
                : `已通过 · ${ev.decision}`;
            }
            if (postBody) postBody.textContent = JSON.stringify(ev, null, 2);
          }
        }
      } else if (ev.type === "error") {
        receipt.className = "msg-status bad";
        receipt.textContent = `失败 · ${ev.message || "未知错误"}`;
        toast(ev.message || "出错了", true);
      }
      thread.scrollTop = thread.scrollHeight;
    });

    if (state.mode === "edit") await loadHistory(state);
  } catch (err) {
    receipt.className = "msg-status bad";
    receipt.textContent = `失败 · ${(err as Error).message}`;
    toast(`发送失败：${(err as Error).message}`, true);
    if (postLabel) postLabel.textContent = "发送失败";
  } finally {
    finish();
  }
}
