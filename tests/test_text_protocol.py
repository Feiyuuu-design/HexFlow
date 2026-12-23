"""Verify delimited records, malformed input recovery and desktop workflows."""
import csv
from pathlib import Path
import os
import json
import pytest

from hexflow.protocol import load_template, save_template, decode_template_frame, validate_template, ProtocolTemplate, FramingSpec, load_fields
from hexflow.text_protocol import TextFieldSpec, TextFramingSpec, DelimitedLineBuffer, MAX_LINE_BYTES, encode_manual_line

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "protocols" / "example_ascii.json"
GOOD = b"MEAS:23.5,48.6,3.29\r\n"


@pytest.fixture
def template():
    return load_template(EXAMPLE)


def test_json_roundtrip(template, tmp_path):
    path = tmp_path / "ascii.json"
    save_template(path, template)
    assert load_template(path) == template
    assert decode_template_frame(GOOD, template) == pytest.approx(
        {"Temperature": 23.5, "Humidity": 48.6, "Voltage": 3.29})
    with pytest.raises(ValueError, match="desktop"):
        load_fields(path)


@pytest.mark.parametrize("raw", [
    b"MEAS:23,48\r\n", b"MEAS:23,48,\r\n", b"MEAS:NaN,48,3\r\n",
    b"MEAS:1e999,48,3\r\n", b"OTHER:23,48,3\r\n", b"MEAS:23,48,3\n",
    b"MEAS:23,48,3\r\nMEAS:24,49,3\r\n", b"MEAS:23,\xff,3\r\n",
    b'MEAS:"23",48,3\r\n', b"MEAS:1_000,48,3\r\n", b"MEAS:23,48,3,4\r\n",
    b"MEAS:23,48,3\x00\r\n", b"MEAS:23,48,3"
])
def test_reject_bad_records(template, raw):
    with pytest.raises(ValueError):
        decode_template_frame(raw, template)


@pytest.mark.parametrize("separator,raw_sep", [(",", b","), (";", b";"), ("|", b"|"), ("TAB", b"\t")])
@pytest.mark.parametrize("ending,raw_end", [("LF", b"\n"), ("CR", b"\r"), ("CRLF", b"\r\n")])
def test_formats(separator, raw_sep, ending, raw_end):
    t = ProtocolTemplate("Example", (TextFieldSpec("X", 1, "int", 0.1, 1), TextFieldSpec("Y", 0)), text=TextFramingSpec(separator, ending, 2))
    assert decode_template_frame(b"-2.5e1" + raw_sep + b"+10" + raw_end, t) == {"X": 2, "Y": -25}


def test_integer_rejects_fraction():
    t = ProtocolTemplate("int", (TextFieldSpec("X", 0, "int"),), text=TextFramingSpec(columns=1))
    with pytest.raises(ValueError):
        decode_template_frame(b"1.2\n", t)


@pytest.mark.parametrize("spec", [
    TextFramingSpec(separator=":"), TextFramingSpec(line_ending="AUTO"), TextFramingSpec(columns=0),
    TextFramingSpec(columns=True), TextFramingSpec(prefix="温度"), TextFramingSpec(prefix="a\n")
])
def test_invalid_spec(spec):
    with pytest.raises(ValueError):
        validate_template(ProtocolTemplate("invalid", (TextFieldSpec("X", 0),), text=spec))


def test_invalid_column_and_mixed_binary():
    with pytest.raises(ValueError):
        validate_template(ProtocolTemplate("invalid", (TextFieldSpec("X", 2),), text=TextFramingSpec()))
    with pytest.raises(ValueError):
        validate_template(ProtocolTemplate("invalid", (TextFieldSpec("X", 0),), FramingSpec(b"AA", 4), text=TextFramingSpec()))


def test_manual_line(template):
    assert encode_manual_line("MEAS:23.5,48.6,3.29", template.text) == GOOD
    with pytest.raises(ValueError):
        encode_manual_line("MEAS:23.5\n", template.text)


