"""Offscreen Qt tests, skipped when the optional GUI dependency is absent."""
import os
from pathlib import Path

import pytest

# 在 CI 等无显示器的环境下也能测试 GUI 逻辑
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
from PySide6.QtWidgets import QApplication
from hexflow.gui import FrameDecoder
from hexflow.live_panel import LivePanel
from hexflow.checksum import append_crc16
from hexflow.simulator import generate_frames

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def app():
    # 一个测试进程只使用一个 QApplication
    return QApplication.instance() or QApplication([])


def test_manual_decoder(app):
    # 模拟点击按钮并检查默认协议的读数
    window = FrameDecoder()
    try:
        window.decode_button.click()
        assert window.results.item(0, 1).text() == "1000"
        assert window.results.item(1, 1).text() == "-10"
        assert window.results.item(2, 1).text() == "3"

        # 错误输入应清除旧结果，不应退出程序
        window.hex_input.setPlainText("ZZ")
        window.decode_button.click()
        assert window.results.rowCount() == 0
        assert window.status.text().startswith("Error:")
    finally:
        window.close()


def test_manual_crc(app):
    window = FrameDecoder()
    try:
        # 有效 CRC 可以解码，损坏 CRC 必须拒绝
        window.crc_checkbox.setChecked(True)
        window.hex_input.setPlainText("AA 02 01 04 FF A1 0B C2 FE 8A")
        window.decode_button.click()
        assert window.results.item(2, 1).text() == "3.01"
        window.hex_input.setPlainText("AA 02 01 04 FF A1 0B C2 FE 00")
        window.decode_button.click()
        assert window.results.rowCount() == 0
        assert "CRC validation failed" in window.status.text()
    finally:
        window.close()


def test_live_loopback(app):
    panel = LivePanel(ROOT / "protocols" / "example_sensor.json")
    try:
        # 通过 loop:// 测试 GUI、PySerial 和成帧模块联调
        panel.port.setEditText("loop://")
        panel.connect_button.click()
        assert panel.connection is not None
        assert panel.timer.isActive()
        assert not panel.connect_button.isEnabled()

        # 先发送半帧，验证 GUI 不会提前输出
        frames = [append_crc16(frame) for frame in generate_frames(2)]
        bad = bytearray(frames[0])
        bad[2] ^= 1
        panel.connection.write(b"\xff\x12" + frames[0][:3])
        panel.poll_serial()
        assert panel.accepted == 0
        assert panel.results.rowCount() == 0
        assert len(panel.plot_panel.samples) == 0

        # 完成第一帧、加入损坏帧和第二帧
        panel.connection.write(frames[0][3:] + bytes(bad) + frames[1])
        panel.poll_serial()
        assert panel.accepted == 2
        assert panel.buffer.rejected_frames == 1
        assert panel.results.item(0, 1).text() == "1025"
        assert panel.results.item(2, 1).text() == "3.01"
        # 粘包中的两帧均进入绘图历史，CRC 失败的帧不进入。
        assert [values["Distance"] for _, values in panel.plot_panel.samples] == [1000, 1025]
        assert len(panel.plot_panel.curve.getData()[0]) == 2
        assert "FF 12 AA" in panel.raw_log.toPlainText()
    finally:
        panel.disconnect_serial()
        assert not panel.timer.isActive()
        assert panel.connection is None
        # 断开连接仍保留最后一批数据，便于查看。
        assert len(panel.plot_panel.samples) == 2
        panel.plot_panel.close()
        panel.close()


def test_live_configuration_error(app):
    panel = LivePanel(ROOT / "protocols" / "example_sensor.json")
    try:
        # 帧长度不足必须拒绝连接
        panel.port.setEditText("loop://")
        panel.frame_length.setValue(3)
        panel.connect_button.click()
        assert panel.connection is None
        assert "Frame length is too short" in panel.status.text()
    finally:
        panel.disconnect_serial()
        panel.plot_panel.close()
        panel.close()
