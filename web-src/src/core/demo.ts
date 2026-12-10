// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman

// Read-only demo mode: /demo renders random, plausible data without touching
// the real API. The store is built once per page load so pages stay coherent.

const NOW = Math.floor(Date.now() / 1000);
const rnd = (min: number, max: number) => Math.floor(min + Math.random() * (max - min + 1));
const pick = <T,>(xs: T[]): T => xs[Math.floor(Math.random() * xs.length)]!;
const isoDay = (offset: number) => new Date((NOW - offset * 86400) * 1000).toISOString().slice(0, 10);

const BOTS = [
  { id: "aurora", name: "Aurora", protocol: "qq_official", app_id: "1905424410", active_message: true, enabled: true },
  { id: "sentinel", name: "Sentinel", protocol: "onebot_v11", app_id: "10001", active_message: false, enabled: true },
];
const GROUPS = [
  { bot_id: "aurora", group_id: "739104221", session_id: "739104221", kind: "group", note: "深夜频道", protocol: "qq_official" },
  { bot_id: "aurora", group_id: "dm_884210", session_id: "dm_884210", kind: "private", note: "老白", protocol: "qq_official" },
  { bot_id: "sentinel", group_id: "552019337", session_id: "552019337", kind: "group", note: "运维值班", protocol: "onebot_v11" },
];

function messages(gid: string) {
  const texts = ["今晚还上线吗", "刚重启完，日志干净了", "这个延迟有点怪", "先别发，我再看一眼", "收到", "明早再说", "你是不是又熬夜了", "环境变量改完没"];
  const out = ["在。刚看完日志。", "延迟是上游抖动，不是我们这边。", "收到，我先记着。", "别急，等两分钟。", "这版先不动。", "嗯，明天处理。"];
  const records = [];
  for (let i = 0; i < 26; i++) {
    const inbound = i % 3 !== 2;
    const ts = NOW - (26 - i) * rnd(900, 2400);
    records.push(inbound ? {
      id: `msg_demo_${i}`, ts, turn_id: `turn_demo_${i}`, dir: "in",
      sender_id: `u_${rnd(1000, 9999)}`, sender_name: pick(["老白", "K", "Mori", "阿岚"]),
      raw_text: pick(texts), kind: "chat", rate_limited: false,
    } : {
      id: `msg_demo_${i}`, ts, turn_id: `turn_demo_${i}`, dir: "out",
      status: Math.random() > 0.9 ? "refused" : "sent", kind: "chat",
      trigger_ids: [], raw_text: pick(out), post_text: pick(out), reason: "",
    });
  }
  return { group: { group_id: gid }, records };
}

function overview() {
  const totalIn = rnd(48000, 96000), totalOut = rnd(18000, 42000);
  const todayIn = rnd(1200, 7200), todayOut = rnd(600, 2800);
  const series = Array.from({ length: 7 }, (_, i) => {
    const inTok = i === 4 ? rnd(9000, 16000) : rnd(1200, 9000);
    return { date: isoDay(6 - i), in_count: rnd(2, 16), out_count: rnd(1, 10), input_tokens: inTok, output_tokens: rnd(500, Math.max(800, Math.floor(inTok * 0.45))) };
  });
  const hours = Array.from({ length: 24 }, (_, h) => (h >= 20 || h <= 2 ? rnd(1, 9) : rnd(0, 3)));
  const outcomes = { pass: rnd(24, 60), replace: rnd(3, 14), refuse: rnd(0, 4) };
  const models = { main: "auto", post: "auto", edit: "auto", embed: "bge-m3", vision: "auto-vision" };
  return {
    stats: {
      schema: 2, day: isoDay(0), in_count: rnd(30, 120), out_count: rnd(20, 90),
      usage: { input_tokens: totalIn, output_tokens: totalOut },
      today: { in_count: rnd(3, 18), out_count: rnd(2, 12), usage: { input_tokens: todayIn, output_tokens: todayOut } },
      groups: {},
    },
    dashboard: {
      series, hourly: hours, outcomes,
      latency: { avg: rnd(900, 3400), p95: rnd(4800, 11000) },
      by_model: { "auto · deepseek-v4": rnd(12, 40), "auto · qwen3": rnd(5, 20), "bge-m3": rnd(8, 30) },
      blocked: rnd(0, 4), security_events: rnd(3, 16), providers: 3, models,
      health: { api_key: true, edit_password: true, bots: true, model: true },
      process: { memory_mb: rnd(72, 186), cpu_seconds: rnd(80, 720), disk_used_pct: rnd(38, 68), load: [rnd(0, 30) / 100, rnd(0, 25) / 100, rnd(0, 20) / 100] },
    },
    groups: GROUPS.map((g) => ({ ...g, in_count: rnd(10, 50), out_count: rnd(8, 40) })),
    runtime: { uptime_seconds: rnd(3600, 86400 * 3), age_seconds: rnd(86400 * 10, 86400 * 60), first_run_at: NOW - 86400 * 40, starts: rnd(20, 90) },
    memos: rnd(0, 4), bots: BOTS.length,
  };
}

