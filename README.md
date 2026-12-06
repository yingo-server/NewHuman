# NewHuman

以人格连续性为核心的群聊机器人运行时。

- 理论：`start.md`（preprint，可下载 PDF）
- 架构：`ARCHITECTURE.md`、`ARCHITECTURE_V21.md`、`ARCHITECTURE_V22.md`、`ARCHITECTURE_V23.md`
- 字段规范：`SCHEMA.md`

## 核心

```text
每个群 = 两个上下文 + 一个发布门
  主对话     人格由自然语言对话承载，不是配置文件
  后处理     独立上下文，负责去 AI 味、贴语境、判注入与人格漂移
  发布门     pass / replace / refuse；replace 先发后写备忘
```

QQ 消息走 3 秒防抖合并；`/help` 在进入任何上下文之前拦截。

## 运行

```bash
uv sync --extra qq
uv run newhuman serve            # WebUI，默认 :3005
uv run NewHuman                  # 交互菜单
uv run newhuman chat --text "你好"  # 单轮演练，不发送
```

配置全部走环境变量（见 `.env.example`）。

## 数据

```text
data/index.json                 群索引与备注
data/stats.json                 全局统计，5 分钟聚合
data/prompts/{main,post,edit}.txt
data/groups/<group_id>/
  group.json  dialogue.json  post_dialogue.json
  message.json  debug-YYYY-MM-DD.json  stats.json  memos/
```

## 测试

```bash
uv run pytest -q
```
