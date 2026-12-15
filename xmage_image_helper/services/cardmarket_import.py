"""Import a Cardmarket shipment/article export (.csv) as a deck list.

The export only holds Cardmarket product ids (column idProduct) and how many of each (groupCount). Scryfall knows
every id (card.cardmarket_id), so each id is looked up there and turned into a "qty [SET:number] Name" line."""
from __future__ import annotations

import csv
from pathlib import Path

from .scryfall_client import ScryfallError

# Scryfall sets that XMage's card database does not have (reprint collections)
NO_PRINTING_SETS = {"plst"}


def read_articles(path) -> list:
    """[(idProduct, qty)] in file order; the same product on several rows is added together."""
    raw = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    delim = ";" if raw.split("\n", 1)[0].count(";") >= raw.split("\n", 1)[0].count(",") else ","
    rows = csv.DictReader(raw.splitlines(), delimiter=delim)
    if not rows.fieldnames or "idProduct" not in rows.fieldnames:
        raise ValueError("This does not look like a Cardmarket article export (no idProduct column).")
    totals: dict = {}
    for r in rows:
        pid = (r.get("idProduct") or "").strip()
        if not pid.isdigit():
            continue
        try:
            qty = int((r.get("groupCount") or "1").strip() or 1)
        except ValueError:
            qty = 1
        totals[pid] = totals.get(pid, 0) + max(qty, 1)
    return list(totals.items())


def to_deck_lines(articles: list, client, progress=None) -> tuple:
    """Returns (lines, not_found_ids). lines look like '2 [TDM:78] Desperate Measures'."""
    lines, missing = [], []
    for i, (pid, qty) in enumerate(articles):
        if progress:
            progress(i, len(articles), f"Looking up Cardmarket card {i + 1} of {len(articles)}…")
        try:
            card = client.card_by_cardmarket(pid)
        except ScryfallError as e:
            if e.kind != "not_found":
                raise
            missing.append(pid)
            continue
        if card["set"] in NO_PRINTING_SETS:   # XMage has no such set: let the name pick a printing XMage knows
            lines.append(f"{qty} {card['name']}")
        else:
            lines.append(f"{qty} [{card['set'].upper()}:{card['collector_number']}] {card['name']}")
    return lines, missing
