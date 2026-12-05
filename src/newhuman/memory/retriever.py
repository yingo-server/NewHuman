from __future__ import annotations

from newhuman.memory.store import CorrectionMemory, OwnFinalMemory, ShortTermMemory


class Retriever:
    """Layered recall: corrections > own published > recent group chat."""

    def __init__(
        self,
        own: OwnFinalMemory,
        corrections: CorrectionMemory,
        short: ShortTermMemory,
    ):
        self.own = own
        self.corrections = corrections
        self.short = short

    def recall(self, group_id: str, limit: int = 8) -> dict:
        return {
            "corrections": self.corrections.active(group_id),
            "own_final": self.own.recent(group_id, limit),
            "recent_group": self.short.recent(group_id, limit),
        }
