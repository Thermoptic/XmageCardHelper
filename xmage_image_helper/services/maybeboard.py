"""The maybeboard: one list of cards you might play, shared by every deck. Kept in maybeboard.json."""
from __future__ import annotations

import json
import os
from pathlib import Path


class Maybeboard:
    def __init__(self, path: Path):
        self.path = path
        self.cards: list = []          # [{"name", "set", "number"}], newest last
        self.load()

    def load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.cards = [{"name": str(c["name"]), "set": str(c.get("set") or ""), "number": str(c.get("number") or "")}
                          for c in raw.get("cards", []) if isinstance(c, dict) and c.get("name")]
        except (OSError, ValueError, AttributeError, TypeError):
            self.cards = []

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"cards": self.cards}, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass

    def find(self, name: str):
        n = name.strip().lower()
        return next((c for c in self.cards if c["name"].lower() == n), None)

    def add(self, name: str, set_code: str = "", number: str = "") -> bool:
        """Add a card (one entry per card name). Returns False when it was already there."""
        got = self.find(name)
        if got is not None:
            if set_code and number and not got["number"]:
                got["set"], got["number"] = set_code.upper(), number
                self.save()
            return False
        self.cards.append({"name": name, "set": (set_code or "").upper(), "number": number or ""})
        self.save()
        return True

    def remove(self, name: str) -> None:
        got = self.find(name)
        if got is not None:
            self.cards.remove(got)
            self.save()
