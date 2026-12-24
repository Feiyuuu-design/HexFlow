"""无需下载模型的协议导入验证；实际 Ollama 推理另行验收。"""
import json
import os
from pathlib import Path

import pytest

from hexflow.protocol_import import MODELS, parse_draft, generate_draft, MAX_SOURCE_CHARS

SOURCE = """Device SEN0600 example (address 1).
Response header 01 03 04, 9 bytes total, CRC-16/MODBUS.
Soil moisture: bytes 3–4, uint16 big-endian, scale 0.1 %.
Temperature: bytes 5–6, int16 big-endian, scale 0.1 °C.
Known response: 01 03 04 01 E6 FF 9F 1B A0.
Expected soil moisture 48.6%, temperature -9.7 °C.
"""


def output():
    return {
        "status": "draft", "notes": "One fixed address-1 response.",
        "template": {
            "name": "SEN0600",
            "framing": {"header": "01 03 04", "frame_length": 9, "crc16": True,
                        "evidence": "Response header 01 03 04, 9 bytes total, CRC-16/MODBUS."},
            "fields": [
                {"name": "Soil moisture", "byte_offset": 3, "data_type": "uint16", "endian": "big",
                 "scale": 0.1, "value_offset": 0, "unit": "%",
                 "evidence": "Soil moisture: bytes 3–4, uint16 big-endian, scale 0.1 %."},
                {"name": "Temperature", "byte_offset": 5, "data_type": "int16", "endian": "big",
                 "scale": 0.1, "value_offset": 0, "unit": "°C",
                 "evidence": "Temperature: bytes 5–6, int16 big-endian, scale 0.1 °C."},
            ],
        },
        "sample_hex": "01 03 04 01 E6 FF 9F 1B A0",
        "expected": [{"field": "Soil moisture", "value": 48.6},
                     {"field": "Temperature", "value": -9.7}],
    }


def parse(obj, source=SOURCE):
    return parse_draft(json.dumps(obj, ensure_ascii=False), source)


def test_known_sensor_output():
    draft = parse(output())
    assert not draft.blocked
    assert not draft.warnings
    assert dict(draft.decoded) == pytest.approx({"Soil moisture": 48.6, "Temperature": -9.7})
    assert len(draft.matched) == 2


@pytest.mark.parametrize("sample", ["01030401E6FF9F1BA0", "0x01, 0x03, 0x04, 0x01, 0xE6, 0xFF, 0x9F, 0x1B, 0xA0"])
def test_common_document_sample_notation(sample):
    draft = parse(output(), SOURCE.replace(output()["sample_hex"], sample))
    assert not draft.blocked


def test_mismatch_and_invented_sample_are_blocked():
    obj = output()
    obj["expected"][0]["value"] = 999
    assert parse(obj).blocked
    assert parse(output(), SOURCE.replace(output()["sample_hex"], "unavailable")).blocked
    obj = output()
    obj["sample_hex"] = "01 03 04 01 E6 FF 9F 1B FF"
    assert parse(obj, SOURCE.replace(output()["sample_hex"], obj["sample_hex"])).blocked


def test_incomplete_and_unverified_draft():
    obj = output()
    obj["sample_hex"] = ""
    obj["expected"] = []
    draft = parse(obj)
    assert draft.template and not draft.blocked and not draft.decoded and draft.warnings
    # 即使模型附带貌似正确的配置，也不得接受 insufficient 的输出。
    obj["status"] = "insufficient"
    draft = parse(obj)
    assert draft.blocked and draft.template is None


@pytest.mark.parametrize("change", ["header_overlap", "field_overlap", "invalid_crc", "unknown_type", "unexpected_key", "bad_scale"])
def test_invalid_ai_schema_and_fields(change):
    obj = output()
    fields = obj["template"]["fields"]
    if change == "header_overlap":
        fields[0]["byte_offset"] = 2
    elif change == "field_overlap":
        fields[1]["byte_offset"] = 4
    elif change == "invalid_crc":
        obj["template"]["framing"]["crc16"] = "yes"
    elif change == "unknown_type":
        fields[0]["data_type"] = "bitfield"
    elif change == "unexpected_key":
        fields[0]["code"] = "print('never execute')"
    else:
        fields[0]["scale"] = True
    with pytest.raises(ValueError):
        parse(obj)


