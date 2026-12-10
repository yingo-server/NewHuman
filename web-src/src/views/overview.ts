// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

import { t } from "../i18n";
import { card, clock, esc, kv, num, sec } from "../core/dom";

function linePath(points: Array<[number, number]>): string {
  return points.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
}

function chart(data: any[]): string {
  const w = 680, h = 190, pad = 12;
  const max = Math.max(1, ...data.flatMap((d) => [Number(d.input_tokens || 0), Number(d.output_tokens || 0)]));
  const xAt = (i: number) => pad + i * (w - pad * 2) / Math.max(1, data.length - 1);
  const yAt = (v: number) => h - pad - (Number(v || 0) / max) * (h - pad * 2);
  const input = data.map((d, i) => [xAt(i), yAt(d.input_tokens)] as [number, number]);
  const output = data.map((d, i) => [xAt(i), yAt(d.output_tokens)] as [number, number]);
  const area = `M${xAt(0)},${h - pad} ` + input.map(([x, y]) => `L${x},${y}`).join(" ") + ` L${xAt(data.length - 1)},${h - pad} Z`;
  return `<div class="chart-wrap">
    <svg class="chart" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="${t("dash.activity")}">
      <g class="chart-grid">${[0.25, 0.5, 0.75].map((r) => `<line x1="${pad}" y1="${pad + r * (h - pad * 2)}" x2="${w - pad}" y2="${pad + r * (h - pad * 2)}"/>`).join("")}</g>
      <path class="chart-area" d="${area}"/>
      <path class="chart-line series-in" d="${linePath(input)}"/>
      <path class="chart-line series-out" d="${linePath(output)}"/>
      <circle class="chart-dot series-in" cx="${input[input.length - 1]?.[0] ?? 0}" cy="${input[input.length - 1]?.[1] ?? 0}" r="2.5"/>
      <circle class="chart-dot series-out" cx="${output[output.length - 1]?.[0] ?? 0}" cy="${output[output.length - 1]?.[1] ?? 0}" r="2.5"/>
    </svg>
    <div class="chart-labels">${data.map((d) => `<span>${esc(String(d.date || "").slice(5))}</span>`).join("")}</div>
    <div class="legend"><span class="lg series-in">${t("dash.input")}</span><span class="lg series-out">${t("dash.output")}</span></div>
  </div>`;
}

function hourly(hours: number[]): string {
  const max = Math.max(1, ...hours);
  return `<div class="hourly">${hours.map((v, i) =>
    `<div class="hour" title="${i}:00 · ${num(v)}"><i style="height:${Math.max(2, (Number(v) / max) * 100)}%"></i><span>${i % 6 === 0 ? i : ""}</span></div>`).join("")}</div>`;
}

function outcomeDonut(o: any): string {
  const pass = Number(o.pass || 0), replace = Number(o.replace || 0), refuse = Number(o.refuse || 0);
  const total = pass + replace + refuse;
  const p = total ? (pass / total) * 100 : 0;
  const r = total ? (replace / total) * 100 : 0;
  return `<div class="outcome">
    <div class="donut" style="--pass:${p}%;--replace:${r}%">
      <div class="donut-hole"><b>${num(total)}</b><span>${t("dash.decisions")}</span></div>
    </div>
    <div class="outcome-rows">
      <div><span class="dot ok"></span>${t("chats.pass")}<b>${num(pass)}</b></div>
      <div><span class="dot warn"></span>${t("chats.replace")}<b>${num(replace)}</b></div>
      <div><span class="dot bad"></span>${t("chats.refuse")}<b>${num(refuse)}</b></div>
      <div class="rate"><span>${t("chats.pass_rate")}</span><b>${total ? (p.toFixed(1) + "%") : "—"}</b></div>
    </div>
  </div>`;
}

function bars(rows: Array<[string, number]>): string {
  const max = Math.max(1, ...rows.map(([, v]) => Number(v || 0)));
  return rows.map(([k, v]) =>
    `<div class="bar-row"><span class="bar-name mono" data-raw>${esc(k)}</span><i style="width:${(Number(v) / max) * 100}%"></i><b>${num(v)}</b></div>`).join("")
    || `<div class="notice">${t("providers.no_models")}</div>`;
}

