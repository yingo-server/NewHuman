from __future__ import annotations

from newhuman.context.state import StateDerivator
from newhuman.domain.events import GroupEvent, EventKind


def test_state_streak():
    d = StateDerivator()
    ev = GroupEvent(kind=EventKind.GROUP_MESSAGE, group_id="g", sender_id="u", text="x")
    s = d.derive(["a", "b", "c"], ev)
    assert s.streak == 3
    assert s.patience == "low"


def test_state_question_shape():
    d = StateDerivator()
    ev = GroupEvent(kind=EventKind.GROUP_MESSAGE, group_id="g", sender_id="u", text="really?")
    s = d.derive([], ev)
    assert s.last_shape == "question"
