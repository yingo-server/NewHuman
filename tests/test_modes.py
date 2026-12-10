from newhuman.runtime.modes import detect, fast_modes


def test_mode_detection_is_explainable():
    assert detect("你他妈闭嘴") == "flame"
    assert detect("为什么你觉得这个方案更好，证据呢") == "debate"
    assert detect("哈哈这也太搞笑了") == "banter"
    assert detect("今天吃什么") == "normal"


def test_fast_modes_are_configurable():
    class S:
        fast_path_enabled = True
        fast_path_modes = "flame, debate"
    assert fast_modes(S()) == {"flame", "debate"}
    S.fast_path_enabled = False
    assert fast_modes(S()) == set()
