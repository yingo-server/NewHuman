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
| L1 | `gate_systemic_creates_memo` |
| L2 | `delivery_partial_not_full_success`, `decision_pass_is_not_delivered` |
| L3 | `lease_fencing_blocks_stale_owner`, `drill_never_publishes`, `inbound_duplicate_is_ignored`, `admin_requires_bearer` |
| L4 | `memo_requires_approval_to_affect_persona`, `style_samples_exclude_failed_and_drill`, `events_resume_after_seq` |

向量文件：`vectors/*.json`。每个文件包含 `id`, `level`, `given`, `expect`。

## 两套 adapter

### 1. HTTP adapter（黑盒，验收用）

`apps/api/src/app/http_conformance_adapter.py` + 包装脚本
`apps/api/http-conformance-adapter.sh`。它 stdin 读 case JSON，经
`httpx.ASGITransport` 驱动**真实 FastAPI app**（`create_app()`）：
先调用 `POST /api/v1/auth/login` 拿 token，再按 case id 调用真实 HTTP
端点（`/api/v1/sessions/.../turns`、`/api/v1/turns/{id}/events`、
`/api/v1/memos/...`、`/api/v1/settings` 等），把 HTTP 响应字段组装成
`observed` JSON。**不 import domain / service**，全部断言都来自线上可读的
HTTP 响应。

> **L4 声明只能由本 HTTP adapter + runner 通过才算数**，且必须在 CI 中执行
> （RFC-0001 §9）。

```bash
# 验收（仓库根目录）
PYTHON=/path/to/python3.12 python3 v2/spec/conformance/runner.py \
  --adapter "v2/apps/api/http-conformance-adapter.sh" --min-level L4 --verbose
```

### 2. in-process adapter（单测辅助）

`apps/api/src/app/conformance_adapter.py` + `apps/api/conformance-adapter.sh`。
用内存 fakes 直接驱动 `TurnService` / `MemoService` / Lease，便于快速定位
领域逻辑问题、无需数据库或真实 LLM。**仅作为单测辅助，禁止用于 L4 声明。**

```bash
PYTHON=/path/to/python3.12 python3 v2/spec/conformance/runner.py \
  --adapter "v2/apps/api/conformance-adapter.sh" --min-level L3 --verbose
```

### 无法完全由 HTTP 表达的输入 —— 测试夹具参数化

以下向量需要构造没有公开写入端点的前置状态，HTTP adapter 通过**测试夹具**
在调用真实 HTTP 端点前注入，夹具只替代外部依赖，不改变应用逻辑；之后所有
可观测结果仍通过 HTTP 读回：

| 向量 | 夹具注入 | 随后执行的真实 HTTP |
|---|---|---|
| `persona_derives_constraints_and_facts` | 向 `dialogue_entries` 写入 given.dialogue_entries（操作者对话没有公开写入端点）；启动本地 stub OpenAI 兼容模型作为 provider `default` | `POST .../turns` → `GET .../events`（读取 `persona.derived`） |
| `events_resume_after_seq` | 向 `turns` + `turn_events` 写入给定 turn 与 6 条 seq 事件（事件只能由系统追加，无法由客户端指定 seq） | `GET /api/v1/turns/{turn_id}/events?after_seq=N` |
| `drill_never_publishes` | stub 模型返回 given.candidate | `POST .../turns?mode=drill`，读取 delivery 状态；演练文本读回用于断言（无对话读取端点） |
| `lease_fencing_blocks_stale_owner` | 预先让 owner B 持有 live lease（session_leases 表），模拟过期后抢占 | `POST .../turns`，断言 stale owner 被 fencing 拒绝（409） |
| `gate_systemic_creates_memo` / `memo_requires_approval_to_affect_persona` | stub 模型返回注入文本，使用真实 rule gate 产生 systemic memo | `POST .../turns` → `GET /api/v1/memos` → `POST /api/v1/memos/{id}/approve` → `GET .../events` |
| `style_samples_exclude_failed_and_drill` | 向 `dialogue_entries` 写入不同投递状态的样本行 | `POST .../turns` → `GET .../events`（读取 `persona.derived.style_samples`） |

其余向量（`admin_requires_bearer`, `inbound_duplicate_is_ignored`,
`delivery_partial_not_full_success`, `decision_pass_is_not_delivered`）完全
通过公开端点表达，无需夹具（部分终态断言使用预置 turn 行作为只读起点）。

## 注意

- 向量只规定**可观测行为**，不约束内部实现。
- 涉及模型生成内容的部分（候选句、Gate 文本）不固定字面值，只断言决策类别、状态与副作用。
- 事件流断言按 `seq` 顺序，允许实现追加额外事件（`subset` 语义）。
- `events_resume_after_seq` 期望列表使用 list 的“包含”语义（runner 默认无序），
  并通过 `ordered` / `only_after` 布尔字段额外断言严格递增与 `seq > after_seq`。

## 运行器

`runner.py` 是语言无关执行器：把每个向量 JSON 从 stdin 交给适配器，读取 stdout JSON 并与 `expect` 做 subset 断言。

```bash
# 适配器可以是任意可执行命令（Python / Node / Go / shell 包装）
python3 runner.py --adapter "./my-adapter.sh" --min-level L4 --verbose

# 自测运行器本身（回显 expect）
python3 runner.py --adapter "python3 selftest_adapter.py" --min-level L4 --allow-echo
```

`--min-level` 只执行不高于该等级的向量；退出码 0 表示全部通过。列表字段默认“包含全部期望元素”（order-insensitive），键名以 `_exact` 结尾则要求完全相等。runner 的负控会向适配器发送未知向量并要求其失败，HTTP adapter 对未知 id 直接抛错（非零退出），满足负控。
