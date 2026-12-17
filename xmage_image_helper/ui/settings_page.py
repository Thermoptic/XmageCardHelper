"""Settings, shown inside the main window in place of the deck column."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel,
                               QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from ..config.settings_store import Settings
from ..services import xmage_directory as xd
from . import colors as C
from .widgets import Combo
from .directory_panel import DirectoryPanel
from .theme import confirm, notify

ZIP_NAME = "Store images in zip files"  # the checkbox label in XMage: Preferences > Images


def _section(text: str) -> QLabel:
    l = QLabel(text)
    l.setObjectName("section")
    return l


def _text(html: str, muted: bool = False) -> QLabel:
    l = QLabel(html)
    l.setWordWrap(True)
    l.setTextFormat(Qt.RichText)
    l.setOpenExternalLinks(False)
    if muted:
        l.setObjectName("muted")
    return l


def _card(title: str, name: str = "card"):
    f = QFrame()
    f.setObjectName(name)
    v = QVBoxLayout(f)
    v.setContentsMargins(20, 18, 20, 20)
    v.setSpacing(12)
    v.addWidget(_section(title))
    return f, v


class SettingsPage(QWidget):
    saved = Signal(object)       # emits the new Settings
    theme_preview = Signal(str, str)  # mode, accent (applied live; main window reverts when you leave unsaved)
    closed = Signal()

    def __init__(self, settings: Settings):
        super().__init__()
        self.setObjectName("settingsPage")
        self.current = Settings(**settings.__dict__)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("plain")
        scroll.setWidget(body)
        v = QVBoxLayout(body)
        v.setContentsMargins(24, 22, 24, 12)
        v.setSpacing(16)
        v.addWidget(_section("SETTINGS"))

        # --- folders ------------------------------------------------------
        f, fv = _card("XMAGE FOLDERS")
        self.panel = DirectoryPanel()
        self.panel.setObjectName("plain")
        fv.addWidget(self.panel)
        v.addWidget(f)

        # --- ZIP mode -----------------------------------------------------
        z, zv = _card("XMAGE ZIP MODE", "zipcard")
        self.zip_state = _text("")
        zv.addWidget(self.zip_state)
        zv.addWidget(_text("<b>What is ZIP mode?</b><br>XMage can keep its card images in two ways. With ZIP mode "
                           "<b>on</b>, XMage packs each set into one ZIP file (like <code>ZNR.zip</code>) and reads "
                           "cards only from those ZIP files. With ZIP mode <b>off</b>, XMage reads normal image "
                           "files from folders (like <code>ZNR\\Archpriest of Iona.316.full.jpg</code>)."))
        zv.addWidget(_text("<b>Why does it have to be off?</b><br>This program saves normal image files into "
                           "folders. If ZIP mode is on, XMage never looks at those files, so the cards you download "
                           "here would still show up blank in XMage."))
        zv.addWidget(_text(f"<b>How to turn it off yourself</b><br>"
                           f"1. Open XMage and click <b>Preferences</b>.<br>"
                           f"2. Open the <b>GUI Images</b> tab.<br>"
                           f"3. Untick <b>{ZIP_NAME}</b> and save.<br>"
                           f"4. Restart XMage."))
        zv.addWidget(_text("<b>Or let XMage Image Helper do it</b><br>Use the button below. It changes that one XMage "
                           "setting for you. <b>Close XMage first</b>, then start it again afterwards. If XMage is "
                           "still open, it will switch ZIP mode back on when it closes. The setting is shared by "
                           "every XMage install on this computer."))
        warn = QFrame()
        warn.setObjectName("warnbox")
        wl = QVBoxLayout(warn)
        wl.setContentsMargins(16, 12, 16, 12)
        wl.addWidget(_text("<b>Good to know</b><br>If you already have card images inside ZIP files, XMage will "
                           "<b>not show them</b> while ZIP mode is off (for example in your existing decks). "
                           "Nothing is deleted and nothing is lost. To get everything back exactly as it was, turn "
                           f"ZIP mode on again (tick <b>{ZIP_NAME}</b> in XMage, or use the second button below) "
                           "and restart XMage."))
        zv.addWidget(warn)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.btn_off = QPushButton("Turn ZIP mode off")
        self.btn_off.setObjectName("primary")
        self.btn_on = QPushButton("Turn ZIP mode back on")
        self.btn_off.clicked.connect(lambda: self._change_zip(False))
        self.btn_on.clicked.connect(lambda: self._change_zip(True))
        row.addWidget(self.btn_off)
        row.addWidget(self.btn_on)
        row.addStretch()
        zv.addLayout(row)
        v.addWidget(z)

        # --- appearance ---------------------------------------------------
        a, av = _card("APPEARANCE")
        self.mode = Combo()
        self.mode.addItem("Light", "light")
        self.mode.addItem("Dark", "dark")
        self.swatches: dict[str, QPushButton] = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        sw_row = QHBoxLayout()
        sw_row.setSpacing(8)
        sw_row.setContentsMargins(0, 0, 0, 0)
        for name in C.ACCENTS:
            b = QPushButton()
            b.setCheckable(True)
            b.setFixedSize(30, 30)
            b.setToolTip(name)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, n=name: self._pick_accent(n))
            group.addButton(b)
            self.swatches[name] = b
            sw_row.addWidget(b)
        sw_row.addStretch()
        sw = QWidget()
        sw.setObjectName("plain")
        sw.setLayout(sw_row)
        form = QFormLayout()
        form.setVerticalSpacing(12)
        form.setHorizontalSpacing(18)
        form.addRow("Theme", self.mode)
        form.addRow("Accent colour", sw)
        av.addLayout(form)
        self.mode.currentIndexChanged.connect(self._theme_changed)
        v.addWidget(a)

        # --- downloads ----------------------------------------------------
        d, dv = _card("DOWNLOADS")
        self.quality = Combo()
        self.quality.addItem("Large (672\u00d7936, XMage's own choice)", "large")
        self.quality.addItem("Normal (488\u00d7680, smaller files)", "normal")
        self.hide = QCheckBox("Hide printings that XMage's card database does not contain")
        form2 = QFormLayout()
        form2.setHorizontalSpacing(18)
        form2.addRow("Image quality", self.quality)
        dv.addLayout(form2)
        dv.addWidget(self.hide)
        self.peek = QCheckBox("Hold the middle mouse button on a card to show it large")
        dv.addWidget(self.peek)
        dv.addWidget(_text("Changing a folder never moves or deletes existing XMage files.", muted=True))
        v.addWidget(d)
        v.addStretch(1)
        outer.addWidget(scroll, 1)

        # --- action bar -----------------------------------------------------
        bar = QWidget()
        bar.setObjectName("plain")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(24, 10, 24, 18)
        bl.setSpacing(8)
        self.btn_discard = QPushButton("Discard changes")
        self.btn_save = QPushButton("Save settings")
        self.btn_save.setObjectName("primary")
        self.btn_discard.clicked.connect(self.discard)
        self.btn_save.clicked.connect(self._save)
        bl.addStretch()
        bl.addWidget(self.btn_discard)
        bl.addWidget(self.btn_save)
        outer.addWidget(bar)

        self.panel.changed.connect(self.refresh_zip)
        self.accent = C.DEFAULT_ACCENT
        self.load(settings)

    # ---------------------------------------------------------- load / save
    def load(self, s: Settings):
        """Fill the form from saved settings."""
        self.current = Settings(**s.__dict__)
        self.mode.blockSignals(True)
        self.mode.setCurrentIndex(0 if s.theme == "light" else 1)
        self.mode.blockSignals(False)
        self.accent = s.accent if s.accent in C.ACCENTS else C.DEFAULT_ACCENT
        self.swatches[self.accent].setChecked(True)
        self.quality.setCurrentIndex(0 if s.quality == "large" else 1)
        self.hide.setChecked(s.hide_unavailable)
        self.peek.setChecked(s.middle_peek)
        self.panel.set_paths(s.images_dir, s.client_dir)
        self.repaint_theme_bits()

    def discard(self):
        self.theme_preview.emit(self.current.theme, self.current.accent)
        self.load(self.current)
        self.closed.emit()

    def _save(self):
        if not self.panel.validate():
            return
        s = self.current
        s.images_dir = self.panel.images_dir()
        s.client_dir = self.panel.client_dir()
        s.quality = self.quality.currentData()
        s.hide_unavailable = self.hide.isChecked()
        s.middle_peek = self.peek.isChecked()
        s.theme = self.mode.currentData()
        s.accent = self.accent
        self.saved.emit(s)

    # ---------------------------------------------------------------- theme
    def _pick_accent(self, name: str):
        self.accent = name
        self._theme_changed()

    def _theme_changed(self):
        self.theme_preview.emit(self.mode.currentData(), self.accent)
        self.repaint_theme_bits()

    def repaint_theme_bits(self):
        mode = self.mode.currentData()
        for name, b in self.swatches.items():
            col, _ = C.swatch(name, mode)
            b.setStyleSheet(
                f"QPushButton {{ background: {col}; border: 2px solid transparent; border-radius: 15px; padding: 0; }}"
                f"QPushButton:hover {{ border: 2px solid {C.BORDER2}; }}"
                f"QPushButton:checked {{ border: 3px solid {C.TEXT}; }}")
        self.refresh_zip()

    # ------------------------------------------------------------- ZIP mode
    def refresh_zip(self):
        on = xd.read_xmage_prefs().save_to_zip is True
        self.btn_off.setEnabled(on)
        self.btn_on.setEnabled(not on)
        if on:
            self.zip_state.setText(f'<span style="color:{C.BAD}"><b>Right now: ZIP mode is ON.</b></span> '
                                   "XMage ignores the image files this program saves, so it will not work yet.")
        else:
            self.zip_state.setText(f'<span style="color:{C.OK}"><b>Right now: ZIP mode is OFF.</b></span> '
                                   "XMage reads normal image files, which is what this program saves. All good.")

    def _change_zip(self, on: bool):
        if xd.xmage_running():
            notify(self, "XMage is running",
                                "XMage appears to be running. Close XMage first and try again. XMage keeps its "
                                "settings in memory and would undo this change when it closes.")
            return
        if on:
            text = ("This turns ZIP mode back on for every XMage install on this computer. Images this program "
                    "saved as normal files will stop showing in XMage, and images inside ZIP files show again. "
                    "Continue?")
        else:
            text = ("This turns ZIP mode off for every XMage install on this computer. Images that are only inside "
                    "ZIP files will stop showing in XMage until you turn ZIP mode on again. Nothing is deleted. "
                    "Make sure XMage is closed. Continue?")
        if not confirm(self, "Change ZIP mode", text):
            return
        ok, msg = xd.set_zip_mode(on)
        notify(self, "XMage ZIP mode", msg)
        self.panel.validate()
        self.refresh_zip()
