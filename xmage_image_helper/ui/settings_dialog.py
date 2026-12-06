from __future__ import annotations

from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QPushButton, QVBoxLayout, QWidget)

from ..config.settings_store import Settings
from . import colors as C
from .directory_panel import DirectoryPanel


def _section(text: str) -> QLabel:
    l = QLabel(text)
    l.setObjectName("section")
    return l


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None, on_theme=None):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(660)
        self._on_theme = on_theme
        self.panel = DirectoryPanel()

        # appearance ---------------------------------------------------
        self.mode = QComboBox()
        self.mode.addItem("Light", "light")
        self.mode.addItem("Dark", "dark")
        self.mode.setCurrentIndex(0 if settings.theme == "light" else 1)
        self.accent = settings.accent if settings.accent in C.ACCENTS else C.DEFAULT_ACCENT
        self.swatches: dict[str, QPushButton] = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        sw_row = QHBoxLayout()
        sw_row.setSpacing(8)
        for name in C.ACCENTS:
            b = QPushButton()
            b.setCheckable(True)
            b.setFixedSize(30, 30)
            b.setToolTip(name)
            b.setChecked(name == self.accent)
            b.clicked.connect(lambda _=False, n=name: self._pick_accent(n))
            group.addButton(b)
            self.swatches[name] = b
            sw_row.addWidget(b)
        sw_row.addStretch()
        sw = QWidget()
        sw.setObjectName("plain")
        sw.setLayout(sw_row)
        sw_row.setContentsMargins(0, 0, 0, 0)
        self.mode.currentIndexChanged.connect(self._theme_changed)
        self._paint_swatches()

        appearance = QFormLayout()
        appearance.setVerticalSpacing(10)
        appearance.addRow("Theme", self.mode)
        appearance.addRow("Accent colour", sw)

        # downloads ----------------------------------------------------
        self.quality = QComboBox()
        self.quality.addItem("Large (672×936, XMage's own choice)", "large")
        self.quality.addItem("Normal (488×680, smaller files)", "normal")
        self.quality.setCurrentIndex(0 if settings.quality == "large" else 1)
        self.hide = QCheckBox("Hide printings that XMage's card database does not contain")
        self.hide.setChecked(settings.hide_unavailable)
        note = QLabel("Changing the folder never moves or deletes existing XMage files.")
        note.setObjectName("muted")
        form = QFormLayout()
        form.addRow("Image quality", self.quality)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(12)
        lay.addWidget(_section("XMAGE FOLDERS"))
        lay.addWidget(self.panel)
        lay.addSpacing(6)
        lay.addWidget(_section("APPEARANCE"))
        lay.addLayout(appearance)
        lay.addSpacing(6)
        lay.addWidget(_section("DOWNLOADS"))
        lay.addLayout(form)
        lay.addWidget(self.hide)
        lay.addWidget(note)
        lay.addSpacing(6)
        lay.addWidget(self.buttons)
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)
        self.panel.set_paths(settings.images_dir, settings.client_dir)

    # -------------------------------------------------------------- theme
    def _paint_swatches(self):
        mode = self.mode.currentData()
        for name, b in self.swatches.items():
            col, _ = C.swatch(name, mode)
            b.setStyleSheet(
                f"QPushButton {{ background: {col}; border: 2px solid transparent; border-radius: 15px; padding: 0; }}"
                f"QPushButton:hover {{ border: 2px solid {C.BORDER2}; }}"
                f"QPushButton:checked {{ border: 3px solid {C.TEXT}; }}")

    def _pick_accent(self, name: str):
        self.accent = name
        self._emit_theme()

    def _theme_changed(self):
        self._emit_theme()

    def _emit_theme(self):
        if self._on_theme:
            self._on_theme(self.mode.currentData(), self.accent)  # live preview; main window reverts on Cancel
        self._paint_swatches()

    # ------------------------------------------------------------- dialog
    def _accept(self):
        if self.panel.validate():
            self.accept()

    def apply_to(self, s: Settings) -> Settings:
        s.images_dir = self.panel.images_dir()
        s.client_dir = self.panel.client_dir()
        s.quality = self.quality.currentData()
        s.hide_unavailable = self.hide.isChecked()
        s.theme = self.mode.currentData()
        s.accent = self.accent
        return s