def test_source_and_model_limits():
    with pytest.raises(ValueError, match="10,000"):
        parse(output(), "a"*(MAX_SOURCE_CHARS+1))
    with pytest.raises(ValueError, match="supported local"):
        generate_draft(SOURCE, "some-cloud-model")


def test_loopback_api_contract(monkeypatch):
    calls = []
    class Response:
        status = 200
        def read(self, maximum):
            return json.dumps({"done": True, "done_reason": "stop", "message": {"content": json.dumps(output())}}).encode()
    class Connection:
        def __init__(self, host, port, timeout):
            assert host == "127.0.0.1" and port == 11434
        def request(self, method, path, body, headers):
            assert method == "POST" and path == "/api/chat"
            request = json.loads(body)
            assert request["stream"] is False
            assert request["model"] == MODELS[0]
            assert request["format"]["additionalProperties"] is False
            assert SOURCE.strip() in request["messages"][-1]["content"]
            calls.append(request)
        def getresponse(self):
            return Response()
        def close(self):
            calls.append("closed")
    monkeypatch.setattr("hexflow.protocol_import.http.client.HTTPConnection", Connection)
    assert not generate_draft(SOURCE).blocked
    assert len(calls) == 2


def test_pdf_and_draft_editor(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    from PySide6.QtWidgets import QApplication
    from hexflow.desktop_smoke import write_smoke_pdf
    from hexflow.import_dialog import read_manual, ImportDialog
    from hexflow.protocol_editor import ProtocolEditor
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "manual.pdf"
    write_smoke_pdf(path, "Known response 01 03 04")
    assert "Known response 01 03 04" in read_manual(path)
    path.unlink()  # Windows must permit deleting the imported source immediately.
    write_smoke_pdf(path, "")
    with pytest.raises(ValueError, match="no text layer"):
        read_manual(path)
    path.unlink()
    path.write_bytes(b"Invalid PDF")
    with pytest.raises(ValueError, match="PDF could not be opened"):
        read_manual(path)
    path.unlink()
    manual = tmp_path / "manual.txt"
    manual.write_text(SOURCE, encoding="utf-8")
    assert read_manual(manual) == SOURCE
    editor = ProtocolEditor(Path(__file__).resolve().parents[1] / "protocols" / "example_sensor.json")
    dialog = ImportDialog(editor)
    try:
        dialog._on_generation_finished(parse(output()), None)
        assert not dialog.load_button.isEnabled()
        dialog.confirm_review.setChecked(True)
        assert dialog.load_button.isEnabled()
        editor.load_import_draft(dialog.draft)
        assert editor.dirty and editor.saved_path is None and not editor.use_button.isEnabled()
        assert editor.results.item(0, 2).text() == "48.6"
        assert editor.results.item(1, 2).text() == "-9.7"
        destination = tmp_path / "generated.json"
        editor.save_to(destination)
        assert destination.exists() and editor.use_button.isEnabled()
        dialog.source.setPlainText("New manual")
        assert dialog.draft is None and not dialog.load_button.isEnabled()
        dialog.demo_zh_button.click()
        assert "光照强度" in dialog.source.toPlainText()
    finally:
        dialog.close()
        editor.close()


def test_pdf_rejects_encrypted_and_too_many_pages(tmp_path):
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    from pypdf import PdfWriter
    from hexflow.import_dialog import read_manual, MAX_PAGES
    path = tmp_path / "encrypted.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=144, height=144)
    writer.encrypt("test-password")
    writer.write(path)
    with pytest.raises(ValueError, match="PDF could not be opened"):
        read_manual(path)
    path.unlink()
    writer = PdfWriter()
    for _ in range(MAX_PAGES + 1):
        writer.add_blank_page(width=144, height=144)
    writer.write(path)
    with pytest.raises(ValueError, match="exceeds 80 pages"):
        read_manual(path)
    path.unlink()
