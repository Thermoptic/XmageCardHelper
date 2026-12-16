"""Searching every card in XMage's own card database (one row per card name, with all its printings)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .xmage_naming import _norm

TYPES = ["Creature", "Planeswalker", "Land", "Artifact", "Enchantment", "Instant", "Sorcery", "Battle"]
RARITIES = ["Common", "Uncommon", "Rare", "Mythic"]
COLORS = ["White", "Blue", "Black", "Red", "Green", "Colorless", "Multicolor"]
_COLOR_LETTER = {"White": "W", "Blue": "U", "Black": "B", "Red": "R", "Green": "G"}


@dataclass
class Entry:
    name: str
    printings: list = field(default_factory=list)      # [XMageCard]; the first has the card's details

    @property
    def head(self):
        return self.printings[0]

    @property
    def type_line(self) -> str:
        h = self.head
        return " ".join(x for x in (h.supertypes, h.types) if x) + (f" — {h.subtypes}" if h.subtypes else "")


def build_catalog(index) -> list:
    """One Entry per distinct front-face card name, sorted by name."""
    by_name: dict = {}
    for c in index.all_cards():
        if c.night_card or c.split_half:
            continue
        e = by_name.get(c.name)
        if e is None:
            by_name[c.name] = Entry(c.name, [c])
        else:
            e.printings.append(c)
            if not e.head.types and c.types:       # take the details from a row that has them
                e.printings.insert(0, e.printings.pop())
    return sorted(by_name.values(), key=lambda e: _norm(e.name))


def search(catalog: list, text: str = "", color: str = "Any", type_: str = "Any", mv: str = "Any",
           rarity: str = "Any", owned_names: set | None = None, limit: int = 400) -> tuple:
    """(first `limit` matches, total matches). owned_names = normalised names to keep (None = no restriction)."""
    q = _norm(text.strip()) if text.strip() else ""
    found = []
    for e in catalog:
        h = e.head
        if q and q not in _norm(e.name):
            continue
        if owned_names is not None and _norm(e.name) not in owned_names:
            continue
        if type_ != "Any" and type_ not in h.types.split():
            continue
        if rarity != "Any" and not any(p.rarity == rarity for p in e.printings):
            continue
        if mv != "Any":
            want = 7 if mv.startswith("7") else int(mv)
            if (min(h.mana_value, 7)) != want:
                continue
        if color != "Any":
            cols = h.colors
            if color == "Colorless":
                if cols:
                    continue
            elif color == "Multicolor":
                if len(cols) < 2:
                    continue
            elif _COLOR_LETTER[color] not in cols:
                continue
        found.append(e)
    if q:      # exact name first, then names that start with the text, then the rest (stable, so still A-Z)
        found.sort(key=lambda e: 0 if _norm(e.name) == q else 1 if _norm(e.name).startswith(q) else 2)
    return found[:limit], len(found)
