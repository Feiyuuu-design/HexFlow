"""验证示范样本库、独立评估集与上下文选例，完全不需要模型下载。"""
import json
import pytest

from hexflow.protocol_examples import LESSONS, lesson_messages, select_lessons
from hexflow.protocol_import import parse_draft
from examples.ai_protocol_benchmark import CASES, judge


@pytest.mark.parametrize("case", LESSONS + CASES, ids=lambda case: case.key)
def test_reference_lessons(case):
    # Python 生成字节后再用真正的解析器计算，确保没有错误的参考答案。
    result = parse_draft(json.dumps(case.answer, ensure_ascii=False), case.manual)
    passing, reason = judge(case, result)
    assert passing, reason


def test_holdout_not_in_prompt_examples():
    assert not {x.key for x in CASES} & {x.key for x in LESSONS}
    assert not {x.manual for x in CASES} & {x.manual for x in LESSONS}
    for case in CASES:
        good, bad = select_lessons(case.manual)
        assert good.language == case.language
        assert bad.language == case.language
        assert good.answer["template"] is not None and bad.answer["template"] is None
        messages = lesson_messages(case.manual)
        assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]
        assert case.manual not in "\n".join(m["content"] for m in messages)


def test_heldout_judge_detects_wrong_values():
    case = CASES[0]
    truth = json.loads(json.dumps(case.answer))
    truth["template"]["fields"][0]["scale"] *= 10
    truth["expected"] = []  # A model can omit expected data to evade its own consistency check.
    draft = parse_draft(json.dumps(truth), case.manual)
    assert not draft.blocked
    assert not judge(case, draft)[0]


def test_structural_correction_is_bounded(monkeypatch):
    from hexflow import protocol_import
    from hexflow.protocol_import import ImportDraft
    calls = []
    def fake_request(source, model, correction=""):
        calls.append(correction)
        if not correction:
            raise ValueError("AI draft contains a field overlapping the header or another field: Temperature")
        return ImportDraft(None, "Still insufficient", blocked=True)
    monkeypatch.setattr(protocol_import, "_request_draft", fake_request)
    assert protocol_import.generate_draft(CASES[0].manual).blocked
    assert len(calls) == 2 and "Temperature" in calls[1]
    calls.clear()
    def unsupported(source, model, correction=""):
        calls.append(correction)
        return ImportDraft(None, "Unsupported", blocked=True)
    monkeypatch.setattr(protocol_import, "_request_draft", unsupported)
    assert protocol_import.generate_draft(CASES[0].manual).blocked
    assert calls == [""]


def test_nonstructural_errors_are_not_retried(monkeypatch):
    from hexflow import protocol_import
    calls = []
    def fake_request(*args, **kwargs):
        calls.append(args)
        raise ValueError("Cannot reach local Ollama")
    monkeypatch.setattr(protocol_import, "_request_draft", fake_request)
    with pytest.raises(ValueError, match="Cannot reach"):
        protocol_import.generate_draft(CASES[0].manual)
    assert len(calls) == 1


@pytest.mark.parametrize("source", [
    "Final byte CRC-8/MAXIM.", "Checksum CRC-16/CCITT.", "末尾 CRC-32 校验。", "Final XOR checksum.", "末尾异或校验。",
])
def test_explicit_unsupported_checksums_blocked_without_model(monkeypatch, source):
    from hexflow import protocol_import
    def forbidden(*args, **kwargs):
        pytest.fail("An unsupported checksum must not call the model")
    monkeypatch.setattr(protocol_import, "_request_draft", forbidden)
    result = protocol_import.generate_draft(source)
    assert result.blocked and result.template is None


def test_multiple_checksum_options_require_review():
    from hexflow.protocol_import import unsupported_checksum
    assert not unsupported_checksum("Mode 1 CRC-8; mode 2 CRC-16/MODBUS.")
    assert not unsupported_checksum("CRC-8 not used; no checksum.")


@pytest.mark.parametrize("source", [
    "第1字节的bit0至bit3为压力编号，bit4至bit7为故障码。",
    "第1字节低3位表示等级，高5位表示状态。",
    "Bits: bit 0 through bit 3 state.",
])
def test_explicit_packed_bitfields_blocked_without_model(monkeypatch, source):
    from hexflow import protocol_import
    def forbidden(*args, **kwargs):
        pytest.fail("Packed bitfield range should be blocked before inference")
    monkeypatch.setattr(protocol_import, "_request_draft", forbidden)
    result = protocol_import.generate_draft(source)
    assert result.blocked and result.template is None


@pytest.mark.parametrize("unit", ["none", "unitless", "无", "无单位"])
def test_explicit_unitless_normalization(unit):
    case = next(x for x in CASES if x.key == "en-int8")
    answer = json.loads(json.dumps(case.answer))
    answer["template"]["fields"][0]["unit"] = unit
    draft = parse_draft(json.dumps(answer), case.manual)
    assert judge(case, draft)[0]
