"""Test the no-code editor and protocol round trips without hardware."""
import json
import os
from pathlib import Path

import pytest

from hexflow.parser import FieldSpec
from hexflow.protocol import (
    ProtocolTemplate, FramingSpec, validate_template, save_template, load_template,
    load_fields, decode_template_frame,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "protocols" / "example_sensor.json"
FRAME = bytes.fromhex("AA 02 E8 03 FF 9C 0B B8 4D 9C")


def test_round_trip_with_optional_framing(tmp_path):
    older = load_template(EXAMPLE)
    assert older.framing is None
    template = ProtocolTemplate("Test", older.fields, FramingSpec(b"\xaa\x02", 10, True))
    path = tmp_path / "custom.json"
    save_template(path, template)
    assert load_template(path) == template
    assert load_fields(path) == list(template.fields)
    result = decode_template_frame(FRAME, template)
    assert result == pytest.approx({"Distance": 1000, "Temperature": -10, "Voltage": 3})
    assert json.loads(path.read_text())["framing"]["header"] == "AA 02"


@pytest.mark.parametrize("field", [
    FieldSpec("", 0, "uint8"),
    FieldSpec("a", -1, "uint8"),
    FieldSpec("a", True, "uint8"),
    FieldSpec("a", 0.5, "uint8"),
    FieldSpec("a", 0, "unknown"),
    FieldSpec("a", 0, "uint8", endian="middle"),
    FieldSpec("a", 0, "uint8", scale=float("nan")),
    FieldSpec("a", 0, "uint8", scale="1"),
    FieldSpec("a", 0, "uint8", value_offset=float("inf")),
    FieldSpec("a", 7, "uint16"),
])
def test_invalid_protocol_fields(field):
    with pytest.raises(ValueError):
        validate_template(ProtocolTemplate("test", (field,), FramingSpec(b"\xaa", 10, True)))


def test_invalid_save_keeps_existing_file(tmp_path):
    path = tmp_path / "protocol.json"
    path.write_text("original", encoding="utf-8")
    with pytest.raises(ValueError):
        save_template(path, ProtocolTemplate("test", ()))
    assert path.read_text() == "original"


def test_decode_template_rejects_header_length_and_crc():
    template = ProtocolTemplate("test", load_template(EXAMPLE).fields, FramingSpec(b"\xaa\x02", 10, True))
    for invalid, message in [
        (FRAME[:-1], "Expected 10"),
        (b"\xbb"+FRAME[1:], "header"),
        (FRAME[:-1]+b"\x00", "CRC"),
    ]:
        with pytest.raises(ValueError, match=message):
            decode_template_frame(invalid, template)


def test_no_duplicate_fields():
    field = FieldSpec("same", 0, "uint8")
    with pytest.raises(ValueError, match="Duplicate"):
        validate_template(ProtocolTemplate("test", (field, field)))


# GUI tests run offscreen, using the same real Qt components.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
GUI_AVAILABLE = True
try:
    from PySide6.QtWidgets import QApplication
    import pyqtgraph
    from hexflow.gui import FrameDecoder
    from hexflow.live_panel import LivePanel
    from hexflow.protocol_editor import ProtocolEditor
except ImportError:
    GUI_AVAILABLE = False


@pytest.mark.skipif(not GUI_AVAILABLE, reason="Optional GUI dependencies not installed")
def test_editor_example_edit_save_and_apply(tmp_path):
    app = QApplication.instance() or QApplication([])
    editor = ProtocolEditor(EXAMPLE)
    manual = FrameDecoder()
    live = LivePanel(EXAMPLE)
    try:
        editor.test_button.click()
        assert editor.results.item(0, 2).text() == "1000"
        assert editor.results.item(2, 2).text() == "3"

        # 修改比例系数并确认使用同一解析引擎重新计算。
        editor.fields_table.item(0, 5).setText("0.1")
        assert editor.results.rowCount() == 0
        editor.test_button.click()
        assert editor.results.item(0, 2).text() == "100"
        path = tmp_path / "sensor.json"
        editor.save_to(path)
        assert editor.use_button.isEnabled()

        emitted = []
        editor.use_requested.connect(emitted.append)
        editor.use_button.click()
        assert emitted == [str(path)]
        template = load_template(path)
        manual.set_protocol(path)
        manual.hex_input.setPlainText(FRAME.hex(" "))
        manual.decode()
        assert manual.results.item(0, 1).text() == "100"
        assert not manual.crc_checkbox.isEnabled()
        live.set_protocol(path, template)
        assert live.header.text() == "AA 02"
        assert live.frame_length.value() == 10
        assert live.crc.isChecked()

        editor.fields_table.item(0, 1).setText("8")
        editor.test_button.click()
        assert "exceeds frame length" in editor.status.text()
        assert not editor.use_button.isEnabled()
    finally:
        live.disconnect_serial()
        live.plot_panel.close()
        live.close()
        manual.close()
        editor.close()


@pytest.mark.skipif(not GUI_AVAILABLE, reason="Optional GUI dependencies not installed")
def test_editor_row_type_width_and_legacy_template():
    app = QApplication.instance() or QApplication([])
    editor = ProtocolEditor(EXAMPLE)
    try:
        editor.show_template(load_template(EXAMPLE), EXAMPLE)
        assert not editor.fixed.isChecked()
        editor.add_button.click()
        row = editor.fields_table.rowCount()-1
        editor.fields_table.cellWidget(row, 2).setCurrentText("float64")
        assert editor.fields_table.item(row, 3).text() == "8"
        editor.fields_table.selectRow(0)
        editor.remove_button.click()
        assert editor.fields_table.rowCount() == 3
        row = editor.fields_table.rowCount()-1
        editor.fields_table.cellWidget(row, 2).setCurrentText("uint32")
        assert editor.fields_table.item(row, 3).text() == "4"
        assert editor.read_template().framing is None
    finally:
        editor.close()


@pytest.mark.parametrize("framing", [
    FramingSpec(b"", 8, False),
    FramingSpec(b"\xaa\x02", 3, True),
    FramingSpec(b"\xaa", True, False),
    FramingSpec(b"\xaa", 4097, False),
    FramingSpec(b"\xaa", 8, "false"),
])
def test_invalid_framing(framing):
    with pytest.raises(ValueError):
        validate_template(ProtocolTemplate("test", (FieldSpec("a", 0, "uint8"),), framing))


@pytest.mark.skipif(not GUI_AVAILABLE, reason="Optional GUI dependencies not installed")
def test_application_applies_saved_template_only_while_disconnected(tmp_path):
    from hexflow.gui import HexFlowWindow
    app = QApplication.instance() or QApplication([])
    window = HexFlowWindow()
    try:
        path = tmp_path / "new-device.json"
        window.editor.save_to(path)
        window.live.port.setEditText("loop://")
        window.live.connect_serial()
        assert window.live.connection is not None
        previous = window.manual.protocol_path.text()
        window.editor.use_button.click()
        assert window.manual.protocol_path.text() == previous
        assert "Disconnect" in window.editor.status.text()
        window.live.disconnect_serial()
        window.editor.use_button.click()
        assert window.manual.protocol_path.text() == str(path)
        assert window.live.protocol_path.text() == str(path)
        assert "Applied" in window.editor.status.text()
    finally:
        window.close()
