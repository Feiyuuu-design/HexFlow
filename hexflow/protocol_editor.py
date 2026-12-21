"""No-code protocol editor, JSON management and sample frame validation."""
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLabel, QLineEdit, QComboBox, QSpinBox, QCheckBox, QPushButton,
    QPlainTextEdit, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QFileDialog, QMessageBox,
)

from hexflow.parser import FieldSpec, TYPE_FORMATS, parse_hex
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

        layout = QVBoxLayout(self)
        actions = QHBoxLayout()
        self.new_button = QPushButton("New")
        self.open_button = QPushButton("Open JSON…")
        self.example_button = QPushButton("Load example")
        self.save_button = QPushButton("Save as JSON…")
        self.use_button = QPushButton("Use saved template")
        for button in (self.new_button, self.open_button, self.example_button):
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
        framing = QHBoxLayout()
        framing.addWidget(self.fixed)
        framing.addWidget(QLabel("Header"))
        framing.addWidget(self.header, 1)
        framing.addWidget(QLabel("Total bytes"))
        framing.addWidget(self.length)
        framing.addWidget(self.crc)
        config.addRow("Framing", framing)
        layout.addLayout(config)

        layout.addWidget(QLabel(
            "Field offsets start at byte 0, including the header. Byte width follows the data type."
        ))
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
        self.fields_table.verticalHeader().setDefaultSectionSize(29)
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
        test_layout.addWidget(self.hex_input)
        self.test_button = QPushButton("Validate and decode")
        test_layout.addWidget(self.test_button)
        self.results = QTableWidget(0, 4)
        self.results.setHorizontalHeaderLabels(["Field", "Field bytes", "Value", "Unit"])
        self.results.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.results.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results.verticalHeader().setVisible(False)
        test_layout.addWidget(self.results)
        layout.addWidget(tester, 2)
        self.status = QLabel("Ready")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.new_button.clicked.connect(self.new_protocol)
        self.open_button.clicked.connect(self.open_protocol)
        self.example_button.clicked.connect(self.load_example)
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
        self._item(row, 1, field.byte_offset)
        data_type = QComboBox()
        data_type.addItems(list(TYPE_FORMATS))
        data_type.setCurrentText(field.data_type)
        self.fields_table.setCellWidget(row, 2, data_type)
        self._item(row, 3, field_width(field.data_type), editable=False)
        endian = QComboBox()
        endian.addItems(["big", "little"])
        endian.setCurrentText(field.endian)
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
            self._item(row, 3, field_width(data_type), editable=False)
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
                width = int(self.fields_table.item(i, 3).text())
                offset = max(offset, start + width)
            except ValueError:
                continue
        self._append_field(FieldSpec(f"Field {index}", offset, "uint8"))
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
                required = max(field.byte_offset + field_width(field.data_type)
                               for field in template.fields)
                self.length.setValue(min(4096, max(1, required)))
                self.crc.setChecked(False)
            self.framing_changed()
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

    def new_protocol(self):
        if self.confirm_discard():
            self.show_template(ProtocolTemplate(
                "New protocol", (FieldSpec("Field 1", 0, "uint8"),)
            ))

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
        if self.fixed.isChecked():
            framing = FramingSpec(
                parse_hex(self.header.text()), self.length.value(), self.crc.isChecked()
            )
        template = ProtocolTemplate(self.protocol_name.text().strip(), tuple(fields), framing)
        validate_template(template)
        return template

    def test_frame(self):
        self.clear_results()
        try:
            template = self.read_template()
            frame = parse_hex(self.hex_input.toPlainText())
            values = decode_template_frame(frame, template)
            self.results.setRowCount(len(template.fields))
            for row, field in enumerate(template.fields):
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
        save_template(path, self.read_template())
        self.saved_path = Path(path)
        self.dirty = False
        self.update_document()
        self.status.setText(f"Saved: {path}")

    def save_dialog(self):
        try:
            self.read_template()
            initial = self.saved_path or Path.home() / "Documents" / "hexflow-protocol.json"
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
