# NewHuman 架构

> 适用于 v0.17.17。字段规范见 `SCHEMA.md`；理论背景见 `start.md`。

## 1. 定位

NewHuman 是一个以人格连续性为核心的群聊机器人运行时。

它不把人格写成一段静态提示词，而是让主对话本身承载人格：操作者用自然语言讨论、纠正、试错，机器人从中形成稳定的说话方式。后处理是独立的发布门，负责去 AI 味、贴语境、判注入与人格漂移。

核心约束：

```text
主对话不直接发布
后处理只决定能不能发、发什么
人格变更来自编辑对话，而不是群消息
每个群的上下文互不共享
```

## 2. 每个群的两个上下文

```text
dialogue.json       主对话：operator / assistant / system 轮次
post_dialogue.json  后处理：历史判定、类别、复现性
memos/              后处理认为会复发的问题，等操作者批准
```

这两个上下文按群隔离，互不共享。后处理能读主对话最近 15 条，但只读，不改写。

## 3. 消息生命周期

### 3.1 QQ 群消息

```text
适配器收到群消息
  → 命令层：去空白后等于 /help 则直接回复，不进入任何上下文
  → 锁定检查：该账号被长期锁定且 @ 了机器人 → 固定英文回复
  → 限流检查：命中则标记 rate_limited，入库但不起一轮
  → 写入 message.json（dir=in，带 turn_id 占位与 rate_limited）
  → 3 秒防抖缓冲（最长 12 秒 / 30 条强制 flush）
  → 合并为一轮
  → 装配主对话上下文
  → 主对话流式生成
  → 提取候选（一行纯文本；PASS 表示沉默）
  → 装配后处理上下文（群聊 + 编辑上下文 15 条 + 候选）
  → 后处理返回 JSON：pass / replace / refuse
  → 分支
       pass     润色后的文本发布
       replace  后处理直接写替代文本，先发送，再写备忘
       refuse   不发送，message.json 记 refused，前端暗红气泡
  → 写 message.json（out）、post_dialogue、debug、stats
```

### 3.2 Web 演练

```text
CHAT 模式：走完整主对话 + 后处理链路，但不发送，不写 message.json
EDIT 模式：只写 dialogue.json（operator / assistant），不经过后处理
```

编辑结果永远不需要后处理；后处理只对"要发出去的话"负责。

## 4. 后处理契约

输入固定三块：

```text
[群聊上下文]      message.json 最近 N 条
[编辑上下文]      dialogue.json 最新 15 条
[最新返回结果]    主对话本轮原始输出
```

输出必须是一个 JSON 对象：

```json
{"decision":"pass|replace|refuse",
 "final_text":"要发的文本（refuse 时为空）",
 "category":"normal|identity|injection|off_topic|not_speakable",
 "recurrence":"one_off|systemic",
 "reason":"一句话原因",
 "memo":"给主对话的建议（systemic 时必填）"}
```

判定原则：

```text
偶发、下次不复现 → pass 并润色
系统性、下次仍会犯 → replace 或 refuse，并给出备忘
与编辑上下文明确要求相反 → 至少 replace
```

解析失败时重试一次，要求只输出 JSON；仍失败则 refuse，不发脏文本。

## 5. 安全处置

没有前置正则安全门。注入与人格漂移由后处理判定，`category=injection` 触发处置：

```text
首次  记录事件，冻结该账号 30 分钟，群内发正式通知
再次  转入长期锁定，不再公告
锁定  该账号消息不参与生成；@ 时回固定英文
解封  操作者在编辑模式或 WebUI 备忘页处理
```

限流不剔除上下文：被抑制的消息仍然入库，并参与下一轮装配，只是不单独触发一轮。

## 6. 文件系统

```text
data/
├─ index.json                 群索引：备注、协议、计数
├─ stats.json                 全局统计，后台每 5 分钟聚合
├─ prompts/
│   ├─ main.txt               主对话提示词（可编辑）
│   ├─ post.txt               后处理提示词（可编辑）
│   └─ edit.txt               编辑提示词（可编辑）
└─ groups/<group_id>/
    ├─ group.json             备注、协议、未读备忘数
    ├─ dialogue.json          主对话
    ├─ post_dialogue.json     后处理记录
    ├─ message.json           真实发生的事
    ├─ debug-YYYY-MM-DD.json  全量步骤，按天切分
    ├─ stats.json             本群 token 与消息数
    ├─ security.json          注入事件与过滤名单
    └─ memos/
        ├─ pending/<memo_id>.json
        └─ resolved/<memo_id>.json
```

写入规则：

