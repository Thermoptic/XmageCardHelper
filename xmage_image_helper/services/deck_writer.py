"""A deck being edited, and writing it as an XMage .dck file.

The format follows XMage's own exporter (XmageDeckExporter): optional NAME:/AUTHOR: lines, then one line per distinct
card in the main deck ("3 [ELD:331] Arcane Signet"), then the sideboard ("SB: 1 [ZNR:91] Name"). Layout lines are
optional and not written. A commander is simply a sideboard card."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from .deck_parser import parse_deck_text

LAYOUT_RE = re.compile(r"^\s*LAYOUT\s+(\w+):\((\d+),(\d+)\)([^|]*)\|(.*)$", re.I | re.M)
STACK_RE = re.compile(r"\(([^)]*)\)")
STACK_ENTRY_RE = re.compile(r"\[(\w+[^:]*\w*):(\w+[\w*+-]*)\]")
LAYOUT_SETTINGS_SEP = "(NONE,true,50)"
LAYOUT_SETTINGS = "(NONE,false,50)"     # XMage's own sort / separate-creatures / card-size setting for a layout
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
    # Custom layout: {"main": [[key, ...], ...], "side": [...]} = columns of cards, one key per copy. None = none.
    layout: Optional[dict] = None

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
        self.sync_layout()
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
        self.sync_layout()

    def remove(self, key: str, side: bool) -> None:
        c = self.find(key)
        if c:
            if side:
                c.side = 0
            else:
                c.main = 0
        self._prune()
        self.sync_layout()

    # -- custom layout (columns of cards, as in XMage's own deck editor)
    def _want(self, side: bool) -> dict:
        return {c.key: (c.side if side else c.main) for c in self.cards if (c.side if side else c.main)}

    def seed_layout(self, main_cols: list, side_cols: list, sep: bool = False, sort: str = "NONE") -> None:
        """sep: the main deck was laid out with the creatures in a row of their own (XMage's "separate creatures")."""
        self.layout = {"main": [list(c) for c in main_cols if c], "side": [list(c) for c in side_cols if c],
                       "sep": bool(sep)}
        if sort != "NONE":
            self.layout["sort"] = sort
        self.sync_layout()

    def sync_layout(self) -> None:
        """Make the layout hold exactly the copies in the deck: extra copies go, new copies join the column of the
        same card, or open a new column at the end."""
        if self.layout is None:
            return
        for name, side in (("main", False), ("side", True)):
            cols = self.layout.setdefault(name, [])
            want = self._want(side)
            have: dict = {}
            for col in cols:
                for k in col:
                    have[k] = have.get(k, 0) + 1
            for k, n in have.items():
                extra = n - want.get(k, 0)
                for ci in range(len(cols) - 1, -1, -1):
                    while extra > 0 and k in cols[ci]:
                        i = len(cols[ci]) - 1 - cols[ci][::-1].index(k)
                        del cols[ci][i]
                        extra -= 1
            cols[:] = [c for c in cols if c]
            have = {}
            for col in cols:
                for k in col:
                    have[k] = have.get(k, 0) + 1
            for dc in self.cards:
                for _ in range(want.get(dc.key, 0) - have.get(dc.key, 0)):
                    home = next((c for c in reversed(cols) if dc.key in c), None)
                    if home is None:
                        cols.append([dc.key])
                    else:
                        home.insert(len(home) - home[::-1].index(dc.key), dc.key)

    def add_at(self, name: str, set_code: str, number: str, qty: int, side: bool, col: int, idx: int,
               new_col: bool) -> None:
        """Add copies and put them exactly where the layout says (a column and a position, or a new column)."""
        lay, self.layout = self.layout, None
        c = self.add(name, set_code, number, qty, side)
        self.layout = lay
        if lay is None or c is None:
            return
        key, dst = c.key, lay.setdefault("side" if side else "main", [])
        have = sum(col_.count(key) for col_ in dst)
        n = max(c.side if side else c.main, 0) - have
        if n > 0:
            if new_col or col >= len(dst):
                dst.insert(min(max(col, 0), len(dst)), [key] * n)
            else:
                dst[col][min(max(idx, 0), len(dst[col])):min(max(idx, 0), len(dst[col]))] = [key] * n
        self.sync_layout()

    def layout_move(self, s_side: bool, s_col: int, s_idx: int, d_side: bool, d_col: int, d_idx: int,
                    new_col: bool) -> None:
        """Move one card copy to another place in the layout: into a column at d_idx, or into a new column at d_col.
        Moving it to the other area (main <-> sideboard) also moves the card there."""
        if self.layout is None:
            return
        src = self.layout["side" if s_side else "main"]
        key = src[s_col].pop(s_idx)
        removed = not src[s_col]
        if removed:
            del src[s_col]
        dst = self.layout["side" if d_side else "main"]
        if d_side == s_side and removed and d_col > s_col:
            d_col -= 1
        if new_col:
            dst.insert(min(max(d_col, 0), len(dst)), [key])
        else:
            if d_col >= len(dst):
                dst.append([key])
            else:
                if d_side == s_side and d_col == s_col and d_idx > s_idx:
                    d_idx -= 1
                dst[d_col].insert(min(max(d_idx, 0), len(dst[d_col])), key)
        if d_side != s_side:
            c = self.find(key)
            if c:
                if d_side:
                    c.main, c.side = c.main - 1, c.side + 1
                else:
                    c.side, c.main = c.side - 1, c.main + 1
        self._prune()
        self.sync_layout()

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
        remap = {}
        for c in self.unresolved():
            got = resolver(c.name)
            if got:
                old = c.key
                c.set_code, c.number = got[0].upper(), got[1]
                remap[old] = c.key
        merged = []
        for c in self.cards:
            same = next((x for x in merged if x.key == c.key and c.set_code), None)
            if same:
                same.main += c.main
                same.side += c.side
            else:
                merged.append(c)
        self.cards = merged
        if self.layout and remap:
            for name in ("main", "side"):
                self.layout[name] = [[remap.get(k, k) for k in col] for col in self.layout.get(name, [])]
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
        if self.layout is not None:
            for name, label in (("main", "MAIN"), ("side", "SIDEBOARD")):
                out.append(self._layout_line(label, self.layout.get(name, []),
                                             bool(self.layout.get("sep")) and name == "main",
                                             self.layout.get("brk") if name == "main" else None))
        return "\n".join(out) + "\n"

    def _layout_line(self, label: str, cols: list, sep: bool = False, brk: Optional[int] = None) -> str:
        """XMage's format: LAYOUT <area>:(rows,columns per row)(sort,separate creatures,card size %)|stack stack ...
        With "separate creatures" there are two rows (creatures, everything else), listed row after row; a row with
        fewer columns than the other is padded with empty stacks "()"."""
        names = {c.key: c for c in self.cards}
        stacks = []
        for col in cols:
            entries = [f"[{names[k].set_code}:{names[k].number}]" for k in col if k in names and names[k].set_code]
            if entries:
                stacks.append("(" + ",".join(entries) + ")")
        sort = self.layout.get("sort", "NONE") if sep or label == "MAIN" else "NONE"
        size = self.layout.get("size", 50) if label == "MAIN" else 50
        settings = f"({sort},{'true' if sep else 'false'},{size})"
        if sep and brk is not None:
            row1, row2 = stacks[:brk], stacks[brk:]
            gaps = self.layout.get("gaps")
            if gaps and (gaps[1], gaps[2]) == (len(row1), len(row2)):
                width = gaps[0]

                def pad(row, holes):
                    out, it = [], iter(row)
                    for i in range(width):
                        out.append("()" if i in holes else next(it, "()"))
                    return out
                stacks = pad(row1, gaps[3]) + pad(row2, gaps[4])
            else:
                width = max(len(row1), len(row2), 1)
                stacks = row1 + ["()"] * (width - len(row1)) + row2 + ["()"] * (width - len(row2))
            return f"LAYOUT {label}:(2,{width}){settings}|" + "".join(stacks)
        return f"LAYOUT {label}:({1 if stacks else 0},{len(stacks)}){settings}|" + "".join(stacks)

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
        found, sep, opts = {}, False, {}
        for m in LAYOUT_RE.finditer(text):
            stacks, raw = [], []
            rows, per_row = int(m.group(2)), int(m.group(3))
            for st in STACK_RE.findall(m.group(5)):
                keys = [f"{a.upper()}|{b.lower()}" for a, b in STACK_ENTRY_RE.findall(st)]
                raw.append(bool(keys))
                if keys:                                  # empty stacks "()" only pad the rows and are dropped
                    stacks.append(keys)
            found["side" if m.group(1).upper() == "SIDEBOARD" else "main"] = stacks
            if m.group(1).upper() != "SIDEBOARD":
                part = m.group(4).strip("()").split(",")
                if len(part) == 3:
                    sep = part[1].strip().lower() == "true"
                    if part[0].strip().upper() != "NONE":
                        opts["sort"] = part[0].strip().upper()
                    if part[2].strip().isdigit() and int(part[2]) != 50:
                        opts["size"] = int(part[2])
                if rows == 2 and per_row > 0 and len(raw) == 2 * per_row and not all(raw):
                    # where XMage had empty stacks (e.g. a mana value nobody uses): written back the same way
                    # as long as the number of stacks in both rows is unchanged
                    g1 = [i for i, ok in enumerate(raw[:per_row]) if not ok]
                    g2 = [i for i, ok in enumerate(raw[per_row:]) if not ok]
                    opts["gaps"] = (per_row, per_row - len(g1), per_row - len(g2), g1, g2)
        if found:
            d.layout = {"main": found.get("main", []), "side": found.get("side", []), "sep": sep, **opts}
            d.sync_layout()
        return d


def write_dck(path, deck: Deck) -> None:
    """Writes the file the way XMage does (Windows line endings, UTF-8)."""
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(deck.to_text().replace("\n", "\r\n"))


def read_dck(path) -> Deck:
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        return Deck.from_text(f.read())
