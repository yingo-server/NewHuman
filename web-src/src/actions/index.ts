// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

// Delegated UI actions. Rendering stays in views/*; this module only wires
// data-act/data-sub/data-mode and form ids to state transitions.

import { t } from "../i18n";
import { $, clock, esc, kv, num, openDialog, openDrawer, toast } from "../core/dom";
import { authHeaders, post, rememberPw, req } from "../core/api";
import { state, appHooks, viewCache, syncHash } from "../core/state";
import { diagnosticsHtml, modelListHtml, refreshModelsHtml } from "../ui/outputs";
import { botDetailHtml, botFormHtml } from "../views/bots";
import { providerDetailHtml } from "../views/providers";
import { refreshThreadLive } from "../core/live";
import { sound } from "../core/sound";
import { demoReply, isDemo } from "../core/demo";

/** Prefer the drawer's output area when an action fires from the detail drawer. */
function outputBox(fallbackId: string): HTMLElement | null {
  return document.getElementById("drawer-out") ?? document.getElementById(fallbackId);
}

function promptLabel(name: string): string {
  if (name === "main") return t("settings.prompt_main");
  if (name === "post") return t("settings.prompt_post");
  if (name === "edit") return t("settings.prompt_edit");
  return name;
}

async function streamTurn(text: string, turnMode: "chat" | "edit"): Promise<boolean> {
  const out = $("turn-out");
  out.hidden = false;
  out.textContent = "";
  if (isDemo()) {
    const reply = demoReply(turnMode);
    for (let i = 0; i < reply.length; i += 2) {
      out.textContent += reply.slice(i, i + 2);
      await new Promise((r) => setTimeout(r, 22));
    }
    if (turnMode === "chat") out.textContent += `\n\n[PASS] ${reply}`;
    return true;
  }
  const b = encodeURIComponent(state.bot), g = encodeURIComponent(state.group);
  const res = await fetch(`/api/groups/${b}/${g}/chat`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ text, mode: turnMode }),
  });
  if (!res.ok || !res.body) {
    let msg = t("error.http", { status: res.status });
    try {
      const body = JSON.parse(await res.text());
      const d = body?.detail ?? body;
      if (typeof d === "string") msg = d;
      else if (body?.error?.message) msg = String(body.error.message);
    } catch { /* keep generic */ }
    if (res.status === 403) {
      const pw = window.prompt(t("error.need_password"));
      if (pw) { rememberPw(pw); toast(t("error.password_saved")); }
    }
    out.textContent = msg;
    return false;
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  let sawFinal = false;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const blocks = buf.split("\n\n");
    buf = blocks.pop() ?? "";
    for (const blk of blocks) {
      const line = blk.split("\n").find((l) => l.startsWith("data: "));
      if (!line) continue;
      try {
        const ev = JSON.parse(line.slice(6));
        if (ev.type === "delta") out.textContent += ev.text ?? "";
        else if (ev.type === "final") {
          sawFinal = true;
          const tag = ev.decision ? `[${ev.decision}] ` : "";
          out.textContent += `\n\n${tag}${ev.final_text || ev.reason || ""}`;
        }
      } catch { /* partial line */ }
    }
  }
  return sawFinal || out.textContent.trim().length > 0;
}


