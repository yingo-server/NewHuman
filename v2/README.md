# NewHuman v2

从零重写的新一代版本。目标：**出厂即高标准**，不继承旧版的临时修补。
旧版仍在 `src/`、`web-src/`，本目录完全独立，不影响现网服务。

## 技术栈（不妥协）

| 层 | 选型 |
|---|---|
| API | Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2.0 (async) · Alembic |
| 数据库 | PostgreSQL 16（生产）· SQLite+aiosqlite（测试），同一套 ORM/迁移 |
| 认证 | Bearer session token（HttpOnly cookie 可选）· argon2 口令哈希 |
| 可观测 | structlog 结构化日志 · X-Request-ID 贯穿 · problem+json 错误 |
| 前端 | React 19 · Vite · TypeScript strict · TanStack Query · Zustand · Tailwind 4（ui 组件手写，无第三方组件库） |
| 契约 | FastAPI 自动产出 OpenAPI 3.1；前端类型手写于 `src/core/types.ts`（尚未接 codegen） |
| 质量 | ruff（check + format）+ mypy strict + eslint + pytest + vitest |
| 交付 | Docker Compose（db/migrate/api/worker/web）· GitHub Actions（`.github/workflows/v2-ci.yml`）· Makefile |

## 规范

- 基础原则：[v2/spec/RFC-0000-principles.md](spec/RFC-0000-principles.md)（Persona Governance Runtime，PGR；第一性原理 P1–P10）
- 协议规范：[v2/spec/RFC-0001-persona-runtime.md](spec/RFC-0001-persona-runtime.md)（Persona Runtime Specification，PRS）
- 媒体扩展：[v2/spec/RFC-0002-media-stickers.md](spec/RFC-0002-media-stickers.md)（图片读取 / 表情包整理，Media Profile M0–M3）
- 一致性测试向量：[v2/spec/conformance/](spec/conformance/)

PRS 定义「生成 / 治理 / 投递 / 人格演化」分离的群聊拟人运行时模型。v2 是参考实现，目标通过 L4 一致性。

## 目录

```
v2/
  apps/api/            # FastAPI 服务（src layout）
    src/app/
      core/            # 配置、日志、错误、安全、DB
      domain/          # 纯领域模型（无 IO）
      ports/           # 端口协议（Protocol）
      adapters/        # 端口实现（SQLAlchemy 仓储、LLM、发送）
      services/        # 用例编排
      api/v1/          # 薄路由
      main.py          # 组合根
    alembic/
    tests/
  apps/web/            # React 管理台
    src/{app,features,ui,core}/
  infra/               # compose / Dockerfile / nginx
```

## 分层规则（硬约束）

1. `domain/` 不 import fastapi/sqlalchemy/httpx，只依赖标准库与 pydantic v2 的 BaseModel（值对象）。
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
| GET | `/health` | 存活/依赖状态，免认证 |
| POST | `/auth/login` | `{password}` → `{token, expires_at}` |
| POST | `/auth/logout` | 注销当前 token |
| GET | `/models` | 模型注册表列表（扁平，带 provider） |
| POST | `/models` | `{id?, name, provider_id, label?, context_window?}` |
| PATCH | `/models/{id}` | 局部更新 |
| DELETE | `/models/{id}` | 删除 |
| GET | `/providers` | 供应商列表（不回显密钥） |
| POST | `/providers` | `{id?, name, base_url, api_key, kind?}` |
| PATCH | `/providers/{id}` | 局部更新（api_key 留空=不改） |
| DELETE | `/providers/{id}` | 删除 |
| GET | `/settings` | 运行参数（分页/分组由前端处理） |
| PATCH | `/settings` | 批量更新，服务端校验枚举/范围 |
| GET | `/sessions` | 会话列表 |
| GET | `/sessions/{id}/messages` | `?limit&offset&q` |
| POST | `/sessions/{id}/turns` | SSE 流式一轮（后续阶段） |
| GET | `/memos` / POST `/memos/{id}/approve|reject` | 备忘（后续阶段） |
| GET | `/audit` | 变更审计 |

约定：
- 认证：除 `/health`、`/auth/login` 外均需 `Authorization: Bearer <token>`。
- 错误体：`{"detail": str, "error": {"code": str, "message": str, "request_id": str}}`。
- 列表：`{"items": [...], "total": n}`。
- 时间：UTC ISO-8601 字符串。

## 质量门（DoD）

- `make check` = ruff + format check + mypy + pytest + tsc + eslint + vitest 全绿。
- 每个路由至少有 1 个 happy path + 1 个错误路径测试。
- 迁移必须可 `upgrade head` / `downgrade -1` 往返。
- 无明文密钥落库：api_key 使用 Fernet 加密（key 来自环境变量）。

## 阶段

- **P0**：骨架 + DB + 认证 + 模型/供应商 CRUD + 前端登录/模型页 + CI。
- **P1**：设置、会话/消息读取、审计。
- **P2**：SSE 回合、人格、备忘、调度。
- **P3**：部署、可观测、压测。
