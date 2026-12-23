"""HexFlow visual system. UI colours never affect decoded measurements."""
from dataclasses import dataclass

from PySide6.QtGui import QColor, QFontDatabase, QPalette
from PySide6.QtWidgets import QAbstractItemView, QApplication, QTableWidget


@dataclass(frozen=True)
class Theme:
    # 将通用控件和图表的颜色集中管理，方便整体换肤。
    background: str
    surface: str
    inset: str
    border: str
    text: str
    muted: str
    disabled: str
    accent: str
    accent_text: str
    selected: str
    hover: str
    grid: str
    data: str
    fit: str
    error: str
    feature: str


THEMES = {
    "dark": Theme("#101722", "#192433", "#111C2A", "#304156", "#E7EEF6",
                  "#A8BACD", "#73849A", "#52D5C6", "#0C2527", "#24444C",
                  "#26394B", "#41546B", "#66B5FF", "#52D5C6", "#FF858D", "#F2C46E"),
    "light": Theme("#EDF2F6", "#FFFFFF", "#F6F9FC", "#CBD6E1", "#172C40",
                   "#52667A", "#75889A", "#137C78", "#FFFFFF", "#D5EEEB",
                   "#E4ECF3", "#BDC9D6", "#1765A5", "#097A72", "#C33848", "#946200"),
}


def mono_font():
    # 使用系统等宽字体，避免数据列与十六进制日志难以对齐。
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    font.setPointSize(11)
    return font


def configure_table(table: QTableWidget):
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.verticalHeader().setDefaultSectionSize(33)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)


def stylesheet(t):
    # QSS 只处理外观；保留 Qt 原生键盘操作及控件行为。
    return f"""
    QWidget {{ color: {t.text}; font-size: 13px; }}
    QWidget#HexFlow, QWidget#workspace, QWidget#pageViewport, QWidget[role="page"], QWidget[role="column"] {{ background: {t.background}; }}
    QWidget#sidebar {{ background: {t.surface}; border-right: 1px solid {t.border}; }}
    QLabel#brand {{ font-size: 21px; font-weight: 700; }}
    QLabel#studio {{ font-size: 11px; color: {t.muted}; }}
    QLabel#pageTitle {{ font-size: 23px; font-weight: 700; }}
    QLabel[role="muted"] {{ color: {t.muted}; }}
    QLabel[role="section"] {{ font-weight: 600; font-size: 14px; }}
    QLabel[role="status"] {{ background: {t.inset}; color: {t.muted};
        border: 1px solid {t.border}; border-radius: 7px; padding: 7px 10px; }}
    QLabel[role="connected"] {{ color: {t.fit}; font-weight: 600; }}
    QLabel:disabled {{ color: {t.disabled}; }}
    QGroupBox {{ background: {t.surface}; border: 1px solid {t.border};
        border-radius: 9px; margin-top: 13px; padding: 10px 9px 9px; font-weight: 600; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 9px;
        padding: 0 4px; color: {t.text}; }}
    QGroupBox::title:disabled {{ color: {t.disabled}; }}
    QPushButton {{ background: {t.surface}; border: 1px solid {t.border}; border-radius: 7px;
        padding: 6px 10px; min-height: 20px; font-weight: 500; }}
    QPushButton:hover {{ background: {t.hover}; }}
    QPushButton:pressed {{ background: {t.selected}; }}
    QPushButton:focus, QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border: 1px solid {t.accent}; }}
    QPushButton[role="primary"] {{ background: {t.accent}; color: {t.accent_text};
        border: 1px solid {t.accent}; font-weight: 700; }}
    QPushButton[role="primary"]:hover {{ border: 1px solid {t.text}; }}
    QPushButton:disabled, QPushButton[role="primary"]:disabled {{ background: {t.inset};
        color: {t.disabled}; border: 1px solid {t.border}; }}
    QPushButton[role="nav"] {{ background: transparent; border: 1px solid transparent;
        text-align: left; padding: 9px 12px; color: {t.muted}; }}
    QPushButton[role="nav"]:hover {{ background: {t.hover}; color: {t.text}; }}
    QPushButton[role="nav"]:checked {{ background: {t.selected}; color: {t.text};
        border: 1px solid {t.border}; font-weight: 700; }}
    QPushButton[role="nav"]:focus {{ border: 1px solid {t.accent}; }}
    QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {{
        background: {t.inset}; color: {t.text}; border: 1px solid {t.border};
        border-radius: 6px; padding: 4px 7px; selection-background-color: {t.selected};
        selection-color: {t.text}; }}
    QLineEdit, QComboBox, QSpinBox {{ min-height: 22px; }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QPlainTextEdit:disabled {{
        color: {t.disabled}; }}
    QComboBox QAbstractItemView {{ background: {t.surface}; color: {t.text};
        selection-background-color: {t.selected}; selection-color: {t.text};
        border: 1px solid {t.border}; }}
    QTableWidget {{ background: {t.surface}; alternate-background-color: {t.inset};
        border: 1px solid {t.border}; border-radius: 7px;
        selection-background-color: {t.selected}; selection-color: {t.text}; }}
    QHeaderView::section {{ background: {t.inset}; color: {t.muted};
        font-weight: 600; padding: 8px; border: none; border-bottom: 1px solid {t.border}; }}
    QHeaderView {{ background: {t.inset}; }}
    QScrollArea {{ background: {t.background}; border: none; }}
    QTableCornerButton::section {{ background: {t.inset}; border: none; }}
    QTableWidget QComboBox {{ padding: 1px 4px; min-height: 19px; }}
    QSplitter::handle {{ background: {t.border}; }}
    QSplitter::handle:hover {{ background: {t.accent}; }}
    QToolTip {{ background: {t.surface}; color: {t.text}; border: 1px solid {t.border}; }}
    """


def apply_theme(window, name):
    """同步 Qt palette 与样式表，避免由系统深浅模式造成文字不可见。"""
    theme = THEMES[name]
    palette = QPalette()
    for role, colour in {
        QPalette.ColorRole.Window: theme.background,
        QPalette.ColorRole.WindowText: theme.text,
        QPalette.ColorRole.Base: theme.inset,
        QPalette.ColorRole.AlternateBase: theme.surface,
        QPalette.ColorRole.Text: theme.text,
        QPalette.ColorRole.Button: theme.surface,
        QPalette.ColorRole.ButtonText: theme.text,
        QPalette.ColorRole.Highlight: theme.selected,
        QPalette.ColorRole.HighlightedText: theme.text,
        QPalette.ColorRole.PlaceholderText: theme.muted,
        QPalette.ColorRole.ToolTipBase: theme.surface,
        QPalette.ColorRole.ToolTipText: theme.text,
    }.items():
        palette.setColor(role, QColor(colour))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(theme.disabled))
    # 调整应用 palette，让滚动区 viewport 和原生弹窗也继承同一配色。
    QApplication.instance().setPalette(palette)
    window.setPalette(palette)
    window.setStyleSheet(stylesheet(theme))
    return theme


def style_graph(graph, theme):
    # PyQtGraph 使用独立的坐标轴画笔，不能仅依赖 Qt 的样式表。
    graph.setBackground(theme.inset)
    for side in ("left", "bottom"):
        axis = graph.getAxis(side)
        axis.setPen(theme.grid)
        axis.setTextPen(theme.muted)
