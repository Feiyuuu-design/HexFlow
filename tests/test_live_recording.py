"""End-to-end hardware-free tests, including a different sensor schema."""
import csv
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
from PySide6.QtWidgets import QApplication
from hexflow.gui import FrameDecoder
from hexflow.live_panel import LivePanel
from hexflow.analysis_panel import AnalysisPanel

ROOT = Path(__file__).resolve().parents[1]
OTHER = ROOT / "protocols" / "example_pressure_current.json"
EXAMPLE = ROOT / "protocols" / "example_sensor.json"
OTHER_FRAME = bytes.fromhex("B0 03 E8 C4 09")


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.reader(file))


@pytest.fixture
def panels():
    app = QApplication.instance() or QApplication([])
    manual = FrameDecoder()
    live = LivePanel(EXAMPLE)
    analysis = AnalysisPanel(live.plot_panel)
    try:
        yield manual, live, analysis
    finally:
        live.disconnect_serial()
        live.plot_panel.close()
        live.close()
        manual.close()
        analysis.close()


def test_different_sensor_end_to_end(panels, tmp_path):
    # 先接收原来的示例帧，确保切换设备后旧字段不会残留。
    manual, live, analysis = panels
    live.port.setEditText("loop://")
    live.connect_serial()
    live.connection.write(bytes.fromhex("AA 02 E8 03 FF 9C 0B B8 4D 9C"))
    live.poll_serial()
    assert live.results.item(0, 0).text() == "Distance"
    live.disconnect_serial()

    manual.set_protocol(OTHER)
    manual.hex_input.setPlainText(OTHER_FRAME.hex(" "))
    manual.decode()
    assert manual.results.rowCount() == 2
    assert manual.results.item(0, 0).text() == "Pressure"
    assert manual.results.item(0, 1).text() == "100"
    assert manual.results.item(1, 0).text() == "Current"
    assert manual.results.item(1, 1).text() == "2.5"

    live.set_protocol(OTHER)
    live.connect_serial()
    assert live.header.text() == "B0"
    assert not live.crc.isChecked()
    assert len(live.recent_records) == 0
    path = tmp_path / "recording.csv"
    live.start_recording(path)
    live.tx_input.setText(OTHER_FRAME.hex(" "))
    live.send_button.click()
    live.poll_serial()
    assert live.accepted == 1
    assert live.results.rowCount() == 2
    assert live.results.item(0, 0).text() == "Pressure"
    assert live.results.item(1, 0).text() == "Current"
    assert live.results.item(1, 1).text() == "2.5"
    assert list(live.plot_panel.fields) == ["Pressure", "Current"]
    assert "TX (5/5 bytes)" in live.raw_log.toPlainText()
    assert "RX: B0 03 E8 C4 09" in live.raw_log.toPlainText()
    analysis.capture_button.click()
    assert list(analysis.snapshot) == ["Pressure", "Current"]
    assert list(analysis.y) == [100]
    analysis.field_selector.setCurrentText("Current")
    assert list(analysis.y) == [2.5]
    assert analysis.graph.getAxis("left").labelUnits == "A"
    exported = tmp_path / "recent.csv"
    live.export_recent(exported)
    live.disconnect_serial()
    for path in (path, exported):
        rows = read_rows(path)
        assert rows[0] == ["host_time_s", "raw_hex", "field: Pressure [kPa]", "field: Current [A]"]
        assert rows[1][1:] == ["B0 03 E8 C4 09", "100.0", "2.5"]


def test_crc_rejection_and_reconnect_stops_recording(panels, tmp_path):
    _, live, _ = panels
    live.port.setEditText("loop://")
    live.connect_serial()
    path = tmp_path / "record.csv"
    live.start_recording(path)
    live.connection.write(bytes.fromhex("AA 02 E8 03 FF 9C 0B B8 4D 00"))
    live.poll_serial()
    assert live.accepted == 0
    assert live.recorder.rows == 0
    live.connection.write(bytes.fromhex("AA 02 E8 03 FF 9C 0B B8 4D 9C"))
    live.poll_serial()
    assert live.recorder.rows == 1
    live.disconnect_serial()
    assert live.recorder is None
    assert len(read_rows(path)) == 2
    live.connect_serial()
    assert not live.recent_records
    assert live.recorder is None


def test_ascii_transmission_and_invalid_hex(panels):
    _, live, _ = panels
    live.port.setEditText("loop://")
    live.connect_serial()
    live.tx_mode.setCurrentText("ASCII")
    live.tx_ending.setCurrentText("CRLF")
    live.tx_input.setText("read")
    live.send_button.click()
    assert live.connection.read(6) == b"read\r\n"
    live.tx_mode.setCurrentText("HEX")
    assert live.tx_ending.currentText() == "None"
    live.tx_input.setText("BAD HEX")
    live.send_button.click()
    assert "Error:" in live.tx_status.text()
    assert live.connection.read(20) == b""


def test_recording_failure_keeps_serial_active(panels, tmp_path, monkeypatch):
    _, live, _ = panels
    live.port.setEditText("loop://")
    live.set_protocol(OTHER)
    live.connect_serial()
    live.start_recording(tmp_path / "failure.csv")

    def fail(*args):
        raise OSError("Test disk failure")

    monkeypatch.setattr(live.recorder, "append", fail)
    live.connection.write(OTHER_FRAME)
    live.poll_serial()
    assert live.connection is not None
    assert live.recorder is None
    assert "Test disk failure" in live.record_status.text()
    assert live.accepted == 1
    assert len(live.recent_records) == 1


def test_recording_outlives_recent_history(panels, tmp_path):
    # 持续文件保留所有已录制的帧，最近历史只保留固定数量。
    _, live, _ = panels
    live.port.setEditText("loop://")
    live.set_protocol(OTHER)
    live.connect_serial()
    live.connection.write(OTHER_FRAME)
    live.poll_serial()
    path = tmp_path / "full.csv"
    live.start_recording(path)
    for _ in range(6):
        live.connection.write(OTHER_FRAME * 200)
        live.poll_serial()
    assert live.accepted == 1201
    assert live.recorder.rows == 1200
    assert len(live.recent_records) == 1000
    live.stop_recording()
    live.connection.write(OTHER_FRAME)
    live.poll_serial()
    recent = tmp_path / "recent.csv"
    live.export_recent(recent)
    assert len(read_rows(path)) == 1201
    assert len(read_rows(recent)) == 1001


def test_partial_send_not_retried(panels, monkeypatch):
    # 驱动只接受部分字节时，提示用户，不重复发送原指令。
    _, live, _ = panels
    live.port.setEditText("loop://")
    live.connect_serial()
    calls = []

    def partial(payload):
        calls.append(payload)
        return 2

    monkeypatch.setattr(live.connection, "write", partial)
    live.send_payload(OTHER_FRAME)
    assert calls == [OTHER_FRAME]
    assert "Partial write: 2/5" in live.tx_status.text()
    assert "TX (2/5 bytes): B0 03" in live.raw_log.toPlainText()
