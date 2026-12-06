// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { esc, maybeEl } from "../core/html";
import { store } from "../core/store";

export interface SectionDef {
  key: string;
  label: string;
  title: string;
  subtitle: string;
  /** Sub-views shown as a segmented control under the header. */
  tabs?: Array<{ key: string; label: string }>;
  /** Rendered into #content. Return the HTML and optionally bind handlers. */
  render: (sub: string) => Promise<string> | string;
  /** Extra header buttons, as markup. */
  actions?: () => string;
}

let sections: SectionDef[] = [];
let active = "";
let activeTab = "";
let onNavigate: (path: string) => void = () => {};

export function registerSections(list: SectionDef[]): void {
  sections = list;
}

export function setNavigator(fn: (path: string) => void): void {
  onNavigate = fn;
}

function navButton(sec: SectionDef): string {
  const badge = sec.key === "rules" && store.memoUnread > 0
    ? `<span class="tag bad" style="margin-left:auto">${store.memoUnread}</span>`
    : "";
  return `<button class="navbtn ${sec.key === active ? "on" : ""}" data-nav="${esc(sec.key)}">
    ${esc(sec.label)}${badge}
  </button>`;
}

export function renderNav(): void {
  const nav = maybeEl("nav");
  if (!nav) return;
  nav.innerHTML = sections.map(navButton).join("");
}

export function renderFoot(): void {
  const foot = maybeEl("sidefoot");
  if (!foot) return;
  const v = store.version;
  foot.innerHTML = `
    <span class="tag ${store.live ? "ok" : ""}" title="${store.live ? "实时连接正常" : "正在重连"}">
      ${store.live ? "实时" : "重连中"}
    </span>
    <div style="margin-top:6px">${esc(v?.display ?? "NewHuman")}</div>
    <div>${esc(v?.license ?? "")}</div>`;
}

/** Highlight the active section, re-rendering only the nav. */
export function setActive(key: string): void {
  active = key;
  renderNav();
}

export function currentSection(): SectionDef | undefined {
  return sections.find((s) => s.key === active);
}

export function currentTab(): string {
  return activeTab;
}

/** Redraw the whole main column for a section + sub tab. */
export async function paint(sectionKey: string, sub: string): Promise<void> {
  const sec = sections.find((s) => s.key === sectionKey) ?? sections[0];
  if (!sec) return;
  active = sec.key;

  const tab = sec.tabs?.some((t) => t.key === sub) ? sub : (sec.tabs?.[0]?.key ?? "");
  activeTab = tab;

  const crumb = maybeEl("crumb");
  const title = maybeEl("title");
  const subtitle = maybeEl("subtitle");
  const actions = maybeEl("actions");
  const content = maybeEl("content");
  if (!content) return;

  if (crumb) crumb.textContent = `NewHuman / ${sec.label}`;
  if (title) title.textContent = sec.title;
  if (subtitle) subtitle.textContent = sec.subtitle;
  if (actions) actions.innerHTML = sec.actions ? sec.actions() : "";
  renderNav();
  renderFoot();

  const tabsHtml = sec.tabs?.length
    ? `<div class="seg" id="subtabs" style="margin-bottom:16px">${sec.tabs
        .map(
          (t) =>
            `<button data-sub="${esc(t.key)}" class="${t.key === tab ? "on" : ""}">${esc(
              t.label,
            )}</button>`,
        )
        .join("")}</div>`
    : "";

  let body: string;
  try {
    body = await sec.render(tab);
  } catch (err) {
    body = `<div class="empty"><b>加载失败</b>${esc((err as Error).message)}</div>`;
  }

  content.innerHTML = tabsHtml + body;
}

export function bindShell(root: HTMLElement): void {
  root.addEventListener("click", (ev) => {
    const target = ev.target as HTMLElement;

    const nav = target.closest<HTMLElement>("[data-nav]");
    if (nav) {
      onNavigate(`/${nav.dataset.nav}`);
      return;
    }

    const sub = target.closest<HTMLElement>("[data-sub]");
    if (sub) {
      onNavigate(`/${active}/${sub.dataset.sub}`);
    }
  });
}
