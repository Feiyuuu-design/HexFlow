"""Verify in-place language switching, including live acquisition and model controls."""
import os

import pytest
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
from PySide6.QtWidgets import QApplication
from hexflow.gui import HexFlowWindow, DEFAULT_PROTOCOL
from hexflow.i18n import tr

def test_language_keeps_measurements_and_protocol():
    app = QApplication.instance() or QApplication([])
    window = HexFlowWindow()
    try:
        window.manual.decode()
        original = window.manual.results.item(0, 1).text()
        live = window.live
        live.set_protocol(DEFAULT_PROTOCOL.parent / "example_pressure_current.json")
        live.port.setEditText("loop://")
        live.connect_serial()
        live.connection.write(bytes.fromhex("B0 03 E8 C4 09"))
        live.poll_serial()
        window.analysis.capture_live()
        # 同时保存当前拟合参数与串口连接对象。
        window.analysis.fit_mode.setCurrentIndex(window.analysis.fit_mode.findData("Reference model"))
        window.analysis.params.setText("1, 2")
        window.editor.dirty = False
        connection = live.connection
        window.set_ui_language("zh")
        assert window.nav_buttons[0].text() == "手动解析"
        assert window.manual.results.horizontalHeaderItem(0).text() == "字段"
        assert window.manual.results.item(0, 1).text() == original
        assert live.disconnect_button.text() == "断开"
        assert live.connection is connection and live.accepted == 1
        assert live.results.item(0, 0).text() == "Pressure"
        assert live.plot_panel.mode.currentData() == "Points + line"
        assert window.analysis.fit_mode.currentData() == "Reference model"
        assert window.analysis.params.text() == "1, 2"
        # 新数据到达时动态状态也使用当前语言，而不是切回英文。
        live.connection.write(bytes.fromhex("B0 03 E8 C4 09"))
        live.poll_serial()
        assert "接受：2" in live.status.text()
        window.set_ui_language("en")
        assert window.nav_buttons[0].text() == "Manual decoder"
        assert window.manual.results.horizontalHeaderItem(0).text() == "Field"
        assert "Accepted: 2" in live.status.text()
        assert window.analysis.params.text() == "1, 2"
        assert live.connection is connection
    finally:
        window.set_ui_language("en")
        window.live.disconnect_serial()
        window.close()
