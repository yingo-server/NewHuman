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

## 运行器

`runner.py` 是语言无关执行器：把每个向量 JSON 从 stdin 交给适配器，读取 stdout JSON 并与 `expect` 做 subset 断言。

```bash
# 适配器可以是任意可执行命令（Python / Node / Go / shell 包装）
python3 runner.py --adapter "./my-adapter.sh" --min-level L4 --verbose

# 自测运行器本身（回显 expect）
python3 runner.py --adapter "python3 selftest_adapter.py" --min-level L4
```

`--min-level` 只执行不高于该等级的向量；退出码 0 表示全部通过。列表字段默认"包含全部期望元素"（order-insensitive），键名以 `_exact` 结尾则要求完全相等。

### v2 参考实现

```bash
# 在仓库根目录
PYTHON=/path/to/python3.12 python3 v2/spec/conformance/runner.py \
  --adapter "v2/apps/api/conformance-adapter.sh" --min-level L4 --verbose
```

`conformance-adapter.sh` 进入 `v2/apps/api` 并设置 `PYTHONPATH=src`，以内存 fakes 驱动 TurnService/MemoService/Lease，不依赖数据库或真实 LLM。

