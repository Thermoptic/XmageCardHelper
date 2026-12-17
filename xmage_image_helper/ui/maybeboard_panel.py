"""The Maybeboard panel of the deck editor: a plain list of cards with a preview image under it."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget)

from .theme import styled_menu


class MaybePanel(QWidget):
    add_to_deck = Signal(dict, bool)        # entry, to sideboard
    download = Signal(dict)

    def __init__(self, store, preview_cls, path_for):
        super().__init__()
        self.store, self.path_for = store, path_for
        t = QLabel("MAYBEBOARD")
        t.setObjectName("section")
        self.count = QLabel("")
        self.count.setObjectName("muted")
        self.list = QListWidget()
        self.list.setObjectName("maybelist")
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.setUniformItemSizes(True)
        self.list.itemDoubleClicked.connect(lambda _i: self._add(False))
        self.list.currentRowChanged.connect(lambda _r: self.show_current())
        self.list.customContextMenuRequested.connect(self._menu)
        self.hint = QLabel("Right-click a card in your deck or in the search results to put it here.\n"
                           "This list is the same for every deck.")
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        self.name = QLabel("")
        self.name.setStyleSheet("font-weight: 700; font-size: 11pt;")
        self.preview = preview_cls()
        self.preview.card_getter = lambda: (lambda c: dict(c, qty=1, side=False) if c else None)(self.current())
        self.preview.setCursor(Qt.OpenHandCursor)
        self.b_add = QPushButton("Add to deck")
        self.b_add.setObjectName("primary")
        self.b_sb = QPushButton("Add to sideboard")
        self.b_rm = QPushButton("Remove from maybeboard")
        for b in (self.b_add, self.b_sb, self.b_rm):
            b.setFixedHeight(38)
        self.b_add.clicked.connect(lambda: self._add(False))
        self.b_sb.clicked.connect(lambda: self._add(True))
        self.b_rm.clicked.connect(self._remove)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.b_add)
        row.addWidget(self.b_sb)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 0, 0, 0)
        lay.setSpacing(10)
        h = QHBoxLayout()
        h.addWidget(t)
        h.addStretch()
        h.addWidget(self.count)
        lay.addLayout(h)
        lay.addWidget(self.hint)
        lay.addWidget(self.list, 3)
        lay.addWidget(self.name)
        lay.addWidget(self.preview, 1)
        lay.addLayout(row)
        lay.addWidget(self.b_rm)
        self.reload()

    # ------------------------------------------------------------ list
    def reload(self, select: str = ""):
        keep = select or (self.current() or {}).get("name", "")
        self.list.blockSignals(True)
        self.list.clear()
        for c in self.store.cards:
            it = QListWidgetItem(c["name"] + (f"     {c['set']} #{c['number']}" if c["number"] else ""))
            it.setData(Qt.UserRole, c["name"])
            self.list.addItem(it)
        self.list.blockSignals(False)
        row = next((i for i, c in enumerate(self.store.cards) if c["name"] == keep), -1)
        if row < 0 and self.store.cards:
            row = 0
        self.list.setCurrentRow(row)
        self.count.setText(f"{len(self.store.cards)} card{'s' if len(self.store.cards) != 1 else ''}")
        self.hint.setVisible(not self.store.cards)
        self.show_current()

    def current(self):
        it = self.list.currentItem()
        return self.store.find(it.data(Qt.UserRole)) if it else None

    def show_current(self):
        c = self.current()
        for b in (self.b_add, self.b_sb, self.b_rm):
            b.setEnabled(c is not None)
        if c is None:
            self.name.setText("")
            self.preview.show_path(None, "No cards in the maybeboard yet")
            return
        self.name.setText(c["name"])
        path = self.path_for(c)
        self.preview.show_path(path, "" if path else "No image for this card yet\n(right-click it to download)")

    def _add(self, side: bool):
        c = self.current()
        if c:
            self.add_to_deck.emit(dict(c), side)

    def _remove(self):
        c = self.current()
        if c:
            row = self.list.currentRow()
            self.store.remove(c["name"])
            self.reload()
            self.list.setCurrentRow(min(row, self.list.count() - 1))

    def _menu(self, pos):
        it = self.list.itemAt(pos)
        if it is None:
            return
        self.list.setCurrentItem(it)
        c = self.current()
        menu = styled_menu(self)
        a_d, a_s = menu.addAction("Add to deck"), menu.addAction("Add to sideboard")
        a_dl = menu.addAction("Download Card") if self.path_for(c) is None else None
        menu.addSeparator()
        a_r = menu.addAction("Remove from maybeboard")
        ch = menu.exec(self.list.viewport().mapToGlobal(pos))
        if ch is a_d:
            self._add(False)
        elif ch is a_s:
            self._add(True)
        elif a_dl is not None and ch is a_dl:
            self.download.emit(dict(c))
        elif ch is a_r:
            self._remove()
