# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
"""Per-group vector index for semantic recall.

Kept deliberately simple: a JSON file with vectors and a linear cosine scan.
Group histories are small (hundreds of messages), so an ANN index would be
more machinery than the problem needs.
"""
from __future__ import annotations

import math
from pathlib import Path

from newhuman.store.jsonio import read_json, update_json


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if not na or not nb:
        return 0.0
    return dot / (na * nb)


class VectorStore:
    def __init__(self, group_dir: Path, group_id: str = "", keep: int = 400):
        self.path = Path(group_dir) / "vectors.json"
        self.group_id = group_id
        self.keep = keep

    def _load(self) -> dict:
        data = read_json(
            self.path,
            {"schema": 1, "group_id": self.group_id, "model": "", "items": []},
        )
        # a hand-edited or crashed file may not be an object at all
        return data if isinstance(data, dict) else {"schema": 1, "items": []}

    def model(self) -> str:
        return self._load().get("model", "")

    def count(self) -> int:
        return len(self._load().get("items", []))

    def upsert(self, message_id: str, ts: int, text: str, vec: list[float],
               model: str, kind: str = "chat") -> None:
        def mutate(data: dict) -> None:
            raw = data.get("items")
            if not isinstance(raw, list):
                raw = []          # corrupt file: rebuild instead of crashing
            items = [x for x in raw if isinstance(x, dict) and x.get("id") != message_id]
            items.append({"id": message_id, "ts": ts, "text": text[:400],
                          "vec": vec, "kind": kind, "model": model})
            # keep the newest N; ids are appended in arrival order
            data["items"] = items[-self.keep:]
            data["model"] = model

        update_json(self.path,
                    {"schema": 1, "group_id": self.group_id, "model": "", "items": []},
                    mutate)

    def search(self, vec: list[float], k: int = 6, min_score: float = 0.25,
               exclude_ids: set[str] | None = None, model: str = "") -> list[dict]:
        skip = exclude_ids or set()
        raw = self._load().get("items")
        if not isinstance(raw, list):
            return []
        scored = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            if item.get("id") in skip:
                continue
            item_vec = item.get("vec")
            if not isinstance(item_vec, list):
                continue
            # vectors from another embedding model are not comparable
            item_model = item.get("model")
            if item_model and model and item_model != model:
                continue
            score = _cosine(vec, item_vec)
            if score >= min_score:
                scored.append((score, item))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [
            {"id": item.get("id", ""), "ts": item.get("ts", 0),
             "text": item.get("text", ""), "score": round(score, 3)}
            for score, item in scored[:k]
        ]

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
