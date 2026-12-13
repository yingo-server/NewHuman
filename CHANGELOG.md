# Changelog

## v0.18.0 — 2026-12-12

模型库（模型注册表）：提供商与模型解耦。

- 新增 data/models.json 模型注册表：每条 {id, model, provider, label}，id 全局唯一（留空按模型名自动生成，重名自动加后缀；同 provider+model 重复添加则复用原 id）。
- 新增 /api/model-registry 的 GET/POST/DELETE；POST/DELETE 受编辑口令保护，GET 纳入敏感读。
- 模型引用解析：main/post/edit/flame/debate/vision/embed 及 model_fallbacks 填模型库 ID 时，LLM 客户端自动解析成 (provider, 真实模型名) 并按 provider 选择客户端；未登记的普通模型名保持旧行为，完全向后兼容。
- 设置页新增「模型库」标签：选提供商、填模型名即可添加，自动分配/显示唯一 ID；模型字段改为可输入 ID 并带 datalist 自动补全。
- 新增 9 个测试（注册表 CRUD/去重/解析、LLM 链解析、API CRUD/未知提供商拒绝），总数 115 → 124。
## v0.17.17 — 2026-12-12

- 流式 chat：SSE 队列设上限（256），客户端断开时取消后台回合，避免向无界队列持续写入与无谓模型调用。
- 最新消息单条文本上限 2000 字（超出截断并加省略号），防止超长粘贴撑爆上下文预算；完整文本仍在 message.json。
## v0.17.16 — 2026-12-12

- pipeline 回合内的落盘（add_out / add_stats / append_post_turn / debug_append / create_memo / mark_style_negative / 人格 edit 的 dialogue 读写）全部移入线程池，事件循环不再被回合写盘阻塞。
- 安全事件（很小的写入）保留同步，避免过度调度。
## v0.17.15 — 2026-12-12

- 新增 6 个发送/重排测试：分段部分发送返回、失败中止、租约丢失拒发、持租约可发、busy 批次重排、成功不重排。
- 测试总数 109 → 115。
## v0.17.14 — 2026-12-12

关键修复：
- SQLite 迁移改为按“已应用集合”判断，而不是 MAX(version)。生产库存在 schema_version {1,2,3,10} 导致 004 被跳过、session_leases 表缺失，所有回合在获取会话租约时抛 “no such table”。现缺失迁移会被补齐。
- 新增迁移乱序回归测试；总数 108 → 109。
## v0.17.13 — 2026-12-12

- 修复 CI 缓存配置：移除不存在的 uv.lock 依赖 glob，web 缓存改用存在的 package-lock.json。
## v0.17.12 — 2026-12-12

- 入口入库路径（ensure_group / add_in / add_out / add_stats / add_security_event / 演练 dialogue）移入线程池，降低事件循环阻塞。
- 新增脚本语法测试（7 个入口全部 bash -n）；CI portable job 覆盖 deploy/release/fetch-dist/install/bin，并真正断言 Python >= 3.10。
- 测试总数 101 → 108。
## v0.17.11 — 2026-12-12

- CLI 写命令的口令闸不再从 NEWHUMAN_EDIT_PASSWORD 读（加载时已注入环境，会造成永远放行），改为只认 --password / NEWHUMAN_CLI_PASSWORD，并明确本机 shell 为信任边界。
- 新增 7 个 CLI 回归测试（授权矩阵、set 写入、profile 空方案拒绝），总数 94 → 101。
- 健康探测/供应商探测/模型列表的异常不再原样回显（可能含 base_url 或路径），改为固定文案 + 服务端日志。
## v0.17.10 — 2026-12-12

- 设置校验：整数型字段拒绝小数（validate 与保存一致），不再把 16.5 静默截断为 16。
- 新增对应测试，总数 93 → 94。
## v0.17.9 — 2026-12-12

审查遗留的 P1/P2 全部处理。

回合与发送正确性：
- 会话租约增加心跳续期（每 60s），并在发送前用 owner 做 fencing 校验；失去租约则拒发。
- 分段发送返回实际已发送片段，派生 sent/partial/failed 状态；超过 3 段或中途失败不再记为完整成功，索引进度只保留真正发出的内容。
- busy 批次不再静默丢弃：debouncer 检测到 busy 会把记录放回缓冲并退避重试。
- post 审计 token 不再重复计入统计（接续上一版）。

