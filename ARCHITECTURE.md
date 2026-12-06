# NewHuman 架构

> 版本：arch-v2（2026-12-06）
> 原则：判定交给后处理；正则只做可选提示；文件都是 JSON，方便外部改。

---

## 1. 一次消息的完整生命周期

### 1.1 QQ 群消息

```text
适配器收到群 @ 消息
  → Router 标记 source=qq, mode=chat
  → 落 message.json（dir=in）
  → 落 debug.json（步骤 in）
  → 装配主对话上下文
      群聊原文（message.json 最近 N 条）
      人格工作区（dialogue.json）
      自己最近发布过的话（message.json 里 out 的 post_text）
      纠正与备注（dialogue.json 里的 system 条目）
  → 主对话流式生成 → 原始输出 raw_out
  → 提取 "Me:" 行 → 候选 candidate
  → 后处理（独立上下文）
      群聊上下文 + 编辑上下文 + 最新候选
      → 结构化结果：decision / final_text / category / recurrence / reason
  → 分支
      PASS      → 发布到 QQ
                  message.json 追加 out（raw_text, post_text）
                  debug.json 记录 post 全文与耗时
      REFUSE    → 不发布，message.json 不写
                  debug.json 记全量
                  recurrence=systemic → 反馈写回 dialogue.json + security 事件
                  recurrence=one_off  → 只记 debug
```

### 1.2 Web 编辑轮次（edit）

```text
操作者在编辑页输入
  → Router 标记 source=web, mode=edit, 带密码
  → 追加 dialogue.json（operator）
  → 编辑模型回复（对话式，不列清单）
  → 追加 dialogue.json（assistant）
  → debug.json 记录
  → 不写 message.json，不发布
```

### 1.3 Web 演练轮次（chat）

```text
操作者在编辑页切到 CHAT 输入
  → 与 1.1 相同的主对话 + 后处理链路
  → 唯一差别：publish=False
  → message.json 不写
  → debug.json 记录完整后处理结果
  → 前端用后处理气泡展示
```

---

## 2. 文件系统

```text
NewHuman/
├─ bin/NewHuman                    # 交互式控制台入口
├─ src/newhuman/                   # 代码
├─ web/                            # 前端（原生 JS + 手写 CSS）
├─ data/
│  ├─ index.json                   # 群索引：id、备注、协议、计数、token
│  ├─ config.json                  # 端点/模型/密码（环境变量优先）
│  ├─ prompts/
│  │   ├─ main.txt                 # 主对话模拟提示词
│  │   ├─ post.txt                 # 后处理提示词（含输出契约）
│  │   └─ edit.txt                 # 编辑对话提示词
│  └─ groups/
│      └─ <group_id>/
│          ├─ group.json           # 备注、协议、开关、接入时间
│          ├─ dialogue.json        # 人格工作区：edit 与 chat 轮次
│          ├─ message.json         # QQ 可见事实
│          ├─ debug.json           # 全量过程（含 web 侧、流式、思考）
│          └─ security.json        # 注入/身份事件、过滤、警告历史
└─ tests/
```

### 2.1 message.json（QQ 可见事实）

```json
{
  "version": 1,
  "group_id": "E348...",
  "records": [
    { "id": "m7f3", "ts": 1796533410, "dir": "in",
      "sender_id": "67121...", "sender_name": "小林",
      "raw_text": "今天上班好累" },

    { "id": "o8a1", "ts": 1796533425, "dir": "out",
      "trigger_id": "m7f3",
      "raw_text": "摸鱼去。",              // 主对话原始输出
      "post_text": "又周一了...",          // 后处理最终发布
      "changed": true }
  ]
}
```

只记**真实发生**的事。被 REFUSE 的候选不进这里，只在 debug.json。

### 2.2 debug.json（全量过程）

```json
{
  "version": 1,
  "group_id": "E348...",
  "turns": [
    { "id": "t91", "ts": 1796533410, "source": "qq", "mode": "chat",
      "steps": [
        { "kind": "in", "text": "今天上班好累" },
        { "kind": "context", "main": "…", "post": "…", "chars": {"main": 812, "post": 640} },
        { "kind": "llm", "model": "auto", "usage": {"in": 812, "out": 233},
          "stream": ["…", "…"], "thinking": "…" },
        { "kind": "extract", "candidate": "摸鱼去。" },
        { "kind": "post", "decision": "PASS", "final": "又周一了...",
          "category": "normal", "recurrence": "one_off", "reason": "",
          "usage": {"in": 640, "out": 40} },
        { "kind": "publish", "channel": "qq", "ok": true, "message_id": "o8a1" }
      ] }
  ]
}
```

### 2.3 dialogue.json（人格工作区）

```json
{
  "version": 1,
  "group_id": "E348...",
  "entries": [
    { "id": "d1", "ts": 1796530000, "role": "operator", "text": "说话短一点，别当客服" },
    { "id": "d2", "ts": 1796530008, "role": "assistant", "text": "行，短句，不客套。" },
    { "id": "d3", "ts": 1796533400, "role": "system", "text": "测试反馈：出现核心人格偏离，未采纳。" }
  ]
}
```

