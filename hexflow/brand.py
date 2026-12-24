"""Feiyuuu Studio's original flying-fish mascot and startup animation."""

import math

from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import QWidget

STUDIO = "Feiyuuu Studio"
DURATION_MS = 1650
INK = "#153445"
TEAL = "#4ED6C7"
CREAM = "#F9F5E9"
GOLD = "#FFD27C"


def path(start, segments):
    # 用贝塞尔曲线描绘圆润的鱼身和翅膀；所有图形可等比例缩放。
    p = QPainterPath(QPointF(*start))
    for segment in segments:
        if len(segment) == 2:
            p.lineTo(*segment)
        else:
            p.cubicTo(*segment)
    p.closeSubpath()
    return p


def shape(painter, start, segments, fill, stroke=INK, width=3):
    painter.setBrush(QColor(fill))
    painter.setPen(QPen(QColor(stroke), width, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawPath(path(start, segments))


def line(painter, points, colour, width=3):
    # 折线和短线均使用圆角线帽，缩小图标后仍清晰。
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(colour), width, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        p.lineTo(*point)
    painter.drawPath(p)


def ellipse(painter, x, y, w, h, colour):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colour))
    painter.drawEllipse(QRectF(x, y, w, h))


def draw_fin(painter, x, y, flap, *, near):
    """A single flying-fish fin contour, mirrored in perspective."""
    painter.save()
    painter.translate(x, y)
    painter.rotate(flap)
    # The far fin is very slightly foreshortened.
    painter.scale(1.03 if near else 0.92, -0.84 if near else 0.90)
    shape(painter, (0, 0), [
        (-18, -2, -37, -20, -44, -42),
        (-51, -63, -53, -85, -45, -89),
        (-37, -93, -13, -79, 6, -57),
        (23, -38, 29, -18, 17, -6),
        (13, -2, 6, 0, 0, 0),
    ], "#7DE7DC" if near else "#70E3E1")
    line(painter, [(-39, -72), (-20, -46), (0, -20)],
         "#3DB3AF" if near else "#3BAFB7", 2.6)
    painter.restore()


