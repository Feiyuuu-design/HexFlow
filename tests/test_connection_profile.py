"""Hardware-free tests for serial profile metadata, read-only query and PTY."""
from dataclasses import replace
import json
import os
from pathlib import Path
import sys

import pytest

from hexflow.checksum import append_crc16
from hexflow.connection_profile import SerialSettings, extract_connection, validate_read_request
from hexflow.protocol import FramingSpec, load_template, save_template, validate_template, decode_template_frame
from hexflow.protocol_import import DEMO_MANUAL_MODBUS, parse_draft
from examples.virtual_modbus_sensor import REQUEST, VirtualModbusSensor

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "protocols" / "dfrobot_sen0600.json"
FRAME = FramingSpec(bytes.fromhex("01 03 04"), 9, True)
RESPONSE = bytes.fromhex("01 03 04 01 E6 FF 9F 1B A0")


@pytest.mark.parametrize("source,settings", [
    ("Serial settings: 9600 8N1.", SerialSettings(9600, 8, "N", 1)),
    ("19200 baud, 8E1", SerialSettings(19200, 8, "E", 1)),
    ("波特率：9600\n数据位：8\n奇偶校验：无\n停止位：1", SerialSettings(9600, 8, "N", 1)),
    ("Baud rate: 38400\nData bits: 7\nParity: Odd\nStop bits: 2", SerialSettings(38400, 7, "O", 2)),
    ("Baudrate: 9600\nData bits: 5\nParity: None\nStop bits: 1.5", SerialSettings(9600, 5, "N", 1.5)),
])
def test_serial_settings(source, settings):
    actual, request, evidence, warnings = extract_connection(source, FRAME)
    assert actual == settings and request is None
    assert evidence and not warnings


@pytest.mark.parametrize("source", [
    "Baud rate: 9600",
    "9600 8N1\n19200 8E1",
    "Baud rate: 9600/19200\nData bits: 8\nParity: None\nStop bits: 1",
    "9600 8N1/8E1",
    "Baud rate: 9600, 19200\nData bits: 8\nParity: None\nStop bits: 1",
    "Baud rate: 9600\nData bits: 8\nParity: None or Even\nStop bits: 1",
])
def test_ambiguous_or_incomplete_serial(source):
    settings, request, _, warnings = extract_connection(source, FRAME)
    assert settings is None and request is None and warnings


@pytest.mark.parametrize("source", [
    "Read request: 01 03 00 00 00 02 C4 0B.",
    "请求帧：01 03 00 00 00 02 C4 0B。",
    "Read request (HEX): 0x01, 0x03, 0x00, 0x00, 0x00, 0x02, 0xC4, 0x0B",
])
def test_documented_request(source):
    assert extract_connection(source, FRAME)[1] == REQUEST


@pytest.mark.parametrize("packet", [
    append_crc16(bytes.fromhex("01 06 00 00 00 02")),   # 写寄存器
    append_crc16(bytes.fromhex("00 03 00 00 00 02")),   # 广播
    append_crc16(bytes.fromhex("02 03 00 00 00 02")),   # 地址不同
    append_crc16(bytes.fromhex("01 04 00 00 00 02")),   # 功能码不同
    append_crc16(bytes.fromhex("01 03 00 00 00 03")),   # 数量不同
    append_crc16(bytes.fromhex("01 03 FF FF 00 02")),   # 地址越界
    REQUEST[:-1] + b"\x00",                            # CRC 错误
    REQUEST[:-2],                                      # 未提供 CRC
])
def test_invalid_requests(packet):
    with pytest.raises(ValueError):
        validate_read_request(packet, FRAME)
    assert extract_connection("Read request: " + packet.hex(" "), FRAME)[1] is None


def test_ambiguous_requests_and_response_not_used_as_tx():
    another = append_crc16(bytes.fromhex("01 03 00 10 00 02"))
    assert extract_connection(f"Read request: {REQUEST.hex(' ')}\nRead request: {another.hex(' ')}", FRAME)[1] is None
    assert extract_connection("Response: " + REQUEST.hex(" "), FRAME)[1] is None


def test_profile_json_roundtrip_and_old_fields(tmp_path):
    t = load_template(TEMPLATE)
    assert t.serial == SerialSettings(9600, 8, "N", 1)
    assert t.read_request == REQUEST
    path = tmp_path / "protocol.json"
    save_template(path, t)
    assert load_template(path) == t
    old = load_template(ROOT / "protocols" / "example_sensor.json")
    assert old.serial is None and old.read_request is None
    with pytest.raises(ValueError):
        validate_template(replace(t, serial=SerialSettings(9600, 8, "Z", 1)))
    with pytest.raises(ValueError):
        validate_template(replace(t, framing=None))
    obj = json.loads(path.read_text())
    obj["serial"].pop("parity")
    path.write_text(json.dumps(obj))
    with pytest.raises(ValueError):
        load_template(path)


def test_ai_draft_extracts_metadata_from_source_not_model():
    # 复用已经验证的模型结构；串口和发送命令不在模型输出 schema 中。
    from test_protocol_import import output, SOURCE
    draft = parse_draft(json.dumps(output()), SOURCE + "\nSerial settings: 9600 8N1.\nRead request: 01 03 00 00 00 02 C4 0B.")
    assert draft.template.serial == SerialSettings(9600, 8, "N", 1)
    assert draft.template.read_request == REQUEST
    assert {"Serial settings", "Read request"} <= {name for name, _ in draft.evidence}


