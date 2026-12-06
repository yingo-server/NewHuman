// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../api";
import { $, esc, toast } from "../dom";
import type { Meta } from "../state";

export function logsMeta(): Meta {
  return { title: "日志", subtitle: "系统日志与运行指标" };
}

export function logsActions(): string {
  return `<button class="btn" data-act="refresh">刷新</button>`;
}

export async function renderLogs(): Promise<void> {
  const box = $("lg-box");
  const metrics = $("lg-metrics");
  if (!box.dataset.loaded) box.textContent = "加载中…";
  metrics.innerHTML = `<div class="skel" style="grid-column:1/-1"></div>`;

  try {
    const [logs, health, crashes] = await Promise.all([
      api.logs(currentUnit(), 300, currentLevel(), currentQuery()),
      api.health(),
      api.crashes(),
    ]);
    box.textContent = logs.lines.length ? logs.lines.join("\n") : "（没有匹配的日志）";
    box.scrollTop = box.scrollHeight;
    box.dataset.loaded = "1";

    const p = health.process ?? ({} as NonNullable<typeof health.process>);
    const crashTotal = Object.values(crashes).reduce((a, b) => a + b.crashes, 0);
    metrics.innerHTML = `
      ${stat("运行时长", duration(p.uptime_seconds))}
      ${stat("内存", p.memory_mb ? `${p.memory_mb} MB` : "—")}
      ${stat("线程", p.threads ?? "—")}
      ${stat("CPU 时间", p.cpu_seconds ? `${p.cpu_seconds}s` : "—")}
      ${stat("磁盘占用", p.disk_used_pct != null ? `${p.disk_used_pct}%` : "—")}
      ${stat("负载", (p.load ?? []).join(" / ") || "—")}
      ${stat("崩溃次数", crashTotal)}
      ${stat("模型连通", health.checks.model_configured ? "已配置" : "未配置")}
    `;
  } catch (err) {
    box.textContent = `读取失败：${(err as Error).message}`;
    metrics.innerHTML = "";
  }
}

function stat(k: string, v: unknown): string {
  return `<div class="stat"><div class="stat-k">${esc(k)}</div><div class="stat-v">${esc(String(v))}</div></div>`;
}

function duration(seconds: number | undefined): string {
  const s = Math.max(0, Math.floor(seconds ?? 0));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d) return `${d}d ${h}h ${m}m`;
  if (h) return `${h}h ${m}m ${s % 60}s`;
  if (m) return `${m}m ${s % 60}s`;
  return `${s}s`;
}

function currentUnit(): string {
  const el = document.getElementById("lg-unit") as HTMLSelectElement | null;
  return el?.value || "newhuman-web";
}

function currentLevel(): string {
  const el = document.getElementById("lg-level") as HTMLSelectElement | null;
  return el?.value || "";
}

function currentQuery(): string {
  const el = document.getElementById("lg-q") as HTMLInputElement | null;
  return el?.value.trim() || "";
}

export function bindLogs(): void {
  const root = $("views");
  root.addEventListener("change", (ev) => {
    const el = ev.target as HTMLElement;
    if (el.id === "lg-unit" || el.id === "lg-level") void renderLogs();
  });
  root.addEventListener("click", async (ev) => {
    const target = ev.target as HTMLElement;
    if (target.closest("#lg-search")) {
      await renderLogs();
      return;
    }
    if (target.closest("#lg-copy")) {
      try {
        await navigator.clipboard.writeText($("lg-box").textContent ?? "");
        toast("已复制到剪贴板");
      } catch {
        toast("复制失败，浏览器未授权", true);
      }
      return;
    }
    if (target.closest("#lg-probe")) {
      const btn = target.closest<HTMLElement>("#lg-probe")!;
      btn.textContent = "探测中…";
      try {
        const out = await api.probe();
        toast(out.ok ? `模型可用：${out.model} → ${out.reply}` : `模型不可用：${out.error}`, !out.ok);
      } catch (err) {
        toast(`探测失败：${(err as Error).message}`, true);
      } finally {
        btn.textContent = "探测模型";
      }
    }
  });
}
