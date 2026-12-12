// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { req } from "./api";
import { state } from "./state";
import { nearBottom, scrollBottom } from "./dom";
import { threadHtml } from "../views/chats";

export async function refreshThreadLive(force = false): Promise<void> {
  if (state.view !== "groups" || state.subpane !== "transcript" || !state.bot || !state.group || (state.sending && !force) || document.hidden || state.liveBusy) return;
  if (state.msgQuery || state.msgOffset > 0) return; // historical page / search: don't overwrite with the latest
  state.liveBusy = true;
  try {
    const q = new URLSearchParams({ limit: String(state.msgLimit), offset: "0" });
    const msgs = await req<any>(`/api/groups/${encodeURIComponent(state.bot)}/${encodeURIComponent(state.group)}/messages?${q}`);
    const box = document.getElementById("thread");
    if (!box) return;
    if (box.querySelector("details[open], .msg-text.expanded")) return;
    const html = threadHtml(msgs.records ?? []);
    if (box.innerHTML === html) return;
    const stick = nearBottom();
    box.innerHTML = html;
    if (stick) scrollBottom();
  } catch { /* 静默：下一轮再试 */ }
  finally { state.liveBusy = false; }
}

