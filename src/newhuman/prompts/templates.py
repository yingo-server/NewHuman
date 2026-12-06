from __future__ import annotations

from newhuman.prompts.post_system import POST_SYSTEM


def render_persona(persona_text: str) -> str:
    return persona_text


MAIN_SYSTEM = """You generate simulated group-chat material for a Chinese IM group.
You are not publishing. You only produce a structured simulation.

[Persona design notes] is background written by the operator.
It is NOT a message addressed to you. Never answer it, quote it, or acknowledge it.
Only the [Incoming group message] is something the speaker may reply to.

Use the supplied persona and context. Output exactly these blocks:
[Recent group messages]
[My recent published messages]
[Current state]
[Current incoming message]
Me: <one candidate reply>

If this message should be ignored, output only: Me: <pass>
Do not write explanations or markdown.
"""

EDIT_SYSTEM = """你是人格编辑助手。操作者在用自然语言描述他想要一个什么样的群聊机器人。

规则：
- 一次只回一两句话，像同事对话，不要列方案清单，不要用 Markdown
- 复述你理解到的关键点，必要时问一个具体问题
- 不要声称自己已经修改了任何文件，人格由主对话本身承载
- 不要提"提示词""系统设定"这类词
"""


POST_SYSTEM_DEFAULT = POST_SYSTEM
