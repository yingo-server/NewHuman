# 安全模型

## 部署前提

- 控制台默认监听 `0.0.0.0:3005`。生产务必二选一：
  1. 设置 `NEWHUMAN_EDIT_PASSWORD`（建议 16 位以上随机串），或
  2. 只监听 `127.0.0.1`，通过带鉴权的反向代理暴露。
- 未设置编辑口令时，所有读写接口按设计开放。这是最后一道门，不能省略。

## 鉴权范围

所有 `/api/*` 中会暴露群内容或配置的读写接口都需要 `X-Edit-Password`：

- 会话：`/api/groups`、`/api/dialogue`、`/api/security`、`/api/analytics`
- 配置：`/api/settings`、`/api/providers`、`/api/bots`、`/api/prompts`、`/api/models`
- 运维：`/api/logs`、`/api/crashes`、`/api/ops`、`/api/diagnostics`
- 导出：`/api/config/export`

公开接口只有 `/api/version`、`/api/health`、`/api/qq/capabilities` 和静态资源。

## 已实现的防护

- 口令比较使用 `hmac.compare_digest`，避免时序侧信道。
- 同一来源 5 分钟内失败 10 次返回 429。
- 会话 ID 经过 `safe()`：保留正常字母数字与 `- _ .`，但 `..` 与纯点号会被替换，杜绝路径穿越。
- `/api/logs` 只允许 `newhuman-web` / `newhuman-qq` 两个 unit，不能读其他服务日志。
- 响应头：`X-Content-Type-Options`、`X-Frame-Options: DENY`、`Referrer-Policy`、CSP。
- 配置导出与审计对 `api_key` / `password` / `secret` 字段脱敏。
- 供应商与机器人 Secret 落盘权限 0600。

## 已知边界

- 没有用户体系，只有一个共享口令；多人使用时无法区分操作者。
- 没有 CSRF token；依赖自定义请求头，因此浏览器跨站表单无法带口令，但未设口令时仍可能被跨站触发写操作。
- 重启接口会调用本机 `systemctl`，仅允许 NewHuman 自己的两个 unit。
- 机器人凭据、群消息、人格数据仍以明文 JSON 存在 `data/`，依赖服务器文件权限。