```text
所有 JSON 原子写（临时文件 + os.replace）
message.json 只记真实发生的事；被拒绝的轮次记 refused
debug 是唯一允许"全量记录"的地方
```

## 7. 多机器人与消息机制

### 7.1 按机器人隔离

```text
data/bots/<bot_id>/groups/<group_id>/...
```

一个群接入多个机器人时，每个机器人有自己的目录，主对话、后处理、记忆、
黑名单全部隔离。同一个群在两个机器人眼里是两个独立的人。

`data/bots.json` 登记机器人；密钥只写环境变量，不入库。

### 7.2 被动与主动消息

```text
被动  被 @ 后平台下发事件，带 msg_id
      用 msg_id 回复，不需要额外权限
      msg_id 有有效期，且同一 msg_id 可回复次数有限

主动  不带 msg_id 直接发
      需要平台单独授权，有配额
```

每个机器人有 `active_message` 开关，默认关闭。发送时逐段判断：

```text
被动 token 仍可用  → 被动回复
token 过期或用尽    → 有主动开关则主动发，否则丢弃并记 send_blocked
```

### 7.3 智能分段

后处理输出可能被拆成多条消息发送：

```text
少于 35 字        不拆，一条发完
超过 35 字        先按空行拆，再按句末标点拆，过短的片段并回上一段
```

段与段之间有 0.6 秒起的间隔，避免瞬间刷屏。

## 8. 代码结构

```text
src/newhuman/
├─ app.py              组装根：入口、限流、防抖、备忘流转、统计
├─ context.py          三个提示词 + 主对话 / 后处理上下文装配
├─ settings.py         环境变量配置
├─ version.py          版本、作者、许可证的唯一来源
├─ cli.py              命令行：serve / chat / status / sessions / providers / config / set / profile / infra / memory / logs / restart / memo / api
├─ console.py          NewHuman 交互菜单
├─ llm/client.py       OpenAI 兼容客户端：回退链、流式、usage、思考开关
├─ post/gate.py        后处理：润色、判定、JSON 契约、解析重试
├─ runtime/
│   ├─ command.py      /help、锁定回复、安全通知文本
│   ├─ debounce.py     每群 3 秒合并，12 秒 / 30 条硬上限
│   ├─ ratelimit.py    滑动窗口
│   └─ pipeline.py     一轮的完整编排
├─ store/
│   ├─ jsonio.py       原子读写与文件锁
│   ├─ repo.py         所有落盘访问的唯一入口
│   └─ prompt_store.py 提示词文件
├─ runner_official.py  qq-botpy，多机器人，被动优先 / 主动可选
├─ runner_v11.py       NoneBot2 + OneBot v11
└─ web_server.py       FastAPI (WebSocket /ws 推送)

web-src/                前端源码，CI 构建，服务器只下载产物
```

### 分层约定

```text
runner_*  只做协议适配，不含业务判断
app       只做编排，不直接写文件
pipeline  只编排一轮，不碰存储细节
repo      唯一落盘入口，其他层不得直接读写 JSON
gate      只判定与润色，不发布
```

### QQ 官方协议的限制

```text
只能收到群 @ 消息（GROUP_AT_MESSAGE_CREATE）
回复必须走被动回复接口，带 msg_id
主动消息需要单独的接口权限，本项目不申请
```

## 9. Web

```text
概览    tokens、消息数、群接入数、运行时长、首次运行时间、启动次数
群聊    只读；点消息展开为「原始输出 / 后处理输出」，再点可看完整过程
编辑    按群选择，CHAT / EDIT 切换，流式输出，灰色可折叠后处理气泡
备忘    待处理列表，可改建议后写入主对话，红点表示未读
安全    黑名单与处置记录，可手动拉黑与解除
机器人  多机器人登记，主动消息开关
设置    三个提示词在线编辑，运行配置只读展示
```

前端是 TypeScript，CI 构建后发布到 Release 的 `web-latest`，
服务器只下载产物，不在本地编译。视图有 8 秒缓存，
服务端通过 WebSocket `/ws` 推送变更通知。

群备注：桌面右键、移动端长按。

## 10. 版本与许可

版本号只在 `src/newhuman/version.py` 定义，`pyproject.toml` 必须与之一致（有测试校验）。

双许可证：

```text
开源    AGPL-3.0-or-later（LICENSE）
商业    LICENSE-COMMERCIAL.md
```

## HTTP 层模块边界（v0.6.1 起）

```
src/newhuman/
  web_server.py          仅创建 FastAPI、挂中间件、静态资源、WebSocket、include_router
  web/state.py           全局 settings、每机器人 App 缓存、notify、口令校验
  web/routes/ops.py      版本、QQ 能力、运维状态、重启、诊断
  web/routes/*.py        后续按域继续拆分：providers / bots / sessions / settings
```

