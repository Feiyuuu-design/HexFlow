"""Length-field framing: verify lengths, recovery, compatibility and real GUI loopback."""
from dataclasses import replace
import csv
from pathlib import Path
import os
import struct

import pytest
from hexflow.checksum import append_crc16
from hexflow.parser import FieldSpec
from hexflow.protocol import ProtocolTemplate, FramingSpec, validate_template, load_template, save_template, decode_template_frame, load_fields
from hexflow.variable_protocol import LengthFramingSpec, LengthFrameBuffer, validate_length_spec
from hexflow.text_protocol import TextFramingSpec


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "protocols" / "example_variable.json"
SHORT = bytes.fromhex("AA 55 04 E8 03 FF 9C 68 F6")
LONG = bytes.fromhex("AA 55 07 01 04 FF A1 11 22 33 FA 0C")


@pytest.fixture
def template():
    return load_template(EXAMPLE)


def test_decode_lengths(template, tmp_path):
    assert decode_template_frame(SHORT, template) == pytest.approx({"Distance": 1000, "Temperature": -10})
    assert decode_template_frame(LONG, template) == pytest.approx({"Distance": 1025, "Temperature": -9.5})
    path = tmp_path / "template.json"
    save_template(path, template)
    assert load_template(path) == template
    with pytest.raises(ValueError, match="desktop"):
        load_fields(path)


@pytest.mark.parametrize("frame", [
    SHORT[:2], SHORT[:-1], LONG + b"\x00",
    b"\xAB" + SHORT[1:], SHORT[:-1] + b"\x00",
    bytes.fromhex("AA 55 00"), bytes.fromhex("AA 55 FF"),
    # CRC 正确也不能接受与长度字段不一致的帧。
    append_crc16(bytes.fromhex("AA 55 05 E8 03 FF 9C")),
])
def test_invalid_frame(template, frame):
    with pytest.raises(ValueError):
        decode_template_frame(frame, template)


@pytest.mark.parametrize("updates", [
    {"header": b""}, {"header": b"A" * 129}, {"length_offset": 1},
    {"length_offset": -1}, {"length_size": 3}, {"length_size": True},
    {"endian": "unknown"}, {"min_frame_length": 4}, {"max_frame_length": 3},
    {"max_frame_length": 5000}, {"max_frame_length": 300},
    {"idle_timeout_ms": 50}, {"idle_timeout_ms": 65000}, {"crc16": 1},
    {"length_adjustment": 4097}, {"length_adjustment": 10}
])
def test_bad_config(template, updates):
    with pytest.raises(ValueError):
        validate_length_spec(replace(template.variable, **updates))


def test_field_must_exist_in_shortest_frame(template):
    with pytest.raises(ValueError, match="exceeds"):
        validate_template(replace(template, fields=(FieldSpec("bad", 7, "uint16"),)))


@pytest.mark.parametrize("other", [
    {"framing": FramingSpec(b"AA", 8)}, {"text": TextFramingSpec()}, {"read_request": b"12345678"}
])
def test_mutually_exclusive_framing(template, other):
    with pytest.raises(ValueError, match="cannot be combined"):
        validate_template(replace(template, **other))


@pytest.mark.parametrize("size,endian", [(1,"big"),(2,"big"),(2,"little")])
@pytest.mark.parametrize("crc", [False, True])
@pytest.mark.parametrize("adjustment", [0, 3, -1])
def test_length_formats(size, endian, crc, adjustment):
    # 长度字段可以表示总长度或其他基准；修正量由模板明确声明。
    total = 1 + size + 2 + (2 if crc else 0)
    spec = LengthFramingSpec(b"\xA0", 1, size, endian, adjustment, total, total+30, crc)
    row = b"\xA0" + (total-adjustment).to_bytes(size,endian) + b"\x01\x2C"
    frame = append_crc16(row) if crc else row
    t = ProtocolTemplate("length", (FieldSpec("X", 1+size, "uint16"),), variable=spec)
    assert decode_template_frame(frame,t) == {"X": 300}
    assert LengthFrameBuffer(spec).feed(frame) == [frame]


def test_split_at_each_byte(template):
    stream = b"\xFE\x99" + SHORT + LONG + SHORT
    for index in range(len(stream) + 1):
        buffer = LengthFrameBuffer(template.variable)
        frames = buffer.feed(stream[:index]) + buffer.feed(stream[index:])
        assert frames == [SHORT, LONG, SHORT]
        assert buffer.discarded_bytes == 2
        assert buffer.pending_bytes == 0


def test_byte_by_byte_and_embedded_header(template):
    # 数据区域恰好出现帧头及看起来像一帧的完整字节，不得从有效外帧中间切开。
    outer = append_crc16(bytes.fromhex("AA 55 10 E8 03 FF 9C") + SHORT + b"XYZ")
    buffer = LengthFrameBuffer(template.variable)
    frames = []
    for byte in outer:
        frames.extend(buffer.feed(bytes([byte])))
    assert frames == [outer]
    assert buffer.rejected_frames == 0


