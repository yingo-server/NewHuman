// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { esc } from "../core/html";

/** Small markup builders. No behaviour, no data access. */

export function button(
  label: string,
  opts: {
    act?: string;
    variant?: "primary" | "ghost" | "danger";
    size?: "sm";
    id?: string;
    block?: boolean;
    data?: Record<string, string>;
  } = {},
): string {
  const cls = ["btn", opts.variant ?? "", opts.size ?? "", opts.block ? "block" : ""]
    .filter(Boolean)
    .join(" ");
  const attr = opts.act ? ` data-act="${esc(opts.act)}"` : "";
  const data = Object.entries(opts.data ?? {})
    .map(([k, v]) => ` data-${esc(k)}="${esc(v)}"`)
    .join("");
  const id = opts.id ? ` id="${esc(opts.id)}"` : "";
  return `<button class="${cls}"${id}${attr}${data}>${esc(label)}</button>`;
}

export function tag(text: string, tone: "ok" | "warn" | "bad" | "brand" | "" = ""): string {
  return `<span class="tag ${tone}">${esc(text)}</span>`;
}

export function switchRow(opts: {
  name: string;
  label: string;
  checked: boolean;
  act: string;
  hint?: string;
}): string {
  return `<div class="prop">
    <div class="prop-info">
      <div class="prop-name">${esc(opts.label)}</div>
      ${opts.hint ? `<div class="prop-hint">${esc(opts.hint)}</div>` : ""}
    </div>
    <div class="prop-control">
      <label class="switch">
        <input type="checkbox" data-act="${esc(opts.act)}" data-name="${esc(opts.name)}"
          ${opts.checked ? "checked" : ""}>
        <span class="switch-track"></span>
        <span>${esc(opts.checked ? "已开启" : "已关闭")}</span>
      </label>
    </div>
  </div>`;
}

export function propRow(opts: {
  label: string;
  hint?: string;
  control: string;
}): string {
  return `<div class="prop">
    <div class="prop-info">
      <div class="prop-name">${esc(opts.label)}</div>
      ${opts.hint ? `<div class="prop-hint">${esc(opts.hint)}</div>` : ""}
    </div>
    <div class="prop-control">${opts.control}</div>
  </div>`;
}

export function segmented(
  nameOrItems: string | Array<string | { id: string; label: string }>,
  maybeOptions?: Array<{ value: string; label: string }>,
  maybeCurrent = "",
): string {
  if (Array.isArray(nameOrItems)) {
    const active = maybeOptions as unknown as string | undefined;
    return `<div class="seg">${nameOrItems
      .map((item) => {
        const id = typeof item === "string" ? item : item.id;
        const label = typeof item === "string" ? item : item.label;
        return `<button data-value="${esc(id)}" class="${id === active ? "on" : ""}">${esc(label)}</button>`;
      })
      .join("")}</div>`;
  }
  const name = nameOrItems;
  const options = maybeOptions ?? [];
  const current = maybeCurrent;
  return `<div class="seg" data-seg="${esc(name)}">${options
    .map(
      (o) =>
        `<button data-value="${esc(o.value)}" class="${o.value === current ? "on" : ""}">${esc(
          o.label,
        )}</button>`,
    )
    .join("")}</div>`;
}

export function stats(items: Array<{ k: string; v: string; m?: string }>): string {
  return `<div class="stats">${items
    .map(
      (s) => `<div class="stat">
        <div class="stat-k">${esc(s.k)}</div>
        <div class="stat-v">${esc(s.v)}</div>
        ${s.m ? `<div class="stat-m">${esc(s.m)}</div>` : ""}
      </div>`,
    )
    .join("")}</div>`;
}

export function rows(
  items: Array<{ name: string; meta?: string; side?: string; act?: string; data?: Record<string, string> }>,
  emptyText = "暂无记录",
): string {
  if (!items.length) return `<div class="empty">${esc(emptyText)}</div>`;
  return `<div class="list">${items
    .map((it) => {
      const attrs = Object.entries(it.data ?? {})
        .map(([k, v]) => `data-${k}="${esc(v)}"`)
        .join(" ");
      const act = it.act ? ` data-act="${esc(it.act)}"` : "";
      return `<div class="row ${act || it.data ? "click" : ""}" ${attrs}${act}>
        <div class="row-main">
          <div class="row-name">${esc(it.name)}</div>
          ${it.meta ? `<div class="row-meta">${esc(it.meta)}</div>` : ""}
        </div>
        ${it.side ? `<div class="row-side nowrap">${esc(it.side)}</div>` : ""}
      </div>`;
    })
    .join("")}</div>`;
}

export function empty(title: string, body: string, action = ""): string {
  return `<div class="empty"><b>${esc(title)}</b>${esc(body)}${action ? `<div style="margin-top:12px">${action}</div>` : ""}</div>`;
}

export function skeletonLines(count = 3): string {
  return Array.from({ length: count })
    .map(
      (_, i) =>
        `<div class="skel" style="margin:8px 0;width:${[70, 92, 56, 80][i % 4]}%"></div>`,
    )
    .join("");
}

export function errorBox(message: string, retryAct = "refresh"): string {
  return `<div class="empty"><b>加载失败</b>${esc(message)}
    <div style="margin-top:12px">${button("重试", { act: retryAct, size: "sm" })}</div></div>`;
}

export function bars(hourly: number[]): string {
  const peak = Math.max(1, ...hourly);
  return `<div class="bars">${hourly
    .map(
      (n, h) =>
        `<div class="bar" title="${h}:00 · ${n} 轮"><span style="height:${Math.round(
          (n / peak) * 100,
        )}%"></span><em>${h}</em></div>`,
    )
    .join("")}</div>`;
}

export function codebox(id: string, text: string): string {
  return `<pre class="codebox" id="${esc(id)}">${esc(text)}</pre>`;
}

export function field(
  labelOrOpts: string | { id: string; label: string; hint?: string; value?: string; type?: string },
  control?: string,
  hint = "",
): string {
  if (typeof labelOrOpts === "string") {
    return `<label class="field"><span>${esc(labelOrOpts)}</span>${control ?? ""}${
      hint ? `<small>${esc(hint)}</small>` : ""
    }</label>`;
  }
  const o = labelOrOpts;
  return `<label class="field"><span>${esc(o.label)}</span>
    <input id="${esc(o.id)}" type="${esc(o.type ?? "text")}" value="${esc(o.value ?? "")}" />
    ${o.hint ? `<small>${esc(o.hint)}</small>` : ""}</label>`;
}

export function emptyState(title: string, body: string, action = ""): string {
  return empty(title, body, action);
}

export function skeleton(n = 3): string {
  return skeletonLines(n);
}
