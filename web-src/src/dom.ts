// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

export const $ = <T extends HTMLElement = HTMLElement>(id: string): T => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`missing #${id}`);
  return el as T;
};

export function esc(value: unknown): string {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" })[c] ??
      c,
  );
}

/** Remove markdown decoration for display only. Never changes stored data. */
export function plain(value: unknown): string {
  return String(value ?? "")
    .replace(/```[\s\S]*?```/g, "")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/(?<!\*)\*(?!\*)([^*\n]+?)(?<!\*)\*(?!\*)/g, "$1")
    .replace(/^\s{0,3}#{1,6}\s*/gm, "")
    .replace(/^\s*[-*+]\s+/gm, "")
    .trim();
}

export const fmt = (n: number | undefined): string =>
  (n ?? 0).toLocaleString("en-US");

export function timeAgo(ts: number | undefined): string {
  if (!ts) return "—";
  const delta = Math.floor(Date.now() / 1000) - ts;
  if (delta < 0) return "刚刚";
  if (delta < 60) return "刚刚";
  if (delta < 3600) return `${Math.floor(delta / 60)} 分钟前`;
  if (delta < 86400) return `${Math.floor(delta / 3600)} 小时前`;
  return `${Math.floor(delta / 86400)} 天前`;
}

export function clock(ts: number | undefined): string {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

export function dayLabel(ts: number): string {
  const d = new Date(ts * 1000);
  const today = new Date();
  const same = (a: Date, b: Date) =>
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate();
  if (same(d, today)) return "今天";
  const yesterday = new Date(today.getTime() - 86400000);
  if (same(d, yesterday)) return "昨天";
  return `${d.getMonth() + 1} 月 ${d.getDate()} 日`;
}

export function toast(message: string, bad = false): void {
  const host = $("toasts");
  const el = document.createElement("div");
  el.className = `toast${bad ? " bad" : ""}`;
  el.textContent = message;
  el.setAttribute("role", bad ? "alert" : "status");
  host.appendChild(el);
  window.setTimeout(() => {
    el.classList.add("out");
    window.setTimeout(() => el.remove(), 220);
  }, 2600);
}

export function busy(button: HTMLElement, on: boolean, label?: string): void {
  if (on) {
    button.dataset.label = button.textContent ?? "";
    button.setAttribute("aria-busy", "true");
    button.setAttribute("disabled", "true");
    if (label) button.textContent = label;
  } else {
    button.removeAttribute("aria-busy");
    button.removeAttribute("disabled");
    if (button.dataset.label) button.textContent = button.dataset.label;
  }
}

export function on<T extends HTMLElement>(
  el: T,
  event: keyof HTMLElementEventMap | string,
  handler: (ev: Event) => void,
): void {
  el.addEventListener(event, handler as EventListener);
}

/** Delegated click handler: fires when a matching ancestor is clicked. */
export function delegate(
  root: HTMLElement,
  selector: string,
  handler: (target: HTMLElement, ev: MouseEvent) => void,
): void {
  root.addEventListener("click", (ev) => {
    const target = (ev.target as HTMLElement).closest<HTMLElement>(selector);
    if (target && root.contains(target)) handler(target, ev as MouseEvent);
  });
}

export function dialog(options: {
  title: string;
  body: string;
  confirmLabel: string;
  value?: string;
  placeholder?: string;
  onConfirm: (value: string) => void | Promise<void>;
}): void {
  const host = $("dialogs");
  const scrim = document.createElement("div");
  scrim.className = "scrim";
  scrim.innerHTML = `
    <div class="dialog" role="dialog" aria-modal="true" aria-label="${esc(options.title)}">
      <h3>${esc(options.title)}</h3>
      <p>${esc(options.body)}</p>
      <input class="input" id="dialogInput" value="${esc(options.value ?? "")}"
             placeholder="${esc(options.placeholder ?? "")}">
      <div class="dialog-foot">
        <button class="btn ghost" data-act="cancel">取消</button>
        <button class="btn primary" data-act="ok">${esc(options.confirmLabel)}</button>
      </div>
    </div>`;
  host.appendChild(scrim);

  const input = scrim.querySelector<HTMLInputElement>("#dialogInput")!;
  const close = () => scrim.remove();

  const confirm = async () => {
    await options.onConfirm(input.value.trim());
    close();
  };

  scrim.querySelector('[data-act="cancel"]')!.addEventListener("click", close);
  scrim.querySelector('[data-act="ok"]')!.addEventListener("click", () => {
    void confirm();
  });
  scrim.addEventListener("click", (ev) => {
    if (ev.target === scrim) close();
  });
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") void confirm();
    if (ev.key === "Escape") close();
  });
  window.setTimeout(() => input.focus(), 40);
}

/** Yes/no confirmation. Resolves true only when the operator confirms. */
export function confirmDialog(options: {
  title: string;
  body: string;
  confirmLabel?: string;
  danger?: boolean;
}): Promise<boolean> {
  return new Promise((resolve) => {
    const host = $("dialogs");
    const scrim = document.createElement("div");
    scrim.className = "scrim";
    scrim.innerHTML = `
      <div class="dialog" role="alertdialog" aria-modal="true" aria-label="${esc(options.title)}">
        <h3>${esc(options.title)}</h3>
        <p>${esc(options.body)}</p>
        <div class="dialog-foot">
          <button class="btn ghost" data-act="cancel">取消</button>
          <button class="btn ${options.danger ? "danger" : "primary"}" data-act="ok">
            ${esc(options.confirmLabel ?? "确认")}
          </button>
        </div>
      </div>`;
    host.appendChild(scrim);

    const close = (result: boolean) => {
      scrim.remove();
      resolve(result);
    };
    scrim.querySelector('[data-act="cancel"]')!.addEventListener("click", () => close(false));
    scrim.querySelector('[data-act="ok"]')!.addEventListener("click", () => close(true));
    scrim.addEventListener("click", (ev) => {
      if (ev.target === scrim) close(false);
    });
    document.addEventListener(
      "keydown",
      (ev) => {
        if (ev.key === "Escape") close(false);
      },
      { once: true },
    );
    window.setTimeout(
      () => scrim.querySelector<HTMLElement>('[data-act="ok"]')?.focus(),
      40,
    );
  });
}

export function skeleton(rows = 3): string {
  return Array.from({ length: rows })
    .map(() => `<div class="skel" style="margin-bottom:10px"></div>`)
    .join("");
}
