// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { applyI18n, lang, t } from "../i18n";
import { sound } from "./sound";

export const $ = <T extends HTMLElement = HTMLElement>(id: string): T => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`missing #${id}`);
  return el as T;
};

export const esc = (v: unknown): string =>
  String(v ?? "").replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[c] ?? c));

export const num = (n: unknown): string =>
  Number(n ?? 0).toLocaleString(lang() === "en" ? "en-US" : "zh-CN");

export const sec = (s: unknown): string => {
  const v = Math.floor(Number(s ?? 0));
  if (v < 60) return t("time.seconds", { n: v });
  if (v < 3600) return t("time.minutes", { m: Math.floor(v / 60), s: v % 60 });
  if (v < 86400) return t("time.hours", { h: Math.floor(v / 3600), m: Math.floor((v % 3600) / 60) });
  return t("time.days", { d: Math.floor(v / 86400), h: Math.floor((v % 86400) / 3600) });
};

export const clock = (ts: number): string =>
  ts ? new Date(ts * 1000).toLocaleString(lang() === "en" ? "en-GB" : "zh-CN", { hour12: false }) : "—";

export function toast(msg: string, bad = false): void {
  const box = $("toast");
  const el = document.createElement("div");
  el.className = bad ? "toast bad" : "toast";
  el.textContent = msg;
  box.appendChild(el);
  sound(bad ? "error" : "ok");
  setTimeout(() => el.remove(), 3200);
}

export const card = (title: string, body: string): string =>
  `<section class="card"><h2>${esc(title)}</h2>${body}</section>`;

export const kv = (rows: Array<[string, string]>, cls = ""): string =>
  `<div class="kv ${cls}">${rows.map(([k, v]) =>
    `<div><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>`;

export function nearBottom(): boolean {
  const se = document.scrollingElement || document.documentElement;
  return se.scrollHeight - se.scrollTop - se.clientHeight < 180;
}

export function scrollBottom(): void {
  const se = document.scrollingElement || document.documentElement;
  se.scrollTop = se.scrollHeight;
}

export function setLoading(on: boolean): void {
  let el = document.getElementById("loading-dot");
  if (!el) {
    el = document.createElement("span");
    el.id = "loading-dot";
    el.className = "loading-dot";
    document.querySelector("header")?.appendChild(el);
  }
  el.hidden = !on;
}

export function openDialog(title: string, body: string): void {
  document.getElementById("app-dialog")?.remove();
  const dlg = document.createElement("dialog");
  dlg.className = "dialog";
  dlg.innerHTML = `<h2>${esc(title)}<button class="dialog-close" data-act="dialog-close" aria-label="${t("common.close")}">×</button></h2><div class="dialog-body">${body}</div>`;
  dlg.id = "app-dialog";
  document.body.appendChild(dlg);
  dlg.addEventListener("close", () => { if (document.getElementById("app-dialog") === dlg) dlg.remove(); });
  dlg.addEventListener("click", (e) => {
    if ((e.target as HTMLElement).dataset.act === "dialog-close") dlg.close();
  });
  dlg.showModal();
  applyI18n(dlg);
}

export function openDrawer(title: string, body: string): void {
  document.getElementById("app-drawer")?.remove();
  const dlg = document.createElement("dialog");
  dlg.className = "drawer";
  dlg.id = "app-drawer";
  dlg.innerHTML = `<h2>${esc(title)}<button class="dialog-close" data-act="drawer-close" aria-label="${t("common.close")}">×</button></h2><div class="drawer-body">${body}</div>`;
  document.body.appendChild(dlg);
  dlg.addEventListener("close", () => { if (document.getElementById("app-drawer") === dlg) dlg.remove(); });
  dlg.addEventListener("click", (e) => {
    const el = e.target as HTMLElement;
    if (el.dataset.act === "drawer-close" || el === dlg) dlg.close();
  });
  dlg.showModal();
  applyI18n(dlg);
}
