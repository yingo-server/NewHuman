// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../../core/api";
import { dateTime, duration, num, uptimeText } from "../../core/format";
import { esc } from "../../core/html";
import type { HealthInfo, OverviewData, Runtime } from "../../core/types";
import { button, codebox, errorBox, skeletonLines, stats, tag } from "../../ui/blocks";

let ticker: number | null = null;

/** Live uptime counter: server sends a base, the browser advances it. */
function startTicker(base: number): void {
  stopTicker();
  const started = Date.now();
  ticker = window.setInterval(() => {
    const node = document.querySelector<HTMLElement>("[data-uptime]");
    if (!node) return stopTicker();
    const elapsed = Math.floor((Date.now() - started) / 1000);
    node.textContent = uptimeText(base + elapsed);
  }, 1000);
}

export function stopTicker(): void {
  if (ticker !== null) {
    window.clearInterval(ticker);
    ticker = null;
  }
}

function runtimeRows(rt: Runtime, health: HealthInfo | null): string {
  const p = health?.process;
  const crashes = health ? "" : "";
  void crashes;
  return `<div class="props">
    <div class="prop">
      <div class="prop-info">
        <div class="prop-name">本次运行</div>
        <div class="prop-hint">进程自上次启动至今，每秒刷新</div>
      </div>
      <div class="prop-control">
        <span class="mono num" data-uptime style="font-size:15px;font-weight:650">
          ${uptimeText(rt.uptime_seconds)}
        </span>
      </div>
    </div>
    <div class="prop">
      <div class="prop-info">
        <div class="prop-name">首次运行</div>
        <div class="prop-hint">${esc(dateTime(rt.first_run_at))}</div>
      </div>
      <div class="prop-control">
        <span class="mono num">${esc(duration(rt.age_seconds))}</span>
      </div>
    </div>
    <div class="prop">
      <div class="prop-info">
        <div class="prop-name">启动次数</div>
        <div class="prop-hint">含崩溃重启</div>
      </div>
      <div class="prop-control"><span class="mono num">${num(rt.starts)}</span></div>
    </div>
    ${
      p
        ? `<div class="prop">
            <div class="prop-info">
              <div class="prop-name">内存 / 线程</div>
              <div class="prop-hint">当前进程占用</div>
            </div>
            <div class="prop-control">
              <span class="mono num">${p.memory_mb ? `${p.memory_mb} MB` : "—"} · ${p.threads ?? "—"}</span>
            </div>
          </div>
          <div class="prop">
            <div class="prop-info">
              <div class="prop-name">磁盘</div>
              <div class="prop-hint">${p.disk_total_gb ? `共 ${p.disk_total_gb} GB` : ""}</div>
            </div>
            <div class="prop-control"><span class="mono num">${p.disk_used_pct ?? "—"}%</span></div>
          </div>`
        : ""
    }
  </div>`;
}

function checkRow(label: string, ok: boolean, hint: string): string {
  return `<div class="prop">
    <div class="prop-info">
      <div class="prop-name">${esc(label)}</div>
      <div class="prop-hint">${esc(hint)}</div>
    </div>
    <div class="prop-control">${tag(ok ? "正常" : "待配置", ok ? "ok" : "warn")}</div>
  </div>`;
}

export function runActions(): string {
  return `${button("探测模型", { act: "probe" })}${button("刷新", { act: "refresh", variant: "ghost" })}`;
}

export async function renderRun(force = false): Promise<string> {
  stopTicker();
  let data: OverviewData | null = null;
  let health: HealthInfo | null = null;
  let crashes: Record<string, { crashes: number; starts: number }> = {};

  try {
    [data, health] = await Promise.all([api.overview(force), api.health(force)]);
    crashes = await api.crashes();
  } catch (err) {
    return errorBox((err as Error).message);
  }

  const crashTotal = Object.values(crashes).reduce((a, b) => a + b.crashes, 0);
  const checks = health?.checks ?? {};
  const modelOk = Boolean(checks.model_configured);
  const pwOk = Boolean(checks.edit_password);
  const bots = Number(checks.bots ?? 0);

  startTicker(data.runtime.uptime_seconds);

  return `
    ${stats([
      { k: "输入 tokens", v: num(data.stats.usage.input_tokens), m: data.stats.day },
      { k: "输出 tokens", v: num(data.stats.usage.output_tokens), m: data.stats.day },
      { k: "消息返回", v: num(data.stats.out_count), m: `收到 ${num(data.stats.in_count)}` },
      { k: "群聊接入", v: num(data.groups.length), m: `${data.bots} 个机器人` },
    ])}

    <div class="grid g2" style="margin-top:16px">
      <div class="card" style="margin:0">
        <div class="card-head">
          <div class="card-title">运行</div>
          <div class="card-note">累计崩溃 ${crashTotal} 次</div>
        </div>
        ${runtimeRows(data.runtime, health)}
      </div>

      <div class="card" style="margin:0">
        <div class="card-head">
          <div class="card-title">健康检查</div>
          <div class="card-note">${health?.ok ? "全部就绪" : "有待配置项"}</div>
        </div>
        <div class="props">
          ${checkRow("模型凭据", modelOk, "OPENAI_API_KEY 已设置且可用")}
          ${checkRow("机器人", bots > 0, bots > 0 ? `已登记 ${bots} 个` : "在机器人页添加，或配置环境变量")}
          ${checkRow("编辑口令", pwOk, pwOk ? "已设置，可改人格" : "NEWHUMAN_EDIT_PASSWORD 未设置")}
        </div>
        <div style="margin-top:12px">${codebox("probe-out", "")}</div>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <div class="card-title">群聊接入</div>
        <div class="card-note">点进群组看详情</div>
      </div>
      ${
        data.groups.length
          ? `<div class="list">${data.groups
              .map(
                (g) => `<div class="row click" data-open="${esc(g.group_id)}" data-bot="${esc(
                  g.bot_id ?? "default",
                )}">
                  <div class="row-main">
                    <div class="row-name">${esc(g.note || g.group_id)}</div>
                    <div class="row-meta">收 ${num(g.in_count)} / 发 ${num(g.out_count)} · ${esc(g.protocol)}</div>
                  </div>
                  <div class="row-side nowrap">${esc(g.protocol === "qq_official" ? "@ 触发" : "全量")}</div>
                </div>`,
              )
              .join("")}</div>`
          : `<div class="empty"><b>还没有群接入</b>把机器人拉进 QQ 群并 @ 它一次，这里就会自动出现。</div>`
      }
    </div>`;
}

export async function probeModel(target: HTMLElement | null): Promise<void> {
  const out = document.getElementById("probe-out");
  if (out) out.textContent = "正在调用模型…";
  try {
    const res = await api.probe();
    if (out) {
      out.textContent = res.ok
        ? `模型可用\nmodel: ${res.model}\nreply: ${res.reply}`
        : `模型不可用\nmodel: ${res.model}\nreason: ${res.error}`;
    }
  } catch (err) {
    if (out) out.textContent = `探测失败：${(err as Error).message}`;
  }
  void target;
}

export { skeletonLines };
