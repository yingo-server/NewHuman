
## v0.4.6 — 2026-12-08

Multi-provider routing, vision hooks, model discovery and terminal parity.

- Added provider registry and per-route provider selection (main/post/edit/embed).
- Added vision model and vision mode fields; image messages route to a dedicated
  vision-capable model when configured.
- Added model discovery, capability inference, and QQ official capability probe.
- Added WebUI provider panel and terminal menus for providers, memory, ops and reset.
- Consolidated edit-mode authentication across chat, prompts and settings writes.
## v0.4.5 — 2026-12-08

完善设置页与控制台能力。
...
# Changelog

## v0.6.1 — 2026-12-09

路由模块化第一步。

### 变更

- 新增 `newhuman/web/routes/` 包，路由与 `web_server.py` 解耦。
- 版本、QQ 能力、运维状态、重启、诊断迁到 `web/routes/ops.py`。
- `web_server.py` 只保留应用组装、中间件、静态资源与 WebSocket。
- `ARCHITECTURE.md` 增加 HTTP 层模块边界约束。

### 保持

- 读取鉴权、路径穿越防护、日志白名单、CSP、CC 限流、problem+json 错误格式不变。

## v0.6.0 — 2026-12-09

CLI 与服务化输出标准；全端点 CC 防护。

### 新增

- CLI 改为子命令：`status`、`sessions`、`providers`、`config`、`set`、`memory`、`logs`、`restart`、`chat`、`serve`。
- 所有列表命令支持 `--json`；`--version` 可用；错误写 stderr，退出码 1/2/3 区分运行失败、用法错误、需要确认。
- `NewHuman` 无参数仍进入交互菜单，有参数走子命令。
- systemd 风格日志：`LEVEL logger: key=value ...`，时间/单元/PID 由 journald 提供。
- 请求日志：`http_request method=… path=… status=… duration_ms=…`。
- 统一 HTTP 错误：`application/problem+json`，含 `detail` 与 `error.code`。
- 全 `/api` 端点 CC 防护：每客户端 240 请求/分钟，`Retry-After`，`X-RateLimit-*`；请求体上限 2 MiB。

### 修复

- `typer` 未列入依赖导致 CLI 无法启动。
- `--version` 在无子命令时被当作缺失命令。

## v0.5.2 — 2026-12-09

可维护性重构，第一步。

### 变更

- 抽出 `newhuman/web/state.py`：`settings`、每机器人 `App` 缓存、变更订阅、编辑口令校验集中在这里。
- `web_server.py` 不再自己创建全局状态，路由与状态解耦，为后续拆分路由包做准备。
- 安全修复保持：读取鉴权、路径穿越防护、日志白名单、CSP、暴力破解限流。

## v0.5.1 — 2026-12-09

安全修复。

### 修复

- 会话 ID 路径穿越：`safe()` 现在会中和 `..` 与纯点号，避免通过群/机器人 ID 逃出数据目录。
- 未授权读取：群消息、人格对话、安全事件、统计、设置、提示词、供应商、机器人、日志、运维与导出接口现在都要求编辑口令。
- `/api/logs` 只允许查看 NewHuman 自己的两个 systemd unit。
- 口令比较改为 `hmac.compare_digest`；同一来源 5 分钟内失败 10 次返回 429。
- 增加 CSP、`X-Frame-Options`、`X-Content-Type-Options`、`Referrer-Policy` 响应头。
- 前端并发 403 只弹一次口令框，避免同时多个请求反复打断。

## v0.5.0 — 2026-12-09

破坏性重构：存储从「群」升级为「会话」，并补齐控制台闭环。

### 破坏性变更

- 数据目录改为 `data/bots/<bot_id>/sessions/<session_id>/`。
  旧 `groups/` 目录在启动时自动迁移为 `sessions/`。
- 会话区分 `kind=group` 与 `kind=private`；OneBot v11 单聊会创建 `dm_<user_id>` 会话。
- WebUI「群聊」改为「会话」：先选机器人，再选会话。

### 新增

- 多供应商：内置 `default` 永远存在，可另加供应商并单独测试连接。
- 模型列表共享：`/api/models?provider=all` 聚合所有供应商，设置页模型字段带自动补全。
- 一键刷新全部模型：`POST /api/models/refresh`，结果按供应商缓存。
- 设置端到端校验：`POST /api/settings/validate`。
- 配置审计：`GET /api/settings/audit`。
- 配置导出：`GET /api/config/export`，密钥脱敏。
- 运维：`GET /api/ops/services`、`POST /api/ops/restart`、`GET /api/diagnostics`。
- WebUI：群备注、单轮详情、手动封禁、备忘已读、重启服务、一键体检、变更历史、导出配置。
- 终端：写操作要求编辑口令；新增 providers / memory / ops / reset 菜单。

### 修复

- `WRITABLE` 与 `FIELDS` 不一致，provider / vision 字段保存被静默丢弃。
- 字符串字段（模型名等）被误判为格式错误。
- CLI providers 调用参数不匹配。
- CLI 提示词路径缺少 `.txt`。
- `cmd_reset` 调用了不存在的方法。

