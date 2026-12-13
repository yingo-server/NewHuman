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


def test_persona_ledger_separates_constraints_from_facts():
    dialogue = [
        {"role": "operator", "text": "别自来熟，句子短一点"},
        {"role": "operator", "text": "你叫小氾，是群里的运营"},
        {"role": "system", "text": "不要每句都反问"},
        {"role": "operator", "text": "[演练] 这条不是设定"},
    ]
    state = derive(dialogue, [], "normal", "", ["行"])
    assert "长期约束（必须遵守）" in state
    assert "别自来熟" in state and "不要每句都反问" in state
    assert "已知事实（可依据" in state
    assert "你叫小氾" in state
    assert "[演练]" not in state

def test_persona_fact_not_mistaken_for_constraint():
    # A declarative sentence without imperative markers stays a fact.
    state = derive([{"role": "operator", "text": "老张是产品负责人"}], [], "normal", "", [])
    assert "老张是产品负责人" in state
    assert "长期约束" not in state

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
        recent=["A(1)：更早的一句", "A(1)：在？"],
        own=["行"],
        recalled=["(旧) 别废话"],
        latest=["A(1)：在？"],
    )
    builder = ContextBuilder(object())
    main = builder.main("g", ["A(1)：在？"], scene=scene)
    post = builder.post("g", "候选", scene=scene)
    shared = ("[人格状态 — 本轮派生]", "[相关旧话",
              "[我最近发布过的话 — 风格与事实参考]\n行",
              "[最新消息 — 只对这一句负责]\nA(1)：在？")
    for part in shared:
        assert part in main
        assert part in post
    # The trailing window line that duplicates [最新消息] is removed from both.
    assert "更早的一句" in main and "更早的一句" in post
    assert main.count("A(1)：在？") == 1
    assert post.count("A(1)：在？") == 1


def test_dedupe_context_only_drops_trailing_duplicates():
    from newhuman.context import dedupe_context
    recent = ["A：1", "B：2", "A：1"]
    assert dedupe_context(recent, ["A：1"]) == ["A：1", "B：2"]
    assert dedupe_context(recent, []) == recent
    assert dedupe_context(recent, ["无关"]) == recent


def test_dedupe_context_handles_colon_mismatch():
    # Window uses full-width colon, latest batch uses ASCII colon (as produced
    # by repo.recent_context vs pipeline.incoming). Both must still match.
    from newhuman.context import dedupe_context
    recent = ["小林(1234)：今天好累", "小林(1234)：在？"]
    latest = ["小林(1234): 在？"]
    assert dedupe_context(recent, latest) == ["小林(1234)：今天好累"]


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


def test_persona_does_not_misclassify_ordinary_sentences():
    # "要下雨了" and "你在干嘛" must not become constraints/facts.
    state = derive([{"role": "operator", "text": "要下雨了"},
                    {"role": "operator", "text": "你在干嘛"}], [], "normal", "", [])
    assert "长期约束" not in state
    assert "已知事实" not in state
