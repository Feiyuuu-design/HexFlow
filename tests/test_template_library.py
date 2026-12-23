"""验证内置的真实厂商样本、校验与模板选择流程。"""
from pathlib import Path
import os

import pytest

from hexflow.protocol import load_template, decode_template_frame
from hexflow.checksum import append_crc16

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "protocols"
RESPONSE = bytes.fromhex("01 03 04 01 E6 FF 9F 1B A0")


def test_documented_response():
    template = load_template(DIRECTORY / "dfrobot_sen0600.json")
    values = decode_template_frame(RESPONSE, template)
    assert values == pytest.approx({"Soil moisture": 48.6, "Temperature": -9.7})
    with pytest.raises(ValueError, match="CRC"):
        decode_template_frame(RESPONSE[:-1] + bytes([RESPONSE[-1] ^ 1]), template)
    # 即使 CRC 正确，其他设备地址的响应也不匹配该模板。
    with pytest.raises(ValueError, match="header"):
        decode_template_frame(append_crc16(b"\x02" + RESPONSE[1:-2]), template)


def test_library_selection():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    pytest.importorskip("pyqtgraph")
    from PySide6.QtWidgets import QApplication
    from hexflow.gui import FrameDecoder
    from hexflow.live_panel import LivePanel
    from hexflow.template_library import ENTRIES
    from hexflow.checksum import verify_crc16

    app = QApplication.instance() or QApplication([])
    entry = next(e for e in ENTRIES if e.filename == "dfrobot_sen0600.json")
    assert verify_crc16(bytes.fromhex(entry.request))
    manual = FrameDecoder()
    live = LivePanel(DIRECTORY / "example_sensor.json")
    try:
        manual.load_library_entry(entry)
        manual.decode()
        assert manual.results.item(0, 1).text() == "48.6"
        assert manual.results.item(1, 1).text() == "-9.7"
        live.load_library_entry(entry)
        assert live.baudrate.currentText() == "9600"
        assert live.header.text() == "01 03 04"
        assert live.frame_length.value() == 9 and live.crc.isChecked()
        assert live.tx_input.text() == entry.request
        assert live.connection is None
        live.port.setEditText("loop://")
        live.connect_serial()
        # 选中协议和连接本身都不能发送指令。
        assert live.connection.in_waiting == 0
        live.connection.write(RESPONSE)
        live.poll_serial()
        assert live.accepted == 1
        assert live.results.item(0, 1).text() == "48.6"
        with pytest.raises(ValueError, match="Disconnect"):
            live.load_library_entry(entry)
    finally:
        live.disconnect_serial()
        live.plot_panel.close()
        live.close()
        manual.close()
