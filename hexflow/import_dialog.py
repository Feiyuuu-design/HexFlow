"""Qt import dialog: extract local PDF text, run Ollama, review a JSON draft."""
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QSplitter

from hexflow.i18n import QLabel, QPushButton, QPlainTextEdit, QComboBox, QFileDialog, QCheckBox, tr
from hexflow.local_ai import runtime_directory, MODEL_NAME
from hexflow.protocol_import import MODELS, DEMO_MANUAL, DEMO_MANUAL_ZH, DEMO_MANUAL_MODBUS, DEMO_MANUAL_ASCII, DEMO_MANUAL_VARIABLE, generate_draft, prepare_source


MAX_FILE_BYTES = 15 * 1024 * 1024
MAX_PAGES = 80


def read_manual(path):
    """只提取文本层，不执行 PDF 内容、不上传文件、不自动 OCR。"""
    path = Path(path)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("File exceeds 15 MB. Open only the relevant protocol pages.")
    if path.suffix.lower() in (".txt", ".md"):
        return path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() != ".pdf":
        raise ValueError("Choose a text PDF or UTF-8 TXT/MD document.")
    # Parse a bounded in-memory copy rather than leaving the original file
    # open on Windows. pypdf extracts the text layer without Qt PDF/PDFium.
    with path.open("rb") as stream:
        data = stream.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("File exceeds 15 MB. Open only the relevant protocol pages.")
    try:
        reader = PdfReader(BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDF")
        pages = len(reader.pages)
    except Exception as error:
        raise ValueError("PDF could not be opened. Export an unlocked text PDF.") from error
    if not 1 <= pages <= MAX_PAGES:
        raise ValueError("PDF exceeds 80 pages or contains no readable pages.")
    parts = []
    has_text = False
    try:
        for index, page in enumerate(reader.pages, start=1):
            value = (page.extract_text() or "").strip()
            has_text |= bool(value)
            parts.append(f"[Page {index}]\n" + (value or "[No extractable text on this page]"))
    except Exception as error:
        raise ValueError("PDF could not be opened. Export an unlocked text PDF.") from error
    if not has_text:
        raise ValueError("This PDF has no text layer. OCR it first or paste the communication protocol.")
    return "\n\n".join(parts)


class ImportSignals(QObject):
    finished = Signal(object, object)


class ImportWorker(QRunnable):
    # 后台请求不会冻结界面，也不访问串口、文件或 UI。
    def __init__(self, source, model, mode="auto"):
        super().__init__()
        self.source, self.model, self.mode = source, model, mode
        self.signals = ImportSignals()

    def run(self):
        try:
            draft = generate_draft(self.source, self.model, self.mode)
            self.signals.finished.emit(draft, None)
        except Exception as error:
            self.signals.finished.emit(None, str(error))


def describe_draft(draft):
    """清楚区分结构校验、实际解码与模型提取的期望值。"""
    if draft.template is None:
        return tr("Insufficient protocol information. No template generated.") + "\n\n" + draft.notes
    template = draft.template
    lines = [tr("Draft — human review required"), template.name, draft.notes, ""]
    if template.text:
        spec = template.text
        lines += [f"{tr('Separator')}: {spec.separator}", f"{tr('Line ending')}: {spec.line_ending}",
                  f"{tr('Columns')}: {spec.columns}", f"{tr('Prefix')}: {spec.prefix!r}", ""]
    else:
        spec = template.variable or template.framing
        lines += [f"{tr('Header')}: {spec.header.hex(' ').upper()}",
                  f"CRC-16/MODBUS: {'ON' if spec.crc16 else 'OFF'}"]
        if template.variable:
            lines += [f"{tr('Length field')}: {spec.length_offset} | {spec.length_size} B | {spec.endian}",
                      f"{tr('Total bytes')}: length + ({spec.length_adjustment}), {spec.min_frame_length}–{spec.max_frame_length}"]
        else:
            lines += [f"{tr('Total bytes')}: {spec.frame_length}"]
        lines += [""]
    serial = template.serial
    lines += [tr("Serial settings") + ": " + (
        f"{serial.baudrate} | {serial.data_bits}{serial.parity}{serial.stop_bits:g}"
        if serial else tr("Not documented completely — set manually")
    )]
    lines += [tr("Read request") + ": " + (
        template.read_request.hex(" ").upper() if template.read_request else tr("No verified request prepared")
    ), tr("Nothing is sent automatically."), ""]
    for field in template.fields:
        location = (f"{tr('Column')} {field.column}" if template.text else
                    f"{tr('Byte offset')} {field.byte_offset} | {field.endian}")
        lines.append(f"{field.name} | {location} | {field.data_type} | raw × {field.scale} + {field.value_offset} | {field.unit}")
    lines += ["", tr("Manual evidence")]
    for label, evidence in draft.evidence:
        lines.append(f"{tr(label)}: {evidence}")
    if draft.sample_hex:
        lines += ["", tr("Example response (HEX)"), draft.sample_hex]
    if draft.sample_text:
        lines += ["", tr("Example response (ASCII)"), draft.sample_text]
    if draft.decoded:
        lines += ["", tr("Decoded sample (independent on-device calculation)")]
        units = {f.name: f.unit for f in template.fields}
        for name, value in draft.decoded:
            lines.append(f"{name}: {value:.12g} {units[name]}")
        if draft.reference_count or draft.matched:
            lines += [tr("Matches extracted reference readings") + f": {len(draft.matched)}/{draft.reference_count or len(draft.matched)}"]
        else:
            lines += [tr("No reference readings available for comparison.") ]
    if draft.warnings:
        lines += ["", tr("Review warnings")]
        for warning in draft.warnings:
            prefix = "Source quotation could not be located: "
            if warning.startswith(prefix):
                lines.append(tr("Manual quotation not exact — review the original: ") + tr(warning[len(prefix):]))
            else:
                lines.append(tr(warning))
    if draft.blocked:
        lines += ["", tr("Sample validation failed. Cannot load this draft.")]
    return "\n".join(lines)


class ImportDialog(QDialog):
    """导入 PDF/TXT 或直接粘贴内容，生成草稿后明确确认再加载。"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("AI protocol import"))
        self.resize(970, 650)
        self.draft = None
        self.worker = None
        self.busy = False
        self.offline_edition = runtime_directory().exists()
        layout = QVBoxLayout(self)
        intro = QLabel("Open a text PDF or paste a protocol excerpt. AI runs locally; no cloud fallback. Review the generated rules before use.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        setup = QHBoxLayout()
        self.open_button = QPushButton("Open manual…")
        self.demo_button = QPushButton("Load demo manual")
        self.demo_zh_button = QPushButton("Chinese demo")
        self.demo_modbus_button = QPushButton("Modbus demo")
        self.model = QComboBox()
        self.model.addItems([MODEL_NAME] if self.offline_edition else list(MODELS))
        self.setup_button = QPushButton("Ollama setup…")
        setup.addWidget(self.open_button)
        setup.addWidget(self.demo_button)
        setup.addWidget(self.demo_zh_button)
        setup.addWidget(self.demo_modbus_button)
        setup.addStretch()
        setup.addWidget(QLabel("Local model"))
        setup.addWidget(self.model)
        setup.addWidget(self.setup_button)
        self.setup_button.setVisible(not self.offline_edition)
        layout.addLayout(setup)
        # 用户可以纠正自动分类；两个演示不需要连接硬件。
        modes = QHBoxLayout()
        self.mode = QComboBox()
        for label, key in (("Auto detect", "auto"), ("Fixed binary", "fixed"),
                           ("ASCII numeric lines", "ascii"), ("Length-field binary", "variable")):
            self.mode.add_localized(label, key)
        self.demo_ascii_button = QPushButton("ASCII manual demo")
        self.demo_variable_button = QPushButton("Length-field manual demo")
        modes.addWidget(QLabel("Protocol mode"))
        modes.addWidget(self.mode)
        modes.addWidget(self.demo_ascii_button)
        modes.addWidget(self.demo_variable_button)
        modes.addStretch()
        layout.addLayout(modes)
        help_label = QLabel(
            "Offline AI edition: Qwen 2.5 7B (4.7 GB) is included. No Ollama, account or additional download required. Model loads on demand; CPU fallback may take several minutes."
            if self.offline_edition else
            "Lightweight edition: install Ollama and download qwen2.5:7b before using AI. All non-AI features work without it.")

        help_label.setWordWrap(True)
        help_label.setProperty("role", "muted")
        layout.addWidget(help_label)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.source = QPlainTextEdit()
        self.source.setPlaceholderText("Paste the exact response layout, register map and example data here (up to 10,000 characters).")
        self.review = QPlainTextEdit()
        self.review.setReadOnly(True)
        self.review.setPlaceholderText("The generated protocol and sample checks will appear here.")
        splitter.addWidget(self.source)
        splitter.addWidget(self.review)
        splitter.setSizes([450, 450])
        layout.addWidget(splitter, 1)
        self.status = QLabel("Ready")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.confirm_review = QCheckBox("I will verify the draft against the manufacturer manual before connecting a device.")
        self.confirm_review.setEnabled(False)
        layout.addWidget(self.confirm_review)
        actions = QHBoxLayout()
        self.generate_button = QPushButton("Generate JSON draft")
        self.generate_button.setProperty("role", "primary")
        self.load_button = QPushButton("Load draft into editor")
        self.load_button.setEnabled(False)
        self.cancel_button = QPushButton("Cancel")
        for control in (self.generate_button, self.load_button):
            actions.addWidget(control)
        actions.addStretch()
        actions.addWidget(self.cancel_button)
        layout.addLayout(actions)
        self.open_button.clicked.connect(self.open_manual)
        self.demo_button.clicked.connect(lambda: self.load_demo(DEMO_MANUAL, "fixed"))
        self.demo_zh_button.clicked.connect(lambda: self.load_demo(DEMO_MANUAL_ZH, "fixed"))
        self.demo_modbus_button.clicked.connect(lambda: self.load_demo(DEMO_MANUAL_MODBUS, "fixed"))
        self.demo_ascii_button.clicked.connect(lambda: self.load_demo(DEMO_MANUAL_ASCII, "ascii"))
        self.demo_variable_button.clicked.connect(lambda: self.load_demo(DEMO_MANUAL_VARIABLE, "variable"))
        self.mode.currentIndexChanged.connect(self.invalidate)
        self.setup_button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://ollama.com/download")))
        self.generate_button.clicked.connect(self.generate)
        self.load_button.clicked.connect(self.accept)
        self.cancel_button.clicked.connect(self.reject)
        self.source.textChanged.connect(self.invalidate)
        self.model.currentTextChanged.connect(self.invalidate)
        self.confirm_review.toggled.connect(self.update_load)

    def load_demo(self, manual, mode):
        self.mode.setCurrentIndex(self.mode.findData(mode))
        self.source.setPlainText(manual)

    def invalidate(self, *args):
        # 修改文档或模型后，旧草稿不再代表当前输入。
        self.draft = None
        self.review.clear()
        self.confirm_review.setChecked(False)
        self.confirm_review.setEnabled(False)
        self.update_load()

    def update_load(self, *args):
        self.load_button.setEnabled(
            not self.busy and self.draft is not None and self.draft.template is not None
            and not self.draft.blocked and self.confirm_review.isChecked()
        )

    def open_manual(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Open manual…"), "", "Protocol documents (*.pdf *.txt *.md)")
        if not path:
            return
        try:
            self.source.setPlainText(read_manual(path))
            self.status.setText("Review the extracted text and keep the relevant section before generating.")
        except (OSError, ValueError, UnicodeError) as error:
            self.status.setText(f"Error: {error}")

    def generate(self):
        if self.busy:
            return
        try:
            source = prepare_source(self.source.toPlainText())
        except ValueError as error:
            self.status.setText(f"Error: {error}")
            return
        self.invalidate()
        self.busy = True
        for control in (self.source, self.open_button, self.demo_button, self.demo_zh_button, self.demo_modbus_button, self.demo_ascii_button, self.demo_variable_button, self.mode, self.model, self.generate_button, self.cancel_button):
            control.setEnabled(False)
        self.status.setText("Starting bundled AI and generating locally… CPU fallback may take several minutes."
                            if self.offline_edition else
                            "Generating with local examples and Ollama… This may take a few minutes.")
        try:
            self.worker = ImportWorker(source, self.model.currentText(), self.mode.currentData())
            # QDialog.finished(int) 是 Qt 内置的关闭信号，不可用同名方法覆盖。
            # 显式排队连接，确保所有 QWidget 更新都在 GUI 主线程。
            self.worker.signals.finished.connect(
                self._on_generation_finished, Qt.ConnectionType.QueuedConnection
            )
            QThreadPool.globalInstance().start(self.worker)
        except Exception as error:
            # 即使启动任务失败，也恢复按钮，允许用户重试或关闭对话框。
            self._on_generation_finished(None, str(error))

    @Slot(object, object)
    def _on_generation_finished(self, draft, error):
        self.busy = False
        self.worker = None
        for control in (self.source, self.open_button, self.demo_button, self.demo_zh_button, self.demo_modbus_button, self.demo_ascii_button, self.demo_variable_button, self.mode, self.model, self.generate_button, self.cancel_button):
            control.setEnabled(True)
        if error is not None:
            self.status.setText(f"Error: {error}")
            return
        self.draft = draft
        self.review.setPlainText(describe_draft(draft))
        usable = draft.template is not None and not draft.blocked
        self.confirm_review.setEnabled(usable)
        self.status.setText("Review the draft before loading." if usable else "No usable draft. Check the source and review warnings.")
        self.update_load()

    def reject(self):
        # 请求未结束时保留对话框；不让后台信号投递到已销毁对象。
        if not self.busy:
            super().reject()

    def accept(self):
        if self.load_button.isEnabled():
            super().accept()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
        else:
            super().closeEvent(event)
