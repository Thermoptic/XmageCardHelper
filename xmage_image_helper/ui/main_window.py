from __future__ import annotations

import html as _html
import logging
import re
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from PySide6.QtCore import QByteArray, QEvent, QSize, QObject, QPoint, QRectF, Qt, QThreadPool, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QButtonGroup, QComboBox, QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QSplitter, QInputDialog,
                               QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
                               QSizePolicy, QStackedWidget, QTextEdit, QToolButton, QVBoxLayout, QWidget)

from ..config.settings_store import Settings, SettingsStore
from ..domain.models import ImagePlan, Printing
from ..services import image_downloader as dl
from ..config.paths import app_data_dir
from ..services import xmage_card_db
from ..services.history_store import HistoryStore
from ..services.printing_resolver import AmbiguousName, InvalidInput, PrintingResolver, Resolution
from ..services.scryfall_client import ScryfallClient, ScryfallError
from ..services.xmage_directory import client_version, validate_images_dir, zip_mode_warning
from ..services.xmage_naming import plan_for_printing, scryfall_to_xmage_number
from ..workers.worker import Worker
from . import colors as C
from .widgets import Combo
from .deck_panel import DeckPanel
from .database_page import DatabasePage
from .deck_editor import DeckEditorPage
from .history_page import HistoryPage
from .settings_page import SettingsPage
from .theme import _asset, apply_theme, confirm, styled_menu
from .icons import clock_icon, copy_icon, database_icon, deck_icon, editor_icon, gear_icon
from .titlebar import TitleBar
from .card_overlay import CardOverlay

log = logging.getLogger(__name__)

NAV_ICON_X = 20   # x of the nav icons (3px bar + 16px padding + 1)
ICON = {"valid": "EXISTS", "missing": "NEW   ", "invalid": "BROKEN"}


class PreviewLabel(QLabel):
    resized = Signal()
    full = None          # () -> the full-size pixmap of the card shown, set by MainWindow

    def _ov(self):
        return getattr(self.window(), "card_overlay", None)

    def mouseDoubleClickEvent(self, e):
        pm = self.full() if self.full else None
        if e.button() == Qt.LeftButton and pm is not None and self._ov() is not None:
            self._ov().toggle(pm)

    def mousePressEvent(self, e):
        pm = self.full() if self.full else None
        if e.button() == Qt.MiddleButton and pm is not None and self._ov() is not None \
                and self.window().settings.middle_peek:
            self._ov().show_card(pm)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MiddleButton and self._ov() is not None:
            self._ov().hide()
        super().mouseReleaseEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.resized.emit()


class CardRow(QWidget):
    """Card preview on the left, info box on the right, side by side.

    Both have the same height and top edge. The pair keeps an equal margin to the left and right, so it sits centred
    under the search field. The card is inset inside its label so the drop shadow fits.

    The row gets whatever height is left in the column and the card is never taller than that, so it can not slide
    down under the text boxes below. Children are placed by hand (no layout) so their size never forces the row to
    grow."""
    SHADOW = 22                         # shadow room left/right of the card
    PAD_T, PAD_B = 3, 32                # room above the card / shadow room below it
    MARGIN_PCT, GAP_PCT = 0.048, 0.028  # side margin and card/box gap as a share of the row width
    CARD_SHARE = 0.54                   # share of the width (without margins and gap) that the card gets

    def __init__(self, preview: QWidget, box: QWidget):
        super().__init__()
        self.preview, self.box = preview, box
        preview.setParent(self)
        box.setParent(self)
        self.aspect = 488 / 680         # width / height of a card
        self.card_size = (200, 280)
        preview.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(260)

    def sizeHint(self):
        return QSize(400, 400)

    def fit(self):
        wd, ht = max(self.width(), 300), self.height()
        margin = max(int(wd * self.MARGIN_PCT), self.SHADOW + 2)
        gap = max(int(wd * self.GAP_PCT), self.SHADOW + 2)
        avail = wd - 2 * margin - gap
        want = int(avail * self.CARD_SHARE / self.aspect)      # card height that the width allows
        self.setMaximumHeight(want + self.PAD_T + self.PAD_B)  # no taller than needed: spare height goes to the text box
        ch = min(want, ht - self.PAD_T - self.PAD_B)           # never taller than the row
        ch = max(ch, 120)
        cw = int(ch * self.aspect)
        self.card_size = (cw, ch)
        self.preview.setGeometry(margin - self.SHADOW, self.PAD_T, cw + 2 * self.SHADOW, ch + self.PAD_B)
        bx = margin + cw + gap
        self.box.setGeometry(bx, self.PAD_T, max(wd - margin - bx, 150), ch)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()


