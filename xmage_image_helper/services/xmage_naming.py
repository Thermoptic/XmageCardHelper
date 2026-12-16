"""XMage image path rules.

Verified against magefree/mage `CardImageUtils` / `CardDownloadData` /
`DownloadPicturesService.prepareMissingCards` (master, fetched 2026-12) and
against an installed XMage build's card database + image archives.

Folder mode (ZIP storage disabled):
    <images>/<SET>/<name>.full.jpg                  card with usesVariousArt = false
    <images>/<SET>/<name>.<collector>.full.jpg      card with usesVariousArt = true
Set folder is the upper-cased XMage set code ("CON" -> "COX").
The name, collector number and usesVariousArt flag come from XMage's own card
database, NOT from Scryfall, so they are looked up there (see xmage_card_db).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from ..domain.models import ImagePlan, PlannedFile, Printing

# Scryfall layouts whose per-file behaviour has been verified (see docs/XMAGE_FINDINGS.md).
SUPPORTED_LAYOUTS = {
    "normal", "split", "aftermath", "adventure", "transform", "modal_dfc",
    "saga", "class", "case", "leveler", "mutate", "prototype", "battle",
    # prepare/omen: single image + single XMage DB row, same code path as adventure
    # (no special case in prepareMissingCards; verified in the 2026 daily DB, SOS #46). Guarded by the
    # face-count cross-check in plan_for_printing.
    "prepare", "omen",
}


def prepare_card_name_for_file(name: str) -> str:
    """Port of CardImageUtils.prepareCardNameForFile (order matters)."""
    return (
        name.replace("//", "-")
        .replace("\\", "")
        .replace("/", "")
        .replace(":", "")
        .replace("*", "")
        .replace("?", "")
        .replace('"', "")
        .replace("<", "")
        .replace(">", "")
        .replace("|", "")
    )


def collector_as_file_name(collector: str) -> str:
    """Port of CardDownloadData.getCollectorIdAsFileName."""
    return collector.replace("*", "star").replace("★", "star")


def fix_set_folder(set_code: str) -> str:
    """Port of CardImageUtils.fixSetNameForWindows (+ upper-casing in buildImagePathToSet)."""
    code = set_code.upper()
    return "COX" if code == "CON" else code


def scryfall_to_xmage_number(n: str) -> str:
    """Port of ScryfallApiCard.transformCardNumberFromScryfallToXmage."""
    if n.endswith("★"):
        n = n[:-1] + "*"
    if n.endswith("†"):
        n = n[:-1] + "+"
    if n.endswith("Φ"):
        n = n[:-1] + "Ph"
    return n


def xmage_to_scryfall_number(n: str) -> str:
    """Port of ScryfallApiCard.transformCardNumberFromXmageToScryfall."""
    if n.endswith("*"):
        n = n[:-1] + "\u2605"
    if n.endswith("+"):
        n = n[:-1] + "\u2020"
    if n.endswith("Ph"):
        n = n[:-2] + "\u03a6"
    return n


def image_file_name(name: str, collector: str, various_art: bool) -> str:
    base = prepare_card_name_for_file(name)
    if various_art:
        return f"{base}.{collector_as_file_name(collector)}.full.jpg"
    return f"{base}.full.jpg"


def image_path(images_dir: Path, set_code: str, name: str, collector: str, various_art: bool) -> Path:
    return Path(images_dir) / fix_set_folder(set_code) / image_file_name(name, collector, various_art)


@dataclass(frozen=True)
class XMageCard:
    """One row of XMage's card database, reduced to what naming needs."""
    name: str
    set_code: str
    card_number: str
    various_art: bool
    night_card: bool = False
    flip_card: bool = False
    split_half: bool = False
    second_side_name: Optional[str] = None  # DFC / MDFC back-face name
    # details for the deck editor's search (empty when the database copy predates them)
    mana_value: int = 0
    rarity: str = ""
    types: str = ""          # "Creature Artifact"
    subtypes: str = ""
    supertypes: str = ""
    colors: str = ""         # letters of WUBRG
    mana_cost: str = ""      # "{2}{R}"


def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return "".join(c for c in s.lower() if c.isalnum())


def plan_for_printing(images_dir: Path, printing: Printing, rows: list) -> ImagePlan:
    """Build the list of files XMage expects for `printing`.

    `rows` = XMage DB rows for (set, collector number). Refuses (supported=False)
    whenever the result cannot be confirmed instead of guessing a path.
    """
    plan = ImagePlan()
    if printing.layout not in SUPPORTED_LAYOUTS:
        plan.supported = False
        plan.reason = f"Layout '{printing.layout}' is not supported yet (XMage naming not verified)."
        return plan
    if not rows:
        plan.supported = False
        plan.reason = (f"XMage's card database has no card {printing.set_code.upper()} "
                       f"#{scryfall_to_xmage_number(printing.collector_number)}; XMage would never load this image.")
        return plan

    fronts = [r for r in rows if not r.night_card and not r.split_half]
    if len(fronts) != 1:
        plan.supported = False
        plan.reason = f"Ambiguous XMage database entry ({len(fronts)} candidate rows); refusing to guess."
        return plan
    front = fronts[0]
    if front.flip_card:
        plan.supported = False
        plan.reason = "Flip cards are not supported yet (XMage naming not verified)."
        return plan

    names = [front.name]
    if front.second_side_name:
        names.append(front.second_side_name)

    if len(names) != len(printing.faces):
        plan.supported = False
        plan.reason = (f"XMage expects {len(names)} image file(s) but Scryfall provides "
                       f"{len(printing.faces)}; refusing to guess.")
        return plan

    for i, name in enumerate(names):
        face = printing.faces[i]
        if len(names) > 1 and _norm(face.name) != _norm(name):
            plan.warnings.append(f"Face {i + 1}: XMage name '{name}' differs from Scryfall '{face.name}'.")
        plan.files.append(PlannedFile(
            path=image_path(images_dir, front.set_code, name, front.card_number, front.various_art),
            xmage_name=name,
            face_index=i,
        ))
    return plan