export function bindActions(): void {
$("view").addEventListener("change", (e) => {
  const el = e.target as HTMLSelectElement;
  if (el.id === "prompt-name") {
    state.loadedPrompt = null;
    void (async () => {
      try {
        const r = await req<any>(`/api/prompts/${el.value}`);
        const ta = document.getElementById("prompt-text") as HTMLTextAreaElement | null;
        if (ta) { ta.value = r.text ?? ""; state.loadedPrompt = el.value; }
      } catch (err) { toast((err as Error).message, true); }
    })();
    return;
  }
  if (el.id === "msg-search") {
    state.msgQuery = el.value.trim();
    state.msgOffset = 0;
    viewCache.delete("groups");
    void appHooks.render();
    return;
  }
  if (el.id === "bot-select") {
    state.bot = el.value;
    state.group = "";
    state.msgOffset = 0;
    syncHash();
    viewCache.delete("groups");
    void appHooks.render();
    return;
  }
  if (el.id === "group-select") {
    state.group = el.value;
    state.msgOffset = 0;
    syncHash();
    viewCache.delete("groups");
    void appHooks.render();
  }
});

document.addEventListener("click", async (e) => {
  const el = e.target as HTMLElement;
  const target = el.closest<HTMLElement>("[data-act],[data-sub],[data-stab],[data-mode]");

  // 子标签切换
  if (target?.dataset.stab) {
    const id = target.dataset.stab || "profiles";
    state.settingsTab = id;
    try { localStorage.setItem("newhuman.settingsTab", id); } catch { /* ignore */ }
    const root = target.closest(".card") || document;
    root.querySelectorAll<HTMLElement>("[data-spanel]").forEach((p) => {
      p.hidden = p.dataset.spanel !== id;
    });
    root.querySelectorAll<HTMLElement>("[data-stab]").forEach((b) => {
      b.classList.toggle("on", b.dataset.stab === id);
    });
    return;
  }
  if (target?.dataset.sub) {
    state.subpane = (target.dataset.sub as typeof state.subpane) ?? "transcript";
    syncHash();
    const host = $("view");
    host.querySelectorAll("[data-pane]").forEach((p) => {
      (p as HTMLElement).hidden = p.getAttribute("data-pane") !== target.dataset.sub;
    });
    host.querySelectorAll("[data-sub]").forEach((b) => b.classList.toggle("on", b === target));
    return;
  }

  // 模式切换
  if (target?.dataset.mode) {
    state.mode = target.dataset.mode as "chat" | "edit";
    const host = $("view");
    host.querySelectorAll("[data-mode]").forEach((b) => {
      b.classList.toggle("on", (b as HTMLElement).dataset.mode === state.mode);
    });
    const ta = document.getElementById("turn-text") as HTMLTextAreaElement | null;
    if (ta) {
      ta.placeholder = state.mode === "edit" ? t("chats.persona_ph") : t("chats.simulate_ph");
      ta.focus();
    }
    const send = document.getElementById("turn-send");
    if (send) send.textContent = state.mode === "edit" ? t("chats.save_persona") : t("chats.send_test");
    const hint = document.getElementById("turn-hint");
    if (hint) hint.textContent = state.mode === "edit" ? t("chats.persona_hint") : t("chats.test_hint");
    const out = document.getElementById("turn-out");
    if (out) out.textContent = "";
    return;
  }

  try {
    // ---- data-act ----
    if (target?.dataset.act) {
      const act = target.dataset.act;
      if (act === "drawer-close") { (document.getElementById("app-drawer") as HTMLDialogElement | null)?.close(); return; }
      if (act === "password-cli-hint") {
        openDialog(t("settings.pw_change"),
          `<div class="notice">${esc(t("settings.pw_cli_hint"))}</div>
           <pre class="mono" style="margin-top:10px">newhuman console
  → [17] password</pre>
           <div class="toolbar"><button data-act="dialog-close" class="primary">${t("common.close")}</button></div>`);
        return;
      }
      if (act === "msg-search-clear") {
        state.msgQuery = "";
        state.msgOffset = 0;
        viewCache.delete("groups");
        await appHooks.render();
        return;
      }
      if (act === "msg-page-prev" || act === "msg-page-next") {
        const step = state.msgLimit * (act === "msg-page-next" ? 1 : -1);
        state.msgOffset = Math.max(0, state.msgOffset + step);
        viewCache.delete("groups");
        await appHooks.render();
        return;
      }
      if (act === "bot-detail") {
        const id = target.dataset.id || "";
        const data = await req<any>("/api/bots");
        const b = (data.bots ?? []).find((x: any) => x.id === id);
        if (b) openDrawer(t("bots.detail_title"), botDetailHtml(b));
        return;
      }
      if (act === "pv-detail") {
        const id = target.dataset.id || "";
        const data = await req<{ providers: any[] }>("/api/providers");
        const p = (data.providers ?? []).find((x: any) => x.id === id);
        if (p) openDrawer(t("providers.detail_title"), providerDetailHtml(p));
        return;
      }
      if (act === "refresh") { viewCache.delete(state.view); await appHooks.render(true); return; }
      if (act === "jump-latest") {
        state.msgOffset = 0;
        viewCache.delete("groups");
        await appHooks.render(true);
        const thread = document.getElementById("thread");
        if (thread) thread.scrollIntoView({ block: state.order === "desc" ? "start" : "end" });
        return;
      }
      if (act === "toggle-order") {
        const box = document.getElementById("thread");
        if (box) {
          const kids = Array.from(box.children);
          kids.reverse().forEach((k) => box.appendChild(k));
        }
        state.order = state.order === "asc" ? "desc" : "asc";
        target.textContent = state.order === "asc" ? t("chats.newest_first") : t("chats.oldest_first");
        return;
      }
      if (act === "msg-more") {
        const box = target.closest(".msg")?.querySelector(".msg-text");
        if (box) {
          const open = box.classList.toggle("clamp");
          box.classList.toggle("expanded", !open);
          target.textContent = open ? t("chats.more") : t("chats.less");
        }
        return;
      }
      if (act === "probe-model") {
        const box = document.getElementById("settings-probe");
        if (box) { box.hidden = false; box.textContent = t("run.probe_running"); }
        const r = await post<any>("/api/health/probe");
        const msg = r.ok
          ? t("run.probe_ok", { model: r.model ?? "", reply: (r.reply ?? "").slice(0, 60) })
          : t("run.probe_fail", { error: r.error ?? t("common.unknown_reason") });
        if (box) box.innerHTML = `<div class="notice ${r.ok ? "ok" : "bad"}">${esc(msg)}</div>`;
        else toast(msg, !r.ok);
        return;
      }
      if (act === "probe") {
        const box = $("run-probe");
        box.hidden = false; box.textContent = t("run.probe_running");
        const r = await post<any>("/api/health/probe");
        box.textContent = r.ok ? t("run.probe_ok", { model: r.model ?? "", reply: (r.reply ?? "").slice(0, 40) }) : t("run.probe_fail", { error: r.error ?? t("common.unknown_reason") });
        return;
      }
      if (act === "health") {
        $("run-health").innerHTML = `<div class="notice">${t("run.health_checking")}</div>`;
        const r = await req<any>("/api/health");
        const LABEL: Record<string, string> = { model_configured: t("health.model_configured"), edit_password: t("health.edit_password"), bots: t("health.bots"), api_key: t("health.api_key") };
        const checks = Object.entries(r.checks ?? {}).map(([k, v]) =>
          `<div class="kv-row"><span class="muted">${esc(LABEL[k] ?? k)}</span><span class="${v ? "ok" : "bad"}">${v ? t("health.pass") : t("health.fail")}</span></div>`).join("");
        const pr = r.process ?? {};
        const proc = Object.keys(pr).length ? kv([
          [t("run.memory"), `${pr.memory_mb ?? t("common.none")} MB`], [t("run.threads"), num(pr.threads)],
          [t("run.cpu"), `${pr.cpu_seconds ?? t("common.none")} s`], [t("run.disk"), `${pr.disk_used_pct ?? t("common.none")}%`],
          [t("run.load"), Array.isArray(pr.load) ? pr.load.join(" / ") : t("common.none")],
        ]) : "";
        $("run-health").innerHTML = checks + proc || `<div class="notice">${t("run.no_checks")}</div>`;
        return;
      }
      if (act === "group-note") {
        const note = window.prompt(t("chats.note_prompt"), "");
        if (note === null) return;
        await post(`/api/groups/${encodeURIComponent(state.bot)}/${encodeURIComponent(state.group)}/note?note=${encodeURIComponent(note)}`);
        toast(t("toast.note_saved")); viewCache.clear(); await appHooks.render(true); return;
      }
      if (act === "block") {
        const sid = (document.getElementById("block-id") as HTMLInputElement | null)?.value.trim() || "";
        const hours = Number((document.getElementById("block-level") as HTMLSelectElement | null)?.value ?? "0");
        if (!sid) { toast(t("toast.need_member"), true); return; }
        await post(`/api/security/${encodeURIComponent(state.bot)}/${encodeURIComponent(state.group)}/block?sender_id=${encodeURIComponent(sid)}&hours=${hours}`);
        toast(t("toast.blocked_user", { user: sid })); viewCache.delete(state.view); await appHooks.render(true); return;
      }
      if (act === "turn-detail") {
        const r = await req<any>(`/api/groups/${encodeURIComponent(state.bot)}/${encodeURIComponent(state.group)}/turn/${encodeURIComponent(target.dataset.turn || "")}`);
        openDialog(t("chats.trace_title"),
          `<pre style="max-height:60vh;overflow:auto">${esc(JSON.stringify(r.turn ?? r, null, 2))}</pre>`);
        return;
      }
      if (act === "diagnostics") {
        const box = $("ops-extra"); box.hidden = false;
        box.textContent = t("settings.diag_running"); box.className = "output";
        const r = await req<any>("/api/diagnostics");
        box.innerHTML = diagnosticsHtml(r);
        return;
      }
      if (act === "audit") {
        const r = await req<any>("/api/settings/audit");
        openDialog(t("settings.audit_title"),
          `<pre style="max-height:60vh;overflow:auto">${esc((r.events ?? []).map((e: any) => `${clock(e.ts)}  ${e.action ?? ""}  ${JSON.stringify(e.fields ?? {})}`).join("\n") || t("settings.audit_empty"))}</pre>`);
        return;
      }
      if (act === "config-export") {
        const r = await req<any>("/api/config/export");
        const blob = new Blob([JSON.stringify(r, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "newhuman-config.json";
        a.click();
        URL.revokeObjectURL(a.href);
        toast(t("settings.exported"));
        return;
      }
      if (act === "restart-web" || act === "restart-qq") {
        const unit = act === "restart-web" ? "newhuman-web" : "newhuman-qq";
        if (!window.confirm(t("settings.restart_confirm", { unit }))) return;
        const r = await post<any>(`/api/ops/restart?unit=${encodeURIComponent(unit)}`);
        toast(t("settings.restarted", { unit }));
        return r;
      }
      if (act === "memo-read") {
        await post(`/api/memos/${encodeURIComponent(target.dataset.bot || "default")}/${encodeURIComponent(target.dataset.group || "")}/${encodeURIComponent(target.dataset.memo || "")}/read`);
        toast(t("toast.memo_read")); viewCache.delete(state.view); await appHooks.render(true); return;
      }
      if (act === "models-refresh") {
        const box = document.getElementById("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">${t("providers.refreshing")}</div>`; }
        const r = await post<any>("/api/models/refresh");
        if (box) box.innerHTML = refreshModelsHtml(r);
        toast(t("toast.models_refreshed"));
        return;
      }
      if (act === "pv-edit") {
        const pid = target.dataset.id || "";
        if (pid) {
          state.editingProvider = { id: pid, name: target.dataset.name || pid, base_url: target.dataset.base || "" };
          const set = (id: string, value: string) => { const el = document.getElementById(id) as HTMLInputElement | null; if (el) el.value = value; };
          set("pv-id", pid); set("pv-name", state.editingProvider.name); set("pv-base", state.editingProvider.base_url); set("pv-key", "");
          const dlg = document.getElementById("provider-dialog") as HTMLDialogElement | null;
          if (dlg) {
            const h = dlg.querySelector("h2");
            if (h) h.childNodes[0]!.textContent = t("common.edit") + " ";
            dlg.showModal();
          }
        }
        return;
      }
      if (act === "pv-test") {
        const pid = target.dataset.id || "default";
        const box = outputBox("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">${esc(t("providers.testing", { id: pid }))}</div>`; }
        const r = await post<any>("/api/providers/" + encodeURIComponent(pid) + "/probe");
        if (box) box.innerHTML = r.ok
          ? `<div class="notice ok">${esc(t("providers.test_ok", { id: pid, n: num(r.model_count ?? 0) }))}</div>`
          : `<div class="notice bad">${esc(t("providers.test_fail", { id: pid, error: r.error || t("common.unknown_reason") }))}</div>`;
        return;
      }
      if (act === "mr-del") {
        const mid = target.dataset.id || "";
        if (!mid) return;
        await req(`/api/model-registry/${encodeURIComponent(mid)}`, { method: "DELETE" });
        toast(t("settings.model_deleted"));
        viewCache.delete(state.view);
        await appHooks.render(true);
        return;
      }
      if (act === "pv-del") {
        const pid = target.dataset.id || "";
        if (!pid || !window.confirm(t("providers.delete_confirm", { id: pid }))) return;
        await req(`/api/providers/${encodeURIComponent(pid)}`, { method: "DELETE" });
        toast(t("providers.deleted"));
        (document.getElementById("app-drawer") as HTMLDialogElement | null)?.close();
        viewCache.delete("providers"); await appHooks.render(true); return;
      }
      if (act === "pv-models") {
        const pid = target.dataset.id || "default";
        const box = outputBox("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">${t("providers.loading_models")}</div>`; }
        try {
          const data = await req<{ models: any[] }>("/api/models?provider=" + encodeURIComponent(pid));
          if (box) box.innerHTML = modelListHtml(data.models);
        } catch (e) { if (box) box.innerHTML = `<div class="notice bad">${esc((e as Error).message)}</div>`; }
        return;
      }
      if (act === "qq-cap") {
        const box = document.getElementById("provider-out");
        if (box) { box.hidden = false; box.innerHTML = `<div class="notice">${t("providers.reading")}</div>`; }
        const d = await req<any>("/api/qq/capabilities");
        if (box) box.innerHTML = kv([
          [t("providers.qq_protocol"), d.protocol],
          [t("providers.qq_group_at"), d.group_at_messages ? t("common.yes") : t("common.no")],
          [t("providers.qq_all_group"), d.all_group_messages ? t("common.yes") : t("common.no")],
        ]) + `<div class="notice" style="margin-top:8px">${esc(d.note)}</div>`;
        return;
      }
      if (act === "config-import") {
        const input = document.getElementById("config-file") as HTMLInputElement | null;
        const file = input?.files?.[0];
        if (!file) { toast(t("settings.import_empty"), true); return; }
        let data: any;
        try { data = JSON.parse(await file.text()); }
        catch { toast(t("settings.import_bad"), true); return; }
        if (!window.confirm(t("settings.import_confirm"))) return;
        const r = await post<any>("/api/config/import", data);
        toast(t("settings.import_done", { n: Object.values(r.applied ?? {}).reduce((a: number, b: any) => a + Number(b || 0), 0) }));
        return;
      }
      if (act === "unblock") {
        await post(`/api/security/${encodeURIComponent(state.bot)}/${encodeURIComponent(state.group)}/unblock?sender_id=${encodeURIComponent(target.dataset.user || "")}`);
        toast(t("toast.unblocked", { user: target.dataset.user || t("chats.member") })); viewCache.delete(state.view); await appHooks.render(true); return;
      }
      if (act === "bot-new") {
        state.editingBot = null;
        openDialog(t("bots.add"), botFormHtml()); return;
      }
      if (act === "bot-edit") {
        state.editingBot = { id: target.dataset.id, name: target.dataset.name,
                       app_id: target.dataset.appid, protocol: target.dataset.protocol,
                       all_group_messages: target.dataset.all === "1",
                       group_admin: target.dataset.admin === "1" };
        openDialog(t("bots.edit_title"), botFormHtml()); return;
      }
      if (act === "bot-delete") {
        const id = el.dataset.id || "";
        if (!window.confirm(t("bots.delete_confirm", { id }))) return;
        const purge = window.confirm(t("bots.purge_confirm"));
        const r = await req<any>(`/api/bots/${encodeURIComponent(id)}?purge=${purge ? "true" : "false"}`, { method: "DELETE" });
        toast(r.ok ? t("bots.deleted") : t("bots.delete_failed"), !r.ok);
        (document.getElementById("app-drawer") as HTMLDialogElement | null)?.close();
        viewCache.delete("bots"); await appHooks.render(true); return;
      }
      if (act === "provider-dialog-close") { (document.getElementById("provider-dialog") as HTMLDialogElement | null)?.close(); return; }
      if (act === "dialog-close") { (document.getElementById("app-dialog") as HTMLDialogElement | null)?.close(); return; }
      if (act === "bot-cancel") { (document.getElementById("app-dialog") as HTMLDialogElement | null)?.close(); return; }
      if (act === "bot-test") {
        const box = outputBox("bot-out");
        if (box) { box.hidden = false; box.textContent = t("bots.testing"); }
        const r = await post<any>(`/api/bots/${encodeURIComponent(target.dataset.id || "")}/test`);
        if (box) box.textContent = r.ok ? t("bots.test_ok", { sec: r.expires_in ?? "?" }) : t("bots.test_fail", { msg: r.message || r.error || t("common.unknown_reason") });
        return;
      }
      if (act === "bot-active" || act === "bot-enabled") {
        const k = act === "bot-active" ? "active" : "enabled";
        const id = target.dataset.id || "";
        if (k === "enabled" && target.dataset.value === "0") {
          if (!window.confirm(t("bots.disable_confirm", { id }))) return;
        }
        await post(`/api/bots/${encodeURIComponent(id)}/${k}?enabled=${target.dataset.value}`);
        await appHooks.render(); return;
      }
      if (act === "memo-approve" || act === "memo-reject") {
        const tail = act === "memo-approve" ? "approve" : "reject";
        await post(`/api/memos/${encodeURIComponent(target.dataset.bot || "default")}/${encodeURIComponent(target.dataset.group || "")}/${encodeURIComponent(target.dataset.memo || "")}/${tail}`,
          tail === "approve" ? { suggested: target.dataset.suggested || "" } : undefined);
        toast(tail === "approve" ? t("toast.memo_approved") : t("toast.memo_rejected")); viewCache.delete(state.view); await appHooks.render(true); return;
      }
      if (act === "profile-use") {
        const pid = target.dataset.id || "";
        await post(`/api/profiles/${encodeURIComponent(pid)}/activate`);
        toast(t("settings.profile_use")); viewCache.delete(state.view); await appHooks.render(true); return;
      }
      if (act === "profile-delete") {
        const pid = target.dataset.id || "";
        if (!window.confirm(t("settings.profile_delete"))) return;
        await req(`/api/profiles/${encodeURIComponent(pid)}`, { method: "DELETE" });
        toast(t("settings.profile_delete_done"));
        viewCache.delete(state.view); await appHooks.render(true); return;
      }
      if (act === "field-reset") {
        const key = el.dataset.key || "";
        await req(`/api/settings/${encodeURIComponent(key)}`, { method: "DELETE" });
        toast(t("toast.field_reset"));
        viewCache.delete("rules"); await appHooks.render(true); return;
      }
      if (act === "settings-reset-all") {
        if (!window.confirm(t("settings.clear_confirm"))) return;
        await post("/api/settings/reset");
        toast(t("settings.cleared"));
        viewCache.delete("rules"); await appHooks.render(true); return;
      }
      if (act === "memrebuild") {
        toast(t("settings.mem_rebuilding"));
        const r = await post<any>("/api/memory/rebuild");
        toast(r.ok ? t("settings.mem_rebuilt", { indexed: r.indexed, extra: r.failed ? t("settings.mem_failed_extra", { n: r.failed }) : "" }) : t("settings.mem_rebuild_failed"), !r.ok);
        return;
      }
      if (act === "ops-load") {
        const box = document.getElementById("ops-body");
        if (box) box.innerHTML = `<div><span>${t("settings.status")}</span><b>${t("common.loading")}</b></div>`;
        const extra = document.getElementById("ops-extra");
        if (extra) { extra.hidden = true; extra.textContent = ""; }
        const [v, h, c] = await Promise.all([
          req<any>("/api/ops"), req<any>("/api/health"), req<any>("/api/crashes").catch(() => null),
        ]);
        const crash = c ? Object.entries(c).map(([u, s]: any) => esc(t("settings.crash_line", { unit: u, crashes: s.crashes, starts: s.starts }))).join("<br>") : esc(t("common.none"));
        const checks = Object.entries(h.checks ?? {}).map(([k, ok]) => esc(t("settings.check_line", { key: k, ok: ok ? t("health.pass") : t("health.fail") }))).join("<br>");
        if (box) box.innerHTML = [
          `<div><span>${t("settings.version")}</span><b>${esc(v.display)}</b></div>`,
          `<div><span>${t("settings.license")}</span><b>${esc(v.license)}</b></div>`,
          `<div><span>${t("settings.self_check")}</span><b>${checks}</b></div>`,
          `<div><span>${t("settings.stability")}</span><b>${crash}</b></div>`,
        ].join("");
        return;
      }
      if (act === "logs-peek") {
        const pre = document.getElementById("ops-log");
        if (pre) { pre.hidden = false; pre.textContent = t("settings.logs_reading"); }
        const r = await req<any>("/api/logs?unit=newhuman-web&lines=40&level=all");
        if (pre) pre.textContent = (r.lines ?? []).join("\n") || t("settings.logs_empty");
        return;
      }
      if (act === "memprobe") {
        const r = await post<any>("/api/memory/probe");
        toast(r.ok
          ? t("settings.memory_ok", { model: r.model, dim: r.dim, indexed: r.indexed ?? 0, retrievable: r.retrievable ?? 0 })
          : t("settings.memory_fail", { error: r.error || t("common.unknown_reason") }), !r.ok);
        return;
      }
      return;
    }

    // ---- 按 id 的按钮 ----
    const id = el.id;
    if (id === "unlock") {
      const input = document.getElementById("unlock-pw") as HTMLInputElement | null;
      const msg = document.getElementById("unlock-msg");
      const pw = input?.value.trim() ?? "";
      if (!pw) { if (msg) { msg.hidden = false; msg.textContent = t("lock.required"); } return; }
      rememberPw(pw);
      try {
        // /api/health is public and reports whether a password is configured.
        // With no password the console unlocks directly; otherwise verify the
        // password against a protected read so a wrong one cannot get in.
        const h = await req<any>("/api/health");
        if (h?.checks?.edit_password) await req("/api/settings");
        toast(t("lock.unlocked"));
        viewCache.clear();
        await appHooks.render(true);
      } catch (e) {
        rememberPw("");
        if (msg) { msg.hidden = false; msg.textContent = (e as Error).message; }
      }
      return;
    }
    if (id === "mr-add") {
      const val = (k: string) => (document.getElementById(k) as HTMLInputElement | HTMLSelectElement | null)?.value.trim() ?? "";
      const body = { provider: val("mr-provider"), model: val("mr-model"), id: val("mr-id"), label: val("mr-label") };
      if (!body.model) { toast(t("settings.model_name_required"), true); return; }
      try {
        await post("/api/model-registry", body);
        toast(t("settings.model_added"));
        viewCache.delete(state.view);
        await appHooks.render(true);
      } catch (e) { toast((e as Error).message, true); }
      return;
    }
    if (id === "pv-new") {
      (document.getElementById("provider-dialog") as HTMLDialogElement | null)?.showModal();
      return;
    }
    if (id === "turn-send") {
      if (state.sending) return;
      const ta = document.getElementById("turn-text") as HTMLTextAreaElement | null;
      const btn = document.getElementById("turn-send") as HTMLButtonElement | null;
      const text = ta?.value.trim();
      if (!text) { toast(t("toast.type_first"), true); return; }
      const turnMode = state.mode;
      state.sending = true;
      sound("send");
      if (ta) ta.value = "";
      const out = document.getElementById("turn-out");
      if (out) { out.hidden = false; out.textContent = ""; }
      const label = btn?.textContent ?? "";
      if (btn) { btn.disabled = true; btn.textContent = t("toast.working"); }
      try {
        const ok = await streamTurn(text, turnMode);
        if (!ok) {
          if (ta) ta.value = text;
        } else if (turnMode === "edit") {
          viewCache.delete("groups");
          await appHooks.render(true);
        } else {
          await refreshThreadLive(true);
        }
      } catch (err) {
        if (ta) ta.value = text;
        toast((err as Error).message, true);
      } finally {
        state.sending = false;
        const again = document.getElementById("turn-send") as HTMLButtonElement | null;
        if (again) { again.disabled = false; again.textContent = label || (turnMode === "edit" ? t("chats.save_persona") : t("chats.send_test")); }
      }
      return;
    }
    if (id === "prompt-load") {
      const name = ($("prompt-name") as HTMLSelectElement).value;
      const r = await req<any>(`/api/prompts/${name}`);
      ($("prompt-text") as HTMLTextAreaElement).value = r.text ?? "";
      state.loadedPrompt = name;
      return;
    }
    if (id === "pv-save") {
      const body = {
        id: ($("pv-id") as HTMLInputElement).value.trim(),
        name: ($("pv-name") as HTMLInputElement).value.trim(),
        base_url: ($("pv-base") as HTMLInputElement).value.trim(),
        api_key: ($("pv-key") as HTMLInputElement).value.trim(),
      };
      try { await post("/api/providers", body); toast(t("toast.provider_saved")); (document.getElementById("app-drawer") as HTMLDialogElement | null)?.close(); (document.getElementById("provider-dialog") as HTMLDialogElement | null)?.close(); viewCache.clear(); await appHooks.render(true); }
      catch (e) { toast((e as Error).message, true); }
      return;
    }
    if (id === "pv-del") {
      const pid = target!.dataset.id || "";
      if (!window.confirm(t("providers.delete_confirm", { id: pid }))) return;
      try { await req(`/api/providers/${encodeURIComponent(pid)}`, { method: "DELETE" }); toast(t("providers.deleted")); viewCache.clear(); await appHooks.render(true); }
      catch (e) { toast((e as Error).message, true); }
      return;
    }
    if (id === "models-refresh") {
      const r = await post<any>("/api/models/refresh");
      const box = document.getElementById("provider-out");
      if (box) { box.hidden = false; box.textContent = JSON.stringify(r.providers ?? r, null, 2); }
      toast(t("toast.models_refreshed"));
      return;
    }
    if (id === "pv-test") {
      const pid = el.dataset.id || "default";
      const r = await post<any>("/api/providers/" + encodeURIComponent(pid) + "/probe");
      toast(r.ok ? t("providers.test_ok", { id: pid, n: r.model_count }) : t("providers.test_fail", { id: pid, error: r.error }), !r.ok);
      return;
    }
    if (id === "pv-models") {
      const pid = target!.dataset.id || "default";
      const out = outputBox("provider-out") as HTMLElement;
      out.textContent = t("providers.loading_models");
      try {
        const data = await req<{ models: any[] }>("/api/models?provider=" + encodeURIComponent(pid));
        out.textContent = data.models.map(m => m.id + "  chat=" + m.capabilities.chat + " vision=" + m.capabilities.vision + " embed=" + m.capabilities.embedding + " reasoning=" + m.capabilities.reasoning).join("\n");
      } catch (e) { out.textContent = (e as Error).message; }
      return;
    }
    if (id === "qq-cap") {
      const out = outputBox("provider-out") as HTMLElement;
      try { const d = await req<any>("/api/qq/capabilities"); out.textContent = JSON.stringify(d, null, 2); }
      catch (e) { out.textContent = (e as Error).message; }
      return;
    }
    if (id === "prompt-save") {
      const name = ($("prompt-name") as HTMLSelectElement).value;
      const text = ($("prompt-text") as HTMLTextAreaElement).value;
      if (state.loadedPrompt !== name) {
        toast(t("toast.prompt_wrong"), true); return;
      }
      const ok = window.confirm(t("prompt.save_confirm", { label: promptLabel(name) }));
      if (!ok) return;
      await post(`/api/prompts/${name}`, { text });
      toast(t("toast.prompt_saved")); return;
    }
    if (id === "profile-new") {
      const pid = window.prompt(t("settings.profile_name"), "");
      if (!pid) return;
      await post("/api/profiles", { id: pid, name: pid });
      viewCache.delete(state.view); await appHooks.render(true); return;
    }
    if (id === "profile-save") {
      // Profiles are complete snapshots. Fill from the server first, then
      // overlay the active settings tab, so switching tabs cannot drop fields.
      const snapshot = await req<any>("/api/settings");
      const payload: Record<string, unknown> = {};
      for (const f of snapshot.fields ?? []) payload[f.key] = f.value;
      document.querySelectorAll<HTMLInputElement | HTMLSelectElement>("[data-key]").forEach((el) => {
        payload[el.dataset.key as string] = el instanceof HTMLInputElement && el.type === "checkbox"
          ? el.checked : el.value.trim();
      });
      await post("/api/profiles", { id: state.activeProfile, name: state.activeProfile, ...payload });
      toast(t("settings.profile_save")); return;
    }
    if (id === "prompt-reset") {
      const name = ($("prompt-name") as HTMLSelectElement).value;
      const label = promptLabel(name);
      if (!window.confirm(t("prompt.reset_confirm", { label }))) return;
      await post(`/api/prompts/${name}/reset`);
      const r = await req<any>(`/api/prompts/${name}`);
      ($("prompt-text") as HTMLTextAreaElement).value = r.text ?? "";
      toast(t("toast.prompt_reset")); return;
    }
    if (id === "settings-save" || id === "settings-save-2" || id === "settings-save-3") {
      const saveBtns = document.querySelectorAll<HTMLButtonElement>("#settings-save, #settings-save-2, #settings-save-3");
      const oldLabels = Array.from(saveBtns).map((b) => b.textContent ?? "");
      const restoreSave = () => saveBtns.forEach((b, i) => {
        b.disabled = false;
        b.textContent = oldLabels[i] || t("settings.save_params");
      });
      saveBtns.forEach((b) => { b.disabled = true; b.textContent = t("settings.saving"); });
      const payload: Record<string, unknown> = {};
      const panel = document.querySelector<HTMLElement>(".settings-panel:not([hidden])");
      (panel ?? document).querySelectorAll<HTMLInputElement | HTMLSelectElement>("[data-key]").forEach((el) => {
        const raw = el instanceof HTMLInputElement && el.type === "checkbox"
          ? String(el.checked) : el.value.trim();
        const orig = (el.dataset.orig ?? "").trim();
        if (raw === orig) return;
        payload[el.dataset.key as string] = raw;
      });
      if (!Object.keys(payload).length) { restoreSave(); toast(t("settings.saved")); return; }
      let r: any;
      try { r = await post<any>("/api/settings", payload); }
      catch (err) { restoreSave(); throw err; }
      if (Array.isArray(r.ignored) && r.ignored.length) {
        restoreSave(); toast(t("settings.not_saved", { fields: r.ignored.join(", ") }), true); return;
      }
      toast(r.restart_required && r.restart_required.length
        ? t("settings.saved_restart")
        : t("toast.saved"));
      restoreSave();
      viewCache.delete("rules"); await appHooks.render(true); return;
    }
    if (id === "bot-add") {
      const v = (k: string) => (document.getElementById(k) as HTMLInputElement | HTMLSelectElement | null)?.value ?? "";
      const body: Record<string, unknown> = {
        id: v("nb-id"), name: v("nb-name"), protocol: v("nb-protocol"), app_id: v("nb-appid"),
        all_group_messages: (document.getElementById("nb-all") as HTMLInputElement | null)?.checked ?? false,
        group_admin: (document.getElementById("nb-admin") as HTMLInputElement | null)?.checked ?? false,
      };
      const secret = v("nb-secret").trim();
      if (secret) body.app_secret = secret;            // blank means "keep existing"
      const r = await post<any>("/api/bots", body);
      state.editingBot = null;
      if (r.ok) { toast(t("toast.bot_added")); (document.getElementById("app-drawer") as HTMLDialogElement | null)?.close(); (document.getElementById("app-dialog") as HTMLDialogElement | null)?.close(); viewCache.delete("bots"); await appHooks.render(true); } else toast(t("bots.add_failed", { error: r.error || t("common.unknown_reason") }), true); return;
    }
  } catch (err) {
    toast((err as Error).message, true);
  }
});

$("view").addEventListener("keydown", (e) => {
  const el = e.target as HTMLElement;
  if (el.id === "unlock-pw" && e.key === "Enter") {
    e.preventDefault();
    (document.getElementById("unlock") as HTMLButtonElement | null)?.click();
    return;
  }
  if (el.id === "turn-text" && e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    (document.getElementById("turn-send") as HTMLButtonElement | null)?.click();
  }
});


}
