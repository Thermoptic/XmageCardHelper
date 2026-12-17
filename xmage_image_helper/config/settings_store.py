"""Persistent settings (JSON in %LOCALAPPDATA%\\XMageImageHelper)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

from .paths import app_data_dir


@dataclass
class Settings:
    images_dir: str = ""
    client_dir: str = ""     # XMage client folder (contains db/ and lib/); derived when possible
    quality: str = "large"   # large | normal
    hide_unavailable: bool = True
    middle_peek: bool = True   # hold the middle mouse button on a card to show it large
    theme: str = "light"     # light | dark
    accent: str = "Purple"   # a key of ui.colors.ACCENTS
    window_geometry: str = ""                          # base64 of QWidget.saveGeometry() (size, position, maximised)
    splitter_sizes: list = field(default_factory=list)  # widths of the deck/Settings and card columns
    db_tile: int = 170       # Database page: card size, names, grouping, sort order
    db_names: bool = True
    db_group: str = "Type"
    db_sort: str = "Name"
    db_desc: bool = False
    ed_tile: int = 150       # Deck Editor: card size, grouping, last folder
    ed_group: str = "Type"
    ed_view: str = "Image Grid"
    ed_sort: str = "Name"
    ed_desc: bool = False
    ed_search_open: bool = True
    ed_sep: bool = False              # Deck Editor: creatures in a row of their own above the other cards
    ed_side: int = 0                  # which page of the right panel: 0 search, 1 maybeboard, 2 imports
    ed_split: list = field(default_factory=list)   # widths of the deck and search halves
    ed_dir: str = ""


class SettingsStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = path or (app_data_dir() / "settings.json")

    def load(self) -> Settings:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            known = {k: v for k, v in raw.items() if k in Settings.__dataclass_fields__}
            s = Settings(**known)
        except (OSError, ValueError, TypeError):
            s = Settings()
        if s.quality not in ("large", "normal"):
            s.quality = "large"
        if s.theme not in ("light", "dark"):
            s.theme = "light"
        return s

    def save(self, s: Settings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(s), indent=2), encoding="utf-8")
        os.replace(tmp, self.path)
