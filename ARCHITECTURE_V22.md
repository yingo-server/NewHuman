
---

# 8. v2.2 修订

## 8.1 备忘流转

```text
后处理判为严重问题
  → 写 memos/pending/<memo_id>.json（含 group_id、群备注快照）
  → 前端备忘页可见，红点计数 +1

操作者动作二选一
  A 编辑 suggested 后「发送到主对话」
      追加 dialogue.json：role=operator, memo_id, text=suggested
      memo.status=approved，移入 resolved/
  B 直接驳回
      memo.status=rejected，移入 resolved/
```

备忘文件必须重复记录群标识，避免跨群误读：

```json
{ "id": "mm01", "group_id": "E348...", "group_note": "大学同学群",
  "ts": 1796533425, "severity": "systemic", "category": "identity",
  "reason": "候选自称另一个名字",
  "suggested": "以后不要自称别的名字，就叫现在这个名字",
  "status": "pending", "read": false }
```

## 8.2 红点（我来定）

```text
红点数字 = 该群未读的 pending 备忘数
打开该群备忘页 → 全部标记 read=true，红点清零
pending 但已读的条目，仍在备忘页显示，直到 approved / rejected
侧边栏「备忘」显示全局未读数
已读未处理的条目用灰点标记，不占红点
```

理由：红点是"有新的、你没看过的东西"，不是"有未完成的事"。否则它会长期挂着，失去提醒作用。

## 8.3 /help

拦截点在命令层，早于防抖、早于 Router。

判定：

```text
去除全部空白字符后恰好等于 "/help"
```

输出分两段，前段英文权威，后段身份信息：

```text
NewHuman v0.2.0
Episodic Persona Runtime for Group Chats
Author: Weiqi Song
Copyright (c) 2026 NewHuman. All rights reserved.

GROUP_ID: E348A0B5F121BE88AF6FBEF7844211FB
USER_ID: 67121AABAAE4812DB39D402CE1DB9C36
```

行为：

```text
直接回复，不经过后处理
不进入 dialogue.json，不进入 post_dialogue.json
message.json 记一条 out，status=sent, kind=command（计入消息数）
主对话与后处理都看不到这条记录，只在前端命令视图可见
```

## 8.4 三秒防抖

```text
范围：入站 QQ 群消息
缓冲：每群一个，消息追加后重置 3 秒计时
合并：超过 3 秒无新消息 → 合并为一轮
上限：最长 12 秒强制 flush；最多 30 条强制 flush
合并格式：

  小林: 今天上班好累
  小林: 而且老板还骂人
  阿明: 抱抱

行为：/help 与 web 侧输入不进入防抖，立即处理
原因：命令要即时；web 是操作者主动点击发送，再加 3 秒只会让人困惑
```

防 CC：

```text
每用户每群 10 秒内最多 6 条消息，超出直接丢弃
每群每分钟最多 120 条，超出整群静默丢弃
丢弃记入 security.json：kind=rate_limited
不进入对话，不消耗 token
```

## 8.5 message.json 增加轮次关联

```json
{ "id": "m7f3", "ts": 1796533410, "dir": "in", "turn_id": "t91",
  "sender_id": "67121...", "sender_name": "小林", "raw_text": "今天上班好累" }

{ "id": "o8a1", "ts": 1796533425, "dir": "out", "turn_id": "t91",
  "trigger_ids": ["m7f3", "m7f4"], "status": "sent",
  "raw_text": "摸鱼去。", "post_text": "又周一了..." }
```

前端按 `turn_id` 把多条 in 和一条 out 收拢成一段对话。

## 8.6 代码结构增补

```text
runtime/
├─ debounce.py      每群 3 秒合并、强制 flush
├─ ratelimit.py     每用户/每群滑动窗口
└─ command.py       /help 等命令层，早于 Router
memos/
├─ store.py         pending / resolved 读写
└─ api              web 备忘页接口
```
