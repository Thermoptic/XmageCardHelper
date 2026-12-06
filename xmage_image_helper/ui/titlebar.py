"""Custom title bar: app icon + name on the left, minimise / maximise / close on the right (frameless window)."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from . import colors as C
from .icons import app_icon


class TitleBar(QWidget):
    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("titlebar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(40)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 0, 0)
        lay.setSpacing(10)
        self.icon = QLabel()
        self.icon.setFixedSize(24, 24)
        name = QLabel("XMage Image Helper")
        lay.addWidget(self.icon)
        lay.addWidget(name)
        lay.addStretch()
        self.btn_min, self.btn_max, self.btn_close = (QPushButton(t) for t in ("\u2013", "\u25a1", "\u00d7"))
        for b, tip in ((self.btn_min, "Minimise"), (self.btn_max, "Maximise"), (self.btn_close, "Close")):
            b.setObjectName("winbtn")
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.NoFocus)
            lay.addWidget(b)
        self.btn_close.setObjectName("winclose")
        self.btn_min.clicked.connect(window.showMinimized)
        self.btn_max.clicked.connect(self.toggle_max)
        self.btn_close.clicked.connect(window.close)
        self.refresh()

    def refresh(self):
        self.icon.setPixmap(app_icon("#FFFFFF", C.HD if C.MODE == "light" else C.ACCENT).pixmap(QSize(24, 24)))

    def toggle_max(self):
        self.win.showNormal() if self.win.isMaximized() else self.win.showMaximized()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.win.windowHandle():
            self.win.windowHandle().startSystemMove()
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.toggle_max()
