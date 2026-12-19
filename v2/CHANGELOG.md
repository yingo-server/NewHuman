# NewHuman v2 — Changelog

v2 从零重写，不沿用 v1 的版本号；以下按里程碑记录。

## 2026-12-19 — 渠道配置进 WebUI + QQ 官方通道

- 设置 schema 新增 `channel`(outbox|onebot|qq_official)、`onebot_base_url/token/timeout`、`qq_app_id/qq_app_secret`(secret)、`qq_active_message`(boolean)；secret 加密入库、读回脱敏、留空保持原值；前端设置页支持 boolean 下拉与 password 输入
- 新增 `DynamicChannel`：每次发送按 DB 设置选通道（API / worker / dispatcher 全部接线）
- 新增 QQ 官方出站适配器（access_token 缓存、被动回复 msg_id/msg_seq/5 次预算、401 刷新重试、4xx/5xx 可重试分类）
- 新增 `passive_tokens` 表（迁移 0009）与 `POST /api/v1/inbound/qq_official`；新增 `python -m app.qq_gateway`（botpy 网关转发 @ 消息）
- 新增 `tests/test_channel_settings.py`（8 项）

## 2026-12-19 — 缺陷修复（审计后）

- 出站通道按会话 kind 选择 group/private（OneBot 私聊不再误发群接口）
- 通道异常文本脱敏（事件与 last_error 仅记录 `channel_error: <类名>`，明细进服务端日志）
- 日志默认输出到 stderr，避免污染 conformance 适配器 stdout JSON
- `POST /sessions` 事务移入 service，唯一冲突返回 409，时间统一 UTC
- 新增 `tests/test_kind_routing.py`（kind 路由 + 错误脱敏）

## 2026-12 — 规范与参考实现成型

### 规范

- 新增 `spec/RFC-0000-principles.md`：Persona Governance Runtime（PGR）品类定义、第一性原理 P1–P10、边界判据、标准耐久规则。
- 新增 `spec/RFC-0001-persona-runtime.md`：PRS 协议、六分离 S1–S6、不变量 I1–I12、状态机、端口、事件协议、一致性等级 L0–L4、HTTP 绑定。
- 新增 `spec/RFC-0002-media-stickers.md`：媒体 / 表情包扩展（MediaAsset、Sticker 标签与检索、视觉能力路由、M0–M3）。
- 新增 `spec/conformance/`：`runner.py` 一致性执行器、11 条向量（L0–L4）、echo 负控自检。
- 新增 `docs/adr/0001-architecture.md`：分层与单一写路径等架构决策。

### 后端（`apps/api`）

- P0：FastAPI + SQLAlchemy 2 async + Alembic；Bearer 认证（argon2、登录失败锁定）、模型注册表（唯一 ID）、供应商（Fernet 加密、不回显密钥）、设置（schema 校验 + 审计）、problem+json 错误、X-Request-ID、structlog。
- P1：会话创建 / 列表、消息分页与搜索、审计查询、设置 schema 端点。
- P2：PRS TurnCore —— Turn 状态机、租约 + fencing 心跳、人格派生（约束账本 / 命题事实 / 风格样本）、Gate 规则化（注入检测 → refuse + systemic Memo）、Outbox 逐段投递结算、Memo 审批回写人格、事件日志与 `after_seq` 续读。
- P3：异步回合队列 + worker 独立进程（认领 / 陈旧恢复）、SSE 事件流、模型解析、OneBot 通道适配器、媒体资产（M4 / M8 scope 隔离、标签、内网 URL 拦截）。
- 加固：trace_id 贯穿事件、Scene own / recalled 端口、outbox 重试 fencing、幂等 scope 按 bot 隔离、死信终态、性能索引（迁移 0007）、运行期硬化（迁移 0008）。
- 质量：ruff / ruff format / mypy / pytest（含 PostgreSQL 16 集成 job）全绿；迁移 0001–0008 单线可往返。

### 前端（`apps/web`）

- React 19 + Vite + TypeScript strict + TanStack Query + Zustand + Tailwind 4（手写组件层）。
- 页面：登录、概览 / 健康、模型注册表、供应商、设置（schema 驱动表单）、会话（消息 + 演练 composer + 回合时间线 + SSE 续读）、备忘审批、审计。
- 可访问性：Dialog 焦点陷阱 / Esc / 焦点恢复；移动端抽屉焦点管理；对比度达 WCAG AA。

### 基础设施

- `infra/`：Compose（db / migrate / api / worker / web）、健康检查、迁移门控、nginx 反代、Dockerfile、README（通道配置、备份 / 监控 / 密钥轮换说明）。
- `.github/workflows/v2-ci.yml`：api（ruff / format / mypy / pytest）、PostgreSQL 16 集成、PRS conformance（HTTP 黑盒 runner + echo 负控）、web（lint / test / build）。
- `Makefile`：install / lint / test / check / web / api / build / images / up / down / logs。

### 生产可用补全

- 回合自动建会话（`SQLSessionRepository.ensure`，按 session id upsert）；`POST /sessions` 之外不再出现“孤儿回合”。
- 回合写会话消息：入站 `in` / 出站 `out`（drill 为 `draft`）写入 `messages`，并更新 `sessions` 的 `in_count` / `out_count` / `last_active_at`（`SQLMessageRepository.append`）。
- 前端「会话」页新增“新建会话”弹窗（标题 / kind）调用 `POST /sessions`。
- 新增 OneBot v11 入站 webhook `POST /api/v1/inbound/onebot`：`Bearer NEWHUMAN_ONEBOT_TOKEN` 鉴权、群/私聊 → 会话 → 入队回合、按 `message_id` 幂等（I8）。
