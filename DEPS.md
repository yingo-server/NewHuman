# NewHuman Dependency Strategy

**Version:** deps-v0.3  
**Date:** 2026-12-05  
**Status:** framework-grade simplification

---

## 1. Principle

Use mature SDKs and avoid handwritten infrastructure.

NewHuman is not a production distributed system. It is a framework-level bot project comparable in scope to existing Chinese IM bot frameworks. It should be simple enough to run locally or on a small server, but clean enough to avoid the "grass-roots framework" problem.

Use:

```text
mature SDKs for infrastructure
plain Python for NewHuman-specific semantics
CI for tests and artifacts
```

Do not build a custom ecosystem around the project.

---

## 2. Runtime dependencies

### Minimal core

```text
openai
pydantic
pydantic-settings
PyYAML
sqlalchemy
nonebot2
nonebot-adapter-onebot
typer
```

### Rationale

| Library | Role |
|---|---|
| openai | OpenAI-compatible chat and embeddings |
| pydantic | schema and validation |
| pydantic-settings | settings model |
| PyYAML | group config |
| sqlalchemy | SQLite persistence |
| nonebot2 | mature QQ v11 bot runtime |
| nonebot-adapter-onebot | OneBot v11 protocol adapter |
| typer | CLI |

---

## 3. Optional dependencies

```text
qq-botpy              QQ official protocol
chromadb              optional embedding memory
fastapi + uvicorn     optional WebUI
pytest + pytest-asyncio  CI tests
```

No dependency is required for the first closed-loop M1 except the core list.

---

## 4. Database

Use:

```text
SQLite + SQLAlchemy
```

Do not introduce for first version:

```text
alembic
aiosqlite
redis
celery
```

Reason:

- SQLite is enough for framework-level use.
- Alembic and aiosqlite add complexity without visible benefit at this stage.
- SQLAlchemy `create_all` is sufficient for a young framework.

---

## 5. Vector memory

Vector memory is optional.

Default:

```text
No vector database.
```

When needed:

```text
chromadb
```

Chroma is optional because it has heavier native dependencies. It should not block the base framework.

---

## 6. Protocol

Use mature SDKs.

### QQ v11

```text
nonebot2 + nonebot-adapter-onebot
```

### QQ official

```text
qq-botpy
```

Do not handwrite WebSocket, event schemas, or message segment parsing unless the official SDK forces it.

---

## 7. WebUI

Optional and late.

When implemented:

```text
fastapi + uvicorn
native JS
Tailwind style
```

No React/Vue first.

---

## 8. CI

All tests and PDF generation run in CI.

- Dependency resolution: `uv`
- Tests: `pytest`
- PDF: pandoc + LaTeX
- Local repo holds only source, docs, config, tests, and small resources.

---

## 9. Final shortlist

Core:

```text
openai
pydantic
pydantic-settings
PyYAML
sqlalchemy
nonebot2
nonebot-adapter-onebot
typer
```

Optional:

```text
qq-botpy
chromadb
fastapi
uvicorn
pytest
pytest-asyncio
```

Everything else waits.
