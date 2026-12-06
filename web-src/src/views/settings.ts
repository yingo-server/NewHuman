// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api } from "../api";
import { $, busy, esc, toast } from "../dom";
import type { AppState, Meta } from "../state";

export async function renderSettings(state: AppState, force = false): Promise<void> {
  const info = $("st-info");
  info.innerHTML = `<div class="skel"></div>`;

  try {
    const s = await api.settings(force);
    info.innerHTML = `<div class="kv">
      <div>端点 <b>${esc(s.base_url)}</b></div>
      <div>主对话 <b>${esc(s.main_model)}</b> · 思考 ${esc(s.thinking.main)} · 上限 ${s.max_tokens.main}</div>
      <div>后处理 <b>${esc(s.post_model)}</b> · 思考 ${esc(s.thinking.post)} · 上限 ${s.max_tokens.post}</div>
      <div>编辑 <b>${esc(s.edit_model)}</b> · 思考 ${esc(s.thinking.edit)} · 上限 ${s.max_tokens.edit}</div>
      <div>防抖 <b>${s.debounce}s</b> · 限流 ${s.rate.user_limit}/${s.rate.user_window}s，每群 ${s.rate.group_minute}/min</div>
    </div>`;
  } catch (err) {
    info.innerHTML = `<div class="empty">读取失败：${esc((err as Error).message)}</div>`;
  }

  document.querySelectorAll<HTMLElement>("#st-tabs button").forEach((b) => {
    b.classList.toggle("on", b.dataset.name === state.prompt);
  });
  await loadPrompt(state, force);
}

async function loadPrompt(state: AppState, force = false): Promise<void> {
  const area = $<HTMLTextAreaElement>("st-prompt");
  const note = $("st-prompt-note");
  try {
    const data = await api.prompt(state.prompt, force);
    area.value = data.text;
    note.textContent = data.custom ? "当前：自定义版本" : "当前：内置默认版本";
  } catch (err) {
    note.textContent = `读取失败：${(err as Error).message}`;
  }
}

export function settingsActions(): string {
  return `<button class="btn" data-act="docs">说明文档</button>`;
}

export function settingsMeta(): Meta {
  return { title: "设置", subtitle: "运行配置与三个可编辑提示词" };
}

export function bindSettings(state: AppState): void {
  const root = $("views");

  root.addEventListener("click", async (ev) => {
    const target = ev.target as HTMLElement;
    const tab = target.closest<HTMLElement>("#st-tabs button");
    if (tab) {
      state.prompt = tab.dataset.name ?? "main";
      await renderSettings(state);
      return;
    }
    if (target.closest<HTMLElement>("#st-save")) await savePrompt(state);
    if (target.closest<HTMLElement>("#st-reset")) await resetPrompt(state);
  });
}

async function savePrompt(state: AppState): Promise<void> {
  const saveBtn = $<HTMLButtonElement>("st-save");
  const area = $<HTMLTextAreaElement>("st-prompt");
  const text = area.value.trim();
    if (!text) {
      toast("提示词不能为空", true);
      return;
    }
    busy(saveBtn, true, "保存中");
    try {
      await api.savePrompt(state.prompt, text);
      toast("已保存，下一次生成即生效");
      await loadPrompt(state, true);
    } catch (err) {
      toast(`保存失败：${(err as Error).message}`, true);
    } finally {
      busy(saveBtn, false);
    }
}

async function resetPrompt(state: AppState): Promise<void> {
  const resetBtn = $<HTMLButtonElement>("st-reset");
  busy(resetBtn, true, "恢复中");
  try {
    await api.resetPrompt(state.prompt);
    toast("已恢复默认提示词");
    await loadPrompt(state, true);
  } catch (err) {
    toast(`恢复失败：${(err as Error).message}`, true);
  } finally {
    busy(resetBtn, false);
  }
}
