// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

import { api, cache } from "../api";
import { $, busy, esc, toast } from "../dom";
import type { AppState, Meta } from "../state";

const THINKING = ["off", "none", "minimal", "low", "medium", "high"];

export function settingsMeta(): Meta {
  return { title: "设置", subtitle: "模型、提示词和运行参数" };
}

export function settingsActions(): string {
  return `<button class="btn" data-act="docs">说明文档</button>`;
}

export async function renderSettings(state: AppState, force = false): Promise<void> {
  const info = $("st-info");
  const sel = $<HTMLSelectElement>("st-prompt");

  try {
    const s = await api.settings(force);
    renderFields(s);
    info.innerHTML = `
      <div class="row"><div class="row-main"><div class="row-name">端点</div></div>
        <div class="row-side mono">${esc(s.base_url)}</div></div>
      <div class="row"><div class="row-main"><div class="row-name">编辑口令</div>
        <div class="row-meta">只能通过环境变量 NEWHUMAN_EDIT_PASSWORD 设置</div></div>
        <div class="row-side">${s.has_password ? `<span class="tag ok">已设置</span>` : `<span class="tag bad">未设置</span>`}</div></div>`;
  } catch (err) {
    info.innerHTML = `<div class="empty"><b>读取失败</b>${esc((err as Error).message)}</div>`;
  }

  const opt = `<option value="main">主对话</option><option value="post">后处理</option><option value="edit">编辑</option>`;
  if (!sel.innerHTML.trim()) sel.innerHTML = opt;
  sel.value = state.prompt;
  await loadPrompt(state, force);
}

function renderFields(s: {
  main_model: string;
  post_model: string;
  edit_model: string;
  model_fallbacks?: string;
  thinking: { main: string; post: string; edit: string };
  max_tokens: { main: number; post: number; edit: number };
  debounce: number;
  rate: { user_window: number; user_limit: number; user_minute: number; group_minute: number };
}): void {
  const host = $("st-fields");
  const select = (id: string, value: string) =>
    `<select class="select" id="${id}">${THINKING.map(
      (t) => `<option value="${t}" ${t === value ? "selected" : ""}>${t}</option>`,
    ).join("")}</select>`;

  host.innerHTML = `
    <div class="fieldset">
      <div class="fieldset-title">模型</div>
      <div class="grid g2">
        <label class="field"><span>主对话模型</span><input class="input mono" id="f-main_model" value="${esc(s.main_model)}"></label>
        <label class="field"><span>后处理模型</span><input class="input mono" id="f-post_model" value="${esc(s.post_model)}"></label>
        <label class="field"><span>编辑模型</span><input class="input mono" id="f-edit_model" value="${esc(s.edit_model)}"></label>
        <label class="field"><span>回退链（逗号分隔）</span><input class="input mono" id="f-model_fallbacks" value="${esc(s.model_fallbacks ?? "")}"></label>
      </div>
    </div>
    <div class="fieldset">
      <div class="fieldset-title">思考强度</div>
      <div class="grid g3">
        <label class="field"><span>主对话</span>${select("f-thinking_main", s.thinking.main)}</label>
        <label class="field"><span>后处理</span>${select("f-thinking_post", s.thinking.post)}</label>
        <label class="field"><span>编辑</span>${select("f-thinking_edit", s.thinking.edit)}</label>
      </div>
      <div class="hint">off 关闭思考并剥离推理内容；其余档位按模型支持程度生效。</div>
    </div>
    <div class="fieldset">
      <div class="fieldset-title">输出上限</div>
      <div class="grid g3">
        <label class="field"><span>主对话</span><input class="input mono" type="number" id="f-max_tokens_main" value="${s.max_tokens.main}"></label>
        <label class="field"><span>后处理</span><input class="input mono" type="number" id="f-max_tokens_post" value="${s.max_tokens.post}"></label>
        <label class="field"><span>编辑</span><input class="input mono" type="number" id="f-max_tokens_edit" value="${s.max_tokens.edit}"></label>
      </div>
      <div class="hint">太小会让思考占满额度，导致输出被截断。</div>
    </div>
    <div class="fieldset">
      <div class="fieldset-title">运行</div>
      <div class="grid g2">
        <label class="field"><span>防抖（秒）</span><input class="input mono" type="number" step="0.5" id="f-debounce_seconds" value="${s.debounce}"></label>
        <label class="field"><span>单用户每窗口上限</span><input class="input mono" type="number" id="f-rate_user_limit" value="${s.rate.user_limit}"></label>
        <label class="field"><span>单用户每分钟上限</span><input class="input mono" type="number" id="f-rate_user_minute" value="${s.rate.user_minute}"></label>
        <label class="field"><span>整群每分钟上限</span><input class="input mono" type="number" id="f-rate_group_minute" value="${s.rate.group_minute}"></label>
      </div>
      <div class="hint">限流只抑制触发，消息仍然记录并进入上下文。</div>
    </div>
    <div class="row" style="justify-content:flex-end;gap:8px">
      <button class="btn ghost" id="st-revert">放弃修改</button>
      <button class="btn primary" id="st-save">保存</button>
    </div>`;
}

