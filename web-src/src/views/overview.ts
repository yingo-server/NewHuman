// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t } from "../i18n";
import { card, clock, esc, kv, num, sec } from "../core/dom";

export function renderOverview(data: any): string {
  const st = data.stats ?? {};
  const us = st.usage ?? {};
  const rt = data.runtime ?? {};
  const healthy = st.health ?? {};

  const healthRows = Object.keys(healthy).length
    ? Object.entries(healthy).map(([k, v]) =>
        `<div class="kv-row"><span class="${v ? "ok" : "bad"}">${v ? "✓" : "✗"}</span>${esc(k)}</div>`).join("")
    : `<div class="notice">${t("run.health_none")}</div>`;

  return card(t("run.title"), `
    <div class="stats">
      <div class="stat">${t("run.input_tokens")}<b data-ov="input_tokens">${num(us.input_tokens)}</b></div>
      <div class="stat">${t("run.output_tokens")}<b data-ov="output_tokens">${num(us.output_tokens)}</b></div>
      <div class="stat">${t("run.in_count")}<b data-ov="in_count">${num(st.in_count)}</b></div>
      <div class="stat">${t("run.out_count")}<b data-ov="out_count">${num(st.out_count)}</b></div>
    </div>
    ${kv([
      [t("run.uptime"), `<span data-rt="uptime">${sec(rt.uptime_seconds)}</span>`],
      [t("run.first_start"), clock(rt.first_run_at)],
      [t("run.since_first"), `<span data-rt="age">${sec(rt.age_seconds)}</span>`],
      [t("run.starts"), `<span data-ov="starts">${num(rt.starts)}</span>`],
      [t("run.groups"), `<span data-ov="groups">${num((data.groups ?? []).length)}</span>`],
      [t("run.bots"), `<span data-ov="bots">${num(data.bots)}</span>`],
      [t("run.memos"), `<span data-ov="memos">${num(data.memos)}</span>`],
    ])}
    <div class="toolbar">
      <button data-act="refresh">${t("common.refresh")}</button>
      <button data-act="probe">${t("run.probe")}</button>
      <button data-act="health">${t("run.health")}</button>
    </div>
    <div id="run-health">${healthRows}</div>
    <pre id="run-probe" hidden></pre>
  `);
}