存储健壮性：
- JSON 损坏时读路径复制备份、保留原文件；写路径遇到损坏抛 CorruptJSON 拒绝覆盖，避免用空数据重写历史。
- 幂等 claim 在存储错误时改为按“已处理”拒绝（at-most-once），避免重复外发。

并发与性能：
- get_app 加锁双检；notify 通过事件循环 call_soon_threadsafe 投递，修复跨线程队列错误。
- turn 开头的 recent/own/dialogue 读盘移入线程池，减少事件循环阻塞。
- 限流与鉴权失败字典按容量清理；模式识别改为基于整批消息。

配置与文档：
- Settings.from_env 数字变量非法时回退默认并告警，不再启动崩溃。
- resolve_env_file 与 _load_dotenv 共用同一候选顺序。
- /api/settings/validate 复用保存时同一套强制转换（int/float 一致）。
- memo 已读按 memo_id 精确标记。
- persona 约束/事实识别改为句首规则，避免“要下雨了”“你在干嘛”误判。
- strip_stage 不再删除含第三人称的普通括号备注（如“（他笑了）”）。
- 修正 ARCHITECTURE 版本/命令/推送机制、install.sh 日志命令、README 命令。

测试：新增 lease 续期/fencing、JSON 损坏保护、persona 误判等，总数 87 → 93。
## v0.17.8 — 2026-12-12

全栈深度审查后的安全与正确性修复。

安全：
- 未设置编辑口令时，非本机的写操作与敏感读（日志/配置导出/诊断/群内容）一律拒绝；默认安装不再对 0.0.0.0 全开放。
- /ws WebSocket 加口令校验；未设口令时只允许回环，避免泄露 group_id。
- /api/config/import 复用 /api/settings 的完整校验（枚举/范围/类型），非法值返回 400 而非写入；provider id 补字符集校验。
- CLI 写命令（set / profile use|save|delete / memo）统一要求编辑口令（--password 或环境变量），不再用弱 --force。
- console 的 memo 审批与模型刷新补 _guard。

前端：
- opsHtml 的 checks/crash、pv-test 的 pid/error 全部 esc()，消除潜在存储型 XSS。
- kv() value 统一转义，并去掉调用方重复 esc。
- 锁屏改用受保护端点验证口令（先查 health 是否设了口令），任意非空口令不再能进入。

运行时/存储：
- 修复 dedupe_context：窗口用全角冒号、最新消息用半角冒号，原先去重实际失效；现按归一化行比较，并让 TurnScene 场景真正去重。
- post 审计 token 不再重复计入统计。
- recent_context / count_messages 只把真正发出的消息（sent/replaced/sent_fast）当成发言，failed/draft 不再污染上下文与计数。
- Web 演练不再在 injection 时向真实群发警告（仅真实入站才发）。

工程：
- check_all.sh 缺 pytest/node_modules 默认失败（ALLOW_SKIP=1 才降级为警告），不再"假绿"。
- deploy.sh 远端无 pytest 时跳过而非必然失败。
- README 命令改为可实际执行的 python -m 形式。

测试：新增 3 项（无口令非回环写拒绝、config import 校验、冒号不一致去重），总数 84 → 87。
## v0.17.7 — 2026-12-12

人格表征与群聊上下文去重。

- 人格状态拆为三类显式表示：约束账本（要/不要）、命题事实（可依据、不得臆造）、风格正样本（最近原句 + 诚实的长度信号，不编造口癖）。
- 事实句不再被误判为约束；约束与事实分别去重、限量、稳定排序。
- 群聊上下文去掉与 [最新消息] 重复的尾部消息，避免同一句被当作两轮；main/post 共享同一去重视图与标签。
- 「我正在扮演」等框架说明保持不可被正文提及；演练文本仍不进人格。
- 新增 3 个单测（账本分类、事实不误判、上下文去重），总数 81 → 84。
## v0.17.6 — 2026-12-12

测试补齐：HTTP 端到端与跨进程并发。

