// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t } from "../i18n";
import { req } from "../core/api";
import { state } from "../core/state";
import { card, clock, esc, kv, num } from "../core/dom";

export function picker(bots: any[] = [], groups: any[] = []): string {
  if (!bots.length) return `<div class="notice warn">${t("chats.no_bots")}</div>`;
  const mine = groups.filter((g: any) => (g.bot_id || "default") === state.bot);
  if (!mine.length) return `<div class="notice warn">${t("chats.no_sessions")}</div>`;
  return `<div class="toolbar" style="margin:0;gap:8px">
    <label class="field" style="margin:0;flex:0 0 150px"><span>${t("chats.bot")}</span>
      <select id="bot-select">${bots.map((b: any) => `<option value="${esc(b.id)}"${b.id === state.bot ? " selected" : ""}>${esc(b.name || b.id)}</option>`).join("")}</select></label>
    <div class="field" style="margin:0;flex:1 1 auto"><span class="label-line">${t("chats.session")}
      <button class="link picker-rename" data-act="group-note">${t("chats.rename")}</button></span>
      <select id="group-select" style="width:100%">${mine.map((g: any) => {
        const v = g.session_id || g.group_id;
        const kind = g.kind === "private" ? t("chats.private") : t("chats.group");
        const label = (g.note ? `${g.note} · ` : "") + kind + " " + String(g.group_id).slice(-6);
        return `<option value="${esc(v)}"${v === state.group ? " selected" : ""} data-raw>${esc(label)}</option>`;
      }).join("")}</select></div>
  </div>`;
}

function bubble(m: any): string {
  const out = m.dir === "out";
  if (!out) {
    const who = m.sender_name || m.sender_id || t("chats.member");
    const last4 = m.sender_id ? String(m.sender_id).slice(-4) : "";
    const tail = last4 && who !== last4 ? last4 : "";
    return `<div class="msg in">
      <div class="msg-head"><b>${esc(who)}</b><span class="mono">${esc(tail)}</span><span>${clock(m.ts)}</span></div>
      <div class="msg-text${String(m.raw_text || "").length > 160 ? " clamp" : ""}" data-raw>${esc(m.raw_text)}</div>
      ${String(m.raw_text || "").length > 160 ? `<button class="link msg-more" data-act="msg-more">${t("chats.more")}</button>` : ""}
    </div>`;
  }
  if (m.status === "refused") {
    return `<div class="msg out refused">
      <div class="msg-head"><b>${t("chats.blocked")}</b><span>${clock(m.ts)}</span></div>
      <div class="msg-text" data-raw>${esc(m.reason || t("chats.blocked"))}</div>
      <details><summary>${t("chats.raw")}</summary><pre>${esc(m.raw_text || "")}</pre></details>
    </div>`;
  }
  return `<div class="msg out">
    <div class="msg-head"><b>${t("chats.bot")}</b><span>${clock(m.ts)}</span></div>
    <div class="msg-text${String(m.post_text || m.raw_text || "").length > 160 ? " clamp" : ""}" data-raw>${esc(m.post_text || m.raw_text)}</div>
    ${String(m.post_text || m.raw_text || "").length > 160 ? `<button class="link msg-more" data-act="msg-more">${t("chats.more")}</button>` : ""}
    <details><summary>${t("chats.raw_and_post")}</summary>
      <div class="muted">${t("chats.raw")}</div><pre>${esc(m.raw_text || "")}</pre>
      <div class="muted">${t("chats.post_result")}</div><pre>${esc(m.post_text || "")}</pre>
    </details>
    ${m.turn_id ? `<div class="toolbar" style="margin-top:6px"><button data-act="turn-detail" data-turn="${esc(m.turn_id)}">${t("chats.view_turn")}</button></div>` : ""}
  </div>`;
}

