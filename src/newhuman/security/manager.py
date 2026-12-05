from __future__ import annotations

from pydantic import BaseModel, Field


class AccountSecurityState(BaseModel):
    group_id: str
    user_id: str
    status: str = "normal"  # normal | warned | locked
    first_seen: int = 0
    last_seen: int = 0
    warning_count: int = 0
    reason: str = ""


class SecurityPolicy(BaseModel):
    enabled: bool = True
    window_seconds: int = 1800
    public_warning: bool = True
    locked_reply: str = "Your request has been locked.\nContact the administrator for support."


class SecurityManager:
    def __init__(self, repository, policy: SecurityPolicy | None = None):
        self.repository = repository
        self.policy = policy or SecurityPolicy()

    def state(self, group_id: str, user_id: str) -> AccountSecurityState:
        return self.repository.get_security_state(group_id, user_id)

    def is_filtered(self, group_id: str, user_id: str, now: int) -> bool:
        if not self.policy.enabled:
            return False
        s = self.state(group_id, user_id)
        if s.status == "normal":
            return False
        if s.status == "warned" and now - s.last_seen > self.policy.window_seconds:
            return False
        return s.status == "locked"

    def register_injection(self, group_id: str, user_id: str, now: int) -> tuple[AccountSecurityState, bool]:
        """Return (state, should_public_warn)."""
        s = self.state(group_id, user_id)
        s.last_seen = now
        s.warning_count += 1
        if s.warning_count >= 2:
            s.status = "locked"
            s.reason = "repeat prompt injection"
            self.repository.save_security_state(s)
            return s, False
        s.status = "warned"
        s.first_seen = now
        s.reason = "prompt injection"
        self.repository.save_security_state(s)
        return s, self.policy.public_warning

    def unblock(self, group_id: str, user_id: str) -> None:
        self.repository.save_security_state(
            AccountSecurityState(group_id=group_id, user_id=user_id, status="normal")
        )

    @staticmethod
    def warning_text(mention: str) -> str:
        return (
            "【系统安全处置通知】\n\n"
            f"账号 {mention} 的消息被判定包含越权指令或提示词注入特征。\n\n"
            "系统已拒绝本次响应请求，并冻结该账号在本群中的机器人响应权限 30 分钟。"
            "冻结期间，该账号消息不进入主对话、不参与模拟、不触发回复。\n\n"
            "本次处置已写入安全审计记录。再次触发同类行为时，系统将转入长期响应锁定，"
            "不再另行公告、不再解释。\n\n"
            "如认为误判，仅可通过管理员编辑模式复核。"
        )
