"""HexFlow desktop frame decoder (manual HEX input)."""

# 导入创建桌面窗口需要的 Qt 组件
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QTimer, QSettings, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QFileDialog, QCheckBox, QTableWidget,
    QTableWidgetItem, QAbstractItemView, QHeaderView, QStackedWidget, QButtonGroup, QScrollArea,
)
from hexflow.i18n import set_language, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QFileDialog, QCheckBox, QTableWidget, tr

# 复用项目已有的解析、协议加载和 CRC 模块
from hexflow.parser import parse_hex, decode_frame
from hexflow.protocol import load_template, decode_template_frame
from hexflow.text_protocol import encode_manual_line
from hexflow.checksum import verify_crc16
from hexflow.live_panel import LivePanel
from hexflow.analysis_panel import AnalysisPanel
from hexflow.protocol_editor import ProtocolEditor
from hexflow.template_library import choose_library_entry
from hexflow.theme import apply_theme, configure_table, mono_font
from hexflow.brand import STUDIO, StartupSplash, brand_icon
from hexflow.updater import VERSION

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
        self.library_button = QPushButton("Template library…")
        protocol_row.addWidget(self.protocol_path, 1)
        protocol_row.addWidget(self.library_button)
        protocol_row.addWidget(self.protocol_button)
        layout.addLayout(protocol_row)
        hint = QLabel("Choose a built-in template, import JSON, or build one in Protocols from the device manual.")
        hint.setWordWrap(True)
        hint.setProperty("role", "muted")
        layout.addWidget(hint)

        # 用户在这里输入一帧 HEX 数据
        self.frame_label = QLabel("HEX frame")
        layout.addWidget(self.frame_label)
        self.hex_input = QPlainTextEdit("AA 02 E8 03 FF 9C 0B B8")
        self.hex_input.setPlaceholderText("Enter hexadecimal bytes")
        self.hex_input.setMaximumHeight(100)
        self.hex_input.setFont(mono_font())
        layout.addWidget(self.hex_input)

        # 配置 CRC 校验并触发解析
        action_row = QHBoxLayout()
        self.crc_checkbox = QCheckBox("Verify CRC-16/MODBUS")
        self.decode_button = QPushButton("Decode")
        self.decode_button.setProperty("role", "primary")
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
        configure_table(self.results)
        layout.addWidget(self.results, 1)

        # 状态文字显示成功或错误，不必打开额外弹窗
        self.status = QLabel("Ready")
        self.status.setProperty("role", "status")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        # 将按钮的 clicked 信号连接到对应的处理函数
        self.protocol_button.clicked.connect(self.choose_protocol)
        self.library_button.clicked.connect(self.show_library)
        self.decode_button.clicked.connect(self.decode)

    def show_library(self):
        # 只有用户确认模板和示例后才替换当前输入。
        entry = choose_library_entry(self)
        if entry is not None:
            try:
                self.load_library_entry(entry)
            except (OSError, ValueError, TypeError) as error:
                self.status.setText(f"Error: {error}")

    def load_library_entry(self, entry):
        self.set_protocol(entry.path(DEFAULT_PROTOCOL.parent))
        self.hex_input.setPlainText(entry.sample)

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
        self.frame_label.setText("ASCII record (without ending)" if template.text else "HEX frame")
        self.hex_input.setPlaceholderText("Enter one ASCII record" if template.text else "Enter hexadecimal bytes")
        self.crc_checkbox.setVisible(template.text is None)
        self.crc_checkbox.setEnabled(template.framing is None and template.text is None and template.variable is None)
        framing = template.framing or template.variable
        self.crc_checkbox.setChecked(framing.crc16 if framing else False)
        self.status.setText("Protocol selected. Ready to decode.")

    def decode(self):
        # 每次解析前清空旧值，失败时也不会残留上次的数据
        self.results.setRowCount(0)
        try:
            # 从 GUI 读取用户输入，转换成真正的字节
            template = load_template(self.protocol_path.text())
            frame = (encode_manual_line(self.hex_input.toPlainText(), template.text)
                     if template.text else parse_hex(self.hex_input.toPlainText()))
            if not frame:
                raise ValueError("Enter at least one byte")

            fields = template.fields
            if template.text is not None:
                values = decode_template_frame(frame, template)
            elif template.framing is not None or template.variable is not None:
                # 完整模板自动校验帧头、总长度及 CRC。
                self.crc_checkbox.setChecked((template.framing or template.variable).crc16)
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


