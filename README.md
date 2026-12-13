# NewHuman

以人格连续性为核心的群聊机器人运行时。

> **版本** v0.17.11 · **许可** 双许可：AGPL-3.0-or-later / 商业授权

## 它解决什么

传统机器人把人格写成一段静态提示词。结果是：越写越像在执行规格，输出越来越均匀，最后从一种 AI 变成另一种 AI。

NewHuman 换了个结构：

```text
人格由主对话承载      操作者用自然语言讨论、纠正、试错，而不是填配置
后处理是发布门        独立上下文，去 AI 味、贴语境、判注入与人格漂移
发布有三种结果        pass / replace / refuse
每个群完全隔离        上下文、记忆、安全状态互不共享
```

## 快速开始

```bash
uv sync --extra qq
cp .env.example .env          # 填端点、模型、QQ 凭据
uv run python -m newhuman.cli serve      # WebUI：http://127.0.0.1:3005
uv run python -m newhuman.console        # 交互菜单
uv run python -m newhuman.cli chat local "小林：今天上班好累"
```

> 本项目不安装 console script（`package = false`），命令统一用 `python -m` 调用。

> 本机 CLI 视为信任边界。设置编辑口令后，改配置的写命令（`set` / `profile save|use|delete` / `memo`）需要额外传 `--password`（或设 `NEWHUMAN_CLI_PASSWORD`）；只读命令不需要。

QQ 侧：

```bash
uv run python -m newhuman.runner_official   # QQ 官方协议
# OneBot v11 通过 newhuman.runner_v11 的 matcher 接入现有 NoneBot2 宿主；
# 当前仓库不提供独立 OneBot 启动入口。
```

## 使用方式

```text
WebUI 编辑页     CHAT 演练，不发送；EDIT 调人格，写回主对话
QQ /help         英文权威信息 + 当前群 ID + 用户 ID，不进入任何上下文
后处理 replace   先发送替代文本，再写备忘，等你在备忘页批准
```

## 文档

```text
ARCHITECTURE.md   架构、消息链、文件系统、代码结构
SCHEMA.md         所有 JSON 字段规范
CHANGELOG.md      版本记录
start.md          理论 preprint（PDF 见 Release 或 start.pdf）
```

## 数据

```text
data/index.json                 群索引
data/stats.json                 全局统计（5 分钟聚合）
data/prompts/{main,post,edit}.txt
data/groups/<group_id>/         message / dialogue / post_dialogue / debug / stats / memos
```

## 许可

本项目采用双许可证：

1. **AGPL-3.0-or-later** — 见 [`LICENSE`](LICENSE)。修改后通过网络提供服务，需要按 AGPL 第 13 条提供源码。
2. **商业 / 私有许可** — 见 [`LICENSE-COMMERCIAL.md`](LICENSE-COMMERCIAL.md)。闭源集成、SaaS、企业内部部署可申请。

未取得商业授权、又不符合 AGPL 条款的使用，属于未授权使用。

---

Copyright (c) 2026 NewHuman. All rights reserved.
