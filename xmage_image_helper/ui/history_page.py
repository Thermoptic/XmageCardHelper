"""History: every deck you downloaded images for, with a Check button to re-scan it."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..services.history_store import HistoryStore
from .theme import confirm, styled_menu


class HistoryPage(QFrame):
    check_requested = Signal(dict)

    def __init__(self, store: HistoryStore):
        super().__init__()
        self.setObjectName("colDeck")
        self.store = store
        self.entries: list = []

        title = QLabel("HISTORY")
        title.setObjectName("section")
        hint = QLabel("Every time you download images for a deck, it is logged here. Press <b>Check</b> to load that "
                      "deck again and scan it: if cards were added since, they show up as missing and you can "
                      "download them.")
        hint.setWordWrap(True)
        hint.setTextFormat(Qt.RichText)
        hint.setObjectName("muted")

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["DECK", "DATE", "IMAGES", "CARDS", ""])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.setTextElideMode(Qt.ElideMiddle)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(48)
        h = self.table.horizontalHeader()
        h.setHighlightSections(False)
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for i in (1, 2, 3):
            h.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(4, QHeaderView.Fixed)
        self.table.setColumnWidth(4, 110)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        self.table.cellDoubleClicked.connect(lambda r, c: self.check(r))

        self.empty = QLabel("Nothing here yet. Download images for a deck and it will appear in this list.")
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        self.count = QLabel("")
        self.count.setObjectName("muted")
        self.btn_clear = QPushButton("Clear history")
        self.btn_clear.clicked.connect(self.clear)

        bottom = QHBoxLayout()
        bottom.addWidget(self.count, 1)
        bottom.addWidget(self.btn_clear)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(12)
        lay.addWidget(title)
        lay.addWidget(hint)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.empty, 1)
        lay.addLayout(bottom)
        self.refresh()

    def refresh(self):
        self.entries = self.store.load()
        self.table.setRowCount(len(self.entries))
        for r, e in enumerate(self.entries):
            try:
                when = datetime.fromisoformat(e.get("date", "")).strftime("%Y-%m-%d  %H:%M")
            except ValueError:
                when = e.get("date", "")
            failed = e.get("failed", 0)
            cells = [e.get("name", "?"), when, str(e.get("images", 0)) + (f"  ({failed} failed)" if failed else ""),
                     str(e.get("cards", 0))]
            for c, text in enumerate(cells):
                it = QTableWidgetItem(text)
                it.setToolTip(e.get("path") or "Pasted list")
                self.table.setItem(r, c, it)
            self.table.setItem(r, 4, QTableWidgetItem(""))
            b = QPushButton("Check")
            b.setObjectName("primary")
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip("Load this deck again and scan it for missing artwork")
            b.setFixedSize(86, 32)
            b.clicked.connect(lambda _=False, row=r: self.check(row))
            holder = QWidget()
            hl = QHBoxLayout(holder)
            hl.setContentsMargins(0, 0, 14, 0)
            hl.addStretch()
            hl.addWidget(b, 0, Qt.AlignVCenter)
            self.table.setCellWidget(r, 4, holder)
        has = bool(self.entries)
        self.table.setVisible(has)
        self.empty.setVisible(not has)
        self.btn_clear.setEnabled(has)
        n = len(self.entries)
        self.count.setText(f"{n} download{'s' if n != 1 else ''} logged" if has else "")

    def check(self, row: int):
        if 0 <= row < len(self.entries):
            self.check_requested.emit(self.entries[row])

    def context_menu(self, pos: QPoint):
        row = self.table.rowAt(pos.y())
        if not 0 <= row < len(self.entries):
            return
        self.table.selectRow(row)
        menu = styled_menu(self)
        a_check = menu.addAction("Check this deck")
        menu.addSeparator()
        a_rm = menu.addAction("Remove from history")
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is a_check:
            self.check(row)
        elif chosen is a_rm:
            self.store.remove(self.entries[row]["id"])
            self.refresh()

    def clear(self):
        if confirm(self, "Clear history", "Remove all entries from the history list? Your image files "
                                "are not touched."):
            self.store.clear()
            self.refresh()