class HexFlowWindow(QWidget):
    """主窗口：导航、主题与各功能页面。解析引擎和数据仍相互独立。"""

    PAGES = ("Manual decoder", "Live serial", "Plots", "Analysis", "Protocols")

    def __init__(self):
        super().__init__()
        self.setObjectName("HexFlow")
        self.setWindowTitle("HexFlow — Serial Protocol Analyzer")
        self.setWindowIcon(brand_icon())
        self.resize(1240, 850)
        self.setMinimumSize(940, 650)
        self.theme_name = "dark"
        self.language = "en"

        # 左侧导航始终可见，右侧只显示当前工作区，切换页面不会重建数据。
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(186)
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(12, 18, 12, 14)
        nav.setSpacing(8)
        branding = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(self.windowIcon().pixmap(34, 34))
        title = QLabel("HexFlow")
        title.setObjectName("brand")
        branding.addWidget(mark)
        branding.addWidget(title)
        branding.addStretch()
        nav.addLayout(branding)
        studio = QLabel(STUDIO)
        studio.setObjectName("studio")
        nav.addWidget(studio)
        nav.addSpacing(14)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons = []
        for index, name in enumerate(self.PAGES):
            button = QPushButton(name)
            button.setProperty("role", "nav")
            button.setCheckable(True)
            self.nav_group.addButton(button, index)
            self.nav_buttons.append(button)
            nav.addWidget(button)
        nav.addStretch()

        # 主题按钮仅改变视觉样式，不重置连接、模板和拟合状态。
        self.theme_button = QPushButton("Light theme")
        self.theme_button.setToolTip("Switch the desktop and plot colours")
        self.theme_button.clicked.connect(self.toggle_theme)
        nav.addWidget(self.theme_button)
        # 语言按钮放在主题下方，不影响正在运行的串口会话。
        self.language_button = QPushButton("中文 / English")
        self.language_button.clicked.connect(self.toggle_language)
        nav.addWidget(self.language_button)
        self.support_button = QPushButton("About / Support")
        self.support_button.clicked.connect(self.show_support)
        nav.addWidget(self.support_button)
        self.update_button = QPushButton("Software updates")
        self.update_button.clicked.connect(self.show_updates)
        nav.addWidget(self.update_button)
        author = QLabel("Made by Feiyuuu")
        author.setProperty("role", "muted")
        nav.addWidget(author)
        layout.addWidget(sidebar)

        workspace = QWidget()
        workspace.setObjectName("workspace")
        content = QVBoxLayout(workspace)
        content.setContentsMargins(18, 12, 18, 12)
        content.setSpacing(8)
        self.page_title = QLabel()
        self.page_title.setObjectName("pageTitle")
        content.addWidget(self.page_title)
        self.stack = QStackedWidget()
        content.addWidget(self.stack, 1)
        layout.addWidget(workspace, 1)

        self.manual = FrameDecoder()
        self.live = LivePanel(DEFAULT_PROTOCOL)
        self.editor = ProtocolEditor(DEFAULT_PROTOCOL)
        self.analysis = AnalysisPanel(self.live.plot_panel)

        # 在较小的屏幕或系统字体放大时允许滚动，不裁剪底部操作。
        for page in (self.manual, self.live, self.live.plot_panel, self.analysis, self.editor):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            page.setProperty("role", "page")
            scroll.viewport().setObjectName("pageViewport")
            scroll.setWidget(page)
            self.stack.addWidget(scroll)
        self.nav_group.idClicked.connect(self.setCurrentIndex)
        self.stack.currentChanged.connect(self.update_navigation)
        self.editor.use_requested.connect(self.apply_saved_protocol)
        self.update_navigation(0)
        self.set_theme("dark")
        self.set_ui_language("en")

    def setCurrentIndex(self, index):
        self.stack.setCurrentIndex(index)

    def currentIndex(self):
        return self.stack.currentIndex()

    def update_navigation(self, index):
        if 0 <= index < len(self.PAGES):
            self.nav_buttons[index].setChecked(True)
            self.page_title.setText(self.PAGES[index])

    def toggle_theme(self):
        self.set_theme("light" if self.theme_name == "dark" else "dark")

    def set_theme(self, name):
        self.theme_name = name
        theme = apply_theme(self, name)
        self.live.plot_panel.set_theme(theme)
        self.analysis.set_theme(theme)
        self.theme_button.setText("Light theme" if name == "dark" else "Dark theme")

    def toggle_language(self):
        self.set_ui_language("zh" if self.language == "en" else "en")

    def set_ui_language(self, language):
        self.language = language
        set_language(self, language)
        self.setWindowTitle(tr("HexFlow — Serial Protocol Analyzer"))
        self.language_button.setText("English / 英文" if language == "zh" else "中文 / Chinese")
        self.update_navigation(self.currentIndex())

    def show_updates(self):
        from hexflow.update_dialog import UpdateDialog
        UpdateDialog(self).exec()

    def show_support(self):
        from PySide6.QtWidgets import QDialog
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("About / Support"))
        dialog.setWindowIcon(brand_icon())
        dialog.setMinimumWidth(350)
        layout = QVBoxLayout(dialog)
        icon = QLabel()
        icon.setPixmap(brand_icon().pixmap(86, 86))
        layout.addWidget(icon)
        title = QLabel("Buy Feiyuuu a milk tea")
        title.setProperty("role", "section")
        layout.addWidget(title)
        note = QLabel("If HexFlow helps your experiments, you can support its independent development. Support is optional. The tool remains free to use.")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addWidget(QLabel("Support link coming soon."))
        visit = QPushButton("Visit Feiyuuu Studio")
        visit.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://feiyuuu-studio.pages.dev/#support")))
        layout.addWidget(visit)
        attribution = QLabel(tr("Includes Qt and PySide6 under LGPLv3. Third-party rights and source information are included with the release."))
        attribution.setWordWrap(True)
        layout.addWidget(attribution)
        notices = Path(__file__).resolve().parents[1] / "third-party"
        if notices.is_dir():
            licenses = QPushButton(tr("Third-party licenses"))
            licenses.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(notices))))
            layout.addWidget(licenses)
        close = QPushButton("Close")
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()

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
    # --no-splash 可用于自动化测试或不希望播放动画的用户。
    if "--upgrade-target" in sys.argv:
        from hexflow.update_dialog import run_after_restart
        try:
            target=sys.argv[sys.argv.index("--upgrade-target")+1]
            pid=int(sys.argv[sys.argv.index("--wait-pid")+1])
            language=sys.argv[sys.argv.index("--ui-language")+1]
        except (IndexError,ValueError):
            return 2
        app=QApplication([sys.argv[0]])
        app.setOrganizationName(STUDIO)
        app.setApplicationName("HexFlow")
        app.setApplicationVersion(VERSION)
        return run_after_restart(target,pid,language)
    no_splash = "--no-splash" in sys.argv
    ai_smoke = "--self-test-offline-ai" in sys.argv
    smoke = "--self-test" in sys.argv or ai_smoke
    app = QApplication([arg for arg in sys.argv if arg not in ("--no-splash", "--self-test", "--self-test-offline-ai")])
    app.setStyle("Fusion")
    app.setApplicationName("HexFlow")
    app.setApplicationVersion(VERSION)
    app.setOrganizationName(STUDIO)
    app.setWindowIcon(brand_icon())
    window = HexFlowWindow()
    if not smoke:
        settings = QSettings()
        saved = settings.value("language", "en", type=str)
        window.set_ui_language(saved if saved in ("en", "zh") else "en")
        app.aboutToQuit.connect(lambda: settings.setValue("language", window.language))
    app.aboutToQuit.connect(window.live.disconnect_serial)
    def run_smoke():
        # 打包后可在无硬件的环境中验证实际执行文件；失败用非零退出码报告。
        from hexflow.desktop_smoke import verify_desktop
        try:
            verify_desktop(window, DEFAULT_PROTOCOL)
            if ai_smoke:
                from hexflow.desktop_smoke import verify_offline_ai
                verify_offline_ai(window)
        except Exception:
            traceback.print_exc()
            app.exit(1)
        else:
            print("HexFlow packaged desktop self-test passed")
            app.exit(0)

    def show_main():
        window.show()
        if not smoke:
            print("HexFlow GUI opened. Close the window or press Cmd+Q (macOS) to return to the terminal.", flush=True)
        if smoke:
            QTimer.singleShot(0, run_smoke)

    if no_splash:
        show_main()
    else:
        splash = StartupSplash()
        splash.completed.connect(show_main)
        splash.start()

    # 进入事件循环，直到用户关闭窗口
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
