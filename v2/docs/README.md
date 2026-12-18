# v2 文档索引

| 目录 / 文件 | 内容 |
|---|---|
| [../spec/](../spec/) | 规范：RFC-0000（原则）、RFC-0001（PRS 协议）、RFC-0002（媒体扩展）、conformance 向量与 runner |
| [adr/0001-architecture.md](adr/0001-architecture.md) | 架构决策：分层、单一写路径、认证、密钥、数据库、前端约定 |
| [../infra/README.md](../infra/README.md) | 基础设施：Compose 栈、健康检查、通道配置、运维与密钥生成 |
| [../README.md](../README.md) | 项目总览、技术栈、目录、API 契约、质量门、快速开始 |
| [../CHANGELOG.md](../CHANGELOG.md) | 里程碑记录 |

## 约定

- 架构决策变更 → 新增 `adr/NNNN-*.md`（ADR 格式），并在本表登记。
- 协议变更 → 先改 RFC，再改向量，最后改实现；三者必须同步。
- 只与代码有关的说明写进对应模块的 docstring，不在这里重复。
