// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../../core/api";
import { copy } from "../../core/format";
import { esc } from "../../core/html";
import { button, codebox, errorBox, stats } from "../../ui/blocks";
import { toast } from "../../ui/feedback";

interface LogFilter {
  unit: string;
  level: string;
  q: string;
}

const filter: LogFilter = { unit: "newhuman-web", level: "", q: "" };
let lastLines: string[] = [];

export function logActions(): string {
  return `${button("复制", { act: "copy", variant: "ghost" })}${button("筛选", { act: "search" })}`;
}

export async function renderLogs(): Promise<string> {
  const metrics = await api
    .health()
    .then((h) => h.process)
    .catch(() => null);

  const crashes = await api.crashes().catch(() => ({} as Record<string, { crashes: number }>));
  const crashTotal = Object.values(crashes).reduce((a, b) => a + (b.crashes ?? 0), 0);

  return `
    ${stats([
      { k: "本次运行", v: metrics ? `${Math.floor(metrics.uptime_seconds)}s` : "—" },
      { k: "内存", v: metrics?.memory_mb ? `${metrics.memory_mb} MB` : "—" },
      { k: "磁盘占用", v: metrics?.disk_used_pct != null ? `${metrics.disk_used_pct}%` : "—" },
      { k: "崩溃累计", v: String(crashTotal) },
    ])}

    <div class="card" style="margin-top:16px">
      <div class="card-head">
        <div class="card-title">系统日志</div>
        <div class="card-note">来自 systemd journal</div>
      </div>

      <div class="props" style="margin-bottom:12px">
        <div class="prop">
          <div class="prop-info"><div class="prop-name">服务单元</div></div>
          <div class="prop-control">
            <select class="select" data-filter="unit">
              <option value="newhuman-web" ${filter.unit === "newhuman-web" ? "selected" : ""}>newhuman-web</option>
              <option value="newhuman-qq" ${filter.unit === "newhuman-qq" ? "selected" : ""}>newhuman-qq</option>
            </select>
          </div>
        </div>
        <div class="prop">
          <div class="prop-info"><div class="prop-name">级别</div></div>
          <div class="prop-control">
            <select class="select" data-filter="level">
              <option value="" ${filter.level === "" ? "selected" : ""}>全部</option>
              <option value="warn" ${filter.level === "warn" ? "selected" : ""}>警告以上</option>
              <option value="error" ${filter.level === "error" ? "selected" : ""}>仅错误</option>
            </select>
          </div>
        </div>
        <div class="prop">
          <div class="prop-info">
            <div class="prop-name">关键词</div>
            <div class="prop-hint">回车应用</div>
          </div>
          <div class="prop-control">
            <input class="input mono" data-filter="q" value="${esc(filter.q)}" placeholder="包含的文本">
          </div>
        </div>
      </div>

      <div id="log-body">${codebox("log-box", "加载中…")}</div>
    </div>`;
}

/** Fetch and fill the log block after the shell has painted. */
export async function fillLogs(): Promise<void> {
  const box = document.getElementById("log-box");
  if (!box) return;
  try {
    const out = await api.logs(filter.unit, 300, filter.level, filter.q);
    lastLines = out.lines;
    box.textContent = out.lines.length ? out.lines.join("\n") : "（没有匹配的日志）";
    box.scrollTop = box.scrollHeight;
  } catch (err) {
    box.textContent = `读取失败：${(err as Error).message}`;
  }
}

export function bindLogs(): void {
  document.addEventListener("change", (ev) => {
    const el = ev.target as HTMLElement;
    const key = el.dataset?.filter as keyof LogFilter | undefined;
    if (!key) return;
    filter[key] = (el as HTMLInputElement | HTMLSelectElement).value;
    void fillLogs();
  });
  document.addEventListener("keydown", (ev) => {
    const el = ev.target as HTMLElement;
    if (el.dataset?.filter !== "q") return;
    if ((ev as KeyboardEvent).key === "Enter") {
      filter.q = (el as HTMLInputElement).value;
      void fillLogs();
    }
  });
}

export async function copyLogs(): Promise<void> {
  const ok = await copy(lastLines.join("\n"));
  toast(ok ? "已复制" : "复制失败，浏览器未授权", !ok);
}

export { errorBox };
