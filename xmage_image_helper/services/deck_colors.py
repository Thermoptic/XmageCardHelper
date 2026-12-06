"""Colours of a Commander deck = colour identity of the commander(s), i.e. the cards in the sideboard."""
from __future__ import annotations

ORDER = "WUBRG"


def commander_items(items: list) -> list:
    """The sideboard cards of a deck (at most two, so a big sideboard is not mistaken for commanders)."""
    sb = [i for i in items if i.sideboard]
    return sb if 1 <= len(sb) <= 2 else []


def commander_colors(items: list, client) -> str:
    """Colour identity letters in WUBRG order (e.g. "WR"); "" if the deck has no commander; "C" if colourless."""
    cmd = commander_items(items)
    if not cmd:
        return ""
    ids = [{"id": i.printing.id} if i.printing else {"name": i.name} for i in cmd]
    cards, _ = client.collection(ids)
    if not cards:
        return ""
    found = set()
    for c in cards:
        found.update(c.get("color_identity") or [])
    return "".join(x for x in ORDER if x in found) or "C"
