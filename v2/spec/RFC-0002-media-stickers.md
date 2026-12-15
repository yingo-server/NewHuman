# RFC-0002 — Media & Sticker Extension

- 状态：Draft（Extension Profile；不改变 RFC-0000/0001 核心 MUST）
- 版本：0.1.0
- 依赖：RFC-0000（P1–P10）、RFC-0001（I1–I12）
- 适用范围：图片读取、表情包/贴纸整理与检索

---

## 1. 摘要

群聊里的媒体不是附件，而是**上下文的一部分**：图片可能携带文字、情绪与梗；表情包是群成员共享的“语料库”。PRS 把媒体纳入同一套治理模型：

- 媒体 = 一等资源（MediaAsset），有稳定 ID、来源、哈希与状态；
- 表情包 = 带分类与标签的媒体子类型（Sticker），可整理、去重、检索、复用；
- 视觉能力 = 模型能力（ModelRef 能力声明），按能力路由而不是写死供应商；
- 发布治理不变：媒体进入上下文，但对外输出仍必须过 Gate 与 Outbox。

---

## 2. 术语

| 术语 | 定义 |
|---|---|
| **MediaAsset** | 一条媒体记录：`id, session_id, message_id?, kind, source_url, mime, width, height, sha256, status, meta`。 |
| **MediaKind** | `image` / `sticker` / `file` / `unknown`。 |
| **Sticker** | 表情包/贴纸类媒体；MUST 具备可检索的分类标签与去重哈希。 |
| **StickerTag** | 表情包分类标签（如 情绪、动作、角色、梗）。 |
| **VisionCapability** | 模型是否能读图（`chat` 与 `vision` 能力由 ModelRef 注册表声明）。 |
| **MediaFetcher** | 取回媒体字节的端口（HTTP/本地缓存）。 |
| **MediaStore** | 持久化与检索媒体元数据的端口。 |

---

## 3. 不变量（扩展，MUST）

- **M1 媒体有身份**：进入运行时的媒体 MUST 先注册为 MediaAsset（稳定 id）；临时 URL 不得直接当 ID 使用。
- **M2 去重**：内容相同（sha256 相等）的媒体 MUST 去重；同一哈希对同一会话 MAY 复用已有 asset。
- **M3 分类可解释**：`kind` 判定 MUST 可解释（规则/声明优先级：显式字段 > mime > 文件名/元数据），并记录依据。
- **M4 表情包可检索**：Sticker MUST 存储标签（至少 `emotion` 或 `use` 之一）以便检索；无标签时为 `untagged`，MUST 可后续补标。
- **M5 能力路由**：涉及图片理解的回合 MUST 检查 ModelRef 的 vision 能力；不具备时 MUST 明确降级（纯文本或跳过），不得静默把图片当文本。
- **M6 隐私**：媒体抓取 MUST 限定白名单协议（https/http），内网地址与 `file://` 默认拒绝；抓取失败 MUST 记录状态而非阻塞回合。
- **M7 治理不变**：媒体内容不得绕过 Gate；Gate 的 `refuse` MUST 同时阻止图片关联的发布。
- **M8 演练**：drill 关联的媒体 MUST NOT 进入表情包库或全局检索库（只属于该会话上下文）。

---

## 4. 媒体生命周期

```
received ─▶ registered ─▶ fetched ─▶ classified ─▶ indexed ─▶ referenced
                 │            │           │
                 ├─ rejected (unsafe/private url)
                 └─ failed (fetch error, status kept)
```

- 事件：`media.received`、`media.registered`、`media.fetched`、`media.classified`、`media.failed`。
- 媒体事件与 turn 事件同源（`turn_events`，`seq` 有序）。

---

## 5. 表情包整理（Sticker Library）

- **入库**：`sticker` 类型媒体进入该会话/全局表情包库（M8 例外）。
- **标签体系（最小）**：`emotion`（喜/怒/哀/惊/尴尬/无语/…）、`action`（摸鱼/点赞/吐槽/围观/…）、`use`（回复/调侃/收尾/…）。
- **检索**：按标签、哈希、会话、时间检索；支持“用相似情绪找表情”的向量检索扩展（可选 Profile）。
- **去重**：sha256 唯一；同图不同 URL 合并。
- **质量**：GIF/静态皆可；记录尺寸、时长（可选）；低分辨率可选标记但不丢弃。

---

## 6. 端口与数据

- `MediaStore.add/list/get(mark)`、`MediaStore.attach(message_id)`。
- `MediaFetcher.fetch(url) -> bytes | error`（白名单与大小上限）。
- `StickerIndex.tags(asset_id)` / `search(tags)`（可选 Profile）。
- 表 `media_assets` 最小字段：`id, session_id, message_id, kind, source_url, mime, width, height, sha256, status, meta_json, created_at`。
- 表 `sticker_tags`（可选）：`asset_id, tag_type, tag, weight`。

---

## 7. 与 LLM 的接口

- 场景（Scene）中媒体以结构化引用出现：`[{id, kind, url?, mime, capabilities_needed:["vision"]}]`，不把 URL 直接塞进文本。
- 视觉模型调用 MUST 使用解析后的 ModelRef 能力；无视觉能力时 SHOULD 使用 `vision_model` 回退（若配置）。
- 图片内容不得进入 StyleSample；媒体文本化描述（如 alt/caption）可作为事实来源，但 MUST 标注来源为媒体描述。

---

## 8. 一致性等级（Media Profile）

| Level | 要求 |
|---|---|
| M0 | MediaAsset 注册 + 去重 + API 可读写 |
| M1 | 分类规则 + 事件记录 + 白名单抓取 |
| M2 | Sticker 标签体系 + 检索 + 去重 |
| M3 | 视觉能力路由 + 演练隔离 + Gate 约束 |

---

## 9. 非目标

- 不做通用网盘/图床。
- 不做 OCR 质量评测（由具体 Fetcher/Vision adapter 决定）。
- 不规定具体表情包版权策略（由部署者配置）。
