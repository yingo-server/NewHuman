// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { req } from "./api";
import { state } from "./state";
import { nearBottom, scrollBottom } from "./dom";
import { threadHtml } from "../views/chats";

export async function refreshThreadLive(force = false): Promise<void> {
  if (state.view !== "groups" || state.subpane !== "transcript" || !state.bot || !state.group || (state.sending && !force) || document.hidden || state.liveBusy) return;
  state.liveBusy = true;
  try {
    const msgs = await req<any>(`/api/groups/${encodeURIComponent(state.bot)}/${encodeURIComponent(state.group)}/messages?limit=200`);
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

