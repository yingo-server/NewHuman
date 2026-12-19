# NewHuman v2

NewHuman 的从零重写版（`v2` 分支）。目标：**出厂即高标准**——规范先行、参考实现可自证、全质量门可复现。
旧版（v1）在仓库根目录 `src/`、`web-src/`，仍在 `main` 分支运行；`v2/` 完全独立，不影响现网服务。

## 文档

| 文档 | 内容 |
|---|---|
| [spec/RFC-0000-principles.md](spec/RFC-0000-principles.md) | Persona Governance Runtime（PGR）品类定义、第一性原理 P1–P10、边界判据、标准耐久规则 |
| [spec/RFC-0001-persona-runtime.md](spec/RFC-0001-persona-runtime.md) | Persona Runtime Specification（PRS）：六分离 S1–S6、不变量 I1–I12、状态机、端口、事件协议、一致性等级 L0–L4 |
| [spec/RFC-0002-media-stickers.md](spec/RFC-0002-media-stickers.md) | 媒体 / 表情包扩展：MediaAsset、Sticker 标签与检索、视觉能力路由、M0–M3 |
| [spec/conformance/README.md](spec/conformance/README.md) | 黑盒一致性向量与运行约定（两套 adapter、夹具参数化、runner 用法） |
| [spec/README.md](spec/README.md) | 规范索引 |
| [docs/adr/0001-architecture.md](docs/adr/0001-architecture.md) | 架构决策记录：分层、单一写路径、认证、密钥、数据库、前端约定 |
| [infra/README.md](infra/README.md) | Compose 栈、健康检查、通道配置、备份 / 监控 / 密钥轮换、密钥生成 |
| [CHANGELOG.md](CHANGELOG.md) | v2 里程碑记录 |

阅读顺序：RFC-0000 → RFC-0001 → conformance → ADR。

## 技术栈

| 层 | 选型 |
|---|---|
| API | Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2.0 (async) · Alembic |
| 数据库 | PostgreSQL 16（生产）· SQLite+aiosqlite（测试），同一套 ORM / 迁移 |
| 认证 | Bearer session token · argon2 口令校验 · 登录失败锁定 |
| 可观测 | structlog 结构化日志 · X-Request-ID 贯穿 · problem+json 错误 · Turn `trace_id` |
| 前端 | React 19 · Vite · TypeScript strict · TanStack Query · Zustand · Tailwind 4（ui 组件手写，无第三方组件库） |
| 契约 | FastAPI 自动产出 OpenAPI；前端类型手写于 `src/core/types.ts`（未接 codegen） |
| 质量 | ruff（check + format）+ mypy + eslint + pytest + vitest |
| 交付 | Docker Compose（db / migrate / api / worker / web）· GitHub Actions（`.github/workflows/v2-ci.yml`）· Makefile |

## 目录

```
v2/
  apps/api/                    # FastAPI 服务（src layout）
    src/app/
      core/                    # 配置、日志、错误、安全、DB
      domain/                  # 纯领域模型（无 IO）：turn / persona / gate / media / recall
      ports/                   # 端口协议（Protocol）
      adapters/                # 端口实现：SQLAlchemy 仓储、OpenAI 客户端、OneBot / outbox 通道
      services/                # 用例编排：turns / dispatcher / memos / media / settings / …
      api/v1/                  # 薄路由
      main.py                  # 组合根
      worker.py / worker_main.py  # 后台 worker（认领 queued turn、outbox 重试、陈旧恢复）
      conformance_adapter.py   # in-process 一致性适配器（单测辅助）
      http_conformance_adapter.py  # HTTP 黑盒一致性适配器（L4 验收）
    alembic/                   # 迁移 0001–0008
    tests/
  apps/web/                    # React 管理台
    src/{app,features,ui,core}/
  infra/                       # compose / Dockerfile / nginx
  spec/                        # RFC-0000/0001/0002 + conformance 向量与 runner
  docs/adr/                    # 架构决策记录
```

## 分层规则（硬约束）

