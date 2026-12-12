from newhuman.post.gate import normalize, strip_stage
from newhuman.runtime.persona import derive


def test_persona_state_is_derived_and_compact():
    dialogue = [
        {"role": "operator", "text": "别自来熟，句子短一点"},
        {"role": "assistant", "text": "明白，保持距离感，少用客套"},
        {"role": "operator", "text": "[演练] 这一条不该进人格"},
        {"role": "system", "text": "不要每句都反问"},
    ]
    state = derive(dialogue, ["A(1234)：在？"], "flame", "A", ["行", "别废话"])
    assert "角色框架：你在扮演" in state
    assert "本轮模式：只回击" in state
    assert "别自来熟" in state and "不要每句都反问" in state
    assert "[演练]" not in state
    assert "平均" in state


def test_stage_directions_are_removed():
    assert strip_stage("（叹气）好吧") == "好吧"
    assert strip_stage("*耸肩* 随你") .strip() == "随你"
    assert strip_stage("（2024）年报") == "（2024）年报"


def test_normalize_strips_stage_before_markdown():
    assert normalize("**（冷笑）** 随便") == "随便"


def test_main_and_post_share_exact_persona_scene():
    from newhuman.context import ContextBuilder, TurnScene

    scene = TurnScene(
        persona_state="[人格状态 — 本轮派生]\n角色框架：你在扮演",
        recent=["A(1)：在？"],
        own=["行"],
        recalled=["(旧) 别废话"],
    )
    builder = ContextBuilder(object())
    main = builder.main("g", ["A(1)：在？"], scene=scene)
    post = builder.post("g", "候选", scene=scene)
    for part in ("[人格状态 — 本轮派生]", "[群聊上下文]\nA(1)：在？",
                 "[我最近发布过的话]\n行", "[相关旧话"):
        assert part in main
        assert part in post
