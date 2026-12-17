from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QLabel, QWidget


class CardOverlay(QLabel):
    """Just the card image, floating over the window (no frame, no title bar, no window of its own).

    show_card() puts it in the middle of the window, hide() removes it again. It lets mouse events through to a click
    handler so a click on the image closes it."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.path = ""
        self.key = 0
        self.hide()

    def show_card(self, path) -> bool:
        """path: an image file, or a QPixmap."""
        pm = path if isinstance(path, QPixmap) else QPixmap(str(path))
        if pm.isNull():
            return False
        win = self.parentWidget()
        maxh = int(win.height() * 0.92)
        maxw = int(win.width() * 0.9)
        s = pm.scaled(min(maxw, pm.width()), min(maxh, pm.height()), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        out = QPixmap(s.size())
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing)
        clip = QPainterPath()
        r = s.width() * 0.047                      # the card's rounded corners
        clip.addRoundedRect(0, 0, s.width(), s.height(), r, r)
        p.setClipPath(clip)
        p.drawPixmap(0, 0, s)
        p.end()
        self.setPixmap(out)
        self.resize(out.size())
        self.move((win.width() - out.width()) // 2, (win.height() - out.height()) // 2)
        self.path = path if isinstance(path, QPixmap) else str(path)
        self.key = pm.cacheKey()
        self.show()
        self.raise_()
        return True

    def toggle(self, path) -> None:
        """Double-click: show the card; the same card again (or a click on the image) hides it."""
        same = self.isVisible() and (path.cacheKey() == self.key if isinstance(path, QPixmap) else self.path == str(path))
        if same:
            self.hide()
        else:
            self.show_card(path)

    def mousePressEvent(self, e):
        self.hide()
