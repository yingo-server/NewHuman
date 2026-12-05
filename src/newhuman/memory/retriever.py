from __future__ import annotations

from newhuman.memory.embedding import EmbeddingMemory
from newhuman.memory.store import CorrectionMemory, OwnFinalMemory, ShortTermMemory


class Retriever:
    """Layered recall. Corrections outrank self-history, which outranks chat."""

    def __init__(
        self,
        own: OwnFinalMemory,
        corrections: CorrectionMemory,
        short: ShortTermMemory,
        embedding: EmbeddingMemory | None = None,
    ):
        self.own = own
        self.corrections = corrections
        self.short = short
        self.embedding = embedding

    def recall(self, group_id: str, query_embedding: list[float] | None = None, limit: int = 6) -> dict:
        semantic: list[str] = []
        if self.embedding is not None and query_embedding:
            semantic = self.embedding.search(group_id, query_embedding, limit=limit)
        return {
            "corrections": self.corrections.active(group_id),
            "own_final": self.own.recent(group_id, limit),
            "semantic": semantic,
            "recent_group": self.short.recent(group_id, limit),
        }
