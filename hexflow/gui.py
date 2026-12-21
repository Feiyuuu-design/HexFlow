"""HexFlow desktop frame decoder (manual HEX input)."""

# 导入创建桌面窗口需要的 Qt 组件
import sys
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QFileDialog, QCheckBox, QTableWidget,
    QTableWidgetItem, QAbstractItemView, QHeaderView, QTabWidget,
)

# 复用项目已有的解析、协议加载和 CRC 模块
from hexflow.parser import parse_hex, decode_frame
from hexflow.protocol import load_fields
from hexflow.checksum import verify_crc16
from hexflow.live_panel import LivePanel
from hexflow.analysis_panel import AnalysisPanel

# 默认示例路径从代码位置计算，而不是依赖终端所在目录
DEFAULT_PROTOCOL = Path(__file__).resolve().parents[1] / "protocols" / "example_sensor.json"


class FrameDecoder(QWidget):
    """显示原始数据和解析后的物理量。"""

    def __init__(self):
        # 初始化 Qt 窗口及主布局
        super().__init__()
        self.setWindowTitle("HexFlow — Frame Decoder")
        self.resize(700, 500)
        layout = QVBoxLayout(self)

        # 协议文件选择区域
        layout.addWidget(QLabel("Protocol template"))
        protocol_row = QHBoxLayout()
        self.protocol_path = QLineEdit(str(DEFAULT_PROTOCOL))
        self.protocol_path.setReadOnly(True)
        self.protocol_button = QPushButton("Open JSON…")
        protocol_row.addWidget(self.protocol_path, 1)
        protocol_row.addWidget(self.protocol_button)
        layout.addLayout(protocol_row)

        # 用户在这里输入一帧 HEX 数据
        layout.addWidget(QLabel("HEX frame"))
        self.hex_input = QPlainTextEdit("AA 02 E8 03 FF 9C 0B B8")
        self.hex_input.setPlaceholderText("Enter hexadecimal bytes")
        self.hex_input.setMaximumHeight(100)
        layout.addWidget(self.hex_input)

        # 配置 CRC 校验并触发解析
        action_row = QHBoxLayout()
        self.crc_checkbox = QCheckBox("Verify CRC-16/MODBUS")
        self.decode_button = QPushButton("Decode")
        action_row.addWidget(self.crc_checkbox)
        action_row.addStretch(1)
        action_row.addWidget(self.decode_button)
        layout.addLayout(action_row)

        # 用表格显示字段名、物理值和单位
        self.results = QTableWidget(0, 3)
        self.results.setHorizontalHeaderLabels(["Field", "Value", "Unit"])
        self.results.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.results.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results.verticalHeader().setVisible(False)
        layout.addWidget(self.results, 1)

        # 状态文字显示成功或错误，不必打开额外弹窗
        self.status = QLabel("Ready")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        # 将按钮的 clicked 信号连接到对应的处理函数
        self.protocol_button.clicked.connect(self.choose_protocol)
        self.decode_button.clicked.connect(self.decode)

    def choose_protocol(self):
        # 打开系统文件选择对话框，只展示 JSON 文件
        path, _ = QFileDialog.getOpenFileName(
            self, "Open protocol template", str(DEFAULT_PROTOCOL.parent),
            "JSON files (*.json)"
        )
        if path:
            # 切换协议后清除旧读数，避免把它们当成新协议的结果
            self.protocol_path.setText(path)
            self.results.setRowCount(0)
            self.status.setText("Protocol selected. Ready to decode.")

    def decode(self):
        # 每次解析前清空旧值，失败时也不会残留上次的数据
        self.results.setRowCount(0)
        try:
            # 从 GUI 读取用户输入，转换成真正的字节
            frame = parse_hex(self.hex_input.toPlainText())
            if not frame:
                raise ValueError("Enter at least one byte")

            # 根据用户选择验证 CRC，并去掉末尾校验字段
            payload = frame
            if self.crc_checkbox.isChecked():
                if not verify_crc16(frame):
                    raise ValueError("CRC validation failed")
                payload = frame[:-2]

            # 使用同一个 JSON 解析引擎载入规则并解码
            fields = load_fields(self.protocol_path.text())
            values = decode_frame(payload, fields)

            # 填充结果表格；只调整显示精度，不改变底层数值
            self.results.setRowCount(len(fields))
            for row, field in enumerate(fields):
                value = values[field.name]
                display = format(value, ".12g") if isinstance(value, float) else str(value)
                for column, text in enumerate((field.name, display, field.unit)):
                    self.results.setItem(row, column, QTableWidgetItem(text))

            self.status.setText(f"Decoded {len(frame)} bytes | {len(fields)} fields")

        except (OSError, ValueError, TypeError) as error:
            # 将输入或协议异常显示在窗口中，而不是让程序崩溃
            self.results.setRowCount(0)
            self.status.setText(f"Error: {error}")


def main():
    # QApplication 负责处理鼠标、键盘等界面事件
    app = QApplication(sys.argv)
    # 四个标签页共享解析引擎；分析页使用独立的数据快照。
    window = QTabWidget()
    window.setWindowTitle("HexFlow — Serial Protocol Analyzer")
    window.resize(1000, 800)
    window.addTab(FrameDecoder(), "Manual decoder")
    live = LivePanel(DEFAULT_PROTOCOL)
    window.addTab(live, "Live serial")
    window.addTab(live.plot_panel, "Plots")
    window.addTab(AnalysisPanel(live.plot_panel), "Analysis")
    app.aboutToQuit.connect(live.disconnect_serial)
    window.show()

    # 进入事件循环，直到用户关闭窗口
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
