from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
                               QWidget)

from ..services import xmage_card_db
from ..services.xmage_directory import derive_client_dir, validate_images_dir, zip_mode_warning

from . import colors as C


def _line(text: str, color: str) -> QLabel:
    l = QLabel(text)
    l.setWordWrap(True)
    l.setStyleSheet(f"color: {color};")
    return l


class DirectoryPanel(QWidget):
    """Choose + validate the XMage images folder (and the client folder holding the card database)."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.images_edit = QLineEdit()
        self.images_edit.setPlaceholderText("XMage 'images' folder (e.g. …\\mage-client\\plugins\\images)")
        self.client_edit = QLineEdit()
        self.client_edit.setPlaceholderText("XMage client folder (contains db and lib)")
        b1, b2, test = QPushButton("Browse…"), QPushButton("Browse…"), QPushButton("Test Directory")
        self.status = QVBoxLayout()
        g = QGridLayout()
        g.addWidget(QLabel("Images folder"), 0, 0)
        g.addWidget(self.images_edit, 0, 1)
        g.addWidget(b1, 0, 2)
        g.addWidget(QLabel("XMage client folder"), 1, 0)
        g.addWidget(self.client_edit, 1, 1)
        g.addWidget(b2, 1, 2)
        row = QHBoxLayout()
        row.addWidget(test)
        row.addStretch()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(g)
        lay.addLayout(row)
        lay.addLayout(self.status)
        b1.clicked.connect(self._browse_images)
        b2.clicked.connect(self._browse_client)
        test.clicked.connect(self.validate)
        self.ok = False
        self.db_ok = False

    def set_paths(self, images: str, client: str):
        self.images_edit.setText(images)
        self.client_edit.setText(client)
        self.validate()

    def images_dir(self) -> str:
        return self.images_edit.text().strip()

    def client_dir(self) -> str:
        return self.client_edit.text().strip()

    def _browse_images(self):
        d = QFileDialog.getExistingDirectory(self, "Select XMage 'images' folder", self.images_dir() or "")
        if d:
            self.images_edit.setText(str(Path(d)))
            derived = derive_client_dir(Path(d))
            if derived and not self.client_dir():
                self.client_edit.setText(str(derived))
            self.validate()

    def _browse_client(self):
        d = QFileDialog.getExistingDirectory(self, "Select XMage client folder", self.client_dir() or "")
        if d:
            self.client_edit.setText(str(Path(d)))
            self.validate()

    def _clear(self):
        while self.status.count():
            w = self.status.takeAt(0).widget()
            if w:
                w.deleteLater()

    def validate(self) -> bool:
        self._clear()
        img = self.images_dir()
        self.ok = False
        if not img:
            self.status.addWidget(_line("Choose the XMage images folder.", C.WARN))
        else:
            st = validate_images_dir(img)
            self.ok = st.ok
            if st.ok:
                self.status.addWidget(_line(f"OK    Images folder is valid and writable: {Path(img)}", C.OK))
            for e in st.errors:
                self.status.addWidget(_line("ERROR " + e, C.BAD))
            for w in st.warnings:
                self.status.addWidget(_line("NOTE  " + w, C.WARN))
            if st.ok:
                z = zip_mode_warning(Path(img))
                if z:
                    self.status.addWidget(_line("NOTE  " + z, C.BAD))
                if not self.client_dir():
                    d = derive_client_dir(Path(img))
                    if d:
                        self.client_edit.setText(str(d))
        cd = self.client_dir()
        self.db_ok = False
        if cd and not (Path(cd) / "db").is_dir():
            better = xmage_card_db.find_client_dir(Path(cd))
            if better:
                cd = str(better)
                self.client_edit.setText(cd)
            else:
                many = xmage_card_db.find_client_dirs(Path(cd))
                if len(many) > 1:
                    self.status.addWidget(_line("NOTE  Several XMage installs found inside this folder. Browse to the "
                                                "one you use:\n" + "\n".join(str(m) for m in many), C.WARN))
        if cd:
            probs = xmage_card_db.check_client_dir(Path(cd))
            if probs:
                for p in probs:
                    self.status.addWidget(_line("ERROR XMage client folder: " + p, C.BAD))
            else:
                self.db_ok = True
                self.status.addWidget(_line("OK    XMage card database and Java runtime found.", C.OK))
        elif img:
            self.status.addWidget(_line("ERROR The XMage client folder is required to look up the exact image "
                                        "file names. Browse for it (the folder with 'db' and 'lib').", C.BAD))
        self.changed.emit()
        return self.ok and self.db_ok
