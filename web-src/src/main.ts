// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

// App controller: shell, routing, live refresh and delegated actions.
// Page rendering lives in views/*, infrastructure in core/* and ui/*.

import { applyI18n, langPref, setLangPref, t } from "./i18n";
import { $, card, nearBottom, num, scrollBottom, sec, setLoading, toast } from "./core/dom";
import { cached, editPw, req } from "./core/api";
import { state, VIEWS, cache, viewCache, appHooks, syncHash, type ViewName } from "./core/state";
import { renderOverview } from "./views/overview";
import { renderChats } from "./views/chats";
import { renderBots } from "./views/bots";
import { renderProviders } from "./views/providers";
import { renderSettings } from "./views/settings";
import { renderGuide } from "./views/guide";
import { renderLock } from "./views/lock";
import { bindActions } from "./actions";
import { refreshThreadLive } from "./core/live";
import { isDemo } from "./core/demo";
import { isSoundEnabled, setSoundEnabled, sound, unlockAudio } from "./core/sound";


const NAV_LABEL: Record<ViewName, "nav.overview" | "nav.chats" | "nav.bots" | "nav.providers" | "nav.settings" | "nav.guide"> = {
  run: "nav.overview", groups: "nav.chats", bots: "nav.bots", providers: "nav.providers",
  rules: "nav.settings", docs: "nav.guide",
};

const VALID_VIEWS: ViewName[] = ["run", "groups", "bots", "providers", "rules", "docs"];

/** Parse #/view or #/groups/<bot>/<group>/<subpane> into app state. */
function applyHash(): ViewName | null {
  const m = /^#\/([a-z]+)(?:\/([^/]+)\/([^/]+)(?:\/([a-z]+))?)?/.exec(location.hash);
  if (!m || !VALID_VIEWS.includes(m[1] as ViewName)) return null;
  state.view = m[1] as ViewName;
  if (m[1] === "groups" && m[2] && m[3]) {
    try {
      state.bot = decodeURIComponent(m[2]);
      state.group = decodeURIComponent(m[3]);
      state.msgOffset = 0;
    } catch { /* keep current selection */ }
    if (m[4] && ["transcript", "persona", "security", "stats"].includes(m[4])) {
      state.subpane = m[4] as typeof state.subpane;
    }
  }
  return state.view;
}

function nav(): void {
  $("nav").innerHTML = VIEWS.map((id) =>
    `<button data-nav="${id}" class="${id === state.view ? "on" : ""}">${t(NAV_LABEL[id])}</button>`).join("");
}

$("nav").addEventListener("click", async (e) => {
  const el = (e.target as HTMLElement).closest<HTMLElement>("[data-nav]");
  if (!el) return;
  state.view = el.dataset.nav as ViewName;
  syncHash();
  await render();
  if (state.view === "groups" && state.subpane === "transcript") {
    scrollBottom();
    setTimeout(scrollBottom, 80);
    setTimeout(scrollBottom, 300);
  }
});

async function loadOverview(force = false): Promise<void> {
  if (force) cache.delete("overview");
  state.ov = await cached("overview", () => req<any>("/api/overview"));
  if (!state.group && state.ov.groups?.[0]) {
    state.bot = state.ov.groups[0].bot_id || "default";
    state.group = state.ov.groups[0].session_id || state.ov.groups[0].group_id;
  }
}

let renderGen = 0;

function skeleton(): string {
  return `<section class="card"><h2>${t("common.loading")}</h2>
    <div class="stats">${'<div class="stat skel"></div>'.repeat(4)}</div>
    <div class="skel skel-line"></div><div class="skel skel-line"></div><div class="skel skel-line"></div>
  </section>`;
}

async function buildViewFor(target: ViewName): Promise<string> {
  if (target === "run") { await loadOverview(); return renderOverview(state.ov); }
  if (target === "groups") { await loadOverview(); return renderChats(); }
  if (target === "bots") return renderBots();
  if (target === "providers") return renderProviders();
  if (target === "rules") return renderSettings();
  return renderGuide();
}

appHooks.render = render;

