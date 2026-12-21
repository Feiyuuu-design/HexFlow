"""Qt panel for fixed-length live serial decoding."""
import time
from collections import deque
from datetime import datetime
from pathlib import Path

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
from hexflow.recording import Measurement, CSVRecorder, export_measurements
from hexflow.transmit import (
    MAX_TX_BYTES, encode_transmission, validate_payload, format_traffic,
)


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
        # 最近帧缓存用于快速导出；持续 CSV 录制不受此容量限制。
        self.recent_records = deque(maxlen=PlotPanel.HISTORY_LIMIT)
        self.recorder = None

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

        # 允许用户精确发送设备文档中规定的指令，不自动附加 CRC。
        tx_group = QGroupBox("Transmit command")
        tx_layout = QVBoxLayout(tx_group)
        tx_row = QHBoxLayout()
        self.tx_mode = QComboBox()
        self.tx_mode.addItems(["HEX", "ASCII"])
        self.tx_input = QLineEdit()
        self.tx_input.setPlaceholderText("Enter command bytes or ASCII text")
        self.tx_ending = QComboBox()
        self.tx_ending.addItems(["None", "LF", "CR", "CRLF"])
        self.send_button = QPushButton("Send")
        self.send_file_button = QPushButton("Send binary file…")
        for widget in (self.tx_mode, self.tx_input, self.tx_ending,
                       self.send_button, self.send_file_button):
            tx_row.addWidget(widget, 1 if widget is self.tx_input else 0)
        tx_layout.addLayout(tx_row)
        self.tx_status = QLabel("Connect before sending. No automatic CRC is appended.")
        self.tx_status.setWordWrap(True)
        tx_layout.addWidget(self.tx_status)
        layout.addWidget(tx_group)
        self.tx_ending.setEnabled(False)
        self.send_button.setEnabled(False)
        self.send_file_button.setEnabled(False)

        # 持续记录与导出最近历史是两个不同的功能。
        record_row = QHBoxLayout()
        self.record_button = QPushButton("Record CSV…")
        self.stop_record_button = QPushButton("Stop recording")
        self.export_button = QPushButton("Export recent CSV…")
        for widget in (self.record_button, self.stop_record_button, self.export_button):
            widget.setEnabled(False)
            record_row.addWidget(widget)
        record_row.addStretch()
        layout.addLayout(record_row)
        self.record_status = QLabel("No recording")
        self.record_status.setWordWrap(True)
        layout.addWidget(self.record_status)

        # 显示最近一帧的值，不对解析引擎中的原始值四舍五入
        layout.addWidget(QLabel("Latest readings"))
        self.results = QTableWidget(0, 3)
        self.results.setHorizontalHeaderLabels(["Field", "Value", "Unit"])
        self.results.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.results.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results.verticalHeader().setVisible(False)
        layout.addWidget(self.results, 1)

        # 原始接收块日志有长度限制，防止长时间运行无限增长
        log_row = QHBoxLayout()
        log_row.addWidget(QLabel("Serial traffic (RX chunks / TX)"))
        log_row.addStretch()
        self.rx_mode = QComboBox()
        self.rx_mode.addItems(["HEX", "ASCII (escaped)"])
        log_row.addWidget(self.rx_mode)
        layout.addLayout(log_row)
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
        self.tx_mode.currentTextChanged.connect(self.change_tx_mode)
        self.send_button.clicked.connect(self.send_command)
        self.send_file_button.clicked.connect(self.send_file)
        self.tx_input.returnPressed.connect(self.send_command)
        self.record_button.clicked.connect(self.record_dialog)
        self.stop_record_button.clicked.connect(self.stop_recording)
        self.export_button.clicked.connect(self.export_dialog)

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
        self.recent_records.clear()
        self.export_button.setEnabled(False)
        self.record_status.setText("New session | No recording")
        self.record_button.setEnabled(True)
        self.send_button.setEnabled(True)
        self.send_file_button.setEnabled(True)
        self.tx_status.setText("Connected | Ready to send")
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
            self.raw_log.appendPlainText("RX: " + format_traffic(chunk, self.rx_mode.currentText()))

            # 从缓存中的数据提取、校验并解析所有有效帧
            latest = None
            # 同一个读取块中的帧使用同一主机接收时间，不能伪造采样间隔。
            elapsed = time.monotonic() - self.session_start
            for frame in self.buffer.feed(chunk):
                payload = frame[:-2] if self.use_crc else frame
                latest = decode_frame(payload, self.fields)
                self.accepted += 1
                self.plot_panel.record_sample(elapsed, latest)
                self.record_measurement(Measurement(elapsed, frame, dict(latest)))

            if self.recorder is not None:
                try:
                    self.recorder.flush()
                    self.record_status.setText(
                        f"Recording: {self.recorder.path.name} | {self.recorder.rows} rows written"
                    )
                except (OSError, ValueError) as error:
                    self.recording_failed(error)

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
        # 断开时自动结束录制并关闭文件，避免最后一批数据未刷新。
        connection, self.connection = self.connection, None
        self.stop_recording()
        self.record_button.setEnabled(False)
        self.send_button.setEnabled(False)
        self.send_file_button.setEnabled(False)
        self.tx_status.setText("Disconnected")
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


    def change_tx_mode(self, mode):
        # HEX 指令不允许暗中追加行结束符。
        self.tx_ending.setEnabled(mode == "ASCII")
        if mode != "ASCII":
            self.tx_ending.setCurrentText("None")

    def send_command(self):
        if self.connection is None:
            self.tx_status.setText("Connect before sending")
            return
        try:
            payload = encode_transmission(
                self.tx_input.text(), self.tx_mode.currentText(), self.tx_ending.currentText()
            )
            self.send_payload(payload)
        except (ValueError, TypeError) as error:
            self.tx_status.setText(f"Error: {error}")

    def send_file(self):
        if self.connection is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Send binary file")
        if path:
            try:
                # 限制读取量，避免将超大文件加载进内存或长时间阻塞串口。
                with open(path, "rb") as file:
                    payload = file.read(MAX_TX_BYTES + 1)
                self.send_payload(payload)
            except (OSError, ValueError) as error:
                self.tx_status.setText(f"Error: {error}")

    def send_payload(self, payload):
        payload = validate_payload(payload)
        if self.connection is None:
            self.tx_status.setText("Connect before sending")
            return
        try:
            # write 返回驱动接受的字节数，而非设备已成功执行指令的证明。
            written = self.connection.write(payload)
            self.raw_log.appendPlainText(
                f"TX ({written}/{len(payload)} bytes): " + payload[:written].hex(" ").upper()
            )
            self.tx_status.setText(
                f"Sent {written} bytes to serial driver" if written == len(payload)
                else f"Partial write: {written}/{len(payload)} bytes. Not automatically retried."
            )
        except (OSError, ValueError, TypeError) as error:
            self.tx_status.setText(
                f"Send error: {error} | Delivery may be partial; not automatically retried."
            )

    def _csv_path(self, purpose):
        # 使用独立 CSV 文件，默认不覆盖之前的实验记录。
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        initial = Path.home() / "Documents" / f"hexflow-{purpose}-{stamp}.csv"
        path, _ = QFileDialog.getSaveFileName(
            self, "Save measurement CSV", str(initial), "CSV files (*.csv)"
        )
        if not path:
            return None
        if Path(path).suffix.lower() != ".csv":
            path += ".csv"
        return Path(path)

    def record_dialog(self):
        if self.connection is None or self.recorder is not None:
            return
        path = self._csv_path("recording")
        if path is not None:
            self.start_recording(path)

    def start_recording(self, path):
        if self.connection is None or self.recorder is not None:
            return
        try:
            self.recorder = CSVRecorder(path, self.fields)
            self.record_button.setEnabled(False)
            self.stop_record_button.setEnabled(True)
            self.record_status.setText(
                f"Recording: {self.recorder.path.name} | 0 rows (from now)"
            )
        except (OSError, ValueError) as error:
            self.record_status.setText(f"Recording error: {error} | Choose a new CSV path")

    def record_measurement(self, record):
        # 先保留最近的测量快照，再按需写入长时间记录。
        self.recent_records.append(record)
        self.export_button.setEnabled(True)
        if self.recorder is not None:
            try:
                self.recorder.append(record)
            except (OSError, ValueError) as error:
                self.recording_failed(error)

    def recording_failed(self, error):
        # 磁盘写入失败不应该让实时串口监听停止。
        self.stop_recording()
        self.record_status.setText(
            f"Recording stopped: {error} | CSV may be incomplete; live reception continues"
        )

    def stop_recording(self):
        recorder, self.recorder = self.recorder, None
        if recorder is not None:
            try:
                recorder.close()
                self.record_status.setText(
                    f"Saved recording: {recorder.path.name} | {recorder.rows} rows"
                )
            except OSError as error:
                self.record_status.setText(f"Error closing CSV: {error} | File may be incomplete")
        self.record_button.setEnabled(self.connection is not None)
        self.stop_record_button.setEnabled(False)

    def export_dialog(self):
        if not self.recent_records:
            return
        path = self._csv_path("recent")
        if path is not None:
            self.export_recent(path)

    def export_recent(self, path):
        try:
            count = export_measurements(path, self.fields, list(self.recent_records))
            message = f"Exported {count} recent rows to {Path(path).name}"
            if self.recorder is not None:
                message += " | Recording continues"
            self.record_status.setText(message)
        except (OSError, ValueError) as error:
            self.record_status.setText(f"Export error: {error} | Choose a new CSV path")
