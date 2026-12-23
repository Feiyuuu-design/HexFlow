"""Live measurement history and optional user-supplied uncertainty."""
from collections import deque
import math

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QLineEdit, QPushButton, QFormLayout,
)
from hexflow.i18n import QLabel, QComboBox, QLineEdit, QPushButton, QFormLayout, tr
import numpy as np
import pyqtgraph as pg

from hexflow.theme import style_graph


class PlotPanel(QWidget):
    """绘制协议中的任意字段，不改变底层解析结果。"""

    HISTORY_LIMIT = 1000

    def __init__(self):
        super().__init__()

        # deque 达到上限后自动移除最早的样本，避免内存持续增长。
        # 每个样本包含主机接收时间和该帧的全部物理量。
        self.samples = deque(maxlen=self.HISTORY_LIMIT)
        self.fields = {}
        self.uncertainties = {}

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.field_selector = QComboBox()
        form.addRow("Field", self.field_selector)

        # 区分真实测量点与连接线：连接线不是拟合函数。
        self.mode = QComboBox()
        self.mode.add_localized_items(["Points + line", "Points", "Line"])
        form.addRow("Display", self.mode)

        # 空白表示没有提供不确定度；不自动假设传感器精度。
        self.uncertainty = QLineEdit()
        self.uncertainty.setPlaceholderText("Not set")
        self.apply_button = QPushButton("Apply")
        self.apply_button.setProperty("role", "primary")
        uncertainty_row = QHBoxLayout()
        uncertainty_row.addWidget(self.uncertainty, 1)
        uncertainty_row.addWidget(self.apply_button)
        self.uncertainty_label = QLabel("± uncertainty")
        form.addRow(self.uncertainty_label, uncertainty_row)
        layout.addLayout(form)
        self.uncertainty_status = QLabel(
            "Enter a positive symmetric error in the field's unit; leave blank to clear."
        )
        self.uncertainty_status.setWordWrap(True)
        layout.addWidget(self.uncertainty_status)

        # 一个图表展示一个物理量，避免不同单位共用纵轴。
        self.graph = pg.PlotWidget(background="#111827")
        self.graph.setLabel("bottom", tr("Host reception time"), units="s")
        self.graph.getAxis("bottom").enableAutoSIPrefix(False)
        self.graph.getAxis("left").enableAutoSIPrefix(False)
        self.graph.showGrid(x=True, y=True, alpha=0.25)

        # 只创建一次绘图对象；以后使用 setData 更新，减少重复开销。
        self.line_pen = pg.mkPen("#60a5fa", width=2)
        self.curve = self.graph.plot(
            [], [], pen=self.line_pen, symbol="o", symbolSize=9,
            symbolPen=pg.mkPen("#dbeafe"), symbolBrush=pg.mkBrush("#60a5fa"),
        )
        self.error_bars = pg.ErrorBarItem(pen=pg.mkPen("#fbbf24", width=1.5))
        self.graph.addItem(self.error_bars)
        self.error_bars.setZValue(-1)
        self.error_bars.hide()
        layout.addWidget(self.graph, 1)

        self.status = QLabel("Connect a serial device to start plotting.")
        self.status.setProperty("role", "status")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.field_selector.currentIndexChanged.connect(self.change_field)
        self.mode.currentIndexChanged.connect(self.refresh_plot)
        self.apply_button.clicked.connect(self.apply_uncertainty)
        self.uncertainty.returnPressed.connect(self.apply_uncertainty)
        self.set_fields([])

    def set_theme(self, theme):
        # 重设画笔后刷新已有测量值，不清空历史。
        style_graph(self.graph, theme)
        self.line_pen = pg.mkPen(theme.data, width=2)
        self.curve.setSymbolPen(pg.mkPen(theme.data))
        self.curve.setSymbolBrush(pg.mkBrush(theme.data))
        self.error_bars.setData(pen=pg.mkPen(theme.feature, width=1.5))
        self.refresh_plot()

    def set_fields(self, fields):
        """新连接建立后创建新的绘图会话，清除上一设备的配置与数据。"""
        self.samples.clear()
        self.fields = {field.name: field for field in fields}
        self.uncertainties.clear()

        # 批量替换下拉列表时暂停信号，避免中途刷新空字段。
        previous = self.field_selector.blockSignals(True)
        self.field_selector.clear()
        self.field_selector.addItems(list(self.fields))
        self.field_selector.blockSignals(previous)
        enabled = bool(self.fields)
        self.field_selector.setEnabled(enabled)
        self.uncertainty.setEnabled(enabled)
        self.apply_button.setEnabled(enabled)
        self.change_field()

    def record_sample(self, elapsed, values):
        """保存每一帧已解码的测量值；不在这里重复绘制图表。"""
        self.samples.append((elapsed, dict(values)))

    def change_field(self):
        # 切换字段时恢复其独立的不确定度和单位。
        name = self.field_selector.currentText()
        field = self.fields.get(name)
        unit = field.unit if field else ""
        self.graph.setLabel("left", name or tr("Reading"), units=unit)
        self.uncertainty_label.setText(
            f"± uncertainty ({unit})" if unit else "± uncertainty"
        )
        value = self.uncertainties.get(name)
        self.uncertainty.setText("" if value is None else str(value))
        self.uncertainty_status.setText(
            "Enter a positive symmetric error in the field's unit; leave blank to clear."
        )
        # 新字段可能有完全不同的范围，重新启用自动缩放。
        self.graph.enableAutoRange()
        self.refresh_plot()

    def apply_uncertainty(self):
        # 用户明确提供的误差才可以绘制，非法输入不会修改已保存的值。
        name = self.field_selector.currentText()
        if name not in self.fields:
            return
        text = self.uncertainty.text().strip()
        if not text:
            self.uncertainties.pop(name, None)
            self.uncertainty_status.setText("Uncertainty not specified.")
        else:
            try:
                value = float(text)
                if not math.isfinite(value) or value <= 0:
                    raise ValueError
            except ValueError:
                self.uncertainty_status.setText(
                    "Enter a finite positive number, or clear the input. Previous value kept."
                )
                return
            self.uncertainties[name] = value
            self.uncertainty_status.setText("User-supplied symmetric error applied.")
        self.refresh_plot()

    def refresh_plot(self):
        """将选中字段的历史数据一次性传递给 PyQtGraph。"""
        name = self.field_selector.currentText()
        if name not in self.fields:
            self.curve.setData([], [])
            self.error_bars.hide()
            self.status.setText("Connect a serial device to start plotting.")
            return

        # 将列表转换为数组，以便 PyQtGraph 高效绘图。
        x = np.asarray([sample[0] for sample in self.samples], dtype=float)
        y = np.asarray([sample[1][name] for sample in self.samples], dtype=float)

        # 非有限值保留在记录中，但不把 NaN 或无穷当作可绘制测量值。
        finite = np.isfinite(x) & np.isfinite(y)
        display_y = np.where(finite, y, np.nan)
        mode = self.mode.currentData()
        self.curve.setData(
            x, display_y, connect="finite",
            pen=None if mode == "Points" else self.line_pen,
            symbol=None if mode == "Line" else "o",
        )

        # top/bottom 表示从测量点向上、向下延伸的长度，不是总长度。
        error = self.uncertainties.get(name)
        self.error_bars.hide()
        if error is not None and finite.any():
            # 极端数值相加可能溢出；只画端点仍然有限的误差棒。
            with np.errstate(over="ignore", invalid="ignore"):
                valid = finite & np.isfinite(y + error) & np.isfinite(y - error)
            if valid.any():
                bar_x, bar_y = x[valid], y[valid]
                # 误差棒端帽宽度以横轴秒数为单位。
                beam = max(float(np.ptp(bar_x)) * 0.015, 0.001)
                self.error_bars.setData(
                    x=bar_x, y=bar_y, top=error, bottom=error, beam=beam,
                )
                self.error_bars.show()

        self.status.setText(
            f"{len(self.samples)} / {self.HISTORY_LIMIT} recent samples"
            f" | {int((~finite).sum())} non-finite"
            " | Host reception time (not device timestamps)"
        )

    def retranslate(self):
        self.graph.setLabel("bottom", tr("Host reception time"), units="s")
        if not self.field_selector.currentText():
            self.graph.setLabel("left", tr("Reading"))
