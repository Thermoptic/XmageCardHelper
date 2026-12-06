"""Plain data models (no Qt)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class Face:
    name: str
    image_uris: dict


@dataclass(frozen=True)
class Printing:
    id: str
    oracle_id: str
    name: str
    set_code: str
    set_name: str
    collector_number: str
    artist: str
    released_at: str
    layout: str
    image_status: str
    scryfall_uri: str
    prints_search_uri: str
    lang: str
    faces: tuple  # tuple[Face, ...]: one entry per *image*

    @staticmethod
    def from_json(d: dict) -> "Printing":
        top = d.get("image_uris")
        if top:
            faces = (Face(d.get("name", ""), top),)
        else:
            faces = tuple(
                Face(f.get("name", ""), f["image_uris"])
                for f in d.get("card_faces", [])
                if f.get("image_uris")
            )
        return Printing(
            id=d.get("id", ""),
            oracle_id=d.get("oracle_id") or (d.get("card_faces") or [{}])[0].get("oracle_id", ""),
            name=d.get("name", ""),
            set_code=d.get("set", ""),
            set_name=d.get("set_name", ""),
            collector_number=str(d.get("collector_number", "")),
            artist=d.get("artist", "") or (d.get("card_faces") or [{}])[0].get("artist", ""),
            released_at=d.get("released_at", ""),
            layout=d.get("layout", ""),
            image_status=d.get("image_status", ""),
            scryfall_uri=d.get("scryfall_uri", ""),
            prints_search_uri=d.get("prints_search_uri", ""),
            lang=d.get("lang", "en"),
            faces=faces,
        )

    def label(self) -> str:
        bits = [f"{self.set_code.upper()} #{self.collector_number}", self.set_name]
        if self.artist:
            bits.append(self.artist)
        if self.released_at:
            bits.append(self.released_at)
        return " — ".join(bits)


@dataclass
class PlannedFile:
    """One image file XMage expects, paired with the Scryfall image for it."""
    path: Path
    xmage_name: str
    face_index: int
    url: Optional[str] = None
    status: str = "missing"  # missing | valid | invalid
    detail: str = ""


@dataclass
class ImagePlan:
    files: list = field(default_factory=list)  # list[PlannedFile]
    supported: bool = True
    reason: str = ""      # why unsupported
    warnings: list = field(default_factory=list)
