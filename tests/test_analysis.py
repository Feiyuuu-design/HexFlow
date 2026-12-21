"""Offscreen integration tests for model fitting and isolated snapshots."""
import os
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
from PySide6.QtWidgets import QApplication

from hexflow.analysis_panel import AnalysisPanel
from hexflow.features import model_features
from hexflow.models import evaluate_model
from hexflow.parser import FieldSpec
from hexflow.plot_panel import PlotPanel


@pytest.fixture
def widgets():
    app = QApplication.instance() or QApplication([])
    live = PlotPanel()
    live.set_fields([FieldSpec("Distance", 0, "uint16", unit="mm")])
    analysis = AnalysisPanel(live)
    try:
        yield app, live, analysis
    finally:
        # 让后台工作线程完成并处理 Qt 信号后再销毁组件。
        deadline = time.monotonic() + 10
        while analysis.busy and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        analysis.close()
        live.close()


def wait_fit(app, analysis):
    deadline = time.monotonic() + 10
    while analysis.busy and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert not analysis.busy
    assert analysis.fit_result is not None, analysis.status.text()


def test_demo_fit_features_and_residuals(widgets):
    app, live, analysis = widgets
    analysis.demo_selector.setCurrentIndex(analysis.demo_selector.findData("exponential_decay"))
    analysis.demo_button.click()
    assert "Synthetic demo" in analysis.source_label.text()
    assert len(live.samples) == 0
    analysis.fit_button.click()
    wait_fit(app, analysis)
    assert analysis.fit_result.diagnostics.r_squared > 0.99
    assert np.flatnonzero(analysis.fit_result.diagnostics.outside_error).tolist() == [30]
    assert len(analysis.fit_curve.getData()[0]) == 501
    assert len(analysis.residual_curve.getData()[0]) == 61
    assert len(analysis.outside_curve.getData()[0]) == 1
    assert len(analysis.features) == 2
    assert "Time constant" in analysis.feature_label.text()
    assert "R²:" in analysis.metrics.text()
    assert len(live.samples) == 0
    # 修改配置后，旧结果不再显示。
    analysis.threshold.setText("2")
    assert analysis.fit_result is None


def test_live_snapshot_does_not_change_after_capture(widgets):
    app, live, analysis = widgets
    for x, y in [(1, 1), (2, 2), (3, 3), (4, 5)]:
        live.record_sample(x, {"Distance": y})
    live.uncertainties["Distance"] = 0.5
    analysis.capture_button.click()
    live.record_sample(5, {"Distance": 6})
    assert list(analysis.y) == [1, 2, 3, 5]
    assert analysis.uncertainty.text() == "0.5"
    analysis.fit_mode.setCurrentText("Reference model")
    analysis.params.setText("1, 0")
    analysis.fit_button.click()
    wait_fit(app, analysis)
    assert analysis.fit_result.diagnostics.r_squared == pytest.approx(31/35)
    assert list(analysis.outside_curve.getData()[0]) == [4]
    assert list(analysis.residual_outside.getData()[1]) == [1]
    assert len(live.samples) == 5


def test_invalid_inputs_report_error(widgets):
    app, live, analysis = widgets
    analysis.capture_button.click()
    assert "No live" in analysis.status.text()
    analysis.demo_button.click()
    analysis.uncertainty.setText("-1")
    analysis.fit_button.click()
    assert "positive" in analysis.status.text()
    assert not analysis.busy
    analysis.uncertainty.clear()
    analysis.fit_mode.setCurrentText("Reference model")
    analysis.fit_button.click()
    assert "Enter reference" in analysis.status.text()


def test_nonfinite_live_samples_are_excluded_from_fit(widgets):
    app, live, analysis = widgets
    for i, value in enumerate([1, float("nan"), 5, 7]):
        live.record_sample(i, {"Distance": value})
    analysis.capture_button.click()
    assert "1 excluded" in analysis.status.text()
    assert list(analysis.x) == [0, 2, 3]
    analysis.fit_button.click()
    wait_fit(app, analysis)
    assert analysis.fit_result.parameter_values == pytest.approx({"m": 2, "c": 1})
    assert analysis.fit_result.diagnostics.outside_error is None
    assert "Not evaluated" in analysis.metrics.text()


def test_features_for_gaussian_reference_and_outside_range():
    result = evaluate_model("gaussian", [10, 11, 12], [1, 2, 1],
                            (2, 1, 0.3, 0), origin=10)
    descriptions, points = model_features(result, 10, 12)
    assert len(points) == 1
    assert points[0].name == "Peak"
    assert points[0].x == 11
    assert points[0].y == 2
    assert any("FWHM" in item for item in descriptions)
    descriptions, points = model_features(result, 13, 14)
    assert not points
    assert any("outside data range" in item for item in descriptions)


def test_sine_features_and_quadratic_vertex():
    sine = evaluate_model("sine", [0, 1, 2, 3], [0, 1, 0, -1],
                          (1, np.pi/2, 0, 0))
    descriptions, points = model_features(sine, 0, 3)
    assert {point.name: point.x for point in points} == pytest.approx(
        {"Maximum": 1, "Minimum": 3}
    )
    quadratic = evaluate_model("quadratic", [0, 1, 2], [1, 0, 1], (1, -2, 1))
    _, points = model_features(quadratic, 0, 2)
    assert points[0].name == "Vertex"
    assert points[0].x == 1
    assert points[0].y == 0


@pytest.mark.parametrize("model", ["linear", "quadratic", "exponential_growth", "gaussian", "sine"])
def test_other_demo_models_through_gui(widgets, model):
    app, live, analysis = widgets
    analysis.demo_selector.setCurrentIndex(analysis.demo_selector.findData(model))
    analysis.demo_button.click()
    assert analysis.model_selector.currentData() == model
    analysis.fit_button.click()
    wait_fit(app, analysis)
    assert analysis.fit_result.model == model
    assert analysis.fit_result.diagnostics.r_squared > 0.98
    assert analysis.fit_result.diagnostics.outside_error[30]
    assert not live.samples


def test_worker_failure_reenables_controls(widgets, monkeypatch):
    import hexflow.analysis_panel

    def fail(*args, **kwargs):
        raise ValueError("Test optimizer failure")

    app, live, analysis = widgets
    analysis.demo_button.click()
    monkeypatch.setattr(hexflow.analysis_panel, "fit_model", fail)
    analysis.fit_button.click()
    deadline = time.monotonic() + 10
    while analysis.busy and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert not analysis.busy
    assert analysis.fit_result is None
    assert analysis.fit_button.isEnabled()
    assert "Test optimizer failure" in analysis.status.text()
