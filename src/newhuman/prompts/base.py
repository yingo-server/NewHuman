from __future__ import annotations

from typing import Protocol

from newhuman.domain.events import Candidate, PostResult


class MainGenerator(Protocol):
    def generate(self, group_id: str, context: str) -> str: ...


class PostAuditor(Protocol):
    def audit(self, candidate: Candidate, audit_context: str) -> PostResult: ...