- 新增 test_api_e2e.py：用 FastAPI TestClient 驱动真实路由栈（中间件/口令/router/repo），覆盖 health/version、写接口口令守卫、groups/messages、bot CRUD、提示词读写重置、设置补丁与单键重置、口令端点 CLI-only、供应商 CRUD 共 8 项。
- 新增 test_concurrency.py：两个独立 OS 进程竞争同一会话租约，验证互斥、释放后可重入；5 进程并发写消息验证 JSON 不损坏且全部落盘。
- E2E fixture 按测试隔离 data_root 与 web state，连续多次运行稳定。
- 测试总数 60 → 81，全部通过。
## v0.17.5 — 2026-12-12

编辑口令改为 CLI 专属，WebUI 只给指引。

- CLI 菜单新增 [17] password：验证旧口令后改 NEWHUMAN_EDIT_PASSWORD，原子写入 .env（mode 600），自动处理含空格/特殊字符的值，提示重启生效。
- WebUI 设置页口令卡片新增「修改编辑口令」按钮，点击弹出指引弹窗（newhuman console → [17] password），不提供改口令入口。
- /api/settings/password 由恒 400 改为 405，返回明确 CLI 指引，语义与策略一致。
- 抽出 write_edit_password() 并新增 5 个单测（新增/替换/export 形式/特殊字符/权限）。
## v0.17.4 — 2026-12-12

会话检索、分页与深链。

- 新增 /api/groups/{bot}/{group}/messages 的 offset 与 query 参数；仓储层 messages_page 支持按内容/发言人搜索、倒序分页与总数统计。
- 会话页新增消息搜索框、清除按钮、上一页/下一页与 1–50/61 式页码显示。
- 实时轮询在搜索或翻页历史页时暂停，避免新消息覆盖历史视图；轮询参数与分页一致。
- URL 深链：#/groups/<bot>/<group>/<pane> 记录会话与子面板；刷新、收藏、分享后精确还原。
- 选择机器人/会话、切换子面板、跳到最新均同步深链并重置分页。
- 新增 5 个 messages_page 单测（分页/偏移/内容搜索/发言人搜索/无匹配）。
## v0.17.3 — 2026-12-12

列表详情抽屉。

- Bots / Providers 列表行改为点击打开右侧详情抽屉；行内按钮收敛到抽屉内。
- 新增终端风格 .drawer 组件（复用主题变量、滑入动画、prefers-reduced-motion 降级）。
- 抽屉内动作复用已验证的 data-act handler：编辑/测试/模型/启停/删除；保存或删除成功后自动关闭抽屉。
- 测试输出优先写入抽屉内输出区，不再写到被遮住的页面容器。
- 补齐 common.on/off/status、common.details、providers.key_status 中英文案。
## v0.17.2 — 2026-12-12

保存逻辑与 CLI 覆盖修复。

- 弹窗内按钮（新增/编辑机器人、供应商保存）改为 document 级事件委托，修复点击无反应。
- 供应商删除改用带口令的 req，不再裸 fetch 绕过鉴权。
- bot 编辑正确回填 protocol 字段。
- 设置页改为桌面 180px 左栏、移动端顶部标签的二级布局。
- openDialog 先移除旧弹窗，避免重复 dialog 残留。
- profile 删除增加成功提示。
- 新增 CLI `api METHOD PATH --body --json`，覆盖所有 HTTP 端点，补齐三入口对齐。
## v0.17.1 — 2026-12-12

前端分组与入口修复。

- 设置页改为局部面板切换，不再整页重渲；标签持久化到 localStorage。
- 设置保存按当前面板作用域，方案保存使用完整快照。
- 增加配置导入入口。
- 修复跨页滚动位置复用。
- 菜单恢复 HANDLERS 注册顺序；修复永久封禁、bot 选择、memo 校验、prompt 口令前丢稿、ops 导入缺失。
- CLI `chat` 尊重 `--json`；`status/sessions` 不再构造 App 触发启动计数；提示词目录跟随 data_root。
## v0.17.0 — 2026-12-12

三层入口补齐与 WebUI 层级重构。

- 设置页改为 5 个分组标签：方案 / 提示词 / 模型与模式 / 记忆 / 运维。
- 面板切换不再整页重渲，切页不丢焦点；标签写入 localStorage。
- 设置保存只提交当前面板字段；方案保存先取完整快照再覆盖当前标签。
- 运维页增加配置导入；进入页面自动加载健康、崩溃、版本与备忘。
- 修复跨页复用滚动位置。
- 菜单：恢复 HANDLERS 注册顺序；修复 bots 测试选择、memo 校验、永久封禁、prompt 口令前丢稿、ops 导入缺失。
- CLI：`set` 转换失败给出用法错误；`profile save` 拒绝空方案。
- 提示词目录默认跟随 `data_root`。
## v0.16.3 — 2026-12-12