function collectFields(): Record<string, string | number> {
  const out: Record<string, string | number> = {};
  document.querySelectorAll<HTMLElement>("[id^='f-']").forEach((el) => {
    const key = el.id.slice(2);
    const value = (el as HTMLInputElement).value;
    out[key] = el.getAttribute("type") === "number" ? Number(value) : value;
  });
  return out;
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

export function bindSettings(state: AppState): void {
  const root = $("views");

  root.addEventListener("change", (ev) => {
    const el = ev.target as HTMLElement;
    if (el.id !== "st-prompt") return;
    state.prompt = (el as HTMLSelectElement).value;
    void loadPrompt(state, true);
  });

  root.addEventListener("click", async (ev) => {
    const target = ev.target as HTMLElement;

    if (target.closest<HTMLElement>("#st-save")) {
      const btn = target.closest<HTMLElement>("#st-save")!;
      busy(btn, true, "保存中");
      try {
        await api.saveSettings(collectFields());
        toast("已保存并生效");
        cache.drop("settings");
        cache.drop("overview");
        await renderSettings(state, true);
      } catch (err) {
        toast(`保存失败：${(err as Error).message}`, true);
      } finally {
        busy(btn, false);
      }
      return;
    }

    if (target.closest<HTMLElement>("#st-revert")) {
      await renderSettings(state, true);
      toast("已恢复为当前保存值");
      return;
    }

    if (target.closest<HTMLElement>("#st-save-prompt")) {
      const area = $<HTMLTextAreaElement>("st-prompt");
      const text = area.value.trim();
      if (!text) {
        toast("提示词不能为空", true);
        return;
      }
      const btn = target.closest<HTMLElement>("#st-save-prompt")!;
      busy(btn, true, "保存中");
      try {
        await api.savePrompt(state.prompt, text);
        toast("已保存，下一次生成即生效");
        cache.drop(`prompt:${state.prompt}`);
        await loadPrompt(state, true);
      } catch (err) {
        toast(`保存失败：${(err as Error).message}`, true);
      } finally {
        busy(btn, false);
      }
      return;
    }

    if (target.closest<HTMLElement>("#st-reset")) {
      const btn = target.closest<HTMLElement>("#st-reset")!;
      busy(btn, true, "恢复中");
      try {
        await api.resetPrompt(state.prompt);
        toast("已恢复默认提示词");
        cache.drop(`prompt:${state.prompt}`);
        await loadPrompt(state, true);
      } catch (err) {
        toast(`恢复失败：${(err as Error).message}`, true);
      } finally {
        busy(btn, false);
      }
    }
  });
}
