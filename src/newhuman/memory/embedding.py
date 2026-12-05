from __future__ import annotations

import hashlib


class EmbeddingMemory:
    """Chroma-backed embedding memory over published text only.

    This wrapper is intentionally thin; all persistence is delegated to Chroma.
    """

    def __init__(self, client, collection_name: str = "newhuman_published"):
        self.client = client
        self.collection = client.get_or_create_collection(collection_name)

    @staticmethod
    def doc_id(group_id: str, text: str) -> str:
        raw = f"{group_id}:{text}".encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def add(self, group_id: str, text: str, embedding: list[float]) -> None:
        self.collection.add(
            ids=[self.doc_id(group_id, text)],
            documents=[text],
            embeddings=[embedding],
            metadatas=[{"group_id": group_id}],
        )

    def search(self, group_id: str, embedding: list[float], limit: int = 5) -> list[str]:
        result = self.collection.query(
            query_embeddings=[embedding],
            n_results=limit,
            where={"group_id": group_id},
        )
        docs = result.get("documents") or []
        return docs[0] if docs and docs[0] else []
