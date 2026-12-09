// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t } from "../i18n";
import { card, clock, esc, kv, num, sec } from "../core/dom";

export function renderOverview(data: any): string {
  const st = data.stats ?? {};
  const totalUsage = st.usage ?? {};
  const today = st.today ?? { in_count: 0, out_count: 0, usage: {} };
  const todayUsage = today.usage ?? {};
  const rt = data.runtime ?? {};
  const healthy = st.health ?? {};

  const healthRows = Object.keys(healthy).length
    ? Object.entries(healthy).map(([k, v]) =>
        `<div class="kv-row"><span class="${v ? "ok" : "bad"}">${v ? "✓" : "✗"}</span>${esc(k)}</div>`).join("")
    : `<div class="notice">${t("run.health_none")}</div>`;

  return card(t("run.title"), `
    <div class="traffic">
      <div class="traffic-row head"><span>${t("run.metric")}</span><span>${t("run.today")}</span><span>${t("run.total")}</span></div>
      <div class="traffic-row"><span>${t("run.input")}</span><b data-ov="today_input">${num(todayUsage.input_tokens)}</b><b data-ov="total_input">${num(totalUsage.input_tokens)}</b></div>
      <div class="traffic-row"><span>${t("run.output")}</span><b data-ov="today_output">${num(todayUsage.output_tokens)}</b><b data-ov="total_output">${num(totalUsage.output_tokens)}</b></div>
      <div class="traffic-row"><span>${t("run.received")}</span><b data-ov="today_in">${num(today.in_count)}</b><b data-ov="total_in">${num(st.in_count)}</b></div>
      <div class="traffic-row"><span>${t("run.sent")}</span><b data-ov="today_out">${num(today.out_count)}</b><b data-ov="total_out">${num(st.out_count)}</b></div>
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
