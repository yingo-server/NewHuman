# PRS Conformance

黑盒一致性测试。任何实现（不限语言/框架）输入同一组向量，输出必须满足断言。

## 运行方式（约定）

1. 实现暴露一个适配器脚本/服务，接收 `case` JSON，返回 `observed` JSON。
2. 运行器对每个 `expect` 做结构匹配（`subset`：期望字段必须存在且相等）。
3. 全部通过 → 声明对应等级（见 RFC-0001 §9）。

## 等级与用例

| Level | 用例 |
|---|---|
| L0 | `persona_derives_constraints_and_facts` |
| L1 | `gate_systemic_creates_memo`, `scene_shared_between_generation_and_gate` |
| L2 | `delivery_partial_not_full_success`, `decision_pass_is_not_delivered` |
| L3 | `lease_fencing_blocks_stale_owner`, `drill_never_publishes`, `inbound_duplicate_is_ignored` |
| L4 | `memo_requires_approval_to_affect_persona`, `style_samples_exclude_failed_and_drill` |

向量文件：`vectors/*.json`。每个文件包含 `id`, `level`, `given`, `expect`。

## 注意

- 向量只规定**可观测行为**，不约束内部实现。
- 涉及模型生成内容的部分（候选句、Gate 文本）不固定字面值，只断言决策类别、状态与副作用。
- 事件流断言按 `seq` 顺序，允许实现追加额外事件（`subset` 语义）。
