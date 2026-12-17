"""Database: every card image you have in the XMage folder, read from disk, with grouping, sorting and filters."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QSlider, QVBoxLayout, QWidget)

from ..services import image_library as lib
from ..services.xmage_naming import xmage_to_scryfall_number
from . import colors as C
from .widgets import Combo
from .card_grid import CardGrid
from .theme import styled_menu

FILTERS = ["All cards", "Decks", "Cardmarket imports", "Single cards"]
GROUPS = ["Type", "Sections", "Color", "Color Identity", "Mana Value", "Rarity", "Set", "Artist", "No Grouping"]
CARDMARKET = "Cardmarket Import"


def _field(label: str, widget: QWidget) -> QWidget:
    """A small caption above a control, so every control lines up on the same grid."""
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(6)
    lbl = QLabel(label)
    lbl.setObjectName("fieldlabel")
    lay.addWidget(lbl)
    lay.addWidget(widget)
    return w


class DatabasePage(QFrame):
    loaded = Signal()          # the folder has been read (and card details fetched); the editor listens

    def __init__(self, main):
        super().__init__()
        self.setObjectName("colDeck")
        self.main = main
        self.all_cards: list = []
        self.meta = lib.MetaStore()
        self._busy = False
        self._entries_cache: list = []

        title = QLabel("DATABASE")
        title.setObjectName("section")
        self.count = QLabel("")
        self.count.setObjectName("muted")
        self.note = QLabel("")
        self.note.setObjectName("muted")

        self.c_filter = Combo()
        self.c_filter.addItems(FILTERS)
        self.c_entry = Combo()
        self.c_entry.setMinimumWidth(340)
        self.c_entry.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.c_entry.setMinimumContentsLength(30)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search name…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(180)
        self.c_group = Combo()
        self.c_group.addItems(GROUPS)
        self.c_sort = Combo()
        self.c_sort.addItems(lib.SORTS)
        self.b_order = QPushButton("Ascending")
        self.b_order.setCheckable(True)
        self.b_order.setToolTip("Switch between ascending and descending order")
        self.cb_names = QCheckBox("Show names")
        self.cb_names.setChecked(True)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(90, 330)
        self.slider.setValue(170)
        self.slider.setToolTip("Card size")

        for w in (self.c_filter, self.c_entry, self.search, self.c_group, self.c_sort, self.b_order):
            w.setFixedHeight(40)
        self.b_order.setFixedWidth(120)
        self.c_filter.setMinimumWidth(190)
        self.c_group.setMinimumWidth(190)

        head = QHBoxLayout()
        head.addWidget(title)
        head.addStretch()
        head.addWidget(self.note)
        head.addWidget(self.count)

        # toolbar: two rows on one grid, captions above the controls
        sort_box = QWidget()
        sb = QHBoxLayout(sort_box)
        sb.setContentsMargins(0, 0, 0, 0)
        sb.setSpacing(10)
        sb.addWidget(self.c_sort, 1)
        sb.addWidget(self.b_order)
        size_box = QWidget()
        zb = QHBoxLayout(size_box)
        zb.setContentsMargins(0, 0, 0, 0)
        zb.setSpacing(18)
        zb.addWidget(self.slider, 1)
        zb.addWidget(self.cb_names)
        self.slider.setFixedHeight(40)
        self.slider.setMinimumWidth(180)
        self.slider.setMaximumWidth(16777215)

        bar = QFrame()
        bar.setObjectName("toolbar")
        grid = QGridLayout(bar)
        grid.setContentsMargins(20, 16, 20, 18)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(14)
        grid.addWidget(_field("FILTER BY", self.c_filter), 0, 0)
        grid.addWidget(_field("SHOW", self.c_entry), 0, 1)
        grid.addWidget(_field("SEARCH", self.search), 0, 2)
        grid.addWidget(_field("GROUP BY", self.c_group), 1, 0)
        grid.addWidget(_field("SORT BY", sort_box), 1, 1)
        grid.addWidget(_field("CARD SIZE", size_box), 1, 2)
        grid.setColumnStretch(0, 0)
        grid.setColumnStretch(1, 0)
        grid.setColumnStretch(2, 1)

        self.grid = CardGrid()
        self.grid.activated.connect(self.show_large)
        self.grid.peek.connect(self.peek)
        self.grid.unpeek.connect(self.unpeek)
        self.grid.context.connect(self.context_menu)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(14)
        lay.addLayout(head)
        lay.addWidget(bar)
        lay.addWidget(self.grid, 1)

        self._regroup = QTimer(self)
        self._regroup.setSingleShot(True)
        self._regroup.setInterval(120)
        self._regroup.timeout.connect(self.apply)
        self.c_filter.currentIndexChanged.connect(self._filter_changed)
        self.c_entry.currentIndexChanged.connect(lambda: self._regroup.start())
        self.search.textChanged.connect(lambda: self._regroup.start())
        self.c_group.currentIndexChanged.connect(lambda: self._regroup.start())
        self.c_sort.currentIndexChanged.connect(lambda: self._regroup.start())
        self.b_order.toggled.connect(self._order_toggled)
        self.cb_names.toggled.connect(self.grid.set_show_names)
        self.slider.valueChanged.connect(self.grid.set_tile_width)
        self._fill_entries()

    # ------------------------------------------------------------ settings
    def load_prefs(self, s):
        self.slider.setValue(max(90, min(330, s.db_tile)))
        self.grid.tile_w = self.slider.value()
        self.cb_names.setChecked(s.db_names)
        self.grid.show_names = s.db_names
        if s.db_group in GROUPS:
            self.c_group.setCurrentText(s.db_group)
        if s.db_sort in lib.SORTS:
            self.c_sort.setCurrentText(s.db_sort)
        self.b_order.setChecked(s.db_desc)

    def store_prefs(self, s):
        s.db_tile, s.db_names = self.slider.value(), self.cb_names.isChecked()
        s.db_group, s.db_sort, s.db_desc = self.c_group.currentText(), self.c_sort.currentText(), self.b_order.isChecked()

    def _order_toggled(self, on: bool):
        self.b_order.setText("Descending" if on else "Ascending")
        self._regroup.start()

    # ------------------------------------------------------------ history entries
    def _entries(self, mode: str) -> list:
        store = self.main.history
        decks = store.load("deck")
        if mode == "Decks":
            return [e for e in decks if not e.get("name", "").startswith(CARDMARKET)]
        if mode == "Cardmarket imports":
            return [e for e in decks if e.get("name", "").startswith(CARDMARKET)]
        if mode == "Single cards":
            return store.load("card")
        return []

    def _fill_entries(self):
        mode = self.c_filter.currentText()
        entries = self._entries(mode)
        self._entries_cache = entries
        self.c_entry.blockSignals(True)
        self.c_entry.clear()
        if mode == "All cards":
            self.c_entry.addItem("Every card you have")
            self.c_entry.setEnabled(False)
        else:
            self.c_entry.setEnabled(True)
            self.c_entry.addItem(f"All {len(entries)} latest" if entries else "Nothing in the history yet")
            for e in entries:
                try:
                    when = datetime.fromisoformat(e.get("date", "")).strftime("%Y-%m-%d")
                except ValueError:
                    when = ""
                self.c_entry.addItem(f"{e.get('name', '?')}  ·  {when}")
        self.c_entry.setCurrentIndex(0)
        self.c_entry.blockSignals(False)

    def _filter_changed(self):
        self._fill_entries()
        self._regroup.start()

    # ------------------------------------------------------------ loading
    def refresh(self):
        """Called when the page is shown: re-read the folder, then fetch details for new cards."""
        self._fill_entries()
        m = self.main
        if self._busy:
            return
        if m.index is None:
            self.grid.empty_text = "The XMage card database is still loading…"
            self.grid.set_groups([])
            return
        if not m.settings.images_dir:
            self.grid.empty_text = "Choose the XMage images folder in Settings first."
            self.grid.set_groups([])
            return
        self._busy = True
        self.note.setText("Reading your image folder…")
        images_dir, index = m.settings.images_dir, m.index

        def work(progress):
            return lib.scan_library(images_dir, index)

        def done(cards):
            self.all_cards = cards
            missing = self.meta.attach(cards)
            self.apply()
            if missing and not self.main._busy:
                self._fetch(missing)
            else:
                self._busy = False
                self.note.setText("")
                self.loaded.emit()

        def fail(e):
            self._busy = False
            self.note.setText(f"Could not read the folder: {e}")
        m.run(work, done, fail, on_progress=lambda *a: None)

    def _fetch(self, missing: list):
        m = self.main

        def work(progress):
            return self.meta.fetch(missing, m.client, progress)

        def prog(i, n, msg):
            self.note.setText(msg)

        def done(_):
            self._busy = False
            self.note.setText("")
            self.apply()
            self.loaded.emit()

        def fail(e):
            self._busy = False
            self.note.setText("Card details could not be loaded (offline?). Showing what is cached.")
            self.apply()
            self.loaded.emit()
        m.run(work, done, fail, on_progress=prog)

    # ------------------------------------------------------------ filter / group
    def apply(self):
        cards = self.all_cards
        mode = self.c_filter.currentText()
        entries = self._entries_cache
        if mode != "All cards":
            i = self.c_entry.currentIndex()
            chosen = entries if i <= 0 else entries[i - 1:i]
            cards = lib.filter_by_entries(cards, chosen)
        q = self.search.text().strip().lower()
        if q:
            cards = [c for c in cards if q in c.name.lower()]

        # for "Sections": which deck / import / card each card came from
        history = self.main.history.load("deck") + self.main.history.load("card")
        sets = []
        for k, e in enumerate(history):
            keys, names = lib.cards_of_entry(e)
            sets.append((k, e.get("name", "?").upper(), keys, names))

        def section_of(c):
            ck, nm = f"{c.set_code.upper()}|{c.number.lower()}", lib._norm(c.name)
            for k, name, keys, names in sets:
                if ck in keys or nm in names:
                    return (k, name)
            return (10 ** 6, "NOT IN YOUR HISTORY")

        groups = lib.group_cards(cards, self.c_group.currentText(), self.c_sort.currentText(),
                                 self.b_order.isChecked(), section_of)
        self.grid.empty_text = ("No cards match." if self.all_cards else
                                "No card images found in your XMage folder yet.\nImages inside ZIP files are not shown.")
        self.grid.set_groups(groups)
        n = len(cards)
        self.count.setText(f"{n:,} card{'s' if n != 1 else ''}".replace(",", " "))

    # ------------------------------------------------------------ card actions
    @staticmethod
    def scryfall_url(c) -> str:
        return f"https://scryfall.com/card/{c.set_code.lower()}/{quote(xmage_to_scryfall_number(c.number))}"

    def context_menu(self, card, pos):
        clip = QGuiApplication.clipboard()
        menu = styled_menu(self)
        a_big = menu.addAction("Show larger")
        a_mb = menu.addAction("Add to Maybeboard")
        menu.addSeparator()
        a_name = menu.addAction("Copy card name")
        a_path = menu.addAction("Copy image file path")
        menu.addSeparator()
        a_web = menu.addAction("Open on Scryfall")
        a_dir = menu.addAction("Open image folder")
        chosen = menu.exec(pos)
        if chosen is a_big:
            self.show_large(card)
        elif chosen is a_mb:
            self.main.editor_page.maybeboard_add(card.name, card.set_code, card.number)
        elif chosen is a_name:
            clip.setText(card.name)
        elif chosen is a_path:
            clip.setText(str(card.path))
        elif chosen is a_web:
            QDesktopServices.openUrl(QUrl(self.scryfall_url(card)))
        elif chosen is a_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(card.path).parent)))

    def show_large(self, card):
        """Double-click / "Show larger": the bare image over the window; again (or a click on it) hides it."""
        if card.path:
            self.main.card_overlay.toggle(card.path)

    def peek(self, card):
        """Middle button held: show the card, if the option is on."""
        if card is not None and card.path and self.main.settings.middle_peek:
            self.main.card_overlay.show_card(card.path)

    def unpeek(self):
        self.main.card_overlay.hide()