class MainWindow(QMainWindow):
    def __init__(self, store: SettingsStore, settings: Settings):
        super().__init__()
        self.store, self.settings = store, settings
        self.history = HistoryStore(app_data_dir() / "history.json")
        self.client = ScryfallClient()
        self.resolver = PrintingResolver(self.client)
        self.pool = QThreadPool.globalInstance()
        self._workers: set = set()
        self.index: Optional[xmage_card_db.CardIndex] = None
        self.index_msg = ""
        self.resolution: Optional[Resolution] = None
        self.visible: list = []
        self.cur = 0
        self.face = 0
        self.plan: Optional[ImagePlan] = None
        self._pix: dict = {}
        self._pix_token = 0
        self._plans: dict = {}
        self._busy = False

        self.setWindowTitle("XMage Image Helper")
        self.card_overlay = None   # created after the UI exists
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self._back = QPixmap(str(_asset("assets/card_back.jpg")))
        self._cur_pm: Optional[QPixmap] = None
        self.resize(1500, 960)
        self.setMinimumSize(1120, 760)
        self._build()
        self.card_overlay = CardOverlay(self)
        self._restore_window()
        QApplication.instance().installEventFilter(self)
        self.refresh_dir_status()
        self.start_indexing()
        self.show_current()

    # ---------------------------------------------------------------- UI
    def _build(self):
        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.titlebar = TitleBar(self)
        outer.addWidget(self.titlebar)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._build_sidebar())

        split = QSplitter(Qt.Horizontal)
        self.split = split
        split.setChildrenCollapsible(False)
        split.setHandleWidth(1)
        self.deck_panel = DeckPanel(self)
        self.deck_panel.setMinimumWidth(460)
        self.settings_page = SettingsPage(Settings(**self.settings.__dict__))
        self.settings_page.theme_preview.connect(self.set_theme)
        self.settings_page.saved.connect(self.settings_saved)
        self.settings_page.closed.connect(lambda: self.show_page("deck"))
        self.stack = QStackedWidget()
        self.stack.setMinimumWidth(460)
        self.stack.addWidget(self.deck_panel)
        self.history_page = HistoryPage(self.history)
        self.history_page.check_requested.connect(self.check_deck)
        self.history_page.show_requested.connect(self.show_card_entry)
        self.stack.addWidget(self.history_page)
        self.database_page = DatabasePage(self)
        self.database_page.load_prefs(self.settings)
        self.stack.addWidget(self.database_page)
        self.editor_page = DeckEditorPage(self)
        self.editor_page.load_prefs(self.settings)
        self.stack.addWidget(self.editor_page)
        self.stack.addWidget(self.settings_page)
        split.addWidget(self.stack)
        self.card_panel = self._build_card_panel()
        split.addWidget(self.card_panel)
        self._split_sizes = None   # column widths while the Database page hides the card column
        split.setStretchFactor(0, 5)
        split.setStretchFactor(1, 6)
        split.setSizes([700, 700])
        row.addWidget(split, 1)
        outer.addLayout(row, 1)

        bar = QWidget()
        bar.setObjectName("statusbar")
        bar.setFixedHeight(26)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(14, 0, 14, 0)
        self.bar_left = QLabel("")
        self.dir_status = self.bar_left
        self.bar_left.setObjectName("statusbar")
        self.bar_right = QLabel("")
        self.bar_right.setObjectName("statusbar")
        self.bar_right.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.bar_right.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bl.addWidget(self.bar_left)
        bl.addWidget(self.bar_right, 1)
        outer.addWidget(bar)

    def _build_sidebar(self) -> QWidget:
        side = QWidget()
        side.setObjectName("side")
        side.setFixedWidth(220)
        v = QVBoxLayout(side)
        v.setContentsMargins(0, 22, 0, 18)
        v.setSpacing(0)
        s1 = QLabel("WORKSPACE")
        s1.setObjectName("section")
        s1.setContentsMargins(20, 0, 20, 10)
        v.addWidget(s1)
        group = QButtonGroup(self)
        group.setExclusive(True)
        self.nav = {}

        def nav_button(key: str, text: str, checkable: bool) -> QPushButton:
            b = QPushButton(text)
            b.setObjectName("nav")
            b.setCheckable(checkable)
            b.setCursor(Qt.PointingHandCursor)
            if checkable:
                group.addButton(b)
            self.nav[key] = b
            v.addWidget(b)
            return b
        nav_button("deck", "Import", True).clicked.connect(lambda: self.show_page("deck"))
        nav_button("history", "History", True).clicked.connect(lambda: self.show_page("history"))
        nav_button("database", "Database", True).clicked.connect(lambda: self.show_page("database"))
        nav_button("editor", "Deck Editor", True).clicked.connect(lambda: self.show_page("editor"))
        nav_button("settings", "Settings", True).clicked.connect(lambda: self.show_page("settings"))
        self.btn_settings = self.nav["settings"]
        self.nav["deck"].setChecked(True)
        self._set_nav_icons()
        v.addStretch()   # pushes STATUS to the bottom
        s2 = QLabel("STATUS")
        s2.setObjectName("section")
        s2.setContentsMargins(NAV_ICON_X, 0, 20, 8)
        v.addWidget(s2)
        self.st_dir, self.st_db, self.st_zip, self.st_ver = QLabel(), QLabel(), QLabel(), QLabel()
        for l in (self.st_ver, self.st_dir, self.st_db, self.st_zip):
            l.setTextFormat(Qt.RichText)
            l.setWordWrap(True)
            l.setContentsMargins(NAV_ICON_X, 3, 20, 3)
            v.addWidget(l)
        return side

    def _set_nav_icons(self):
        col = C.ACCENT_TEXT
        self.nav["deck"].setIcon(deck_icon(col, 20))
        self.nav["settings"].setIcon(gear_icon(col, 20))
        self.nav["history"].setIcon(clock_icon(col, 20))
        self.nav["database"].setIcon(database_icon(col, 20))
        self.nav["editor"].setIcon(editor_icon(col, 20))
        if hasattr(self, "btn_copy"):
            self.btn_copy.setIcon(copy_icon(C.MUTED, 16))
        for b in self.nav.values():
            b.setIconSize(QSize(20, 20))

    def _build_card_panel(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("colCard")
        panel.setMinimumWidth(520)
        v = QVBoxLayout(panel)
        v.setContentsMargins(24, 22, 24, 22)
        v.setSpacing(12)
        sec = QLabel("SINGLE CARD")
        sec.setObjectName("section")
        v.addWidget(sec)
        H = 40  # one height for every control row so edges and baselines line up

        row = QHBoxLayout()
        row.setSpacing(8)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Scryfall card URL or card name")
        self.input.setFixedHeight(H)
        self.input.returnPressed.connect(self.find_card)
        self.btn_find = QPushButton("Find Card")
        self.btn_find.setObjectName("primary")
        self.btn_find.setFixedHeight(H)
        self.btn_find.clicked.connect(self.find_card)
        row.addWidget(self.input, 1)
        row.addWidget(self.btn_find)
        v.addLayout(row)

        # preview (left) + info box (right), side by side
        self.preview = PreviewLabel("Preview")
        self.shadow = QGraphicsDropShadowEffect(self.preview)
        self.shadow.setBlurRadius(34)
        self.shadow.setOffset(0, 10)
        self.shadow.setColor(QColor(0, 0, 0, 120))
        self.preview.setGraphicsEffect(self.shadow)
        self.preview.full = lambda: self._cur_pm
        self.preview.resized.connect(lambda: self._cur_pm is not None and self._set_pix(self._cur_pm))
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setContextMenuPolicy(Qt.CustomContextMenu)
        self.preview.customContextMenuRequested.connect(self.preview_menu)
        
        box = QFrame()
        box.setObjectName("infobox")
        bv = QVBoxLayout(box)
        bv.setContentsMargins(20, 18, 20, 16)
        bv.setSpacing(8)
        self.lbl_name = QLabel("No card selected")
        self.lbl_name.setObjectName("cardname")
        self.lbl_name.setWordWrap(True)
        self.btn_copy = QToolButton()
        self.btn_copy.setObjectName("copybtn")
        self.btn_copy.setCursor(Qt.PointingHandCursor)
        self.btn_copy.setToolTip("Copy card name")
        self.btn_copy.setFixedSize(26, 26)
        self.btn_copy.setIconSize(QSize(16, 16))
        self.btn_copy.setIcon(copy_icon(C.MUTED, 16))
        self.btn_copy.clicked.connect(self.copy_name)
        name_row = QHBoxLayout()
        name_row.setSpacing(6)
        name_row.addWidget(self.lbl_name, 1)
        name_row.addWidget(self.btn_copy, 0, Qt.AlignTop)
        bv.addLayout(name_row)
        self.lbl_note = QLabel("")
        self.lbl_note.setObjectName("muted")
        self.lbl_note.setWordWrap(True)
        bv.addWidget(self.lbl_note)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(9)
        self.meta = {}
        for i, k in enumerate(["Set", "Number", "Artist", "Released", "Layout"]):
            a_ = QLabel(k)
            a_.setObjectName("muted")
            b_ = QLabel("—")
            b_.setWordWrap(True)
            b_.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(a_, i, 0, Qt.AlignTop)
            grid.addWidget(b_, i, 1)
            self.meta["Collector number" if k == "Number" else k] = b_
        grid.setColumnStretch(1, 1)
        bv.addSpacing(6)
        bv.addLayout(grid)
        bv.addStretch(1)
        self.lbl_pos = QLabel("")
        self.lbl_pos.setObjectName("muted")
        self.btn_face = QPushButton("Show other face")
        self.btn_face.setFixedHeight(34)
        self.btn_face.clicked.connect(self.toggle_face)
        bv.addWidget(self.lbl_pos)
        bv.addWidget(self.btn_face)

        self.card_row = CardRow(self.preview, box)
        v.addWidget(self.card_row, 100)

        # text / controls below the preview
        nav = QHBoxLayout()
        nav.setSpacing(8)
        self.btn_prev = QToolButton()
        self.btn_prev.setText("\u25c0")
        self.btn_prev.setToolTip("Previous artwork (Left arrow). Stops at the first one.")
        self.btn_next = QToolButton()
        self.btn_next.setText("\u25b6")
        self.btn_next.setToolTip("Next artwork (Right arrow). Stops at the last one.")
        for b in (self.btn_prev, self.btn_next):
            b.setFixedSize(48, H)
        self.combo = Combo()
        self.combo.setFixedHeight(H)
        self.combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMinimumContentsLength(14)
        self.combo.setMaxVisibleItems(18)
        nav.addWidget(self.btn_prev)
        nav.addWidget(self.combo, 1)
        nav.addWidget(self.btn_next)
        v.addLayout(nav)

        self.btn_prev.clicked.connect(lambda: self.step(-1))
        self.btn_next.clicked.connect(lambda: self.step(1))
        self.combo.currentIndexChanged.connect(self._combo_changed)

        self.dest = QPlainTextEdit()
        self.dest.setReadOnly(True)
        self.dest.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.dest.setMinimumHeight(96)
        v.addWidget(self.dest, 1)

        # progress (only visible while working) + download; messages go to the status bar
        self.status = QLabel()  # kept for say(); shown in the bottom bar, not here
        self.status.setVisible(False)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        v.addWidget(self.progress)
        self.btn_dl = QPushButton("Download Card")
        self.btn_dl.setObjectName("primary")
        self.btn_dl.setFixedHeight(44)
        self.btn_dl.clicked.connect(self.download)
        v.addWidget(self.btn_dl)
        return panel

    # ----------------------------------------------------------- helpers
    def say(self, msg: str, color: str = ""):
        color = color or C.MUTED
        plain = _html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "  \u00b7  ", msg)))
        self.bar_right.setText(plain)
        self.bar_right.setToolTip(plain)
        self.status.setText(f'<span style="color:{color}">{msg}</span>')

    def run(self, fn, on_done, on_fail=None, on_progress=None, **kw):
        w = Worker(fn, with_progress=on_progress is not None, **kw)
        self._workers.add(w)

        def cleanup():
            self._workers.discard(w)
        w.signals.finished.connect(lambda r: (cleanup(), on_done(r)))
        w.signals.failed.connect(lambda e: (cleanup(), (on_fail or self._unexpected)(e)))
        if on_progress:
            w.signals.progress.connect(on_progress)
        self.pool.start(w)

    def _unexpected(self, e):
        log.exception("worker failed", exc_info=e)
        self.set_busy(False)
        self.say(f"Unexpected error: {e}", C.BAD)

    def set_busy(self, busy: bool):
        self._busy = busy
        self.btn_find.setEnabled(not busy)
        self.update_controls()

    # ------------------------------------------------------ directory/DB
    def refresh_dir_status(self):
        st = validate_images_dir(self.settings.images_dir) if self.settings.images_dir else None
        ok = bool(st and st.ok)
        mark = lambda good, text: f'<span style="color:{C.OK if good else C.BAD}">{"OK" if good else "!!"}</span> {text}'
        self.st_dir.setText(mark(ok, "images dir ok" if ok else "images dir unusable"))
        z = zip_mode_warning(Path(self.settings.images_dir)) if ok else None
        self.st_zip.setText(f'<span style="color:{C.BAD}">!!</span> zip mode: ON (XMage ignores loose files)' if z
                            else f'<span style="color:{C.OK}">OK</span> zip mode: off')
        self.st_zip.setToolTip(z or "")
        self.dir_status.setText(str(st.path) if ok else "Open settings to choose the XMage folder.")
        self.dir_ok = ok
        ver = client_version(self.settings.client_dir)
        self.st_ver.setText(f'<span style="color:{C.OK}">OK</span> XMage {ver}' if ver else
                            f'<span style="color:{C.MUTED}">XMage version unknown</span>')
        self.update_db_status()

    def update_db_status(self):
        if self.index is not None:
            self.st_db.setText(f'<span style="color:{C.OK}">OK</span> card db ok')
        elif not self.settings.client_dir:
            self.st_db.setText(f'<span style="color:{C.BAD}">!!</span> card db: set client folder')
        elif self.index_msg.startswith("Could not"):
            self.st_db.setText(f'<span style="color:{C.BAD}">!!</span> card db failed')
        else:
            self.st_db.setText(f'<span style="color:{C.MUTED}">card db loading\u2026</span>')

    def start_indexing(self):
        self.index = None
        self._plans.clear()
        cd = self.settings.client_dir
        if not cd:
            self.index_msg = "XMage client folder not set (Settings)."
            return
        self.index_msg = "Reading XMage card database… (first run takes a few seconds)"
        self.say(self.index_msg)

        def work(progress):
            csv_path = xmage_card_db.export_cards(Path(cd), lambda m: progress(0, 0, m))
            return xmage_card_db.CardIndex.from_csv(csv_path)

        def done(idx):
            self.index = idx
            self.index_msg = f"XMage card database loaded ({idx.count:,} cards)."
            self.say(self.index_msg, C.OK)
            self.update_db_status()
            if self.resolution:
                self.rebuild_visible(keep_id=self.current_printing().id if self.visible else None)
            self.show_current()

        def fail(e):
            self.index_msg = f"Could not read XMage card database: {e}"
            self.say(self.index_msg, C.BAD)
            self.update_db_status()
            self.show_current()
        self.run(work, done, fail, on_progress=lambda i, n, m: self.say(m))

    def _pick_accent(self, name: str):
        self.settings.accent = name
        self.store.save(self.settings)
        self.set_theme(self.settings.theme, name)

    def set_theme(self, mode: str, accent: str):
        apply_theme(QApplication.instance(), mode, accent)
        self.titlebar.refresh()
        self._set_nav_icons()
        self.refresh_dir_status()
        self.deck_panel.restyle()
        self.editor_page.restyle()
        self.show_current()

    def _restore_window(self):
        g = self.settings.window_geometry
        if g:
            self.restoreGeometry(QByteArray.fromBase64(g.encode("ascii")))
        sizes = self.settings.splitter_sizes
        if len(sizes) == 2 and all(isinstance(x, int) and x > 0 for x in sizes):
            self.split.setSizes(sizes)

    def closeEvent(self, e):
        if not self.editor_page.ask_discard():
            e.ignore()
            return
        try:
            self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
            self.settings.splitter_sizes = [int(x) for x in (self.split.sizes() if self.card_panel.isVisible() else (self._split_sizes or self.split.sizes()))]
            self.database_page.store_prefs(self.settings)
            self.editor_page.store_prefs(self.settings)
            self.store.save(self.settings)
        except Exception:  # noqa: BLE001 - never block closing
            log.exception("could not save window state")
        super().closeEvent(e)

    def show_page(self, key: str):
        """Swap the middle column between Import, History, Database and Settings."""
        if self.stack.currentWidget() is self.settings_page and key != "settings":
            self.set_theme(self.settings.theme, self.settings.accent)  # leaving Settings unsaved = discard
        wide = key in ("database", "editor")      # the Database page uses the whole width, so the card column is hidden
        if wide and self.card_panel.isVisible():
            self._split_sizes = self.split.sizes()
            self.card_panel.setVisible(False)
        elif not wide and not self.card_panel.isVisible():
            self.card_panel.setVisible(True)
            if self._split_sizes and all(x > 0 for x in self._split_sizes):
                self.split.setSizes(self._split_sizes)
        if key == "settings":
            self.settings_page.load(self.settings)
            self.stack.setCurrentWidget(self.settings_page)
        elif key == "database":
            self.stack.setCurrentWidget(self.database_page)
            self.database_page.refresh()
        elif key == "editor":
            self.stack.setCurrentWidget(self.editor_page)
            self.editor_page.refresh()
        elif key == "history":
            self.history_page.refresh()
            self.stack.setCurrentWidget(self.history_page)
        else:
            key = "deck"
            self.stack.setCurrentWidget(self.deck_panel)
        self.nav[key].setChecked(True)

    def show_card_entry(self, entry: dict):
        """History > Show: open a single card from the history in the preview."""
        self.input.setText(entry.get("url") or entry.get("name", ""))
        self.find_card()

    @staticmethod
    def scryfall_url(p: Printing) -> str:
        return f"https://scryfall.com/card/{p.set_code.lower()}/{quote(p.collector_number)}"

    def preview_menu(self, pos: QPoint):
        """Right-click on the preview: the same actions as the deck list menu."""
        p, plan = self.current_printing(), self.plan
        if not p:
            return
        clip = QGuiApplication.clipboard()
        files = [f.path for f in plan.files] if plan and plan.supported else []
        folder = files[0].parent if files else None
        todo = [f for f in plan.files if f.status in ("missing", "invalid")] if plan and plan.supported else []
        menu = styled_menu(self)
        act_url = menu.addAction("Copy Scryfall URL")
        act_name = menu.addAction("Copy card name")
        act_line = menu.addAction("Copy as deck line")
        act_path = menu.addAction("Copy image file path" + ("s" if len(files) > 1 else ""))
        act_path.setEnabled(bool(files))
        menu.addSeparator()
        act_web = menu.addAction("Open on Scryfall")
        act_folder = menu.addAction("Open image folder")
        act_folder.setEnabled(bool(folder and folder.is_dir()))
        menu.addSeparator()
        act_dl = menu.addAction("Download this card" if todo else "Download this card (nothing missing)")
        act_dl.setEnabled(bool(todo) and not self._busy)
        chosen = menu.exec(self.preview.mapToGlobal(pos))
        if chosen is act_url:
            clip.setText(self.scryfall_url(p))
        elif chosen is act_name:
            clip.setText(p.name)
        elif chosen is act_line:
            clip.setText(f"1 [{p.set_code.upper()}:{p.collector_number}] {p.name}")
        elif chosen is act_path:
            clip.setText(chr(10).join(str(f) for f in files))
        elif chosen is act_web:
            QDesktopServices.openUrl(QUrl(self.scryfall_url(p)))
        elif chosen is act_folder and folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        elif chosen is act_dl:
            self.download()

    def check_deck(self, entry: dict):
        """History > Check: load the deck again (fresh from its file if it still exists) and scan it."""
        from pathlib import Path as _P
        path = _P(entry["path"]) if entry.get("path") else None
        text = entry.get("text", "")
        if path and path.is_file():
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                pass
        else:
            path = None
        self.show_page("deck")
        self.deck_panel.load_deck(text, path)

    def open_settings(self):
        self.show_page("settings")

    def settings_saved(self, new: Settings):
        old_client = self.settings.client_dir
        for k in ("images_dir", "client_dir", "quality", "hide_unavailable", "middle_peek", "theme", "accent"):
            setattr(self.settings, k, getattr(new, k))
        self.store.save(self.settings)
        self.refresh_dir_status()
        if old_client != self.settings.client_dir or not self.index:
            self.start_indexing()
        if self.resolution:
            self.rebuild_visible(keep_id=self.current_printing().id)
        self._plans.clear()
        self.show_current()
        self.say("Settings saved.", C.OK)

    # ----------------------------------------------------------- search
    def find_card(self):
        text = self.input.text().strip()
        if not text or self._busy:
            return
        self.set_busy(True)
        self.say("Searching Scryfall…")
        self.run(lambda: self.resolver.resolve(text), self._resolved, self._resolve_failed)

    def _resolve_failed(self, e):
        if isinstance(e, AmbiguousName):
            self.set_busy(False)
            if not e.candidates:
                self.say(f"'{e.query}' matches several cards. Please be more specific.", C.WARN)
                return
            name, ok = QInputDialog.getItem(self, "Which card?", f"'{e.query}' matches several cards:",
                                            e.candidates, 0, False)
            if ok and name:
                self.set_busy(True)
                self.say("Searching Scryfall…")
                self.run(lambda: self.resolver.resolve_name(name, fuzzy_allowed=False), self._resolved,
                         self._resolve_failed)
            else:
                self.say("Search cancelled.")
            return
        self.set_busy(False)
        if isinstance(e, InvalidInput):
            self.say(str(e), C.WARN)
        elif isinstance(e, ScryfallError):
            msgs = {"not_found": "No card found. Check the spelling or the URL.",
                    "network": f"Network problem: {e}", "rate_limited": f"{e}"}
            self.say(msgs.get(e.kind, f"Scryfall error: {e}"), C.BAD)
        else:
            self._unexpected(e)

    def _resolved(self, res: Resolution):
        self.set_busy(False)
        self.resolution = res
        self.initial_id = res.printings[res.initial_index].id
        self._plans.clear()
        self.rebuild_visible(keep_id=self.initial_id)
        self.say(f"Found {len(res.printings)} printing(s).", C.OK)
        self.show_current()

    # --------------------------------------------------------- printings
    def current_printing(self) -> Optional[Printing]:
        return self.visible[self.cur] if self.visible else None

    def plan_for(self, p: Printing) -> ImagePlan:
        """Plan (path layout) for a printing; cached. Needs the XMage index."""
        if p.id in self._plans:
            return self._plans[p.id]
        if self.index is None or not self.settings.images_dir:
            plan = ImagePlan(supported=False, reason=self.index_msg or "XMage card database not loaded.")
            return plan  # not cached
        num = scryfall_to_xmage_number(p.collector_number)
        rows = self.index.lookup(p.set_code, num)
        plan = plan_for_printing(Path(self.settings.images_dir), p, rows)
        self._plans[p.id] = plan
        return plan

    def rebuild_visible(self, keep_id: Optional[str] = None):
        if not self.resolution:
            return
        allp = self.resolution.printings
        if self.settings.hide_unavailable and self.index is not None:
            vis = [p for p in allp if p.id == self.initial_id or self.plan_for(p).supported]
        else:
            vis = list(allp)
        self.visible = vis
        self.cur = next((i for i, p in enumerate(vis) if p.id == keep_id), 0)
        self.face = 0
        self.combo.blockSignals(True)
        self.combo.clear()
        for p in vis:
            mark = ""
            if self.index is not None and not self.plan_for(p).supported:
                mark = "x "
            self.combo.addItem(mark + p.label())
        self.combo.setCurrentIndex(self.cur)
        self.combo.blockSignals(False)

    def _combo_changed(self, i: int):
        if i >= 0 and i != self.cur and self.visible:
            self.cur, self.face = i, 0
            self.show_current()

    def step(self, d: int):
        n = self.cur + d
        if 0 <= n < len(self.visible):
            self.combo.setCurrentIndex(n)  # triggers _combo_changed

    def toggle_face(self):
        p = self.current_printing()
        if p and len(p.faces) > 1:
            self.face = (self.face + 1) % len(p.faces)
            self.load_preview()

    # ------------------------------------------------------------ display
    def show_current(self):
        p = self.current_printing()
        if not p:
            self.lbl_name.setText("No card selected")
            self.lbl_note.setText("")
            self.lbl_note.setVisible(False)
            for b_ in self.meta.values():
                b_.setText("—")
            self.dest.setPlainText("")
            self.lbl_pos.setText("")
            self._set_pix(self._back)
            self.btn_face.setVisible(False)
            self.plan = None
            self.update_controls()
            return
        self.lbl_name.setText(p.name)
        note = self.resolution.note if p.id == self.initial_id and self.resolution else ""
        self.lbl_note.setText(note)
        self.lbl_note.setVisible(bool(note))
        self.meta["Set"].setText(f"{p.set_name} ({p.set_code.upper()})")
        self.meta["Collector number"].setText(p.collector_number)
        self.meta["Artist"].setText(p.artist or "—")
        self.meta["Released"].setText(p.released_at or "—")
        self.meta["Layout"].setText(p.layout or "—")
        self.lbl_pos.setText(f"Artwork {self.cur + 1} of {len(self.visible)}")
        self.btn_face.setVisible(len(p.faces) > 1)
        self.update_plan(p)
        self.update_controls()
        self.load_preview()

    def update_plan(self, p: Printing):
        plan = self.plan_for(p)
        self.plan = plan
        if not plan.supported:
            self.dest.setPlainText(plan.reason)
            return
        dl.refresh_status(plan, p, self.settings.quality)
        base = Path(self.settings.images_dir)
        lines = []
        for f in plan.files:
            tail = {"valid": "  (already exists — not downloaded)",
                    "missing": "",
                    "invalid": f"  (existing file is broken: {f.detail} — asks before replacing)"}[f.status]
            try:
                shown = f.path.relative_to(base)
            except ValueError:
                shown = f.path
            lines.append(f"{ICON[f.status]}  {shown}\n        {tail}")
        for w in plan.warnings:
            lines.append("NOTE  " + w)
        self.dest.setPlainText("\n".join(lines))

    def update_controls(self):
        n = len(self.visible)
        self.btn_prev.setEnabled(n > 0 and self.cur > 0 and not self._busy)
        self.btn_next.setEnabled(n > 0 and self.cur < n - 1 and not self._busy)
        self.combo.setEnabled(n > 0 and not self._busy)
        can = bool(self.plan and self.plan.supported and self.dir_ok and not self._busy
                   and any(f.status != "valid" for f in self.plan.files))
        self.btn_dl.setEnabled(can)

    def local_image(self, face: int) -> Optional[QPixmap]:
        """The card image from the XMage folder, if it is there and valid (no download needed)."""
        plan = self.plan
        if not plan or not plan.supported:
            return None
        for f in plan.files:
            if f.face_index == face and f.status == "valid":
                pm = QPixmap(str(f.path))
                return None if pm.isNull() else pm
        return None

    def copy_name(self):
        p = self.current_printing()
        if p:
            QGuiApplication.clipboard().setText(p.name)
            self.say(f"Copied \"{p.name}\" to the clipboard.", C.OK)

    def show_local(self, p: Printing):
        """Show a card that is already in the XMage folder: info from the printing, image read from disk."""
        self.resolution = Resolution([p], 0)
        self.initial_id = p.id
        self.rebuild_visible(keep_id=p.id)
        self.say("Showing the image from your XMage folder.", C.OK)
        self.show_current()

    def load_preview(self):
        p = self.current_printing()
        if not p or not p.faces:
            return
        local = self.local_image(min(self.face, len(p.faces) - 1))
        if local is not None:           # already on disk: read it from there instead of Scryfall
            self._pix_token += 1        # drops any download still running for the previous card
            return self._set_pix(local)
        uris = p.faces[min(self.face, len(p.faces) - 1)].image_uris
        url = uris.get("large") or uris.get("normal") or uris.get("small")
        if not url:
            self._set_text("No image available")
            return
        self._pix_token += 1
        token = self._pix_token
        if url in self._pix:
            return self._set_pix(self._pix[url])
        self._set_pix(self._back)

        def done(data):
            pm = QPixmap()
            if data and pm.loadFromData(data):
                self._pix[url] = pm
                if token == self._pix_token:
                    self._set_pix(pm)
            elif token == self._pix_token:
                self._set_text("Preview unavailable")

        self.run(lambda: self.client.download_image(url), done,
                 lambda e: token == self._pix_token and self._set_text("Preview unavailable"))

    def _set_text(self, text: str):
        self._cur_pm = None
        self.shadow.setEnabled(False)
        self.preview.setPixmap(QPixmap())
        self.preview.setText(text)

    def _set_pix(self, pm: QPixmap):
        """Show a card image scaled to the preview, with rounded corners and a drop shadow."""
        if pm.isNull():
            return self._set_text("Preview")
        self._cur_pm = pm
        aspect = pm.width() / pm.height()
        if abs(aspect - self.card_row.aspect) > 0.001:
            self.card_row.aspect = aspect
            self.card_row.fit()
        cw, ch = self.card_row.card_size
        s = pm.scaled(cw, ch, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        out = QPixmap(s.size())
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        r = s.width() * 0.047
        path.addRoundedRect(QRectF(0, 0, s.width(), s.height()), r, r)
        p.setClipPath(path)
        p.drawPixmap(0, 0, s)
        p.end()
        self.shadow.setEnabled(True)
        self.preview.setText("")
        self.preview.setPixmap(out)

    # ------------------------------------------------- frameless resizing
    def nativeEvent(self, event_type, message):
        if sys.platform == "win32" and bytes(event_type) == b"windows_generic_MSG":
            import ctypes
            from ctypes import wintypes
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == 0x0084 and not self.isMaximized():  # WM_NCHITTEST
                dpr = self.devicePixelRatioF()
                x = ctypes.c_short(msg.lParam & 0xFFFF).value
                y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                pos = self.mapFromGlobal(QPoint(round(x / dpr), round(y / dpr)))
                m, w, h = 6, self.width(), self.height()
                left, right, top, bottom = pos.x() < m, pos.x() >= w - m, pos.y() < m, pos.y() >= h - m
                hit = {(1, 0, 1, 0): 13, (0, 1, 1, 0): 14, (1, 0, 0, 1): 16, (0, 1, 0, 1): 17, (1, 0, 0, 0): 10,
                       (0, 1, 0, 0): 11, (0, 0, 1, 0): 12, (0, 0, 0, 1): 15}.get((left, right, top, bottom), 0)
                if hit:
                    return True, hit
        return super().nativeEvent(event_type, message)

    # ----------------------------------------------------------- download
    def download(self):
        p, plan = self.current_printing(), self.plan
        if not p or not plan or not plan.supported or self._busy:
            return
        v = validate_images_dir(self.settings.images_dir)
        if not v.ok:
            self.refresh_dir_status()
            self.say("The XMage folder is no longer usable: " + "; ".join(v.errors), C.BAD)
            return
        self.update_plan(p)  # re-check files right now
        replace = False
        broken = [f for f in plan.files if f.status == "invalid" and f.path.exists()]
        if broken:
            replace = confirm(
                self, "Replace broken file?",
                "These existing files are not valid images:\n\n" + "\n".join(str(f.path) for f in broken) +
                "\n\nReplace them with a fresh download?")
        todo = [f for f in plan.files if f.status == "missing" or (replace and f.status == "invalid")]
        if not todo:
            self.say("Nothing to download.", C.WARN)
            return
        self.set_busy(True)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        images_dir = Path(self.settings.images_dir)

        def work(progress):
            return dl.install_plan(plan, images_dir, self.client, replace_invalid=replace, progress=progress)

        def prog(i, n, m):
            self.progress.setRange(0, max(n, 1))
            self.progress.setValue(i)
            self.say(m)

        def done(res: dl.DownloadResult):
            self.progress.setVisible(False)
            self.set_busy(False)
            self.update_plan(p)
            self.update_controls()
            parts, color = [], C.OK
            if res.saved:
                parts.append("Saved:<br>" + "<br>".join(str(x) for x in res.saved))
            if res.existing:
                parts.append("Already existed (not touched): " + ", ".join(x.name for x in res.existing))
            if res.skipped_invalid:
                parts.append("Broken file left in place: " + ", ".join(x.name for x in res.skipped_invalid))
                color = C.WARN
            if res.failed:
                parts.append("Failed:<br>" + "<br>".join(f"{pp.name}: {m}" for pp, m in res.failed))
                color = C.BAD
            self.say("<br>".join(parts) or "Nothing to do.", color)
            if res.saved:
                self.history.add_card(p.name, p.set_code, p.set_name, p.collector_number, self.scryfall_url(p),
                                      len(res.saved))

        def fail(e):
            self.progress.setVisible(False)
            self._unexpected(e)
        self.run(work, done, fail, on_progress=prog)

    # ----------------------------------------------------------- keyboard
    def eventFilter(self, obj: QObject, ev: QEvent) -> bool:
        if ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Left, Qt.Key_Right) \
                and ev.modifiers() == Qt.NoModifier and QApplication.activeWindow() is self:
            fw = QApplication.focusWidget()
            if isinstance(fw, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox)):
                return False
            if isinstance(fw, QComboBox) and fw.isEditable():
                return False
            if fw is self.combo:
                return False  # combo handles arrows itself (same list)
            self.step(-1 if ev.key() == Qt.Key_Left else 1)
            return True
        return super().eventFilter(obj, ev)