def draw_fish(painter, rect, flap=0):
    """Yuuu：有一对舒展的飞鱼鳍、圆眼睛和珊瑚色小脸。"""
    painter.save()
    # Fit uniformly inside the destination; a non-square box must not
    # stretch the mascot or make one of its fins appear longer.
    side = min(rect.width(), rect.height())
    painter.translate(rect.center().x() - side / 2, rect.center().y() - side / 2)
    painter.scale(side / 200, side / 200)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # 尾鳍在鱼身后侧；轮廓上翘，表现正在游动。
    shape(painter, (62, 113), [
        (29, 96, 27, 61, 19, 65), (6, 75, 15, 104, 41, 123),
        (13, 132, 10, 155, 23, 159), (40, 156, 53, 141, 71, 126),
    ], "#25B7B5")

    # Far and near fins share the same vector silhouette.
    draw_fin(painter, 98, 103, -flap * 0.65, near=False)

    # 鱼身为青绿色，上部圆润、腹部为暖白色。
    shape(painter, (51, 119), [
        (60, 87, 104, 69, 139, 84), (174, 92, 185, 117, 166, 140),
        (138, 165, 82, 163, 51, 119),
    ], TEAL)
    shape(painter, (58, 126), [
        (92, 135, 131, 129, 172, 117), (178, 136, 158, 152, 130, 156),
        (100, 164, 75, 152, 58, 126),
    ], CREAM, stroke=CREAM, width=0)
    # 轮廓重绘，保证腹部颜色不会覆盖外描边。
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(INK), 3.2))
    painter.drawPath(path((51, 119), [
        (60, 87, 104, 69, 139, 84), (174, 92, 185, 117, 166, 140),
        (138, 165, 82, 163, 51, 119),
    ]))

    # The near fin is rotated around its attachment point to show depth.
    draw_fin(painter, 95, 115, -6 + flap, near=True)

    # 眼睛、小高光和微笑使吉祥物在小尺寸下也容易识别。
    ellipse(painter, 137, 96, 15, 20, INK)
    ellipse(painter, 140, 98, 5.4, 6.2, "#FFFFFF")
    ellipse(painter, 130, 121, 13, 7, "#FF9A99")
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(QColor(INK), 2.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    smile = QPainterPath(QPointF(153, 118))
    smile.quadTo(158, 123, 163, 117)
    painter.drawPath(smile)
    painter.restore()


def draw_symbol(painter, rect, product):
    # 产品图标的共享小徽章：HexFlow 是数据脉冲；LabFlow 是散点拟合图。
    painter.save()
    painter.translate(rect.left(), rect.top())
    painter.scale(rect.width() / 100, rect.height() / 100)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if product == "HexFlow":
        shape(painter, (50, 5), [(89, 27), (89, 72), (50, 95), (11, 72), (11, 27)],
              "#153445", stroke=TEAL, width=5)
        line(painter, [(23, 51), (36, 51), (44, 34), (55, 69), (66, 47), (77, 47)], GOLD, 5.5)
    else:
        shape(painter, (13, 14), [(88, 14), (88, 85), (13, 85)], CREAM, "#D6E3E1", 3)
        line(painter, [(26, 26), (26, 72), (76, 72)], INK, 3)
        line(painter, [(30, 64), (73, 30)], "#169B91", 3.8)
        for x, y in ((32, 62), (46, 54), (55, 41), (72, 31)):
            ellipse(painter, x - 3.7, y - 3.7, 7.4, 7.4, "#168F86")
        # 小铅笔悬在图纸上，寓意 Yuuu 正在绘制数据。
        shape(painter, (55, 58), [(73, 34), (79, 39), (62, 63), (52, 68)], GOLD, INK, 2)
    painter.restore()


def draw_app_mark(painter, rect, product="HexFlow"):
    # 统一深海蓝圆角底板，让两款产品成为一个可辨认的软件家族。
    painter.save()
    painter.translate(rect.left(), rect.top())
    painter.scale(rect.width() / 256, rect.height() / 256)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(0, 0, 256, 256)
    gradient.setColorAt(0, QColor("#193E50"))
    gradient.setColorAt(1, QColor("#0B2334"))
    painter.setBrush(gradient)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(QRectF(5, 5, 246, 246), 57, 57)
    draw_fish(painter, QRectF(16, 13, 205, 205))
    draw_symbol(painter, QRectF(146, 147, 91, 91), product)
    painter.restore()


def brand_pixmap(size=512, product="HexFlow"):
    # 同一绘图源可生成清晰的小图标和可用于网站的大图标。
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    draw_app_mark(painter, QRectF(0, 0, size, size), product)
    painter.end()
    return pixmap


def brand_icon():
    # 提供多个分辨率，不依赖外部图片或网络。
    icon = QIcon()
    for size in (32, 64, 128, 256):
        icon.addPixmap(brand_pixmap(size))
    return icon


def draw_text(painter, rect, text, size, colour, weight=QFont.Weight.Normal):
    font = QFont()
    font.setPixelSize(size)
    font.setWeight(weight)
    painter.setFont(font)
    painter.setPen(QColor(colour))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


def ease(value):
    # 平滑加速与减速，避免启动画面突然跳动。
    value = min(1.0, max(0.0, value))
    return value * value * (3.0 - 2.0 * value)


def draw_intro(painter, rect, progress):
    """启动动画每一帧：飞鱼飞入，脉冲亮起，产品名称浮现。"""
    painter.save()
    painter.translate(rect.left(), rect.top())
    painter.scale(rect.width() / 640, rect.height() / 400)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    gradient = QLinearGradient(0, 0, 640, 400)
    gradient.setColorAt(0, QColor("#122F43"))
    gradient.setColorAt(1, QColor("#0D1D2B"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(QRectF(0, 0, 640, 400), 20, 20)

    # 小信号粒子随飞鱼移动，轨迹取自二进制数据流的概念。
    travel = ease(progress / 0.55)
    x = -160 + 410 * travel
    y = 118 - 52 * math.sin(travel * math.pi) - 57 * travel
    opacity = ease(progress / 0.17) * (1 - ease((progress - 0.62) / 0.3))
    for i in range(4):
        painter.setOpacity(opacity * (0.8 - 0.15 * i))
        ellipse(painter, x - 15 - i * 18, y + 95 + i * 5, 7 - i, 7 - i, TEAL)
    painter.setOpacity(1)
    draw_fish(painter, QRectF(x, y, 147, 147),
              8 * math.sin(progress * math.pi * 8) * (1 - travel))
    painter.setOpacity(ease((progress - 0.42) / 0.22))
    draw_symbol(painter, QRectF(351, 159, 57, 57), "HexFlow")
    painter.setOpacity(ease((progress - 0.25) / 0.32))
    draw_text(painter, QRectF(0, 24, 640, 27), STUDIO, 17, "#A9CFD6", QFont.Weight.Medium)
    draw_text(painter, QRectF(0, 232, 640, 66), "HexFlow", 45, "#F3F8F9", QFont.Weight.Bold)
    draw_text(painter, QRectF(0, 299, 640, 26), "Serial protocol analyzer", 15, "#A9CFD6")
    painter.setOpacity(0.8)
    line(painter, [(278, 350), (362, 350)], "#294657", 3.5)
    line(painter, [(278, 350), (278 + 84 * progress, 350)], TEAL, 3.5)
    painter.restore()


class StartupSplash(QWidget):
    """短启动动画；可单击或按 Esc 跳过，不阻塞 Qt 事件循环。"""
    completed = Signal()

    def __init__(self, duration_ms=DURATION_MS):
        super().__init__(None, Qt.WindowType.SplashScreen | Qt.WindowType.FramelessWindowHint)
        self.setFixedSize(640, 400)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAccessibleName(f"{STUDIO} — HexFlow startup")
        self.setToolTip("Click or press Escape to skip")
        self.duration_ms = max(1, duration_ms)
        self.clock = QElapsedTimer()
        self.progress = 0.0
        self.finished = False
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.advance)

    def start(self):
        if self.finished:
            return
        screen = self.screen()
        if screen is not None:
            self.move(screen.availableGeometry().center() - self.rect().center())
        self.clock.start()
        self.show()
        self.timer.start()

    def advance(self):
        # 使用实际经过的时间，即使电脑繁忙，动画也不会拖得更久。
        self.progress = min(1.0, self.clock.elapsed() / self.duration_ms)
        self.update()
        if self.progress >= 1.0:
            self.finish()

    def finish(self):
        if self.finished:
            return
        self.finished = True
        self.timer.stop()
        # 主窗口先显示，再隐藏启动窗口，避免触发最后一个窗口关闭。
        self.completed.emit()
        self.hide()

    def mousePressEvent(self, event):
        self.finish()
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.finish()
            event.accept()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        draw_intro(painter, QRectF(self.rect()), self.progress)
        painter.end()
