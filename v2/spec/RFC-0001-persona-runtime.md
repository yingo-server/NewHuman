# RFC-0001 — Persona Runtime Specification (PRS)

- 状态：Draft / 征求实现反馈
- 版本：0.1.0
- 适用范围：群聊拟人智能体运行时（生成、治理、投递、人格演化）
- 基础规范：RFC-0000（PGR 第一性原理 P1–P10）
- 参考实现：`v2/`（本仓库）
- 关键词：MUST / MUST NOT / SHOULD / MAY（按 RFC 2119 解释）

---

## 1. 摘要

现有聊天机器人把「模型输出」直接等同于「机器人说出的话」。PRS 定义一套**生成、治理、投递、人格演化彼此分离**的运行模型：

1. **人格不是提示词，而是每轮派生的状态**（PersonaState）。
2. **生成与发布决策分离**：主模型只产出候选句，独立 Gate 决定 pass / replace / refuse。
3. **决策与投递分离**：`pass` 不代表已发出；投递结果（sent / partial / failed）单独记账。
4. **演练与发布分离**：演练进入对话上下文与人格演化，但永不发布。
5. **一次性问题与系统性问题分离**：系统性偏差经 Memo 人工审批后回写人格，one-off 仅由 Gate 润色。
6. **模型与供应商解耦**：模型以全局唯一 ModelRef 引用，解析为 (provider, upstream model)。

PRS 规定术语、不变量、状态机、端口、事件协议与一致性等级，使不同实现可互操作、可用同一套一致性测试验收。

---

## 2. 术语（Normative）

| 术语 | 定义 |
|---|---|
| **Session（会话）** | 一个 bot 在一个群/私聊中的持久上下文边界。并发单位。 |
| **Operator Dialogue** | 操作者与系统关于"这个成员是谁"的对话记录（operator / assistant confirmations / approved system notes）。 |
| **PersonaState** | 某轮派生的不可变状态：约束账本、命题事实、风格正样本、本轮模式、发言人与局面。 |
| **Constraint Ledger** | 对操作者祈使/禁止句的结构化条目集合。新约束覆盖或补充旧约束。 |
| **Propositional Fact** | 关于世界或成员的陈述性事实；模型可依据，不可臆造超出。 |
| **StyleSample** | 该成员真实发出过的正向句子，仅作风格参照。 |
| **Memo** | Gate 判定为系统性问题时生成的待审批条目；批准后写入人格对话，成为 PersonaState 的来源。 |
| **Scene** | 一轮中主生成与 Gate 共享的不可变上下文快照（PersonaState + 近期群聊 + 已发布样本 + 召回 + 最新消息）。 |
| **Turn** | 一次处理单元，拥有唯一 `turn_id` 与状态机。 |
| **Candidate** | 主模型产出的原始候选句（未治理）。 |
| **GateDecision** | Gate 的决策：`pass` / `replace` / `refuse`，附 category / recurrence / reason / memo。 |
| **PublicationIntent** | 由 GateDecision 产生的发布意图（0..3 段）。 |
| **Delivery** | 对 PublicationIntent 的实际投递结果：`sent` / `partial` / `failed` / `draft`，以及每段 attempt。 |
| **Drill** | Web/CLI 侧演练回合：写入 Session 上下文与 Operator Dialogue，永不发布。 |
| **Lease** | 会话级跨进程排他租约，含 owner、expires_at、fencing token。 |
| **Fencing Token** | 单调递增的租约所有权令牌；任何发布前必须校验。 |
| **ModelRef** | 全局唯一模型 ID，解析为 `(provider_id, upstream_model_name)`。 |
| **Fast Path** | 先发布后异步审计的可选模式；必须显式标记 `deferred_audit=true`，且审计只能产生事件/Memo，不能撤回已发消息。 |
| **Recurrence** | `one_off`（一次性）或 `systemic`（会复发/违反显式要求）。 |

---

## 3. 核心命题（Why this is a distinct domain）

PRS 的六个"分离"是规范性要求，不是实现建议：

