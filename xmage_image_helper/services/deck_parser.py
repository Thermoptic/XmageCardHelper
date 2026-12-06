"""Parse XMage .dck files and plain card lists."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

DCK_RE = re.compile(r"^(SB:\s*)?(\d+)\s+\[([A-Za-z0-9_]+):([^\]\s]+)\]\s+(.+?)\s*$")
ARENA_RE = re.compile(r"^(\d+)x?\s+(.+?)\s+\(([A-Za-z0-9]+)\)\s+(\S+)\s*$")
QTY_RE = re.compile(r"^(\d+)x?\s+(.+?)\s*$")
SKIP_PREFIX = ("NAME:", "AUTHOR:", "LAYOUT", "#", "//", "SIDEBOARD", "DECK", "COMMANDER", "COMPANION")


@dataclass
class DeckEntry:
    qty: int
    name: str
    set_code: Optional[str] = None   # upper-case, as XMage writes it
    number: Optional[str] = None
    sideboard: bool = False


def parse_deck_text(text: str) -> list:
    out = []
    sb_section = False
    for raw in text.splitlines():
        line = raw.strip().lstrip("﻿")
        if not line:
            continue
        up = line.upper()
        if up.startswith("SIDEBOARD"):
            sb_section = True
            continue
        if up.startswith(SKIP_PREFIX):
            continue
        m = DCK_RE.match(line)
        if m:
            out.append(DeckEntry(int(m.group(2)), m.group(5), m.group(3).upper(), m.group(4), bool(m.group(1))))
            continue
        m = ARENA_RE.match(line)
        if m:
            out.append(DeckEntry(int(m.group(1)), m.group(2), m.group(3).upper(), m.group(4), sb_section))
            continue
        m = QTY_RE.match(line)
        if m:
            out.append(DeckEntry(int(m.group(1)), m.group(2), None, None, sb_section))
        else:
            out.append(DeckEntry(1, line, None, None, sb_section))
    return out
