# RFC-0000 — Persona Governance Runtime: Foundational Principles

- 状态：Normative（基础规范，所有 PRS 文档与实现 MUST 遵守）
- 版本：0.1.0
- 关系：RFC-0001 (PRS) 定义协议；本文件定义**品类、第一性原理与不可妥协的边界**
- 关键词：MUST / MUST NOT / SHOULD / MAY（RFC 2119）

---

## 0. 品类定义（Normative）

**Persona Governance Runtime（PGR，人格治理运行时）**：一类把「人格」视为**受治理、可派生、可审计的一等运行时对象**的系统。它与"聊天机器人 / Agent 框架 / 审核网关"的根本差别在于：

- 人格不是提示词文本，而是每轮从受治理的来源对话**派生**出的不可变状态；
- 生成与判定分离，判定与投递分离，演练与发布分离，一次性问题与系统性问题分离；
- 人格的唯一合法演化路径是：Gate 判定 systemic → 生成 Memo → 人工 approve → 追加来源对话 → 下轮重新派生。

PRS（RFC-0001）是 PGR 的协议规范。任何实现若声称支持 PGR，MUST 同时满足 RFC-0001 的全部 MUST 条款。

---

## 1. 第一性原理（P1–P10，Normative）

| # | 原理 | 规范表述 | 反模式（出现即不成立） |
|---|---|---|---|
| **P1** | 人格是派生的，不是就地编辑的 | PersonaState MUST 每轮从来源对话（Operator Dialogue）派生；PersonaState 本身 MUST NOT 被直接写入。 | 直接编辑 persona 字段/prompt 字符串改人格；派生结果被缓存跨轮复用。 |
| **P2** | 同一场景，两个读者 | 同一 Turn 的生成与 Gate MUST 读取**同一份不可变 Scene 快照**（同一 PersonaState、同一上下文、同一最新消息）。 | 生成用一套上下文，门禁用另一套；门禁看不到生成时看到的人设。 |
| **P3** | 无未治理的发布 | 任何对外内容 MUST 有对应 GateDecision。唯一例外：显式标记的 Fast Path（`gate=deferred`）与系统命令（`kind=command`）。 | 候选句直接发送；"过滤器"只做事后抽检却声称已治理。 |
| **P4** | 判定不是投递 | GateDecision 与 Delivery 记录 MUST 分离；`pass` MUST NOT 蕴含已发送。 | `approved=true` 就写"已发送"；投递失败仍记为成功。 |
| **P5** | 发布是副作用，不是返回值 | 发布意图 MUST 先落为 Outbox/Intent，再由投递器执行并结算（sent/partial/failed）；重试 MUST 幂等。 | 函数里 `send()` 返回 True 就当完成；重试导致重复发送。 |
| **P6** | 演练是一等公民 | Drill MUST NOT 触发任何发布通道；MUST 以可识别标记进入上下文与来源对话；MUST NOT 被计为真实成员发言或风格样本。 | 演练复用正式发送路径；演练污染统计/人格样本。 |
| **P7** | 只有系统性问题进入人格，且必须经人 | `recurrence=systemic` 的判定 MUST 产生 Memo；Memo 只有经人工 approve 后才可追加到来源对话；reject MUST NOT 改变人格。one-off 只由 Gate 处理。 | 模型自动改人格；所有小问题都写进人格；Memo 自动通过。 |
| **P8** | 模型是能力，不是供应商 | 模型 MUST 以全局唯一 ModelRef 引用，由注册表解析为 (provider, upstream model)；能力声明 MUST 可查询。 | 配置里同时填 model 与 provider；迁移供应商要成对改配置。 |
| **P9** | 一切皆可追溯 | 每个 Turn MUST 产生有序事件日志（至少 RFC-0001 §7 所列事件），可回放、可续读（after_seq）。 | 只靠日志文本排查；断线后事件丢失。 |
| **P10** | 围栏是强制的 | 任何发布前 MUST 校验会话租约与 fencing token；租约失效 MUST 放弃发布并记录。 | 仅在任务开始时检查一次；超时后旧 worker 仍能发。 |

