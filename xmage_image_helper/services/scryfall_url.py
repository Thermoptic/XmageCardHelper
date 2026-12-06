"""Parse https://scryfall.com/card/{set}/{collector_number}/{optional-slug}."""
from __future__ import annotations

import re
from typing import Optional
from urllib.parse import unquote, urlparse

_SET_RE = re.compile(r"^[a-z0-9]{2,6}$", re.I)


def looks_like_url(text: str) -> bool:
    t = text.strip().lower()
    return t.startswith(("http://", "https://")) or t.startswith(("scryfall.com/", "www.scryfall.com/"))


def parse_scryfall_card_url(text: str) -> Optional[tuple]:
    """Return (set_code, collector_number) or None if not a valid Scryfall card URL."""
    t = text.strip()
    if "://" not in t:
        t = "https://" + t
    try:
        u = urlparse(t)
    except ValueError:
        return None
    if u.scheme not in ("http", "https"):
        return None
    if (u.hostname or "").lower() not in ("scryfall.com", "www.scryfall.com"):
        return None
    parts = [p for p in u.path.split("/") if p]
    if len(parts) < 3 or parts[0].lower() != "card":
        return None
    set_code, number = parts[1], unquote(parts[2])
    if not _SET_RE.match(set_code) or not number or len(number) > 20 or "/" in number:
        return None
    return set_code.lower(), number
