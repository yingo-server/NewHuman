
---

# 9. v2.3 修订

## 9.1 限流语义：抑制触发，不剔除上下文

```text
命中限流
  → 消息照常写入 message.json（dir=in, rate_limited=true）
  → 照常进入防抖缓冲，照常参与下一次上下文装配
  → 唯一变化：不因它单独开启新的一轮生成
  → security.json 记 evt kind=rate_limited, action=suppress
```

理由：这些可能是正常人的连发，机器人下一轮仍应知道他们说了什么。丢出上下文会让机器人显得"没听见"。

### 上下文里有界

```text
装配时最多取最近 20 条 rate_limited 消息
超出时折叠为一行：
  [另有 37 条消息被折叠]
```

审计侧不折叠：message.json 全量保留。

## 9.2 限流阈值（放松后）

```text
每用户每群   10 秒 12 条     超出 suppress
每用户每群   60 秒 40 条     超出 suppress
每群         60 秒 240 条    超出整群 suppress
```

判定为"正常但偏紧"：一个人十秒内连发十几条已经算刷屏；一个活跃群一分钟 240 条接近上限但不常见。

## 9.3 字段规范

见 `SCHEMA.md`。要点：

```text
snake_case；时间统一 ts（Unix 秒）
ID 带类型前缀：msg_ / turn_ / memo_ / entry_ / evt_
布尔值不加 is_ 前缀
枚举小写：in / out / sent / replaced / refused / pass / replace / refuse
每个文件带 "schema": 1
```

## 9.4 /help 与安全

```text
/help 回复写 message.json（kind=command, status=sent, rate_limited=false）
不写入 dialogue.json / post_dialogue.json
主对话与后处理都不读它
```
