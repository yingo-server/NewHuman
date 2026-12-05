# NewHuman Dependency Strategy

**Version:** deps-v0.2  
**Date:** 2026-12-05  
**Status:** revised

---

## 1. Principle

Use mature SDKs to reduce handwritten code.

NewHuman should not reimplement protocol details, configuration plumbing, or HTTP clients. It should focus only on:

```text
group runtime
main-session generation
post-processing publication gate
persona authorization
published-memory feedback
```

Everything else should be delegated to established libraries.

---

## 2. Core dependencies

### 2.1 Async runtime and HTTP

```text
httpx
anyio
```

Use `httpx` for HTTP and OpenAI-compatible requests if not using the official `openai` SDK.

Recommendation:

```text
Use the official openai SDK.
Keep httpx only as a transitive/utility dependency.
```

---

### 2.2 OpenAI-compatible API

```text
openai
```

Why:

- official SDK;
- supports custom `base_url`;
- supports chat completions and embeddings;
- stable API surface.

Constraint:

```text
Only OpenAI-compatible APIs are allowed.
```

---

### 2.3 Config validation

```text
pydantic
pydantic-settings
```

Why:

- mature config schema;
- env/YAML validation;
- reduces handwritten validation.

---

### 2.4 YAML config

```text
PyYAML
```

Why:

- simple and stable;
- integrates with `pydantic` validation.

---

### 2.5 Database

```text
sqlalchemy
aiosqlite
alembic
```

Why:

- mature ORM;
- SQLite async support;
- migration tooling;
- avoids hand-maintained SQL.

This replaces the previous `sqlite3 stdlib` decision.

---

### 2.6 Vector / embedding storage

Mature default:

```text
chromadb
```

Why:

- mature embedding store;
- simple local persistence;
- supports metadata filtering;
- mature Python SDK;
- less handwritten vector code than raw SQLite + numpy.

Use `numpy` only if `chromadb` has compatibility issues.

---

## 3. QQ protocol dependencies

### 3.1 QQ v11 / OneBot v11

```text
nonebot2
nonebot-adapter-onebot
```

Why:

- mature event model;
- mature adapter;
- avoids writing WebSocket/protocol code;
- widely used in Chinese bot ecosystem.

Important constraint:

```text
Use NoneBot2 as a protocol/runtime SDK only.
Do not use NoneBot plugin architecture as NewHuman's core architecture.
```

NewHuman receives normalized events from NoneBot and routes them into `GroupRuntime`.

---

### 3.2 QQ official protocol

```text
qq-botpy
```

Why:

- official SDK;
- reduces handwritten protocol code;
- safest path for official protocol support.

---

## 4. Testing

```text
pytest
pytest-asyncio
```

Keep as standard.

---

## 5. Logging

Use stdlib `logging`.

Do not add Loguru unless log volume becomes difficult.

Need redaction for:

```text
password
api_key
token
raw sys_edit prefix
```

---

## 6. WebUI dependencies

Postponed, but when implemented use mature stack:

```text
fastapi
uvicorn
```

Frontend:

```text
native JS
Tailwind
```

No React/Vue in the first WebUI.

---

## 7. CLI

Use:

```text
typer
```

Why:

- mature CLI SDK;
- less handwritten argparse code;
- clean dev commands.

---

## 8. Recommended pyproject

```toml
[project]
dependencies = [
  "openai>=1.0",
  "pydantic>=2.0",
  "pydantic-settings>=2.0",
  "PyYAML>=6.0",
  "sqlalchemy>=2.0",
  "aiosqlite>=0.20",
  "alembic>=1.13",
  "chromadb>=0.5",
  "nonebot2>=2.3",
  "nonebot-adapter-onebot>=2.4",
  "typer>=0.12",
  "anyio>=4.0",
]

[project.optional-dependencies]
official = [
  "qq-botpy>=1.0",
]

web = [
  "fastapi>=0.110",
  "uvicorn>=0.27",
]

dev = [
  "pytest>=8.0",
  "pytest-asyncio>=0.23",
]
```

---

## 9. Final shortlist

Use these mature SDKs:

```text
openai                    LLM / embedding API
nonebot2                  protocol runtime
nonebot-adapter-onebot    QQ v11
qq-botpy                  QQ official protocol
sqlalchemy + aiosqlite    persistence
alembic                   migrations
chromadb                  embedding memory
pydantic + pydantic-settings config
PyYAML                    config files
typer                     CLI
pytest + pytest-asyncio   tests
```

---

## 10. What not to use

Still avoid:

```text
langchain
llama-index
langgraph
autogen
crewai
celery
redis
```

Reasons:

- too much hidden behavior;
- unnecessary orchestration abstraction;
- conflicts with explicit NewHuman state model;
- not needed for the first implementation.

---

## 11. Revised principle

Mature SDKs for infrastructure.  
Explicit NewHuman code for state, authority, and publication semantics.
