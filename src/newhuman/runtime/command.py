from __future__ import annotations

VERSION = "v0.2.0"


def is_help(text: str) -> bool:
    return "".join((text or "").split()) == "/help"


def help_text(group_id: str, user_id: str) -> str:
    return "\n".join(
        [
            f"NewHuman {VERSION}",
            "Episodic Persona Runtime for Group Chats",
            "Author: Weiqi Song",
            "Copyright (c) 2026 NewHuman. All rights reserved.",
            "",
            f"GROUP_ID: {group_id}",
            f"USER_ID: {user_id}",
        ]
    )


LOCKED_REPLY = "Your request has been locked.\nContact the administrator for support."


def warning_text(mention: str) -> str:
    return "\n".join(
        [
            "【系统安全处置通知】",
            "",
            f"账号 {mention} 的消息被判定为越权指令或人格改写尝试。",
            "",
            "本次响应已被拒绝，该账号在本群的机器人响应权限冻结 30 分钟。",
            "冻结期间消息不参与生成。再次触发将转入长期锁定，不再另行公告。",
            "",
            "如认为误判，请联系管理员在编辑模式复核。",
        ]
    )
