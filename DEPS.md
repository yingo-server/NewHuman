# NewHuman Dependency Strategy

**Version:** deps-v0.1  
**Date:** 2026-12-05  
**Status:** proposal

---

## 1. Principle

Use Python only. Keep dependencies small, boring, and replaceable.

NewHuman is not a model-serving project and not a general bot framework. It needs only:

```text
1. async runtime
2. HTTP client for OpenAI-compatible APIs
3. QQ protocol adapters
4. config validation
5. SQLite persistence
6. embeddings
7. testing
```

No heavy agent framework. No web framework in the first version.

---

## 2. Core dependencies

### 2.1 Async runtime

```text
anyio
```

Why:

- async abstraction over asyncio/trio;
- useful if protocol adapters differ;
- small and stable.

Use directly with asyncio is also acceptable, but `anyio` is preferred for adapter portability.

---

### 2.2 OpenAI-compatible API client

```text
openai
```

Why:

- official SDK;
- supports OpenAI-compatible endpoints via `base_url` and `api_key`;
- supports chat completions and embeddings.

Constraint:

```text
Only OpenAI-compatible APIs are allowed.
No custom provider abstraction beyond a thin wrapper.
```

---

### 2.3 Config validation

```text
pydantic
pydantic-settings
```

Why:

- clear config schema;
- validates YAML/env;
- good for group-level runtime config;
- prevents config errors from becoming prompt errors.

---

### 2.4 YAML config

```text
PyYAML
```

Why:

- simple group config files;
- widely used;
- no need for complex config system.

---

### 2.5 SQLite persistence

```text
aiosqlite
```

Why:

- async SQLite access;
- no DB server;
- fits local deployment and auditability.

Alternative if avoiding dependency:

```text
sqlite3 from Python stdlib
```

Recommendation:

```text
Use sqlite3 in M1.
Move to aiosqlite only if async DB contention appears.
```

M1 decision:

```text
sqlite3 stdlib
```

---

### 2.6 Embeddings and vector search

M1:

```text
Do not use a vector database.
```

Store embeddings as BLOB/JSON in SQLite.

Library:

```text
numpy
```

Why:

- cosine similarity is enough;
- no external service;
- fine for thousands of messages;
- transparent and debuggable.

Later:

```text
sqlite-vec
```

Use only if message volume grows and brute-force scan becomes slow.

---

## 3. QQ protocol dependencies

### 3.1 QQ v11

Recommended:

```text
nonebot-adapter-onebot
```

But do not adopt NoneBot core.

Use it only as a protocol-level dependency if necessary:

```text
OneBot v11 event parsing / websocket client
```

If it drags in too much, implement minimal WebSocket + JSON schema manually.

M1 decision:

```text
Use a thin internal adapter.
Do not bind to NoneBot plugin system.
```

### 3.2 QQ official protocol

Use official SDK if available and legally accessible.

Candidate:

```text
qq-botpy
```

Constraint:

```text
One adapter per protocol.
Adapters convert platform events into NewHumanEvent.
No platform-specific logic outside the adapter.
```

---

## 4. Testing

```text
pytest
pytest-asyncio
```

Why:

- standard;
- good for async event loop tests;
- needed for forbidden-edge tests.

---

## 5. Logging

Use Python stdlib:

```text
logging
```

No Loguru in first version.

Need custom redaction for:

```text
password
api_key
token
raw sys_edit prefix
```

---

## 6. Time and IDs

Use stdlib:

```text
datetime
uuid
hashlib
json
```

No extra dependency.

---

## 7. CLI / dev runner

M1:

```text
argparse
```

Later if needed:

```text
typer
```

M1 decision:

```text
argparse
```

---

## 8. WebUI dependencies

Postponed.

When needed:

```text
FastAPI
uvicorn
```

Frontend:

```text
native JS
Tailwind CDN or generated CSS
```

But WebUI is not part of M1.

---

## 9. Recommended pyproject dependencies

For M1:

```toml
[project]
dependencies = [
  "openai>=1.0",
  "pydantic>=2.0",
  "pydantic-settings>=2.0",
  "PyYAML>=6.0",
  "numpy>=1.26",
  "anyio>=4.0",
]

[project.optional-dependencies]
dev = [
  "pytest>=8.0",
  "pytest-asyncio>=0.23",
]
```

Protocol dependencies stay optional:

```toml
[project.optional-dependencies]
v11 = [
  "nonebot-adapter-onebot>=2.4",
]

official = [
  "qq-botpy>=1.0",
]

web = [
  "fastapi>=0.110",
  "uvicorn>=0.27",
]
```

---

## 10. Do not use

First version:

```text
langchain
llama-index
langgraph
autogen
crewai
sqlalchemy
alembic
redis
celery
fastapi
```

Reason:

- too much abstraction;
- too much hidden behavior;
- conflicts with extreme modularization;
- unnecessary for this project.

---

## 11. Final shortlist

For the actual first implementation:

```text
openai
pydantic
pydantic-settings
PyYAML
numpy
anyio
pytest
pytest-asyncio
```

Protocol:

```text
v11: thin internal adapter or nonebot-adapter-onebot only if needed
official: qq-botpy
```

Everything else waits.
