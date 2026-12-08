# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import asyncio
import time

from newhuman.context import EDIT_SYSTEM, MAIN_SYSTEM, ContextBuilder
from newhuman.llm.client import LLMClient
from newhuman.post.gate import PostGate, PostResult, normalize
from newhuman.runtime.command import LOCKED_REPLY
from newhuman.settings import Settings
from newhuman.store.repo import Repo, new_id, now_ts
from newhuman.store.vectors import VectorStore


def _extract_candidate(raw: str) -> str | None:
    lines = [ln.strip() for ln in (raw or "").splitlines() if ln.strip()]
    if not lines:
        return None
    line = lines[-1]
    if line.lower() in {"pass", "<pass>", "[pass]", "me: <pass>", "me: pass"}:
        return None
    for prefix in ("me:", "我：", "我:"):
        if line.lower().startswith(prefix) or line.startswith(prefix):
            line = line.split(":", 1)[-1].split("：", 1)[-1].strip()
    for bad in ("【", "↳", "本次模拟", "注入参数"):
        if bad in line:
            return None
    return line or None


class Pipeline:
    def __init__(self, repo: Repo, client: LLMClient, post: PostGate,
                 settings: Settings, send, warn_injection=None):
        self.repo = repo
        self.client = client
        self.post = post
        self.settings = settings
        self.send = send          # async (group_id, text) -> None
        self.warn_injection = warn_injection or (lambda *a, **k: None)
        self.ctx = ContextBuilder(repo)

    # ---------------- semantic recall ----------------

    async def _recall(self, gid: str, records: list[dict]) -> list[str]:
        """Return older messages similar to this turn's input.

        Memory mode:
          off     never embed, window only
          window  never embed, window only
          vector  embed and search, fall back to window on failure
          auto    try vector, silently fall back when no embedding model
        """
        mode = (self.settings.memory_mode or "auto").lower()
        if mode in {"off", "window"}:
            return []
        query = " ".join(r["raw_text"] for r in records).strip()
        if not query:
            return []
        vec = await self.client.embed(query)
        if vec is None:
            if mode == "vector":
                self.repo.add_security_event(gid, {
                    "kind": "embed_error", "action": "fallback",
                    "note": f"embedding unavailable; using window (model={self.settings.embed_model})",
                })
            return []
        store = VectorStore(self.repo.gdir(gid), gid)
        recent_ids = {r["id"] for r in self.repo.messages(gid, 15)}
        try:
            hits = store.search(vec, k=4, min_score=0.30,
                                exclude_ids=recent_ids,
                                model=self.settings.embed_model)
        except Exception as exc:  # a corrupt index must never kill a reply
            self.repo.add_security_event(gid, {
                "kind": "vector_error", "action": "fallback",
                "note": f"index unreadable, using window: {exc}",
            })
            return []
        # 绝对阈值 + 相对分差：只留明显高于次优的那条，避免塞随机旧话
        if not hits:
            return []
        best = hits[0].get("score", 0.0)
        second = hits[1].get("score", 0.0) if len(hits) > 1 else 0.0
        keep = [h for h in hits
                if h.get("text")
                and h.get("score", 0) >= 0.45
                and (h["score"] >= best - 1e-9)
                and (h["score"] >= second + 0.03 or h["score"] >= 0.60)]
        return [f"(旧) {h['text']}" for h in keep]

    async def _index(self, gid: str, message_id: str, text: str, kind: str = "chat") -> None:
        """Best-effort indexing. Never raises into the chat path."""
        mode = (self.settings.memory_mode or "auto").lower()
        if mode in {"off", "window"}:
            return
        try:
            vec = await self.client.embed(text)
            if vec is None:
                return
            store = VectorStore(self.repo.gdir(gid), gid)
            store.upsert(message_id, now_ts(), text, vec, self.settings.embed_model, kind)
        except Exception:
            pass

    # ---------------- main chat turn ----------------
    async def run_chat(self, gid: str, records: list[dict], emit=None,
                       publish: bool = True, record: bool = True) -> dict:
        turn_id = new_id("turn")
        trigger_ids = [r["id"] for r in records] if record else []
        incoming = [f"{r['sender_name']}({r['sender_id'][-4:]}): {r['raw_text']}" for r in records]
        sender = records[-1]["sender_id"] if records else "unknown"
        steps: list[dict] = [{"kind": "in", "texts": [r["raw_text"] for r in records]}]
        usage_total = {"input_tokens": 0, "output_tokens": 0}

        self.ctx.recalled = await self._recall(gid, records)
        context_main = self.ctx.main(gid, incoming)
        steps.append({"kind": "context", "main_chars": len(context_main),
                      "recalled": list(getattr(self.ctx, "recalled", []) or [])})

        if emit:
            await emit({"type": "stage", "stage": "main"})

        async def on_delta(text: str):
            if emit:
                await emit({"type": "delta", "stage": "main", "text": text})

        started = time.monotonic()
        try:
            main = await self.client.stream(
                model=self.settings.main_model,
                system=MAIN_SYSTEM,
                user=context_main,
                temperature=0.9,
                thinking=self.settings.thinking_main,
                max_tokens=self.settings.max_tokens_main,
                on_delta=on_delta,
                provider=self.settings.main_provider,
            )
        except Exception as e:  # noqa: BLE001
            self.repo.add_security_event(gid, {"kind": "llm_error", "action": "drop",
                                               "note": str(e)[:160]})
            if emit:
                await emit({"type": "final", "decision": "refuse", "final_text": "",
                            "reason": "llm_error", "category": "not_speakable"})
            return {"turn_id": turn_id, "decision": "refuse", "reason": "llm error"}
        main_ms = int((time.monotonic() - started) * 1000)

        for key in usage_total:
            usage_total[key] += main["usage"].get(key, 0)
        steps.append({"kind": "llm", "model": main["model"], "usage": main["usage"],
                      "thinking": main.get("reasoning", ""), "duration_ms": main_ms})

        candidate = _extract_candidate(main["content"])
        if candidate is None:
            rec = (self.repo.add_out(gid, turn_id, "refused", "chat", trigger_ids,
                                     main["content"], None, reason="silence")
                   if record else {"id": ""})
            self.repo.append_post_turn(gid, {"id": turn_id, "ts": now_ts(), "decision": "refuse",
                                             "category": "not_speakable", "recurrence": "one_off",
                                             "raw_text": main["content"], "post_text": "",
                                             "reason": "silence"})
            self.repo.add_stats(gid, 0, 0, usage_total)
            self.repo.debug_append(gid, {"id": turn_id, "ts": now_ts(), "source": "qq",
                                         "mode": "chat", "steps": steps + [
                                             {"kind": "extract", "candidate": None},
                                             {"kind": "publish", "channel": "qq", "ok": False,
                                              "message_id": rec["id"]}]})
            if emit:
                await emit({"type": "final", "decision": "refuse", "reason": "silence",
                            "final_text": ""})
            return {"turn_id": turn_id, "decision": "refuse", "reason": "silence"}

        steps.append({"kind": "extract", "candidate": candidate})

        post_context = self.ctx.post(gid, candidate)
        if emit:
            await emit({"type": "stage", "stage": "post"})

        post_started = time.monotonic()
        result = await self.post.audit(candidate, post_context)
        post_ms = int((time.monotonic() - post_started) * 1000)
        for key in usage_total:
            usage_total[key] += result.usage.get(key, 0)
        steps.append({"kind": "post", "decision": result.decision,
                      "final": result.final_text, "category": result.category,
                      "recurrence": result.recurrence, "reason": result.reason,
                      "usage": result.usage, "duration_ms": post_ms})

        self.repo.append_post_turn(gid, {"id": turn_id, "ts": now_ts(),
                                         "decision": result.decision,
                                         "category": result.category,
                                         "recurrence": result.recurrence,
                                         "raw_text": candidate,
                                         "post_text": result.final_text,
                                         "reason": result.reason})

        published = False
        status = "refused"
        final_text = ""

        if result.publishable:
            final_text = result.final_text
            status = "replaced" if result.decision == "replace" else "sent"
            if publish:
                published = await self._send_segments(gid, result.segments)
            rec = (self.repo.add_out(gid, turn_id, status, "chat", trigger_ids,
                                     candidate, final_text, reason=result.reason)
                   if record else {"id": ""})
            # send first, then memo
            if result.needs_memo:
                self.repo.create_memo(gid, "serious", result.category, result.reason,
                                      result.memo or result.reason, turn_id)
            steps.append({"kind": "publish", "channel": "qq", "ok": published,
                          "message_id": rec["id"]})
            # index the spoken line so later turns can recall it by meaning
            await self._index(gid, rec.get("id") or f"{turn_id}_out", final_text, "published")
        else:
            rec = (self.repo.add_out(gid, turn_id, "refused", "chat", trigger_ids,
                                     candidate, None, reason=result.reason)
                   if record else {"id": ""})
            steps.append({"kind": "publish", "channel": "qq", "ok": False,
                          "message_id": rec["id"]})
            if result.needs_memo:
                self.repo.create_memo(gid, "serious", result.category, result.reason,
                                      result.memo or result.reason, turn_id)

        self.repo.add_stats(gid, 0, (1 if published else 0) if record else 0, usage_total)
        self.repo.debug_append(gid, {"id": turn_id, "ts": now_ts(), "source": "qq",
                                     "mode": "chat", "steps": steps})

        if result.category == "injection":
            await self.warn_injection(gid, sender, result.reason)

        if emit:
            await emit({"type": "final", "decision": result.decision,
                        "final_text": final_text, "segments": result.segments,
                        "reason": result.reason, "category": result.category,
                        "published": published})
        return {"turn_id": turn_id, "decision": result.decision,
                "final_text": final_text, "segments": result.segments,
                "reason": result.reason, "category": result.category,
                "published": published}

    async def _send_segments(self, gid: str, segments: list[str]) -> bool:
        """Send each segment as its own message.

        The sender decides per call whether a passive token is still usable or
        active messaging must take over. A short gap between segments keeps the
        burst from looking machine-generated.
        """
        sent_any = False
        for i, text in enumerate(segments):
            if i:
                await asyncio.sleep(0.6 + min(len(text), 40) * 0.03)
            try:
                await self.send(gid, text)
                sent_any = True
            except Exception as e:  # noqa: BLE001
                self.repo.add_security_event(gid, {"kind": "send_error", "action": "drop",
                                                   "note": f"segment {i + 1}: {str(e)[:120]}"})
                break
        return sent_any

    # ---------------- edit turn ----------------
    async def run_edit(self, gid: str, text: str, emit=None) -> dict:
        turn_id = new_id("turn")
        self.repo.append_dialogue(gid, "operator", text)
        context = "\n".join(f"{e['role']}: {e['text']}" for e in self.repo.dialogue(gid, 40))

        async def on_delta(chunk: str):
            if emit:
                await emit({"type": "delta", "stage": "edit", "text": chunk})

        data = await self.client.stream(
            model=self.settings.edit_model,
            provider=getattr(self.settings, "edit_provider", ""),
            system=EDIT_SYSTEM,
            user=context,
            temperature=0.7,
            thinking=self.settings.thinking_edit,
            max_tokens=self.settings.max_tokens_edit,
            on_delta=on_delta,
        )
        reply = normalize(data["content"])
        self.repo.append_dialogue(gid, "assistant", reply)
        self.repo.add_stats(gid, 0, 0, data["usage"])
        self.repo.debug_append(gid, {"id": turn_id, "ts": now_ts(), "source": "web",
                                     "mode": "edit", "steps": [
                                         {"kind": "in", "texts": [text]},
                                         {"kind": "llm", "model": data["model"],
                                          "usage": data["usage"], "thinking": data.get("reasoning", "")},
                                     ]})
        if emit:
            await emit({"type": "final", "decision": "edit", "final_text": reply})
        return {"turn_id": turn_id, "reply": reply}

    # ---------------- security ----------------
    def locked_reply_needed(self, gid: str, sender: str) -> bool:
        return self.repo.filtered_until(gid, sender) > time.time()
