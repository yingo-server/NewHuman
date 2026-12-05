# NewHuman Project Plan

**Version:** plan-v0.1  
**Date:** 2026-12-05  
**Scope:** implementation only. The theoretical argument is maintained in `start.md`.

---

## 1. Project Definition

NewHuman is a group-scoped persona runtime placed between a QQ protocol layer and an LLM. Its purpose is to make bot behavior in Chinese IM group chats more useful, efficient, and stable than a conventional static-prompt bot.

The implementation has two strategic directions:

1. **Extreme modularization**: define clean module boundaries and single-responsibility interfaces.
2. **Deep integration**: connect modules through controlled feedback edges so the system behaves as one evolving persona rather than a pipeline.

The execution order is:

```text
Extreme modularization first.
Deep integration second.
```

---

## 2. Core Invariants

These rules are not negotiable in the first implementation.

```text
1. The main session never publishes directly.
2. The post-processor is the only publication gate.
3. Persona changes require operator authorization.
4. Only published text is written to memory.
5. Each group runtime is isolated.
```

---

## 3. Module Map

### 3.1 Protocol layer

**Verb:** receive / send.

Responsibilities:

- Receive QQ official protocol or v11 group events.
- Extract group ID, sender ID, timestamp, @ metadata, and message text.
- Send only post-approved text.

Completion criteria:

- A group message is routed to the correct group runtime.
- No code path exists from the main session to QQ send.

---

### 3.2 Router

**Verb:** route.

Responsibilities:

- Parse privileged prefixes such as `(sys_edit, passwd-...)` and `(chat_mode)`.
- Strip prefixes before any LLM context is built.
- Route the event to a group runtime.

Completion criteria:

- Password never enters LLM context or logs.
- Prefixes cannot be injected by ordinary group messages.

---

### 3.3 Session store

**Verb:** preserve.

Responsibilities:

- Maintain main-session state per group.
- Maintain post-session state per group.
- Store message ordering and turn IDs.

Completion criteria:

- Group A state is invisible to group B.
- Session state survives process restart.

---

### 3.4 Persona manager

**Verb:** define / version.

Responsibilities:

- Store persona schema.
- Create persona versions.
- Compute persona diffs.
- Record authorization metadata.

Completion criteria:

- Every persona change has a version and diff.
- Group messages cannot create persona versions.

---

### 3.5 Context assembler

**Verb:** assemble.

Responsibilities:

- Collect recent raw group messages.
- Collect the bot's recent published messages.
- Collect derived state.
- Collect active corrections.
- Collect retrieved memory.

Completion criteria:

- The bot's own published history appears as a separate block.
- Raw group messages are not replaced by summaries.

---

### 3.6 State derivator

**Verb:** compute.

Responsibilities:

- Compute mood, patience, speaking streak, last message shape, mention status, and recent openings.

Completion criteria:

- Three consecutive bot replies produce `streak = 3`.
- Recent openings are computed deterministically from published text only.

---

### 3.7 Retriever

**Verb:** recall.

Responsibilities:

- Embed and retrieve published messages.
- Retrieve correction logs with higher priority.
- Separate self-history retrieval from group-history retrieval.

Completion criteria:

- Correction logs have higher retrieval priority than ordinary group messages.
- Drafts and refused texts are not retrievable.

---

### 3.8 Generator

**Verb:** generate.

Responsibilities:

- Call LLM with main-session context.
- Produce simulated dialogue material.
- Output candidate lines in a stable format.

Completion criteria:

- Generator has no send capability.
- Output is marked untrusted.

---

### 3.9 Extractor

**Verb:** extract.

Responsibilities:

- Deterministically extract the candidate line from generated material.
- Treat extraction failure as silence.

Completion criteria:

- Block labels, state fields, and annotations are removed.
- Extraction does not invoke an LLM.

---

### 3.10 Post-processor

**Verb:** audit.

Responsibilities:

- Compare persona versions.
- Check authorization.
- Remove director traces.
- Remove AI patterns.
- Screen injection.
- Check repetition against recent published text.
- Decide PASS or REFUSE.

