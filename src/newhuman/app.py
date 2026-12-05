from __future__ import annotations

from newhuman.context.assembler import ContextAssembler
from newhuman.context.state import StateDerivator
from newhuman.domain.events import EventKind
from newhuman.llm.openai_client import OpenAIClient
from newhuman.main.simulator import Extractor, Simulator
from newhuman.memory.embedding import EmbeddingMemory
from newhuman.memory.retriever import Retriever
from newhuman.memory.store import CorrectionMemory, OwnFinalMemory, ShortTermMemory
from newhuman.persona.manager import PersonaManager
from newhuman.post.gate import PostGate
from newhuman.publish.publisher import Publisher
from newhuman.runtime.group_runtime import GroupRuntime
from newhuman.runtime.registry import RuntimeRegistry
from newhuman.store.db import make_engine
from newhuman.store.repositories.repository import Repository


class App:
    def __init__(self, settings):
        self.settings = settings
        self.engine, self.Session = make_engine(settings.db_path)
        self.client = OpenAIClient(settings)
        self.embedding = None
        try:
            import chromadb

            chroma = chromadb.PersistentClient(path=settings.chroma_path)
            self.embedding = EmbeddingMemory(chroma)
        except Exception:
            self.embedding = None

        self.short = ShortTermMemory()
        self.registry = RuntimeRegistry(self.build_runtime)

    def build_runtime(self, group_id: str) -> GroupRuntime:
        session = self.Session()
        repo = Repository(session)
        own = OwnFinalMemory(repo)
        corrections = CorrectionMemory(repo)
        retriever = Retriever(own, corrections, self.short, self.embedding)
        return GroupRuntime(
            group_id=group_id,
            repository=repo,
            persona_manager=PersonaManager(repo),
            simulator=Simulator(self.client, self.settings),
            extractor=Extractor(),
            post_gate=PostGate(self.client, self.settings),
            publisher=Publisher(PrintSender(), repo, own, self.embedding, self.client),
            retriever=retriever,
            context_assembler=ContextAssembler(),
            state_derivator=StateDerivator(),
            short_memory=self.short,
        )

    def handle_event(self, event: GroupEvent):
        if event.kind == EventKind.EDIT_COMMAND:
            if not event.metadata.get("authorized"):
                return None
            return self.registry.get(event.group_id).handle_edit(event.text, event.sender_id)
        return self.registry.get(event.group_id).handle_group_message(event)
