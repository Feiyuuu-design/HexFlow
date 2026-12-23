"""No-code protocol editor, JSON management and sample frame validation."""
from pathlib import Path
import sys

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QLineEdit, QComboBox, QSpinBox, QCheckBox, QPushButton,
    QPlainTextEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QFileDialog, QMessageBox,
)
from hexflow.i18n import QFormLayout, QGroupBox, QLabel, QLineEdit, QComboBox, QCheckBox, QPushButton, QPlainTextEdit, QTableWidget, QFileDialog, QMessageBox, tr

from hexflow.import_dialog import ImportDialog
from PySide6.QtWidgets import QDialog
from hexflow.connection_profile import SerialSettings
from hexflow.text_protocol import TextFramingSpec, TextFieldSpec, SEPARATORS, LINE_ENDINGS, encode_manual_line, text_tokens
from hexflow.variable_protocol import LengthFramingSpec
from hexflow.parser import FieldSpec, TYPE_FORMATS, parse_hex
from hexflow.theme import configure_table, mono_font
from hexflow.protocol import (
    ProtocolTemplate, FramingSpec, load_template, save_template,
    validate_template, decode_template_frame, field_width,
)


class ProtocolEditor(QWidget):
    """将协议规则表现为可编辑的字段表格，不要求用户编写代码。"""

    use_requested = Signal(str)

    def __init__(self, default_protocol):
        super().__init__()
        self.default_protocol = Path(default_protocol)
        self.saved_path = None
        self.dirty = False
        self.loading = False
        self.ascii_mode = False
        self.variable_mode = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        actions = QHBoxLayout()
        self.new_button = QPushButton("New")
        self.open_button = QPushButton("Open JSON…")
        self.example_button = QPushButton("Load example")
        self.ascii_button = QPushButton("ASCII example")
        self.variable_button = QPushButton("Length example")
        self.ai_button = QPushButton("AI import…")
        self.save_button = QPushButton("Save as JSON…")
        self.use_button = QPushButton("Use saved template")
        self.use_button.setProperty("role", "primary")
        for button in (self.new_button, self.open_button, self.example_button, self.ascii_button, self.variable_button, self.ai_button):
            actions.addWidget(button)
        actions.addStretch()
        actions.addWidget(self.save_button)
        actions.addWidget(self.use_button)
        layout.addLayout(actions)
        self.document_label = QLabel("")
        self.document_label.setWordWrap(True)
        layout.addWidget(self.document_label)

        config = QFormLayout()
        self.protocol_name = QLineEdit()
        config.addRow("Protocol name", self.protocol_name)
        self.fixed = QCheckBox("Include fixed-length framing")
        self.header = QLineEdit("AA 02")
        self.length = QSpinBox()
        self.length.setRange(1, 4096)
        self.length.setValue(10)
        self.crc = QCheckBox("CRC-16/MODBUS")
        self.crc.setChecked(True)
        self.binary_framing = QWidget()
        framing = QHBoxLayout(self.binary_framing)
        framing.setContentsMargins(0, 0, 0, 0)
        framing.addWidget(self.fixed)
        framing.addWidget(QLabel("Header"))
        framing.addWidget(self.header, 1)
        framing.addWidget(QLabel("Total bytes"))
        framing.addWidget(self.length)
        framing.addWidget(self.crc)
        config.addRow("Framing", self.binary_framing)
        self.binary_label = config.labelForField(self.binary_framing)
        # 文本协议用列索引与分隔符，不再使用二进制字节偏移。
        self.text_framing = QWidget()
        text_row = QHBoxLayout(self.text_framing)
        text_row.setContentsMargins(0, 0, 0, 0)
        self.text_separator = QComboBox()
        self.text_separator.addItems(list(SEPARATORS))
        self.text_ending = QComboBox()
        self.text_ending.addItems(list(LINE_ENDINGS))
        self.text_columns = QSpinBox()
        self.text_columns.setRange(1, 128)
        self.text_prefix = QLineEdit()
        self.text_prefix.setPlaceholderText("Optional exact prefix")
        for label, control in (("Separator", self.text_separator), ("Line ending", self.text_ending), ("Columns", self.text_columns), ("Prefix", self.text_prefix)):
            text_row.addWidget(QLabel(label))
            text_row.addWidget(control, 1 if control is self.text_prefix else 0)
        config.addRow(self.text_framing)
        self.text_framing.hide()
        # 长度字段模式和固定长度模式互斥；保留完整配置，便于无代码编辑。
        self.variable_framing = QWidget()
        variable_layout = QVBoxLayout(self.variable_framing)
        variable_layout.setContentsMargins(0, 0, 0, 0)
        self.var_header = QLineEdit("AA 55")
        self.var_offset = QSpinBox()
        self.var_offset.setRange(0, 4095)
        self.var_size = QComboBox()
        self.var_size.addItems(["1", "2"])
        self.var_endian = QComboBox()
        self.var_endian.addItems(["big", "little"])
        self.var_adjust = QSpinBox()
        self.var_adjust.setRange(-4096, 4096)
        self.var_min = QSpinBox()
        self.var_min.setRange(1, 4096)
        self.var_max = QSpinBox()
        self.var_max.setRange(1, 4096)
        self.var_idle = QSpinBox()
        self.var_idle.setRange(100, 60000)
        self.var_idle.setSuffix(" ms")
        self.var_idle.setValue(1000)
        self.var_crc = QCheckBox("CRC-16/MODBUS")
        first = QHBoxLayout()
        for label, control in (("Header", self.var_header), ("Length offset", self.var_offset), ("Length bytes", self.var_size), ("Endian", self.var_endian), ("Adjustment", self.var_adjust)):
            first.addWidget(QLabel(label))
            first.addWidget(control, 1 if control is self.var_header else 0)
        variable_layout.addLayout(first)
        second = QHBoxLayout()
        for label, control in (("Min wire bytes", self.var_min), ("Max wire bytes", self.var_max), ("Idle timeout", self.var_idle)):
            second.addWidget(QLabel(label))
            second.addWidget(control)
        second.addWidget(self.var_crc)
        second.addStretch()
        variable_layout.addLayout(second)
        formula = QLabel("Total wire bytes = unsigned length field + adjustment (including CRC).")
        formula.setWordWrap(True)
        variable_layout.addWidget(formula)
        config.addRow(self.variable_framing)
        self.variable_framing.hide()
        layout.addLayout(config)

        # 串口参数是可选且完整的。未填写不会假定新设备的连接参数。
        connection = QHBoxLayout()
        self.include_serial = QCheckBox("Include serial settings")
        self.serial_baud = QLineEdit("9600")
        self.serial_baud.setMaximumWidth(100)
        self.serial_bits = QComboBox()
        self.serial_bits.addItems(["5", "6", "7", "8"])
        self.serial_bits.setCurrentText("8")
        self.serial_parity = QComboBox()
        self.serial_parity.addItems(["N", "E", "O", "M", "S"])
        self.serial_stop = QComboBox()
        self.serial_stop.addItems(["1", "1.5", "2"])
        connection.addWidget(self.include_serial)
        for label, widget in (("Baud", self.serial_baud), ("Bits", self.serial_bits), ("Parity", self.serial_parity), ("Stop", self.serial_stop)):
            connection.addWidget(QLabel(label))
            connection.addWidget(widget)
        connection.addStretch()
        config.addRow("Serial settings", connection)
        # 只有匹配当前响应模板的 03/04 读取指令可写入模板。
        self.read_request = QLineEdit()
        self.read_request.setPlaceholderText("Optional complete 8-byte Modbus read request (03/04)")
        self.read_request.setFont(mono_font())
        config.addRow("Read request", self.read_request)
        self.request_label = config.labelForField(self.read_request)

        self.field_hint = QLabel("Field offsets start at byte 0, including the header. Byte width follows the data type.")
        self.field_hint.setWordWrap(True)
        layout.addWidget(self.field_hint)
        self.fields_table = QTableWidget(0, 8)
        self.fields_table.setHorizontalHeaderLabels([
            "Field", "Byte offset", "Type", "Bytes", "Endian", "Scale", "Value offset", "Unit"
        ])
        header = self.fields_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for column, width in enumerate([190, 90, 105, 60, 90, 100, 110, 120]):
            self.fields_table.setColumnWidth(column, width)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.fields_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.fields_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        configure_table(self.fields_table)
        self.fields_table.verticalHeader().setDefaultSectionSize(35)
        layout.addWidget(self.fields_table, 2)
        field_actions = QHBoxLayout()
        self.add_button = QPushButton("+ Add field")
        self.remove_button = QPushButton("Remove selected")
        field_actions.addWidget(self.add_button)
        field_actions.addWidget(self.remove_button)
        field_actions.addStretch()
        layout.addLayout(field_actions)

        # 在保存协议或连接设备之前，直接用一帧已知数据验证配置。
        tester = QGroupBox("Test frame")
        test_layout = QVBoxLayout(tester)
        self.hex_input = QPlainTextEdit()
        self.hex_input.setPlaceholderText("Enter HEX bytes including header and CRC, if configured")
        self.hex_input.setMaximumHeight(65)
        self.hex_input.setFont(mono_font())
        test_layout.addWidget(self.hex_input)
        self.test_button = QPushButton("Validate and decode")
        test_layout.addWidget(self.test_button)
        self.results = QTableWidget(0, 4)
        self.results.setHorizontalHeaderLabels(["Field", "Field bytes", "Value", "Unit"])
        self.results.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.results.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results.verticalHeader().setVisible(False)
        configure_table(self.results)
        test_layout.addWidget(self.results)
        layout.addWidget(tester, 2)
        self.status = QLabel("Ready")
        self.status.setProperty("role", "status")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.new_button.clicked.connect(self.new_protocol)
        self.open_button.clicked.connect(self.open_protocol)
        self.example_button.clicked.connect(self.load_example)
        self.ascii_button.clicked.connect(self.load_ascii_example)
        self.variable_button.clicked.connect(self.load_variable_example)
        self.var_header.textChanged.connect(self.changed)
        self.var_size.currentTextChanged.connect(self.changed)
        self.var_endian.currentTextChanged.connect(self.changed)
        self.var_crc.toggled.connect(self.changed)
        for control in (self.var_offset, self.var_adjust, self.var_min, self.var_max, self.var_idle):
            control.valueChanged.connect(self.changed)
        self.text_separator.currentTextChanged.connect(self.changed)
        self.text_ending.currentTextChanged.connect(self.changed)
        self.text_columns.valueChanged.connect(self.changed)
        self.text_prefix.textChanged.connect(self.changed)
        self.ai_button.clicked.connect(self.import_manual)
        self.save_button.clicked.connect(self.save_dialog)
        self.use_button.clicked.connect(self.use_saved)
        self.add_button.clicked.connect(self.add_field)
        self.remove_button.clicked.connect(self.remove_fields)
        self.test_button.clicked.connect(self.test_frame)
        self.fields_table.itemChanged.connect(self.changed)
        self.protocol_name.textChanged.connect(self.changed)
        self.fixed.toggled.connect(self.framing_changed)
        self.header.textChanged.connect(self.changed)
        self.length.valueChanged.connect(self.changed)
        self.crc.toggled.connect(self.changed)
        self.include_serial.toggled.connect(self.serial_changed)
        self.serial_baud.textChanged.connect(self.changed)
        self.serial_bits.currentTextChanged.connect(self.changed)
        self.serial_parity.currentTextChanged.connect(self.changed)
        self.serial_stop.currentTextChanged.connect(self.changed)
        self.read_request.textChanged.connect(self.changed)
        self.hex_input.textChanged.connect(self.clear_results)

        # 自带示例的已知帧结构便于用户第一次启动时立即验证。
        self.load_example()

    def clear_results(self):
        # 字段或输入变更后，不能继续把之前的读数当作当前结果。
        self.results.setRowCount(0)

    def update_document(self):
        if self.saved_path is None:
            self.document_label.setText("Unsaved template")
        else:
            name = self.saved_path.name
            self.document_label.setText(f"{name}" + (" — modified" if self.dirty else " — saved"))
        self.use_button.setEnabled(self.saved_path is not None and not self.dirty)

    def changed(self, *args):
        if self.loading:
            return
        self.dirty = True
        self.clear_results()
        self.status.setText("Protocol changed. Validate or save the template.")
        self.update_document()

    def framing_changed(self, *args):
        for control in (self.header, self.length, self.crc):
            control.setEnabled(self.fixed.isChecked())
        self.changed()

    def serial_changed(self, *args):
        for widget in (self.serial_baud, self.serial_bits, self.serial_parity, self.serial_stop):
            widget.setEnabled(self.include_serial.isChecked())
        self.changed()

    def _item(self, row, column, value, editable=True):
        item = QTableWidgetItem(str(value))
        if not editable:
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.fields_table.setItem(row, column, item)

    def _append_field(self, field):
        # 类型和字节序使用下拉框，字节数自动随类型变化。
        row = self.fields_table.rowCount()
        self.fields_table.insertRow(row)
        self._item(row, 0, field.name)
        self._item(row, 1, field.column if self.ascii_mode else field.byte_offset)
        data_type = QComboBox()
        data_type.addItems(["int", "float"] if self.ascii_mode else list(TYPE_FORMATS))
        data_type.setCurrentText(field.data_type)
        self.fields_table.setCellWidget(row, 2, data_type)
        self._item(row, 3, "" if self.ascii_mode else field_width(field.data_type), editable=False)
        endian = QComboBox()
        endian.addItems(["big", "little"])
        endian.setCurrentText("big" if self.ascii_mode else field.endian)
        self.fields_table.setCellWidget(row, 4, endian)
        self._item(row, 5, field.scale)
        self._item(row, 6, field.value_offset)
        self._item(row, 7, field.unit)
        data_type.currentTextChanged.connect(self.update_widths)
        endian.currentTextChanged.connect(self.changed)

    def update_widths(self, *args):
        # 不能记住初始行索引，因为用户可能插入或删除表格行。
        previous = self.fields_table.blockSignals(True)
        for row in range(self.fields_table.rowCount()):
            data_type = self.fields_table.cellWidget(row, 2).currentText()
            self._item(row, 3, "" if self.ascii_mode else field_width(data_type), editable=False)
        self.fields_table.blockSignals(previous)
        self.changed()

    def add_field(self):
        row = self.fields_table.rowCount()
        names = {self.fields_table.item(i, 0).text() for i in range(row)}
        index = row + 1
        while f"Field {index}" in names:
            index += 1
        offset = 0
        # 默认将新字段接在现有字段之后；非法输入由验证函数处理。
        for i in range(row):
            try:
                start = int(self.fields_table.item(i, 1).text())
                width = 1 if self.ascii_mode else int(self.fields_table.item(i, 3).text())
                offset = max(offset, start + width)
            except ValueError:
                continue
        self._append_field(TextFieldSpec(f"Field {index}", offset) if self.ascii_mode else FieldSpec(f"Field {index}", offset, "uint8"))
        self.fields_table.selectRow(row)
        self.changed()

    def remove_fields(self):
        # 从下往上删除，避免行索引改变后误删其他字段。
        rows = {index.row() for index in self.fields_table.selectionModel().selectedRows()}
        for row in sorted(rows, reverse=True):
            self.fields_table.removeRow(row)
        if rows:
            self.changed()

    def confirm_discard(self):
        if not self.dirty:
            return True
        answer = QMessageBox.question(
            self, "Discard unsaved template?",
            "The current template has unsaved changes. Discard them?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        return answer == QMessageBox.StandardButton.Discard

    def show_template(self, template, path=None):
        # 批量装载前暂时关闭编辑状态，避免错误标记为用户修改。
        validate_template(template)
        self.loading = True
        try:
            self.protocol_name.setText(template.name)
            self.ascii_mode = template.text is not None
            self.variable_mode = template.variable is not None
            fixed_mode = not self.ascii_mode and not self.variable_mode
            self.binary_framing.setVisible(fixed_mode)
            self.binary_label.setVisible(fixed_mode)
            self.variable_framing.setVisible(self.variable_mode)
            self.text_framing.setVisible(self.ascii_mode)
            self.read_request.setEnabled(fixed_mode)
            self.read_request.setVisible(fixed_mode)
            self.request_label.setVisible(fixed_mode)
            if self.variable_mode:
                spec = template.variable
                self.var_header.setText(spec.header.hex(" ").upper())
                self.var_offset.setValue(spec.length_offset)
                self.var_size.setCurrentText(str(spec.length_size))
                self.var_endian.setCurrentText(spec.endian)
                self.var_adjust.setValue(spec.length_adjustment)
                self.var_min.setValue(spec.min_frame_length)
                self.var_max.setValue(spec.max_frame_length)
                self.var_idle.setValue(spec.idle_timeout_ms)
                self.var_crc.setChecked(spec.crc16)
            self.fields_table.setColumnHidden(3, self.ascii_mode)
            self.fields_table.setColumnHidden(4, self.ascii_mode)
            self.fields_table.setHorizontalHeaderLabels([
                "Field", "Column" if self.ascii_mode else "Byte offset", "Type", "Bytes", "Endian", "Scale", "Value offset", "Unit"
            ])
            self.results.setHorizontalHeaderLabels(["Field", "Raw token" if self.ascii_mode else "Field bytes", "Value", "Unit"])
            self.field_hint.setText("ASCII columns start at 0, after the exact prefix." if self.ascii_mode else "Field offsets start at byte 0, including the header. Byte width follows the data type.")
            self.hex_input.setPlaceholderText("Enter one ASCII record" if self.ascii_mode else "Enter HEX bytes including header and CRC, if configured")
            if self.ascii_mode:
                spec = template.text
                self.text_separator.setCurrentText(spec.separator)
                self.text_ending.setCurrentText(spec.line_ending)
                self.text_columns.setValue(spec.columns)
                self.text_prefix.setText(spec.prefix)
            self.fields_table.setRowCount(0)
            for field in template.fields:
                self._append_field(field)
            framing = template.framing
            self.fixed.setChecked(framing is not None)
            if framing is not None:
                self.header.setText(framing.header.hex(" ").upper())
                self.length.setValue(framing.frame_length)
                self.crc.setChecked(framing.crc16)
            else:
                # 没有成帧参数时不沿用上一设备的帧头或校验设置。
                self.header.clear()
                required = 1 if self.ascii_mode else max(field.byte_offset + field_width(field.data_type)
                               for field in template.fields)
                self.length.setValue(min(4096, max(1, required)))
                self.crc.setChecked(False)
            self.framing_changed()
            settings = template.serial
            self.include_serial.setChecked(settings is not None)
            self.serial_baud.setText(str(settings.baudrate) if settings else "")
            self.serial_bits.setCurrentText(str(settings.data_bits) if settings else "8")
            self.serial_parity.setCurrentText(settings.parity if settings else "N")
            self.serial_stop.setCurrentText(f"{settings.stop_bits:g}" if settings else "1")
            self.serial_changed()
            self.read_request.setText(template.read_request.hex(" ").upper() if template.read_request else "")
            self.hex_input.clear()
            self.clear_results()
        finally:
            self.loading = False
        self.saved_path = Path(path) if path is not None else None
        self.dirty = False
        self.update_document()
        self.status.setText("Template ready")

    def load_example(self):
        if not self.confirm_discard():
            return
        try:
            template = load_template(self.default_protocol)
            # Built-in 示例的具体帧结构已知；不修改磁盘上的原始 JSON。
            example = ProtocolTemplate(
                template.name, template.fields, FramingSpec(bytes.fromhex("AA 02"), 10, True)
            )
            self.show_template(example)
            self.hex_input.setPlainText("AA 02 E8 03 FF 9C 0B B8 4D 9C")
        except (OSError, ValueError, TypeError) as error:
            self.status.setText(f"Error: {error}")

    def load_ascii_example(self):
        # 从例子开始编辑任意支持的数字文本协议，不覆盖内置文件。
        if not self.confirm_discard():
            return
        try:
            self.show_template(load_template(self.default_protocol.parent / "example_ascii.json"))
            self.hex_input.setPlainText("MEAS:23.5,48.6,3.29")
        except (OSError, ValueError, TypeError) as error:
            self.status.setText(f"Error: {error}")

    def load_variable_example(self):
        if not self.confirm_discard():
            return
        try:
            self.show_template(load_template(self.default_protocol.parent / "example_variable.json"))
            self.hex_input.setPlainText("AA 55 04 E8 03 FF 9C 68 F6")
        except (OSError, ValueError, TypeError) as error:
            self.status.setText(f"Error: {error}")

    def new_protocol(self):
        if self.confirm_discard():
            self.show_template(ProtocolTemplate(
                "New protocol", (FieldSpec("Field 1", 0, "uint8"),)
            ))

    def import_manual(self):
        # AI 草稿只进入编辑页，不自动写磁盘、应用到实时串口或发送指令。
        dialog = ImportDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted and self.confirm_discard():
            self.load_import_draft(dialog.draft)

    def load_import_draft(self, draft):
        if draft is None or draft.template is None or draft.blocked:
            raise ValueError("No usable AI protocol draft.")
        self.show_template(draft.template)
        self.dirty = True
        self.update_document()
        if draft.sample_hex or draft.sample_text:
            self.hex_input.setPlainText(draft.sample_text if draft.template.text else draft.sample_hex)
            self.test_frame()
        self.status.setText("AI draft loaded. Review the manual and save as JSON before use.")

    def open_protocol(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open protocol JSON", str(self.default_protocol.parent), "JSON files (*.json)"
        )
        if not path or not self.confirm_discard():
            return
        try:
            self.show_template(load_template(path), path)
        except (OSError, ValueError, TypeError) as error:
            self.status.setText(f"Error: {error}")

    def read_template(self):
        # GUI 字符串转换为结构化对象，集中调用协议校验模块。
        fields = []
        for row in range(self.fields_table.rowCount()):
            def text(column):
                return self.fields_table.item(row, column).text().strip()

            def number(column):
                # 尽可能保留整数倍率，避免无必要的浮点转换。
                value = text(column)
                try:
                    return int(value)
                except ValueError:
                    return float(value)

            try:
                if self.ascii_mode:
                    field = TextFieldSpec(
                        name=text(0), column=int(text(1)),
                        data_type=self.fields_table.cellWidget(row, 2).currentText(),
                        scale=number(5), value_offset=number(6), unit=text(7),
                    )
                else:
                    field = FieldSpec(
                        name=text(0), byte_offset=int(text(1)),
                        data_type=self.fields_table.cellWidget(row, 2).currentText(),
                        endian=self.fields_table.cellWidget(row, 4).currentText(),
                        scale=number(5), value_offset=number(6), unit=text(7),
                    )
            except (TypeError, ValueError) as error:
                raise ValueError(f"Invalid numeric value in field row {row+1}") from error
            fields.append(field)
        framing = None
        if self.fixed.isChecked() and not self.ascii_mode and not self.variable_mode:
            framing = FramingSpec(
                parse_hex(self.header.text()), self.length.value(), self.crc.isChecked()
            )
        serial = None
        if self.include_serial.isChecked():
            try:
                serial = SerialSettings(int(self.serial_baud.text()), int(self.serial_bits.currentText()),
                                        self.serial_parity.currentText(), float(self.serial_stop.currentText()))
            except ValueError as error:
                raise ValueError("Enter a valid baud rate and serial settings") from error
        request = parse_hex(self.read_request.text()) if not self.ascii_mode and not self.variable_mode and self.read_request.text().strip() else None
        text_spec = TextFramingSpec(self.text_separator.currentText(), self.text_ending.currentText(),
                                    self.text_columns.value(), self.text_prefix.text()) if self.ascii_mode else None
        variable = LengthFramingSpec(
            parse_hex(self.var_header.text()), self.var_offset.value(), int(self.var_size.currentText()),
            self.var_endian.currentText(), self.var_adjust.value(), self.var_min.value(),
            self.var_max.value(), self.var_crc.isChecked(), self.var_idle.value(),
        ) if self.variable_mode else None
        template = ProtocolTemplate(self.protocol_name.text().strip(), tuple(fields), framing, serial, request, text_spec, variable)
        validate_template(template)
        return template

    def test_frame(self):
        self.clear_results()
        try:
            template = self.read_template()
            frame = (encode_manual_line(self.hex_input.toPlainText(), template.text)
                     if template.text else parse_hex(self.hex_input.toPlainText()))
            values = decode_template_frame(frame, template)
            tokens = text_tokens(frame, template.text) if template.text else None
            self.results.setRowCount(len(template.fields))
            for row, field in enumerate(template.fields):
                if tokens is not None:
                    raw = tokens[field.column]
                else:
                    end = field.byte_offset + field_width(field.data_type)
                    raw = frame[field.byte_offset:end].hex(" ").upper()
                for column, value in enumerate((
                    field.name, raw, format(values[field.name], ".12g"), field.unit,
                )):
                    self.results.setItem(row, column, QTableWidgetItem(value))
            self.status.setText(f"Valid protocol | Decoded {len(frame)} wire bytes")
        except (ValueError, TypeError, OverflowError) as error:
            self.status.setText(f"Error: {error}")

    def save_to(self, path):
        # 写入成功之后才将文档标记为已保存。
        # 已签名应用内部文件不能被编辑；示例模板保存为外部副本。
        if getattr(sys, "frozen", False) and Path(path).resolve().is_relative_to(
            (Path(sys.executable).resolve().parent.parent if sys.platform == "darwin" else Path(sys.executable).resolve().parent)
        ):
            raise ValueError("Save a copy outside the HexFlow application bundle")
        save_template(path, self.read_template())
        self.saved_path = Path(path)
        self.dirty = False
        self.update_document()
        self.status.setText(f"Saved: {path}")

    def save_dialog(self):
        try:
            self.read_template()
            initial = self.saved_path or Path.home() / "Documents" / "hexflow-protocol.json"
            if getattr(sys, "frozen", False) and Path(initial).resolve().is_relative_to(
                (Path(sys.executable).resolve().parent.parent if sys.platform == "darwin" else Path(sys.executable).resolve().parent)
            ):
                initial = Path.home() / "Documents" / Path(initial).name
            path, _ = QFileDialog.getSaveFileName(
                self, "Save protocol JSON", str(initial), "JSON files (*.json)"
            )
            if not path:
                return
            path = Path(path)
            if path.suffix.lower() != ".json":
                path = path.with_suffix(".json")
                # 原生对话框确认的是原文件名；扩展名发生变化时单独确认。
                if path.exists() and QMessageBox.question(
                    self, "Replace template?", f"Replace {path.name}?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                ) != QMessageBox.StandardButton.Yes:
                    return
            self.save_to(path)
        except (OSError, ValueError, TypeError) as error:
            self.status.setText(f"Error: {error}")

    def use_saved(self):
        if self.saved_path is not None and not self.dirty:
            self.use_requested.emit(str(self.saved_path))