| # | 分离 | 反例（传统做法） |
|---|---|---|
| S1 | PersonaState ≠ Prompt | 把人格设定当静态 system prompt 拼接 |
| S2 | Generation ≠ Gate | 模型输出直接发送，后置过滤只做兜底 |
| S3 | Decision ≠ Delivery | `approved=true` 就当作已发送 |
| S4 | Drill ≠ Publish | 演练直接走正式发送通道或直接写线上上下文 |
| S5 | One-off ≠ Systemic | 所有问题都用同一套改写，或所有问题都写人格 |
| S6 | ModelRef ≠ Provider | 配置里同时填 model 与 provider，迁移时成对修改 |

任何标称 PRS 的实现 MUST 支持 S1–S6 的语义；具体协议可映射到既有系统。

---

## 4. 不变量（MUST）

- **I1 Persona 派生性**：每轮 MUST 从 Operator Dialogue 派生 PersonaState；MUST NOT 仅使用静态提示词。
- **I2 Scene 一致性**：同一 Turn 的生成与 Gate MUST 使用同一份 Scene 快照（同一 PersonaState、同一上下文、同一最新消息）。
- **I3 无未治理发布**：任何对外发布 MUST 有对应的 GateDecision。仅两种例外：
  - `deferred_audit=true` 的 Fast Path：发布后 MUST 产生审计事件，且 MUST 在 Turn 上记录 `gate=deferred`；
  - 系统级命令（如 `/help`）SHOULD 在协议中显式标记为 `command`，不得伪装为普通对话。
- **I4 决策与投递分离**：GateDecision=`pass` MUST NOT 被记录为已发送；Delivery 结果独立记录，状态由实际投递段数决定。
- **I5 部分投递**：当 Intent 含 N 段而仅 k 段成功（0<k<N）时，Delivery MUST 为 `partial`，MUST 仅将实际投递文本写入索引与上下文。
- **I6 演练语义**：Drill MUST NOT 调用任何发布通道；MUST 将演练文本以可识别标记（如 `[演练]`）写入上下文与人格对话；MUST 不参与真实成员统计。
- **I7 租约与围栏**：同一 Session 同一时刻 MUST 仅有一个 Turn 处于生成/治理阶段（Lease 排他）。任何发布前 MUST 校验 Fencing Token 仍有效；失效 MUST 放弃发布并记录事件。
- **I8 幂等**：来自外部平台的入站消息 MUST 以 `(scope, external_id)` 去重；重复投递 MUST 返回 duplicate 且不产生副作用。
- **I9 可追溯**：每个 Turn MUST 可追溯：输入批次、PersonaState、候选、GateDecision、PublicationIntent、Delivery attempts、token 用量。
- **I10 模型引用**：所有模型字段 MUST 接受 ModelRef；解析 MUST 通过注册表完成；未注册的普通名称 MAY 按兼容规则回退为 `(默认 provider, 原名称)`。
- **I11 系统性问题回写**：`recurrence=systemic` 的 GateDecision MUST 产生 Memo；Memo MUST 经人工 approve 后才可写入 Operator Dialogue（从而影响后续 PersonaState）；reject MUST 不产生写入。
- **I12 风格样本来源**：StyleSample 仅来自真实成功投递的成员发言；`refused`、`failed`、`draft`、演练文本 MUST NOT 成为 StyleSample。

---

## 5. 状态机

### 5.1 Turn

```
queued ──claim──▶ generating ──candidate──▶ gating
   │                  │                        │
   │                  └─no_candidate─▶ refused  │
   │                                           ├─pass/replace─▶ publishing
   │                                           └─refuse───────▶ refused
   ▼                                           ▼
 cancelled                              publishing ──▶ delivered | partial | failed
```

- 允许迁移 MUST 记录事件 `turn.state_changed{from,to,reason,seq}`。
- `refused` MUST 携带 reason 与 category。
- `delivered` 仅当 Intent 全部段成功；`partial` 当 0<k<N；`failed` 当 k=0。
- Fast Path：`generating → publishing` 后记录 `gate=deferred`，异步审计结束补 `audit` 事件，不得改变已发生的 Delivery。

### 5.2 GateDecision

- `decision ∈ {pass, replace, refuse}`
- `category ∈ {normal, identity, injection, off_topic, not_speakable}`
- `recurrence ∈ {one_off, systemic}`
- 约束：`replace` 或 `refuse` 且 `category=injection` MUST 允许即时替换；`normal + one_off + replace` SHOULD 降级为 `pass`（不因小问题阻断回复）。
- `systemic` MUST 携带 `memo` 文本；否则视为协议违规。