def test_invalid_length_crc_recovery(template):
    buffer = LengthFrameBuffer(template.variable)
    bad_crc = SHORT[:-1] + bytes([SHORT[-1] ^ 1])
    noise = b"\xAA\x55\x00" + b"\xAA\x55\xFF" + bad_crc
    assert buffer.feed(noise + LONG) == [LONG]
    assert buffer.rejected_frames == 3
    assert buffer.discarded_bytes == len(noise)
    assert buffer.pending_bytes == 0


def test_idle_recovery(template):
    buffer = LengthFrameBuffer(template.variable)
    # 合法范围内的错误长度 0x40 声称 total=69，实际只发了三个字节。
    # 在超时之前不能贸然越过候选，后续真正的帧应在超时后被恢复。
    assert buffer.feed(bytes.fromhex("AA 55 40") + LONG) == []
    assert buffer.pending_bytes == 3 + len(LONG)
    assert buffer.expire_partial() == [LONG]
    assert buffer.rejected_frames == 1
    assert buffer.discarded_bytes == 3 and buffer.pending_bytes == 0


def test_idle_incomplete_length_and_header(template):
    buffer = LengthFrameBuffer(template.variable)
    assert buffer.feed(b"\xAA\x55") == []
    assert buffer.expire_partial() == []
    assert buffer.rejected_frames == 1 and buffer.pending_bytes == 0
    assert buffer.feed(b"\xAA") == []
    assert buffer.expire_partial() == []
    assert buffer.pending_bytes == 0 and buffer.discarded_bytes == 3
    assert buffer.feed(SHORT) == [SHORT]


def test_bounded_noise(template):
    buffer = LengthFrameBuffer(template.variable)
    for _ in range(5):
        assert buffer.feed(b"x" * 4096 + b"\xAA") == []
        assert buffer.pending_bytes == 1
    assert buffer.feed(SHORT[1:]) == [SHORT]


def test_nonfinite_measurement():
    spec = LengthFramingSpec(b"\xA0",1,1,"big",0,8,8,True)
    frame = append_crc16(b"\xA0\x08"+struct.pack(">f", float("nan")))
    t = ProtocolTemplate("float", (FieldSpec("X",2,"float32"),), variable=spec)
    with pytest.raises(ValueError, match="Non-finite"):
        decode_template_frame(frame,t)


def test_desktop(template, tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    from PySide6.QtWidgets import QApplication
    from hexflow.gui import FrameDecoder
    from hexflow.protocol_editor import ProtocolEditor
    from hexflow.live_panel import LivePanel
    from hexflow.template_library import ENTRIES
    app = QApplication.instance() or QApplication([])
    default = ROOT / "protocols" / "example_sensor.json"
    manual = FrameDecoder()
    editor = ProtocolEditor(default)
    live = LivePanel(default)
    try:
        entry = next(e for e in ENTRIES if e.filename == "example_variable.json")
        manual.load_library_entry(entry)
        manual.decode()
        assert manual.results.item(0, 1).text() == "1000"
        manual.hex_input.setPlainText(LONG.hex(" "))
        manual.decode()
        assert manual.results.item(0, 1).text() == "1025"
        editor.show_template(template)
        editor.hex_input.setPlainText(LONG.hex(" "))
        editor.test_frame()
        assert editor.results.item(0, 2).text() == "1025"
        assert editor.read_template() == template
        path = tmp_path / "custom.json"
        editor.save_to(path)
        assert load_template(path) == template
        # 两种长度 + 破损长度 + 超时后正确恢复，持续记录与绘图。
        live.prepare_variable_demo()
        live.connect_serial()
        assert live.connection is not None and live.connection.in_waiting == 0
        record = tmp_path / "measurements.csv"
        live.start_recording(record)
        live.send_command()
        live.poll_serial()
        assert live.accepted == 1
        live.connection.write(LONG[:4])
        live.poll_serial()
        assert live.accepted == 1
        live.connection.write(LONG[4:])
        live.poll_serial()
        assert live.accepted == 2
        live.connection.write(bytes.fromhex("AA 55 40") + SHORT)
        live.poll_serial()
        assert live.accepted == 2
        live.last_rx_time -= 2.0
        live.poll_serial()
        assert live.accepted == 3 and live.buffer.rejected_frames == 1
        assert live.results.item(0, 1).text() == "1000"
        assert len(live.plot_panel.samples) == 3
        live.disconnect_serial()
        with record.open(encoding="utf-8-sig") as file:
            assert len(list(csv.reader(file))) == 4
        live.prepare_ascii_demo()
        live.connect_serial()
        live.send_command()
        live.poll_serial()
        assert live.accepted == 1 and live.results.item(0, 1).text() == "23.5"
    finally:
        live.disconnect_serial()
        live.plot_panel.close()
        live.close()
        editor.close()
        manual.close()
