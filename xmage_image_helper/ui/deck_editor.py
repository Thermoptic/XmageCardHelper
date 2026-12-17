"""Deck Editor: the deck as a wall of cards on the left, a search of every card in XMage's database on the right."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QSlider, QSplitter, QTableWidget, QTableWidgetItem,
                               QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ..services import card_search as cs
from ..services import deck_scanner as ds
from ..services import image_library as lib
from ..services.deck_parser import DeckEntry
from ..services.deck_writer import Deck, DeckCard, read_dck, write_dck
from ..services.xmage_directory import validate_images_dir
from . import colors as C
from .icons import imports_icon, maybe_icon, search_icon
from .imports_panel import ImportsPanel
from .maybeboard_panel import MaybePanel
from ..services.maybeboard import Maybeboard
from ..config.paths import app_data_dir
from .card_grid import CUSTOM, DEFAULT_VIEW, VIEWS, CardGrid
from .database_page import GROUPS, _field
from .theme import confirm, notify, styled_menu
from .widgets import Combo

PICK_GROUPS = [g for g in GROUPS if g != "Sections"]
SIDEBOARD = "SIDEBOARD"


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
    cost: str = ""

    @property
    def key(self) -> str:
        return f"{self.dkey}#{'s' if self.side else 'm'}"

    @property
    def label(self) -> str:
        return f"{self.set_code} #{self.number}" if self.set_code else "no printing"


XMAGE_SORT = {"Mana Value": "CMC", "Type": "CARD_TYPE", "Color": "COLOR"}   # our grouping -> XMage's sort mode


class Preview(QLabel):
    """A card image that keeps its shape when the space changes."""

    def __init__(self):
        super().__init__()
        self.pm = None
        self.note = ""
        self.card_getter = None              # () -> card dict; set, the image can be dragged into the deck
        self._press = None
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(160)
        self.setObjectName("muted")

    def show_path(self, path, note: str):
        self.pm = QPixmap(str(path)) if path else None
        if self.pm is not None and self.pm.isNull():
            self.pm = None
        self.note = note
        self._fit()

    def mousePressEvent(self, e):
        self._press = e.position().toPoint() if e.button() == Qt.LeftButton and self.pm is not None else None
        if e.button() == Qt.MiddleButton:
            self._overlay(True)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if (self._press is not None and self.card_getter and (e.buttons() & Qt.LeftButton)
                and (e.position().toPoint() - self._press).manhattanLength() > 10):
            card = self.card_getter()
            self._press = None
            if card:
                import json
                from PySide6.QtCore import QMimeData
                from PySide6.QtGui import QDrag
                md = QMimeData()
                md.setData("application/x-xmage-helper-card", json.dumps(card).encode("utf-8"))
                md.setText(card["name"])
                drag = QDrag(self)
                drag.setMimeData(md)
                thumb = self.pm.scaledToWidth(120, Qt.SmoothTransformation)
                drag.setPixmap(thumb)
                drag.setHotSpot(thumb.rect().center())
                drag.exec(Qt.CopyAction)
                return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._press = None
        if e.button() == Qt.MiddleButton:
            self._overlay(False)
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton and self.pm is not None:
            ov = getattr(self.window(), "card_overlay", None)
            if ov is not None:
                ov.toggle(self.pm)

    def _overlay(self, show: bool):
        win = self.window()
        ov = getattr(win, "card_overlay", None)
        if ov is None:
            return
        if show:
            if self.pm is not None and win.settings.middle_peek:
                ov.show_card(self.pm)
        else:
            ov.hide()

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

        self.maybeboard = Maybeboard(app_data_dir() / "maybeboard.json")
        self._build_left()
        self._build_right()
        self.split = split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        split.setHandleWidth(1)
        split.addWidget(self.left)
        split.addWidget(self.right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([780, 520])
        self.right.setMinimumWidth(430)
        self._open_sizes = [780, 520]       # the widths to come back to when the search panel is opened again
        self._search_open = True
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(240)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._anim_step)
        self._anim.finished.connect(self._anim_done)
        # icon rail on the right edge of the window: one button that folds the search panel in and out
        self.rail = QFrame()
        self.rail.setObjectName("rail")
        self.rail.setFixedWidth(49)       # 1px border + 48px, the same width as the window buttons above, so the icons line up with the close button
        rl_ = QVBoxLayout(self.rail)
        rl_.setContentsMargins(4, 14, 4, 14)
        self.b_search = QToolButton()
        self.b_search.setObjectName("railbtn")
        self.b_search.setCheckable(True)
        self.b_search.setChecked(True)
        self.b_search.setFixedSize(40, 40)
        self.b_search.setIconSize(QSize(22, 22))
        self.b_search.setToolTip("Search cards")
        self.b_search.setCursor(Qt.PointingHandCursor)
        self.b_search.clicked.connect(lambda _on: self.rail_toggle(0))
        rl_.addWidget(self.b_search)
        self.b_maybe = QToolButton()
        self.b_maybe.setObjectName("railbtn")
        self.b_maybe.setCheckable(True)
        self.b_maybe.setFixedSize(40, 40)
        self.b_maybe.setIconSize(QSize(22, 22))
        self.b_maybe.setToolTip("Maybeboard")
        self.b_maybe.setCursor(Qt.PointingHandCursor)
        self.b_maybe.clicked.connect(lambda _on: self.rail_toggle(1))
        rl_.addWidget(self.b_maybe)
        self.b_imports = QToolButton()
        self.b_imports.setObjectName("railbtn")
        self.b_imports.setCheckable(True)
        self.b_imports.setFixedSize(40, 40)
        self.b_imports.setIconSize(QSize(22, 22))
        self.b_imports.setToolTip("Imports")
        self.b_imports.setCursor(Qt.PointingHandCursor)
        self.b_imports.clicked.connect(lambda _on: self.rail_toggle(2))
        rl_.addWidget(self.b_imports)
        rl_.addStretch()
        self.restyle()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(split, 1)
        lay.addWidget(self.rail)
        split.setContentsMargins(0, 14, 14, 14)
        self._wire()
        self._sel_changed()
        self.refresh_deck()
        self.show_results()

    # ------------------------------------------------------------ building the two halves
    def _build_left(self):
        self.name = QLineEdit()
        self.name.setReadOnly(True)                      # shows the .dck file; the deck's name is the file's name
        self.name.setPlaceholderText("New deck (not saved)")
        self.name.setFixedHeight(36)
        self.b_new = QPushButton("New")
        self.b_open = QPushButton("Open .dck…")
        self.b_saveas = QPushButton("Save as…")
        self.b_save = QPushButton("Save")
        self.b_save.setObjectName("primary")
        fb = QHBoxLayout()
        fb.setSpacing(8)
        fb.addWidget(self.name, 1)
        for b in (self.b_new, self.b_open, self.b_saveas, self.b_save):
            b.setFixedHeight(36)
            fb.addWidget(b)
        self.b_dlall = QPushButton("Download Cards")
        self.b_dlall.setToolTip("Download the images of every card in this deck that you do not have yet")
        self.b_refresh = QPushButton("Refresh")
        self.b_refresh.setToolTip("Read the images in your XMage folder again")

        self.c_view = Combo()
        self.c_view.addItems(VIEWS)
        self.c_view.setCurrentText(DEFAULT_VIEW)
        self.c_group = Combo()
        self.c_group.addItems(PICK_GROUPS)
        self.c_sort = Combo()
        self.c_sort.addItems(lib.SORTS)
        self.b_order = QPushButton("Asc")
        self.b_order.setCheckable(True)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(90, 300)
        self.slider.setValue(150)
        for w in (self.c_view, self.c_group, self.c_sort, self.b_order, self.slider):
            w.setFixedHeight(34)
        self.b_order.setFixedWidth(64)
        self.slider.setMinimumWidth(80)
        bar = QFrame()
        bar.setObjectName("toolbar")
        g = QGridLayout(bar)
        g.setContentsMargins(12, 8, 12, 10)
        g.setHorizontalSpacing(10)
        sort_box = QWidget()
        sb = QHBoxLayout(sort_box)
        sb.setContentsMargins(0, 0, 0, 0)
        sb.setSpacing(8)
        sb.addWidget(self.c_sort, 1)
        sb.addWidget(self.b_order)
        g.addWidget(_field("VIEW", self.c_view), 0, 0)
        g.addWidget(_field("GROUP BY", self.c_group), 0, 1)
        g.addWidget(_field("SORT BY", sort_box), 0, 2)
        g.addWidget(_field("CARD SIZE", self.slider), 0, 3)
        for i, st in enumerate((3, 3, 4, 3)):
            g.setColumnStretch(i, st)

        self.cb_sep = QCheckBox("Separate creatures")
        self.cb_sep.setToolTip("Creatures in a row of their own on top, all other cards in a row below")
        self.b_plus = QPushButton("+1")
        self.b_minus = QPushButton("−1")
        self.b_move = QPushButton("To sideboard")
        self.b_remove = QPushButton("Remove")
        row = QHBoxLayout()
        row.setSpacing(8)
        self.sel_lbl = QLabel("")
        self.sel_lbl.setObjectName("muted")
        self.sel_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)   # a long name never widens the row
        row.addWidget(self.cb_sep)
        row.addSpacing(6)
        row.addWidget(self.sel_lbl, 1)
        for b in (self.b_plus, self.b_minus, self.b_move, self.b_remove):
            b.setFixedHeight(32)
            row.addWidget(b)
        row.addSpacing(10)
        for b in (self.b_dlall, self.b_refresh):
            b.setFixedHeight(32)
            row.addWidget(b)

        self.grid = CardGrid()
        self.grid.tile_w = 150
        self.grid.drop_request.connect(self._dropped)
        self.grid.external_drop.connect(self._external_drop)
        self.grid.ext_factory = self._ghost_tile
        self.grid.empty_text = "The deck is empty.\nSearch for cards on the right and add them."
        self.stats = QLabel("")
        self.stats.setObjectName("muted")

        self.left = QWidget()
        ll = QVBoxLayout(self.left)
        ll.setContentsMargins(0, 0, 12, 0)
        ll.setSpacing(8)
        ll.addLayout(fb)
        ll.addWidget(bar)
        ll.addLayout(row)
        ll.addWidget(self.grid, 1)
        ll.addWidget(self.stats)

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
        self.preview.card_getter = self._search_card
        self.preview.setCursor(Qt.OpenHandCursor)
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

        self.search_page = QWidget()
        rl = QVBoxLayout(self.search_page)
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

        self.maybe = MaybePanel(self.maybeboard, Preview, self._maybe_path)
        self.maybe.add_to_deck.connect(self._maybe_add)
        self.maybe.download.connect(lambda c: self.download_art(c["name"], c["set"], c["number"]))
        self.right = QStackedWidget()               # the page behind the magnifier / maybeboard buttons
        self.right.addWidget(self.search_page)
        self.right.addWidget(self.maybe)
        self.imports = ImportsPanel(self.main.history, Preview, self._maybe_path)
        self.imports.add_to_deck.connect(self._maybe_add)
        self.imports.download.connect(lambda c: self.download_art(c["name"], c["set"], c["number"]))
        self.right.addWidget(self.imports)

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
        self.b_dlall.clicked.connect(self.download_missing)
        self.b_refresh.clicked.connect(self.reread_images)

        self._regroup = QTimer(self)
        self._regroup.setSingleShot(True)
        self._regroup.setInterval(100)
        self._regroup.timeout.connect(self.refresh_deck)
        self.c_view.currentIndexChanged.connect(lambda *_: self._view_changed())
        self.c_group.currentIndexChanged.connect(lambda *_: self._regroup.start())
        self.c_sort.currentIndexChanged.connect(lambda *_: self._regroup.start())
        self.b_order.toggled.connect(self._order)
        self.cb_sep.toggled.connect(lambda _on: self.refresh_deck())
        self.grid.custom_request.connect(self._to_custom)
        self.slider.valueChanged.connect(self.grid.set_tile_width)
        self.grid.selected.connect(self._tile_selected)
        self.grid.activated.connect(lambda t: self.main.database_page.show_large(t) if t.path else None)
        self.grid.peek.connect(self.main.database_page.peek)
        self.grid.unpeek.connect(self.main.database_page.unpeek)
        self.grid.context.connect(self.deck_menu)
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
        if s.ed_view in VIEWS:
            self.c_view.setCurrentText(s.ed_view)
            self._view_changed()
        if s.ed_sort in lib.SORTS:
            self.c_sort.setCurrentText(s.ed_sort)
        self.b_order.setChecked(s.ed_desc)
        self.cb_sep.setChecked(s.ed_sep)
        if len(s.ed_split) == 2 and all(isinstance(x, int) and x > 0 for x in s.ed_split):
            self._open_sizes = list(s.ed_split)
            self.split.setSizes(s.ed_split)
        self.right.setCurrentIndex(s.ed_side if s.ed_side in (0, 1, 2) else 0)
        if not s.ed_search_open:
            self.set_search_open(False, animate=False)
        self.last_dir = s.ed_dir

    def store_prefs(self, s):
        s.ed_tile, s.ed_group, s.ed_dir = self.slider.value(), self.c_group.currentText(), self.last_dir
        s.ed_view = self.c_view.currentText()
        s.ed_sort, s.ed_desc = self.c_sort.currentText(), self.b_order.isChecked()
        sizes = self.split.sizes()
        s.ed_split = [int(x) for x in (sizes if self._search_open and sizes[1] > 0 else self._open_sizes)]
        s.ed_search_open = self._search_open
        s.ed_sep = self.cb_sep.isChecked()
        s.ed_side = self.right.currentIndex()

    def restyle(self):
        self.b_search.setIcon(search_icon(C.ACCENT_TEXT, 22))
        self.b_maybe.setIcon(maybe_icon(C.ACCENT_TEXT, 22))
        self.b_imports.setIcon(imports_icon(C.ACCENT_TEXT, 22))

    def rail_toggle(self, page: int):
        """A rail button: open its page, switch to it, or fold the panel in when it is already showing."""
        if self._search_open and self.right.currentIndex() == page:
            self.set_search_open(False)
            return
        self.right.setCurrentIndex(page)
        if page == 1:
            self.maybe.reload()
        elif page == 2:
            self.imports.reload()
        self.set_search_open(True)

    def _sync_rail(self):
        self.b_search.setChecked(self._search_open and self.right.currentIndex() == 0)
        self.b_maybe.setChecked(self._search_open and self.right.currentIndex() == 1)
        self.b_imports.setChecked(self._search_open and self.right.currentIndex() == 2)

    def set_search_open(self, on: bool, animate: bool = True):
        """Fold the right panel in (to the rail) or out, with a slide."""
        self._anim.stop()
        sizes = self.split.sizes()
        total = max(sum(sizes), 1)
        if on == self._search_open:
            self._sync_rail()
            return
        if on:
            start = 0 if self.right.isHidden() else sizes[1]
            self.right.setMinimumWidth(0)
            self.right.show()
            end = max(self._open_sizes[1], 430)
        else:
            if sizes[1] > 0:
                self._open_sizes = sizes
            self.right.setMinimumWidth(0)
            start, end = sizes[1], 0
        self._search_open = on
        self._sync_rail()
        if not animate:
            self._anim_step(end)
            self._anim_done()
            return
        self._anim.setStartValue(float(start))
        self._anim.setEndValue(float(end))
        self._anim.start()

    def _anim_step(self, v):
        w = int(v)
        total = max(sum(self.split.sizes()), 1)
        self.split.setSizes([max(total - w, 0), w])

    def _anim_done(self):
        if self._search_open:
            self.right.setMinimumWidth(430)
        else:
            self.right.hide()

    def _view_changed(self):
        v = self.c_view.currentText()
        self.grid.set_view(v)
        self.slider.setEnabled(not v.startswith("Text"))      # the list views have no card size
        custom = v == CUSTOM
        self.c_group.setEnabled(not custom)                    # the custom view is arranged by hand
        self.c_sort.setEnabled(not custom)
        self.b_order.setEnabled(not custom)
        self.cb_sep.setEnabled(not custom)
        if custom and self.deck.layout is None:
            self._seed_layout()
        self.refresh_deck()

    def _order(self, on: bool):
        self.b_order.setText("Desc" if on else "Asc")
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
        self.maybe.show_current()
        self.imports.show_current()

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

    def maybeboard_add(self, name: str, set_code: str, number: str):
        new = self.maybeboard.add(name, set_code, number)
        self.maybe.reload(select=name)
        self.main.say(f"{name} added to the Maybeboard." if new else f"{name} is already in the Maybeboard.")

    def _maybe_path(self, c: dict):
        card = self.lib.get(f"{c['set'].upper()}|{c['number'].lower()}") if c["set"] and c["number"] else None
        if card is None:                                  # no printing known: any printing you have an image for
            card = next((x for x in self.lib.values() if lib._norm(x.name) == lib._norm(c["name"])), None)
        return card.path if card else None

    def _search_card(self):
        p = self._printing()
        if self.cur is None or p is None:
            return None
        return {"name": self.cur.name, "set": p.set_code, "number": p.card_number, "qty": 1, "side": False}

    def _ghost_tile(self, c: dict):
        """A card dragged in from a side panel, as the deck wall draws it while it hovers."""
        return Tile(f"{c['set'].upper()}|{c['number'].lower()}", False, c["name"], c["set"], c["number"],
                    self._maybe_path(c))

    def _external_drop(self, c: dict, drop):
        """A card dragged from the Imports list onto the deck wall (onto the sideboard area = sideboard)."""
        self._maybe_add(c, bool(drop and drop["sec"] == 1) if drop else bool(c.get("side")), drop)

    def _maybe_add(self, c: dict, side: bool, drop=None):
        set_code, number = c["set"], c["number"]
        if not (set_code and number):
            got = self._resolver()(c["name"])
            if got:
                set_code, number = got
        qty = max(int(c.get("qty", 1)), 1)
        if drop and self.deck.layout is not None and set_code and number:
            self.deck.add_at(c["name"], set_code, number, qty, side, drop["col"], drop["idx"], drop["new"])
        else:
            self.deck.add(c["name"], set_code, number, qty, side)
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
        a_mb = menu.addAction("Add to Maybeboard")
        a_dl = None
        if f"{p.set_code}|{p.card_number.lower()}" not in self.lib:
            menu.addSeparator()
            a_dl = menu.addAction("Download Card")
        ch = menu.exec(self.table.viewport().mapToGlobal(pos))
        if ch is a_add:
            self.add_result(False)
        elif ch is a_sb:
            self.add_result(True)
        elif ch is a_mb:
            self.maybeboard_add(self.cur.name, p.set_code, p.card_number)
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

    def reread_images(self):
        db = self.main.database_page
        if db._busy:
            return
        self.main.say("Reading your image folder…")
        db.refresh()

    def missing_cards(self) -> list:
        """[(name, set, number)] of the deck's cards that have no image yet (one per printing)."""
        resolve, out, seen = self._resolver(), [], set()
        for dc in self.deck.cards:
            set_code, number = dc.set_code, dc.number
            if not (set_code and number):
                got = resolve(dc.name)
                if not got:
                    continue
                set_code, number = got
            key = f"{set_code.upper()}|{number.lower()}"
            if key in self.lib or key in seen:
                continue
            seen.add(key)
            out.append((dc.name, set_code.upper(), number))
        return out

    def download_missing(self):
        m = self.main
        if self._downloading:
            return
        if not validate_images_dir(m.settings.images_dir).ok:
            notify(self, "Download Cards", "Choose the XMage images folder in Settings first.")
            return
        todo = self.missing_cards()
        if not todo:
            notify(self, "Download Cards", "Every card in this deck already has an image.")
            return
        n = len(todo)
        if not confirm(self, "Download Cards",
                       f"{n} card{'s' if n != 1 else ''} in this deck have no image in your XMage folder.\n\n"
                       f"Downloading will fetch {n} image{'s' if n != 1 else ''} from Scryfall and save "
                       f"{'them' if n != 1 else 'it'} in your XMage images folder. This can take a few minutes.\n\n"
                       "Do you want to download them now?"):
            return
        images_dir, quality = Path(m.settings.images_dir), m.settings.quality
        self._downloading = True
        for b in (self.b_dlall, self.b_refresh, self.b_dl):
            b.setEnabled(False)
        m.set_busy(True)
        m.say(f"Downloading {n} cards…")

        def work(progress):
            entries = [DeckEntry(1, name, sc, num) for name, sc, num in todo]
            items = ds.scan(entries, m.index, images_dir, m.client, quality)
            return ds.download_missing(items, images_dir, m.client, progress=progress)

        def finish():
            self._downloading = False
            for b in (self.b_dlall, self.b_refresh):
                b.setEnabled(True)
            m.set_busy(False)
            m.refresh_dir_status()
            m.database_page.refresh()           # re-reads the folder; _library_loaded then shows the new images
            self._show_preview()

        def done(res):
            if res["failed"]:
                m.say(f"Saved {len(res['saved'])} file(s); {len(res['failed'])} failed: "
                      + "; ".join(x for _, x in res["failed"][:3]), C.BAD)
            else:
                m.say(f"Downloaded {len(res['saved'])} file(s).", C.OK)
            finish()

        def fail(e):
            m.say(f"Download failed: {e}", C.BAD)
            finish()
        m.run(work, done, fail, on_progress=lambda i, k, msg: m.say(msg))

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
    def _cost_of(self, dc: DeckCard) -> str:
        idx = self.main.index
        if idx is None:
            return ""
        rows = idx.lookup(dc.set_code, dc.number) if dc.set_code else []
        x = next((r for r in rows if r.name == dc.name), None) or (idx.by_name(dc.name) or [None])[0]
        return _cost(x.mana_cost) if x else ""

    def _tiles(self):
        main, side = [], []
        for dc in self.deck.cards:
            card = self.lib.get(dc.key)
            for n, lst, is_side in ((dc.main, main, False), (dc.side, side, True)):
                if n:
                    lst.append((Tile(dc.key, is_side, dc.name, dc.set_code, dc.number,
                                     card.path if card else None, self._meta_for(dc),
                                     card.mtime if card else 0.0, self._cost_of(dc)), n))
        return main, side

    def _main_groups(self, main):
        """The main deck as the group / sort / Separate creatures controls arrange it: (groups, index of the first
        group of the second row or None)."""
        gname, sname, desc = self.c_group.currentText(), self.c_sort.currentText(), self.b_order.isChecked()
        tiles = [t for t, _ in main]
        if not self.cb_sep.isChecked():
            return lib.group_cards(tiles, gname, sname, desc), None
        creatures = [t for t in tiles if lib.card_type(t) == "Creature"]
        rest = [t for t in tiles if lib.card_type(t) != "Creature"]
        groups = lib.group_cards(creatures, gname, sname, desc)
        brk = len(groups) if groups and rest else None
        return groups + lib.group_cards(rest, gname, sname, desc), brk

    def _seed_layout(self):
        """Start the custom layout from how the cards are arranged now (one stack per group, e.g. per mana value)."""
        main, side = self._tiles()
        groups, _ = self._main_groups(main)
        counts = {t.dkey: n for t, n in main}
        cols = [[t.dkey for t in items for _ in range(counts[t.dkey])] for _, items in groups]   # one stack per group
        scols = [[t.dkey] * n for t, n in sorted(side, key=lambda x: x[0].name.lower())]
        self.deck.seed_layout(cols, scols, sep=self.cb_sep.isChecked(),
                              sort=XMAGE_SORT.get(self.c_group.currentText(), "NONE"))

    def _custom_sections(self, main, side):
        tiles = {(t.dkey, False): t for t, _ in main}
        tiles.update({(t.dkey, True): t for t, _ in side})
        out = []
        for title, name, is_side in (("Main deck", "main", False), (SIDEBOARD, "side", True)):
            cols = [[tiles[(k, is_side)] for k in col if (k, is_side) in tiles] for col in self.deck.layout.get(name, [])]
            cols = [c for c in cols if c]
            brk = None
            if not is_side and self.deck.layout.get("sep"):
                # Separate creatures: creature stacks first, the first stack of other cards starts row 2. The break is
                # also stored in the layout, so the file is written as XMage's two rows.
                full = next((i for i, c in enumerate(cols) if lib.card_type(c[0]) not in ("Creature", "Unknown")),
                            len(cols))
                self.deck.layout["brk"] = full
                brk = full if 0 < full < len(cols) else None
            elif not is_side:
                self.deck.layout.pop("brk", None)
            out.append({"title": title, "side": is_side, "cols": cols, "brk": brk})
        return out

    def _to_custom(self, card, pos):
        """A card was dragged in a normal view: that arrangement becomes a Custom View, and the drag carries on in it.
        Group / sort / Separate creatures keep their settings, so switching back to the normal view restores them."""
        if not isinstance(card, Tile):
            return
        self.deck.layout = None
        self._seed_layout()
        self.c_view.setCurrentText(CUSTOM)
        self.dirty = True
        self.grid.begin_drag(card.key, pos)

    def _dropped(self, src, drop):
        """A card was dragged to a new place in the custom view."""
        s_sec, s_col, s_idx = src
        self.deck.layout_move(bool(s_sec), s_col, s_idx, bool(drop["sec"]), drop["col"], drop["idx"], drop["new"])
        self.dirty = True
        self.refresh_deck()

    def refresh_deck(self):
        main, side = self._tiles()
        if self.c_view.currentText() == CUSTOM:
            if self.deck.layout is None:
                self._seed_layout()
            keep = self.sel_tile.key if self.sel_tile else None
            secs = self._custom_sections(main, side)
            self.grid.counts = {}
            self.grid.sel = next((t for sec in secs for col in sec["cols"] for t in col if t.key == keep), None)
            self.sel_tile = self.grid.sel
            self.grid.set_custom(secs)
            self._sel_changed()
            self._stats(main)
            self._title()
            return
        keep = self.sel_tile.key if self.sel_tile else None
        groups, break_at = self._main_groups(main)
        if side:
            groups.append((SIDEBOARD, sorted([t for t, _ in side], key=lambda t: t.name.lower())))
        self.grid.counts = {t.key: n for t, n in main + side}
        self.grid.sel = next((t for _, items in groups for t in items if t.key == keep), None)
        self.sel_tile = self.grid.sel
        self.grid.set_groups(groups, keep_scroll=True, break_at=break_at)
        self._sel_changed()
        self._stats(main)
        self._title()

    def _stats(self, main):
        colors = set()
        for t, n in main:
            colors.update(t.meta.get("color_identity") or [])
        ci = "".join(x for x in "WUBRG" if x in colors) or "-"
        miss = sum(dc.main + dc.side for dc in self.deck.cards if dc.key not in self.lib)
        extra = f"   ·   {miss} without image" if miss else ""
        self.stats.setText(f"Main deck {self.deck.main_count}   ·   Sideboard {self.deck.side_count}"
                           f"   ·   Colors {ci}{extra}")

    def _title(self):
        """The box above the deck shows the path of the .dck file (and a dot while there are unsaved changes)."""
        where = str(self.path) if self.path else ""
        self.name.setText(where + ("   \u2022 unsaved changes" if where and self.dirty else ""))
        self.name.setToolTip(where)
        self.name.setCursorPosition(0)

    def deck_menu(self, t, pos):
        self.sel_tile = t
        self._sel_changed()
        menu = styled_menu(self)
        a_p = menu.addAction("Add one")
        a_m = menu.addAction("Remove one")
        a_mv = menu.addAction("Move one to main deck" if t.side else "Move one to sideboard")
        a_rm = menu.addAction("Remove all")
        menu.addSeparator()
        a_mb = menu.addAction("Move to Maybeboard")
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
        elif ch is a_mb:
            self.maybeboard_add(t.name, t.set_code, t.number)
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
        if path is not None:
            deck.name = path.stem
        self.dirty = False
        self._title()
        if deck.layout is not None:
            # the file's own sorting: XMage's sort mode and "separate creatures" become the group / separate settings,
            # so leaving the Custom View shows the same arrangement
            g = {v: k for k, v in XMAGE_SORT.items()}.get(deck.layout.get("sort", ""))
            if g:
                self.c_group.blockSignals(True)
                self.c_group.setCurrentText(g)
                self.c_group.blockSignals(False)
            self.cb_sep.blockSignals(True)
            self.cb_sep.setChecked(bool(deck.layout.get("sep")))
            self.cb_sep.blockSignals(False)
        if deck.layout is not None and self.c_view.currentText() != CUSTOM:
            self.c_view.setCurrentText(CUSTOM)          # a deck saved with a custom layout opens the way you left it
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
        if self.deck.layout is not None:
            self._custom_sections(*self._tiles())            # brings the stored creature/other-cards row break up to date
        self.deck.name = path.stem                         # the deck is named after its file; Save as switches to the new file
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
        self._title()
        try:
            self.main.history.add(self.deck.name.strip() or path.stem, str(path), self.deck.to_text(), 0,
                                  self.deck.main_count + self.deck.side_count)
            if self.main.stack.currentWidget() is self.main.history_page:
                self.main.history_page.refresh()
        except Exception:  # noqa: BLE001 - history is a convenience
            pass
        self.refresh_deck()
        self.main.say(f"Saved {path.name}", C.OK)
