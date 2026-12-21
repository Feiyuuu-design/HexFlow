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
from hexflow.protocol import load_template, decode_template_frame
from hexflow.checksum import verify_crc16
from hexflow.live_panel import LivePanel
from hexflow.analysis_panel import AnalysisPanel
from hexflow.protocol_editor import ProtocolEditor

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
            try:
                self.set_protocol(path)
            except (OSError, ValueError, TypeError) as error:
                self.status.setText(f"Error: {error}")

    def set_protocol(self, path, template=None):
        # 如果模板保存了帧规则，手动解码直接使用这些规则。
        template = template if template is not None else load_template(path)
        self.protocol_path.setText(str(path))
        self.results.setRowCount(0)
        self.crc_checkbox.setEnabled(template.framing is None)
        self.crc_checkbox.setChecked(template.framing.crc16 if template.framing else False)
        self.status.setText("Protocol selected. Ready to decode.")

    def decode(self):
        # 每次解析前清空旧值，失败时也不会残留上次的数据
        self.results.setRowCount(0)
        try:
            # 从 GUI 读取用户输入，转换成真正的字节
            frame = parse_hex(self.hex_input.toPlainText())
            if not frame:
                raise ValueError("Enter at least one byte")

            template = load_template(self.protocol_path.text())
            fields = template.fields
            if template.framing is not None:
                # 完整模板自动校验帧头、总长度及 CRC。
                self.crc_checkbox.setChecked(template.framing.crc16)
                self.crc_checkbox.setEnabled(False)
                values = decode_template_frame(frame, template)
            else:
                # 旧版 fields-only 模板继续允许用户单独选择校验。
                self.crc_checkbox.setEnabled(True)
                payload = frame
                if self.crc_checkbox.isChecked():
                    if not verify_crc16(frame):
                        raise ValueError("CRC validation failed")
                    payload = frame[:-2]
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


class HexFlowWindow(QTabWidget):
    """主窗口负责标签页之间的协作，而不执行解析或数值计算。"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("HexFlow — Serial Protocol Analyzer")
        self.resize(1000, 800)
        self.manual = FrameDecoder()
        self.live = LivePanel(DEFAULT_PROTOCOL)
        self.editor = ProtocolEditor(DEFAULT_PROTOCOL)
        self.analysis = AnalysisPanel(self.live.plot_panel)
        self.addTab(self.manual, "Manual decoder")
        self.addTab(self.live, "Live serial")
        self.addTab(self.live.plot_panel, "Plots")
        self.addTab(self.analysis, "Analysis")
        self.addTab(self.editor, "Protocols")
        self.editor.use_requested.connect(self.apply_saved_protocol)

    def apply_saved_protocol(self, path):
        # 禁止在实时连接期间更改解码协议，避免混合不同设备的数据。
        if self.live.connection is not None:
            self.editor.status.setText("Disconnect the live serial port before applying a template.")
            return
        try:
            template = load_template(path)
            self.manual.set_protocol(path, template)
            self.live.set_protocol(path, template)
            self.editor.status.setText("Applied to Manual decoder and Live serial.")
        except (OSError, ValueError, TypeError) as error:
            self.editor.status.setText(f"Error: {error}")

    def closeEvent(self, event):
        # 关闭窗口前提醒用户保存尚未写入磁盘的协议。
        if not self.editor.confirm_discard():
            event.ignore()
            return
        self.live.disconnect_serial()
        super().closeEvent(event)


def main():
    # QApplication 负责处理鼠标、键盘等界面事件
    app = QApplication(sys.argv)
    window = HexFlowWindow()
    app.aboutToQuit.connect(window.live.disconnect_serial)
    window.show()

    # 进入事件循环，直到用户关闭窗口
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