export function threadHtml(records: any[], emptyMsg?: string): string {
  const recs = [...(records ?? [])];
  if (state.order === "desc") recs.reverse();
  return recs.map(bubble).join("") || `<div class="notice">${esc(emptyMsg || t("chats.no_messages"))}</div>`;
}
export async function renderChats(): Promise<string> {
  const [allGroups, botList] = await Promise.all([
    req<any>("/api/groups").catch(() => ({ groups: [] })),
    req<any>("/api/bots").catch(() => ({ bots: [] })),
  ]);
  const gs = allGroups.groups ?? [];
  const bs = botList.bots ?? [];
  if (!bs.length) return card(t("chats.title"), `${picker(bs, gs)}`);
  if (!bs.some((b: any) => b.id === state.bot)) state.bot = bs[0].id;
  const mine = gs.filter((g: any) => (g.bot_id || "default") === state.bot);
  if (!mine.some((g: any) => (g.session_id || g.group_id) === state.group)) {
    state.group = mine[0] ? (mine[0].session_id || mine[0].group_id) : "";
  }
  if (!state.group) return card(t("chats.title"), `${picker(bs, gs)}`);
  const B = encodeURIComponent(state.bot), G = encodeURIComponent(state.group);
  const q = new URLSearchParams({
    limit: String(state.msgLimit), offset: String(state.msgOffset),
  });
  if (state.msgQuery) q.set("query", state.msgQuery);
  const [msgs, dlg, sc, an] = await Promise.all([
    req<any>(`/api/groups/${B}/${G}/messages?${q}`).catch(() => ({ records: [], total: 0 })),
    req<any>(`/api/dialogue/${B}/${G}?limit=100`).catch(() => ({ entries: [] })),
    req<any>(`/api/security/${B}/${G}`).catch(() => ({ filtered: [], events: [] })),
    req<any>(`/api/analytics/${B}/${G}`).catch(() => ({})),
  ]);

  const total = Number(msgs.total ?? msgs.records?.length ?? 0);
  const from = total ? state.msgOffset + 1 : 0;
  const to = Math.min(state.msgOffset + (msgs.records?.length ?? 0), total);
  const hasPrev = state.msgOffset > 0;
  const hasNext = state.msgOffset + (msgs.records?.length ?? 0) < total;

  const transcript = threadHtml(msgs.records ?? [], state.msgQuery ? t("chats.no_results") : undefined);
  const searchBar = `<div class="toolbar" style="margin:0 0 10px;flex-wrap:wrap">
    <input id="msg-search" type="search" value="${esc(state.msgQuery)}" placeholder="${esc(t("chats.search_ph"))}" style="flex:1 1 220px;min-width:160px">
    ${state.msgQuery ? `<button class="small" data-act="msg-search-clear">${t("chats.clear_search")}</button>` : ""}
    <span class="muted mono" style="font-size:12px">${t("chats.page_info", { from: String(from), to: String(to), total: String(total) })}</span>
    <button class="small" data-act="msg-page-prev"${hasPrev ? "" : " disabled"}>${t("chats.page_prev")}</button>
    <button class="small" data-act="msg-page-next"${hasNext ? "" : " disabled"}>${t("chats.page_next")}</button>
  </div>`;

  const persona = (dlg.entries ?? []).map((e: any) =>
    `<div class="msg ${e.role === "operator" ? "in" : "out"}">
      <div class="msg-head"><b>${e.role === "operator" ? t("chats.member") : t("chats.bot")}</b><span>${clock(e.ts)}</span></div>
      <div class="msg-text" data-raw>${esc(e.text)}</div>
    </div>`).join("") || `<div class="notice">${t("chats.no_persona")}</div>`;

  const blocked = (sc.filtered ?? []).map((f: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name mono" data-raw>${esc(f.sender_id)}</div>
      <div class="row-meta">${esc(f.level)} · ${f.until ? clock(f.until) : t("common.permanent")}</div>
    </div><button data-act="unblock" data-user="${esc(f.sender_id)}">${t("chats.unblock")}</button></div>`).join("")
    || `<div class="notice">${t("chats.no_blocked")}</div>`;
  const events = (sc.events ?? []).slice(-20).reverse().map((e: any) =>
    `<div class="row"><div class="row-main">
      <div class="row-name">${esc(e.kind)}</div>
      <div class="row-meta mono">${esc(e.sender_id || "")} ${esc(e.action || "")} ${esc(e.note || "")}</div>
    </div></div>`).join("") || `<div class="notice">${t("chats.no_events")}</div>`;

  const per = an || {};
  const statsHtml = kv([
    [t("chats.turns"), num(per.turns)],
    [t("chats.pass"), num(per.outcome?.pass)],
    [t("chats.replace"), num(per.outcome?.replace)],
    [t("chats.refuse"), num(per.outcome?.refuse)],
    [t("chats.pass_rate"), per.pass_rate != null ? `${(per.pass_rate * 100).toFixed(1)}%` : t("common.none")],
    [t("chats.refuse_rate"), per.refuse_rate != null ? `${(per.refuse_rate * 100).toFixed(1)}%` : t("common.none")],
    [t("chats.avg_latency"), per.latency_ms?.avg ? `${per.latency_ms.avg} ms` : t("common.none")],
    [t("chats.p95_latency"), per.latency_ms?.p95 ? `${per.latency_ms.p95} ms` : t("common.none")],
  ]) + (per.by_model && Object.keys(per.by_model).length
    ? `<div class="muted" style="margin-top:10px">${t("chats.by_model")}</div>` + kv(Object.entries(per.by_model).map(([k, v]) => [k, num(v)]))
    : "");

  return card(t("chats.title"), `${picker(bs, gs)}
    <div class="seg" style="margin-top:12px">
      <button data-sub="transcript" class="${state.subpane === "transcript" ? "on" : ""}">${t("chats.tab_transcript")}</button>
      <button data-sub="persona" class="${state.subpane === "persona" ? "on" : ""}">${t("chats.tab_persona")}</button>
      <button data-sub="security" class="${state.subpane === "security" ? "on" : ""}">${t("chats.tab_security")}</button>
      <button data-sub="stats" class="${state.subpane === "stats" ? "on" : ""}">${t("chats.tab_stats")}</button>
    </div>
    <div data-pane="transcript"${state.subpane === "transcript" ? "" : " hidden"}>
      ${searchBar}
      <div class="toolbar">
        <button class="small" data-act="jump-latest">${t("chats.jump_latest")}</button>
        <button class="small" data-act="toggle-order">${state.order === "asc" ? t("chats.newest_first") : t("chats.oldest_first")}</button>
      </div>
      <div id="thread" data-live="thread">${transcript}</div>
    </div>
    <div data-pane="persona"${state.subpane === "persona" ? "" : " hidden"}>
      <div class="composer">
        <div class="seg" style="margin-bottom:10px">
          <button data-mode="edit" class="${state.mode === "edit" ? "on" : ""}">${t("chats.edit_persona")}</button>
          <button data-mode="chat" class="${state.mode === "chat" ? "on" : ""}">${t("chats.test_reply")}</button>
        </div>
        <label class="field"><span>${state.mode === "edit" ? t("chats.persona_desc") : t("chats.simulate")}</span>
          <textarea id="turn-text" rows="3" placeholder="${state.mode === "edit" ? t("chats.persona_ph") : t("chats.simulate_ph")}"></textarea></label>
        <div class="toolbar"><button id="turn-send" class="primary">${state.mode === "edit" ? t("chats.save_persona") : t("chats.send_test")}</button><span class="muted" id="turn-hint">${state.mode === "edit" ? t("chats.persona_hint") : t("chats.test_hint")}</span></div>
        <pre id="turn-out" class="turn-out"></pre>
      </div>
      <div class="persona-history">${persona}</div>
    </div>
    <div data-pane="security"${state.subpane === "security" ? "" : " hidden"}>
      <h3>${t("chats.manual_block")}</h3>
      <label class="field"><span>${t("chats.member_id")}</span><input id="block-id" placeholder="sender_id"></label>
      <label class="field"><span>${t("chats.duration")}</span><select id="block-level">
        <option value="1">${t("chats.hour1")}</option><option value="6">${t("chats.hour6")}</option>
        <option value="24">${t("chats.hour24")}</option><option value="0">${t("common.permanent")}</option></select></label>
      <div class="toolbar"><button data-act="block" class="danger">${t("chats.block")}</button></div>
      <h3>${t("chats.blocked_accounts")}</h3>${blocked}<h3 style="margin-top:14px">${t("chats.recent_events")}</h3>${events}</div>
    <div data-pane="stats"${state.subpane === "stats" ? "" : " hidden"}>${statsHtml}</div>`);
}
