from __future__ import annotations

from newhuman.domain.events import EventKind, GroupEvent
from newhuman.domain.persona import Persona
from newhuman.persona.versioning import apply_simple_patch


def test_persona_patch_increments_version():
    p = Persona(name="A")
    q = apply_simple_patch(p, "make it sarcastic 毒舌")
    assert q.version == p.version + 1
    assert any(t.name == "sarcastic" for t in q.traits)


def test_correction_patch():
    p = Persona(name="A")
    q = apply_simple_patch(p, "别叫兄弟")
    assert any("brothers" in f for f in q.flaws)


def test_group_event_kind():
    e = GroupEvent(kind=EventKind.GROUP_MESSAGE, group_id="g", sender_id="u", text="x")
    assert e.kind == EventKind.GROUP_MESSAGE
