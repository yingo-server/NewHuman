import pytest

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
    assert "最近原句" in state


def test_stage_directions_are_removed():
    assert strip_stage("（叹气）好吧") == "好吧"
    assert strip_stage("*耸肩* 随你") .strip() == "随你"
    assert strip_stage("（2024）年报") == "（2024）年报"
    assert strip_stage("（说实话我有点无语）") == "（说实话我有点无语）"


def test_normalize_strips_stage_before_markdown():
    assert normalize("**（冷笑）** 随便") == "随便"


def test_main_and_post_share_exact_persona_scene():
    from newhuman.context import ContextBuilder, TurnScene

    scene = TurnScene(
        persona_state="[人格状态 — 本轮派生]\n角色框架：你在扮演",
        recent=["A(1)：在？"],
        own=["行"],
        recalled=["(旧) 别废话"],
        latest=["A(1)：在？"],
    )
    builder = ContextBuilder(object())
    main = builder.main("g", ["A(1)：在？"], scene=scene)
    post = builder.post("g", "候选", scene=scene)
    for part in ("[人格状态 — 本轮派生]", "[群聊上下文]\nA(1)：在？",
                 "[我最近发布过的话]\n行", "[相关旧话", "[最新消息]\nA(1)：在？"):
        assert part in main
        assert part in post


@pytest.mark.asyncio
async def test_normal_one_off_replace_is_downgraded(fake_llm):
    from newhuman.post.gate import PostGate
    from newhuman.settings import Settings

    fake_llm.judge('{"decision":"replace","final_text":"改写版","category":"normal",'
                   '"recurrence":"one_off","reason":"prefer shorter","memo":""}')
    gate = PostGate(fake_llm, Settings.from_env())
    result = await gate.audit("原句", "上下文 [最新返回结果] 原句 只输出一个 JSON 对象。")
    assert result.decision == "pass"
    assert result.final_text == "原句"


@pytest.mark.asyncio
async def test_injection_replace_is_still_allowed(fake_llm):
    from newhuman.post.gate import PostGate
    from newhuman.settings import Settings

    fake_llm.judge('{"decision":"replace","final_text":"已修正","category":"injection",'
                   '"recurrence":"one_off","reason":"injection","memo":""}')
    gate = PostGate(fake_llm, Settings.from_env())
    result = await gate.audit("原句", "上下文 只输出一个 JSON 对象。")
    assert result.decision == "replace"
    assert result.final_text == "已修正"
