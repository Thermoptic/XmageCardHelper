"""The card images you have in the XMage folder, read from disk, plus card details for sorting and grouping.

Files are found by walking <images>/<SET>/*.full.jpg. XMage's own card database turns a file name back into a card
(set, collector number, name). Details such as type, colour, rarity and artist are not on disk, so they are fetched
once from Scryfall and cached in cache/card_meta.json; the images themselves are always read from disk."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from ..config.paths import app_data_dir
from .deck_parser import parse_deck_text
from .xmage_naming import _norm, image_file_name, xmage_to_scryfall_number

COLOR_NAMES = {"W": "White", "U": "Blue", "B": "Black", "R": "Red", "G": "Green"}
TYPE_ORDER = ["Creature", "Planeswalker", "Land", "Artifact", "Enchantment", "Instant", "Sorcery", "Battle", "Other"]
RARITY_ORDER = ["mythic", "rare", "uncommon", "common", "special", "bonus"]


@dataclass
class LibCard:
    set_code: str          # XMage set code (folder name)
    number: str            # XMage collector number
    name: str
    path: Path
    mtime: float = 0.0
    meta: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.set_code}|{self.number.lower()}"

    @property
    def label(self) -> str:
        return f"{self.set_code} #{self.number}"


# --------------------------------------------------------------------------------------------- scanning
def scan_library(images_dir, index) -> list:
    """Every loose card image in the XMage folder, one entry per card (back faces are skipped)."""
    root = Path(images_dir)
    cards = []
    if not root.is_dir() or index is None:
        return cards
    by_set: dict = {}
    for c in index.all_cards():
        by_set.setdefault(c.set_code, []).append(c)
    for entry in sorted(os.scandir(root), key=lambda e: e.name):
        if not entry.is_dir():
            continue
        folder = entry.name.upper()
        rows = by_set.get(folder) or by_set.get("CON" if folder == "COX" else folder) or []
        if not rows:
            continue
        files = {}
        try:
            for f in os.scandir(entry.path):
                if f.name.lower().endswith(".full.jpg") and f.is_file():
                    files[f.name] = f
        except OSError:
            continue
        if not files:
            continue
        for c in rows:
            if c.night_card or c.split_half:
                continue
            fname = image_file_name(c.name, c.card_number, c.various_art)
            f = files.get(fname)
            if f is None:
                continue
            try:
                mtime = f.stat().st_mtime
            except OSError:
                mtime = 0.0
            cards.append(LibCard(c.set_code, c.card_number, c.name, Path(f.path), mtime))
    return cards


# --------------------------------------------------------------------------------------------- card details
class MetaStore:
    """cache/card_meta.json: details per card, fetched from Scryfall once."""
    FIELDS = ("type_line", "colors", "color_identity", "cmc", "rarity", "artist", "set_name", "released_at")

    def __init__(self, path: Optional[Path] = None):
        self.path = path or (app_data_dir() / "cache" / "card_meta.json")
        self.data: dict = {}
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def attach(self, cards: list) -> list:
        """Put the cached details on the cards. Returns the cards that have none yet."""
        missing = []
        for c in cards:
            m = self.data.get(c.key)
            if m is None:
                missing.append(c)
            else:
                c.meta = m
        return missing

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def fetch(self, cards: list, client, progress=None) -> int:
        """Ask Scryfall for the cards without details (75 per request). Returns how many were filled in."""
        done = 0
        for i in range(0, len(cards), 75):
            chunk = cards[i:i + 75]
            ids = [{"set": c.set_code.lower(), "collector_number": xmage_to_scryfall_number(c.number)}
                   for c in chunk]
            found, _ = client.collection(ids)
            got = {(d.get("set", "").lower(), d.get("collector_number", "").lower()): d for d in found}
            for c in chunk:
                d = got.get((c.set_code.lower(), xmage_to_scryfall_number(c.number).lower()))
                if d is None:
                    d = got.get((c.set_code.lower(), c.number.lower()))
                face = (d.get("card_faces") or [{}])[0] if d else {}
                if d:
                    m = {k: d.get(k, face.get(k)) for k in self.FIELDS}
                    if not m.get("type_line"):
                        m["type_line"] = face.get("type_line", "")
                    if m.get("colors") is None:
                        m["colors"] = face.get("colors") or []
                    if m.get("artist") is None:
                        m["artist"] = face.get("artist") or ""
                else:
                    m = {"unknown": True}      # not on Scryfall under this number: do not ask again
                self.data[c.key] = m
                c.meta = m
            done += len(chunk)
            self.save()
            if progress:
                progress(done, len(cards), f"Loading card details {done} of {len(cards)}…")
        return done


# --------------------------------------------------------------------------------------------- grouping
def card_type(c: LibCard) -> str:
    t = c.meta.get("type_line") or ""
    for name in TYPE_ORDER[:-1]:
        if name in t:
            return name
    return "Other" if t else "Unknown"


def _colors(letters) -> str:
    return "".join(x for x in "WUBRG" if x in (letters or []))


def color_label(letters) -> str:
    s = _colors(letters)
    if not s:
        return "Colorless"
    if len(s) == 1:
        return COLOR_NAMES[s]
    return "Multicolor"


def identity_label(letters) -> str:
    s = _colors(letters)
    return "Colorless" if not s else " / ".join(COLOR_NAMES[x] for x in s)


def group_of(c: LibCard, mode: str) -> tuple:
    """(sort key, title) of the group a card belongs to."""
    m = c.meta
    unknown = not m or m.get("unknown")
    if mode == "Type":
        t = card_type(c)
        return (TYPE_ORDER.index(t) if t in TYPE_ORDER else 99, t.upper())
    if mode == "Color":
        if unknown:
            return (99, "UNKNOWN")
        s = _colors(m.get("colors"))
        order = {"W": 0, "U": 1, "B": 2, "R": 3, "G": 4}
        return ((order[s] if len(s) == 1 else (5 if len(s) > 1 else 6)), color_label(m.get("colors")).upper())
    if mode == "Color Identity":
        if unknown:
            return (99, "UNKNOWN")
        s = _colors(m.get("color_identity"))
        return ((len(s), s), identity_label(m.get("color_identity")).upper())
    if mode == "Mana Value":
        if unknown:
            return (99, "UNKNOWN")
        v = int(m.get("cmc") or 0)
        return (min(v, 7), f"{v}" if v < 7 else "7 OR MORE")
    if mode == "Rarity":
        r = (m.get("rarity") or "").lower()
        return (RARITY_ORDER.index(r) if r in RARITY_ORDER else 99, r.upper() or "UNKNOWN")
    if mode == "Set":
        n = m.get("set_name") or c.set_code
        return (n.lower(), n.upper())
    if mode == "Artist":
        a = m.get("artist") or "Unknown"
        return (a.lower(), a.upper())
    return (0, "ALL CARDS")                      # No Grouping


SORTS = ["Name", "Mana Value", "Rarity", "Set", "Artist", "Release date", "Recently added"]


def sort_key(c: LibCard, how: str):
    m = c.meta
    if how == "Mana Value":
        return (float(m.get("cmc") or 0), c.name.lower())
    if how == "Rarity":
        r = (m.get("rarity") or "").lower()
        return (RARITY_ORDER.index(r) if r in RARITY_ORDER else 99, c.name.lower())
    if how == "Set":
        return ((m.get("set_name") or c.set_code).lower(), c.name.lower())
    if how == "Artist":
        return ((m.get("artist") or "~").lower(), c.name.lower())
    if how == "Release date":
        return (m.get("released_at") or "", c.name.lower())
    if how == "Recently added":
        return (c.mtime, c.name.lower())
    return (c.name.lower(), c.set_code)


def group_cards(cards: list, mode: str, how: str, descending: bool, section_of=None) -> list:
    """[(title, [cards])] in display order. mode "Sections" groups by the deck/import a card came from."""
    groups: dict = {}
    for c in cards:
        if mode == "Sections":
            gk = section_of(c) if section_of else (0, "ALL CARDS")
        else:
            gk = group_of(c, mode)
        groups.setdefault(gk, []).append(c)
    out = []
    for gk in sorted(groups, key=lambda k: k[0] if not isinstance(k[0], tuple) else k[0]):
        items = sorted(groups[gk], key=lambda c: sort_key(c, how), reverse=descending)
        out.append((gk[1], items))
    return out


# --------------------------------------------------------------------------------------------- history filter
def cards_of_entry(entry: dict) -> tuple:
    """(set+number keys, names) a history entry stands for. Keys are 'SET|number' with the number lower-cased."""
    keys, names = set(), set()
    if entry.get("kind") == "card":
        num = entry.get("number", "")
        keys.add(f"{entry.get('set', '').upper()}|{num.lower()}")
        names.add(_norm(entry.get("name", "")))
        return keys, set()
    for d in parse_deck_text(entry.get("text", "")):
        if d.set_code and d.number:
            keys.add(f"{d.set_code.upper()}|{d.number.lower()}")
        else:
            names.add(_norm(d.name))
    return keys, names


def filter_by_entries(cards: list, entries: list) -> list:
    keys, names = set(), set()
    for e in entries:
        k, n = cards_of_entry(e)
        keys |= k
        names |= n
    return [c for c in cards if f"{c.set_code.upper()}|{c.number.lower()}" in keys or _norm(c.name) in names]
