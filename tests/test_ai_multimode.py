"""Check every new import path without depending on nondeterministic inference."""
import json
from pathlib import Path

import pytest

from hexflow import protocol_import as ai
from hexflow.protocol import save_template, load_template, decode_template_frame
from hexflow.text_protocol import encode_manual_line


def example(mode):
    """Use deterministic sample answers to check the real validators."""
    messages = ai.alternate_lessons(mode)
    source = messages[0]["content"].split("\n", 1)[1]
    return json.loads(messages[1]["content"]), source


def parse(mode, obj=None, source=None):
    expected, manual = example(mode)
    return ai.parse_draft(json.dumps(expected if obj is None else obj),
                          manual if source is None else source, mode)


@pytest.mark.parametrize("mode,readings", [
    ("ascii", {"Pressure": 4.2, "Count": 7}),
    ("variable", {"Force": -5}),
])
def test_import_round_trip(mode, readings, tmp_path):
    draft = parse(mode)
    assert not draft.blocked
    assert dict(draft.decoded) == pytest.approx(readings)
    assert len(draft.matched) == len(readings)
    assert draft.template.read_request is None
    path = tmp_path / "draft.json"
    save_template(path, draft.template)
    template = load_template(path)
    sample = (encode_manual_line(draft.sample_text, template.text) if mode == "ascii"
              else bytes.fromhex(draft.sample_hex))
    assert decode_template_frame(sample, template) == pytest.approx(readings)


@pytest.mark.parametrize("mode", ["ascii", "variable"])
@pytest.mark.parametrize("problem", ["invented_sample", "mismatched_reading", "invented_quote", "insufficient"])
def test_unusable_drafts(mode, problem):
    obj, source = example(mode)
    key = "sample_text" if mode == "ascii" else "sample_hex"
    if problem == "invented_sample":
        source = source.replace(obj[key], "not provided")
    elif problem == "mismatched_reading":
        obj["expected"][0]["value"] = 12345
    elif problem == "invented_quote":
        obj["template"]["fields"][0]["evidence"] = "not in the manual"
    else:
        obj["status"] = "insufficient"
    assert parse(mode, obj, source).blocked


@pytest.mark.parametrize("problem", ["duplicate", "column_outside", "bad_terminator", "checksum", "extra_key"])
def test_ascii_invalid_structure(problem):
    obj, _ = example("ascii")
    fields = obj["template"]["fields"]
    spec = obj["template"]["text"]
    if problem == "duplicate":
        fields[1]["column"] = 0
    elif problem == "column_outside":
        fields[1]["column"] = 2
    elif problem == "bad_terminator":
        spec["line_ending"] = "AUTO"
    elif problem == "checksum":
        spec["no_checksum"] = False
    else:
        spec["code"] = "print('never executed')"
    with pytest.raises(ValueError):
        parse("ascii", obj)


@pytest.mark.parametrize("problem", ["length_overlap", "header_overlap", "length_size", "bounds", "crc_type"])
def test_variable_invalid_structure(problem):
    obj, _ = example("variable")
    spec = obj["template"]["variable"]
    if problem == "length_overlap":
        obj["template"]["fields"][0]["byte_offset"] = 1
    elif problem == "header_overlap":
        obj["template"]["fields"][0]["byte_offset"] = 0
    elif problem == "length_size":
        spec["length_size"] = 3
    elif problem == "bounds":
        spec["max_frame_length"] = 4097
    else:
        spec["crc16"] = "no"
    with pytest.raises(ValueError):
        parse("variable", obj)


def test_wrong_length_blocked():
    obj, source = example("variable")
    old = obj["sample_hex"]
    obj["sample_hex"] = old.replace("C1 03", "C1 04")
    assert parse("variable", obj, source.replace(old, obj["sample_hex"])).blocked


def test_ascii_malformed_record_blocked():
    obj, source = example("ascii")
    old = obj["sample_text"]
    obj["sample_text"] = "DATA=NaN|7"
    assert parse("ascii", obj, source.replace(old, obj["sample_text"])).blocked


@pytest.mark.parametrize("source,mode", [
    (ai.DEMO_MANUAL, "fixed"), (ai.DEMO_MANUAL_ASCII, "ascii"),
    (ai.DEMO_MANUAL_VARIABLE, "variable"), ("ASCII and variable-length responses", None),
])
def test_selection(source, mode, monkeypatch):
    calls = []
    def fake(source, model, correction="", mode="fixed"):
        calls.append(mode)
        return ai.ImportDraft(None, "mock", blocked=True)
    monkeypatch.setattr(ai, "_request_draft", fake)
    ai.generate_draft(source)
    assert calls == ([] if mode is None else [mode])


@pytest.mark.parametrize("mode", ["ascii", "variable"])
def test_editor_import(mode, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from hexflow.import_dialog import ImportDialog
    from hexflow.protocol_editor import ProtocolEditor
    app = QApplication.instance() or QApplication([])
    editor = ProtocolEditor(Path(__file__).resolve().parents[1] / "protocols" / "example_sensor.json")
    dialog = ImportDialog(editor)
    try:
        draft = parse(mode)
        dialog._on_generation_finished(draft, None)
        assert not dialog.load_button.isEnabled()
        dialog.confirm_review.setChecked(True)
        assert dialog.load_button.isEnabled()
        editor.load_import_draft(draft)
        assert editor.hex_input.toPlainText() == (draft.sample_text or draft.sample_hex)
        dialog.mode.setCurrentIndex(dialog.mode.findData(mode))
        assert not dialog.load_button.isEnabled()
    finally:
        dialog.close()
        editor.close()


@pytest.mark.parametrize("outcome", ["success", "inference_error", "worker_setup_error"])
def test_generate_click_delivers_worker_completion(outcome, monkeypatch):
    """真正点击按钮、进入 Qt 线程池并等待信号，而不是直接调用完成回调。"""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QElapsedTimer, QThread
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from hexflow import import_dialog
    app = QApplication.instance() or QApplication([])
    dialog = import_dialog.ImportDialog()
    draft = parse("ascii")
    calls = []

    def fake_generate(source, model, mode):
        # 生成模型在非 GUI 线程中运行。
        calls.append(QThread.currentThread() != app.thread())
        assert mode == "ascii"
        if outcome == "inference_error":
            raise ValueError("Simulated inference error")
        return draft

    monkeypatch.setattr(import_dialog, "generate_draft", fake_generate)
    if outcome == "worker_setup_error":
        def fail_worker(*args):
            raise RuntimeError("Simulated worker setup error")
        monkeypatch.setattr(import_dialog, "ImportWorker", fail_worker)

    try:
        dialog.demo_ascii_button.click()
        dialog.generate_button.click()
        timer = QElapsedTimer()
        timer.start()
        while dialog.busy and timer.elapsed() < 5000:
            QTest.qWait(10)
        assert not dialog.busy
        assert dialog.generate_button.isEnabled() and dialog.cancel_button.isEnabled()
        assert calls == ([] if outcome == "worker_setup_error" else [True])
        if outcome == "success":
            assert dialog.draft == draft
            assert dialog.confirm_review.isEnabled()
            dialog.confirm_review.setChecked(True)
            assert dialog.load_button.isEnabled()
            # 原生 finished(int) 信号仍然可用。
            accepted = []
            dialog.finished.connect(accepted.append)
            dialog.load_button.click()
            assert accepted == [1]
        else:
            assert dialog.draft is None
            assert not dialog.load_button.isEnabled()
            assert "Simulated" in dialog.status.text()
    finally:
        dialog.close()