def test_buffer_recover(template):
    buffer = DelimitedLineBuffer(template.text.terminator, lambda frame: decode_template_frame(frame, template))
    assert buffer.feed(GOOD[:5]) == []
    assert buffer.feed(GOOD[5:-1]) == []
    assert buffer.feed(b"\nBAD\r\n" + GOOD + b"MEAS:-1e2,12,5\r\n") == [GOOD, GOOD, b"MEAS:-1e2,12,5\r\n"]
    assert buffer.rejected_frames == 1
    assert buffer.discarded_bytes == 5
    assert buffer.pending_bytes == 0


def test_oversize_split_crlf(template):
    buffer = DelimitedLineBuffer(b"\r\n", lambda frame: decode_template_frame(frame, template))
    assert buffer.feed(b"x" * MAX_LINE_BYTES) == []
    assert buffer.feed(b"garbage\r") == []
    assert buffer.pending_bytes == 1 and buffer.rejected_frames == 1
    assert buffer.feed(b"\n" + GOOD) == [GOOD]
    assert buffer.discarded_bytes == MAX_LINE_BYTES + 9
    assert buffer.pending_bytes == 0 and buffer.rejected_frames == 1


def test_oversize_complete(template):
    buffer = DelimitedLineBuffer(b"\r\n", lambda frame: decode_template_frame(frame, template))
    assert buffer.feed(b"x" * MAX_LINE_BYTES + b"\r\n" + GOOD) == [GOOD]
    assert buffer.rejected_frames == 1 and buffer.discarded_bytes == MAX_LINE_BYTES + 2


def test_desktop_ascii(template, tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    from PySide6.QtWidgets import QApplication
    from hexflow.gui import FrameDecoder
    from hexflow.protocol_editor import ProtocolEditor
    from hexflow.live_panel import LivePanel
    from hexflow.template_library import ENTRIES
    app = QApplication.instance() or QApplication([])
    entry = next(e for e in ENTRIES if e.filename == "example_ascii.json")
    default = ROOT / "protocols" / "example_sensor.json"
    manual = FrameDecoder()
    editor = ProtocolEditor(default)
    live = LivePanel(default)
    try:
        manual.load_library_entry(entry)
        manual.decode()
        assert manual.results.item(0, 1).text() == "23.5"
        assert manual.results.item(1, 1).text() == "48.6"
        editor.show_template(template)
        editor.hex_input.setPlainText(entry.sample)
        editor.test_frame()
        assert editor.results.item(0, 1).text() == "23.5"
        assert editor.read_template() == template
        saved = tmp_path / "custom.json"
        editor.save_to(saved)
        assert load_template(saved) == template
        # 模拟传感器回环，不自动发送任何数据；手动查询与错误恢复。
        live.prepare_ascii_demo()
        assert live.tx_mode.currentText() == "ASCII"
        assert live.tx_ending.currentData() == "CRLF"
        live.connect_serial()
        assert live.connection is not None and live.connection.in_waiting == 0
        path = tmp_path / "measurements.csv"
        live.start_recording(path)
        live.send_command()
        live.poll_serial()
        assert live.accepted == 1
        assert live.results.item(0, 1).text() == "23.5"
        live.connection.write(b"BAD\r\n" + b"MEAS:-1.2e2,50,1.2\r")
        live.poll_serial()
        assert live.accepted == 1 and live.buffer.rejected_frames == 1
        live.connection.write(b"\n")
        live.poll_serial()
        assert live.accepted == 2 and live.connection is not None
        assert live.results.item(0, 1).text() == "-120"
        assert len(live.plot_panel.samples) == 2
        live.disconnect_serial()
        with path.open(encoding="utf-8-sig") as file:
            rows = list(csv.reader(file))
        assert len(rows) == 3
        # 同一个窗口能恢复二进制协议，旧功能不受影响。
        live.set_protocol(ROOT / "protocols" / "example_pressure_current.json")
        assert live.tx_mode.currentText() == "HEX"
        live.connect_serial()
        live.connection.write(bytes.fromhex("B0 03 E8 C4 09"))
        live.poll_serial()
        assert live.accepted == 1 and live.results.item(0, 1).text() == "100"
    finally:
        live.disconnect_serial()
        live.plot_panel.close()
        live.close()
        editor.close()
        manual.close()