### 5.3 Memo

```
pending ──approve──▶ approved ──(append to Operator Dialogue)──▶ applied
   └────reject────▶ rejected
```

- `read` 是独立的布尔标记，不改变状态。
- `approve` 后 MUST 在 Operator Dialogue 追加 system/operator 条目；`reject` MUST 不追加。

### 5.4 Delivery / Outbox

```
pending ─▶ attempting ─▶ sent | partial | failed
                │
                └─ retryable error ─▶ pending (attempts+1, next_at 退避)
```

- 每条 outbox 行 MUST 含：`turn_id, segment_index, segment_count, text, status, attempts, next_at, last_error`。
- 非 retryable 错误 MUST 直接 `failed`。
- 重试 MUST 幂等（同一 turn + segment 不重复发送给已成功的片段）。

### 5.5 Lease

- `session_leases(session_id PK, owner, expires_at, fencing)`。
- `acquire` MUST 原子；持有者 MUST 在 TTL/2 前续期（heartbeat）。
- `fencing` MUST 单调递增；每次发布前 MUST 校验 `(owner, fencing)`。
- 过期租约 MAY 被新 owner 抢占，旧 owner 的任何后续发布 MUST 因 fencing 失败。

---

## 6. 平面与端口

```
Persona Plane     derive(OperatorDialogue) → PersonaState
Scene Plane       build(Turn, PersonaState, Memory) → Scene (immutable)
Turn Plane        state machine + Lease
Gate Plane        audit(Candidate, Scene) → GateDecision
Delivery Plane    outbox + channel adapters
Memory Plane      vector recall + published samples + stats
Governance Plane  Memo, Audit, Settings, ModelRegistry
```

规范端口（实现语言无关）：

- `PersonaDeriver.derive(dialogue) -> PersonaState`
- `SceneBuilder.build(turn_input, persona, memory) -> Scene`
- `Gate.audit(candidate, scene) -> GateDecision`
- `LeaseManager.acquire/renew/release/verify(session_id, owner, fencing)`
- `Outbox.enqueue(intent) / deliver(next_at)`
- `Channel.send(session_id, text) -> DeliveryAck | Error`
- `ModelResolver.resolve(ref) -> (provider_id, upstream_name)`
- `MemoStore.create/approve/reject/read`
- `EventLog.append(turn_id, event) / read(after_seq)`

---

## 7. 事件与流协议

每 Turn 事件 MUST 追加到有序日志（`turn_events(turn_id, seq, ts, type, payload)`），至少包含：

```
turn.queued
turn.state_changed
persona.derived        {constraints, facts, style_samples, mode}
llm.requested          {model_ref, resolved_provider, resolved_model}
llm.responded          {usage, duration_ms}
gate.decided           {decision, category, recurrence, reason}
outbox.enqueued        {segments}
delivery.attempted     {segment_index, ok, error?}
delivery.settled       {status: sent|partial|failed}
memo.created           {memo_id}
memory.indexed         {message_id}
turn.completed
```

- SSE/WebSocket 订阅 MUST 支持 `after_seq` 续读；断线重连不得丢事件。
- 客户端 MUST 以 `seq` 去重并按序渲染。

---

### 7.1 HTTP 绑定（参考）

- 同步回合：`POST /api/v1/sessions/{session_id}/turns`（`async=false`），返回终态摘要。
- 异步入队：同端点 `async=true` → `202 {"turn_id","state":"queued"}`，只写 `turn.queued` 事件，不调用 LLM。
- Worker：原子认领 `queued → generating`；同一 turn 只能被一个 worker 处理；处理异常 MUST 落为 `failed` 并写事件，循环不得退出。
- 事件续读：`GET /api/v1/turns/{turn_id}/stream?after_seq=N`（`text/event-stream`，每条 `data: {seq,ts,type,payload}`，终态后结束，心跳注释）；同时 MUST 提供 JSON 形式 `GET /api/v1/turns/{turn_id}/events?after_seq=N`。
- 认证：Bearer。SSE MUST 仅用 `Authorization` 头；MUST NOT 在查询串里传 token（会被代理访问日志、浏览器历史与 Referer 泄露）。

## 8. 数据形状（最小字段集）

