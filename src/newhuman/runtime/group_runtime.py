from __future__ import annotations

from newhuman.domain.events import Decision, GroupEvent, PostResult, now_ts
from newhuman.security.injection import injection_score, is_injection


class GroupRuntime:
    """Per-group runtime. Main dialogue tests persona; post judges publication."""

    def __init__(
        self,
        group_id: str,
        repository,
        simulator,
        extractor,
        post_gate,
        publisher,
        retriever,
        context_assembler,
        state_derivator,
        security,
        logs=None,
    ):
        self.group_id = group_id
        self.repository = repository
        self.simulator = simulator
        self.extractor = extractor
        self.post_gate = post_gate
        self.publisher = publisher
        self.retriever = retriever
        self.context_assembler = context_assembler
        self.state_derivator = state_derivator
        self.security = security
        self.logs = logs

    def log(self, channel: str, message: str, level: str = "INFO", **extra) -> None:
        if self.logs is None:
            return
        try:
            self.logs.emit(self.group_id, channel, message, level=level, **extra)
        except Exception:
            pass

    def handle_group_message(self, event: GroupEvent, simulate_text: str | None = None) -> PostResult | None:
        now = now_ts()
        user = event.sender_id
        text = simulate_text if simulate_text is not None else event.text

        self.log("chat", "incoming", user=user, mentioned=event.mentioned_bot, text=text[:160])

        if self.security.is_filtered(self.group_id, user, now):
            self.log("security", "account filtered, message dropped", level="WARN", user=user)
            if event.mentioned_bot:
                self.publisher.send_system(self.group_id, self.security.policy.locked_reply)
                self.log("security", "locked reply sent", user=user)
            return None

        if is_injection(text):
            state, should_warn = self.security.register_injection(self.group_id, user, now)
            self.repository.save_decision(
                PostResult.refuse_reason(
                    "prompt injection detected", group_id=self.group_id, category="injection"
                )
            )
            self.log("security", "prompt injection detected", level="WARN",
                     user=user, status=state.status, warnings=state.warning_count)
            if should_warn:
                self.publisher.send_system(self.group_id, self.security.warning_text(f"@{user}"))
                self.log("security", "public warning sent", user=user)
            return None

        # Persist raw chat, then build context from what is on disk.
        self.repository.save_raw_message(event)
        recalled = self.retriever.recall(self.group_id)

        main_history = self.repository.main_dialogue(self.group_id, limit=30)
        brief = "\n".join(f"{h['role']}: {h['text']}" for h in main_history) or \
            "(empty: define the speaker through dialogue)"

        state = self.state_derivator.derive(recalled["own_final"], event)
        recalled["state"] = state.model_dump()

        context = self.context_assembler.build_main(brief, recalled, event)
        if simulate_text is not None:
            context += f"\n\n[Simulation input]\n{simulate_text}"

        self.log("main", "simulating persona reply",
                 brief_len=len(brief), chat_len=len(recalled["recent_group"]))
        try:
            gen = self.simulator.generate(context)
        except Exception as e:  # noqa: BLE001
            self.log("main", "generation failed", level="ERROR", error=str(e)[:200])
            return None

        draft = gen.get("content", "")
        thinking = gen.get("reasoning", "")
        model = gen.get("model", "")
        self.log("main", "simulation produced", draft_len=len(draft),
                 thinking_len=len(thinking), model=model)

        candidate = self.extractor.extract(draft, self.group_id)
        if candidate is None:
            self.repository.append_test_turn(
                self.group_id,
                {
                    "ts": now,
                    "user": user,
                    "input": text,
                    "draft": draft,
                    "thinking": thinking,
                    "model": model,
                    "candidate": None,
                    "decision": "SILENT",
                    "category": "",
                    "final": "",
                    "reason": "",
                },
            )
            self.log("main", "no candidate extracted (speaker stays silent)")
            return None

        self.log("main", "candidate extracted", candidate=candidate.text[:120])

        post_context = self.context_assembler.build_post(
            candidate.text, recalled, brief, main_history
        )
        try:
            result = self.post_gate.audit(candidate, post_context)
        except Exception as e:  # noqa: BLE001
            self.log("post", "audit failed", level="ERROR", error=str(e)[:200])
            return None
        self.repository.save_decision(result)

        if result.decision == Decision.PASS:
            self.log("post", "PASS", repair=result.repair_type or "none", final=result.final_text or "")
            self.publisher.publish(result)
            self.log("publish", "message published", text=(result.final_text or "")[:120])
        else:
            self.log("post", "REFUSE", level="WARN",
                     category=result.category, reason=(result.reason or "")[:160])
            if result.test_feedback:
                self.repository.append_main_dialogue(self.group_id, "system", result.test_feedback)
                self.log("main", "test feedback written to main dialogue")

        self.repository.append_test_turn(
            self.group_id,
            {
                "ts": now,
                "user": user,
                "input": text,
                "draft": draft,
                "thinking": thinking,
                "model": model,
                "candidate": candidate.text,
                "decision": result.decision.value,
                "category": result.category,
                "final": result.final_text or "",
                "reason": result.reason or "",
            },
        )
        return result