const OVERVIEW = overview();
const SETTINGS_FIELDS = [
  ["openai_base_url", "http://demo.local:2999/v1", "models", "接口地址"],
  ["main_model", "auto", "models", "主对话模型"],
  ["post_model", "auto", "models", "后处理模型"],
  ["edit_model", "auto", "models", "改人格模型"],
  ["debounce_seconds", "1.5", "chat", "消息合并等待"],
  ["memory_mode", "auto", "memory", "记忆模式"],
].map(([key, value, group, label]) => ({
  key, value, group, label, label_key: `settings.field.${key}.label`,
  help: "", help_key: null, unit: key === "debounce_seconds" ? "秒" : null,
  unit_key: key === "debounce_seconds" ? "unit.seconds" : null,
  source: "override", restart: false, type: "str", enum: null,
}));

const PROMPTS: Record<string, string> = {
  main: "Simulate one member of a Chinese group chat.\n\nOutput exactly one line.",
  post: "Review the candidate reply. Return PASS, REPLACE or REFUSE.",
  edit: "Rewrite the persona notes from the operator's latest instruction.",
};

export function isDemo(): boolean {
  return location.pathname.replace(/\/+$/, "") === "/demo" || location.hash === "#/demo" || new URLSearchParams(location.search).has("demo");
}

export function demoResponse(path: string): any {
  const p = path.split("?")[0] ?? path;
  if (p === "/api/overview") return OVERVIEW;
  if (p === "/api/groups") return { groups: OVERVIEW.groups };
  if (p === "/api/bots") return { bots: BOTS };
  if (p === "/api/providers") return { providers: [
    { id: "default", name: "Main endpoint (env)", name_key: "providers.builtin_name", base_url: "http://demo.local:2999/v1", has_api_key: true, builtin: true },
    { id: "deepseek", name: "DeepSeek", base_url: "https://api.deepseek.com/v1", has_api_key: true },
    { id: "silicon", name: "SiliconFlow", base_url: "https://api.siliconflow.cn/v1", has_api_key: true },
  ]};
  if (p.startsWith("/api/groups/")) {
    const parts = p.split("/");
    const gid = decodeURIComponent(parts[3] || "");
    if (p.endsWith("/messages")) return messages(gid);
    if (p.endsWith("/chat")) return { ok: true };
  }
  if (p.startsWith("/api/dialogue/")) return { entries: [
    { role: "operator", text: "保持傲娇，但别每句话都反问。", ts: NOW - 3600 },
    { role: "assistant", text: "知道了。少反问，不代表我会顺着你。", ts: NOW - 3500 },
  ]};
  if (p.startsWith("/api/security/")) return { filtered: [{ sender_id: "u_7742", level: "24h", until: NOW + 3600 }], events: [
    { kind: "rate_limit", sender_id: "u_7742", action: "blocked", note: "short window" },
  ]};
  if (p.startsWith("/api/analytics/")) return { turns: 48, outcome: { pass: 37, replace: 8, refuse: 3 }, pass_rate: 0.77, refuse_rate: 0.06, latency_ms: { avg: 1800, p95: 6200 }, by_model: { auto: 48 }, hourly: Array(24).fill(2) };
  if (p === "/api/memos") return { memos: [] };
  if (p.startsWith("/api/memos")) return { ok: true };
  if (p === "/api/settings") return { fields: SETTINGS_FIELDS, overrides: {}, has_password: true, has_api_key: true };
  if (p.startsWith("/api/prompts")) return { text: PROMPTS[p.split("/").pop() || "main"] || PROMPTS.main };
  if (p.startsWith("/api/models")) return { providers: [{ provider: "default", models: [
    { id: "auto", capabilities: { chat: true, vision: false, embedding: false, reasoning: true } },
    { id: "bge-m3", capabilities: { chat: false, vision: false, embedding: true, reasoning: false } },
  ]}], models: [] };
  if (p === "/api/health") return { checks: { model_configured: true, edit_password: true, bots: true, api_key: true }, process: OVERVIEW.dashboard.process };
  if (p === "/api/diagnostics") return { checks: { api_key: true, edit_password: true, providers: 3, bots: 2, embedding: true, embedding_dim: 1024 }, models: OVERVIEW.dashboard.models };
  if (p === "/api/ops") return { display: "NewHuman DEMO", license: "AGPL-3.0-or-later", units: ["demo"] };
  if (p === "/api/logs") return { lines: ["demo: synthetic log line", "demo: no real data touched"] };
  if (p === "/api/crashes") return { demo: { crashes: 0, starts: 12 } };
  if (p === "/api/qq/capabilities") return { protocol: "qq_official", group_at_messages: true, all_group_messages: false, note: "Demo capability report.", sdk_events: ["GROUP_AT_MESSAGE_CREATE"] };
  if (p === "/api/settings/audit") return { events: [] };
  if (p === "/api/config/export") return { demo: true };
  if (p.includes("/test") || p.includes("/probe")) return { ok: true, model_count: 21, expires_in: 5400, model: "auto", reply: "ok" };
  return { ok: true };
}

export function demoReply(mode: "chat" | "edit"): string {
  if (mode === "edit") return "已记录：保持语气，但减少反问。";
  return pick(["在。刚看完日志。", "延迟是上游抖动，不是我们这边。", "收到，我先记着。", "别急，等两分钟。"]);
}

