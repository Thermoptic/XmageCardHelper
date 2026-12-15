"""Log of deck downloads (history.json next to the program)."""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

MAX_PER_KIND = 20   # newest 20 decks and newest 20 single cards are kept; older ones are dropped
KINDS = ("deck", "card")


class HistoryStore:
    def __init__(self, path: Path):
        self.path = path

    def load(self, kind: Optional[str] = None) -> list:
        """Newest first. kind: "deck", "card" or None for both."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            items = [d for d in data if isinstance(d, dict) and "id" in d]
        except (OSError, ValueError, TypeError):
            items = []
        for d in items:
            d.setdefault("kind", "deck")
        items.sort(key=lambda d: d.get("date", ""), reverse=True)
        return [d for d in items if kind in (None, d["kind"])]

    def _trimmed(self, items: list) -> list:
        """Newest first in, at most MAX_PER_KIND per kind out."""
        seen = {k: 0 for k in KINDS}
        out = []
        for d in items:
            k = d.get("kind", "deck")
            seen[k] = seen.get(k, 0) + 1
            if seen[k] <= MAX_PER_KIND:
                out.append(d)
        return out

    def _save(self, items: list) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def add(self, name: str, deck_path: Optional[str], text: str, images: int, cards: int, failed: int = 0,
            colors: str = "") -> dict:
        entry = {"id": uuid.uuid4().hex, "name": name, "path": deck_path or "", "text": text,
                 "date": datetime.now().isoformat(timespec="seconds"), "images": images, "cards": cards,
                 "failed": failed, "colors": colors, "kind": "deck"}
        # the same deck again (same name, file and text) replaces its old entry instead of piling up
        same = lambda d: (d["kind"] == "deck" and d.get("name") == name and d.get("path", "") == entry["path"]
                          and d.get("text") == text)
        keep_colors = next((d.get("colors", "") for d in self.load("deck") if same(d)), "")
        entry["colors"] = colors or keep_colors
        self._save(self._trimmed([entry] + [d for d in self.load() if not same(d)]))
        return entry

    def add_card(self, name: str, set_code: str, set_name: str, number: str, url: str, images: int) -> dict:
        entry = {"id": uuid.uuid4().hex, "kind": "card", "name": name, "set": set_code.upper(), "set_name": set_name,
                 "number": number, "url": url, "images": images,
                 "date": datetime.now().isoformat(timespec="seconds")}
        self._save(self._trimmed([entry] + self.load()))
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