工程审查修复。

- 恢复被误删的 `NewHuman infra stats|backfill`。
- `/api/groups/.../chat` 所有模式都要求编辑口令，不再允许未认证写入演练上下文。
- 口令比较改为 `hmac.compare_digest`。
- 修复拆路由后 `/chat` 缺少 `Request` / `StreamingResponse` / `asyncio` 导入导致的 422。

## v0.16.2 — 2026-12-12

按学术评估修正人格细节。

- 后处理补 `[最新消息]`，润色与 off_topic 判定不再脱离触发语境。
- 风格从“平均字数”改为最近 3 条真实原句。
- `replace` 仅在 identity/injection/off_topic 或 systemic 时允许；普通一次性不改写。
- `strip_stage` 仅删除 ≤6 字的动作括号，保留正常长括号。
- fast path 后审判 refuse/replace 时标记 `style_negative`，不再进入自身风格样本。
- 提示词输入说明与真实 payload 对齐（人格状态而非“15 条编辑上下文”）。
- README 版本从 v0.2.0 校正。
## v0.16.1 — 2026-12-12

人格上下文与角色扮演上下文完全共用。

- 新增 `TurnScene`：人格状态、最近群聊、最近发布、召回一次性构造。
- 主对话与后处理不再各自读取 30/15 条，而是共用同一 scene。
- 后处理也获得 `[我最近发布过的话]`，避免语气判断缺少自身样本。
- 新增共享场景测试。
## v0.16.0 — 2026-12-12

人格状态派生与共享。

