// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { $, esc } from "./dom";
import { DOC_SECTIONS, GLOSSARY, NAV_HELP, type DocSection } from "./docs";

const SEEN_KEY = "nh.docs.seen";

export function docsSeen(): boolean {
  try {
    return localStorage.getItem(SEEN_KEY) === "1";
  } catch {
    return false;
  }
}

function markSeen(): void {
  try {
    localStorage.setItem(SEEN_KEY, "1");
  } catch {
    /* storage unavailable */
  }
}

function renderSection(s: DocSection): string {
  return `<section class="doc-sec">
    <h3>${esc(s.title)}</h3>
    ${s.body.map((p) => `<p>${esc(p)}</p>`).join("")}
    ${s.code ? `<pre>${esc(s.code)}</pre>` : ""}
  </section>`;
}

/**
 * Full documentation modal.
 *
 * Opens automatically on first visit, and on demand from Settings. The
 * "show once" checkbox controls whether it reappears on the next load.
 */
export function openDocs(options: { firstRun?: boolean } = {}): void {
  const host = $("dialogs");
  const scrim = document.createElement("div");
  scrim.className = "scrim";

  const tabs = [
    { key: "arch", label: "架构" },
    { key: "terms", label: "术语" },
    { key: "nav", label: "界面" },
  ] as const;

  scrim.innerHTML = `
    <div class="doc" role="dialog" aria-modal="true" aria-label="NewHuman 说明">
      <header class="doc-head">
        <div>
          <h2>NewHuman 说明</h2>
          <p>先看架构，再看术语。随时可以在设置里重新打开。</p>
        </div>
        <button class="btn ghost sm" data-act="close" aria-label="关闭">关闭</button>
      </header>
      <nav class="seg doc-tabs">
        ${tabs.map((t, i) => `<button data-tab="${t.key}" class="${i === 0 ? "on" : ""}">${t.label}</button>`).join("")}
      </nav>
      <div class="doc-body">
        <div data-panel="arch" class="doc-panel">
          ${DOC_SECTIONS.map(renderSection).join("")}
        </div>
        <div data-panel="terms" class="doc-panel" hidden>
          ${GLOSSARY.map(
            (g) => `<div class="term">
              <div class="term-name">${esc(g.term)}</div>
              <div class="term-body">${esc(g.body)}</div>
              ${g.detail ? `<div class="term-detail">${esc(g.detail)}</div>` : ""}
            </div>`,
          ).join("")}
        </div>
        <div data-panel="nav" class="doc-panel" hidden>
          ${NAV_HELP.map(
            (n) => `<div class="term">
              <div class="term-name">${esc(n.term)}</div>
              <div class="term-body">${esc(n.body)}</div>
            </div>`,
          ).join("")}
        </div>
      </div>
      <footer class="doc-foot">
        ${
          options.firstRun
            ? `<label class="check"><input type="checkbox" id="doc-once" checked>
                 <span>不再自动弹出（仍可在设置里打开）</span></label>`
            : `<span class="hint">设置 → 说明文档 可再次打开</span>`
        }
        <button class="btn primary" data-act="ok">${options.firstRun ? "开始使用" : "关闭"}</button>
      </footer>
    </div>`;
  host.appendChild(scrim);

  const close = () => {
    if (options.firstRun) {
      const once = scrim.querySelector<HTMLInputElement>("#doc-once");
      if (once?.checked) markSeen();
      else {
        try {
          localStorage.removeItem(SEEN_KEY);
        } catch {
          /* ignore */
        }
      }
    }
    scrim.remove();
  };

  scrim.querySelectorAll<HTMLElement>("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.tab;
      scrim.querySelectorAll<HTMLElement>("[data-tab]").forEach((b) =>
        b.classList.toggle("on", b === btn),
      );
      scrim.querySelectorAll<HTMLElement>("[data-panel]").forEach((p) => {
        p.hidden = p.dataset.panel !== key;
      });
    });
  });

  scrim.querySelectorAll<HTMLElement>('[data-act="close"],[data-act="ok"]').forEach((b) =>
    b.addEventListener("click", close),
  );
  scrim.addEventListener("click", (ev) => {
    if (ev.target === scrim) close();
  });
  document.addEventListener("keydown", function onKey(ev) {
    if (!scrim.isConnected) {
      document.removeEventListener("keydown", onKey);
      return;
    }
    if (ev.key === "Escape") close();
  });
}
