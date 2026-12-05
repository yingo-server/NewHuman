from __future__ import annotations

from typing import Protocol

from newhuman.domain.events import GroupEvent, PostResult, PublishedMessage


class Sender(Protocol):
    def send_group_message(self, group_id: str, text: str) -> None: ...


class Receiver(Protocol):
    def run(self, handler) -> None: ...
