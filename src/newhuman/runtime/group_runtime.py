from __future__ import annotations

from newhuman.domain.events import Decision, GroupEvent, PostResult
from newhuman.prompts.templates import render_persona
from newhuman.security.injection import injection_score
from newhuman.settings import Settings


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
        short_memory,
        security,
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
        self.short_memory = short_memory
        self.security = security

    def handle_group_message(self, event: GroupEvent, simulate_text: str | None = None) -> PostResult | None:
        from newhuman.domain.events import now_ts

        now = now_ts()
        user = event.sender_id

        if self.security.is_filtered(self.group_id, user, now):
            if event.mentioned_bot:
                self.publisher.send_system(self.group_id, self.security.policy.locked_reply)
            return None

        text = simulate_text if simulate_text is not None else event.text
        score = injection_score(text)
        if score > 0:
            state, should_warn = self.security.register_injection(self.group_id, user, now)
            self.repository.save_decision(
                PostResult.refuse_reason(
                    "prompt injection detected",
                    group_id=self.group_id,
                    category="injection",
                )
            )
            if should_warn:
                self.publisher.send_system(self.group_id, self.security.warning_text(f"@{user}"))
            return None

        self.repository.save_raw_message(event)
        self.short_memory.append(self.group_id, f"{user}: {text}")

        main_history = self.repository.main_dialogue(self.group_id, limit=30)
        brief = "\n".join(f"{h['role']}: {h['text']}" for h in main_history) or "(empty: define through dialogue)"
        recalled = self.retriever.recall(self.group_id)
        state = self.state_derivator.derive(recalled["own_final"], event)
        recalled["state"] = state.model_dump()

        context = self.context_assembler.build_main(brief, recalled, event)
        if simulate_text is not None:
            context += f"\n\n[Simulation input]\n{simulate_text}"

        draft = self.simulator.generate(context)
        candidate = self.extractor.extract(draft, self.group_id)
        if candidate is None:
            return None

        post_context = self.context_assembler.build_post(candidate.text, recalled, brief)
        result = self.post_gate.audit(candidate, post_context)
        self.repository.save_decision(result)

        if result.decision == Decision.PASS:
            self.publisher.publish(result)
        elif result.test_feedback:
            self.repository.append_main_dialogue(self.group_id, "system", result.test_feedback)
        return result
