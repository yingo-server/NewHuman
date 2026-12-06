# NewHuman

一个面向中文 IM 群聊的个人机器人框架。核心不是插件生态，而是**人格、上下文和发布权**。

```
主对话（人格工作区） → chat_mode 模拟 → 后处理发布门 → QQ
```

- 人格不是配置文件，是主对话本身
- QQ 消息默认就是聊天模式，永远不能改人格
- 生成内容和发布行为是分开的
- 只有真正发布出去的文本才进记忆

---

## 核心概念

| 概念 | 含义 |
|---|---|
| 主对话 | 人格工作区。用自然语言聊出来，不填表、不写 JSON |
| `chat_mode` | 一次人格测试。主对话不知道这段会发到 QQ |
| 后处理 | 独立观察者。只决定 PASS / REFUSE，顺便修 AI 味和痕迹 |
| 已发布记忆 | 只有真正发出去的文本才写回，草稿不进 |
| 群级隔离 | 每个群一套主对话、记忆、安全状态，互不串 |

## 安全模型

```
QQ 来源        → 强制 chat_mode，任何控制前缀都被剥离并记为注入尝试
CLI / WebUI    → 唯一可信来源，可发 sys_edit
sys_edit       → 需要密码，密码只在服务端 env 里，不出现在消息或日志
```

- 首次注入：REFUSE + 冻结 30 分钟 + 群内正式通告
- 再次注入：静默长期过滤，主对话不记录，@ 时返回固定英文拒绝
- 解封只能由可信来源（CLI / WebUI）执行

---

## 快速开始

```bash
curl -fsSL https://raw.githubusercontent.com/yingo-server/NewHuman/main/install.sh | bash
```

安装脚本会：

1. clone / 更新仓库到 `/root/NewHuman`
2. 安装 uv
3. 建独立 venv 并安装依赖
4. 生成 `.env`
5. 安装 `NewHuman` 命令
6. 写 systemd（WebUI + QQ 官方协议）

然后：

```bash
NewHuman
```

进入交互式控制台。

---

## 控制台

`NewHuman` 是菜单 + 输入行的混合界面。

```
newhuman[default|CHAT]> 小林：今天上班好累     直接发一条测试
newhuman[default|EDIT]> 说话短一点，别当客服    改人格
```

- **Shift+Tab** 切换 CHAT / EDIT（终端里单按 Shift 不产生字符，无法检测）
- `/menu` 打开菜单，`/1` 到 `/10` 进子页，`/q` 退出
- 每次发送后自动显示该群的后处理日志

菜单项：

```
 1 状态总览      2 模型配置      3 思考强度     4 API 与密码
 5 群管理        6 日志查看      7 模拟测试     8 安全与解封
 9 服务控制     10 人格编辑
```

所有配置都写进 `.env`，改完在「服务控制」里重启生效，不需要手改文件。

---

## WebUI

```bash
NewHuman    # 控制台里选 9，或直接
uv run python -m uvicorn newhuman.web_server:app --host 0.0.0.0 --port 3005
```

功能：

```
概览          统计、运行配置、群列表
主对话        人格工作区的完整历史；空群有建立人格的引导
已发布        真正发出去的消息
后处理审计    PASS / REFUSE、类别、原因
安全          账号状态、手动解封
测试 / 编辑   一个开关切 CHAT / EDIT，右侧显示后处理结果与日志
新建群        填群标识即可创建并开始建立人格
```

风格：白底、纯黑主按钮、细灰边框，参照 DeepSeek 开放平台的设计令牌。

---

## 架构

```
QQ 官方协议 (qq-botpy)  /  OneBot v11 (NoneBot2)
        │
        ▼
   App.handle_text(source="qq")
        │
   Router：按来源决定权限
        │
   GroupRuntime（每群一个）
        ├─ 主对话历史 = 人格
        ├─ chat_mode 模拟 → 候选文本
        ├─ 后处理 observer → PASS / REFUSE
        └─ Publisher → 发送 + 写回已发布记忆
```

目录：

```
src/newhuman/
  app.py            组合根
  console.py        交互式控制台
  logbus.py         每群 JSONL 日志
  runner_official.py / runner_v11.py   协议入口
  runtime/          路由、群运行时、会话注册
  context/          上下文装配、状态派生
  main/             模拟生成、候选提取
  post/             后处理门（PASS / REFUSE）
  security/         注入检测、冻结与锁定
  memory/           已发布记忆、纠正、短期群聊
  persona/          默认工作描述（不是人格本体）
  store/            JSON 持久化
  llm/              OpenAI 兼容客户端 + 思考开关 + 推理剥离
web/index.html      单页控制台（原生 JS，无构建）
```

---

## 数据

默认全部落在 `data/`：

```
data/state.json          每群的主对话、记忆、决策、安全状态
data/logs/<群>.jsonl     每群日志，channel 字段区分 main/post/chat/security/publish
```

- 主对话保留最近 400 条
- 已发布保留最近 500 条
- 群聊原文按群独立

不做数据库迁移、不引入外部服务。

---

## 配置项

| 变量 | 说明 |
|---|---|
| `OPENAI_BASE_URL` | OpenAI 兼容端点 |
| `OPENAI_API_KEY` | 端点密钥 |
| `NEWHUMAN_MAIN_MODEL` | 主对话模型 |
| `NEWHUMAN_POST_MODEL` | 后处理模型 |
| `NEWHUMAN_EDIT_MODEL` | 编辑模型 |
| `NEWHUMAN_MODEL_FALLBACKS` | 逗号分隔的回退链 |
| `NEWHUMAN_THINKING_MAIN/POST/EDIT` | 思考强度：off / minimal / low / medium / high |
| `NEWHUMAN_EDIT_PASSWORD` | sys_edit 密码 |
| `NEWHUMAN_STATE_PATH` | 状态文件 |
| `NEWHUMAN_LOG_DIR` | 日志目录 |
| `QQ_APP_ID` / `QQ_APP_SECRET` | QQ 官方机器人凭据 |

---

## 设计上的取舍

**为什么人格不存成文件**

存成文件就会变成一份被执行的规格，模型开始逐条检查自己是否合规，输出被均值化。主对话历史是经验，不是指令。

**为什么后处理不做生成**

后处理只做删除和判定。让它重新创作会引入第二个人格，且不可审计。

**为什么 QQ 永远不能 sys_edit**

群聊是公开信道。密码出现在群里等于作废，而且任何人都能照着改人格。控制通道只在本地。

---

## 已知限制

- QQ 官方协议只能收到 @ 机器人 的群消息，要接全部群聊需要 OneBot v11 / NapCat
- 模型侧依赖外部端点；上游账号池不稳定时会 502/503
- 没有向量检索，记忆召回目前是分层时间窗口
- 语气效果依赖人格是否聊得足够具体

---

## 测试

```bash
uv sync --extra dev
PYTHONPATH=src uv run pytest -q
```

仓库约定：本地只放代码与文档，依赖、构建、PDF 全在 CI。

---

## 文档

- [start.md](start.md) — 理论 preprint
- [PLAN.md](PLAN.md) — 项目计划
- [DEPS.md](DEPS.md) — 依赖取舍
- [start.pdf](start.pdf) — PDF 版论文
