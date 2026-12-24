"""Hardware-free verification for a packaged HexFlow executable."""
import math
from time import monotonic, sleep
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from hexflow.models import fit_model


def require(condition, message):
    # 不能使用 assert：发布构建可能优化掉 assert 语句。
    if not condition:
        raise RuntimeError(message)


def write_smoke_pdf(path: Path, text: str):
    """Write a deterministic text PDF without depending on OS-installed fonts.

    The PDF core Helvetica font and an explicit text operator make this a
    portable fixture for both the source tests and the packaged Qt extractor.
    """
    escaped = text.encode("ascii").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    contents = b"BT /F1 12 Tf 72 720 Td (" + escaped + b") Tj ET\n"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length %d >>\nstream\n" % len(contents) + contents + b"endstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, content in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(b"%d 0 obj\n" % number + content + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        pdf.extend(b"%010d 00000 n \n" % offset)
    pdf.extend(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    path.write_bytes(pdf)


def verify_desktop(window, default_protocol: Path):
    """验证应用内置资源、Qt、真实打包后的 Python 库和虚拟串口。"""
    # 解析应用内部 JSON，确认资源路径与当前工作目录无关。
    window.manual.decode_button.click()
    require(window.manual.results.item(0, 1).text() == "1000",
            "Bundled manual decoder returned an unexpected result")
    from hexflow.template_library import ENTRIES
    # 确认真实厂商模板也包含在发布包中。
    entry = next(e for e in ENTRIES if e.filename == "dfrobot_sen0600.json")
    window.manual.load_library_entry(entry)
    window.manual.decode()
    require(window.manual.results.item(0, 1).text() == "48.6", "Bundled sensor template failed")
    require(window.manual.results.item(1, 1).text() == "-9.7", "Bundled signed temperature failed")
    # 真实打包的 PDF 文本解析模块必须能提取通信手册文本；不需要 AI 模型。
    from hexflow.import_dialog import read_manual
    with TemporaryDirectory(prefix="hexflow-pdf-smoke-") as directory:
        pdf_path = Path(directory) / "demo.pdf"
        write_smoke_pdf(pdf_path, "HEX B0 03 E8 C4 09")
        require("HEX B0 03 E8 C4 09" in read_manual(pdf_path), "Bundled PDF extraction failed")
        pdf_path.unlink()  # The importer must release the source immediately.
    # 发行包也要验证真正的 Qt 信号连接；用模拟推理避免依赖 Ollama 或联网。
    from PySide6.QtWidgets import QApplication
    from hexflow import import_dialog
    from hexflow.protocol_import import ImportDraft
    dialog = import_dialog.ImportDialog(window)
    original_generate = import_dialog.generate_draft
    try:
        import_dialog.generate_draft = lambda *_: ImportDraft(
            None, "Packaged worker smoke", blocked=True
        )
        dialog.demo_ascii_button.click()
        dialog.generate_button.click()
        deadline = monotonic() + 5
        while dialog.busy and monotonic() < deadline:
            QApplication.processEvents()
            sleep(0.01)
        require(not dialog.busy and dialog.generate_button.isEnabled(),
                "Bundled AI worker did not finish")
        require(dialog.draft is not None and dialog.draft.notes == "Packaged worker smoke",
                "Bundled AI worker signal did not deliver its result")
    finally:
        import_dialog.generate_draft = original_generate
        dialog.close()
    live = window.live
    try:
        live.prepare_demo()
        require(live.port.currentText() == "demo://sen0600", "Virtual sensor preparation failed")
        live.connect_serial()
        require(live.connection is not None and live.connection.in_waiting == 0,
                "Virtual sensor must wait for explicit query")
        live.send_command()
        live.poll_serial()
        require(live.accepted == 1, "Virtual sensor request-response failed")
        require(live.results.item(0, 1).text() == "48.6", "Virtual moisture reading failed")
        require(live.results.item(1, 1).text() == "-9.7", "Virtual temperature reading failed")
    finally:
        live.disconnect_serial()
    try:
        other = default_protocol.parent / "example_pressure_current.json"
        live.set_protocol(other)
        live.port.setEditText("loop://")
        live.connect_serial()
        require(live.connection is not None, "Serial loopback failed to open")
        with TemporaryDirectory(prefix="hexflow-smoke-") as directory:
            record = Path(directory) / "measurements.csv"
            live.start_recording(record)
            live.connection.write(bytes.fromhex("B0 03 E8 C4 09"))
            live.poll_serial()
            require(live.accepted == 1, "Packaged serial decoder did not accept the frame")
            require(live.results.item(0, 1).text() == "100", "Pressure decode failed")
            require(live.results.item(1, 1).text() == "2.5", "Current decode failed")
            # 测试数据图、快照、主题切换和 CSV 写入。
            window.analysis.capture_button.click()
            require(set(window.analysis.snapshot) == {"Pressure", "Current"},
                    "Analysis snapshot failed")
            window.toggle_theme()
            require(live.connection is not None and len(live.plot_panel.samples) == 1,
                    "Theme switch lost the serial history")
            # 切换语言必须保留连接、采样及实验字段。
            window.set_ui_language("zh")
            require(live.connection is not None and len(live.plot_panel.samples) == 1,
                    "Language switch lost the serial history")
            require(set(window.analysis.snapshot) == {"Pressure", "Current"},
                    "Language switch altered protocol field names")
            window.set_ui_language("en")
            live.disconnect_serial()
            require(record.is_file() and "B0 03 E8 C4 09" in record.read_text(encoding="utf-8-sig"),
                    "CSV recording failed")
    finally:
        live.disconnect_serial()

    # 验证真实打包的 ASCII 模板、不同长度的行、坏行恢复和实时数据。
    entry = next(e for e in ENTRIES if e.filename == "example_ascii.json")
    window.manual.load_library_entry(entry)
    window.manual.decode()
    require(window.manual.results.item(0, 1).text() == "23.5", "ASCII manual decoder failed")
    try:
        live.prepare_ascii_demo()
        live.connect_serial()
        require(live.connection is not None, "ASCII loopback failed")
        live.send_command()
        live.poll_serial()
        require(live.accepted == 1, "ASCII loopback failed to decode")
        live.connection.write(b"BAD\r\nMEAS:-12.5,45,1e0\r")
        live.poll_serial()
        live.connection.write(b"\n")
        live.poll_serial()
        require(live.accepted == 2 and live.buffer.rejected_frames == 1,
                "ASCII line recovery failed")
        require(live.results.item(0, 1).text() == "-12.5", "ASCII measurement failed")
    finally:
        live.disconnect_serial()

    # 打包后验证不定长二进制帧与错误长度超时恢复。
    entry = next(e for e in ENTRIES if e.filename == "example_variable.json")
    window.manual.load_library_entry(entry)
    window.manual.decode()
    require(window.manual.results.item(0, 1).text() == "1000", "Length-field manual decoder failed")
    try:
        live.prepare_variable_demo()
        live.connect_serial()
        require(live.connection is not None, "Length-field loopback failed")
        live.send_command()
        live.poll_serial()
        live.connection.write(bytes.fromhex("AA 55 07 01 04 FF A1 11 22 33 FA 0C"))
        live.poll_serial()
        require(live.accepted == 2 and live.results.item(0, 1).text() == "1025",
                "Different frame lengths failed")
        live.connection.write(bytes.fromhex("AA 55 40 AA 55 04 E8 03 FF 9C 68 F6"))
        live.poll_serial()
        require(live.accepted == 2, "Incomplete frame accepted before timeout")
        live.last_rx_time -= 2.0
        live.poll_serial()
        require(live.accepted == 3 and live.buffer.rejected_frames == 1,
                "Length-field idle recovery failed")
    finally:
        live.disconnect_serial()

    # 非线性拟合会实际调用 SciPy 编译模块，而非仅测试 import。
    x = np.linspace(0, 8, 41)
    y = 4 * np.exp(-x / 2) + 0.5
    fit = fit_model("exponential_decay", x, y)
    require(math.isclose(fit.parameter_values["tau"], 2.0, rel_tol=1e-4),
            "Packaged SciPy fit failed")



def verify_offline_ai(window):
    """在发行包中直接点击生成，必须使用真正的内置模型，不允许外部服务。"""
    from PySide6.QtWidgets import QApplication
    from hexflow.local_ai import bundled_assets
    from hexflow.import_dialog import ImportDialog
    require(bundled_assets() is not None, "Offline model assets not present")
    dialog = ImportDialog(window)
    require(dialog.offline_edition, "Offline AI interface not detected")
    try:
        dialog.demo_ascii_button.click()
        dialog.generate_button.click()
        deadline = monotonic() + 570
        while dialog.busy and monotonic() < deadline:
            QApplication.processEvents()
            sleep(0.02)
        require(not dialog.busy and dialog.draft is not None and not dialog.draft.blocked,
                "Real offline inference failed: " + dialog.status.text())
        require(dict(dialog.draft.decoded) == {"Temperature": 23.5, "Humidity": 48.6, "Voltage": 3.29},
                "Real offline inference decoded an unexpected result")
        require(len(dialog.draft.matched) == 3, "Offline reference readings not verified")
        dialog.confirm_review.setChecked(True)
        require(dialog.load_button.isEnabled(), "Offline draft cannot be loaded")
        dialog.load_button.click()
        print("HexFlow offline AI actual model self-test passed", flush=True)
    finally:
        dialog.close()