1. `domain/` 不 import fastapi / sqlalchemy / httpx，只依赖标准库与 pydantic v2 BaseModel（值对象）。
2. `services/` 只依赖 `ports/` 的 Protocol，不直接 import adapters。
3. `api/` 只做入参校验与出参序列化，业务一律调 service。
4. `adapters/` 实现 `ports/`，可替换、可 mock。
5. 组合根 `main.py` 负责装配；路由不读全局可变状态。
6. 所有写操作回到仓储；事务边界在 service（Unit of Work）。
7. 错误：领域抛 `AppError(code, message, status)`，api 层统一渲染 problem+json。

## API 契约（v1）

Base：`/api/v1`

| Method | Path | 说明 |
|---|---|---|
| GET | `/health` | 存活 / 依赖状态，免认证；DB 不可用时返回 503 |
| POST | `/auth/login` | `{password}` → `{token, expires_at}`；同 IP 失败过多返回 429 |
| POST | `/auth/logout` | 注销当前 token |
| GET / POST | `/models` | 模型注册表（扁平，唯一 ID，带 provider） |
| PATCH / DELETE | `/models/{id}` | 局部更新 / 删除 |
| GET / POST | `/providers` | 供应商列表（不回显密钥）/ 新增 |
| PATCH / DELETE | `/providers/{id}` | 局部更新（api_key 留空=不改）/ 删除 |
| GET | `/settings/schema` | 可写字段的元数据（type / default / enum / ge / le） |
| GET / PATCH | `/settings` | 运行参数读取 / 批量更新（服务端校验枚举与范围，写审计） |
| POST / GET | `/sessions` | 创建 / 列出会话 |
| GET | `/sessions/{id}/messages` | `?limit&offset&q`（大小写不敏感搜索） |
| POST | `/sessions/{id}/turns` | 发起一轮：`{text, source?, mode?, async?, external_id?, media?}`；同步返回 turn 视图；`async: true` → `202 {turn_id, state:"queued"}`；未知会话自动创建，回合写入 `messages` 并更新计数 |
| GET | `/turns/{id}` | 单轮摘要（state / gate / delivery / reply_text / trace_id） |
| GET | `/turns/{id}/events` | `?after_seq=N` 事件续读（seq 严格递增） |
| GET | `/turns/{id}/stream` | SSE 事件流（`text/event-stream`，`?after_seq=N` 续读，15s 心跳） |
| GET | `/memos` | `?status=pending|approved|rejected|all` |
| POST | `/memos/{id}/approve` | 可选 `{suggestion}`；只有 approve 才回写人格来源 |
| POST | `/memos/{id}/reject` / `/read` | 拒绝 / 标记已读 |
| GET | `/audit` | `?limit&offset` 变更审计 |
| POST / GET | `/media` | 注册媒体 / 列出（`session_id` 必填，支持 `kind`、`tag`、`include_drill`、`limit`、`offset`） |
| POST | `/media/{id}/tags` | `{tag}` 打标 |
| POST | `/media/{id}/auto-tag` | 按分类规则自动打标 |
| POST | `/inbound/onebot` | OneBot v11 入站 webhook（`Authorization: Bearer <NEWHUMAN_ONEBOT_TOKEN>`）：群/私聊消息 → 自动建会话 → 入队回合（按 `message_id` 幂等） |
| POST | `/inbound/qq_official` | QQ 官方网关入站（`Authorization: Bearer <qq_app_secret>`）：记被动回复 `msg_id` → 建会话 → 入队回合（按 `msg_id` 幂等） |

约定：

- 认证：除 `/health`、`/auth/login`、`/inbound/onebot`（自带 OneBot token）外均需 `Authorization: Bearer <token>`；SSE 仅接受该请求头（不支持 query token）。
- 错误体：`{"detail": str, "error": {"code": str, "message": str, "request_id": str}}`。
- 列表：`{"items": [...], "total": n}`。
- 时间：UTC ISO-8601 字符串。
- 能力声明响应头 `X-PRS-Version: prs=1.0;level=L4` 仅在显式配置 `NEWHUMAN_PRS_LEVEL` 后出现（默认不声明）。

