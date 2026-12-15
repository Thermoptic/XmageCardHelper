"""History: decks and single cards you downloaded images for (newest 20 of each)."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..services.history_store import MAX_PER_KIND, HistoryStore
from .icons import pip_pixmap
from .theme import confirm, styled_menu

PIP_NAMES = {"W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green", "C": "Colourless"}


def _when(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return iso


def _table(headers: list) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setShowGrid(False)
    t.setFocusPolicy(Qt.NoFocus)
    t.setTextElideMode(Qt.ElideMiddle)
    t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    t.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    t.verticalScrollBar().setSingleStep(24)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(48)
    t.setContextMenuPolicy(Qt.CustomContextMenu)
    h = t.horizontalHeader()
    h.setHighlightSections(False)
    h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    h.setMinimumSectionSize(40)
    return t


def _button(text: str, tip: str, slot) -> QWidget:
    """A Check/Show button centred in its table cell."""
    b = QPushButton(text)
    b.setObjectName("primary")
    b.setCursor(Qt.PointingHandCursor)
    b.setToolTip(tip)
    b.setFixedSize(76, 32)
    b.clicked.connect(slot)
    holder = QWidget()
    hl = QHBoxLayout(holder)
    hl.setContentsMargins(0, 0, 8, 0)
    hl.addStretch()
    hl.addWidget(b, 0, Qt.AlignVCenter)
    return holder


class HistoryPage(QFrame):
    check_requested = Signal(dict)   # deck entry
    show_requested = Signal(dict)    # single-card entry

    def __init__(self, store: HistoryStore):
        super().__init__()
        self.setObjectName("colDeck")
        self.store = store
        self.decks: list = []
        self.cards: list = []

        title = QLabel("HISTORY")
        title.setObjectName("section")
        hint = QLabel(f"The last {MAX_PER_KIND} decks and the last {MAX_PER_KIND} single cards you downloaded "
                      "images for. Press <b>Check</b> on a deck to load and scan it again: if cards were added since, "
                      "they show up as missing and you can download them. Press <b>Show</b> on a card to open it in "
                      "the preview.")
        hint.setWordWrap(True)
        hint.setTextFormat(Qt.RichText)
        hint.setObjectName("muted")

        # decks
        self.table = _table(["DECK", "COLORS", "DATE", "IMAGES", "CARDS", ""])
        h = self.table.horizontalHeader()
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in (2, 3, 4):
            h.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.Fixed)
        h.setSectionResizeMode(5, QHeaderView.Fixed)
        self.table.setColumnWidth(1, 5 * 20 + 10)
        self.table.setColumnWidth(5, 100)
        self.table.customContextMenuRequested.connect(lambda pos: self.context_menu(pos, "deck"))
        self.table.cellDoubleClicked.connect(lambda r, c: self.check(r))
        self.empty = QLabel("No decks yet. Download images for a deck and it will appear here.")

        # single cards
        self.ctable = _table(["CARD", "PRINTING", "DATE", ""])
        ch = self.ctable.horizontalHeader()
        ch.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in (1, 2):
            ch.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        ch.setSectionResizeMode(3, QHeaderView.Fixed)
        self.ctable.setColumnWidth(3, 100)
        self.ctable.customContextMenuRequested.connect(lambda pos: self.context_menu(pos, "card"))
        self.ctable.cellDoubleClicked.connect(lambda r, c: self.show_card(r))
        self.cempty = QLabel("No single cards yet. Download a card from the Single card column and it will appear here.")

        for lbl in (self.empty, self.cempty):
            lbl.setObjectName("muted")
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setWordWrap(True)
        self.count = QLabel("")
        self.count.setObjectName("muted")
        self.btn_clear = QPushButton("Clear history")
        self.btn_clear.clicked.connect(self.clear)

        sec_decks = QLabel("DECKS")
        sec_cards = QLabel("SINGLE CARDS")
        for s in (sec_decks, sec_cards):
            s.setObjectName("section")

        bottom = QHBoxLayout()
        bottom.addWidget(self.count, 1)
        bottom.addWidget(self.btn_clear)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(8)
        lay.addWidget(title)
        lay.addWidget(hint)
        lay.addSpacing(4)
        lay.addWidget(sec_decks)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.empty, 1)
        lay.addSpacing(6)
        lay.addWidget(sec_cards)
        lay.addWidget(self.ctable, 1)
        lay.addWidget(self.cempty, 1)
        lay.addSpacing(4)
        lay.addLayout(bottom)
        self.refresh()

    # ------------------------------------------------------------ filling
    def refresh(self):
        self.decks = self.store.load("deck")
        self.cards = self.store.load("card")
        self._fill_decks()
        self._fill_cards()
        nd, nc = len(self.decks), len(self.cards)
        self.table.setVisible(bool(nd))
        self.empty.setVisible(not nd)
        self.ctable.setVisible(bool(nc))
        self.cempty.setVisible(not nc)
        self.btn_clear.setEnabled(bool(nd or nc))
        self.count.setText(f"{nd} deck{'s' if nd != 1 else ''} · {nc} single card{'s' if nc != 1 else ''}"
                           if nd or nc else "")

    def _fill_decks(self):
        self.table.setRowCount(len(self.decks))
        for r, e in enumerate(self.decks):
            failed = e.get("failed", 0)
            cells = {0: e.get("name", "?"), 2: _when(e.get("date", "")),
                     3: str(e.get("images", 0)) + (f"  ({failed} failed)" if failed else ""),
                     4: str(e.get("cards", 0))}
            for c in range(6):
                it = QTableWidgetItem(cells.get(c, ""))
                it.setToolTip(e.get("path") or "Pasted list")
                self.table.setItem(r, c, it)
            self.table.setCellWidget(r, 1, self._pips(e.get("colors", "")))
            self.table.setCellWidget(r, 5, _button("Check", "Load this deck again and scan it for missing artwork",
                                                   lambda _=False, row=r: self.check(row)))

    def _fill_cards(self):
        self.ctable.setRowCount(len(self.cards))
        for r, e in enumerate(self.cards):
            printing = f"{e.get('set', '')} #{e.get('number', '')}"
            cells = {0: e.get("name", "?"), 1: printing, 2: _when(e.get("date", ""))}
            for c in range(4):
                it = QTableWidgetItem(cells.get(c, ""))
                it.setToolTip(e.get("set_name", ""))
                self.ctable.setItem(r, c, it)
            self.ctable.setCellWidget(r, 3, _button("Show", "Open this card in the preview",
                                                    lambda _=False, row=r: self.show_card(row)))

    @staticmethod
    def _pips(colors: str) -> QWidget:
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(4, 0, 0, 0)
        lay.setSpacing(2)
        for ch in colors:
            lbl = QLabel()
            lbl.setPixmap(pip_pixmap(ch, 18))
            lbl.setToolTip(PIP_NAMES.get(ch, ch))
            lay.addWidget(lbl)
        lay.addStretch()
        return w

    # ------------------------------------------------------------ actions
    def check(self, row: int):
        if 0 <= row < len(self.decks):
            self.check_requested.emit(self.decks[row])

    def show_card(self, row: int):
        if 0 <= row < len(self.cards):
            self.show_requested.emit(self.cards[row])

    def context_menu(self, pos: QPoint, kind: str):
        table, entries = (self.table, self.decks) if kind == "deck" else (self.ctable, self.cards)
        row = table.rowAt(pos.y())
        if not 0 <= row < len(entries):
            return
        table.selectRow(row)
        menu = styled_menu(self)
        a_open = menu.addAction("Check this deck" if kind == "deck" else "Show in preview")
        menu.addSeparator()
        a_rm = menu.addAction("Remove from history")
        chosen = menu.exec(table.viewport().mapToGlobal(pos))
        if chosen is a_open:
            self.check(row) if kind == "deck" else self.show_card(row)
        elif chosen is a_rm:
            self.store.remove(entries[row]["id"])
            self.refresh()

    def clear(self):
        if confirm(self, "Clear history", "Remove all decks and single cards from the history list? Your image "
                   "files are not touched."):
            self.store.clear()
            self.refresh()