function animateCounters(root: HTMLElement): void {
  const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  root.querySelectorAll<HTMLElement>("[data-count]").forEach((el) => {
    const target = Number(el.dataset.count || 0);
    if (!Number.isFinite(target)) return;
    if (reduced) { el.textContent = num(target); return; }
    const start = performance.now();
    const duration = 650;
    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = num(Math.round(target * eased));
      if (p < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
}

async function render(force = false): Promise<void> {
  const gen = ++renderGen;
  nav();
  const host = $("view");
  const se = document.scrollingElement || document.documentElement;
  const keepY = state.lastView === state.view ? se.scrollTop : 0;
  const enterGroups = state.view === "groups" && state.lastView !== state.view && state.subpane === "transcript";
  const keepBottom = state.view === "groups" && state.subpane === "transcript" && (nearBottom() || enterGroups);
  if (!isDemo() && !editPw()) {
    host.innerHTML = renderLock();
    applyI18n(document.body);
    setLoading(false);
    return;
  }

  // 1) 立即绘制：有缓存就显示上次内容，否则显示骨架
  const cached = viewCache.get(state.view);
  if (cached && !force) { host.innerHTML = cached.html; applyI18n(document.body); }
  else host.innerHTML = skeleton();

  // 2) 后台刷新
  setLoading(true);
  const target = state.view;
  try {
    const html = await buildViewFor(target);
    if (target === "run" && state.ov?.runtime) (state.ov.runtime as any)._clientAt = Date.now();
    viewCache.set(target, { html, t: Date.now() });
    if (gen !== renderGen || state.view !== target) return; // 已切走：只存缓存，不覆盖屏幕
    host.innerHTML = html;
    applyI18n(document.body);
    host.classList.remove("view-in");
    void host.offsetWidth;
    host.classList.add("view-in");
    animateCounters(host);
    state.lastView = state.view;
    if (target === "groups") syncHash();
    if (keepBottom) { scrollBottom(); requestAnimationFrame(scrollBottom); }
    else if (keepY > 0) se.scrollTop = Math.min(keepY, se.scrollHeight);
  } catch (err) {
    if (gen !== renderGen) return;
    if (!cached) {
      host.innerHTML = card(t("error.load_title"), `<p>${t("error.load_body")}</p>
        <div class="toolbar"><button data-act="refresh">${t("common.retry")}</button></div>`);
    } else {
      toast(t("error.refresh_failed", { msg: (err as Error).message }), true);
    }
  } finally {
    if (gen === renderGen) setLoading(false);
  }
}

function overviewNumber(key: string, value: string): void {
  const el = document.querySelector(`[data-ov="${key}"]`);
  if (el) el.textContent = value;
}

async function refreshOverviewLive(): Promise<void> {
  if (state.view !== "run" || document.hidden || !state.ov || !editPw() || state.liveBusy) return;
  state.liveBusy = true;
  try {
    const data = await req<any>("/api/overview");
    state.ov = data;
    cache.set("overview", { t: Date.now(), v: data });
    const st = data.stats ?? {}, us = st.usage ?? {}, rt = data.runtime ?? {};
    const today = st.today ?? {}, tu = today.usage ?? {};
    (rt as any)._clientAt = Date.now();
    overviewNumber("today_input", num(tu.input_tokens));
    overviewNumber("today_output", num(tu.output_tokens));
    overviewNumber("today_in", num(today.in_count));
    overviewNumber("today_out", num(today.out_count));
    overviewNumber("total_input", num(us.input_tokens));
    overviewNumber("total_output", num(us.output_tokens));
    overviewNumber("total_in", num(st.in_count));
    overviewNumber("total_out", num(st.out_count));
    overviewNumber("today_tokens", num(Number(tu.input_tokens || 0) + Number(tu.output_tokens || 0)));
    overviewNumber("total_tokens", num(Number(us.input_tokens || 0) + Number(us.output_tokens || 0)));
    overviewNumber("today_messages", num(Number(today.in_count || 0) + Number(today.out_count || 0)));
    overviewNumber("total_messages", num(Number(st.in_count || 0) + Number(st.out_count || 0)));
    overviewNumber("sessions", num((data.groups ?? []).length));
    overviewNumber("memos", num(data.memos));
    overviewNumber("starts", num(rt.starts));
    overviewNumber("groups", String((data.groups ?? []).length));
    overviewNumber("bots", num(data.bots));
    overviewNumber("memos", num(data.memos));
  } catch { /* 静默：保留上一屏 */ }
  finally { state.liveBusy = false; }
}

function mountLangPicker(): void {
  if (document.getElementById("lang-select")) return;
  const sel = document.createElement("select");
  sel.id = "lang-select";
  sel.className = "lang-select";
  sel.innerHTML = `<option value="auto">${t("lang.auto")}</option><option value="zh">${t("lang.zh")}</option><option value="en">${t("lang.en")}</option>`;
  sel.value = langPref();
  sel.addEventListener("change", () => {
    setLangPref(sel.value as "auto" | "zh" | "en");
    viewCache.clear();
    void render(true);
  });
  document.querySelector("#header-tools")?.appendChild(sel);
}

function mountSoundToggle(): void {
  if (document.getElementById("sound-toggle")) return;
  const btn = document.createElement("button");
  btn.id = "sound-toggle";
  btn.type = "button";
  const paint = () => { btn.textContent = `SND:${isSoundEnabled() ? "ON" : "OFF"}`; btn.classList.toggle("on", isSoundEnabled()); };
  paint();
  btn.addEventListener("click", () => { setSoundEnabled(!isSoundEnabled()); paint(); });
  document.querySelector("#header-tools")?.appendChild(btn);
}

function prefetch(): void {
  if (!editPw()) return;
  const rest: ViewName[] = [];
  for (const id of VIEWS) if (id !== state.view) rest.push(id);
  let i = 0;
  const step = () => {
    if (i >= rest.length) return;
    const target = rest[i++];
    if (!target) return;
    if (viewCache.has(target)) { step(); return; }
    buildViewFor(target)
      .then((html) => { if (target === "run" && state.ov?.runtime) (state.ov.runtime as any)._clientAt = Date.now();
        viewCache.set(target, { html, t: Date.now() }); })
      .catch(() => { /* 预取失败忽略，点击时会重试 */ })
      .finally(() => setTimeout(step, 120));
  };
  const idle = (window as any).requestIdleCallback;
  if (idle) idle(() => step(), { timeout: 2000 });
  else setTimeout(step, 1500);
}

// ---------- 启动 ----------

window.addEventListener("hashchange", () => {
  if (applyHash()) {
    viewCache.delete("groups"); // selection may have changed via deep link
    void render();
  }
});

// The console owns its own history. Keep a sentinel so a horizontal swipe /
// browser back gesture does not discard an unsaved panel.
try {
  history.replaceState({ nh: "guard" }, "", location.href);
  history.pushState({ nh: "guard" }, "", location.href);
  window.addEventListener("popstate", () => {
    history.pushState({ nh: "guard" }, "", location.href);
  });
} catch { /* history not available */ }


bindActions();
if (isDemo()) {
  document.body.classList.add("demo-mode");
  const small = document.querySelector(".brand small");
  if (small) small.textContent = "demo@newhuman:~$ // random";
}
mountLangPicker();
mountSoundToggle();
document.addEventListener("pointerdown", (e) => {
  unlockAudio();
  if ((e.target as HTMLElement).closest("button")) sound("click");
}, true);
// 深链接：刷新 / 收藏 / 分享后停留在同一页
(function restoreViewFromHash() {
  applyHash();
})();
void render();
window.addEventListener("load", () => setTimeout(prefetch, 800));
// Keep runtime counters live without hitting the server.
window.setInterval(() => {
  if (state.view !== "groups" || document.hidden) return;
  void refreshThreadLive();
}, 6000);
window.setInterval(() => {
  if (state.view !== "run" || document.hidden) return;
  void refreshOverviewLive();
}, 10000);
window.setInterval(() => {
  if (state.view !== "run") return;
  const rt = state.ov?.runtime;
  if (!rt) return;
  const t0 = Number((rt as any)._clientAt ?? Date.now());
  const up = document.querySelector("[data-rt=\"uptime\"]");
  const age = document.querySelector("[data-rt=\"age\"]");
  if (up) up.textContent = sec(Math.max(0, rt.uptime_seconds + (Date.now() - t0) / 1000));
  if (age) age.textContent = sec(Math.max(0, rt.age_seconds + (Date.now() - t0) / 1000));
}, 1000);


