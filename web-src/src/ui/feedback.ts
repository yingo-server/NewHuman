// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { esc, maybeEl } from "../core/html";

/* ---------- toast ---------- */

export function toast(message: string, bad = false): void {
  const host = maybeEl("toasts");
  if (!host) return;
  const node = document.createElement("div");
  node.className = `toast${bad ? " bad" : ""}`;
  node.textContent = message;
  host.appendChild(node);
  window.setTimeout(() => {
    node.classList.add("out");
    window.setTimeout(() => node.remove(), 220);
  }, 2600);
}

/* ---------- dialog ---------- */

interface DialogOptions {
  title: string;
  body?: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
}

function openDialog(options: DialogOptions): Promise<boolean> {
  return new Promise((resolve) => {
    const host = maybeEl("dialogs");
    if (!host) {
      resolve(false);
      return;
    }
    const scrim = document.createElement("div");
    scrim.className = "scrim";
    scrim.innerHTML = `
      <div class="dialog" role="alertdialog" aria-modal="true">
        <h3>${esc(options.title)}</h3>
        ${options.body ? `<p>${esc(options.body)}</p>` : ""}
        <div class="dialog-foot">
          <button class="btn ghost" data-act="cancel">${esc(options.cancelLabel ?? "取消")}</button>
          <button class="btn ${options.danger ? "danger" : "primary"}" data-act="ok">
            ${esc(options.confirmLabel ?? "确认")}
          </button>
        </div>
      </div>`;
    host.appendChild(scrim);

    const finish = (value: boolean) => {
      document.removeEventListener("keydown", onKey);
      scrim.remove();
      resolve(value);
    };
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") finish(false);
      if (ev.key === "Enter") finish(true);
    };

    scrim.querySelector('[data-act="cancel"]')?.addEventListener("click", () => finish(false));
    scrim.querySelector('[data-act="ok"]')?.addEventListener("click", () => finish(true));
    scrim.addEventListener("click", (ev) => {
      if (ev.target === scrim) finish(false);
    });
    document.addEventListener("keydown", onKey);
    window.setTimeout(
      () => scrim.querySelector<HTMLElement>('[data-act="ok"]')?.focus(),
      40,
    );
  });
}

export const confirm = openDialog;

/* ---------- busy state ---------- */

/** Put a button into a pending state and restore it afterwards. */
export async function busy<T>(
  btn: HTMLElement | null,
  task: () => Promise<T>,
  label = "处理中",
): Promise<T> {
  if (!btn) return task();
  const original = btn.innerHTML;
  btn.setAttribute("aria-busy", "true");
  btn.innerHTML = `<span class="spinner"></span>${esc(label)}`;
  (btn as HTMLButtonElement).disabled = true;
  try {
    return await task();
  } finally {
    btn.removeAttribute("aria-busy");
    (btn as HTMLButtonElement).disabled = false;
    btn.innerHTML = original;
  }
}
