"""Snapshot-based fitting workspace; live acquisition remains independent."""
import numpy as np

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Qt, QSize
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QComboBox, QLineEdit, QPushButton, QSplitter,
)
from hexflow.i18n import QFormLayout, QGroupBox, QLabel, QComboBox, QLineEdit, QPushButton, tr
import pyqtgraph as pg

from hexflow.models import MODELS, fit_model, evaluate_model
from hexflow.features import model_features
from hexflow.theme import style_graph


# 每种演示数据都带有明确的物理单位，并有一个故意加入的偏离点。
DEMO_MODELS = {
    "linear": ("Distance", "mm", (2, 1), 6),
    "quadratic": ("Distance", "m", (0.5, -2, 3), 5),
    "exponential_decay": ("Voltage", "V", (5, 2, 0.3), 10),
    "exponential_growth": ("Signal", "a.u.", (0.5, 3, 1), 6),
    "gaussian": ("Intensity", "a.u.", (4, 3, 0.7, 0.2), 6),
    "sine": ("Voltage", "V", (2, 2*np.pi/3, 0.4, 1), 12),
}
MODEL_LABELS = {
    "linear": "Linear",
    "quadratic": "Quadratic",
    "exponential_decay": "Exponential decay",
    "exponential_growth": "Exponential growth",
    "gaussian": "Gaussian",
    "sine": "Sinusoidal",
}


class FitSignals(QObject):
    # Qt 信号将后台计算结果安全传回主界面线程。
    finished = Signal(object, object)


class FitWorker(QRunnable):
    """只执行数学计算，不在后台线程操作 Qt 界面。"""

    def __init__(self, model, x, y, error, threshold, mode, params, origin):
        super().__init__()
        self.signals = FitSignals()
        self.model, self.x, self.y = model, x.copy(), y.copy()
        self.error, self.threshold = error, threshold
        self.mode, self.params, self.origin = mode, params, origin

    def run(self):
        try:
            if self.mode == "Reference model":
                result = evaluate_model(
                    self.model, self.x, self.y, self.params, self.error,
                    origin=self.origin, threshold=self.threshold,
                )
            else:
                result = fit_model(
                    self.model, self.x, self.y, self.error,
                    initial=self.params, threshold=self.threshold,
                )
            self.signals.finished.emit(result, None)
        except (ValueError, TypeError, ArithmeticError, RuntimeError) as error:
            self.signals.finished.emit(None, str(error))
        except Exception as error:
            # 后台任务异常也必须恢复按钮，避免界面永久显示正在拟合。
            self.signals.finished.emit(None, f"Fit failed: {error}")


class CompactPlotSplitter(QSplitter):
    # PyQtGraph 默认推荐高度较大；设置更紧凑的初始尺寸以同时查看残差和结果。
    def sizeHint(self):
        return QSize(super().sizeHint().width(), 345)


