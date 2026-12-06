# Changelog

## v0.2.0 — 2026-12-06

架构重写。v0.1 的单文件状态与文本日志全部替换为按群目录 + 结构化 JSON。

### 文档与许可

- 架构文档合并为单一 `ARCHITECTURE.md`
- 版本号统一由 `src/newhuman/version.py` 提供，`pyproject.toml` 与之一致并有测试校验
- 双许可证：`LICENSE`（AGPL-3.0-or-later）+ `LICENSE-COMMERCIAL.md`
- 源文件加 SPDX 头

### 数据

- 每个群一个目录：`dialogue.json` / `post_dialogue.json` / `message.json` / `debug-YYYY-MM-DD.json` / `stats.json` / `memos/`
- 所有写入原子化（临时文件 + os.replace），进程被杀不会写坏文件
- `message.json` 只记真实发生的事：群消息、原始输出、后处理输出；被拒绝的轮次标 `refused`
- `debug` 按天切分，含上下文长度、流式片段、思考、usage
- 全局 `stats.json` 每 5 分钟聚合，前端只读

### 处理链

- 去掉前置正则安全门；注入与人格漂移全部由后处理判定
- 后处理输入：群聊上下文 + 编辑上下文最近 15 条 + 本轮原始输出
- 后处理输出 JSON：`pass` / `replace` / `refuse`，附 `category` 与 `recurrence`
- `replace` 先发送、再写备忘；备忘需人工批准才进主对话
- 主对话与后处理上下文按群隔离，互不共享

### 交互

- 入站 QQ 消息 3 秒防抖合并，最长 12 秒 / 30 条强制 flush
- 限流只抑制触发，消息仍入库并参与上下文
- `/help` 在 Router 之前拦截，不进任何上下文，回复英文权威信息 + 群 ID / 用户 ID

### Web

- 概览：输入/输出 tokens、消息返回数、群聊接入数
- 群聊（只读）：QQ 群样式，点开分原始输出 / 后处理输出
- 编辑：按群选择，CHAT / EDIT 切换，流式输出，灰色可折叠后处理气泡
- 备忘：待处理列表，红点计数，可编辑后写入主对话
- 设置：三个提示词在线编辑

### CLI

- `NewHuman` 交互菜单：概览 / 群聊 / 演练 / 备忘 / WebUI