## 一致性（PRS conformance）

```bash
# 验收（仓库根目录；HTTP 黑盒 adapter 驱动真实 FastAPI app）
PYTHON=/path/to/python3.12 python3 v2/spec/conformance/runner.py \
  --adapter "v2/apps/api/http-conformance-adapter.sh" --min-level L4 --verbose
```

- 向量在 `v2/spec/conformance/vectors/core.json`（11 条，覆盖 L0–L4）。
- L4 声明只能由 HTTP 黑盒 adapter + runner 通过，且必须在 CI 中执行（RFC-0001 §9）；
  in-process adapter 仅作单测辅助。
- CI 的 `PRS conformance` job 会运行 runner，并用 echo adapter 做负控自检。

## 质量门（DoD）

- `make check` = ruff + ruff format check + mypy + pytest + eslint + tsc + vitest 全绿。
- 每个路由至少有 1 个 happy path + 1 个错误路径测试。
- 迁移必须可 `upgrade head` / `downgrade -1` 往返（0001–0008 单线）。
- 无明文密钥落库：`api_key` 使用 Fernet 加密（key 来自环境变量，必填且启动期校验）。
- CI：`.github/workflows/v2-ci.yml` — `api`（ruff / format / mypy / pytest）、
  `api against PostgreSQL 16`（真实 PG 方言集成测试）、`PRS conformance`、`web`（lint / test / build）。

## 快速开始

```bash
# 后端（本地）
cd v2/apps/api
python3 -m pip install -e '.[dev]'
PYTHONPATH=src alembic upgrade head
PYTHONPATH=src uvicorn app.main:create_app --factory --port 8000

# 前端（本地，/api 代理到 8000）
cd v2/apps/web && npm install && npm run dev

# 或 Docker Compose（db / migrate / api / worker / web）
cp v2/.env.example v2/.env      # 填 SECRET_KEY / FERNET_KEY / ADMIN_PASSWORD 等
make -C v2 up
```

环境变量见 [v2/.env.example](.env.example)（`NEWHUMAN_` 前缀）与 [infra/README.md](infra/README.md)。
必需项：`NEWHUMAN_SECRET_KEY`、`NEWHUMAN_FERNET_KEY`、`NEWHUMAN_ADMIN_PASSWORD`（无弱默认，缺失即启动失败）。

## 当前能力与边界

已实现：认证与审计、模型注册表、供应商（Fernet 加密）、设置（schema 校验 + 审计）、会话 / 消息读取与搜索、
同步 / 异步回合（状态机 + 租约 fencing + Outbox 重试 + 事件日志 + SSE 续读）、预览（drill）不发布、
Memo 审批回写人格、规则 Gate（注入检测 → refuse + systemic Memo）、人格派生（约束账本 / 命题事实 / 风格样本）、
Scene（own / recalled 端口）、媒体注册与标签（M4/M8）、OneBot / outbox 通道、worker 独立进程与陈旧恢复、
trace_id 贯穿、健康检查与迁移门控。

已知边界：

- **投递渠道在 WebUI「设置」里配置**（存 DB，不再用 `.env` 切换）：`channel`（`outbox` 模拟 / `onebot` / `qq_official`）、`onebot_base_url` / `onebot_token` / `onebot_timeout`、`qq_app_id` / `qq_app_secret`（加密存储、读回脱敏）/ `qq_active_message`。`qq_official` 走 QQ 官方 OpenAPI（被动回复窗口 `msg_id` 由入站写入，每条 5 次/1 小时；无窗口且未开主动消息则明确拒发）。
- 入站：`POST /api/v1/inbound/onebot` 接收 OneBot v11 消息事件（`message_type=group|private`），会话 `id` 取群号 / QQ 号（与出站 OneBot `group_id`/`user_id` 一致）。
- Recall 端口默认返回空列表（未接向量召回实现）。
- `Service` 层同步 IO 已移出事件循环，但对超高吞吐未做压测。