## v0.4.4 — 2026-12-08

记忆层的数据安全与语义准确性。

### 修复

- 跨进程写同一份 `vectors.json` 会丢数据。`jsonio` 的锁是进程内 `RLock`，而 QQ runner
  与 Web 服务是两个进程；实测三进程并发写 450 条只留下 175 条（丢 61%）。现在写入
  走 `fcntl` 文件锁，跨进程串行。
- `vectors.json` 损坏（`items` 为 null、元素不是对象、整个文件是数组）会导致
  `upsert` 崩溃或静默清空索引；现在结构校验并就地重建。
- 换过向量模型后，旧向量与新查询仍在同一空间比较，给出错误相似度。现在每条记录
  带 `model`，检索时跳过模型不一致的条目。
- 召回的绝对阈值不足以区分：无关内容余弦常见 0.31–0.60。改为绝对阈值 0.45
  加相对分差（须明显高于次优，或自身 ≥0.60），减少「每轮塞两条随机旧话」。
- 删除机器人只从 `bots.json` 移除，历史与向量永久留在磁盘。`DELETE /api/bots/{id}?purge=true`
  可一并清理目录。

### 变更

- 「记忆模式」下拉去掉行为重复的第四项（原「关闭记忆」与「最近消息」等价），
  改为三项并说明各自行为；历史值 `off` 自动映射到「只用最近消息」。
- 「测试记忆检索」现在显示已索引条数与可召回条数，不再只报端点存活。
- `debug-*.json` 的 context 步骤记录本轮实际召回的内容，便于事后核对。

## v0.4.3 — 2026-12-08

界面细节补齐。

### 修复

- 概览页「本次运行时长」「自首次启动」两个标签未参与双语，切英文后仍显示中文。
- 刷新页面后总会跳回概览：补上按 `#/<页>` 定位与导航时同步 hash，
  现在刷新、收藏、分享都停留在当前页。

## v0.4.2 — 2026-12-08

记忆检索的健壮性与可观测性。

### 修复

- `vectors.json` 结构损坏（`items` 为 null、元素不是对象、整个文件是数组）会让
  `search()` 抛异常，而 `_recall` 没有兜底，导致该群**静默不再回复任何消息**。
  现在检索前校验结构，`_recall` 捕获异常并记 `vector_error` 事件后降级为窗口记忆。
- 语义检索阈值 0.25 事实上等于「每轮都塞两条随机旧消息」：无关内容余弦相似度普遍
  在 0.31–0.60，全部过线。注入阈值提高到 0.45，减少噪音。
- 「测试记忆检索」此前只对字面量 `ping` 求一次 embedding，索引为空、索引损坏、
  记忆模式关闭时都照样显示「可用」。现在会真正扫描索引并报告 `indexed` 与
  `retrievable` 数量。

### 变更

- 群内安全提醒的测试同步到当前中文文案，并新增断言：不得出现未解释的英文协议词
  与 `1800s` 这类裸单位。

## v0.4.1 — 2026-12-08

修掉 v0.4.0 中经实测确认的失效路径与移动端布局缺陷。

### 修复

- 设置里「消息合并等待」「最大输出 Token」保存时被静默丢弃：前端提交的键名
  （`debounce`、嵌套 `max_tokens`）与后端白名单不一致。改为扁平键，接口新增
  `ignored` 字段列出未识别的键，前端据此报错而不再谎报「已保存」。
- 「解除限制」必然 422：前端传 `?user=`，后端要求 `sender_id`。
- `restart_required` 恒为 `false`：改为按字段集合计算，前端提示哪些字段需重启。
- 数字输入用 `Number(x) || undefined` 会把 0 和非法值一起吞掉：改为保留 0、
  非法值就地报错。
- 提示词切换后不自动加载，会把「主对话」的内容保存进「后处理」文件：
  切换即加载，保存前校验内容与所选目标一致。
- `styles.css` 存在两段重复的 `@media(max-width:760px)`，后段覆盖了 420px 规则，
  导致移动端「工具栏两列」「统计单列」永久失效。合并为一段，420px 规则后置。
- 工具栏与标签栏间距为 0、说明文字被当作按钮拉伸：`margin:12px 0` +
  `align-items:center`，选择器收窄到只有按钮/下拉/链接。
- 加载圆点在竖屏下独占一行，刷新时页面整体跳动 14px：改为绝对定位，不参与布局。
- 触摸目标偏小（按钮 37.7px）：控件与工具栏按钮 `min-height:40/44px`。
- 主色对比度 3.99:1 不达 AA：`--primary` 改为 `#27719f`（5.32:1）；表单边框
  由 `#e2e4e8`（1.27:1）改为 `#8a919c`（3.18:1）。
- 移动端消息气泡左右缩进被清零，机器人/群友只靠 1.04:1 背景色区分：恢复 6% 缩进。
- 统计卡骨架高 74px、真实 88px，刷新时跳动：`min-height` 统一。

## v0.4.0 — 2026-12-07

