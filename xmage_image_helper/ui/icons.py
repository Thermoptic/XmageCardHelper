"""Hand-drawn vector icons (no icon font needed) + the app icon."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

S = 2  # render at 2x for crisp edges


def _pm(size: int, draw) -> QPixmap:
    pm = QPixmap(size * S, size * S)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size * S, size * S)  # draw in 0..1 space
    draw(p, size)
    p.end()
    pm.setDevicePixelRatio(S)
    return pm


def _pen(color: str, size: int, w: float = 1.7) -> QPen:
    pen = QPen(QColor(color), w / size)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def deck_icon(color: str, size: int = 18) -> QIcon:
    def d(p, n):
        p.setPen(_pen(color, n))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.36, 0.10, 0.50, 0.64), 0.08, 0.08)
        p.setBrush(QColor(color).lighter(100))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.14, 0.26, 0.50, 0.64), 0.08, 0.08)
        p.drawLine(QPointF(0.24, 0.46), QPointF(0.54, 0.46))
        p.drawLine(QPointF(0.24, 0.60), QPointF(0.54, 0.60))
    return QIcon(_pm(size, d))


def card_icon(color: str, size: int = 18) -> QIcon:
    def d(p, n):
        p.setPen(_pen(color, n))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.22, 0.08, 0.56, 0.84), 0.09, 0.09)
        p.drawRect(QRectF(0.33, 0.20, 0.34, 0.30))
        p.drawLine(QPointF(0.33, 0.62), QPointF(0.67, 0.62))
        p.drawLine(QPointF(0.33, 0.74), QPointF(0.55, 0.74))
    return QIcon(_pm(size, d))


def gear_icon(color: str, size: int = 18) -> QIcon:
    import math

    def d(p, n):
        p.setPen(_pen(color, n))
        p.setBrush(Qt.NoBrush)
        c = QPointF(0.5, 0.5)
        for i in range(8):
            a = math.radians(i * 45)
            p.drawLine(QPointF(c.x() + 0.30 * math.cos(a), c.y() + 0.30 * math.sin(a)),
                       QPointF(c.x() + 0.43 * math.cos(a), c.y() + 0.43 * math.sin(a)))
        p.drawEllipse(c, 0.25, 0.25)
        p.drawEllipse(c, 0.09, 0.09)
    return QIcon(_pm(size, d))


def copy_icon(color: str, size: int = 18) -> QIcon:
    """Two overlapping rounded squares: copy to clipboard."""
    def d(p, n):
        p.setPen(_pen(color, n, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.30, 0.30, 0.50, 0.50), 0.09, 0.09)
        path = QPainterPath()
        path.moveTo(0.22, 0.66)
        path.lineTo(0.22, 0.28)
        path.quadTo(0.22, 0.20, 0.30, 0.20)
        path.lineTo(0.66, 0.20)
        p.drawPath(path)
    return QIcon(_pm(size, d))


def database_icon(color: str, size: int = 18) -> QIcon:
    """A 2x2 grid of little cards."""
    def d(p, n):
        p.setPen(_pen(color, n, 1.5))
        p.setBrush(Qt.NoBrush)
        for x in (0.14, 0.54):
            for y in (0.14, 0.54):
                p.drawRoundedRect(QRectF(x, y, 0.32, 0.32), 0.06, 0.06)
    return QIcon(_pm(size, d))


def editor_icon(color: str, size: int = 18) -> QIcon:
    """Two stacked cards with a plus."""
    def d(p, n):
        p.setPen(_pen(color, n, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.30, 0.10, 0.50, 0.66), 0.07, 0.07)
        p.drawRoundedRect(QRectF(0.12, 0.26, 0.50, 0.66), 0.07, 0.07)
        p.drawLine(QPointF(0.37, 0.49), QPointF(0.37, 0.69))
        p.drawLine(QPointF(0.27, 0.59), QPointF(0.47, 0.59))
    return QIcon(_pm(size, d))


def search_icon(color: str, size: int = 18) -> QIcon:
    """A magnifying glass."""
    def d(p, n):
        p.setPen(_pen(color, n, 1.9))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(0.12, 0.12, 0.52, 0.52))
        p.drawLine(QPointF(0.55, 0.55), QPointF(0.86, 0.86))
    return QIcon(_pm(size, d))


def maybe_icon(color: str, size: int = 18) -> QIcon:
    """A bookmark with a small plus: the maybeboard."""
    def d(p, n):
        p.setPen(_pen(color, n, 1.8))
        p.setBrush(Qt.NoBrush)
        pg = QPolygonF([QPointF(0.24, 0.1), QPointF(0.76, 0.1), QPointF(0.76, 0.9), QPointF(0.5, 0.68), QPointF(0.24, 0.9)])
        p.drawPolygon(pg)
        p.drawLine(QPointF(0.5, 0.28), QPointF(0.5, 0.5))
        p.drawLine(QPointF(0.39, 0.39), QPointF(0.61, 0.39))
    return QIcon(_pm(size, d))


def imports_icon(color: str, size: int = 18) -> QIcon:
    """An inbox tray with a down arrow: imported lists."""
    def d(p, n):
        p.setPen(_pen(color, n, 1.8))
        p.setBrush(Qt.NoBrush)
        pg = QPolygonF([QPointF(0.1, 0.58), QPointF(0.28, 0.58), QPointF(0.36, 0.72), QPointF(0.64, 0.72),
                        QPointF(0.72, 0.58), QPointF(0.9, 0.58), QPointF(0.9, 0.88), QPointF(0.1, 0.88)])
        p.drawPolygon(pg)
        p.drawLine(QPointF(0.5, 0.1), QPointF(0.5, 0.54))
        p.drawLine(QPointF(0.34, 0.4), QPointF(0.5, 0.56))
        p.drawLine(QPointF(0.66, 0.4), QPointF(0.5, 0.56))
    return QIcon(_pm(size, d))


def clock_icon(color: str, size: int = 18) -> QIcon:
    def d(p, n):
        p.setPen(_pen(color, n))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(0.5, 0.5), 0.38, 0.38)
        p.drawLine(QPointF(0.5, 0.5), QPointF(0.5, 0.27))
        p.drawLine(QPointF(0.5, 0.5), QPointF(0.67, 0.6))
    return QIcon(_pm(size, d))


PIPS = {"W": ("#F8F4D6", "#7A6F3A"), "U": ("#BCD8F0", "#1D4F7C"), "B": ("#B9AEB0", "#2B2326"),
        "R": ("#F2A98B", "#8A2A10"), "G": ("#A8D3A0", "#1F5A2B"), "C": ("#D6D6DA", "#55555C")}


def pip_pixmap(letter: str, size: int = 22) -> QPixmap:
    """A round colour pip (W U B R G or C) like the mana symbols on Scryfall."""
    fill, ink = PIPS.get(letter, PIPS["C"])

    def d(p, n):
        p.setPen(QPen(QColor(ink), 1.4 / n))
        p.setBrush(QColor(fill))
        p.drawEllipse(QPointF(0.5, 0.5), 0.45, 0.45)
        p.setPen(QColor(ink))
        f = QFont("Lato")
        f.setBold(True)
        f.setPixelSize(max(int(n * 0.5), 6))
        p.setFont(f)
        p.save()
        p.scale(1 / n, 1 / n)
        p.drawText(QRectF(0, 0, n, n), Qt.AlignCenter, letter)
        p.restore()
    return _pm(size, d)


def app_icon(bg: str = "#4B2A8F", fg: str = "#FFFFFF", size: int = 64) -> QIcon:
    """Rounded square with a card and a download arrow."""
    def d(p, n):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(bg))
        p.drawRoundedRect(QRectF(0.02, 0.02, 0.96, 0.96), 0.2, 0.2)
        p.setBrush(QColor(fg))
        p.drawRoundedRect(QRectF(0.27, 0.15, 0.46, 0.66), 0.06, 0.06)
        p.setPen(_pen(bg, n, w=n * 0.075))
        p.drawLine(QPointF(0.5, 0.32), QPointF(0.5, 0.60))
        p.drawLine(QPointF(0.39, 0.50), QPointF(0.5, 0.62))
        p.drawLine(QPointF(0.61, 0.50), QPointF(0.5, 0.62))
    return QIcon(_pm(size, d))


def write_check_png(path: Path, color: str = "#FFFFFF") -> Path:
    """Tick mark used inside checked checkboxes (QSS needs an image file)."""
    def d(p, n):
        p.setPen(_pen(color, n, w=2.4))
        path_ = QPainterPath()
        path_.moveTo(0.22, 0.52)
        path_.lineTo(0.43, 0.72)
        path_.lineTo(0.78, 0.30)
        p.drawPath(path_)
    path.parent.mkdir(parents=True, exist_ok=True)
    _pm(16, d).save(str(path), "PNG")
    return path
