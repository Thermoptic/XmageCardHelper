"""Deck Editor: the deck as a wall of cards on the left, a search of every card in XMage's database on the right."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QSlider, QSplitter, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ..services import card_search as cs
from ..services import deck_scanner as ds
from ..services import image_library as lib
from ..services.deck_parser import DeckEntry
from ..services.deck_writer import Deck, DeckCard, read_dck, write_dck
from ..services.xmage_directory import validate_images_dir
from . import colors as C
from .card_grid import CardGrid
from .database_page import GROUPS, _field
from .theme import confirm, notify, styled_menu
from .widgets import Combo

PICK_GROUPS = [g for g in GROUPS if g != "Sections"]
SIDEBOARD = "SIDEBOARD"
CURVE_MAX = 7


def _cost(c: str) -> str:
    return c.replace("{", "").replace("}", " ").strip()


@dataclass
class Tile:
    """What CardGrid needs to draw one card of the deck (path None = no image, drawn as a name plate)."""
    dkey: str
    side: bool
    name: str
    set_code: str
    number: str
    path: Path | None
    meta: dict = field(default_factory=dict)
    mtime: float = 0.0

    @property
    def key(self) -> str:
        return f"{self.dkey}#{'s' if self.side else 'm'}"

    @property
    def label(self) -> str:
        return f"{self.set_code} #{self.number}" if self.set_code else "no printing"


class Curve(QWidget):
    """Mana curve: how many cards cost 0, 1, 2 ... 7+ (lands left out)."""

    def __init__(self):
        super().__init__()
        self.values = [0] * (CURVE_MAX + 1)
        self.setFixedHeight(76)

    def set_values(self, v):
        self.values = v
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        n = len(self.values)
        top = max(self.values) or 1
        slot = w / n
        f = QFont(self.font())
        f.setPixelSize(11)
        p.setFont(f)
        for i, v in enumerate(self.values):
            bh = (h - 30) * v / top
            if v:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(C.ACCENT))
                p.drawRoundedRect(QRectF(i * slot + slot * 0.2, h - 18 - bh, slot * 0.6, bh), 3, 3)
                p.setPen(QColor(C.TEXT))
                p.drawText(QRectF(i * slot, h - 34 - bh, slot, 16), Qt.AlignCenter, str(v))
            p.setPen(QColor(C.MUTED))
            p.drawText(QRectF(i * slot, h - 16, slot, 16), Qt.AlignCenter, f"{i}+" if i == n - 1 else str(i))


class Preview(QLabel):
    """A card image that keeps its shape when the space changes."""

    def __init__(self):
        super().__init__()
        self.pm = None
        self.note = ""
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(160)
        self.setObjectName("muted")

    def show_path(self, path, note: str):
        self.pm = QPixmap(str(path)) if path else None
        if self.pm is not None and self.pm.isNull():
            self.pm = None
        self.note = note
        self._fit()

    def _fit(self):
        if self.pm is None:
            self.setPixmap(QPixmap())
            self.setText(self.note)
            return
        self.setText("")
        s = self.size()
        self.setPixmap(self.pm.scaled(max(s.width() - 4, 10), max(s.height() - 4, 10), Qt.KeepAspectRatio,
                                      Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()


class DeckEditorPage(QFrame):
    def __init__(self, main):
        super().__init__()
        self.setObjectName("colDeck")
        self.main = main
        self.deck = Deck()
        self.path = None
        self.dirty = False
        self.lib: dict = {}              # card key -> LibCard (cards you have images for)
        self.all_cards: list = []
        self.owned_names: set = set()
        self.last_dir = ""
        self.catalog: list = []
        self._catalog_for = None
        self.results: list = []
        self.cur = None                  # the search result shown in the preview
        self.sel_tile = None
        self._downloading = False

        self._build_left()
        self._build_right()
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(1)
        split.addWidget(self.left)
        split.addWidget(self.right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([780, 520])
        self.right.setMinimumWidth(430)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.addWidget(split)
        self._wire()
        self._sel_changed()
        self.refresh_deck()
        self.show_results()

    # ------------------------------------------------------------ building the two halves
    def _build_left(self):
        self.name = QLineEdit()
        self.name.setPlaceholderText("Deck name")
        self.name.setFixedHeight(40)
        self.b_new = QPushButton("New")
        self.b_open = QPushButton("Open .dck…")
        self.b_saveas = QPushButton("Save as…")
        self.b_save = QPushButton("Save")
        self.b_save.setObjectName("primary")
        fb = QHBoxLayout()
        fb.setSpacing(8)
        fb.addWidget(self.name, 1)
        for b in (self.b_new, self.b_open, self.b_saveas, self.b_save):
            b.setFixedHeight(40)
            fb.addWidget(b)
        self.file_lbl = QLabel("")
        self.file_lbl.setObjectName("muted")

        self.c_group = Combo()
        self.c_group.addItems(PICK_GROUPS)
        self.c_sort = Combo()
        self.c_sort.addItems(lib.SORTS)
        self.b_order = QPushButton("Ascending")
        self.b_order.setCheckable(True)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(90, 300)
        self.slider.setValue(150)
        for w in (self.c_group, self.c_sort, self.b_order, self.slider):
            w.setFixedHeight(40)
        self.b_order.setFixedWidth(120)
        bar = QFrame()
        bar.setObjectName("toolbar")
        g = QGridLayout(bar)
        g.setContentsMargins(16, 12, 16, 14)
        g.setHorizontalSpacing(16)
        sort_box = QWidget()
        sb = QHBoxLayout(sort_box)
        sb.setContentsMargins(0, 0, 0, 0)
        sb.setSpacing(8)
        sb.addWidget(self.c_sort, 1)
        sb.addWidget(self.b_order)
        g.addWidget(_field("GROUP BY", self.c_group), 0, 0)
        g.addWidget(_field("SORT BY", sort_box), 0, 1)
        g.addWidget(_field("CARD SIZE", self.slider), 0, 2)
        for i in range(3):
            g.setColumnStretch(i, 1)

        self.b_plus = QPushButton("+1")
        self.b_minus = QPushButton("−1")
        self.b_move = QPushButton("To sideboard")
        self.b_remove = QPushButton("Remove")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.sel_lbl = QLabel("")
        self.sel_lbl.setObjectName("muted")
        row.addWidget(self.sel_lbl, 1)
        for b in (self.b_plus, self.b_minus, self.b_move, self.b_remove):
            b.setFixedHeight(36)
            row.addWidget(b)

        self.grid = CardGrid()
        self.grid.tile_w = 150
        self.grid.empty_text = "The deck is empty.\nSearch for cards on the right and add them."
        self.stats = QLabel("")
        self.stats.setObjectName("muted")
        self.curve = Curve()

        self.left = QWidget()
        ll = QVBoxLayout(self.left)
        ll.setContentsMargins(0, 0, 12, 0)
        ll.setSpacing(10)
        t = QLabel("DECK")
        t.setObjectName("section")
        ll.addWidget(t)
        ll.addLayout(fb)
        ll.addWidget(self.file_lbl)
        ll.addWidget(bar)
        ll.addLayout(row)
        ll.addWidget(self.grid, 1)
        ll.addWidget(self.stats)
        ll.addWidget(self.curve)

    def _build_right(self):
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search all cards by name…")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedHeight(40)
        self.f_color = Combo()
        self.f_color.addItems(["Any"] + cs.COLORS)
        self.f_type = Combo()
        self.f_type.addItems(["Any"] + cs.TYPES)
        self.f_mv = Combo()
        self.f_mv.addItems(["Any"] + [str(i) for i in range(7)] + ["7+"])
        self.f_rarity = Combo()
        self.f_rarity.addItems(["Any"] + cs.RARITIES)
        for w in (self.f_color, self.f_type, self.f_mv, self.f_rarity):
            w.setFixedHeight(38)
        self.cb_owned = QCheckBox("Only cards I have images for")
        bar = QFrame()
        bar.setObjectName("toolbar")
        g = QGridLayout(bar)
        g.setContentsMargins(16, 12, 16, 14)
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(10)
        g.addWidget(self.search, 0, 0, 1, 4)
        g.addWidget(_field("COLOR", self.f_color), 1, 0)
        g.addWidget(_field("TYPE", self.f_type), 1, 1)
        g.addWidget(_field("MANA VALUE", self.f_mv), 1, 2)
        g.addWidget(_field("RARITY", self.f_rarity), 1, 3)
        g.addWidget(self.cb_owned, 2, 0, 1, 4)
        for i in range(4):
            g.setColumnStretch(i, 1)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["CARD", "COST", "TYPE", "SETS"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(32)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(False)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setFocusPolicy(Qt.StrongFocus)
        h = self.table.horizontalHeader()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(0, h.ResizeMode.Stretch)
        h.setSectionResizeMode(1, h.ResizeMode.Fixed)
        h.setSectionResizeMode(2, h.ResizeMode.Fixed)
        h.setSectionResizeMode(3, h.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 90)
        self.table.setColumnWidth(2, 170)
        self.table.setColumnWidth(3, 60)
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideRight)
        self.res_note = QLabel("")
        self.res_note.setObjectName("muted")

        self.preview = Preview()
        self.p_name = QLabel("")
        self.p_name.setStyleSheet("font-weight: 700; font-size: 11pt;")
        self.p_info = QLabel("")
        self.p_info.setObjectName("muted")
        self.p_info.setWordWrap(True)
        self.c_print = Combo()
        self.c_print.setFixedHeight(38)
        self.b_dl = QPushButton("Download Card")
        self.b_dl.setMinimumWidth(180)
        self.b_add = QPushButton("Add to deck")
        self.b_add.setObjectName("primary")
        self.b_addsb = QPushButton("Add to sideboard")
        for b in (self.b_dl, self.b_add, self.b_addsb):
            b.setFixedHeight(38)
        row2 = QHBoxLayout()
        row2.setSpacing(8)
        row2.addWidget(self.b_add)
        row2.addWidget(self.b_addsb)

        self.right = QWidget()
        rl = QVBoxLayout(self.right)
        rl.setContentsMargins(12, 0, 0, 0)
        rl.setSpacing(10)
        t = QLabel("SEARCH ALL CARDS")
        t.setObjectName("section")
        h1 = QHBoxLayout()
        h1.addWidget(t)
        h1.addStretch()
        h1.addWidget(self.res_note)
        rl.addLayout(h1)
        rl.addWidget(bar)
        rl.addWidget(self.table, 5)
        rl.addWidget(self.p_name)
        rl.addWidget(self.p_info)
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(10)
        bl.addWidget(self.preview, 1)
        bl.addWidget(self.b_dl, 0, Qt.AlignHCenter)      # shown only while the printing has no image
        rl.addWidget(box, 6)
        rl.addWidget(_field("PRINTING", self.c_print))
        rl.addLayout(row2)

    def _wire(self):
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(150)
        self._search_timer.timeout.connect(self.show_results)
        for s in (self.search.textChanged, self.f_color.currentIndexChanged, self.f_type.currentIndexChanged,
                  self.f_mv.currentIndexChanged, self.f_rarity.currentIndexChanged, self.cb_owned.toggled):
            s.connect(lambda *_: self._search_timer.start())
        self.table.itemSelectionChanged.connect(self._result_selected)
        self.table.itemDoubleClicked.connect(lambda *_: self.add_result(False))
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.result_menu)
        self.c_print.currentIndexChanged.connect(lambda *_: self._show_preview())
        self.b_add.clicked.connect(lambda: self.add_result(False))
        self.b_addsb.clicked.connect(lambda: self.add_result(True))
        self.b_dl.clicked.connect(self.download_art)

        self._regroup = QTimer(self)
        self._regroup.setSingleShot(True)
        self._regroup.setInterval(100)
        self._regroup.timeout.connect(self.refresh_deck)
        self.c_group.currentIndexChanged.connect(lambda *_: self._regroup.start())
        self.c_sort.currentIndexChanged.connect(lambda *_: self._regroup.start())
        self.b_order.toggled.connect(self._order)
        self.slider.valueChanged.connect(self.grid.set_tile_width)
        self.grid.selected.connect(self._tile_selected)
        self.grid.activated.connect(lambda t: self.main.database_page.show_large(t) if t.path else None)
        self.grid.context.connect(self.deck_menu)
        self.name.textChanged.connect(self._name_edited)
        self.b_new.clicked.connect(self.new_deck)
        self.b_open.clicked.connect(self.open_deck)
        self.b_save.clicked.connect(lambda: self.save(False))
        self.b_saveas.clicked.connect(lambda: self.save(True))
        self.b_plus.clicked.connect(lambda: self.change(+1))
        self.b_minus.clicked.connect(lambda: self.change(-1))
        self.b_move.clicked.connect(self.move_selected)
        self.b_remove.clicked.connect(self.remove_selected)
        self.main.database_page.loaded.connect(self._library_loaded)

    # ------------------------------------------------------------ settings
    def load_prefs(self, s):
        self.slider.setValue(max(90, min(300, s.ed_tile)))
        self.grid.tile_w = self.slider.value()
        if s.ed_group in PICK_GROUPS:
            self.c_group.setCurrentText(s.ed_group)
        self.last_dir = s.ed_dir

    def store_prefs(self, s):
        s.ed_tile, s.ed_group, s.ed_dir = self.slider.value(), self.c_group.currentText(), self.last_dir

    def _order(self, on: bool):
        self.b_order.setText("Descending" if on else "Ascending")
        self._regroup.start()

    # ------------------------------------------------------------ the data
    def refresh(self):
        """Page shown: read your image folder (Database does it) and build the card catalog once."""
        m = self.main
        if m.index is not None and self._catalog_for is not m.index:
            self.catalog = cs.build_catalog(m.index)
            self._catalog_for = m.index
            self.show_results()
        db = m.database_page
        if db.all_cards and not db._busy:
            self._library_loaded()
        else:
            db.refresh()

    def _library_loaded(self):
        self.all_cards = self.main.database_page.all_cards
        self.lib = {c.key: c for c in self.all_cards}
        self.owned_names = {lib._norm(c.name) for c in self.all_cards}
        self.refresh_deck()
        self._result_selected()

    def _meta_for(self, dc: DeckCard) -> dict:
        """Details of a deck card: Scryfall data when you have the card, else XMage's own database."""
        c = self.lib.get(dc.key)
        if c is not None and c.meta and not c.meta.get("unknown"):
            return c.meta
        idx = self.main.index
        x = None
        if idx is not None:
            rows = idx.lookup(dc.set_code, dc.number) if dc.set_code else []
            x = next((r for r in rows if r.name == dc.name), None) or (idx.by_name(dc.name) or [None])[0]
        if x is None:
            return {}
        tl = " ".join(v for v in (x.supertypes, x.types) if v) + (f" — {x.subtypes}" if x.subtypes else "")
        return {"type_line": tl, "colors": list(x.colors), "color_identity": list(x.colors), "cmc": x.mana_value,
                "rarity": x.rarity.lower(), "artist": "", "set_name": x.set_code, "released_at": ""}

    # ------------------------------------------------------------ the search (right side)
    def show_results(self):
        if not self.catalog:
            self.res_note.setText("XMage card database not loaded yet" if self.main.index is None else "")
            self.table.setRowCount(0)
            return
        owned = self.owned_names if self.cb_owned.isChecked() else None
        res, total = cs.search(self.catalog, self.search.text(), self.f_color.currentText(),
                               self.f_type.currentText(), self.f_mv.currentText(), self.f_rarity.currentText(), owned)
        self.results = res
        t = self.table
        t.setUpdatesEnabled(False)
        t.setRowCount(len(res))
        for i, e in enumerate(res):
            vals = [e.name, _cost(e.head.mana_cost), e.type_line, str(len(e.printings))]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if j:
                    it.setForeground(QColor(C.MUTED))
                t.setItem(i, j, it)
        t.setUpdatesEnabled(True)
        shown = f"{total:,}".replace(",", " ")
        self.res_note.setText(f"{shown} cards" + (f" (showing the first {len(res)})" if total > len(res) else ""))
        if res:
            t.selectRow(0)
        self._result_selected()           # selectRow does not fire when row 0 was already selected

    def _result_selected(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        self.cur = self.results[rows[0].row()] if rows and rows[0].row() < len(self.results) else None
        self.c_print.blockSignals(True)
        self.c_print.clear()
        if self.cur:
            def have(p):
                return f"{p.set_code}|{p.card_number.lower()}" in self.lib
            for p in sorted(self.cur.printings, key=lambda p: (not have(p), p.set_code, p.card_number)):
                self.c_print.addItem(f"{p.set_code}  #{p.card_number}" + ("   \u00b7  have image" if have(p) else ""), p)
        self.c_print.blockSignals(False)
        self._show_preview()

    def _printing(self):
        return self.c_print.currentData() if self.cur else None

    def _show_preview(self):
        e, p = self.cur, self._printing()
        on = e is not None and p is not None
        self.b_add.setEnabled(on)
        self.b_addsb.setEnabled(on)
        if not on:
            self.p_name.setText("")
            self.p_info.setText("")
            self.preview.show_path(None, "Select a card in the list")
            self.b_dl.setVisible(False)
            return
        self.p_name.setText(f"{e.name}   {_cost(e.head.mana_cost)}".rstrip())
        self.p_info.setText("   ·   ".join(x for x in (e.type_line, e.head.rarity) if x))
        card = self.lib.get(f"{p.set_code}|{p.card_number.lower()}")
        if card is not None:
            self.preview.show_path(card.path, "")
            self.b_dl.setVisible(False)
        else:
            self.preview.show_path(None, "No image for this printing yet")
            self.b_dl.setVisible(True)
            self.b_dl.setEnabled(not self._downloading)
            self.b_dl.setText("Downloading…" if self._downloading else "Download Card")

    def add_result(self, side: bool):
        p = self._printing()
        if self.cur is None or p is None:
            return
        self.deck.add(self.cur.name, p.set_code, p.card_number, 1, side)
        self._touch()

    def result_menu(self, pos):
        it = self.table.itemAt(pos)
        if it is None:
            return
        self.table.selectRow(it.row())
        self._result_selected()
        p = self._printing()
        if self.cur is None or p is None:
            return
        menu = styled_menu(self)
        a_add = menu.addAction("Add to deck")
        a_sb = menu.addAction("Add to sideboard")
        a_dl = None
        if f"{p.set_code}|{p.card_number.lower()}" not in self.lib:
            menu.addSeparator()
            a_dl = menu.addAction("Download Card")
        ch = menu.exec(self.table.viewport().mapToGlobal(pos))
        if ch is a_add:
            self.add_result(False)
        elif ch is a_sb:
            self.add_result(True)
        elif a_dl is not None and ch is a_dl:
            self.download_art()

    def download_art(self, name=None, set_code=None, number=None):
        """Download the image of the selected search result, or of the given printing (a card in the deck)."""
        p, m = self._printing(), self.main
        if name is None:
            if p is None or self.cur is None:
                return
            name, set_code, number = self.cur.name, p.set_code, p.card_number
        if self._downloading:
            return
        if not validate_images_dir(m.settings.images_dir).ok:
            notify(self, "Download Card", "Choose the XMage images folder in Settings first.")
            return
        images_dir, quality = Path(m.settings.images_dir), m.settings.quality
        self._downloading = True
        self._show_preview()
        m.set_busy(True)
        m.say(f"Downloading {name}…")

        def work(progress):
            items = ds.scan([DeckEntry(1, name, set_code, number)], m.index, images_dir, m.client, quality)
            return ds.download_missing(items, images_dir, m.client)

        def done(res):
            self._downloading = False
            m.set_busy(False)
            if res["failed"]:
                m.say("Failed: " + "; ".join(x for _, x in res["failed"][:3]), C.BAD)
            else:
                m.say(f"Saved {len(res['saved'])} file(s) for {name}.", C.OK)
            m.refresh_dir_status()
            m.database_page.refresh()           # re-reads the folder; _library_loaded then updates the preview
            self._show_preview()

        def fail(e):
            self._downloading = False
            m.set_busy(False)
            m.say(f"Download failed: {e}", C.BAD)
            self._show_preview()
        m.run(work, done, fail, on_progress=lambda i, n, msg: None)

    def download_tile(self, t):
        set_code, number = t.set_code, t.number
        if not (set_code and number):                     # a card without a printing: pick one from XMage's database
            got = self._resolver()(t.name)
            if not got:
                notify(self, "Download Card", f"No printing of {t.name} was found in the XMage card database.")
                return
            set_code, number = got
        self.download_art(t.name, set_code, number)

    # ------------------------------------------------------------ editing the deck
    def _touch(self):
        self.dirty = True
        self.refresh_deck()

    def change(self, d: int):
        t = self.sel_tile
        if t is not None:
            self.deck.add(t.name, t.set_code, t.number, d, t.side)
            self._touch()

    def move_selected(self):
        t = self.sel_tile
        if t is not None:
            self.deck.move(t.dkey, not t.side, 1)
            self._touch()

    def remove_selected(self):
        t = self.sel_tile
        if t is not None:
            self.deck.remove(t.dkey, t.side)
            self._touch()

    def _tile_selected(self, t):
        self.sel_tile = t
        self._sel_changed()

    def _sel_changed(self):
        t = self.sel_tile
        for b in (self.b_plus, self.b_minus, self.b_move, self.b_remove):
            b.setEnabled(t is not None)
        self.b_move.setText("To main deck" if (t and t.side) else "To sideboard")
        self.sel_lbl.setText(f"{t.name}  ·  {t.label}" if t else "Click a card in the deck to change it")

    def keyPressEvent(self, e):
        if self.grid.hasFocus() or self.grid.viewport().hasFocus():
            k = e.key()
            if k in (Qt.Key_Plus, Qt.Key_Equal):
                return self.change(+1)
            if k in (Qt.Key_Minus, Qt.Key_Underscore):
                return self.change(-1)
            if k == Qt.Key_Delete:
                return self.remove_selected()
        super().keyPressEvent(e)

    # ------------------------------------------------------------ the deck wall (left side)
    def _tiles(self):
        main, side = [], []
        for dc in self.deck.cards:
            card = self.lib.get(dc.key)
            for n, lst, is_side in ((dc.main, main, False), (dc.side, side, True)):
                if n:
                    lst.append((Tile(dc.key, is_side, dc.name, dc.set_code, dc.number,
                                     card.path if card else None, self._meta_for(dc),
                                     card.mtime if card else 0.0), n))
        return main, side

    def refresh_deck(self):
        main, side = self._tiles()
        keep = self.sel_tile.key if self.sel_tile else None
        groups = lib.group_cards([t for t, _ in main], self.c_group.currentText(), self.c_sort.currentText(),
                                 self.b_order.isChecked())
        if side:
            groups.append((SIDEBOARD, sorted([t for t, _ in side], key=lambda t: t.name.lower())))
        self.grid.counts = {t.key: n for t, n in main + side}
        self.grid.sel = next((t for _, items in groups for t in items if t.key == keep), None)
        self.sel_tile = self.grid.sel
        self.grid.set_groups(groups)
        self._sel_changed()
        self._stats(main)
        self._title()

    def _stats(self, main):
        curve = [0] * (CURVE_MAX + 1)
        colors = set()
        for t, n in main:
            colors.update(t.meta.get("color_identity") or [])
            if "Land" in (t.meta.get("type_line") or ""):
                continue
            curve[min(int(t.meta.get("cmc") or 0), CURVE_MAX)] += n
        self.curve.set_values(curve)
        ci = "".join(x for x in "WUBRG" if x in colors) or "-"
        miss = sum(dc.main + dc.side for dc in self.deck.cards if dc.key not in self.lib)
        extra = f"   ·   {miss} without image" if miss else ""
        self.stats.setText(f"Main deck {self.deck.main_count}   ·   Sideboard {self.deck.side_count}"
                           f"   ·   Colors {ci}{extra}")

    def _name_edited(self, text: str):
        if text != self.deck.name:
            self.deck.name = text
            self.dirty = True
            self._title()

    def _title(self):
        where = str(self.path) if self.path else "New deck (not saved)"
        self.file_lbl.setText(where + ("   • unsaved changes" if self.dirty else ""))

    def deck_menu(self, t, pos):
        self.sel_tile = t
        self._sel_changed()
        menu = styled_menu(self)
        a_p = menu.addAction("Add one")
        a_m = menu.addAction("Remove one")
        a_mv = menu.addAction("Move one to main deck" if t.side else "Move one to sideboard")
        a_rm = menu.addAction("Remove all")
        menu.addSeparator()
        a_big = menu.addAction("Show larger") if t.path else None
        a_dl = menu.addAction("Download Card") if t.path is None else None
        a_nm = menu.addAction("Copy card name")
        ch = menu.exec(pos)
        if ch is a_p:
            self.change(+1)
        elif ch is a_m:
            self.change(-1)
        elif ch is a_mv:
            self.move_selected()
        elif ch is a_rm:
            self.remove_selected()
        elif a_dl is not None and ch is a_dl:
            self.download_tile(t)
        elif a_big is not None and ch is a_big:
            self.main.database_page.show_large(t)
        elif ch is a_nm:
            QGuiApplication.clipboard().setText(t.name)

    # ------------------------------------------------------------ files
    def _start_dir(self) -> str:
        if self.last_dir and Path(self.last_dir).is_dir():
            return self.last_dir
        cd = self.main.settings.client_dir
        if cd:
            for p in (Path(cd).parent / "decks", Path(cd) / "decks", Path(cd).parent):
                if p.is_dir():
                    return str(p)
        return str(Path.home())

    def ask_discard(self) -> bool:
        """True when it is fine to throw away the deck in the editor."""
        if not self.dirty or not self.deck.cards:
            return True
        return confirm(self, "Unsaved changes", "The deck has unsaved changes. Discard them?")

    def new_deck(self):
        if self.ask_discard():
            self._load(Deck(), None)

    def open_deck(self):
        if not self.ask_discard():
            return
        f, _ = QFileDialog.getOpenFileName(self, "Open deck", self._start_dir(), "XMage decks (*.dck);;All files (*)")
        if f:
            self.open_path(Path(f))

    def open_path(self, path: Path):
        try:
            deck = read_dck(path)
        except OSError as e:
            notify(self, "Open deck", f"Could not read the file:\n{e}")
            return
        if not deck.name:
            deck.name = path.stem
        self.last_dir = str(path.parent)
        self._load(deck, path)

    def _load(self, deck: Deck, path):
        self.deck, self.path = deck, path
        self.sel_tile = None
        self.name.blockSignals(True)
        self.name.setText(deck.name)
        self.name.blockSignals(False)
        self.dirty = False
        self.refresh_deck()

    def _resolver(self):
        have = {}
        for c in self.all_cards:
            have.setdefault(lib._norm(c.name), c)
        idx = self.main.index

        def resolve(name: str):
            c = have.get(lib._norm(name))
            if c:
                return c.set_code, c.number
            if idx is not None:
                for x in idx.by_name(name):
                    if not x.night_card and not x.split_half:
                        return x.set_code, x.card_number
            return None
        return resolve

    def save(self, save_as: bool):
        if not self.deck.cards:
            notify(self, "Save deck", "The deck is empty.")
            return
        path = self.path
        if save_as or path is None:
            base = (self.deck.name.strip() or "deck").replace("/", "-").replace("\\", "-")
            f, _ = QFileDialog.getSaveFileName(self, "Save deck", str(Path(self._start_dir()) / f"{base}.dck"),
                                               "XMage decks (*.dck)")
            if not f:
                return
            path = Path(f)
            if path.suffix.lower() != ".dck":
                path = path.with_suffix(".dck")
        bad = self.deck.resolve(self._resolver())
        if bad:
            names = "\n".join(f"  {c.name}" for c in bad[:12])
            notify(self, "Save deck", "XMage ignores cards without a set and number, and these could not be found in "
                                      f"the XMage card database:\n\n{names}\n\nRemove or replace them and save again.")
            self.refresh_deck()
            return
        try:
            write_dck(path, self.deck)
        except OSError as e:
            notify(self, "Save deck", f"Could not write the file:\n{e}")
            return
        self.path = path
        self.last_dir = str(path.parent)
        self.dirty = False
        try:
            self.main.history.add(self.deck.name.strip() or path.stem, str(path), self.deck.to_text(), 0,
                                  self.deck.main_count + self.deck.side_count)
            if self.main.stack.currentWidget() is self.main.history_page:
                self.main.history_page.refresh()
        except Exception:  # noqa: BLE001 - history is a convenience
            pass
        self.refresh_deck()
        self.main.say(f"Saved {path.name}", C.OK)
