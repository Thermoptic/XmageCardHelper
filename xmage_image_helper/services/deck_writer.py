"""A deck being edited, and writing it as an XMage .dck file.

The format follows XMage's own exporter (XmageDeckExporter): optional NAME:/AUTHOR: lines, then one line per distinct
card in the main deck ("3 [ELD:331] Arcane Signet"), then the sideboard ("SB: 1 [ZNR:91] Name"). Layout lines are
optional and not written. A commander is simply a sideboard card."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from .deck_parser import parse_deck_text

NAME_RE = re.compile(r"^\s*NAME:(.*)$", re.I | re.M)
AUTHOR_RE = re.compile(r"^\s*AUTHOR:(.*)$", re.I | re.M)


@dataclass
class DeckCard:
    name: str
    set_code: str = ""          # XMage set code, upper case ("" = unknown printing)
    number: str = ""            # XMage collector number
    main: int = 0
    side: int = 0

    @property
    def key(self) -> str:
        if self.set_code and self.number:
            return f"{self.set_code.upper()}|{self.number.lower()}"
        return f"?|{self.name.lower()}"


@dataclass
class Deck:
    name: str = ""
    author: str = ""
    cards: list = field(default_factory=list)      # [DeckCard], in the order they were added

    # -- editing
    def find(self, key: str) -> Optional[DeckCard]:
        return next((c for c in self.cards if c.key == key), None)

    def add(self, name: str, set_code: str, number: str, n: int = 1, side: bool = False) -> DeckCard:
        probe = DeckCard(name, set_code.upper(), number)
        c = self.find(probe.key)
        if c is None:
            c = probe
            self.cards.append(c)
        if side:
            c.side = max(0, c.side + n)
        else:
            c.main = max(0, c.main + n)
        self._prune()
        return c

    def move(self, key: str, to_side: bool, n: int = 1) -> None:
        c = self.find(key)
        if c is None:
            return
        if to_side:
            n = min(n, c.main)
            c.main, c.side = c.main - n, c.side + n
        else:
            n = min(n, c.side)
            c.side, c.main = c.side - n, c.main + n
        self._prune()

    def remove(self, key: str, side: bool) -> None:
        c = self.find(key)
        if c:
            if side:
                c.side = 0
            else:
                c.main = 0
        self._prune()

    def _prune(self) -> None:
        self.cards = [c for c in self.cards if c.main > 0 or c.side > 0]

    @property
    def main_count(self) -> int:
        return sum(c.main for c in self.cards)

    @property
    def side_count(self) -> int:
        return sum(c.side for c in self.cards)

    def unresolved(self) -> list:
        """Cards without a set and number. XMage ignores such lines, so they must be resolved before saving."""
        return [c for c in self.cards if not (c.set_code and c.number)]

    def resolve(self, resolver) -> list:
        """Give every card without a printing one, using resolver(name) -> (set, number) or None.
        Returns the cards that could not be resolved. Cards of the same name and printing are merged."""
        for c in self.unresolved():
            got = resolver(c.name)
            if got:
                c.set_code, c.number = got[0].upper(), got[1]
        merged = []
        for c in self.cards:
            same = next((x for x in merged if x.key == c.key and c.set_code), None)
            if same:
                same.main += c.main
                same.side += c.side
            else:
                merged.append(c)
        self.cards = merged
        return self.unresolved()

    # -- file format
    def to_text(self) -> str:
        out = []
        if self.name.strip():
            out.append(f"NAME:{self.name.strip()}")
        if self.author.strip():
            out.append(f"AUTHOR:{self.author.strip()}")
        for c in self.cards:
            if c.main:
                out.append(self._line(c, c.main, False))
        for c in self.cards:
            if c.side:
                out.append(self._line(c, c.side, True))
        return "\n".join(out) + "\n"

    @staticmethod
    def _line(c: DeckCard, n: int, side: bool) -> str:
        where = f"[{c.set_code}:{c.number}] " if c.set_code and c.number else ""
        return f"{'SB: ' if side else ''}{n} {where}{c.name}"

    @classmethod
    def from_text(cls, text: str) -> "Deck":
        d = cls()
        m = NAME_RE.search(text)
        d.name = m.group(1).strip() if m else ""
        m = AUTHOR_RE.search(text)
        d.author = m.group(1).strip() if m else ""
        for e in parse_deck_text(text):
            d.add(e.name, e.set_code or "", e.number or "", e.qty, e.sideboard)
        return d


def write_dck(path, deck: Deck) -> None:
    """Writes the file the way XMage does (Windows line endings, UTF-8)."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(deck.to_text().replace("\n", "\r\n"))


def read_dck(path) -> Deck:
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        return Deck.from_text(f.read())
