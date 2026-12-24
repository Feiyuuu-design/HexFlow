"""验证品牌资源、启动动画和跳过功能，不需要硬件。"""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")
from PySide6.QtCore import Qt, QRectF
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget
from hexflow.brand import StartupSplash, brand_icon, brand_pixmap, draw_fish


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def test_product_icons_share_dimensions_but_are_distinct(app):
    # 两款产品共享鱼形，徽章不同，且图标保持透明圆角。
    hexflow = brand_pixmap(256, "HexFlow").toImage()
    labflow = brand_pixmap(256, "LabFlow").toImage()
    assert hexflow.width() == labflow.width() == 256
    assert hexflow.pixelColor(0, 0).alpha() == 0
    assert hexflow != labflow
    assert not brand_icon().isNull()


def test_startup_auto_finishes(app):
    # 动画结束只触发一次完成信号，并打开主窗口。
    window = QWidget()
    splash = StartupSplash(duration_ms=30)
    spy = QSignalSpy(splash.completed)
    splash.completed.connect(window.show)
    try:
        splash.start()
        assert spy.wait(1000)
        assert window.isVisible()
        assert not splash.timer.isActive()
        assert not splash.isVisible()
        splash.finish()
        assert spy.count() == 1
    finally:
        splash.hide()
        window.close()


@pytest.mark.parametrize("key", [True, False])
def test_startup_can_skip(app, key):
    # Esc 和鼠标均可跳过；跳过后计时器也应停止。
    splash = StartupSplash()
    spy = QSignalSpy(splash.completed)
    splash.start()
    try:
        if key:
            QTest.keyClick(splash, Qt.Key.Key_Escape)
        else:
            QTest.mouseClick(splash, Qt.MouseButton.LeftButton)
        assert spy.count() == 1
        assert splash.finished
        assert not splash.timer.isActive()
    finally:
        splash.hide()


@pytest.mark.parametrize("width,height", [(400, 200), (200, 400)])
def test_mascot_retains_proportions_in_a_nonsquare_area(app, width, height):
    def render(w, h):
        image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        draw_fish(painter, QRectF(0, 0, w, h))
        painter.end()
        return image

    result = render(width, height)
    x, y = (width - 200) // 2, (height - 200) // 2
    # The square interior is pixel-for-pixel identical; excess space is transparent.
    assert result.copy(x, y, 200, 200) == render(200, 200)
    assert result.pixelColor(0, 0).alpha() == 0
