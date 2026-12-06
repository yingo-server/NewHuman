from __future__ import annotations

from newhuman.context.assembler import ContextAssembler
from newhuman.context.state import StateDerivator
from newhuman.domain.events import EventKind, now_ts
from newhuman.llm.openai_client import OpenAIClient
from newhuman.logbus import LogBus
from newhuman.main.simulator import Extractor, Simulator
from newhuman.memory.retriever import Retriever
from newhuman.memory.store import CorrectionMemory, OwnFinalMemory, ShortTermMemory
from newhuman.persona.manager import PersonaManager
from newhuman.post.gate import PostGate
from newhuman.prompts.templates import EDIT_SYSTEM, render_persona
from newhuman.publish.publisher import Publisher
from newhuman.runtime.group_runtime import GroupRuntime
from newhuman.runtime.registry import RuntimeRegistry
from newhuman.runtime.router import TRUSTED_SOURCES, Router
from newhuman.security.injection import injection_score
from newhuman.security.manager import SecurityManager, SecurityPolicy
from newhuman.settings import Settings
from newhuman.store.repositories.repository import Repository


class App:
    def __init__(self, settings: Settings, sender=None):
        self.settings = settings
        self.repository = Repository(settings.state_path)
        self.client = OpenAIClient(settings)
        self.sender = sender
        self.short = ShortTermMemory()
        self.logs = LogBus(settings.log_dir)
        self.registry = RuntimeRegistry(self.build_runtime)
        self.router = Router()
        self.security = SecurityManager(
            self.repository,
            SecurityPolicy(
                enabled=True,
                public_warning=True,
                window_seconds=1800,
            ),
        )

    def build_runtime(self, group_id: str) -> GroupRuntime:
        repo = self.repository
        own = OwnFinalMemory(repo)
        corrections = CorrectionMemory(repo)
        retriever = Retriever(own, corrections, self.short)
        sender = self.sender
        if sender is None:
            from newhuman.protocols.print_sender import PrintSender

            sender = PrintSender()
        return GroupRuntime(
            group_id=group_id,
            repository=repo,
            simulator=Simulator(self.client, self.settings),
            extractor=Extractor(),
            post_gate=PostGate(self.client, self.settings),
            publisher=Publisher(sender, repo, own),
            retriever=retriever,
            context_assembler=ContextAssembler(),
            state_derivator=StateDerivator(),
            short_memory=self.short,
            security=self.security,
            logs=self.logs,
        )

    def log(self, group_id: str, channel: str, message: str, level: str = "INFO", **extra) -> None:
        try:
            self.logs.emit(group_id, channel, message, level=level, **extra)
        except Exception:
            pass

    def publisher_send_system(self, group_id: str, text: str) -> None:
        try:
            runtime = self.registry.get(group_id)
            runtime.publisher.send_system(group_id, text)
        except Exception:
            pass

    def handle_text(
        self,
        text: str,
        group_id: str = "default",
        sender_id: str = "operator",
        metadata=None,
        source: str = "cli",
    ):
        event = self.router.parse(text, group_id, sender_id, metadata, source=source)
        return self.handle_event(event)

    def handle_event(self, event):
        # Untrusted source attempted a control command: treat as injection.
        if event.metadata.get("control_prefix_attempt"):
            self.log(
                event.group_id,
                "security",
                "control prefix from untrusted source ignored",
                level="WARN",
                user=event.sender_id,
                prefix=event.metadata.get("control_prefix_attempt"),
                password_present=event.metadata.get("attempted_password_present", False),
            )
            state, should_warn = self.security.register_injection(
                event.group_id, event.sender_id, now_ts()
            )
            if should_warn:
                self.publisher_send_system(
                    event.group_id,
                    self.security.warning_text(f"@{event.sender_id}"),
                )
            return None

        if event.kind == EventKind.EDIT_COMMAND:
            if event.metadata.get("source") not in TRUSTED_SOURCES:
                self.log(event.group_id, "security", "edit refused: untrusted source", level="WARN")
                return "EDIT_REFUSED: untrusted source"
            provided = event.metadata.get("provided_password", "")
            if not self.settings.edit_password or provided != self.settings.edit_password:
                self.log(event.group_id, "security", "edit refused: bad password", level="WARN")
                return "EDIT_REFUSED: bad password"

            body = event.text.strip()
            if body.startswith("unblock") or body.startswith("解除"):
                parts = body.split()
                if len(parts) >= 2:
                    self.security.unblock(event.group_id, parts[-1])
                    self.log(event.group_id, "security", "account unblocked", user=parts[-1])
                    return "SECURITY_UNBLOCKED"

            history = self.repository.main_dialogue(event.group_id, limit=50)
            self.log(event.group_id, "main", "edit turn", text=body[:120])
            reply = self.client.chat(
                model=self.settings.edit_model,
                system=EDIT_SYSTEM,
                user="\n".join(f"{h['role']}: {h['text']}" for h in history)
                + f"\noperator: {body}",
                temperature=0.7,
                thinking=self.settings.thinking_edit,
            )
            self.repository.append_main_dialogue(event.group_id, "operator", body)
            self.repository.append_main_dialogue(event.group_id, "assistant", reply)
            self.log(event.group_id, "main", "edit reply stored", reply_len=len(reply))
            return reply

        if event.kind == EventKind.CHAT_MODE:
            return self.registry.get(event.group_id).handle_group_message(
                event, simulate_text=event.text
            )

        return self.registry.get(event.group_id).handle_group_message(event)
