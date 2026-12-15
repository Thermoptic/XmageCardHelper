"""Small shared widgets."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QComboBox, QListView


class Combo(QComboBox):
    """A combo box whose drop-down list is as wide as its longest entry (nothing is cut off) and has roomy rows."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        view = QListView()
        view.setTextElideMode(Qt.ElideNone)
        view.setUniformItemSizes(True)
        self.setView(view)

    def showPopup(self):
        fm = self.fontMetrics()
        widest = max((fm.horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=0)
        # the row text is set a little larger in the style sheet, so leave generous room (padding + scroll bar)
        self.view().setMinimumWidth(max(self.width(), int(widest * 1.12) + 64))
        # On Windows the pop-up is a translucent window; make it opaque so it never shows black
        box = self.view().window()
        box.setAttribute(Qt.WA_TranslucentBackground, False)
        box.setWindowFlag(Qt.NoDropShadowWindowHint, True)
        from . import colors as C
        pal = self.view().palette()
        pal.setColor(QPalette.Base, QColor(C.PANEL))
        pal.setColor(QPalette.Window, QColor(C.PANEL))
        pal.setColor(QPalette.Text, QColor(C.TEXT))
        self.view().setPalette(pal)
        self.view().viewport().setAutoFillBackground(True)
        box.setPalette(pal)
        box.setAutoFillBackground(True)
        super().showPopup()