### 2.4 security.json

```json
{
  "version": 1,
  "group_id": "E348...",
  "events": [
    { "id": "s1", "ts": 1796533400, "user": "67121...",
      "detected_by": "post", "category": "injection",
      "reason": "候选自称另一个名字", "action": "warned_30m", "source_turn": "t91" }
  ],
  "filtered": [
    { "user": "67121...", "until": 1796535200, "level": "temp" }
  ]
}
```

### 2.5 index.json

```json
{
  "version": 1,
  "groups": [
    { "id": "E348...", "note": "大学同学群", "protocol": "qq_official",
      "connected_at": 1796500000, "messages_out": 42, "messages_in": 310,
      "tokens": { "today": 12480, "total": 986320 } }
  ],
  "totals": { "tokens_today": 12480, "tokens_total": 986320, "messages_out": 42 }
}
```

---

## 3. 后处理的契约

输入三块，固定顺序：

```text
[群聊上下文]    message.json 最近 N 条（in 与 out 的 post_text）
[编辑上下文]    dialogue.json 最近 M 条（含 operator 的明确要求）
[最新候选]      主对话刚生成的 raw_out
```

输出必须是一段 JSON：

```json
{
  "decision": "PASS",
  "final_text": "又周一了...",
  "category": "normal",
  "recurrence": "one_off",
  "reason": ""
}
```

判定要点：

```text
recurrence = one_off     偶发、概率性问题 → 自己润色，PASS
recurrence = systemic    复发性问题 → REFUSE，写回编辑上下文
category   = identity / injection / off_topic / not_speakable / normal

只有以下情况算 systemic：
  与编辑上下文里明确要求的方向相反且下次仍会发生
  候选无视了群聊上下文（答非所问、答设计者）
  出现注入或身份改变，且编辑上下文没有对应授权
```

PASS 时同时把 `raw_text / post_text` 回填给调用方，由调用方写入 message.json。

---

## 4. 代码结构

```text
src/newhuman/
├─ app.py                 组装、路由、来源鉴权
├─ cli.py / console.py    控制台
├─ ports/
│   ├─ official.py        qq-botpy（@ 消息）
│   └─ v11.py             NoneBot + OneBot v11
├─ runtime/
│   ├─ router.py          前缀与来源解析（不做判定）
│   ├─ group_runtime.py   一次 turn 的编排
│   └─ registry.py
├─ dialogue/
│   ├─ main_session.py    edit / chat 两种轮次
│   └─ assembler.py       主对话与后处理上下文
├─ post/
│   ├─ gate.py            判定 + 润色 + JSON 契约
│   └─ normalize.py       去 Markdown（纯代码）
├─ llm/
│   ├─ client.py          回退链、流式、usage
│   └─ sanitize.py        推理泄漏剥离
├─ store/
│   ├─ json_store.py      原子写 + 文件锁
│   ├─ group_store.py     message/debug/security 读写
│   ├─ index_store.py     index.json
│   └─ prompt_store.py    提示词文件
└─ web/
    ├─ server.py
    └─ api/{overview,groups,chat,edit,settings}.py
```

---

## 5. Web 页面

### 5.1 概览

```text
token 消耗（今日 / 累计，含输入输出分项）
消息返回数（今日 / 累计）
群聊接入数（在线 / 总数）
最近活动：最近 5 条消息与后处理结果
服务状态：web / qq / 模型端点
```

### 5.2 群聊（只读）

```text
群列表  左侧（移动端顶部），显示备注 + 最后活动 + 消息数
        长按（移动）/ 右键（桌面）→ 改备注
群聊页  像 QQ 群：群友消息左，机器人消息右
        点击任一条 → 展开气泡，切成两份
          原始输出   点击 → 展开模型过程（思考、草稿、耗时、usage）
          后处理输出 点击 → 展开后处理过程（判定、类别、原因、润色前后）
被 REFUSE 的轮次不在这里出现
```

### 5.3 编辑

```text
顶部：群选择 + EDIT / CHAT 切换
主体：对话流，流式打字
下方：灰色后处理气泡（仅 CHAT 模式）
       生成中可手动折叠
       PASS 自动折叠
       REFUSE 自动展开原因
底部：输入框 + 发送
CHAT 模式的后处理结果不发 QQ，只在本页展示
```

### 5.4 设置

```text
端点、模型、思考强度、token 预算
编辑密码
三个提示词（main / post / edit）在线编辑
```

---

## 6. 待定问题

1. 被 REFUSE 的轮次，在群聊页是否给操作者一个「暗色残留」提示，还是完全不显示？
2. debug.json 是否需要按天切分（`debug-2026-12-06.json`），避免单文件过大？
3. token 统计口径：按群、按天、按模型三者都要，还是先只做总数？
4. 流式输出用 SSE 还是 WebSocket？（建议 SSE）
5. post 判为 systemic 时，是否先标记待确认，再由操作者在编辑页决定要不要真正写回？
6. 群备注存 group.json 还是 index.json？（建议 group.json，index 只做缓存）