class AnalysisPanel(QWidget):
    """分析固定数据快照，提供模型结果、误差范围及残差图。"""

    def __init__(self, live_plot):
        super().__init__()
        self.live_plot = live_plot
        self.snapshot = {}
        self.times = np.array([])
        self.x = np.array([])
        self.y = np.array([])
        self.fit_result = None
        self.features = []
        self.worker = None
        self.busy = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        # 实时快照与模拟数据使用不同的数据来源；不写回串口记录。
        self.source_group = QGroupBox("Data source")
        source_layout = QVBoxLayout(self.source_group)
        row = QHBoxLayout()
        self.capture_button = QPushButton("Capture live snapshot")
        self.demo_selector = QComboBox()
        self._add_models(self.demo_selector)
        self.demo_selector.setCurrentIndex(self.demo_selector.findData("exponential_decay"))
        self.demo_button = QPushButton("Load demo")
        row.addWidget(self.capture_button)
        row.addStretch(1)
        row.addWidget(self.demo_selector, 1)
        row.addWidget(self.demo_button)
        source_layout.addLayout(row)
        self.source_label = QLabel("Capture live readings or load synthetic demo data.")
        self.source_label.setWordWrap(True)
        source_layout.addWidget(self.source_label)
        layout.addWidget(self.source_group)

        self.config_group = QGroupBox("Model settings")
        form = QFormLayout(self.config_group)
        fields = QHBoxLayout()
        self.field_selector = QComboBox()
        self.model_selector = QComboBox()
        self._add_models(self.model_selector)
        self.fit_mode = QComboBox()
        self.fit_mode.add_localized_items(["Auto fit", "Reference model"])
        fields.addWidget(self.field_selector, 1)
        fields.addWidget(self.model_selector, 1)
        fields.addWidget(self.fit_mode, 1)
        form.addRow("Field / model / mode", fields)

        # Auto fit 可选初值；Reference model 必须输入完整参数。
        self.params_label = QLabel("Initial parameters")
        self.params = QLineEdit()
        self.origin = QLineEdit("0")
        params_row = QHBoxLayout()
        params_row.addWidget(self.params, 1)
        params_row.addWidget(QLabel("Origin"))
        self.origin.setMaximumWidth(100)
        params_row.addWidget(self.origin)
        form.addRow(self.params_label, params_row)

        self.uncertainty = QLineEdit()
        self.uncertainty.setPlaceholderText("Not specified")
        self.threshold = QLineEdit("1")
        self.threshold.setMaximumWidth(80)
        errors = QHBoxLayout()
        errors.addWidget(self.uncertainty, 1)
        errors.addWidget(QLabel("Threshold ×"))
        errors.addWidget(self.threshold)
        self.fit_button = QPushButton("Fit model")
        self.fit_button.setProperty("role", "primary")
        errors.addWidget(self.fit_button)
        form.addRow("± uncertainty", errors)
        layout.addWidget(self.config_group)

        # 图例放在绘图区外，避免遮住真实采样点。
        self.legend = QLabel(
            '<span style="color:#60a5fa">●</span> Measurements &nbsp;&nbsp;'
            '<span style="color:#10b981">━</span> Model &nbsp;&nbsp;'
            '<span style="color:#ef4444">●</span> Outside uncertainty &nbsp;&nbsp;'
            '<span style="color:#d97706">◆</span> Model features'
        )
        layout.addWidget(self.legend)
        # 主图中同时绘制原始测量值、模型预测曲线、偏离点和物理特征点。
        splitter = CompactPlotSplitter(Qt.Orientation.Vertical)
        self.graph = pg.PlotWidget(background="#111827")
        self.graph.showGrid(x=True, y=True, alpha=0.22)
        self.samples_curve = self.graph.plot(
            [], [], pen=None, symbol="o", symbolSize=7, symbolBrush="#60a5fa",
            symbolPen=pg.mkPen("#dbeafe"), name="Measurements",
        )
        self.fit_curve = self.graph.plot(
            [], [], pen=pg.mkPen("#34d399", width=2.5), name="Model",
        )
        self.error_bars = pg.ErrorBarItem(pen=pg.mkPen("#94a3b8"))
        self.graph.addItem(self.error_bars)
        self.error_bars.setZValue(-1)
        self.error_bars.hide()
        self.outside_curve = self.graph.plot(
            [], [], pen=None, symbol="o", symbolSize=11, symbolBrush="#ef4444",
            symbolPen=pg.mkPen("#fecaca"), name="Outside uncertainty",
        )
        self.feature_curve = self.graph.plot(
            [], [], pen=None, symbol="d", symbolSize=12, symbolBrush="#fbbf24",
            symbolPen=pg.mkPen("#fef3c7"), name="Model features",
        )
        self.graph.setMinimumHeight(210)
        splitter.addWidget(self.graph)

        # 残差图与主图共享横轴；零线表示预测值与测量值完全一致。
        self.residual_graph = pg.PlotWidget(background="#111827")
        self.residual_graph.showGrid(x=True, y=True, alpha=0.22)
        self.zero_line = pg.InfiniteLine(pos=0, angle=0, pen=pg.mkPen("#94a3b8"))
        self.residual_graph.addItem(self.zero_line)
        self.residual_curve = self.residual_graph.plot(
            [], [], pen=None, symbol="o", symbolSize=6, symbolBrush="#60a5fa",
        )
        self.residual_outside = self.residual_graph.plot(
            [], [], pen=None, symbol="o", symbolSize=9, symbolBrush="#ef4444",
        )
        self.residual_graph.setXLink(self.graph)
        self.residual_graph.setMinimumHeight(115)
        splitter.addWidget(self.residual_graph)
        splitter.setSizes([230, 115])
        for graph in (self.graph, self.residual_graph):
            graph.getAxis("left").enableAutoSIPrefix(False)
            graph.getAxis("bottom").enableAutoSIPrefix(False)
        layout.addWidget(splitter, 1)

        self.equation = QLabel("No fitted model")
        self.metrics = QLabel("")
        self.feature_label = QLabel("")
        self.status = QLabel("Ready")
        self.status.setProperty("role", "status")
        self.equation.setProperty("role", "section")
        for label in (self.equation, self.metrics, self.feature_label, self.status):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            layout.addWidget(label)

        self.capture_button.clicked.connect(self.capture_live)
        self.demo_button.clicked.connect(self.load_demo)
        self.field_selector.currentIndexChanged.connect(self.change_field)
        self.model_selector.currentIndexChanged.connect(self.change_model)
        self.fit_mode.currentIndexChanged.connect(self.change_model)
        self.params.textChanged.connect(self.invalidate)
        self.origin.textChanged.connect(self.invalidate)
        self.threshold.textChanged.connect(self.invalidate)
        self.uncertainty.textChanged.connect(self.update_uncertainty)
        self.fit_button.clicked.connect(self.start_fit)
        self.change_model()
        self.config_group.setEnabled(False)

    def set_theme(self, theme):
        # 模型、原始测量、误差和异常点在浅色及深色背景均保持可区分。
        for graph in (self.graph, self.residual_graph):
            style_graph(graph, theme)
        for curve, colour in (
            (self.samples_curve, theme.data), (self.residual_curve, theme.data),
            (self.outside_curve, theme.error), (self.residual_outside, theme.error),
            (self.feature_curve, theme.feature),
        ):
            curve.setSymbolBrush(pg.mkBrush(colour))
            curve.setSymbolPen(pg.mkPen(colour))
        self.fit_curve.setPen(pg.mkPen(theme.fit, width=2.5))
        self.error_bars.setData(pen=pg.mkPen(theme.muted))
        self.zero_line.setPen(pg.mkPen(theme.muted))
        self.legend.setText(
            f'<span style="color:{theme.data}">●</span> Measurements &nbsp;&nbsp;'
            f'<span style="color:{theme.fit}">━</span> Model &nbsp;&nbsp;'
            f'<span style="color:{theme.error}">●</span> Outside uncertainty &nbsp;&nbsp;'
            f'<span style="color:{theme.feature}">◆</span> Model features'
        )

    @staticmethod
    def _add_models(combo):
        for key, label in MODEL_LABELS.items():
            combo.add_localized(label, key)

    def capture_live(self):
        # 获取当前缓存的独立副本：后续串口接收不会更改分析中的快照。
        samples = list(self.live_plot.samples)
        if not samples:
            self.status.setText("No live measurements available. Connect a device or load a demo.")
            return
        fields = self.live_plot.fields
        data = {
            name: (np.array([values[name] for _, values in samples], dtype=float),
                   field.unit, self.live_plot.uncertainties.get(name))
            for name, field in fields.items()
        }
        self.load_snapshot(
            np.array([time for time, _ in samples], dtype=float), data,
            "Live snapshot", "Host reception time", self.live_plot.field_selector.currentText(),
        )

    def load_demo(self):
        # 内置演示不需要串口；每个模型生成模拟数据、噪声和指定偏离点。
        model = self.demo_selector.currentData()
        field, unit, params, span = DEMO_MODELS[model]
        x = np.linspace(0, span, 61)
        y = MODELS[model].function(x, *params)
        y = y + np.random.default_rng(42).normal(0, 0.01, x.size)
        y[len(x)//2] += 0.2
        self.load_snapshot(x, {field: (y, unit, 0.05)},
                           f"Synthetic demo: {MODEL_LABELS[model]}", "Synthetic time", field)
        self.model_selector.setCurrentIndex(self.model_selector.findData(model))
        self.fit_mode.setCurrentIndex(self.fit_mode.findData("Auto fit"))
        self.change_model()

    def load_snapshot(self, x, data, source, time_label, selected):
        self.time_label = time_label
        self.times = x.copy()
        self.snapshot = data
        self.source_label.setText(f"{source} | {len(x)} samples captured")
        for graph in (self.graph, self.residual_graph):
            graph.setLabel("bottom", tr(time_label), units="s")
        previous = self.field_selector.blockSignals(True)
        self.field_selector.clear()
        self.field_selector.addItems(list(data))
        if selected in data:
            self.field_selector.setCurrentText(selected)
        self.field_selector.blockSignals(previous)
        self.config_group.setEnabled(True)
        self.change_field()

    def change_field(self):
        name = self.field_selector.currentText()
        if name not in self.snapshot:
            return
        y, unit, error = self.snapshot[name]
        finite = np.isfinite(self.times) & np.isfinite(y)
        # 非有限样本保留在快照中，但不会进入优化器。
        self.x, self.y = self.times[finite], y[finite]
        self.graph.setLabel("left", name, units=unit)
        self.residual_graph.setLabel("left", tr("Residual"), units=unit)
        self.samples_curve.setData(self.x, self.y)
        self.uncertainty.setText("" if error is None else str(error))
        self.update_uncertainty()
        self.graph.enableAutoRange()
        self.residual_graph.enableAutoRange()
        self.status.setText(
            f"{len(self.x)} finite samples | {int((~finite).sum())} excluded from fit"
        )

    def change_model(self):
        # 切换模式或模型时清掉旧参数，避免把 Gaussian 参数误用到指数模型。
        model = self.model_selector.currentData()
        names = ", ".join(MODELS[model].names)
        reference = self.fit_mode.currentData() == "Reference model"
        self.params.clear()
        self.params.setEnabled(reference or model not in {"linear", "quadratic"})
        self.params.setPlaceholderText(names if reference else "Optional: " + names)
        self.params_label.setText("Parameters" if reference else "Initial parameters")
        self.origin.setEnabled(reference)
        self.invalidate()

    def invalidate(self):
        # 任一设置变化都会清除之前的结果，不能把旧曲线当作新设置的结果。
        self.fit_result = None
        self.features = []
        for curve in (self.fit_curve, self.outside_curve, self.feature_curve,
                      self.residual_curve, self.residual_outside):
            curve.setData([], [])
        self.equation.setText("No fitted model")
        self.metrics.clear()
        self.feature_label.clear()
        self.status.setText("Ready to fit" if self.x.size else "Load data to fit a model.")

    def _error_value(self):
        text = self.uncertainty.text().strip()
        if not text:
            return None
        error = float(text)
        if not np.isfinite(error) or error <= 0:
            raise ValueError("Uncertainty must be a finite positive number")
        return error

    def update_uncertainty(self):
        self.invalidate()
        self.error_bars.hide()
        try:
            error = self._error_value()
            if error is not None and self.x.size:
                with np.errstate(over="ignore", invalid="ignore"):
                    valid = np.isfinite(self.y + error) & np.isfinite(self.y - error)
                if valid.any():
                    self.error_bars.setData(
                        x=self.x[valid], y=self.y[valid], top=error, bottom=error,
                        beam=max(float(np.ptp(self.x))*0.008, 0.001),
                    )
                    self.error_bars.show()
        except ValueError as error:
            self.status.setText(str(error))

    def start_fit(self):
        if self.busy:
            return
        self.invalidate()
        if self.x.size < 1:
            self.status.setText("No finite measurements available")
            return
        try:
            error = self._error_value()
            threshold = float(self.threshold.text())
            if not np.isfinite(threshold) or threshold <= 0:
                raise ValueError("Threshold must be finite and positive")
            reference = self.fit_mode.currentData() == "Reference model"
            text = self.params.text().strip() if self.params.isEnabled() else ""
            params = [float(part.strip()) for part in text.split(",")] if text else None
            if reference and params is None:
                raise ValueError("Enter reference model parameters separated by commas")
            origin = float(self.origin.text()) if reference else 0.0
        except ValueError as error:
            self.status.setText(f"Error: {error}")
            return

        # 拟合在后台线程运行；禁用分析设置以保证快照和结果一一对应。
        self.busy = True
        self.source_group.setEnabled(False)
        self.config_group.setEnabled(False)
        self.status.setText("Fitting model…")
        self.worker = FitWorker(
            self.model_selector.currentData(), self.x, self.y, error, threshold,
            self.fit_mode.currentData(), params, origin,
        )
        self.worker.signals.finished.connect(self.finish_fit)
        QThreadPool.globalInstance().start(self.worker)

    def finish_fit(self, result, error):
        # 该函数由 Qt 主线程调用，此时才更新绘图对象。
        self.busy = False
        self.worker = None
        self.source_group.setEnabled(True)
        self.config_group.setEnabled(True)
        if error is not None:
            self.status.setText(f"Error: {error}")
            return
        try:
            self.draw_fit(result)
        except (ValueError, ArithmeticError) as problem:
            self.invalidate()
            self.status.setText(f"Error displaying fit: {problem}")

    def draw_fit(self, result):
        # 密集采样预测曲线与原始数据点使用不同的数组。
        grid = np.linspace(float(self.x.min()), float(self.x.max()), 501)
        predicted = result.predict(grid)
        diagnostics = result.diagnostics
        descriptions, self.features = model_features(result, grid[0], grid[-1])
        self.fit_curve.setData(grid, predicted)
        self.residual_curve.setData(self.x, diagnostics.residuals)
        outside = diagnostics.outside_error
        if outside is not None:
            self.outside_curve.setData(self.x[outside], self.y[outside])
            self.residual_outside.setData(self.x[outside], diagnostics.residuals[outside])
        self.feature_curve.setData(
            [point.x for point in self.features], [point.y for point in self.features],
        )

        # 用颜色之外的数字和文字提供清晰的拟合结果。
        self.fit_result = result
        parameters = ", ".join(
            f"{name}={value:.6g}" for name, value in result.parameter_values.items()
        )
        score = diagnostics.r_squared
        score_text = "Undefined" if score is None else f"{score:.2%}"
        self.equation.setText(
            f"y = {result.formula} | t = x - ({result.origin:.6g}) | {parameters}"
        )
        unit = self.snapshot[self.field_selector.currentText()][1]
        count = "Not evaluated" if outside is None else str(int(outside.sum()))
        self.metrics.setText(
            f"R²: {score_text} | RMSE: {diagnostics.rmse:.6g} {unit}"
            f" | Outside uncertainty ×{diagnostics.threshold:g}: {count}"
        )
        self.feature_label.setText(("Features (time in s): " + " | ".join(descriptions))
                                   if descriptions else "No model features")
        reference = self.fit_mode.currentData() == "Reference model"
        method = "Reference evaluation; fixed parameters" if reference else "Unweighted fit"
        self.status.setText(
            f"{len(self.x)} snapshot samples | {method} | Marked points retained."
        )
        self.graph.enableAutoRange()
        self.residual_graph.enableAutoRange()

    def retranslate(self):
        # 只更新轴标签，保留用户参数、快照、拟合结果和坐标范围。
        if hasattr(self, "time_label"):
            for graph in (self.graph, self.residual_graph):
                graph.setLabel("bottom", tr(self.time_label), units="s")
        field = self.field_selector.currentText()
        if field in self.snapshot:
            self.residual_graph.setLabel("left", tr("Residual"), units=self.snapshot[field][1])
