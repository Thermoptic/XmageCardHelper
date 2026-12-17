"""The Imports panel of the deck editor: your import history, the cards of the chosen import, and a preview."""
from __future__ import annotations

import json
from datetime import datetime

from PySide6.QtCore import QMimeData, Qt, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                               QVBoxLayout, QWidget)

from ..services.deck_parser import parse_deck_text
from .theme import styled_menu
from .widgets import Combo

MIME = "application/x-xmage-helper-card"
TYPES = ["All imports", "XMage Decks (.dck)", "Cardmarket (.csv)", "Pasted lists", "Single cards"]
SORTS = ["Date (newest first)", "Date (oldest first)", "Name (A–Z)", "Name (Z–A)"]


def _field(label: str, w: QWidget) -> QWidget:
    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(4)
    cap = QLabel(label)
    cap.setObjectName("fieldlabel")
    v.addWidget(cap)
    v.addWidget(w)
    return box


def type_of(e: dict) -> str:
    """Which TYPES entry an import belongs to."""
    if e.get("kind", "deck") == "card":
        return TYPES[4]
    path = (e.get("path") or "").lower()
    if e.get("name", "").startswith("Cardmarket Import"):
        return TYPES[2]
    if path.endswith(".dck"):
        return TYPES[1]
    return TYPES[3] if not path else ""


class CardList(QListWidget):
    """The cards of an import. Dragging a card out of it carries its data for the deck wall."""

    def mimeData(self, items):
        md = QMimeData()
        if items:
            md.setData(MIME, json.dumps(items[0].data(Qt.UserRole)).encode("utf-8"))
            md.setText(items[0].data(Qt.UserRole)["name"])
        return md

    def startDrag(self, actions):
        it = self.currentItem()
        if it is None:
            return
        drag = QDrag(self)
        drag.setMimeData(self.mimeData([it]))
        drag.exec(Qt.CopyAction)