export function renderOverview(data: any): string {
  const st = data.stats ?? {};
  const totalUsage = st.usage ?? {};
  const today = st.today ?? { in_count: 0, out_count: 0, usage: {} };
  const todayUsage = today.usage ?? {};
  const rt = data.runtime ?? {};
  const dash = data.dashboard ?? {};
  const series = dash.series ?? [];
  const process = dash.process ?? {};
  const models = dash.models ?? {};
  const health = dash.health ?? {};
  const outcomes = dash.outcomes ?? {};
  const latency = dash.latency ?? {};
  const totalMessages = Number(st.in_count || 0) + Number(st.out_count || 0);
  const todayMessages = Number(today.in_count || 0) + Number(today.out_count || 0);
  const pass = Number(outcomes.pass || 0), replace = Number(outcomes.replace || 0), refuse = Number(outcomes.refuse || 0);
  const decided = pass + replace + refuse;

  const kpi = (key: string, label: string, value: number, note: string, tone = "") =>
    `<div class="kpi ${tone}"><span>${label}</span><b data-count="${value}" data-ov="${key}">0</b><small>${note}</small></div>`;

  return `<section class="dash-hero">
    <div>
      <div class="eyebrow">${t("dash.eyebrow")}</div>
      <h1>${t("dash.title")}</h1>
      <div class="dash-sub">${esc(models.main || "—")} · ${t("run.uptime")} ${sec(rt.uptime_seconds)} · ${t("run.starts")} ${num(rt.starts)}</div>
    </div>
    <div class="online"><i></i>${t("dash.online")}</div>
  </section>

  <div class="dash-kpis">
    ${kpi("today_tokens", t("dash.today_tokens"), Number(todayUsage.input_tokens || 0) + Number(todayUsage.output_tokens || 0), t("dash.tokens_today"), "accent")}
    ${kpi("total_tokens", t("dash.total_tokens"), Number(totalUsage.input_tokens || 0) + Number(totalUsage.output_tokens || 0), t("dash.tokens_total"))}
    ${kpi("today_messages", t("dash.today_messages"), todayMessages, `${t("run.received")} ${num(today.in_count)} · ${t("run.sent")} ${num(today.out_count)}`)}
    ${kpi("total_messages", t("dash.total_messages"), totalMessages, `${t("run.received")} ${num(st.in_count)} · ${t("run.sent")} ${num(st.out_count)}`)}
    ${kpi("sessions", t("dash.sessions"), Number((data.groups ?? []).length), `${t("run.bots")} ${num(data.bots)} · ${t("dash.providers")} ${num(dash.providers)}`)}
    ${kpi("memos", t("dash.memos"), Number(data.memos || 0), `${t("dash.blocked")} ${num(dash.blocked)} · ${t("dash.events")} ${num(dash.security_events)}`, Number(data.memos) ? "warn" : "")}
  </div>

  <div class="dash-grid wide">
    ${card(t("dash.activity"), `${chart(series)}`)}
    ${card(t("dash.outcomes"), `${outcomeDonut(outcomes)}
      ${kv([[t("dash.avg_latency"), `${num(latency.avg)} ms`], [t("dash.p95_latency"), `${num(latency.p95)} ms`], [t("chats.turns"), num(decided)]], "one")}`)}
  </div>

  <div class="dash-grid">
    ${card(t("dash.hourly"), (dash.hourly ?? []).some((v: number) => Number(v) > 0) ? hourly(dash.hourly) : `<div class="notice">${t("dash.no_activity")}</div>`)}
    ${card(t("dash.system"), `${kv([
      [t("run.uptime"), sec(rt.uptime_seconds)],
      [t("run.first_start"), clock(rt.first_run_at)],
      [t("run.starts"), num(rt.starts)],
      [t("dash.memory"), `${process.memory_mb ?? "—"} MB`],
      [t("dash.cpu"), `${process.cpu_seconds ?? "—"} s`],
      [t("dash.disk"), `${process.disk_used_pct ?? "—"}%`],
      [t("dash.load"), Array.isArray(process.load) ? process.load.join(" / ") : "—"],
    ], "one")}`)}
  </div>

  <div class="dash-grid">
    ${card(t("dash.models"), `${kv([
      [t("settings.prompt_main"), esc(models.main || "—")],
      [t("settings.prompt_post"), esc(models.post || "—")],
      [t("settings.prompt_edit"), esc(models.edit || "—")],
      [t("run.memory"), esc(models.embed || "—")],
      [t("dash.vision"), esc(models.vision || "—")],
    ], "one")}<div class="subhead">${t("dash.model_usage")}</div>${bars(Object.entries(dash.by_model ?? {}) as Array<[string, number]>)}`)}
    ${card(t("dash.health"), `${Object.entries(health).map(([k, v]) =>
      `<div class="kv-row"><span class="${v ? "ok" : "bad"}">${v ? "✓" : "✗"}</span><span>${esc(k)}</span></div>`).join("")}
      <div class="subhead">${t("dash.traffic")}</div>
      <div class="traffic">
        <div class="traffic-row head"><span>${t("run.metric")}</span><span>${t("run.today")}</span><span>${t("run.total")}</span></div>
        <div class="traffic-row"><span>${t("run.input")}</span><b data-ov="today_input">${num(todayUsage.input_tokens)}</b><b data-ov="total_input">${num(totalUsage.input_tokens)}</b></div>
        <div class="traffic-row"><span>${t("run.output")}</span><b data-ov="today_output">${num(todayUsage.output_tokens)}</b><b data-ov="total_output">${num(totalUsage.output_tokens)}</b></div>
        <div class="traffic-row"><span>${t("run.received")}</span><b data-ov="today_in">${num(today.in_count)}</b><b data-ov="total_in">${num(st.in_count)}</b></div>
        <div class="traffic-row"><span>${t("run.sent")}</span><b data-ov="today_out">${num(today.out_count)}</b><b data-ov="total_out">${num(st.out_count)}</b></div>
      </div>`)}
  </div>

  <div class="toolbar">
    <button data-act="refresh">${t("common.refresh")}</button>
    <button data-act="probe">${t("run.probe")}</button>
    <button data-act="health">${t("run.health")}</button>
  </div>
  <div id="run-health">${Object.keys(health).length ? "" : `<div class="notice">${t("run.health_none")}</div>`}</div>
  <pre id="run-probe" hidden></pre>`;
}
