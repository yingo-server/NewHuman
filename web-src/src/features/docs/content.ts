// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 NewHuman
// Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md

export interface DocSection {
  title: string;
  body: string[];
  code?: string;
}

export interface Term {
  term: string;
  body: string;
  detail?: string;
}

export const ARCH: DocSection[] = [
  {
    title: "NewHuman 是什么",
    body: [
      "一个 QQ 群聊机器人。和常见机器人的区别是：人格不是一段写死的提示词，而是你和它对话聊出来的。",
    ],
  },
  {
    title: "收到一条消息后发生了什么",
    body: [],
    code: [
      "1  主对话    读取人格设定，模拟一句群友会说的话",
      "2  后处理    独立审查：去 AI 味、贴语境、拦注入",
      "3  发布      通过就发；有问题就改写或拒绝",
      "4  记录      真实对话进消息记录，过程进调试日志",
      "5  统计      累计 token、消息数、通过率",
    ].join("\n"),
  },
  {
    title: "两个独立上下文",
    body: [
      "主对话和后处理互不可见。后处理不知道主对话的思路，主对话不知道后处理会怎么改。两者只通过一句候选文本交接。",
    ],
  },
  {
    title: "为什么这样设计",
    body: [
      "传统做法是写一段很长的提示词规定机器人怎么说话，结果是模型在执行规格，每句话都在证明自己遵守了规则，读起来像客服。",
      "NewHuman 把人格放进对话历史：你说「说话短一点、别当客服」，这句话本身就成了人格的一部分。模型是在延续对话，不是在执行清单。",
    ],
  },
  {
    title: "四条硬约束",
    body: [],
    code: [
      "主对话不直接发布      只产出候选文本",
      "后处理不改人格        只决定能不能发、发什么",
      "群消息不能改人格      群里说什么都只是数据",
      "群与机器人完全隔离    记忆、黑名单、统计互不干扰",
    ].join("\n"),
  },
];

export const TERMS: Term[] = [
  {
    term: "主对话",
    body: "机器人的后台。读取人格设定，模拟群友会说的话。产出候选文本，不是最终消息。",
    detail: "对应群组详情里的「人格」页。",
  },
  {
    term: "后处理",
    body: "独立审查环节。看到群聊上下文、人格要求、候选文本，决定通过、改写还是拒绝。",
    detail: "对应规则页里那份可编辑的 post 提示词。",
  },
  {
    term: "候选文本",
    body: "主对话刚生成的那句话。还没发出去，等后处理裁决。",
  },
  {
    term: "发布门",
    body: "后处理的三个出口。",
    detail: "pass 润色后直接发；replace 重写一句再发；refuse 不发，界面上显示为红色。",
  },
  {
    term: "人格注记",
    body: "你在人格页用自然语言写下的所有要求。它们累积在主对话历史里，就是人格来源。",
    detail: "不是配置文件，没有专门字段。你说的话就是人格。",
  },
  {
    term: "EDIT / CHAT",
    body: "群组详情「人格」页的两种模式。",
    detail: "EDIT 改人格：说的话写入主对话历史，影响之后每次生成。\nCHAT 演练：用当前人格模拟群聊看效果，不会发到 QQ。",
  },
  {
    term: "备忘",
    body: "后处理发现某个问题下次还会犯时写一条备忘等你确认。批准后才进入人格。",
    detail: "例如模型总是自称「我」，后处理会建议「不要用第一人称」。",
  },
  {
    term: "被动 / 主动消息",
    body: "QQ 官方协议的两种发消息方式。",
    detail:
      "被动：被 @ 后平台给一个临时凭证，用它回复。不需要额外权限，但凭证有有效期和次数上限（5 分钟内最多 5 条）。\n" +
      "主动：不需要凭证直接发，需要平台授权。开启后长回复才能分段发送。",
  },
  {
    term: "限流",
    body: "某账号短时间发太多消息时，不为它单独开一轮回复。",
    detail: "消息仍然记录、仍然进入上下文，只是不单独触发。",
  },
  {
    term: "防抖",
    body: "几秒内的多条消息合并成一轮处理，避免每条都调用模型。",
  },
  {
    term: "黑名单",
    body: "被判定为注入的账号会自动进入：首次冻结 30 分钟并警告，再犯长期锁定。",
  },
  {
    term: "隔离",
    body: "每个群、每个机器人的数据完全独立。机器人 A 说的话，机器人 B 看不到。",
  },
  {
    term: "分段",
    body: "回复超过 35 字会被拆成多条发送，少于 35 字不拆。",
    detail: "段数受被动消息额度限制；主动消息开启后不受限。",
  },
];

export const NAV_HELP: Term[] = [
  { term: "运行", body: "运行时长、健康检查、token 消耗、系统日志。" },
  { term: "群组", body: "群列表。点进去看对话、改人格、管黑名单、看统计。" },
  { term: "机器人", body: "登记多个 QQ 机器人，开关主动消息，测试凭据。" },
  { term: "规则", body: "三个提示词、运行参数、待批准的备忘。" },
  { term: "说明", body: "就是你正在看的这一页。" },
];

function section(title: string, body: string[], code?: string): string {
  const paras = body.map((line) => `<p>${line}</p>`).join("");
  return `<section class="doc-sec"><h3>${title}</h3>${paras}${
    code ? `<pre class="code">${code}</pre>` : ""
  }</section>`;
}

function termList(items: Term[]): string {
  return `<dl class="terms">${items
    .map(
      (t) =>
        `<dt>${t.term}</dt><dd>${t.body}${t.detail ? `<em>${t.detail}</em>` : ""}</dd>`,
    )
    .join("")}</dl>`;
}

/** Full documentation page, rendered from the structured content above. */
export function renderDocs(): string {
  return `
    <div class="card">
      <div class="card-head">
        <div class="card-title">NewHuman 是什么</div>
        <div class="card-note">先读这一页，再看其他页面</div>
      </div>
      ${ARCH.map((s) => section(s.title, s.body, s.code)).join("")}
    </div>
    <div class="card">
      <div class="card-head">
        <div class="card-title">术语</div>
        <div class="card-note">界面上出现的专有名词</div>
      </div>
      ${termList(TERMS)}
    </div>
    <div class="card">
      <div class="card-head">
        <div class="card-title">界面</div>
        <div class="card-note">每个分区做什么</div>
      </div>
      ${termList(NAV_HELP)}
    </div>`;
}
