from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from ..services import deck_scanner as ds
from ..services.deck_parser import parse_deck_text
from ..services.xmage_directory import validate_images_dir
from . import colors as C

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

        title = QLabel("DECK / LIST")
        title.setObjectName("section")
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(
            "Paste a card list, or open an XMage .dck file.\n\n"
            "1 [ZNR:316] Archpriest of Iona\n4 Lightning Bolt")
        self.text.setFixedHeight(120)
        self.text.setMinimumHeight(120)
        b_open = QPushButton("Open .dck file…")
        self.b_scan = QPushButton("Scan")
        self.b_scan.setObjectName("primary")
        b_open.clicked.connect(self.open_file)
        self.b_scan.clicked.connect(self.scan)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["QTY", "CARD", "PRINTING", "STATUS", "FILE"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setShowGrid(False)
        self.table.setTextElideMode(Qt.ElideMiddle)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.table.setFocusPolicy(Qt.NoFocus)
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

    def restyle(self):
        if self.items:
            self.fill()

    # ------------------------------------------------------------------
    def open_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "Open XMage deck", str(Path.home()),
                                           "XMage decks (*.dck);;All files (*)")
        if not f:
            return
        try:
            data = Path(f).read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            QMessageBox.warning(self, "Cannot open file", str(e))
            return
        self.text.setPlainText(data)
        self.scan()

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

        def fail(e):
            self.progress.setVisible(False)
            self.b_scan.setEnabled(True)
            self.summary.setText(span(f"Scan failed: {e}", C.BAD))
        m.run(work, done, fail, on_progress=lambda i, n, msg: self.summary.setText(span(msg, C.MUTED)))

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
        if QMessageBox.question(self, "Download", f"Download {n_files} image file(s) for {len(todo)} cards into\n"
                                f"{s.images_dir} ?") != QMessageBox.Yes:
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

        def fail(e):
            self.progress.setVisible(False)
            self.b_scan.setEnabled(True)
            self.summary.setText(span(f"Download failed: {e}", C.BAD))
        m.run(work, done, fail, on_progress=prog)