界面双语、运行时长修复、全站文案重写、切换性能优化。

### 修复

- 概览页「运行时长」恒为 0、启动次数随请求暴涨。原因是 `Repo.__init__` 每次实例化
  都调用 `record_boot()`，而 `/api/overview` 每次请求都新建 Repo。`record_boot()`
  已移到 `App.__init__`，每进程每 bot 只记一次。
- 运行时长在前端不再静止：拿到 `uptime_seconds` 后按本地经过时间每秒递增，
  不再依赖重新请求。
- 时长格式化改为向下取整，不再出现 `4m 43.396s`。
- 健康检查失败时显示 `✗ 模型已配置`，语义反转。检查项改为名词，
  状态单独成列（通过 / 未通过）。
- 备忘「批准」未传 `suggested`，后端必返 400，前端把 `{"detail":...}` 弹给用户。
- 切换到某页时其未完成的请求被丢弃，导致该页永远进不了缓存，
  每次点击都重新加载。改为按视图分别缓存，切走不取消。
- `群聊 → 对话` 的「跳到最新」使用 `scrollIntoView({behavior:"smooth"})`
  在部分 WebView 中挂起，改为直接设置滚动位置。

### 变更

- 全站文案按「平静不指责、说人话、结论先行」重写：
  - 术语统一：编辑→改人格、CHAT→演练对话、拒绝→拦截、未发送→已拦截、
    黑名单→拦截名单、待批备忘→待处理备忘、首次运行→首次启动。
  - 错误文案改为「没能…/找不到…」+ 下一步，不再把后端英文和异常原文直接展示。
  - 后端 `HTTPException` 的 `detail` 全部中文化，使用字段中文名而非内部键名。
  - 流式生成异常不再把 `str(e)` 发给前端，只写服务日志。
- 破坏性操作补确认：恢复默认提示词、停用机器人、覆盖保存提示词。
- 群内安全提醒改为正式中文，说明处理方式、时长与申诉路径。
- 记忆模式从「填 auto/vector/window/off」改为下拉：自动 / 向量记忆 / 最近消息 / 关闭记忆。
- 人格输入框与提示词编辑框补可见 label，placeholder 只放格式示例。
- 「新建机器人」从页面内联表单改为弹窗，机器人列表与新增入口分层。
- 模型内的 `（限流）` 标记不再拼进上下文，避免被念进群里。

### 新增

- 界面双语（中文 / English）。按浏览器语言自动选择，可手动切换并记忆选择；
  用户输入、群名、日志等运行时内容不参与翻译。
- 视图缓存 + 空闲预取：点击瞬间绘制上次内容（或骨架屏），后台静默刷新。
  实测命中缓存后切换耗时 7–24ms。
- 群聊对话页新增「跳到最新」与正序 / 倒序切换。
- 设置页「测试记忆检索」按钮，直接探测向量模型可用性与维度。

### 已知问题

- 语义检索的召回质量依赖所选向量模型，`auto` 模式在模型不可用时静默回退为
  最近消息窗口。
- OneBot v11 多机器人路由已实现，但未在真实多机器人环境下验证。

## v0.3.0 — 2026-12-06

QQ 回复链路修复、防抖硬上限、注入判定移入后处理、对外文案重写、前端 TypeScript 重写。

### 修复

- QQ 官方协议回复改用被动回复接口（带 `msg_id`）。此前走主动消息接口，被平台以
  `40034105 主动消息失败, 无权限` 拒绝，@ 机器人无任何回应。
- 无可用 `msg_id` 时丢弃发送并记日志，不再反复重试。
- 防抖的 12 秒 / 30 条硬上限此前只写在死分支里，从未生效；现已真正强制 flush。
- 安装脚本 extras 名称与 `pyproject.toml` 不一致，导致 qq-botpy 未安装。
- 安装脚本依赖 `unzip`，改用 python3 `zipfile` 解包。
- 安装脚本在拉取前端产物失败时继续执行，改为硬失败。

### 变更

- 移除前置正则安全门。注入与人格漂移改由后处理判定，不增加 LLM 调用次数
  （后处理本来就每条都跑）。
- 限流只抑制触发，不剔除上下文：被抑制的消息仍入库并参与下一轮装配。
- 对外文案改为纯 UTF-8 文本：无 Markdown 语法、无装饰、标识符整行不打断，
  便于在群聊客户端中复制。
- 三个提示词改为英文精确指令。
- 控制台改为 Unix 风格输出，列对齐。
- 前端用 TypeScript 重写，strict 全开；CI 构建并发布产物，服务器只下载，不编译。
- 移除死配置 `embed_model`、死代码 `debounce.pending()`、`app.py` 未使用导入。

### 新增

- 每日崩溃与启动统计。
- 日志页：直接读 systemd journal，支持单元、级别、关键词过滤。
- 机器人凭据按 bot 独立存放（`data/bots/<id>.env`，权限 0600）。
- 机器人「测试连接」：真实换取 access_token 验证凭据。
- `GET /api/health` 与 `POST /api/health/probe`：配置检查和模型连通性探测。