- **PersonaState**：`constraints[]`, `facts[]`, `style_samples[]`（≤3，仅正样本）, `mode`, `sender`, `situation[]`, `derived_at`, `source_revision`。
- **Scene**：`persona`, `recent[]`（已按最新消息去重）, `own[]`（本 bot 已发布样本）, `recalled[]`（向量召回结果）, `latest[]`（最新消息快照）。
- **Turn**：`turn_id`, `session_id`, `bot_id`, `source ∈ {qq, web, cli}`, `mode`, `state`, `gate`, `delivery`, `trace_id`（贯穿请求/LLM/Gate/投递的可追踪标识；v2 落点为 `X-Request-ID`）。
- **GateDecision**：`decision`, `final_text`, `category`, `recurrence`, `reason`, `memo`, `usage`。
- **OutboxItem**：`id`, `turn_id`, `session_id`, `segment_index`, `segment_count`, `text`, `status`, `attempts`, `next_at`, `last_error`。
- **Memo**：`id`, `session_id`, `turn_id`, `category`, `reason`, `suggestion`, `status`, `read`, `created_at`, `resolved_at`。

---

## 9. 一致性等级（Conformance Levels）

| 等级 | 必须满足 | 说明 |
|---|---|---|
| **L0 基础** | S1, I1, I10 | 人格派生 + 模型注册表 |
| **L1 治理** | L0 + S2, S5, I2, I3, I11 | 生成/门禁分离 + Memo 回路 |
| **L2 投递** | L1 + S3, I4, I5, I9 | 决策/投递分离 + partial + 可追溯 |
| **L3 并发** | L2 + S4, S6, I6, I7, I8 | 演练、租约、fencing、幂等 |
| **L4 完整** | L3 + I12 + 事件流续读 + 管理面审计 | 可观测、可恢复、可运营 |

一致性测试 MUST 以黑盒协议向量运行，不依赖实现内部结构。参考测试向量位于 `v2/spec/conformance/`。

**L4 声明 MUST 由 HTTP adapter（`apps/api/http-conformance-adapter.sh`，经 `httpx.ASGITransport` 驱动真实 `create_app()`）+ `runner.py --min-level L4` 全部通过，且该执行 MUST 在 CI 中运行。** in-process adapter（内存 fakes）仅可用作单测辅助，**MUST NOT** 用于 L4 声明或对外等级宣称。CI 失败（任一向量 FAIL）时 MUST NOT 标注 `prs=1.0;level=L4`。

---

## 10. 版本与兼容

- 规范版本遵循 SemVer；破坏性变更提升主版本。
- 实现 MUST 通过 `X-PRS-Version` 或等效能力声明暴露支持等级（如 `prs=1.0;level=L3`）。
- 事件类型只增不改；删除或改语义 MUST 提升主版本。

---

## 11. 不在本规范范围

- 具体 LLM 供应商与提示词文本。
- UI 设计。
- 渠道协议细节（QQ/OneBot 等由 Channel Adapter 定义）。

---

## 12. 参考实现映射（v2）

| 规范概念 | v2 落点 |
|---|---|
| PersonaDeriver | `domain/persona.py`（约束账本 / 命题事实 / 风格样本） |
| Gate | `domain/gate.py`（规则 Gate + 注入检测）+ `services/turns.py` |
| Turn 状态机 | `domain/turn.py` + `services/turns.py` |
| Scene（own / recalled） | `domain/recall.py` + `ports/generation.py`（`RecallPort`） |
| Lease / Fencing | `infra/lease.py` 语义 → `adapters/db/turn_repositories.py` + `services/turns.py` 心跳 |
| Outbox / Dispatcher | `services/dispatcher.py` + `adapters/channel/`（outbox / onebot） |
| ModelResolver | `services/models.py` + `services/registry.py` |
| Memo / Audit | `services/memos.py` / `services/registry.py` · `services/settings.py` |
| 事件流 | `turn_events` + `GET /turns/{id}/events` + `GET /turns/{id}/stream` |
| 异步队列 / Worker | `worker.py` / `worker_main.py`（认领、陈旧恢复、outbox 重试） |
| 媒体（RFC-0002） | `domain/media.py` + `services/media.py` + `adapters/db/media_repository.py` |

# 参考实现必须通过 HTTP adapter + runner 的 L4 一致性测试向量（CI 中执行），方可标注 "PRS 1.0 L4"。
