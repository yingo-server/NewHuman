// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { esc, maybeEl } from "../core/html";

export interface PickerItem {
  value: string;
  label: string;
  sub?: string;
}

/**
 * Searchable single-select, replacing <select> wherever the option count is
 * unbounded (groups, bots). Keyboard: type to filter, arrows to move, enter
 * to pick, escape to close.
 */
export class Picker {
  private items: PickerItem[] = [];
  private selected = "";
  private open = false;
  private cursor = 0;
  private query = "";
  private menu: HTMLElement | null = null;

  constructor(
    private readonly root: HTMLElement,
    private readonly onChange: (value: string) => void,
    private readonly placeholder = "选择…",
  ) {
    this.render();
    document.addEventListener("click", (ev) => {
      if (this.open && !this.root.contains(ev.target as Node)) this.close();
    });
  }

  setItems(items: PickerItem[], selected?: string): void {
    this.items = items;
    if (selected !== undefined) this.selected = selected;
    if (!this.items.some((i) => i.value === this.selected)) {
      this.selected = this.items[0]?.value ?? "";
    }
    this.render();
    if (this.open) this.renderMenu();
  }

  get value(): string {
    return this.selected;
  }

  private render(): void {
    const current = this.items.find((i) => i.value === this.selected);
    this.root.className = "picker";
    this.root.innerHTML = `
      <button class="picker-trigger" type="button" aria-haspopup="listbox">
        <span class="truncate">${esc(current?.label ?? this.placeholder)}</span>
        <span class="caret"></span>
      </button>`;
    this.root.querySelector(".picker-trigger")?.addEventListener("click", (ev) => {
      ev.stopPropagation();
      this.open ? this.close() : this.show();
    });
  }

  private show(): void {
    this.open = true;
    this.query = "";
    this.cursor = Math.max(
      0,
      this.items.findIndex((i) => i.value === this.selected),
    );
    this.menu = document.createElement("div");
    this.menu.className = "picker-menu";
    this.menu.innerHTML = `
      <input class="picker-search" placeholder="搜索…" autocomplete="off">
      <div class="picker-list" role="listbox"></div>`;
    this.root.appendChild(this.menu);

    const search = this.menu.querySelector<HTMLInputElement>(".picker-search")!;
    search.addEventListener("click", (ev) => ev.stopPropagation());
    search.addEventListener("input", () => {
      this.query = search.value.trim().toLowerCase();
      this.cursor = 0;
      this.renderMenu();
    });
    search.addEventListener("keydown", (ev) => this.onKey(ev));
    this.renderMenu();
    window.setTimeout(() => search.focus(), 20);
  }

  private close(): void {
    this.open = false;
    this.menu?.remove();
    this.menu = null;
  }

  private filtered(): PickerItem[] {
    if (!this.query) return this.items;
    return this.items.filter(
      (i) =>
        i.label.toLowerCase().includes(this.query) ||
        i.value.toLowerCase().includes(this.query) ||
        (i.sub ?? "").toLowerCase().includes(this.query),
    );
  }

  private renderMenu(): void {
    const list = this.menu?.querySelector(".picker-list");
    if (!list) return;
    const items = this.filtered();
    if (!items.length) {
      list.innerHTML = `<div class="picker-empty">没有匹配项</div>`;
      return;
    }
    list.innerHTML = items
      .map(
        (it, i) =>
          `<button class="picker-item ${i === this.cursor ? "cursor" : ""} ${
            it.value === this.selected ? "on" : ""
          }" data-value="${esc(it.value)}">
            <span class="truncate">${esc(it.label)}</span>
            ${it.sub ? `<span class="sub">${esc(it.sub)}</span>` : ""}
          </button>`,
      )
      .join("");

    list.querySelectorAll<HTMLElement>(".picker-item").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        this.pick(btn.dataset.value ?? "");
      });
    });
  }

  private pick(value: string): void {
    if (!value || value === this.selected) {
      this.close();
      return;
    }
    this.selected = value;
    this.close();
    this.render();
    this.onChange(value);
  }

  private onKey(ev: KeyboardEvent): void {
    const items = this.filtered();
    if (ev.key === "Escape") {
      this.close();
      return;
    }
    if (ev.key === "ArrowDown") {
      ev.preventDefault();
      this.cursor = Math.min(items.length - 1, this.cursor + 1);
      this.renderMenu();
      return;
    }
    if (ev.key === "ArrowUp") {
      ev.preventDefault();
      this.cursor = Math.max(0, this.cursor - 1);
      this.renderMenu();
      return;
    }
    if (ev.key === "Enter") {
      ev.preventDefault();
      const hit = items[this.cursor];
      if (hit) this.pick(hit.value);
    }
  }
}

/** Mount a picker into a container id. Returns the instance. */
export function mountPicker(
  containerId: string,
  onChange: (value: string) => void,
  placeholder?: string,
): Picker | null {
  const host = maybeEl(containerId);
  if (!host) return null;
  return new Picker(host, onChange, placeholder);
}
