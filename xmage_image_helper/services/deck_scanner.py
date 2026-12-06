"""Scan a deck/list against the XMage image folder and download what is missing."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from ..domain.models import ImagePlan, Printing
from . import image_downloader as dl
from .deck_parser import DeckEntry
from .scryfall_client import ScryfallClient, ScryfallError
from .xmage_card_db import CardIndex
from .xmage_naming import plan_for_printing, scryfall_to_xmage_number, xmage_to_scryfall_number

# status values
HAVE, MISSING, BROKEN, UNSUPPORTED, UNKNOWN = "have", "missing", "broken", "unsupported", "unknown"


@dataclass
class ScanItem:
    name: str
    qty: int
    set_code: Optional[str]          # XMage set code
    number: Optional[str]            # XMage collector number
    sideboard: bool = False
    printing: Optional[Printing] = None
    plan: Optional[ImagePlan] = None
    status: str = UNKNOWN
    note: str = ""

    @property
    def printing_label(self) -> str:
        return f"{self.set_code} #{self.number}" if self.set_code else "—"

    def files_to_get(self) -> list:
        return [f for f in (self.plan.files if self.plan else []) if f.status != "valid"]


def _merge(entries: list) -> list:
    items: dict = {}
    for e in entries:
        key = (e.set_code, e.number) if e.set_code else (None, e.name.lower())
        it = items.get(key)
        if it:
            it.qty += e.qty
        else:
            items[key] = ScanItem(e.name, e.qty, e.set_code, e.number, e.sideboard)
    return list(items.values())


def _fetch(client: ScryfallClient, idents: list) -> tuple:
    """Return ({(set, number): Printing}, {name: Printing}) for the identifiers."""
    by_sn, by_name = {}, {}
    if not idents:
        return by_sn, by_name
    cards, _missing = client.collection(idents)
    for c in cards:
        p = Printing.from_json(c)
        by_sn[(p.set_code.lower(), p.collector_number.lower())] = p
        nm = p.name.lower()
        by_name.setdefault(nm, p)
        by_name.setdefault(nm.split(" // ")[0], p)
    return by_sn, by_name


def scan(entries: list, index: CardIndex, images_dir: Path, client: ScryfallClient, quality: str,
         progress: Callable[[int, int, str], None] = lambda i, n, m: None) -> list:
    items = _merge(entries)
    progress(0, 0, f"Looking up {len(items)} cards on Scryfall…")

    idents, seen = [], set()
    for it in items:
        if it.set_code:
            ident = {"set": it.set_code.lower(), "collector_number": xmage_to_scryfall_number(it.number)}
        else:
            ident = {"name": it.name}
        k = tuple(sorted(ident.items()))
        if k not in seen:
            seen.add(k)
            idents.append(ident)
    by_sn, by_name = _fetch(client, idents)

    # name-only entries: Scryfall's default printing if XMage knows it, else a printing XMage does know
    retry = []
    for it in items:
        if it.set_code:
            continue
        p = by_name.get(it.name.lower()) or by_name.get(it.name.lower().split(" // ")[0])
        if p and index.lookup(p.set_code, scryfall_to_xmage_number(p.collector_number)):
            it.set_code, it.number = p.set_code.upper(), scryfall_to_xmage_number(p.collector_number)
            it.printing = p
            continue
        cands = index.by_name(it.name)
        if cands:
            c = cands[0]
            it.set_code, it.number = c.set_code, c.card_number
            it.note = "printing chosen automatically (Scryfall's default is not in your XMage)"
            retry.append({"set": c.set_code.lower(), "collector_number": xmage_to_scryfall_number(c.card_number)})
        else:
            it.status, it.note = UNKNOWN, "not found in Scryfall or in XMage's card database"
    if retry:
        more, _ = _fetch(client, retry)
        by_sn.update(more)

    for it in items:
        if it.status == UNKNOWN and it.note and not it.set_code:
            continue
        if it.printing is None and it.set_code:
            it.printing = by_sn.get((it.set_code.lower(), xmage_to_scryfall_number(it.number).lower()))
            if it.printing is None:  # Scryfall may store the number in its own form
                it.printing = by_sn.get((it.set_code.lower(), it.number.lower()))
        if it.printing is None:
            it.status, it.note = UNKNOWN, (it.note + " " if it.note else "") + "Scryfall has no such printing"
            continue
        rows = index.lookup(it.set_code, it.number)
        it.plan = plan_for_printing(images_dir, it.printing, rows)
        if not it.plan.supported:
            it.status, it.note = UNSUPPORTED, it.plan.reason
            continue
        dl.refresh_status(it.plan, it.printing, quality)
        statuses = {f.status for f in it.plan.files}
        if statuses == {"valid"}:
            it.status = HAVE
        elif "invalid" in statuses and any(f.path.exists() for f in it.plan.files if f.status == "invalid"):
            it.status = BROKEN
        else:
            it.status = MISSING
    return items


def download_missing(items: list, images_dir: Path, client: ScryfallClient, replace_invalid: bool = False,
                     workers: int = 4, progress: Callable[[int, int, str], None] = lambda i, n, m: None) -> dict:
    todo = [it for it in items if it.status in (MISSING, BROKEN) and it.plan and it.plan.supported]
    result = {"saved": [], "existing": [], "skipped_invalid": [], "failed": []}
    done = 0
    progress(0, len(todo), f"Downloading {len(todo)} card(s)…")
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(dl.install_plan, it.plan, images_dir, client, replace_invalid): it for it in todo}
        for fut in as_completed(futs):
            it = futs[fut]
            done += 1
            try:
                r = fut.result()
                result["saved"] += r.saved
                result["existing"] += r.existing
                result["skipped_invalid"] += r.skipped_invalid
                result["failed"] += [(p, f"{it.name}: {m}") for p, m in r.failed]
                if not r.failed and not r.skipped_invalid:
                    it.status = HAVE
            except Exception as e:  # noqa: BLE001
                result["failed"].append((None, f"{it.name}: {e}"))
            progress(done, len(todo), f"{done}/{len(todo)}  {it.name}")
    return result
