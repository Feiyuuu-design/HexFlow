"""验证界面换肤与导航不会影响底层数据。"""
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
from PySide6.QtWidgets import QApplication
from hexflow.gui import HexFlowWindow
from hexflow.theme import THEMES

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def window():
    # 与其他 GUI 测试共用 QApplication，测试结束释放连接。
    app = QApplication.instance() or QApplication([])
    device = HexFlowWindow()
    try:
        yield device
    finally:
        device.close()


def test_navigation(window):
    # 检查全部页面均可通过侧边栏进入，图标和页面标题正确。
    assert not window.windowIcon().isNull()
    for index, name in enumerate(window.PAGES):
        window.nav_buttons[index].click()
        assert window.currentIndex() == index
        assert window.nav_buttons[index].isChecked()
        assert window.page_title.text() == name


def test_theme_switch_preserves_live_data(window, tmp_path):
    # 模拟其他传感器，开启录制并接收一帧。
    live = window.live
    template = ROOT / "protocols" / "example_pressure_current.json"
    live.set_protocol(template)
    assert live.protocol_name.text() == template.name
    live.port.setEditText("loop://")
    live.connect_serial()
    live.start_recording(tmp_path / "measurements.csv")
    live.connection.write(bytes.fromhex("B0 03 E8 C4 09"))
    live.poll_serial()
    assert live.accepted == 1
    connection = live.connection
    recorder = live.recorder
    window.analysis.capture_button.click()
    snapshot = window.analysis.snapshot
    samples = list(live.plot_panel.samples)

    # 换肤后，串口、录制器、接收计数、绘图和分析快照均仍存在。
    for name in ("light", "dark"):
        window.theme_button.click()
        assert window.theme_name == name
        assert live.connection is connection
        assert live.recorder is recorder
        assert live.timer.isActive()
        assert live.accepted == 1
        assert list(live.plot_panel.samples) == samples
        assert window.analysis.snapshot is snapshot
        assert live.results.item(0, 1).text() == "100"
        assert window.analysis.graph.backgroundBrush().color().name() == THEMES[name].inset.lower()

    # 连接在主题切换后仍可继续接收。
    live.connection.write(bytes.fromhex("B0 03 E8 C4 09"))
    live.poll_serial()
    assert live.accepted == 2
    assert live.recorder.rows == 2
