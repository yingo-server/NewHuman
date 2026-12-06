// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../../core/api";
import { esc } from "../../core/html";
import { store } from "../../core/store";
import { button, errorBox, segmented } from "../../ui/blocks";
import { confirm, toast } from "../../ui/feedback";
import type { Memo } from "../../core/types";

const PROMPTS = [
  { id: "main", label: "主对话" },
  { id: "post", label: "后处理" },
  { id: "edit", label: "编辑" },
];

export async function renderRules(force = false): Promise<string> {
  try {
    const [settings, memos] = await Promise.all([
      api.settings(force),
      api.memos(force),
    ]);
    const current = await api.prompt(store.prompt, force);
    return `<div class="stack">
      ${memos.memos.length ? memoCard(memos.memos) : ""}

      <div class="card">
        <div class="card-head">
          <div class="card-title">提示词</div>
          <div class="card-note">改完下一次生成即生效</div>
        </div>
        <div class="mb12">${segmented("prompt-tab", PROMPTS.map((p) => ({ value: p.id, label: p.label })), store.prompt)}</div>
        <textarea id="prompt-text" class="mono" rows="12" spellcheck="false">${esc(current.text)}</textarea>
        <div class="form-actions">
          ${button("保存", { act: "save-prompt", variant: "primary" })}
          ${button("恢复默认", { act: "reset-prompt", variant: "ghost" })}
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div class="card-title">运行参数</div>
          <div class="card-note">写进 overrides.json，立即生效</div>
        </div>
        <form id="settings-form" class="form-grid">
          ${input("模型端点", "s-base", settings.base_url, "OpenAI 兼容地址")}
          ${input("主对话模型", "s-main-model", settings.main_model, "生成候选发言")}
          ${input("后处理模型", "s-post-model", settings.post_model, "审查与润色")}
          ${input("编辑模型", "s-edit-model", settings.edit_model, "人格编辑对话")}
          ${input("主对话 token 上限", "s-max-main", settings.max_tokens.main, "太小会截断", "number")}
          ${input("后处理 token 上限", "s-max-post", settings.max_tokens.post, "一般不用很大", "number")}
          ${input("防抖秒数", "s-debounce", settings.debounce, "连续消息合并等待时间", "number")}
          ${input("单账号 10 秒上限", "s-user-limit", settings.rate.user_limit, "超过仍记录但不触发", "number")}
          ${input("单群每分钟上限", "s-group-limit", settings.rate.group_minute, "整群超过后停止触发", "number")}
          ${input("向量模型", "s-embed-model", settings.embed_model || "", "留空或不可用则只用上下文窗口")}
          ${select("记忆模式", "s-memory-mode", settings.memory_mode || "auto", [
            ["auto", "auto — 有向量模型就语义召回，否则窗口"],
            ["vector", "vector — 只用语义召回，失败即报错"],
            ["window", "window — 只用最近消息窗口"],
            ["off", "off — 关闭额外召回"],
          ], "向量检索关闭时靠上下文注入补足")}
          <div class="form-actions">
            ${button("保存参数", { act: "save-settings", variant: "primary" })}
            ${button("测试向量模型", { act: "probe-memory" })}
          </div>
        </form>
      </div>

      <div class="card">
        <div class="card-head"><div class="card-title">编辑口令</div></div>
        <p class="muted">当前状态：<b>${settings.has_password ? "已设置" : "未设置"}</b></p>
        <pre class="code">NEWHUMAN_EDIT_PASSWORD=你的口令</pre>
        <p class="muted">改后重启 <span class="mono">newhuman-web newhuman-qq</span></p>
      </div>
    </div>`;
  } catch (err) {
    return errorBox((err as Error).message);
  }
}

function select(
  label: string,
  id: string,
  value: string,
  options: Array<[string, string]>,
  hint: string,
): string {
  return `<label class="field">
    <span>${esc(label)}</span>
    <select id="${id}">
      ${options
        .map(
          ([v, text]) =>
            `<option value="${esc(v)}"${v === value ? " selected" : ""}>${esc(text)}</option>`,
        )
        .join("")}
    </select>
    <small>${esc(hint)}</small>
  </label>`;
}

function input(label: string, id: string, value: unknown, hint: string, type = "text"): string {
  return `<label class="field"><span>${esc(label)}</span>
    <input id="${esc(id)}" type="${esc(type)}" value="${esc(value ?? "")}" />
    <small>${esc(hint)}</small></label>`;
}

function memoCard(memos: Memo[]): string {
  return `<div class="card">
    <div class="card-head">
      <div class="card-title">待确认的修正 ${memos.length}</div>
      <div class="card-note">批准后写进人格</div>
    </div>
    <div class="list">
      ${memos
        .map(
          (m) => `<div class="row memo" data-memo="${esc(m.id)}" data-bot="${esc(m.bot_id)}" data-group="${esc(m.group_id)}">
            <div class="row-main">
              <div class="row-name">${esc(m.reason || m.category)}</div>
              <div class="row-meta">${esc(m.group_id.slice(-8))} · ${esc(m.category)}</div>
            </div>
            ${button("批准", { act: "memo-ok", variant: "primary", size: "sm", data: { memo: m.id } })}
            ${button("忽略", { act: "memo-no", variant: "ghost", size: "sm", data: { memo: m.id } })}
          </div>`,
        )
        .join("")}
    </div>
  </div>`;
}

export async function onSaveSettings(root: HTMLElement): Promise<void> {
  const val = (id: string): string =>
    (root.querySelector<HTMLInputElement>(`#${id}`)?.value ?? "").trim();
  try {
    await api.saveSettings({
      main_model: val("s-main-model"),
      post_model: val("s-post-model"),
      edit_model: val("s-edit-model"),
      max_tokens_main: Number(val("s-max-main")),
      max_tokens_post: Number(val("s-max-post")),
      debounce_seconds: Number(val("s-debounce")),
      rate_user_limit: Number(val("s-user-limit")),
      rate_group_minute: Number(val("s-group-limit")),
      embed_model: val("s-embed-model"),
      memory_mode: val("s-memory-mode"),
    });
    toast("已保存并生效");
  } catch (err) {
    toast(`保存失败：${(err as Error).message}`, true);
  }
}

export async function onSavePrompt(root: HTMLElement): Promise<void> {
  const text = root.querySelector<HTMLTextAreaElement>("#prompt-text")?.value ?? "";
  if (!text.trim()) {
    toast("提示词不能为空", true);
    return;
  }
  try {
    await api.savePrompt(store.prompt, text);
    toast("已保存，下一次生成生效");
  } catch (err) {
    toast(`保存失败：${(err as Error).message}`, true);
  }
}

export async function onResetPrompt(): Promise<void> {
  const yes = await confirm({
    title: "恢复默认提示词",
    body: "当前修改会被丢弃。",
    confirmLabel: "恢复",
  });
  if (!yes) return;
  try {
    await api.resetPrompt(store.prompt);
    toast("已恢复默认");
  } catch (err) {
    toast(`失败：${(err as Error).message}`, true);
  }
}
