"""内置协议索引：示例数据、厂商来源及明确的适用范围。"""
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout
from hexflow.i18n import QLabel, QPushButton, QComboBox, QLineEdit, tr


@dataclass(frozen=True)
class LibraryEntry:
    # 目录只引用随应用发布的文件，不自动下载或执行第三方内容。
    filename: str
    title: str
    description: str
    sample: str
    live: bool = True
    source: str = ""
    request: str = ""
    baud: str = ""
    ascii: bool = False

    def path(self, directory):
        return Path(directory) / self.filename


ENTRIES = (
    LibraryEntry(
        "example_variable.json", "Demo — length-field binary",
        "Synthetic binary records with a one-byte length field, optional extra payload and CRC. Works with loop://.",
        "AA 55 04 E8 03 FF 9C 68 F6", baud="115200",
    ),
    LibraryEntry(
        "example_ascii.json", "Demo — ASCII laboratory readings",
        "Synthetic comma-separated text records. Uses CRLF, works with loop://.",
        "MEAS:23.5,48.6,3.29", baud="9600", ascii=True,
    ),
    LibraryEntry(
        "example_sensor.json", "Demo — distance, temperature and voltage",
        "Synthetic example without framing; use it for manual decoding.",
        "AA 02 E8 03 FF 9C 0B B8", live=False,
    ),
    LibraryEntry(
        "example_pressure_current.json", "Demo — pressure and current",
        "Synthetic fixed-length example. Works with loop://; no physical sensor required.",
        "B0 03 E8 C4 09",
    ),
    LibraryEntry(
        "dfrobot_sen0600.json", "DFRobot SEN0600 — soil moisture and temperature",
        "Manufacturer-documented Modbus RTU response: address 1, function 03, registers 0–1. Live selection sets 9600 8N1. Send the read request manually; no automatic transmission. Physical hardware not yet tested.",
        "01 03 04 01 E6 FF 9F 1B A0",
        source="https://wiki.dfrobot.com/sen0600/docs/19789",
        request="01 03 00 00 00 02 C4 0B", baud="9600",
    ),
)


def choose_library_entry(parent, *, live=False):
    """选中协议后显式确认；查看示例和手册不会触发串口通信。"""
    entries = tuple(entry for entry in ENTRIES if not live or entry.live)
    dialog = QDialog(parent)
    dialog.setWindowTitle(tr("Template library"))
    dialog.setMinimumWidth(540)
    layout = QVBoxLayout(dialog)
    choice = QComboBox()
    for entry in entries:
        choice.add_localized(entry.title, entry.filename)
    layout.addWidget(choice)
    description = QLabel()
    description.setTextFormat(Qt.TextFormat.PlainText)
    description.setWordWrap(True)
    layout.addWidget(description)
    sample_label = QLabel("Example response (HEX)")
    layout.addWidget(sample_label)
    sample = QLineEdit()
    sample.setReadOnly(True)
    layout.addWidget(sample)
    request_label = QLabel("Read request (HEX) — send manually")
    request = QLineEdit()
    request.setReadOnly(True)
    layout.addWidget(request_label)
    layout.addWidget(request)
    source = QPushButton("Open manufacturer documentation")
    layout.addWidget(source)
    buttons = QHBoxLayout()
    buttons.addStretch()
    cancel = QPushButton("Cancel")
    use = QPushButton("Use template" if live else "Load template and sample")
    use.setProperty("role", "primary")
    buttons.addWidget(cancel)
    buttons.addWidget(use)
    layout.addLayout(buttons)

    def refresh():
        entry = entries[choice.currentIndex()]
        description.setText(entry.description)
        sample_label.setText("Example response (ASCII)" if entry.ascii else "Example response (HEX)")
        sample.setText(entry.sample)
        request.setText(entry.request)
        request_label.setVisible(bool(entry.request))
        request.setVisible(bool(entry.request))
        source.setVisible(bool(entry.source))

    def open_source():
        url = entries[choice.currentIndex()].source
        if url:
            QDesktopServices.openUrl(QUrl(url))

    choice.currentIndexChanged.connect(refresh)
    source.clicked.connect(open_source)
    cancel.clicked.connect(dialog.reject)
    use.clicked.connect(dialog.accept)
    refresh()
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return entries[choice.currentIndex()]
    return None