def test_simulator_replies_only_to_matching_request():
    sim = VirtualModbusSensor()
    assert not sim.feed(b"")
    assert not sim.feed(REQUEST[:4])
    assert sim.feed(REQUEST[4:]) == [RESPONSE]
    assert not sim.feed(append_crc16(bytes.fromhex("01 06 00 00 00 02")))
    replies = sim.feed(b"\xFF\x00" + REQUEST + REQUEST)
    assert len(replies) == 2
    assert decode_template_frame(replies[0], load_template(TEMPLATE)) == pytest.approx({"Soil moisture": 48.7, "Temperature": -9.6})


@pytest.mark.skipif(sys.platform == "win32", reason="Unix PTY test; pure simulator tests run on Windows")
def test_gui_saved_profile_request_response_pty(tmp_path):
    """真实 PySerial 虚拟串口：保存、重开、连接、手动发送、接收及解析。"""
    import pty
    import tty
    import select
    import time
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    from PySide6.QtWidgets import QApplication
    from hexflow.protocol_editor import ProtocolEditor
    from hexflow.live_panel import LivePanel
    app = QApplication.instance() or QApplication([])
    editor = ProtocolEditor(ROOT / "protocols" / "example_sensor.json")
    live = LivePanel(ROOT / "protocols" / "example_sensor.json")
    master, slave = pty.openpty()
    try:
        tty.setraw(slave)
        editor.show_template(load_template(TEMPLATE))
        assert editor.serial_baud.text() == "9600"
        assert editor.read_request.text() == REQUEST.hex(" ").upper()
        path = tmp_path / "saved.json"
        editor.save_to(path)
        live.tx_input.setText("DE AD")
        live.set_protocol(path)
        assert live.baudrate.currentText() == "9600"
        assert live.tx_input.text() == REQUEST.hex(" ").upper()
        assert live.connection is None
        live.port.setEditText(os.ttyname(slave))
        live.connect_serial()
        assert live.connection is not None, live.status.text()
        # 连接不会自动发送。
        assert not select.select([master], [], [], 0.1)[0]
        live.send_command()
        assert select.select([master], [], [], 1)[0]
        received = os.read(master, 4096)
        assert received == REQUEST
        sim = VirtualModbusSensor()
        reply = sim.feed(received)[0]
        os.write(master, reply[:4])
        live.poll_serial()
        os.write(master, reply[4:])
        deadline = time.monotonic() + 1
        while live.accepted == 0 and time.monotonic() < deadline:
            time.sleep(.01)
            live.poll_serial()
        assert live.accepted == 1
        assert live.results.item(0, 1).text() == "48.6"
        assert live.results.item(1, 1).text() == "-9.7"
        live.disconnect_serial()
        live.set_protocol(ROOT / "protocols" / "example_pressure_current.json")
        assert not live.tx_input.text() and live.prepared_request is None
        editor.show_template(load_template(ROOT / "protocols" / "example_pressure_current.json"))
        assert not editor.include_serial.isChecked() and not editor.read_request.text()
    finally:
        live.disconnect_serial()
        live.plot_panel.close()
        live.close()
        editor.close()
        os.close(master)
        os.close(slave)


def test_in_app_simulated_serial():
    from hexflow.transport import open_port
    from hexflow.virtual_modbus import DEMO_PORT
    with pytest.raises(ValueError, match="9600"):
        open_port(DEMO_PORT)
    port = open_port(DEMO_PORT, baudrate=9600)
    assert port.in_waiting == 0
    assert port.write(REQUEST[:4]) == 4
    assert port.in_waiting == 0
    port.write(REQUEST[4:])
    assert port.read(4) + port.read(20) == RESPONSE
    assert not port.read()
    port.close()
    with pytest.raises(OSError):
        port.write(REQUEST)


def test_cross_platform_gui_simulated_device():
    """无需真实串口或 PTY，Windows 也可执行此端到端 GUI 测试。"""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    from PySide6.QtWidgets import QApplication
    from hexflow.live_panel import LivePanel
    from hexflow.virtual_modbus import DEMO_PORT
    app = QApplication.instance() or QApplication([])
    panel = LivePanel(ROOT / "protocols" / "example_sensor.json")
    try:
        panel.prepare_demo()
        assert panel.port.currentText() == DEMO_PORT
        assert panel.connection is None
        panel.connect_serial()
        assert panel.simulated_session and panel.connection.in_waiting == 0
        assert "Simulation" in panel.connection_state.text()
        panel.send_command()
        panel.poll_serial()
        assert panel.accepted == 1
        assert panel.results.item(0, 1).text() == "48.6"
        assert panel.results.item(1, 1).text() == "-9.7"
        panel.send_command()
        panel.poll_serial()
        assert panel.accepted == 2
        assert panel.results.item(0, 1).text() == "48.7"
        panel.disconnect_serial()
        panel.header.setText("02 03 04")
        panel.connect_serial()
        panel.send_command()
        assert panel.connection.in_waiting == 0
        assert "does not match" in panel.tx_status.text()
    finally:
        panel.disconnect_serial()
        panel.plot_panel.close()
        panel.close()
