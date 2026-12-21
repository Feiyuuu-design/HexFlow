"""Qt panel for fixed-length live serial decoding."""
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QComboBox, QPushButton, QLineEdit, QSpinBox, QCheckBox,
    QFileDialog, QPlainTextEdit, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView,
)

from hexflow.transport import available_ports, open_port
from hexflow.parser import parse_hex, decode_frame
from hexflow.protocol import load_fields, load_template
from hexflow.checksum import verify_crc16
from hexflow.sync import HeaderFrameBuffer
from hexflow.plot_panel import PlotPanel


class LivePanel(QWidget):
    """接收串口数据，显示原始字节和最近一帧物理量。"""

    def __init__(self, default_protocol):
        super().__init__()
        self.default_protocol = default_protocol
        self.connection = None
        self.buffer = None
        self.fields = []
        self.accepted = 0
        self.use_crc = False
        # 绘图模块作为独立标签页，由主窗口加入界面。
        self.plot_panel = PlotPanel()
        self.session_start = 0.0

        layout = QVBoxLayout(self)

        # 串口区域：扫描结果可选择，也允许手动填写 PTY 地址
        connection_group = QGroupBox("Serial connection")
        connection_form = QFormLayout(connection_group)
        self.port = QComboBox()
        self.port.setEditable(True)
        self.port.lineEdit().setPlaceholderText("Select or enter serial port")
        self.refresh_button = QPushButton("Refresh")
        port_row = QHBoxLayout()
        port_row.addWidget(self.port, 1)
        port_row.addWidget(self.refresh_button)
        connection_form.addRow("Port", port_row)

        # 配置串口参数，默认 115200 8N1
        self.baudrate = QComboBox()
        self.baudrate.setEditable(True)
        self.baudrate.addItems(["9600", "19200", "38400", "57600", "115200"])
        self.baudrate.setCurrentText("115200")
        self.data_bits = QComboBox()
        self.data_bits.addItems(["5", "6", "7", "8"])
        self.data_bits.setCurrentText("8")
        self.parity = QComboBox()
        self.parity.addItems(["N", "E", "O", "M", "S"])
        self.stop_bits = QComboBox()
        self.stop_bits.addItems(["1", "1.5", "2"])
        serial_row = QHBoxLayout()
        for label, widget in [
            ("Baud", self.baudrate), ("Bits", self.data_bits),
            ("Parity", self.parity), ("Stop", self.stop_bits)
        ]:
            serial_row.addWidget(QLabel(label))
            serial_row.addWidget(widget)
        connection_form.addRow("Settings", serial_row)
        layout.addWidget(connection_group)

        # 通信协议区域：帧头、总字节数和 CRC 校验
        protocol_group = QGroupBox("Protocol and framing")
        protocol_form = QFormLayout(protocol_group)
        self.protocol_path = QLineEdit(str(default_protocol))
        self.protocol_path.setReadOnly(True)
        self.protocol_button = QPushButton("Open JSON…")
        protocol_row = QHBoxLayout()
        protocol_row.addWidget(self.protocol_path, 1)
        protocol_row.addWidget(self.protocol_button)
        protocol_form.addRow("Template", protocol_row)
        self.header = QLineEdit("AA 02")
        self.frame_length = QSpinBox()
        self.frame_length.setRange(1, 4096)
        self.frame_length.setValue(10)
        self.crc = QCheckBox("CRC-16/MODBUS")
        self.crc.setChecked(True)
        frame_row = QHBoxLayout()
        frame_row.addWidget(QLabel("Header"))
        frame_row.addWidget(self.header)
        frame_row.addWidget(QLabel("Total bytes"))
        frame_row.addWidget(self.frame_length)
        frame_row.addWidget(self.crc)
        protocol_form.addRow("Frame", frame_row)
        layout.addWidget(protocol_group)

        # 连接和断开控制
        buttons = QHBoxLayout()
        self.connect_button = QPushButton("Connect")
        self.disconnect_button = QPushButton("Disconnect")
        self.disconnect_button.setEnabled(False)
        buttons.addStretch()
        buttons.addWidget(self.connect_button)
        buttons.addWidget(self.disconnect_button)
        layout.addLayout(buttons)

        # 显示最近一帧的值，不对解析引擎中的原始值四舍五入
        layout.addWidget(QLabel("Latest readings"))
        self.results = QTableWidget(0, 3)
        self.results.setHorizontalHeaderLabels(["Field", "Value", "Unit"])
        self.results.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.results.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results.verticalHeader().setVisible(False)
        layout.addWidget(self.results, 1)

        # 原始接收块日志有长度限制，防止长时间运行无限增长
        layout.addWidget(QLabel("Raw received bytes (chunks)"))
        self.raw_log = QPlainTextEdit()
        self.raw_log.setReadOnly(True)
        self.raw_log.document().setMaximumBlockCount(200)
        self.raw_log.setMinimumHeight(90)
        layout.addWidget(self.raw_log, 1)
        self.status = QLabel("Disconnected")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        # 在连接期间锁定所有串口和协议配置
        self.config_widgets = [connection_group, protocol_group]
        self.refresh_button.clicked.connect(self.refresh_ports)
        self.protocol_button.clicked.connect(self.choose_protocol)
        self.connect_button.clicked.connect(self.connect_serial)
        self.disconnect_button.clicked.connect(self.disconnect_serial)

        # 每50ms触发一次非阻塞读取，不写阻塞的 while True
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.poll_serial)
        self.refresh_ports()

    def refresh_ports(self):
        # 保留手动填写的地址，不自动连接系统串口
        current = self.port.currentText()
        try:
            ports = available_ports()
        except (OSError, ValueError) as error:
            self.status.setText(f"Error scanning ports: {error}")
            return
        self.port.clear()
        self.port.addItems(ports)
        self.port.setCurrentIndex(-1)
        self.port.setEditText(current)

    def choose_protocol(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open protocol template", str(self.default_protocol.parent),
            "JSON files (*.json)"
        )
        if path:
            try:
                self.set_protocol(path)
            except (OSError, ValueError, TypeError) as error:
                self.status.setText(f"Error: {error}")

    def set_protocol(self, path, template=None):
        # 保存过帧结构的模板自动填充串口成帧参数；旧模板保持手动配置。
        if self.connection is not None:
            raise ValueError("Disconnect before changing the protocol")
        template = template if template is not None else load_template(path)
        self.protocol_path.setText(str(path))
        if template.framing is not None:
            self.header.setText(template.framing.header.hex(" ").upper())
            self.frame_length.setValue(template.framing.frame_length)
            self.crc.setChecked(template.framing.crc16)
        message = "Protocol selected. Ready to connect." if template.framing else (
            "Fields-only template selected. Verify header, frame length and CRC before connecting."
        )
        if self.results.rowCount():
            message += " | Last readings retained until reconnect"
        self.status.setText(message)

    def connect_serial(self):
        if self.connection is not None:
            return
        # 先验证协议，再尝试打开 USB/虚拟串口
        try:
            name = self.port.currentText().strip()
            if not name:
                raise ValueError("Select or enter a serial port")
            header = parse_hex(self.header.text())
            length = self.frame_length.value()
            use_crc = self.crc.isChecked()
            payload_length = length - (2 if use_crc else 0)
            if not header or payload_length < len(header):
                raise ValueError("Frame length is too short for header and CRC")
            fields = load_fields(self.protocol_path.text())
            # 用占位帧验证配置中的字段是否越界或重复
            decode_frame(bytes(payload_length), fields)
            buffer = HeaderFrameBuffer(length, header, verify_crc16 if use_crc else None)
            connection = open_port(
                name, baudrate=int(self.baudrate.currentText()),
                data_bits=int(self.data_bits.currentText()),
                parity=self.parity.currentText(),
                stop_bits=float(self.stop_bits.currentText()),
                timeout=0,  # 非阻塞，避免 GUI 等待串口数据
            )
        except (OSError, ValueError, TypeError) as error:
            self.status.setText(f"Error: {error}")
            return

        # 每次连接使用全新的帧缓存及统计
        self.connection = connection
        self.buffer = buffer
        self.fields = fields
        self.use_crc = use_crc
        self.accepted = 0
        self.raw_log.clear()
        self.results.setRowCount(0)
        # 连接成功后才重置历史；设备时间戳尚未纳入协议。
        self.plot_panel.set_fields(fields)
        self.session_start = time.monotonic()
        for widget in self.config_widgets:
            widget.setEnabled(False)
        self.connect_button.setEnabled(False)
        self.disconnect_button.setEnabled(True)
        self.status.setText(f"Connected: {name} | Waiting for data")
        self.timer.start()

    def poll_serial(self):
        # 定时器触发：有限量读取，不等待完整帧
        if self.connection is None:
            return
        try:
            chunk = self.connection.read(4096)
            if not chunk:
                return

            # 记录实际接收的字节块；一个块不一定等于一个完整帧
            self.raw_log.appendPlainText(chunk.hex(" ").upper())

            # 从缓存中的数据提取、校验并解析所有有效帧
            latest = None
            # 同一个读取块中的帧使用同一主机接收时间，不能伪造采样间隔。
            elapsed = time.monotonic() - self.session_start
            for frame in self.buffer.feed(chunk):
                payload = frame[:-2] if self.use_crc else frame
                latest = decode_frame(payload, self.fields)
                self.accepted += 1
                self.plot_panel.record_sample(elapsed, latest)

            # 表格只显示最近一帧；统计仍记录所有有效帧
            if latest is not None:
                # 一次读取可能有多帧：全部保存，只刷新图表一次。
                self.plot_panel.refresh_plot()
                self.results.setRowCount(len(self.fields))
                for row, field in enumerate(self.fields):
                    value = latest[field.name]
                    display = format(value, ".12g") if isinstance(value, float) else str(value)
                    for column, text in enumerate((field.name, display, field.unit)):
                        self.results.setItem(row, column, QTableWidgetItem(text))

            self.status.setText(
                f"Accepted: {self.accepted} | Rejected: {self.buffer.rejected_frames} | "
                f"Discarded: {self.buffer.discarded_bytes} | Pending: {self.buffer.pending_bytes}"
            )
        except (OSError, ValueError, TypeError) as error:
            # 设备断开或数据解析异常时，安全地停止监听
            self.disconnect_serial()
            self.status.setText(f"Error: {error} | Disconnected")

    def disconnect_serial(self):
        # 停止定时器并释放串口，恢复界面控件
        self.timer.stop()
        connection, self.connection = self.connection, None
        message = "Disconnected"
        if connection is not None:
            try:
                connection.close()
            except OSError as error:
                message = f"Error closing port: {error}"
        for widget in self.config_widgets:
            widget.setEnabled(True)
        self.connect_button.setEnabled(True)
        self.disconnect_button.setEnabled(False)
        if self.results.rowCount():
            message += " | Last readings retained"
        self.status.setText(message)
