# 数据字段规范

> 所有落盘 JSON 共用这一套命名。外部改文件时按这里来，代码只认这一套。

## 1. 命名规则

```text
字段名        snake_case，全小写，无前缀
文件/目录     snake_case
枚举值        小写 snake_case，如 in / out / one_off
时间戳        统一 `ts`，Unix 秒（整数）。需要展示时由前端格式化，不存字符串时间
ID            统一 `id`，带类型前缀：msg_ / turn_ / memo_ / entry_ / evt_
计数器        统一 `count`；分项用 `*_count`，如 in_count / out_count
布尔值        形容词原形，不加 is_ 前缀：read / ok / custom / changed
金额与用量     统一对象：{"input_tokens": 0, "output_tokens": 0}
```

禁止出现的写法：

```text
createTime / createdAt / timestamp / time / ts_iso
readFlag / isRead / read_flag
groupId / groupID / gid 混用
status 用大写 PASS / REFUSE
```

## 2. 顶层文件

### 2.1 index.json

```json
{
  "schema": 1,
  "groups": [
    { "group_id": "E348...", "note": "大学同学群", "protocol": "qq_official",
      "connected_at": 1796500000, "last_active_at": 1796533425,
      "in_count": 310, "out_count": 42,
      "usage": { "input_tokens": 986320, "output_tokens": 41200 } }
  ],
  "totals": { "in_count": 310, "out_count": 42,
              "usage": { "input_tokens": 986320, "output_tokens": 41200 } },
  "updated_at": 1796533500
}
```

### 2.2 stats.json（全局，每 5 分钟落盘）

```json
{
  "schema": 1,
  "day": "2026-12-06",
  "in_count": 120, "out_count": 18,
  "usage": { "input_tokens": 12480, "output_tokens": 900 },
  "groups": { "E348...": { "in_count": 80, "out_count": 12,
                           "usage": { "input_tokens": 8000, "output_tokens": 600 } } },
  "updated_at": 1796533500
}
```

## 3. 群目录

### 3.1 group.json

```json
{
  "schema": 1,
  "group_id": "E348...",
  "note": "大学同学群",
  "protocol": "qq_official",
  "enabled": true,
  "connected_at": 1796500000,
  "memo_unread": 0
}
```

### 3.2 message.json

```json
{
  "schema": 1,
  "group_id": "E348...",
  "records": [
    { "id": "msg_0001", "ts": 1796533410, "turn_id": "turn_0007",
      "dir": "in", "sender_id": "67121...", "sender_name": "小林",
      "raw_text": "今天上班好累", "kind": "chat", "rate_limited": false },

    { "id": "msg_0002", "ts": 1796533425, "turn_id": "turn_0007",
      "dir": "out", "status": "sent", "kind": "chat",
      "trigger_ids": ["msg_0001"],
      "raw_text": "摸鱼去。", "post_text": "又周一了..." },

    { "id": "msg_0003", "ts": 1796533500, "turn_id": null,
      "dir": "out", "status": "sent", "kind": "command",
      "raw_text": "/help 文本", "post_text": null }
  ]
}
```

`dir`            in / out
`status`         sent / replaced / refused
`kind`           chat / command
`rate_limited`   被限流未触发回复的消息仍入库，仅标记；它依然参与上下文装配

### 3.3 dialogue.json

```json
{
  "schema": 1,
  "group_id": "E348...",
  "entries": [
    { "id": "entry_0001", "ts": 1796530000, "role": "operator",
      "text": "说话短一点，别当客服", "memo_id": null },
    { "id": "entry_0002", "ts": 1796530008, "role": "assistant",
      "text": "行，短句，不客套。", "memo_id": null },
    { "id": "entry_0003", "ts": 1796533400, "role": "system",
      "text": "备忘已采纳：不要自称别的名字", "memo_id": "memo_0001" }
  ]
}
```

`role`    operator / assistant / system

### 3.4 post_dialogue.json

```json
{
  "schema": 1,
  "group_id": "E348...",
  "turns": [
    { "id": "turn_0007", "ts": 1796533425,
      "decision": "pass", "category": "normal", "recurrence": "one_off",
      "raw_text": "摸鱼去。", "post_text": "又周一了...",
      "reason": "" }
  ]
}
```

`decision`     pass / replace / refuse
`recurrence`   one_off / systemic
`category`     normal / identity / injection / off_topic / not_speakable

### 3.5 debug-YYYY-MM-DD.json

```json
{
  "schema": 1,
  "group_id": "E348...",
  "day": "2026-12-06",
  "turns": [
    { "id": "turn_0007", "ts": 1796533425, "source": "qq", "mode": "chat",
      "steps": [
        { "kind": "in", "texts": ["今天上班好累"] },
        { "kind": "context", "main_chars": 812, "post_chars": 640 },
        { "kind": "llm", "model": "auto", "usage": {"input_tokens": 812, "output_tokens": 233},
          "stream": ["…"], "thinking": "…" },
        { "kind": "extract", "candidate": "摸鱼去。" },
        { "kind": "post", "decision": "pass", "final": "又周一了...",
          "category": "normal", "recurrence": "one_off",
          "usage": {"input_tokens": 640, "output_tokens": 40} },
        { "kind": "publish", "channel": "qq", "ok": true, "message_id": "msg_0002" }
      ] }
  ]
}
```

### 3.6 security.json

```json
{
  "schema": 1,
  "group_id": "E348...",
  "events": [
    { "id": "evt_0001", "ts": 1796533400, "sender_id": "67121...",
      "kind": "injection", "action": "warn_30m",
      "turn_id": "turn_0007", "note": "候选自称另一个名字" },
    { "id": "evt_0002", "ts": 1796533500, "sender_id": "67121...",
      "kind": "rate_limited", "action": "suppress", "turn_id": null, "note": "" }
  ],
  "filtered": [
    { "sender_id": "67121...", "until": 1796535200, "level": "temp" }
  ]
}
```

`kind`     injection / identity / rate_limited
`action`   suppress / warn_30m / lock
`level`    temp / permanent

### 3.7 memos/pending/<memo_id>.json

```json
{
  "schema": 1,
  "id": "memo_0001",
  "group_id": "E348...",
  "group_note": "大学同学群",
  "ts": 1796533425,
  "severity": "serious",
  "category": "identity",
  "reason": "候选自称另一个名字",
  "suggested": "以后不要自称别的名字，就叫现在这个名字",
  "status": "pending",
  "read": false,
  "turn_id": "turn_0007"
}
```

`severity`  notice / serious
`status`    pending / approved / rejected

## 4. 版本与迁移

```text
每个文件都有 "schema": 1
加字段不升版本；改语义或改字段名才升级
升级时写 migrations/<from>_to_<to>.py，读旧写新
```
