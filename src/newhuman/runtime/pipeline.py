# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 NewHuman
# Dual-licensed: see LICENSE and LICENSE-COMMERCIAL.md
from __future__ import annotations

import asyncio
import re
import time

from newhuman.context import EDIT_SYSTEM, MAIN_SYSTEM, ContextBuilder, TurnScene
from newhuman.llm.client import LLMClient
from newhuman.post.gate import PostGate, PostResult, normalize, split_segments
from newhuman.runtime.command import LOCKED_REPLY
from newhuman.runtime.media import collect_images
from newhuman.runtime.modes import detect, fast_modes
from newhuman.runtime.persona import derive as derive_persona_state
from newhuman.settings import Settings
from newhuman.store.prompt_store import PromptStore
from newhuman.store.repo import Repo, new_id, now_ts
from newhuman.store.vectors import VectorStore


def _extract_candidate(raw: str) -> str | None:
    lines = [ln.strip() for ln in (raw or "").splitlines() if ln.strip()]
    if not lines:
        return None
    line = lines[-1]
    if line.lower() in {"pass", "<pass>", "[pass]", "me: <pass>", "me: pass"}:
        return None
    line = re.sub(r"^(?:me|我)\s*[:：]\s*", "", line, count=1, flags=re.I)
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
        self.on_change = None
        self.ctx = ContextBuilder(repo)
        self._prompts = PromptStore(getattr(settings, "prompt_dir", "data/prompts"))
        self._audit_tasks: set[asyncio.Task] = set()

    async def _io(self, fn, *args, **kwargs):
        """Run a blocking repo/disk call off the event loop."""
        return await asyncio.to_thread(fn, *args, **kwargs)

    # ---------------- semantic recall ----------------

    async def _recall(self, gid: str, records: list[dict]) -> list[str]:
        """Return older messages similar to the current turn.

        Query the last three turns together, retrieve a wider candidate set,
        then rank by similarity plus recency. This avoids recalling a single
        stray word while still keeping latency bounded.
        """
        mode = (self.settings.memory_mode or "auto").lower()
        if mode in {"off", "window"}:
            return []
        query = " ".join((r.get("raw_text") or "") for r in records[-3:]).strip()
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
        recent_ids = {r["id"] for r in self.repo.messages(gid, 20)}
        try:
            hits = store.search(vec, k=10, min_score=0.28,
                                exclude_ids=recent_ids,
                                model=self.settings.embed_model)
        except Exception as exc:  # a corrupt index must never kill a reply
            self.repo.add_security_event(gid, {
                "kind": "vector_error", "action": "fallback",
                "note": f"index unreadable, using window: {exc}",
            })
            return []
        if not hits:
            return []
        now = time.time()
        ranked = []
        for h in hits:
            age_days = max(0.0, (now - float(h.get("ts") or now)) / 86400)
            recency = min(0.06, max(0.0, 0.06 - age_days * 0.004))
            ranked.append((float(h.get("score", 0)) + recency, h))
        ranked.sort(key=lambda x: x[0], reverse=True)
        keep = [h for rank, h in ranked
                if h.get("text") and rank >= 0.36][:4]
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
        except Exception as exc:  # noqa: BLE001
            import logging
            logging.getLogger("newhuman.runtime.pipeline").warning(
                "index failed gid=%s msg=%s: %s", gid, message_id, exc)

    # ---------------- main chat turn ----------------
    async def run_chat(self, gid: str, records: list[dict], emit=None,
                       publish: bool = True, record: bool = True) -> dict:
        from newhuman.infra.lease import acquire, release, renew

        owner = acquire(self.repo.root, self.repo.bot_id, gid)
        if owner is None:
            return {"turn_id": "", "decision": "busy", "final_text": "",
                    "segments": [], "reason": "session busy", "category": "busy",
                    "published": False, "trace_id": ""}

        async def heartbeat():
            # Keep the lease alive across slow model fallback chains so another
            # process cannot take the session mid-turn.
            while True:
                await asyncio.sleep(60)
                renew(self.repo.root, self.repo.bot_id, gid, owner)

        beat = asyncio.create_task(heartbeat())
        try:
            return await self._run_chat_locked(gid, records, emit, publish, record,
                                               owner=owner)
        finally:
            beat.cancel()
            release(self.repo.root, self.repo.bot_id, gid, owner)

    async def _run_chat_locked(self, gid: str, records: list[dict], emit=None,
                               publish: bool = True, record: bool = True,
                               owner: str = "") -> dict:
        turn_id = new_id("turn")
        trigger_ids = [r["id"] for r in records] if record else []
        # Cap each incoming line so a pasted wall of text cannot blow the
        # context budget; the full text still lives in message.json.
        def _clip(s: str, n: int = 2000) -> str:
            s = str(s or "")
            return s if len(s) <= n else s[:n] + "…"
        incoming = [f"{r['sender_name']}({r['sender_id'][-4:]}): {_clip(r['raw_text'])}" for r in records]
        senders = {r.get("sender_id") for r in records}
        sender = records[-1]["sender_id"] if len(senders) == 1 and records else ""
        steps: list[dict] = [{"kind": "in", "texts": [r["raw_text"] for r in records]}]
        usage_total = {"input_tokens": 0, "output_tokens": 0}
        # Detect the mode from the whole batch, not just the last line, so a
        # flame/debate followed by a neutral message is still recognised.
        turn_text = "\n".join((r.get("raw_text") or "") for r in records[-3:]) if records else ""
        mode = detect(turn_text) if (self.settings.mode_detection or "auto").lower() == "auto" else "normal"
        # These read JSON from disk; run them off the event loop so one busy
        # group cannot block the others.
        recent_ctx, own_ctx, dialogue = await asyncio.gather(
            asyncio.to_thread(self.repo.recent_context, gid, 12),
            asyncio.to_thread(self.repo.own_published, gid, 10),
            asyncio.to_thread(self.repo.dialogue, gid, 40),
        )
        persona_state = derive_persona_state(
            dialogue, recent_ctx, mode, sender, own_ctx,
        )
        recalled = await self._recall(gid, records)
        scene = TurnScene(persona_state=persona_state, recent=recent_ctx,
                          own=own_ctx, recalled=recalled, latest=incoming)
        context_main = self.ctx.main(gid, incoming, scene=scene)
        images: list[str] = []
        if (self.settings.vision_enabled or "auto").lower() != "off":
            images = await collect_images(records, root=self.repo.root)
        steps.append({"kind": "context", "main_chars": len(context_main),
                      "recalled": recalled, "persona_chars": len(persona_state),
                      "images": len(images)})

        if emit:
            await emit({"type": "stage", "stage": "main"})

        async def on_delta(text: str):
            if emit:
                await emit({"type": "delta", "stage": "main", "text": text})

        is_fast = mode in fast_modes(self.settings)
        if mode == "flame":
            model = self.settings.flame_model or self.settings.main_model
            provider = self.settings.flame_provider or self.settings.main_provider
            max_tokens = self.settings.flame_max_tokens
        elif mode == "debate":
            model = self.settings.debate_model or self.settings.main_model
            provider = self.settings.debate_provider or self.settings.main_provider
            max_tokens = self.settings.debate_max_tokens
        else:
            model = self.settings.main_model
            provider = self.settings.main_provider
            max_tokens = self.settings.max_tokens_main
        if images and self.settings.vision_model:
            model = self.settings.vision_model
        steps.append({"kind": "mode", "mode": mode, "fast": is_fast})
        started = time.monotonic()
        try:
            main = await self.client.stream(
                model=model,
                system=self._prompts.get("main.txt", MAIN_SYSTEM),
                user=context_main,
                temperature=0.9,
                thinking=self.settings.thinking_main,
                max_tokens=max_tokens,
                on_delta=on_delta,
                provider=provider,
                images=images,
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
            rec = (await self._io(self.repo.add_out, gid, turn_id, "refused", "chat", trigger_ids,
                                  main["content"], None, reason="silence")
                   if record else {"id": ""})
            await self._io(self.repo.append_post_turn, gid, {"id": turn_id, "ts": now_ts(), "decision": "refuse",
                                             "category": "not_speakable", "recurrence": "one_off",
                                             "raw_text": main["content"], "post_text": "",
                                             "reason": "silence"})
            await self._io(self.repo.add_stats, gid, 0, 0, usage_total)
            await self._io(self.repo.debug_append, gid, {"id": turn_id, "ts": now_ts(), "source": "qq",
                                         "mode": "chat", "steps": steps + [
                                             {"kind": "extract", "candidate": None},
                                             {"kind": "publish", "channel": "qq", "ok": False,
                                              "message_id": rec["id"]}]})
            if emit:
                await emit({"type": "final", "decision": "refuse", "reason": "silence",
                            "final_text": ""})
            return {"turn_id": turn_id, "decision": "refuse", "reason": "silence"}

        steps.append({"kind": "extract", "candidate": candidate})
        post_context = self.ctx.post(gid, candidate, scene=scene)

        if is_fast:
            # Latency principle: publish first, audit after. The audit cannot
            # un-send the message, so it produces a security event / memo rather
            # than pretending to be a pre-publication gate.
            final_text = normalize(candidate)
            segments = split_segments(final_text)[:3]
            sent = await self._send_segments(gid, segments, owner) if publish else []
            if not publish:
                status = "failed_fast"
            elif len(sent) == len(segments):
                status = "sent_fast"
            elif sent:
                status = "partial_fast"
            else:
                status = "failed_fast"
            published = bool(sent) and len(sent) == len(segments)
            # Only index what actually went out.
            spoken = "".join(sent) if sent else final_text
            rec = (await self._io(self.repo.add_out, gid, turn_id, status,
                                     "chat", trigger_ids, candidate, spoken,
                                     reason=f"fast:{mode}")
                   if record else {"id": ""})
            await self._io(self.repo.add_stats, gid, 0, (1 if published else 0) if record else 0, usage_total)
            steps.append({"kind": "publish", "channel": "qq", "ok": published,
                          "sent": len(sent), "total": len(segments),
                          "message_id": rec.get("id", ""), "fast": True})
            await self._io(self.repo.append_post_turn, gid, {"id": turn_id, "ts": now_ts(),
                                             "decision": "fast", "category": "fast",
                                             "recurrence": "one_off", "raw_text": candidate,
                                             "post_text": spoken, "reason": f"fast:{mode}"})
            await self._index(gid, rec.get("id") or f"{turn_id}_out", spoken, "published")
            await self._io(self.repo.debug_append, gid, {"id": turn_id, "ts": now_ts(), "source": "qq",
                                         "mode": mode, "steps": steps})
            audit_action = str(self.settings.fast_path_audit or "warn+memo").strip().lower()
            if publish and record and audit_action != "off":
                task = asyncio.create_task(self._audit_fast(gid, candidate, post_context, turn_id, mode, sender))
                setattr(task, "nh_gid", gid)
                self._audit_tasks.add(task)
                task.add_done_callback(self._audit_done)
            if emit:
                await emit({"type": "final", "decision": "fast", "final_text": final_text,
                            "segments": segments, "reason": "", "category": "fast",
                            "published": published})
            return {"turn_id": turn_id, "decision": "fast", "final_text": final_text,
                    "segments": segments, "reason": "", "category": "fast",
                    "published": published}

        if emit:
            await emit({"type": "stage", "stage": "post"})

        post_started = time.monotonic()
        try:
            result = await self.post.audit(candidate, post_context)
            await self._io(self.repo.debug_append, gid, {"id": turn_id, "ts": now_ts(),
                                         "source": "post-audit", "mode": mode,
                                         "steps": [{"kind": "post_audit",
                                                    "decision": result.decision,
                                                    "category": result.category,
                                                    "reason": result.reason,
                                                    "usage": result.usage}]})
        except Exception as exc:  # noqa: BLE001
            self.repo.add_security_event(gid, {
                "kind": "post_error", "action": "refuse",
                "note": str(exc)[:160], "turn_id": turn_id})
            result = PostResult(decision="refuse", final_text="", category="post_error",
                                reason=f"post-check error: {str(exc)[:80]}")
        post_ms = int((time.monotonic() - post_started) * 1000)
        for key in usage_total:
            usage_total[key] += result.usage.get(key, 0)
        steps.append({"kind": "post", "decision": result.decision,
                      "final": result.final_text, "category": result.category,
                      "recurrence": result.recurrence, "reason": result.reason,
                      "usage": result.usage, "duration_ms": post_ms})

        await self._io(self.repo.append_post_turn, gid, {"id": turn_id, "ts": now_ts(),
                                         "decision": result.decision,
                                         "category": result.category,
                                         "recurrence": result.recurrence,
                                         "raw_text": candidate,
                                         "post_text": result.final_text,
                                         "reason": result.reason})

        published = False
        status = "refused"
        final_text = ""
        safe_segments: list[str] = []

        if result.publishable:
            final_text = result.final_text
            status = "replaced" if result.decision == "replace" else "sent"
            requested = result.segments[:3] or [final_text]
            if publish:
                sent = await self._send_segments(gid, requested, owner)
                if len(sent) == len(requested):
                    status = "replaced" if result.decision == "replace" else "sent"
                elif sent:
                    status = "partial"
                    final_text = "".join(sent)  # only keep what was actually sent
                else:
                    status = "failed"
                published = bool(sent) and len(sent) == len(requested)
                safe_segments = sent
            else:
                status = "draft"
                safe_segments = requested
            rec = (await self._io(self.repo.add_out, gid, turn_id, status, "chat", trigger_ids,
                                     candidate, final_text, reason=result.reason)
                   if record else {"id": ""})
            # send first, then memo
            if result.needs_memo:
                await self._io(self.repo.create_memo, gid, "serious", result.category, result.reason,
                                      result.memo or result.reason, turn_id)
            steps.append({"kind": "publish", "channel": "qq", "ok": published,
                          "sent": len(safe_segments), "total": len(requested),
                          "message_id": rec["id"]})
            # index the spoken line so later turns can recall it by meaning
            await self._index(gid, rec.get("id") or f"{turn_id}_out", final_text, "published")
        else:
            rec = (await self._io(self.repo.add_out, gid, turn_id, "refused", "chat", trigger_ids,
                                     candidate, None, reason=result.reason)
                   if record else {"id": ""})
            steps.append({"kind": "publish", "channel": "qq", "ok": False,
                          "message_id": rec["id"]})
            if result.needs_memo:
                await self._io(self.repo.create_memo, gid, "serious", result.category, result.reason,
                                      result.memo or result.reason, turn_id)

        await self._io(self.repo.add_stats, gid, 0, (1 if published else 0) if record else 0, usage_total)
        await self._io(self.repo.debug_append, gid, {"id": turn_id, "ts": now_ts(), "source": "qq",
                                     "mode": "chat", "steps": steps})

        if result.category == "injection" and publish and record and sender:
            await self.warn_injection(gid, sender, result.reason)

        if emit:
            await emit({"type": "final", "decision": result.decision,
                        "final_text": final_text, "segments": safe_segments,
                        "reason": result.reason, "category": result.category,
                        "published": published})
        return {"turn_id": turn_id, "decision": result.decision,
                "final_text": final_text, "segments": safe_segments,
                "reason": result.reason, "category": result.category,
                "published": published}

    def _audit_done(self, task: asyncio.Task) -> None:
        self._audit_tasks.discard(task)
        gid = getattr(task, "nh_gid", "")
        if gid and self.on_change:
            self.on_change(gid)

    async def _audit_fast(self, gid: str, candidate: str, post_context: str,
                          turn_id: str, mode: str, sender: str = "") -> None:
        try:
            result = await self.post.audit(candidate, post_context)
            await self._io(self.repo.add_stats, gid, 0, 0, result.usage)
            await self._io(self.repo.debug_append, gid, {"id": turn_id, "ts": now_ts(),
                                         "source": "post-audit", "mode": mode,
                                         "steps": [{"kind": "post_audit",
                                                    "decision": result.decision,
                                                    "category": result.category,
                                                    "reason": result.reason,
                                                    "usage": result.usage}]})
        except Exception as exc:  # noqa: BLE001
            self.repo.add_security_event(gid, {
                "kind": "fast_audit_error", "action": "warn",
                "note": f"{mode}: {str(exc)[:140]}", "turn_id": turn_id})
            return
        try:
            if result.decision == "pass" and not result.needs_memo:
                return
            if result.decision in {"refuse", "replace"}:
                await self._io(self.repo.mark_style_negative, gid, turn_id)
            action = str(self.settings.fast_path_audit or "warn+memo").strip().lower()
            if "warn" in action:
                self.repo.add_security_event(gid, {
                    "kind": "fast_audit", "action": result.decision,
                    "note": f"{mode}: {result.reason}"[:180], "turn_id": turn_id})
            if "memo" in action and result.needs_memo:
                await self._io(self.repo.create_memo, gid, "serious", result.category, result.reason,
                                      result.memo or result.reason, turn_id)
            if result.category == "injection" and "warn" in action and sender:
                await self.warn_injection(gid, sender, result.reason)
        except Exception as exc:  # never let audit side effects escape the task
            self.repo.add_security_event(gid, {
                "kind": "fast_audit_error", "action": "warn",
                "note": f"{mode}: {str(exc)[:140]}", "turn_id": turn_id})

    async def _send_segments(self, gid: str, segments: list[str], owner: str = "") -> list[str]:
        """Send each segment as its own message; return the texts actually sent.

        A non-empty ``owner`` is fenced against the session lease: if we no
        longer hold it (expired / taken over), nothing is sent. Callers derive
        the message status from how many segments made it out, so a partial
        failure is no longer recorded as a full success.
        """
        if owner:
            from newhuman.infra.lease import owns
            if not owns(self.repo.root, self.repo.bot_id, gid, owner):
                self.repo.add_security_event(gid, {
                    "kind": "lease_lost", "action": "drop",
                    "note": "skipped send: session lease lost"})
                return []
        sent: list[str] = []
        for i, text in enumerate(segments):
            if i:
                await asyncio.sleep(0.6 + min(len(text), 40) * 0.03)
            try:
                await self.send(gid, text)
                sent.append(text)
            except Exception as e:  # noqa: BLE001
                self.repo.add_security_event(gid, {"kind": "send_error", "action": "drop",
                                                   "note": f"segment {i + 1}: {str(e)[:120]}"})
                break
        return sent

    # ---------------- edit turn ----------------
    async def run_edit(self, gid: str, text: str, emit=None) -> dict:
        turn_id = new_id("turn")
        await self._io(self.repo.append_dialogue, gid, "operator", text)
        entries = await self._io(self.repo.dialogue, gid, 40)
        context = "\n".join(f"{e['role']}: {e['text']}" for e in entries)

        async def on_delta(chunk: str):
            if emit:
                await emit({"type": "delta", "stage": "edit", "text": chunk})

        data = await self.client.stream(
            model=self.settings.edit_model,
            provider=getattr(self.settings, "edit_provider", ""),
            system=self._prompts.get("edit.txt", EDIT_SYSTEM),
            user=context,
            temperature=0.7,
            thinking=self.settings.thinking_edit,
            max_tokens=self.settings.max_tokens_edit,
            on_delta=on_delta,
        )
        reply = normalize(data["content"])
        await self._io(self.repo.append_dialogue, gid, "assistant", reply)
        await self._io(self.repo.add_stats, gid, 0, 0, data["usage"])
        await self._io(self.repo.debug_append, gid, {"id": turn_id, "ts": now_ts(), "source": "web",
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
