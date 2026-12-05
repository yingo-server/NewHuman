from __future__ import annotations

from newhuman.domain.events import Decision, GroupEvent, PostResult
from newhuman.domain.persona import Persona
from newhuman.prompts.templates import render_persona


class GroupRuntime:
    """Per-group runtime. Owns all state and never publishes by itself."""

    def __init__(
        self,
        group_id: str,
        repository,
        persona_manager,
        simulator,
        extractor,
        post_gate,
        publisher,
        retriever,
        context_assembler,
        state_derivator,
        short_memory,
    ):
        self.group_id = group_id
        self.repository = repository
        self.persona_manager = persona_manager
        self.simulator = simulator
        self.extractor = extractor
        self.post_gate = post_gate
        self.publisher = publisher
        self.retriever = retriever
        self.context_assembler = context_assembler
        self.state_derivator = state_derivator
        self.short_memory = short_memory

    def handle_group_message(self, event: GroupEvent) -> PostResult | None:
        self.repository.save_raw_message(event)
        self.short_memory.append(self.group_id, f"{event.sender_id}: {event.text}")

        persona = self.persona_manager.get_or_create(self.group_id)
        recalled = self.retriever.recall(self.group_id)
        state = self.state_derivator.derive(recalled["own_final"], event)
        recalled["state"] = state.model_dump()

        main_context = self.context_assembler.build_main(render_persona(persona), recalled, event)
        draft = self.simulator.generate(main_context, event)
        candidate = self.extractor.extract(draft, event)
        if candidate is None:
            self.repository.save_decision(
                PostResult(Decision.REFUSE, reason="empty candidate", group_id=self.group_id)
            )
            return None

        post_context = self.context_assembler.build_post(candidate.text, recalled, render_persona(persona))
        result = self.post_gate.audit(candidate, post_context)
        self.repository.save_decision(result)
        if result.decision == Decision.PASS:
            self.publisher.publish(result)
        return result

    def handle_edit(self, command: str, operator: str = "operator") -> Persona:
        from newhuman.persona.versioning import apply_simple_patch

        persona = self.persona_manager.get_or_create(self.group_id)
        updated = apply_simple_patch(persona, command)
        self.repository.save_persona(self.group_id, updated, operator, command)
        return updated
