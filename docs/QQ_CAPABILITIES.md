# QQ 官方机器人能力边界（2026-12 核对）

来源：`bot.q.qq.com/wiki/develop/api-v2/server-inter/message/overview.html`。

## 群聊

- 事件：`GROUP_AT_MESSAGE_CREATE`、`GROUP_MESSAGE_CREATE`。
- 普通群消息不是默认投递；需要群主/管理员侧授权对应能力。
- 被动回复：携带 `msg_id`，群聊有效期 60 分钟，普通 5 次；机器人是群主/管理员时 50 次。
- 主动消息：无 `msg_id`，受用户“允许主动发送”开关和配额限制；群聊企业/个人认证 60 qpm、单关系 20 qpm、1000 条/群/日。
- 同一 `msg_id` 多次回复必须递增 `msg_seq`；相同 `msg_id + msg_seq` 会失败。

## 富媒体

- `msg_type=0` 文本，`msg_type=2` Markdown，`msg_type=7` 富媒体。
- 图片/视频/语音/文件需先上传获取 `file_info`；推荐分片上传，避免自建公网 CDN。
- `file_info` 有 TTL，过期重传；单聊与群聊上传接口不互通。
- 官方文档支持通过分片传输大文件；具体单文件上限以开放平台当前配额为准，不能把它当成无限大。
- 接收侧 `attachments` 提供 `content_type/filename/url/size`，可用于图片识别与入库。

## 当前后端支持

- `runtime/media.py` 归一化 `{kind,url,filename,mime,size}`，图片下载后转 data URL 给多模态模型。
- `runner_official.py` 解析 `attachments`；`all_group_messages` 打开时旁听普通群消息，只写上下文、不触发回复。
- `runtime/gateway.py` 预留 `OutboundMedia`、`chunk_ranges` 和 `send_media_stub`；真正的 `msg_type=7 + file_info` 上传尚未开启。
- OneBot v11 解析 `image`/`file` 消息段，统一走 `Gateway.ingest`。
