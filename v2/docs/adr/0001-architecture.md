# ADR 0001 — v2 架构与分层

- 状态：已接受
- 日期：2026-12-13
- 范围：`v2/`

## 背景

v1 在快速迭代中通过大量点状修补维持，出现了"落账逻辑重复、跨进程写锁不完整、入口层持续膨胀"等结构性问题。
v2 从零重写，目标是**出厂即高标准**，用结构约束替代人肉纪律。

## 决策

### 1. 六边形 / Clean Architecture，单进程四层

```
domain/      纯领域：值对象、枚举、规则。无 IO、无框架。
ports/       端口：Protocol 定义仓储/LLM/发送/时钟。
adapters/    适配器：SQLAlchemy 仓储、OpenAI 客户端、QQ 发送。
services/    用例：只依赖 ports，编排事务。
api/         入口：仅校验与序列化。
main.py      组合根：装配上述，不散落全局单例。
```

规则用静态检查兜底（import-linter 或 ruff 的自定义约束后续加入）：
`domain` 不得 import `fastapi/sqlalchemy/httpx`；`services` 不得 import `adapters`。

### 2. 单一写路径

所有持久化写入经过 Repository；事务边界在 service（Unit of Work）。
不在路由或脚本里直接 `session.commit()` 拼写业务。

### 3. 契约先行

OpenAPI 3.1 是前后端唯一契约；错误统一 `problem+json`：
`{detail, error:{code,message,request_id}}`。
前端类型由契约派生（后续接 openapi-typescript）。

### 4. 认证

单管理员模型：环境变量口令（argon2 校验）+ 数据库存 token 的 sha256 与过期时间。
除 `/health`、`/auth/login` 外一律 Bearer 保护；写操作无"空口令放行"分支。

### 5. 密钥

供应商 api_key 使用 Fernet 加密存库，`FERNET_KEY` 仅来自环境；任何读接口不回显密钥。
日志与错误体不得包含密钥或原始异常堆栈。

### 6. 数据库

PostgreSQL 16 生产；测试用 SQLite（aiosqlite）。ORM 与迁移（Alembic）只维护一套。
迁移必须可 upgrade/downgrade 往返。

### 7. 前端

React 19 + TypeScript strict + TanStack Query（服务端状态）+ Zustand（仅会话态）。
组件分 `ui/`（无业务）与 `features/`（按域）；所有异步态必须覆盖 loading/empty/error。

## 后果

- 初期文件更多、样板略多；换来边界清晰、可测试、可替换。
- 任何"捷径"（路由里写业务、适配器直连）视为缺陷，代码评审拒绝。

## 不采用

- 微服务 / 消息队列：当前规模无收益。
- ORM 之外再包一层 DTO：过度设计。
- 重型 UI 框架：管理台规模不需要。

## 实现状态（截至当前）

- 分层 import 约束已由约定执行，尚未接入 import-linter 自动化（`services/models.py` 的密钥读取
  已下沉到 `ProviderRepository.encrypted_key`）。
- OpenAPI 由 FastAPI 自动产出；前端类型仍手写于 `apps/web/src/core/types.ts`，未接 codegen。
- 前端无第三方组件库，全为 `ui/` 下手写组件 + `clsx` + `lucide-react`。
- 契约一致性由 `spec/conformance/` 的 HTTP 黑盒 runner 在 CI 中执行（L0–L4，11 条向量）。
