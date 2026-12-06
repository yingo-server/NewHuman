// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

/** HTML escaping and template helpers. Never interpolate raw data without esc. */

export function esc(value: unknown): string {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" })[c] ?? c,
  );
}

/** Strip markdown decoration for display. Stored data is never altered. */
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

/** Tagged template that escapes every interpolation by default. */
export function html(strings: TemplateStringsArray, ...values: unknown[]): string {
  return strings.reduce((out, str, i) => {
    const v = values[i];
    const piece = v === undefined || v === null ? "" : esc(v);
    return out + str + piece;
  }, "");
}

/** Mark a value as already-safe HTML. Use only for strings this module built. */
export class Raw {
  constructor(readonly value: string) {}
  toString(): string {
    return this.value;
  }
}
export const raw = (s: string): Raw => new Raw(s);

/** Interpolate without escaping. Only for Raw or trusted markup. */
export function safeHtml(strings: TemplateStringsArray, ...values: unknown[]): string {
  return strings.reduce((out, str, i) => {
    const v = values[i];
    const piece = v instanceof Raw ? v.value : v === undefined || v === null ? "" : String(v);
    return out + str + piece;
  }, "");
}

export function el<T extends HTMLElement = HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error(`#${id} not found`);
  return node as T;
}

export function maybeEl<T extends HTMLElement = HTMLElement>(id: string): T | null {
  return document.getElementById(id) as T | null;
}

/** Delegate one listener for a subtree. Cheaper and safer than per-node binding. */
export function on(
  root: HTMLElement,
  event: string,
  selector: string,
  handler: (target: HTMLElement, ev: Event) => void,
): void {
  root.addEventListener(event, (ev) => {
    const start = ev.target as HTMLElement | null;
    const match = start?.closest<HTMLElement>(selector);
    if (match && root.contains(match)) handler(match, ev);
  });
}
