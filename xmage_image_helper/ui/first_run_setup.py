from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout

from .directory_panel import DirectoryPanel


class FirstRunSetup(QDialog):
    """Shown on first launch and as the recovery screen when the saved folder is no longer valid."""

    def __init__(self, message: str, images: str, client: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("XMage Image Helper — Setup")
        self.setMinimumWidth(640)
        title = QLabel("Where does XMage keep its card images?")
        title.setObjectName("title")
        msg = QLabel(message)
        msg.setWordWrap(True)
        msg.setObjectName("muted")
        self.panel = DirectoryPanel()
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText("Continue")
        self.buttons.button(QDialogButtonBox.Ok).setObjectName("primary")
        lay = QVBoxLayout(self)
        for w in (title, msg, self.panel, self.buttons):
            lay.addWidget(w)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.panel.changed.connect(self._sync)
        self.panel.set_paths(images, client)

    def _sync(self):
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(self.panel.ok and self.panel.db_ok)