class ImportsPanel(QWidget):
    add_to_deck = Signal(dict, bool)         # card {name, set, number, qty}, to sideboard
    download = Signal(dict)

    def __init__(self, history, preview_cls, path_for):
        super().__init__()
        self.history, self.path_for = history, path_for
        self.entries: list = []
        t = QLabel("IMPORTS")
        t.setObjectName("section")
        self.count = QLabel("")
        self.count.setObjectName("muted")
        self.find = QLineEdit()
        self.find.setPlaceholderText("Filter by name…")
        self.find.setClearButtonEnabled(True)
        self.find.setFixedHeight(36)
        self.c_type = Combo()
        self.c_type.addItems(TYPES)
        self.c_type.setFixedHeight(36)
        self.c_type.currentIndexChanged.connect(self._fill)
        self.c_sort = Combo()
        self.c_sort.addItems(SORTS)
        self.c_sort.setFixedHeight(36)
        self.find.textChanged.connect(self._fill)
        self.c_sort.currentIndexChanged.connect(self._fill)

        self.imports = QListWidget()
        self.imports.setObjectName("maybelist")
        self.imports.setStyleSheet("QListWidget#maybelist::item { padding: 5px 12px; }")
        self.imports.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.imports.itemDoubleClicked.connect(lambda it: self.open_entry(it))
        self.imports.itemActivated.connect(lambda it: self.open_entry(it))
        self.title = QLabel("")
        self.title.setStyleSheet("font-weight: 700; font-size: 11pt;")
        self.cards = CardList()
        self.cards.setObjectName("maybelist")
        self.cards.setStyleSheet("QListWidget#maybelist::item { padding: 5px 12px; }")
        self.cards.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.cards.setDragEnabled(True)
        self.cards.setDefaultDropAction(Qt.CopyAction)
        self.cards.setContextMenuPolicy(Qt.CustomContextMenu)
        self.cards.customContextMenuRequested.connect(self._menu)
        self.cards.currentRowChanged.connect(lambda _r: self.show_current())
        self.cards.itemDoubleClicked.connect(lambda _i: self._add(False))
        self.preview = preview_cls()
        self.preview.card_getter = lambda: (lambda c: dict(c, qty=1) if c else None)(self.current())
        self.preview.setCursor(Qt.OpenHandCursor)
        self.b_add = QPushButton("Add to deck")
        self.b_add.setObjectName("primary")
        self.b_sb = QPushButton("Add to sideboard")
        for b in (self.b_add, self.b_sb):
            b.setFixedHeight(38)
        self.b_add.clicked.connect(lambda: self._add(False))
        self.b_sb.clicked.connect(lambda: self._add(True))

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(_field("TYPE", self.c_type), 1)
        row.addWidget(_field("SORT BY", self.c_sort), 1)
        brow = QHBoxLayout()
        brow.setSpacing(8)
        brow.addWidget(self.b_add)
        brow.addWidget(self.b_sb)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 0, 0, 0)
        lay.setSpacing(10)
        h = QHBoxLayout()
        h.addWidget(t)
        h.addStretch()
        h.addWidget(self.count)
        lay.addLayout(h)
        lay.addWidget(self.find)
        lay.addLayout(row)
        lay.addWidget(self.imports, 1)
        lay.addWidget(self.title)
        lay.addWidget(self.cards, 1)
        lay.addWidget(self.preview, 1)
        lay.addLayout(brow)
        self.reload()

    # ------------------------------------------------------------ history
    def reload(self):
        self.entries = self.history.load()
        self._fill()

    @staticmethod
    def _when(e: dict) -> datetime:
        try:
            return datetime.fromisoformat(e.get("date", ""))
        except ValueError:
            return datetime.min

    def _fill(self, *_):
        q = self.find.text().strip().lower()
        want = self.c_type.currentText()
        shown = [e for e in self.entries if q in e.get("name", "").lower()
                 and (self.c_type.currentIndex() == 0 or type_of(e) == want)]
        s = self.c_sort.currentIndex()
        if s in (0, 1):
            shown.sort(key=self._when, reverse=(s == 0))
        else:
            shown.sort(key=lambda e: e.get("name", "").lower(), reverse=(s == 3))
        keep = (self.imports.currentItem().data(Qt.UserRole) if self.imports.currentItem() else None)
        self.imports.clear()
        for e in shown:
            when = self._when(e)
            n = len(parse_deck_text(e.get("text", ""))) if e.get("kind", "deck") == "deck" else 1
            it = QListWidgetItem(f"{e.get('name', '?')}    ·    {when:%Y-%m-%d}    ·    {n} card{'s' if n != 1 else ''}"
                                 if when != datetime.min else e.get("name", "?"))
            it.setData(Qt.UserRole, e["id"])
            self.imports.addItem(it)
            if e["id"] == keep:
                self.imports.setCurrentItem(it)
        self.count.setText(f"{len(shown)} of {len(self.entries)}" if q else f"{len(self.entries)} imports")

    def open_entry(self, it):
        e = next((x for x in self.entries if x["id"] == it.data(Qt.UserRole)), None)
        if e is None:
            return
        self.title.setText(e.get("name", ""))
        self.cards.clear()
        if e.get("kind", "deck") == "card":
            rows = [{"name": e.get("name", ""), "set": e.get("set", ""), "number": e.get("number", ""), "qty": 1,
                     "side": False}]
        else:
            rows = [{"name": d.name, "set": d.set_code or "", "number": d.number or "", "qty": d.qty,
                     "side": d.sideboard} for d in parse_deck_text(e.get("text", ""))]
        for c in rows:
            li = QListWidgetItem(f"{c['qty']}×  {c['name']}" + (f"     {c['set']} #{c['number']}" if c["number"] else "")
                                 + ("     (sideboard)" if c["side"] else ""))
            li.setData(Qt.UserRole, c)
            self.cards.addItem(li)
        self.cards.setCurrentRow(0 if rows else -1)
        self.show_current()

    # ------------------------------------------------------------ cards
    def current(self):
        it = self.cards.currentItem()
        return it.data(Qt.UserRole) if it else None

    def show_current(self):
        c = self.current()
        for b in (self.b_add, self.b_sb):
            b.setEnabled(c is not None)
        if c is None:
            self.preview.show_path(None, "Open an import above to see its cards")
            return
        path = self.path_for(c)
        self.preview.show_path(path, "" if path else "No image for this card yet\n(right-click it to download)")

    def _add(self, side: bool):
        c = self.current()
        if c:
            self.add_to_deck.emit(dict(c), side)

    def _menu(self, pos):
        it = self.cards.itemAt(pos)
        if it is None:
            return
        self.cards.setCurrentItem(it)
        c = self.current()
        menu = styled_menu(self)
        a_d, a_s = menu.addAction("Add to deck"), menu.addAction("Add to sideboard")
        a_dl = menu.addAction("Download Card") if self.path_for(c) is None else None
        ch = menu.exec(self.cards.viewport().mapToGlobal(pos))
        if ch is a_d:
            self._add(False)
        elif ch is a_s:
            self._add(True)
        elif a_dl is not None and ch is a_dl:
            self.download.emit(dict(c))
