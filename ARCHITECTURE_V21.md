
---

# 7. v2.1 修订（以下覆盖前文冲突处）

## 7.1 正则彻底移除

后处理本来就每条都跑，注入判定放在它里面，**不增加任何 LLM 调用**。
`security/injection.py` 删除，不再有前置安全门。

## 7.2 每个群三份上下文

```text
dialogue.json       主对话：edit 与 chat 轮次，人格工作区
post_dialogue.json  后处理上下文：历史判定、风格基线、回绝原因
memos/              待批准的 edit 备忘（人工确认后才写入主对话）
```

主对话上下文**群间不共享**。后处理上下文同样群间不共享。

## 7.3 后处理的输入

```text
[群聊上下文]      message.json 最近 N 条
[编辑上下文]      dialogue.json 最新 15 条
[最新返回结果]    本轮主对话的原始输出
```

## 7.4 后处理三种结果

```text
PASS      概率性问题 → 自己润色 → 发布
REPLACE   严重问题   → 后处理直接写出替代文本
                       先发布，再把备忘写入 memos/（待批准后才进主对话）
REFUSE    不可挽救   → 不发布，message.json 记一条 refused，前端显示暗红气泡
```

REPLACE 的顺序固定：**先发送，再写备忘**，不重跑主对话。

## 7.5 文件结构变更

```text
data/
├─ index.json              群索引与备注
├─ stats.json              全局统计，后台每 5 分钟落盘
├─ prompts/{main,post,edit}.txt
└─ groups/<group_id>/
    ├─ group.json
    ├─ dialogue.json
    ├─ post_dialogue.json
    ├─ message.json
    ├─ debug-YYYY-MM-DD.json    按天切分
    ├─ stats.json               本群 token / 消息数
    └─ memos/
        ├─ pending/<memo_id>.json
        └─ resolved/<memo_id>.json
```

### message.json 记录三种状态

```json
{ "id": "o8a1", "ts": 1796533425, "dir": "out", "trigger_id": "m7f3",
  "status": "sent",             // sent | replaced | refused
  "raw_text": "摸鱼去。",
  "post_text": "又周一了...",
  "sender_id": "...", "sender_name": "小林" }
```

`refused` 也写进来，前端据此渲染暗红气泡。它代表"这一轮机器人选择了不说话"。

### memo 结构

```json
{ "id": "mm01", "group_id": "E348...", "ts": 1796533425,
  "severity": "systemic", "category": "identity",
  "reason": "候选自称另一个名字",
  "suggested": "把「不要自称别的名字」写进人格",
  "status": "pending",          // pending | approved | rejected
  "notified": true }
```

批准后才追加到 `dialogue.json`，并移入 `resolved/`。

## 7.6 统计

```text
每组 stats.json：tokens.in / tokens.out / messages.in / messages.out，按日累计
全局 stats.json：所有群求和
后台任务每 5 分钟聚合一次，前端只读统计文件，不自己合
token 数来自每次 LLM 响应里的 usage 字段，需要在客户端捕获
```

## 7.7 群聊页呈现

```text
群友消息   左侧，昵称 + 小字显示 ID 后四位
机器人消息 右侧
  sent      正常气泡，点开分两栏：原始输出 / 后处理输出
  replaced  正常气泡，标注"由后处理改写"
  refused   整条暗红气泡，标注"未发送"，点开看拒绝原因
```

## 7.8 /help 命令

在 Router **之前**拦截，不进入任何上下文，不经过后处理。

```text
判定：去掉全部空格后恰好等于 "/help"
触发后直接回复，写 message.json（status=sent, kind=command）
不进 dialogue.json，不进 post_dialogue.json，不消耗 token
```

回复内容参考 AstrBot 风格，包含版本、品牌、版权：

```text
NewHuman v0.2.0
以人格连续性为核心的群聊机器人运行时

作者 Weiqi Song
© 2026 NewHuman. All rights reserved.
```

## 7.9 待确认

1. REPLACE 产生的备忘记为 `severity: systemic`，是否也要红点提醒？
2. `/help` 回复是否算进 message.json 的 out 计数（我倾向算，因为群里真的收到了）？
3. memo 的 `suggested` 由后处理生成，还是只记问题、由你在编辑页自己写？
4. 未读备忘的红点，是会话内未读数，还是所有 pending 的总数？
