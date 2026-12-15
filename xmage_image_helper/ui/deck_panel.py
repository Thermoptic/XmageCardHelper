from __future__ import annotations

from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from PySide6.QtCore import QPoint, QUrl, Qt
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from ..services import cardmarket_import as cm
from ..services import deck_scanner as ds
from ..services.deck_parser import parse_deck_text
from ..services.xmage_directory import validate_images_dir
from . import colors as C
from ..services import deck_colors as ds_colors
from .theme import confirm, notify, styled_menu

def status_colors() -> dict:
    return {ds.HAVE: C.OK, ds.MISSING: C.WARN, ds.BROKEN: C.WARN, ds.UNSUPPORTED: C.BAD, ds.UNKNOWN: C.BAD}


LABEL = {ds.HAVE: "Have it", ds.MISSING: "Missing", ds.BROKEN: "Broken file", ds.UNSUPPORTED: "Not possible",
         ds.UNKNOWN: "Not found"}


def span(text: str, color: str) -> str:
    return f'<span style="color:{color}">{text}</span>'


class DeckPanel(QFrame):
    """Paste a card list or open an XMage .dck file, see what is missing, download it."""

    def __init__(self, main):
        super().__init__()
        self.setObjectName("colDeck")
        self.main = main
        self.items: list = []
        self.colors = ""   # commander colour identity of the loaded deck
        self.deck_name = None   # name for the history when the list did not come from a file (Cardmarket import)
        self.source_path = None   # the .dck file the text came from (None for a pasted list)
        self._loading = False

        title = QLabel("DECK / LIST")
        title.setObjectName("section")
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(
            "Paste a card list, or import an XMage .dck file.\n\n"
            "1 [ZNR:316] Archpriest of Iona\n4 Lightning Bolt")
        self.text.setFixedHeight(120)
        self.text.setMinimumHeight(120)
        b_open = QPushButton("Import .dck file…")
        b_cm = QPushButton("Import Cardmarket .csv")
        b_cm.setToolTip("Add the cards of a Cardmarket shipment / article export (.csv) to the list")
        self.b_scan = QPushButton("Scan")
        self.b_scan.setObjectName("primary")
        self.text.textChanged.connect(self._text_edited)
        b_open.clicked.connect(self.open_file)
        b_cm.clicked.connect(self.import_cardmarket)
        self.b_scan.clicked.connect(self.scan)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["QTY", "CARD", "PRINTING", "STATUS", "FILE"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.setTextElideMode(Qt.ElideMiddle)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)   # smooth mouse-wheel scrolling
        self.table.verticalScrollBar().setSingleStep(24)
        self.table.setFocusPolicy(Qt.StrongFocus)   # so the arrow keys work after a click
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(30)
        h = self.table.horizontalHeader()
        h.setHighlightSections(False)
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for i in (0, 2, 3):
            h.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.Interactive)
        h.setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.setColumnWidth(1, 210)
        self.table.itemSelectionChanged.connect(self._row_selected)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu)
        self.table.cellDoubleClicked.connect(lambda r, c: self.show_in_preview(r))

        self.summary = QLabel("")
        self.summary.setTextFormat(Qt.RichText)
        self.summary.setWordWrap(True)
        self.replace_cb = QCheckBox("Replace broken files")
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(120)
        self.progress.setVisible(False)
        self.b_dl = QPushButton("Download missing")
        self.b_dl.setObjectName("primary")
        self.b_dl.setEnabled(False)
        self.b_dl.clicked.connect(self.download)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(b_open)
        top.addWidget(b_cm)
        top.addWidget(self.b_scan)
        top.addStretch()
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        bottom.addWidget(self.replace_cb)
        bottom.addStretch()
        bottom.addWidget(self.progress)
        bottom.addWidget(self.b_dl)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(12)
        lay.addWidget(title)
        lay.addWidget(self.text)
        lay.addLayout(top)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.summary)
        lay.addLayout(bottom)

    # ------------------------------------------------- per-card actions
    @staticmethod
    def scryfall_url(it) -> str:
        p = it.printing
        if p:
            return f"https://scryfall.com/card/{p.set_code.lower()}/{quote(p.collector_number)}"
        return "https://scryfall.com/search?q=" + quote('!"' + it.name + '"')

    @staticmethod
    def deck_line(it) -> str:
        sb = "SB:" if it.sideboard else ""
        if it.set_code:
            return f"{sb}{it.qty} [{it.set_code}:{it.number}] {it.name}"
        return f"{sb}{it.qty} {it.name}"

    def _row_selected(self):
        """Selecting a card you already have shows it straight from your XMage folder (no Scryfall lookup)."""
        rows = self.table.selectionModel().selectedRows()
        if not rows or not 0 <= rows[0].row() < len(self.items):
            return
        it = self.items[rows[0].row()]
        if it.status == ds.HAVE and it.printing and not self.main._busy:
            self.main.show_local(it.printing)

    def show_in_preview(self, row: int):
        if not 0 <= row < len(self.items):
            return
        it = self.items[row]
        self.main.input.setText(self.scryfall_url(it) if it.printing else it.name)
        self.main.find_card()

    def context_menu(self, pos: QPoint):
        row = self.table.rowAt(pos.y())
        if not 0 <= row < len(self.items):
            return
        self.table.selectRow(row)
        it = self.items[row]
        clip = QGuiApplication.clipboard()
        menu = styled_menu(self)
        act_show = menu.addAction("Show in preview")
        menu.addSeparator()
        act_url = menu.addAction("Copy Scryfall URL")
        act_name = menu.addAction("Copy card name")
        act_line = menu.addAction("Copy as deck line")
        files = [f.path for f in it.plan.files] if it.plan and it.plan.supported else []
        act_path = menu.addAction("Copy image file path" + ("s" if len(files) > 1 else ""))
        act_path.setEnabled(bool(files))
        menu.addSeparator()
        act_web = menu.addAction("Open on Scryfall")
        folder = files[0].parent if files else None
        act_folder = menu.addAction("Open image folder")
        act_folder.setEnabled(bool(folder and folder.is_dir()))
        menu.addSeparator()
        todo = it.files_to_get()
        act_dl = menu.addAction("Download this card" if todo else "Download this card (nothing missing)")
        act_dl.setEnabled(bool(todo) and it.status in (ds.MISSING, ds.BROKEN) and not self.main._busy)
        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen is act_show:
            self.show_in_preview(row)
        elif chosen is act_url:
            clip.setText(self.scryfall_url(it))
        elif chosen is act_name:
            clip.setText(it.name)
        elif chosen is act_line:
            clip.setText(self.deck_line(it))
        elif chosen is act_path:
            clip.setText("\n".join(str(f) for f in files))
        elif chosen is act_web:
            QDesktopServices.openUrl(QUrl(self.scryfall_url(it)))
        elif chosen is act_folder and folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        elif chosen is act_dl:
            self.download_one(it)

    def download_one(self, it):
        m = self.main
        if not validate_images_dir(m.settings.images_dir).ok:
            self._ready()
            return
        images_dir, replace = Path(m.settings.images_dir), self.replace_cb.isChecked()
        m.set_busy(True)
        m.say(f"Downloading {it.name}…")

        def work(progress):
            return ds.download_missing([it], images_dir, m.client, replace_invalid=replace)

        def done(res):
            m.set_busy(False)
            self.fill()
            if res["failed"]:
                m.say("Failed: " + "; ".join(x for _, x in res["failed"][:3]), C.BAD)
            elif res["skipped_invalid"]:
                m.say(f"{it.name}: broken file left in place (tick 'Replace broken files').", C.WARN)
            else:
                m.say(f"Saved {len(res['saved'])} file(s) for {it.name}.", C.OK)
            m.refresh_dir_status()
            m.show_current()

        def fail(e):
            m.set_busy(False)
            m.say(f"Download failed: {e}", C.BAD)
        m.run(work, done, fail, on_progress=lambda i, n, msg: None)

    def _text_edited(self):
        if not self._loading:
            self.source_path = None
            self.deck_name = None

    def load_deck(self, text: str, path=None):
        """Put a deck list in the box and scan it."""
        self._loading = True
        self.text.setPlainText(text)
        self._loading = False
        self.source_path = path
        self.deck_name = None
        self.scan()

    def restyle(self):
        if self.items:
            self.fill()

    # ------------------------------------------------------------------
    def open_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "Import XMage deck", str(Path.home()),
                                           "XMage decks (*.dck);;All files (*)")
        if not f:
            return
        try:
            data = Path(f).read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            notify(self, "Cannot open file", str(e))
            return
        self.load_deck(data, Path(f))

    def import_cardmarket(self):
        """Add the cards of a Cardmarket article export (.csv) to the list. Press Scan afterwards."""
        m = self.main
        f, _ = QFileDialog.getOpenFileName(self, "Import Cardmarket export", str(Path.home()),
                                           "Cardmarket export (*.csv);;All files (*)")
        if not f:
            return
        try:
            articles = cm.read_articles(f)
        except (OSError, ValueError) as e:
            notify(self, "Cannot import file", str(e))
            return
        if not articles:
            self.summary.setText(span("No cards found in that file.", C.WARN))
            return
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.b_scan.setEnabled(False)

        def work(progress):
            return cm.to_deck_lines(articles, m.client, progress)

        def done(res):
            lines, missing = res
            self.progress.setVisible(False)
            self.b_scan.setEnabled(True)
            if lines:
                old = self.text.toPlainText().rstrip()
                self._loading = True
                self.text.setPlainText((old + "\n" if old else "") + "\n".join(lines))
                self._loading = False
                self.source_path = None
                self.deck_name = "Cardmarket Import " + datetime.now().strftime("%Y-%m-%d")
                m.history.add(self.deck_name, None, self.text.toPlainText(), 0, len(lines))
            msg = span(f"Added {len(lines)} card(s) from {Path(f).name}. Press Scan to check them.", C.OK)
            if missing:
                msg += " " + span(f"{len(missing)} not found on Scryfall (Cardmarket id: {', '.join(missing[:5])}).",
                                  C.WARN)
            self.summary.setText(msg)

        def fail(e):
            self.progress.setVisible(False)
            self.b_scan.setEnabled(True)
            self.summary.setText(span(f"Import failed: {e}", C.BAD))
        m.run(work, done, fail, on_progress=lambda i, n, msg: self.summary.setText(span(msg, C.MUTED)))

    def _ready(self) -> bool:
        s = self.main.settings
        if self.main.index is None:
            self.summary.setText(span(self.main.index_msg or "XMage card database not loaded yet.", C.WARN))
            return False
        if not s.images_dir or not validate_images_dir(s.images_dir).ok:
            self.summary.setText(span("The XMage images folder is not usable — see Settings.", C.BAD))
            return False
        return True

    def scan(self):
        entries = parse_deck_text(self.text.toPlainText())
        if not entries:
            self.summary.setText(span("No cards found in the text.", C.WARN))
            return
        if not self._ready():
            return
        m = self.main
        self.b_scan.setEnabled(False)
        self.b_dl.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        images_dir, quality = Path(m.settings.images_dir), m.settings.quality

        def work(progress):
            return ds.scan(entries, m.index, images_dir, m.client, quality, progress)

        def done(items):
            self.progress.setVisible(False)
            self.b_scan.setEnabled(True)
            self.items = items
            self.fill()
            self._find_colors()

        def fail(e):
            self.progress.setVisible(False)
            self.b_scan.setEnabled(True)
            self.summary.setText(span(f"Scan failed: {e}", C.BAD))
        m.run(work, done, fail, on_progress=lambda i, n, msg: self.summary.setText(span(msg, C.MUTED)))

    def _find_colors(self):
        """Look up the commander's colour identity in the background and store it in the history."""
        m = self.main
        items, self.colors = list(self.items), ""
        path = str(self.source_path) if self.source_path else None
        text = self.text.toPlainText()
        if not ds_colors.commander_items(items):
            return

        def done(colors):
            if text != self.text.toPlainText():
                return
            self.colors = colors
            if colors and m.history.set_colors(path, text, colors) and m.stack.currentWidget() is m.history_page:
                m.history_page.refresh()
        m.run(lambda: ds_colors.commander_colors(items, m.client), done, lambda e: None)

    def fill(self):
        self.table.setRowCount(len(self.items))
        counts = {}
        COLORS = status_colors()
        for r, it in enumerate(self.items):
            counts[it.status] = counts.get(it.status, 0) + 1
            if it.status == ds.HAVE:
                detail = "already in your XMage folder"
            elif it.status in (ds.MISSING, ds.BROKEN) and it.plan:
                detail = "; ".join(str(f.path.relative_to(it.plan.files[0].path.parents[1]))
                                   for f in it.files_to_get())
                if it.note:
                    detail += f"  ({it.note})"
            else:
                detail = it.note
            cells = [str(it.qty) + ("  SB" if it.sideboard else ""), it.name, it.printing_label,
                     LABEL[it.status], detail]
            for c, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                cell.setToolTip(text)
                if c == 3:
                    cell.setForeground(QColor(COLORS[it.status]))
                elif c in (0, 2, 4):
                    cell.setForeground(QColor(C.MUTED))
                self.table.setItem(r, c, cell)
        todo = sum(1 for it in self.items if it.status in (ds.MISSING, ds.BROKEN))
        parts = [span(f"{v} {LABEL[k].lower()}", COLORS[k]) for k, v in counts.items()]
        total = sum(it.qty for it in self.items)
        self.summary.setText(f"{len(self.items)} different cards ({total} total) · " + " · ".join(parts))
        self.b_dl.setText(f"Download missing ({todo})")
        self.b_dl.setEnabled(todo > 0)

    def download(self):
        m = self.main
        s = m.settings
        if not validate_images_dir(s.images_dir).ok:
            self._ready()
            return
        todo = [it for it in self.items if it.status in (ds.MISSING, ds.BROKEN)]
        if not todo:
            return
        n_files = sum(len(it.files_to_get()) for it in todo)
        if not confirm(self, "Download", f"Download {n_files} image file(s) for {len(todo)} cards into\n"
                                f"{s.images_dir} ?"):
            return
        self.b_dl.setEnabled(False)
        self.b_scan.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, len(todo))
        replace = self.replace_cb.isChecked()
        images_dir = Path(s.images_dir)

        def work(progress):
            return ds.download_missing(self.items, images_dir, m.client, replace_invalid=replace, progress=progress)

        def prog(i, n, msg):
            self.progress.setRange(0, max(n, 1))
            self.progress.setValue(i)
            self.summary.setText(span(msg, C.MUTED))

        def done(res):
            self.progress.setVisible(False)
            self.b_scan.setEnabled(True)
            self.fill()
            msg = span(f"Saved {len(res['saved'])} file(s).", C.OK)
            if res["skipped_invalid"]:
                msg += " " + span(f"{len(res['skipped_invalid'])} broken file(s) left in place.", C.WARN)
            if res["failed"]:
                msg += " " + span(f"{len(res['failed'])} failed: " + "; ".join(x for _, x in res["failed"][:5]), C.BAD)
            self.summary.setText(msg + "<br>" + self.summary.text())
            m.refresh_dir_status()
            if res["saved"] or res["failed"]:
                name = self.deck_name or (self.source_path.stem if self.source_path else "Pasted list")
                m.history.add(name, str(self.source_path) if self.source_path else None,
                              self.text.toPlainText(), len(res["saved"]), len(self.items), len(res["failed"]), self.colors)

        def fail(e):
            self.progress.setVisible(False)
            self.b_scan.setEnabled(True)
            self.summary.setText(span(f"Download failed: {e}", C.BAD))
        m.run(work, done, fail, on_progress=prog)