Completion criteria:

- Output is limited to PASS or REFUSE.
- REFUSE reason is written back to the main session only.
- Post-processor cannot modify persona.

---

### 3.11 Publisher

**Verb:** publish.

Responsibilities:

- Send PASS text through the protocol layer.
- Record publication event.

Completion criteria:

- Publisher receives input only from the post-processor path.
- No REFUSE text reaches the publisher.

---

### 3.12 Memory writer

**Verb:** write back.

Responsibilities:

- Write published text to `own_final_history`.
- Update embedding index.
- Update voice statistics.

Completion criteria:

- Published count equals memory write count.
- Drafts and refused texts are absent from memory.

---

### 3.13 Config and WebUI

**Verb:** configure / display.

Responsibilities:

- Pure WebUI in Tailwind style with native JavaScript.
- Configure model, protocol, group runtime, and persona settings.
- Show main dialogue, post-processing decisions, memory retrieval, and logs.
- Support replay of a group message.

Completion criteria:

- No code edit is required for normal configuration.
- Password fields are masked.
- A full message trace is visible from input to publication.

---

## 4. Allowed Feedback Edges

```text
published text -> memory -> retriever -> context -> generator
published text -> state derivator -> context
sys_edit -> persona -> context
correction log -> active rules -> context and post-processor
post REFUSE reason -> main session
```

---

## 5. Forbidden Feedback Edges

```text
group message -> persona
main draft -> memory
post REFUSE -> persona
post REFUSE -> publisher
group message -> active rules
main session -> QQ send
```

Each forbidden edge must have an automated test.

---

## 6. Storage Tables

Minimum SQLite tables:

```text
groups
messages_raw
messages_published
persona_versions
persona_diffs
auth_log
active_rules
corrections
embeddings_meta
post_decisions
config
```

---

## 7. Milestones

### M1: Minimal closed loop

Goal: receive group message, generate draft, extract candidate, post-process, publish.

Includes:

- protocol layer
- router
- group runtime skeleton
- main session
- extractor
- post-processor
- publisher
- minimal storage

Success criterion:

```text
group message -> PASS final text -> QQ send
```

---

### M2: Persona authorization

Goal: operator can change persona; group users cannot.

Includes:

- persona schema
- versioning
- diffs
- authorization log
- injection REFUSE test

Success criteria:

```text
authorized change -> PASS
unauthorized change -> REFUSE
```

---

### M3: Context and memory

Goal: bot can continue its own published history.

Includes:

- published self-history block
- embedding index
- correction-log retrieval
- state derivator

Success criteria:

```text
own previous message appears in context
draft and refused text do not appear in memory
```

---

### M4: WebUI

Goal: configure and debug without code changes.

Includes:

- persona chat editor
- main-session replay
- post-processor audit view
- memory search
- logs

Success criterion:

```text
one group message can be replayed and traced end to end
```

---

### M5: Verification suite

Goal: make stability measurable.

Tests:

- 10 unauthorized injections, 100% REFUSE.
- 10 authorized changes, 100% PASS.
- 20 normal drafts, at most 5 materially modified.
- 20 published messages, opening repetition below 20%.
- Length standard deviation above 8 characters.
- At least three sentence-ending forms.

---

### M6: Deployment hardening

Goal: long-term operation.

Includes:

- service deployment
- secret removal from Git remote
- log redaction
- online data collection
- empirical update of paper thresholds

---

## 8. Non-Goals for the First Version

```text
Do not rewrite the QQ protocol stack.
Do not train a model.
Do not share one main session across groups.
Do not write drafts to memory.
Do not let the post-processor modify persona.
Do not let group messages modify persona.
Do not add proactive messaging.
Do not add direct messages to specified users.
```

---

## 9. Immediate Next Step

Start with M1 only.

The first code artifact should be:

```text
src/protocol.py
src/router.py
src/runtime.py
src/main_session.py
src/extractor.py
src/post_processor.py
src/publisher.py
src/store.py
tests/test_m1_loop.py
```

Do not build WebUI before M1 passes.
