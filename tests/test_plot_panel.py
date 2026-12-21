"""Hardware-free tests for live plots and per-field uncertainty."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
from PySide6.QtWidgets import QApplication

from hexflow.parser import FieldSpec
from hexflow.plot_panel import PlotPanel


@pytest.fixture
def panel():
    # 在无屏幕环境创建真实 Qt 绘图组件。
    app = QApplication.instance() or QApplication([])
    widget = PlotPanel()
    widget.set_fields([
        FieldSpec("Distance", 2, "uint16", unit="mm"),
        FieldSpec("Temperature", 4, "int16", unit="°C"),
    ])
    try:
        yield widget
    finally:
        widget.close()


def test_field_selection_and_modes(panel):
    # 同时保存两个物理量，切换字段后从同一组历史记录绘图。
    panel.record_sample(0.0, {"Distance": 1000, "Temperature": -10})
    panel.record_sample(1.0, {"Distance": 1025, "Temperature": -9.5})
    panel.refresh_plot()
    x, y = panel.curve.getData()
    assert list(x) == [0.0, 1.0]
    assert list(y) == [1000, 1025]
    assert panel.graph.getAxis("left").labelUnits == "mm"
    assert panel.curve.opts["symbol"] == "o"

    panel.field_selector.setCurrentText("Temperature")
    assert list(panel.curve.getData()[1]) == [-10, -9.5]
    assert panel.graph.getAxis("left").labelUnits == "°C"
    panel.mode.setCurrentText("Line")
    assert panel.curve.opts["symbol"] is None
    panel.mode.setCurrentText("Points")
    assert panel.curve.opts["pen"] is None


def test_uncertainty_is_optional_and_field_specific(panel):
    # 未设置误差时不显示；每个物理量独立保存输入值。
    panel.record_sample(0.0, {"Distance": 1000, "Temperature": -10})
    panel.refresh_plot()
    assert not panel.error_bars.isVisible()
    panel.uncertainty.setText("5")
    panel.apply_button.click()
    assert panel.uncertainties == {"Distance": 5}
    assert panel.error_bars.isVisible()
    assert panel.error_bars.opts["top"] == 5
    assert panel.error_bars.opts["bottom"] == 5

    panel.field_selector.setCurrentText("Temperature")
    assert not panel.error_bars.isVisible()
    assert panel.uncertainty.text() == ""
    panel.uncertainty.setText("0.2")
    panel.apply_button.click()
    panel.field_selector.setCurrentText("Distance")
    assert float(panel.uncertainty.text()) == 5
    assert panel.error_bars.opts["top"] == 5

    # 非法输入不替换上次有效设置；空白能够清除误差棒。
    for invalid in ["-1", "0", "nan", "inf", "bad"]:
        panel.uncertainty.setText(invalid)
        panel.apply_button.click()
        assert panel.uncertainties["Distance"] == 5
    panel.uncertainty.clear()
    panel.apply_button.click()
    assert "Distance" not in panel.uncertainties
    assert not panel.error_bars.isVisible()


def test_history_limit_and_reset(panel):
    # 长时间运行时仅保留最近的样本，新连接清空历史。
    for i in range(panel.HISTORY_LIMIT + 2):
        panel.record_sample(i, {"Distance": i, "Temperature": 0})
    panel.refresh_plot()
    assert len(panel.samples) == panel.HISTORY_LIMIT
    assert list(panel.curve.getData()[0]) == list(range(2, 1002))
    panel.uncertainty.setText("2")
    panel.apply_button.click()
    panel.set_fields([FieldSpec("Voltage", 0, "uint16", unit="V")])
    assert len(panel.samples) == 0
    assert panel.uncertainties == {}
    assert panel.field_selector.currentText() == "Voltage"
    assert not panel.error_bars.isVisible()


def test_nonfinite_samples_are_not_error_bars(panel):
    # 无法绘制的值不能产生误差棒，也不能被误认为正常数据点。
    panel.record_sample(0.0, {"Distance": 1000, "Temperature": 0})
    panel.record_sample(1.0, {"Distance": float("nan"), "Temperature": 0})
    panel.record_sample(2.0, {"Distance": 1025, "Temperature": 0})
    panel.uncertainty.setText("5")
    panel.apply_button.click()
    assert list(panel.error_bars.opts["x"]) == [0.0, 2.0]
    assert "1 non-finite" in panel.status.text()
