"""Resolve user input (Scryfall URL or card name) into a list of printings."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from ..domain.models import Printing
from .scryfall_client import ScryfallClient, ScryfallError
from .scryfall_url import looks_like_url, parse_scryfall_card_url


class AmbiguousName(Exception):
    def __init__(self, query: str, candidates: list):
        super().__init__(f"'{query}' matches several cards")
        self.query = query
        self.candidates = candidates  # list[str] card names


class InvalidInput(Exception):
    pass


@dataclass
class Resolution:
    printings: list                 # list[Printing], newest first
    initial_index: int
    note: str = ""                  # how the initial selection was chosen
    fuzzy: bool = False
    errors: list = field(default_factory=list)


def _sort_key(p: Printing):
    return (p.released_at or "", p.set_code, p.collector_number)


class PrintingResolver:
    def __init__(self, client: ScryfallClient):
        self.client = client
        self._prints_cache: dict = {}

    def resolve(self, text: str) -> Resolution:
        text = text.strip()
        if not text:
            raise InvalidInput("Enter a Scryfall card URL or a card name.")
        if looks_like_url(text):
            parsed = parse_scryfall_card_url(text)
            if not parsed:
                raise InvalidInput("That doesn't look like a Scryfall card URL "
                                   "(expected https://scryfall.com/card/<set>/<number>/…).")
            return self.resolve_url_parts(*parsed)
        return self.resolve_name(text)

    def resolve_url_parts(self, set_code: str, number: str) -> Resolution:
        card = Printing.from_json(self.client.card_by_set_number(set_code, number))
        printings = self._all_prints(card)
        idx = next((i for i, p in enumerate(printings) if p.id == card.id), None)
        if idx is None:  # e.g. printing hidden from the prints list: show it first
            printings = [card] + printings
            idx = 0
        return Resolution(printings, idx, "Printing from the URL")

    def resolve_name(self, name: str, fuzzy_allowed: bool = True) -> Resolution:
        fuzzy = False
        try:
            data = self.client.card_named(name, fuzzy=False)
        except ScryfallError as e:
            if e.kind not in ("not_found", "ambiguous") or not fuzzy_allowed:
                raise
            try:
                data = self.client.card_named(name, fuzzy=True)
                fuzzy = True
            except ScryfallError as e2:
                if e2.kind == "ambiguous":
                    raise AmbiguousName(name, self._candidates(name))
                raise
        card = Printing.from_json(data)
        printings = self._all_prints(card)
        idx = next((i for i, p in enumerate(printings) if p.id == card.id), None)
        if idx is None:
            printings = [card] + printings
            idx = 0
        note = "Scryfall's default printing"
        if fuzzy:
            note += f" (fuzzy match for '{name}')"
        return Resolution(printings, idx, note, fuzzy)

    def _candidates(self, text: str) -> list:
        try:
            found = self.client.search_cards(text, max_pages=1)
        except ScryfallError:
            return []
        names = []
        for c in found:
            if c.get("name") not in names:
                names.append(c["name"])
        return names[:25]

    def _all_prints(self, card: Printing) -> list:
        key = card.oracle_id or card.prints_search_uri
        if key in self._prints_cache:
            return self._prints_cache[key]
        if card.prints_search_uri:
            raw = self.client.prints(card.prints_search_uri)
            ps = [Printing.from_json(r) for r in raw]
        else:
            ps = [card]
        ps = [p for p in ps if p.faces]  # no usable image -> nothing to download
        ps.sort(key=_sort_key, reverse=True)
        self._prints_cache[key] = ps
        return ps