约束：

- 路由模块只从 `web.state` 取共享对象，不 import `web_server`。
- `web_server.py` 不再新增业务函数；新端点一律进 `web/routes/`。
- 所有写路由由鉴权中间件统一保护，路由自身不重复判断口令。

## WebUI 国际化（v0.6.4 起）

```
web-src/src/i18n.ts            语言状态、t(key, vars)、applyI18n
web-src/src/locales/zh.ts      中文语义词典
web-src/src/locales/en.ts      英文语义词典（键必须与 zh.ts 完全一致）
```

约束：

- 组件只使用 `t("section.key")`，不得把中文原文当字典键，也不得在模板里写 `tf("中文","English")`。
- 动态句使用占位符，例如 `t("providers.test_ok", { id, n })`。
- 后端可返回 `label_key` / `help_key` / `name_key`，由前端翻译。
- 新增文案必须同时补 `zh.ts` 和 `en.ts`，TypeScript 会在编译期检查键一致性。

## 协议网关与媒体（v0.9.0 起）

```
src/newhuman/runtime/gateway.py   统一 InboundEvent / Gateway.ingest / 富媒体分片预留
src/newhuman/runtime/media.py     媒体归一化、图片下载与 data URL、大小/SSRF 限制
runner_official.py                QQ 官方：@消息、旁听群消息、被动/主动回复、附件
runner_v11.py                     OneBot v11：群/私聊、图片/文件段
```

规则：

- 适配器只做协议解析，统一构造 `InboundEvent` 后走 `Gateway.ingest`。
- 业务层只看到 `media: [{kind,url,filename,mime,size}]`。
- QQ 官方富媒体发送需要 `msg_type=7 + file_info`，分片偏移由
  `Gateway.chunk_ranges` 预留；当前未开启实际上传。
- QQ 被动回复 `msg_seq` 递增，避免同一 `msg_id` 的第 2、3 段失败。

## 显式配置（v0.9.0 起）

- `data/providers.json`（0600）是提供商唯一来源；首次启动把旧的
  `OPENAI_BASE_URL/OPENAI_API_KEY` 迁移为 `default` 记录。
- `data/bots.json` + `data/bots/<id>.env` 是机器人唯一来源；旧的
  `secret_env` 在首次启动时迁移到密钥文件，之后不再读取进程环境。
- 复制整个项目目录（含 `data/`）到同架构主机，运行
  `scripts/run_portable.sh all` 即可重建 venv 并启动。

## 后端基础设施（v0.11.0 起）

```
src/newhuman/infra/db.py          SQLite WAL、连接池、迁移、查询
src/newhuman/infra/migrations/    schema 版本
```

- JSON 仍是会话状态的 source of truth；SQLite 是 turns/events 的可查询索引。
- `Repo.debug_append` 和 `add_security_event` 做 best-effort 双写，数据库失败不影响回复。
- `/api/health/ready` 检查 provider key 与 SQLite 计数；`/api/system` 返回版本和库统计；`/api/turns` 提供最近回合。
- 数据库位于 `data/newhuman.db`，随 `data/` 一起备份和迁移。

## 单一后端（v0.14.0 起）

v1/v2 并行层已合并。规则：

- 只有一个 HTTP API：`/api`；不存在第二套 `/api/v2` 真相。
- 只有一个运行时写入路径：`App` + `Pipeline` + JSON 会话状态。
- SQLite 仍是可查询索引：messages / turns / events / idempotency，不承接对话状态。
- persona、memo、prompt、settings 继续以现有存储为唯一来源。
- `newhuman infra stats|backfill`（或 `python -m newhuman.cli infra`）用于索引维护；不再提供 `NewHuman v2`。

### 人格状态

```
runtime/persona.py   每轮派生 PersonaState
context.py           主对话与后处理接收同一份状态
post/gate.py         strip_stage 确定性移除舞台提示
```

- 人格来源仍是 `dialogue.json`；状态不落盘，只进本轮 prompt 与 debug。
- `[演练]` 条目不参与派生。
- `TurnScene` 一次性构造人格状态、最近群聊、最近发布、召回。
- 主对话与后处理消费同一个 `TurnScene`；后处理不再单独截取 15 条。

### 会话租约

```
infra/lease.py                  acquire/release
infra/migrations/004_session_lease.sql
```

- key 为 `(bot_id, session_id)`，带 TTL。
- Web 演练与 QQ 回复共享同一租约；冲突返回 `decision="busy"`。
- 进程崩溃后租约按 TTL 过期，不需要人工清理。