- 新增 `runtime/persona.py`：每轮从人格对话、群聊窗口、模式、发言人、已发布样本派生 `PersonaState`。
- 主对话与后处理使用同一份状态，不再各自截取 30/15 条对话。
- `[演练]` 记录不进入人格状态。
- 后处理新增确定性 `strip_stage`：移除（叹气）/【动作】/*耸肩* 类舞台提示，保留普通括号内容。
- 角色框架明确“知道自己在扮演，但正文不得提及扮演”。
## v0.15.0 — 2026-12-12

HTTP 壳拆分完成。

- `web_server.py` 1285 → 682 行，仅保留应用组装、中间件、静态、SSE 与少量跨域路由。
- 新增 `web/routes/{bots,memos,security,providers,settings,groups}.py`。
- 所有路由仍挂在 `/api`，无版本分叉。
## v0.14.2 — 2026-12-12

继续拆分 HTTP 壳。

- 机器人注册路由移到 `web/routes/bots.py`（含密钥写入与连接状态）。
- `web_server.py` 降至约 1120 行；`groups`、`bots` 已独立。
- 路由仍统一挂载在 `/api`，没有新增版本前缀。
## v0.14.1 — 2026-12-12

跨进程会话租约与路由拆分。

- 新增 `infra/lease.py` 与 `004_session_lease.sql`：同一 bot/session 同时只允许一个回合。
- Web 演练与 QQ 回复共享同一租约，冲突时返回 `busy`，不再并发改写对话。
- 租约带 TTL，进程崩溃后可自动过期。
- 会话读取路由拆到 `web/routes/groups.py`，`web_server.py` 降到约 1195 行。
- 新增租约回归测试。
## v0.14.0 — 2026-12-12

合并 v1/v2，取消影子后端。

- 删除 `/api/v2` 与 `newhuman.core` 影子层；不再维护两套 API/存储真相。
- 保留原有 `/api` 与 JSON 会话状态主路径。
- SQLite 继续作为 messages / turns / events / idempotency 的可查询索引。
- 删除 `NewHuman v2` 子命令；索引维护统一用 `NewHuman infra stats|backfill`。
- `ARCHITECTURE.md` 明确单一运行时写入路径与单一 HTTP API。
## v0.13.0 — 2026-12-11

V2 后端核心：SQLite 主表、服务门面、版本化 API 与 CLI。

- 新增 `core/store.py`：sessions / messages / turns / turn_steps / memos /
  personas / prompts / jobs / media / audit。
- 新增 `core/service.py`：统一 Backend 门面与 legacy JSON 迁移。
- 新增 `/api/v2/*`：health / sessions / messages / persona / memos / audit / jobs。
- 新增 `NewHuman v2 health|sessions|messages|persona|migrate`。
- `messages.platform_id` 唯一索引，重复消息返回 duplicate。
- persona 追加版本；jobs 租约；audit 表。
- SQLite 010 迁移自动应用。
## v0.12.1 — 2026-12-11

后端止血：回合覆盖、发送状态与损坏文件。

- SQLite `turns` 改为 INSERT OR IGNORE，后审 trace 不再覆盖主回合决策和 token。
- 正常路径状态由投递结果推导：sent / replaced / failed / draft；`own_published` 不再回灌失败消息。
- JSON 损坏时先备份为 `.corrupt-<ts>` 并记录错误，不再静默清空历史。
## v0.12.0 — 2026-12-11

后端标准化：幂等、trace 与数据库锁。

- `infra/migrations/003_idempotency.sql`：外部消息幂等键。
- `Gateway.ingest` 传递 `external_id`；QQ 官方与 OneBot 均落平台消息 ID。
- 重复投递只处理一次，返回 `duplicate`，不重复生成/发送。
- SQLite 连接加进程内锁，record/stats/message 串行提交。
- 请求中间件生成 `X-Trace-Id`，写入结构化日志。
- `NewHuman infra stats|backfill` 支持回填。
## v0.11.1 — 2026-12-11

SQLite 增加消息索引与迁移回填。

- `messages` 表：session/ts/dir/status/sender/text/media/turn/kind。
- `Repo.add_in` / `add_out` best-effort 双写，JSON 仍是会话状态源。
- 迁移文件按版本执行，002 自动应用到已有库。
- `NewHuman infra stats|backfill` 可从 JSON 回填历史消息与 debug turns。
- `/api/system` 返回 messages 计数。
## v0.11.0 — 2026-12-11

后端基础设施：SQLite 遥测索引与就绪检查。

- 新增 `src/newhuman/infra/`：SQLite WAL、schema version、迁移文件。
- `turns` 记录每轮 source/mode/decision/category/model/token/duration/fast。
- `events` 记录安全与后审事件；JSON 仍是会话状态源，SQLite 是可查询索引。
- 新增 `/api/system`、`/api/health/ready`、`/api/turns`。
- 新增数据库回归测试。
## v0.10.7 — 2026-12-11

方案树与设置页细节。

- 配置方案新增完整快照保存；切换方案先清除旧覆盖，避免跨方案残留。
- 方案 API 无字段时自动快照当前设置；CLI `profile list/use/save/delete` 与 WebUI 共用。
- 设置页运维信息进入即自动加载，刷新按钮只用于手动更新。
- 历史记录保护：浏览器返回手势被 guard，避免未保存配置丢失。
- 设置页方案树样式与状态联动。
## v0.10.6 — 2026-12-11

自定义方案树与运维默认加载。

- Settings 新增 `profiles.json`：支持命名方案、启用/新建/删除/保存，CLI 与 WebUI 共用。
- WebUI 设置页新增方案树卡片；方案切换只改 active 并写入当前覆盖。
- 运维信息改为进入设置页自动加载，「刷新」按钮仅用于手动更新。
- 禁用浏览器 overscroll/back-swipe 手势，避免误触返回。
## v0.10.5 — 2026-12-11

CI 失败修复。

- `safe_segments` 在任何决策分支前初始化，消除 `UnboundLocalError`。
- 本地 `check_all.sh` 已覆盖该路径并全部通过。
## v0.10.4 — 2026-12-11

第三轮收敛：自动化评测与快速通道一致性。

- 新增 `scripts/eval_modes.py` 作为模式识别质量门禁，并接入 `check_all.sh` 与 CI。
- 快速通道发布后写入 post_dialogue、异步索引向量、`own_published` 包含 `sent_fast`。
- 正常路径分段数上限 3，避免后处理模型诱导刷屏。
- 快速后审 token 计入统计并写 debug trace，完成后通知 WebUI 刷新。
- `check_all.sh` 与 CI 统一执行前端构建、bundle 完整性、模式评测和 pytest。
## v0.10.3 — 2026-12-11

自动化工程化。

- 新增 `scripts/check_all.sh`：Python compile、pytest、前端 typecheck/build、bundle 完整性一次执行。
- 新增 `.github/workflows/ci.yml`：python / web / portable 三条并行门禁。
- 新增 `scripts/deploy.sh`：备份 data、拉取 main、刷新 web bundle、重启双服务并验证。
- 新增 `scripts/release.sh` 与 `AUTOMATION.md`，明确本地门禁与生产部署路径。
## v0.10.2 — 2026-12-11

第二轮审查收敛。

- 同群 debounce flush 串行化，消息在 LLM 等待期间进入下一轮，不取消在途回合。
- OneBot 发送按 bot 账号匹配连接；图片/语音/视频/文件字段按 v11 规范归一。
- 快速通道仅使用触发消息；多发送者批次不自动锁定；后审副作用全量兜底。
- 发送失败不再写成成功，fast 失败记为 `failed_fast`。
- 提供商 API 输出改为白名单；保存时拒绝不存在的 `*_provider` 引用。
- `run_portable.sh` 校验 Python 版本、旧 venv、强制使用项目内 `data/`。
## v0.10.1 — 2026-12-11

首轮饱和审查修复。

- 提示词统一为 `main.txt/post.txt/edit.txt`，运行时真正读取；旧 `post_system.txt` 自动迁移。
- `/api/settings` 返回 `type/options`，bool 勾选框与 enum 下拉可用；只保存变化字段。
- CLI/WebUI/控制台统一 bool 解析；`Settings` 开启赋值校验。
- 快速通道只按触发消息判定；多发送者批次不自动锁定；`publish=False` 不再后审。
- 后审任务强引用并在 shutdown 等待；后审副作用异常不再逃逸。
- 发送失败不再伪装成功，fast 失败写 `failed_fast`。
- 提供商迁移保留 `api_key_env` 的值、空默认可回填、损坏文件不再覆盖。
- 机器人密钥 0600 原子写、删除 bot 清理密钥、env 引导只执行一次。
- `run_portable.sh` 校验 Python 版本、旧 venv 和 `NEWHUMAN_DATA_ROOT`。
## v0.10.0 — 2026-12-11

配置体系与模式快速通道。

### 配置

- 新增 `modes` 配置组：快速通道开关、模式列表、后审策略、模式识别、骂战/辩论模型与供应商、最大输出。
- CLI `params`、`config`、`set` 与 WebUI 设置页共享同一 `FIELDS/WRITABLE`，布尔/整数/枚举统一校验。
- WebUI 设置页新增「模式与快速通道」卡片；提供商与机器人凭据改为显式表单。

### 快速通道

- `flame`/`debate` 默认识别后直接发布，后处理异步执行。
- 后审结果按 `warn / memo / warn+memo / off` 写入安全事件或备忘。
- 骂战与辩论可独立指定模型、供应商、最大 token；后处理仍独立使用 `post_model/provider`。

### 其它

- CLI 模板读取修复，不再 import 不存在的 `newhuman.prompts.post_system`。
- 控制台健康检查改用显式 provider。
## v0.9.2 — 2026-12-10

可迁移启动脚本补强。

- `scripts/run_portable.sh` 优先使用 uv，无法定位 PATH 时回退 `$HOME/.local/bin/uv`。
- 自动选择 Python 3.12/3.11/3.10，避免 uv 默认拉取 3.15 导致 qq-botpy 不可用。
- 显式导出 `PYTHONPATH` 与 `NEWHUMAN_DATA_ROOT`，复制目录后无需旧主机绝对路径。
- 已在同机复制目录、重建 venv、`/web` 启动并返回 200 的路径上验证。
## v0.9.1 — 2026-12-10

修复内置提供商仍显示「环境变量」文案。

- `providers.builtin_name` 改为「主接口 / Main endpoint」。
- 提供商编辑弹窗不再包含 API Key 环境变量字段；密钥只存在 `providers.json`（0600）。
- 机器人编辑弹窗不再包含 Secret 环境变量字段；密钥只存在 `data/bots/<id>.env`（0600）。
## v0.9.0 — 2026-12-10

显式配置、协议网关、图像识别与记忆增强。

### 显式配置

- 提供商改为 `data/providers.json` 单一来源；旧 `OPENAI_*` 首次启动迁移后不再读取环境。
- 机器人密钥改为 `data/bots/<id>.env` 单一来源；旧 `secret_env` 首次启动迁移后移除。
- 新增 `scripts/run_portable.sh` 与 `PORTABLE.md`：复制目录、重建 venv、同架构主机直接运行。

### 图像识别

- 官方 `attachments` 与 OneBot `image` 段归一化为媒体列表。
- 图片经 `runtime/media.py` 下载/校验后转 data URL，按 `vision_model` 路由到多模态模型。
- 图片-only 消息不再被入口丢弃。

### 协议与媒体

- 新增 `runtime/gateway.py`：QQ 官方与 OneBot v11 共用 `InboundEvent` / `Gateway.ingest`。
- 新增 `runtime/media.py`：图片/文件/音视频归一化，图片下载与 data URL，大小与 SSRF 限制。
- QQ 官方支持附件解析、普通群消息旁听（需群主授权）、被动 `msg_seq` 递增。
- OneBot v11 支持 image/file 消息段。
- 预留 QQ `msg_type=7 + file_info` 富媒体发送与 `chunk_ranges` 分片接口。

### 记忆

- 召回查询改为最近三轮联合查询，候选 top-10 后按相似度+新近度重排，取 top-4。
- 召回内容同时进入后处理上下文。
## v0.8.2 — 2026-12-10

修复供应商弹窗默认打开且关不掉。

- 根因：`.dialog { display:flex }` 覆盖了浏览器对 `dialog:not([open])` 的默认隐藏。
- 改为 `.dialog:not([open]) { display:none }` / `.dialog[open] { display:flex }`。
- 已验证：默认 `open=false/display:none`，打开 `flex`，关闭后恢复 `none`。
- 部署流程同时重启 `newhuman-web` 与 `newhuman-qq`，避免 QQ 进程继续加载旧版本。
## v0.8.1 — 2026-12-10

动态噪点、Dashboard 表格动画与只读随机演示。

### 视觉

- CRT 噪点改为持续运动的三层颗粒/扫描线，不再静止。
- Dashboard 表格行错峰入场，页面加载增加一次全屏扫描扫过。
- KPI、折线、环图、柱图、占比条动画保持统一缓动。

### 演示模式

- 新增 `/demo` 路径：只读、免口令，所有页面数据均为随机生成但落在正常区间。
- 随机数据覆盖 Dashboard、会话、机器人、供应商、设置、提示词与模型列表。
- 演示模式不请求真实 API，不写服务器数据；发送按钮在本地模拟流式回复。
- 顶部状态条显示 `DEMO // RANDOM DATA // READ ONLY`。
## v0.8.0 — 2026-12-10

概览页升级为数据 Dashboard。

### 新增数据

- `/api/overview` 增加 `dashboard`：7 日输入/输出 token 与消息曲线、今日 24 小时分布、后处理 outcome、延迟、模型调用分布、系统负载、自检、供应商/拦截/安全事件。
- 今日 token 从当天 debug LLM step 汇总；累计 token 来自 stats。

### 布局

- 顶部实时状态栏 + ONLINE 指示灯。
- 6 个 KPI 卡：今日/累计 Token、今日/累计消息、会话、备忘录。
- 双列图表区：7 日流量折线 + 后处理结果环图。
- 今日时段柱图、系统负载、模型路由、自检与今日/累计口径矩阵。
- 桌面双列、移动端单列；窄卡片使用单列 kv 防止换行。

### 动画

- 页面进入淡入、卡片错峰上浮、KPI 数字滚动。
- 折线路径绘制、柱状图生长、环图缩放入场。
- 全页覆盖的 `view-in` 动画，遵守 `prefers-reduced-motion`。
## v0.7.2 — 2026-12-10

修正概览 Token 口径：今日与累计同时显示。

- `stats.json` 增加 `today` 聚合；累计 token 保持 `usage`。
- 今日用量按当天 `debug-YYYY-MM-DD.json` 中 LLM step 汇总，今日消息数按消息时间戳统计。
- 概览改为「指标 / 今日 / 累计」矩阵，输入、输出、收到、发出四行同时展示。
- 自动刷新同步更新今日与累计列。
## v0.7.1 — 2026-12-10

修复供应商弹窗被卡片动画裁切。

- 卡片入场动画不再使用 `transform`，避免为 `position: fixed` 的 `<dialog>` 创建包含块。
- 弹窗显式 `position: fixed; inset: 0; margin: auto`，移动端居中且保存/取消按钮始终可见。
## v0.7.0 — 2026-12-09

前端整体重构与终端荧光主题。

### 架构

- `src/main.ts` 只保留应用控制器：路由、渲染调度、实时刷新、启动。
- 新增 `core/`：`api`、`state`、`dom`、`sound`、`live`。
- 新增 `views/`：overview、chats、bots、providers、settings、guide、lock。
- 新增 `actions/`：统一委托动作层，页面渲染不再混入事件处理。
- 新增 `ui/outputs.ts`：模型列表、刷新结果、诊断等输出组件。
- 新增 `styles/`：tokens、base、layout、components、terminal，由 esbuild 打包。

### 终端主题

- 黑底荧光绿、CRT 扫描线、暗角、边框角标、等宽字体。
- 桌面端为左侧栏布局；≤860px 切换为顶部粘性导航，双布局系统。
- 新增 WebAudio 合成音效：点击、发送、成功、错误、开关；右上角 `SND:ON/OFF` 可关闭。
- 设置来源徽标、提示词、消息、表格、弹窗全部改为终端视觉。
## v0.6.5 — 2026-12-09

WebUI 布局精修。

### 变更

- 人格/演练输入区移到人格记录上方，切换后不用滚到底才能输入。
- 设置页自动载入当前主提示词，不再显示空文本框。
- 进入会话默认定位到最新消息；从其他页切回也保持。
- 长消息默认折叠 6 行，可展开/收起；展开期间暂停会话自动刷新，避免打断阅读。
- 备注按钮内联到会话选择器，去掉独占一行的空白。
- 列表行操作按钮紧凑化，机器人页移动端更省空间。
- 桌面端限制消息气泡宽度，长文阅读更舒适。
- 头部导航改为粘性定位，长页面滚动时仍可切换页面。
- 会话页「跳到最新 / 切换顺序」按钮缩小。
## v0.6.4 — 2026-12-09

WebUI 国际化改为语义键词典，补全英文界面。

### 变更

- 新增 `locales/zh.ts` / `locales/en.ts`，所有文案使用 `nav.overview`、`chats.no_messages` 这类语义键，不再以中文原文作字典键。
- `i18n.ts` 提供 `t(key, vars)`，支持 `{n}`、`{id}` 等占位符。
- 编译期校验中英文词典键完全一致。
- 设置字段由后端返回 `label_key` / `help_key` / `unit_key`，英文界面不再出现中文配置项。
- 内置供应商名称改为 `name_key`，由前端翻译。
- 时间单位、错误码、确认框、Toast、空态、按钮全部走词典。

### 修复

- 英文模式下设置页、会话页、机器人页、供应商页、说明页仍有中文残留。
- 英文模式锁屏页与导航文案不一致。
## v0.6.3 — 2026-12-09

修复解锁页在中英文界面下文案不一致；其余为 0.6.2 的收尾。

## v0.6.2 — 2026-12-09

WebUI 细节精修：自动刷新、输入清空、输出覆盖与移动端布局。

### 新增

- 概览指标每 10 秒自动刷新，会话消息每 6 秒自动刷新，无需手动点刷新。
- 会话页记住当前子标签（对话/人格/安全/统计），重渲后不跳回。
- 编辑模式发送后立即清空输入框；失败时恢复原文，方便重试。
- 按钮重复点击先清空旧输出再显示新结果，不再叠加历史内容。
- 设置页模型探测、供应商测试/模型列表、诊断、日志均改为覆盖式输出。
- 未登录时显示解锁页，不再一进页面就弹原生口令框。
- 供应商添加表单改为弹窗，供应商页更紧凑。
- 移动端工具栏按钮按内容自适应，390px 下不再每行一个大按钮。

### 修复

- 修复设置页「测试模型连接」按钮无响应。
- 修复供应商「删除」「模型列表」「QQ 官方能力」按钮无响应。
- 修复深链接恢复时 `providers` 页被忽略。
- 修复切换页面后继承上一页滚动位置。
- 修复编辑/演练模式切换后发送按钮文案不同步。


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
