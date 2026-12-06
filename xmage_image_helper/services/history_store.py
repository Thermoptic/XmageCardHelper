"""Log of deck downloads (history.json next to the program)."""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

MAX_ENTRIES = 300


class HistoryStore:
    def __init__(self, path: Path):
        self.path = path

    def load(self) -> list:
        """Newest first."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            items = [d for d in data if isinstance(d, dict) and "id" in d]
        except (OSError, ValueError, TypeError):
            items = []
        return sorted(items, key=lambda d: d.get("date", ""), reverse=True)

    def _save(self, items: list) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def add(self, name: str, deck_path: Optional[str], text: str, images: int, cards: int, failed: int = 0,
            colors: str = "") -> dict:
        entry = {"id": uuid.uuid4().hex, "name": name, "path": deck_path or "", "text": text,
                 "date": datetime.now().isoformat(timespec="seconds"), "images": images, "cards": cards,
                 "failed": failed, "colors": colors}
        self._save(([entry] + self.load())[:MAX_ENTRIES])
        return entry

    def set_colors(self, deck_path: Optional[str], text: str, colors: str) -> bool:
        """Fill in the colours of the newest entry for this deck (same file, or same pasted text)."""
        items = self.load()
        for e in items:
            if (deck_path and e.get("path") == deck_path) or (not deck_path and not e.get("path") and e.get("text") == text):
                if e.get("colors") != colors:
                    e["colors"] = colors
                    self._save(items)
                    return True
                return False
        return False

    def remove(self, entry_id: str) -> None:
        self._save([d for d in self.load() if d["id"] != entry_id])

    def clear(self) -> None:
        self._save([])