> P1–P10 是判据，不是口号。违反任意一条，实现 MUST NOT 标注 "PRS / PGR"。

---

## 2. 边界判据（Conformance Boundary）

一个实现**不是** PGR/PRS，若出现以下任一行为：

1. 模型输出未经 GateDecision 到达渠道（Fast Path 未标记不算）。
2. 人格可被直接编辑而不经过来源对话与派生。
3. `pass` 等同于"已发送"，或投递结果与决策混记。
4. 演练可以触发真实渠道发布。
5. 系统性问题不经人工审批即回写人格。
6. 同一会话可被两个无围栏的写入者同时生成/发布。
7. 模型引用与供应商耦合，无法独立解析。
8. Turn 无事件日志或不可续读。

这些是"一票否决"项，与功能多少无关。

---

## 3. 架构公理（Reference Architecture）

```
Persona Plane  ── derive(Dialogue) → PersonaState (immutable)
Scene Plane    ── build(Turn, PersonaState, Memory) → Scene (immutable, shared)
Turn Plane     ── state machine + Lease/Fencing
Gate Plane     ── audit(Candidate, Scene) → GateDecision
Delivery Plane ── Outbox → Channel → Delivery(settled)
Memory Plane   ── recall + published samples + stats
Governance     ── Memo / Audit / ModelRegistry / Settings
```

三条结构性公理：

- **A1 不可变快照**：PersonaState 与 Scene 都是不可变值对象；下游只读。
- **A2 事件溯源**：Turn 的事实以事件日志为准，状态可重建。
- **A3 端口隔离**：领域不依赖框架/数据库/渠道；一切 IO 经端口注入。

---

## 4. 什么不是本规范（Non-Goals）

- 不是 Agent 工具调用框架；不规定 tool use。
- 不是提示词模板库；不规定提示词文本。
- 不是内容审核 API；Gate 是发布治理，不是通用审核服务。
- 不是 UI 套件、不是部署方案。
- 不规定具体 LLM 供应商或模型。

---

## 5. 与既有品类的关系（Positioning）

| 品类 | 优化目标 | 与 PGR 的差异 |
|---|---|---|
| Prompt/Persona 模板 | 提示词复用 | 没有人格派生、没有演化治理、没有发布判定 |
| Agent 框架（工具/编排） | 任务完成 | 以工具调用为中心；输出即结果，无独立 Gate 与投递语义 |
| 内容审核/护栏 | 拦截风险 | 只有"放/拦"，没有 gate 决策类别、Memo 回路、投递结算 |
| 聊天平台/机器人框架 | 消息路由 | 消息即发送；无 PersonaState、无租约围栏、无 systemic 回写 |
| **PGR / PRS** | **受治理的人格与发布** | 六分离 + 十二条不变量 + 一致性等级 |

---

## 6. 如何让标准后无来者（Durability Rules）

标准不靠宣传，靠**可执行、可验证、可移植**：

1. **最小核心 + 扩展**：核心只有 RFC-0000/0001 的 MUST；能力扩展以 Profile 形式追加，不改核心语义。
2. **一致性即标准**：`v2/spec/conformance/` 向量是规范性产物；任何语言实现跑同一组向量即可声明等级（L0–L4）。
3. **参考实现必须自证**：v2 MUST 通过 L4 向量后才可标注 "PRS 1.0 L4"；不可自封。
4. **能力声明**：实现 MUST 暴露支持版本与等级（如 `X-PRS-Version: 1.0; level=L4`）。
5. **版本纪律**：SemVer；事件类型只增不改；删除/改语义 MUST 提升主版本。
6. **无供应商捕获**：核心协议不得引用任何厂商 API；适配器在核心之外。
7. **开放 RFC 流程**：任何变更以 RFC 提案 + 兼容性说明 + 向量更新三件套进入。

---

## 7. 一句话

> 别的系统在"让模型说话"；PGR 在"让一个人格被治理地说话，并且可审计地长大"。
