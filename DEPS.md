# NewHuman Dependency Strategy

**Version:** deps-v0.4  
**Date:** 2026-12-05  
**Status:** final framework-grade simplification

---

## 1. Principle

Use mature SDKs only where they replace real infrastructure work.  
Keep NewHuman-specific logic explicit and small.

Local repository holds only:

```text
code
docs
config
tests
small resources
```

No dependencies, no virtualenv, no build outputs, no PDFs, no caches.

---

## 2. Core dependencies

```text
openai
pydantic
nonebot2
nonebot-adapter-onebot
typer
```

### Rationale

| Library | Role |
|---|---|
| openai | OpenAI-compatible chat API |
| pydantic | domain models and validation |
| nonebot2 | mature QQ v11 event runtime |
| nonebot-adapter-onebot | OneBot v11 protocol adapter |
| typer | CLI |

---

## 3. Optional dependencies

```text
qq-botpy              QQ official protocol
web                   FastAPI + uvicorn
dev                   pytest + pytest-asyncio
```

Chroma is no longer part of the default design.  
If embedding memory is added later, add it as an optional plugin, not as core.

---

## 4. Storage

Default storage:

```text
JSON file
```

Reason:

```text
enough for a personal framework
easy to inspect
easy to backup
no migration tool
no database server
```

No SQLAlchemy, no Alembic, no Redis.

---

## 5. Protocol

Use mature protocol SDKs.

```text
OneBot v11 default: nonebot2 + nonebot-adapter-onebot
QQ official optional: qq-botpy
```

Do not handwrite protocol transport.

---

## 6. WebUI

Optional:

```text
fastapi + uvicorn
native JS
Tailwind style
```

WebUI manages:

```text
security filter list
locked accounts
group overview
post decisions
main dialogue for editing
```

It is not required for the core loop.

---

## 7. CI

All execution happens in CI:

```text
uv sync
pytest
pandoc PDF build
```

Local environment only stores source.
