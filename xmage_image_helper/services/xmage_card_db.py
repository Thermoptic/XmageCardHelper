"""Read XMage's own card database (H2) to learn exact image names.

XMage decides the image file name from its card DB (name, set code, collector number,
`usesVariousArt`) -- none of which can be derived reliably from Scryfall. We therefore
export the needed columns from a *copy* of `<client>/db/cards.h2.mv.db`, using the Java
runtime and H2 jar that ship with XMage. The original DB is never opened or modified.
The export is cached keyed on the DB's size + mtime.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Optional

from ..config.paths import app_data_dir
from .xmage_naming import XMageCard

DB_NAME = "cards.h2.mv.db"
WANTED = ["NAME", "SETCODE", "CARDNUMBER", "VARIOUSART", "SPLITCARDHALF", "FLIPCARD",
          "DOUBLEFACED", "NIGHTCARD", "SECONDSIDENAME",
          "MODALDOUBLEFACESCARD", "MODALDOUBLEFACESSECONDSIDENAME",
          "DOUBLEFACEDCARD", "DOUBLEFACEDSECONDSIDENAME",
          "MANAVALUE", "RARITY", "TYPES", "SUBTYPES", "SUPERTYPES", "MANACOSTS",
          "WHITE", "BLUE", "BLACK", "RED", "GREEN"]
REQUIRED = {"NAME", "SETCODE", "CARDNUMBER", "VARIOUSART"}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class CardDbError(Exception):
    pass


def find_java(client_dir: Path) -> Optional[Path]:
    """Prefer the Java bundled next to the XMage install, then JAVA_HOME / PATH."""
    exe = "java.exe" if os.name == "nt" else "java"
    for anc in list(client_dir.parents)[:3] + [client_dir]:
        for pat in ("java/*/bin/" + exe, "jre*/bin/" + exe, "jdk*/bin/" + exe, "java/bin/" + exe, "jre/bin/" + exe):
            hits = sorted(anc.glob(pat))
            if hits:
                return hits[0]
    jh = os.environ.get("JAVA_HOME")
    if jh and (Path(jh) / "bin" / exe).is_file():
        return Path(jh) / "bin" / exe
    w = shutil.which("java")
    return Path(w) if w else None


def find_h2_jar(client_dir: Path) -> Optional[Path]:
    for sub in ("lib", "../mage-server/lib"):
        hits = sorted((client_dir / sub).glob("h2*.jar"))
        if hits:
            return hits[0]
    return None


def find_client_dirs(start: Path, max_depth: int = 4) -> list:
    """`start` itself or the single sub-folder (<= max_depth deep) holding db/cards.h2.mv.db."""
    start = Path(start)
    if (start / "db" / DB_NAME).is_file():
        return [start]
    found = []
    def walk(d: Path, depth: int):
        if depth > max_depth or len(found) > 6:
            return
        try:
            subs = [e for e in os.scandir(d) if e.is_dir(follow_symlinks=False)]
        except OSError:
            return
        for e in subs:
            if os.path.isfile(os.path.join(e.path, "db", DB_NAME)):
                found.append(Path(e.path))
            else:
                walk(Path(e.path), depth + 1)
    walk(start, 1)
    # the server folder also has a card DB; the client one is what we want
    clients = [f for f in found if f.name.lower() == "mage-client"]
    return clients or found


def find_client_dir(start: Path, max_depth: int = 4) -> Optional[Path]:
    hits = find_client_dirs(start, max_depth)
    return hits[0] if len(hits) == 1 else None


def check_client_dir(client_dir: Path) -> list:
    """Return a list of problems (empty = usable)."""
    problems = []
    if not (client_dir / "db" / DB_NAME).is_file():
        problems.append(f"No db/{DB_NAME} in {client_dir}")
    if find_h2_jar(client_dir) is None:
        problems.append("No H2 jar found in lib/")
    if find_java(client_dir) is None:
        problems.append("No Java runtime found (looked next to the XMage install, JAVA_HOME and PATH)")
    return problems


def _sql_str(p: Path) -> str:
    return str(p).replace("\\", "/").replace("'", "''")


def _run_h2(java: Path, jar: Path, db_base: Path, sql: str) -> None:
    url = f"jdbc:h2:file:{str(db_base).replace(chr(92), '/')};IGNORECASE=TRUE;ACCESS_MODE_DATA=r;IFEXISTS=TRUE"
    cmd = [str(java), "-cp", str(jar), "org.h2.tools.Shell", "-url", url, "-user", "", "-password", "", "-sql", sql]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300, creationflags=NO_WINDOW)
    if r.returncode != 0 or "Exception" in (r.stderr or ""):
        raise CardDbError((r.stderr or r.stdout or "H2 failed").strip()[:500])


def _path_key(db: Path) -> str:
    return hashlib.sha1(str(db.resolve()).lower().encode()).hexdigest()[:8]


def _cache_key(db: Path) -> str:
    st = db.stat()
    return _path_key(db) + "-" + hashlib.sha1(f"{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:10]


def _tmp_root() -> str:
    d = app_data_dir() / "tmp"
    d.mkdir(parents=True, exist_ok=True)
    return str(d)


def export_cards(client_dir: Path, progress: Callable[[str], None] = lambda m: None) -> Path:
    """Return a CSV of the card table (cached)."""
    problems = check_client_dir(client_dir)
    if problems:
        raise CardDbError("; ".join(problems))
    db = client_dir / "db" / DB_NAME
    cache = app_data_dir() / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    out = cache / f"cards2-{_cache_key(db)}.csv"
    if out.is_file() and out.stat().st_size > 0:
        return out

    java, jar = find_java(client_dir), find_h2_jar(client_dir)
    with tempfile.TemporaryDirectory(prefix="xih-db-", dir=_tmp_root()) as tmp:
        tmpd = Path(tmp)
        progress("Copying XMage card database (read-only copy)…")
        try:
            shutil.copyfile(db, tmpd / DB_NAME)
        except PermissionError:
            # XMage is running and holds a lock on its database: use the last copy we made, if any
            older = sorted(cache.glob(f"cards2-{_path_key(db)}-*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
            if older:
                progress("XMage is running and has locked its database; using the last saved copy.")
                return older[0]
            raise CardDbError("XMage has locked its card database (it is running). Close XMage once, "
                              "start this app, then you can keep XMage open afterwards.")
        base = tmpd / "cards.h2"
        progress("Reading database schema…")
        cols_csv = tmpd / "cols.csv"
        _run_h2(java, jar, base,
                f"CALL CSVWRITE('{_sql_str(cols_csv)}', "
                "'SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME=''CARD''', 'charset=UTF-8')")
        have = {row[0].upper() for row in csv.reader(cols_csv.open(encoding="utf-8")) if row}
        missing = REQUIRED - have
        if missing:
            raise CardDbError(f"Unexpected XMage database schema; missing columns: {sorted(missing)}")
        use = [c for c in WANTED if c in have]
        progress("Exporting card list…")
        part = tmpd / "cards.csv"
        _run_h2(java, jar, base,
                f"CALL CSVWRITE('{_sql_str(part)}', 'SELECT {', '.join(use)} FROM CARD', 'charset=UTF-8')")
        shutil.copyfile(part, out.with_suffix(".tmp"))
    os.replace(out.with_suffix(".tmp"), out)
    for old in list(cache.glob(f"cards-{_path_key(db)}-*.csv")) + list(cache.glob(f"cards2-{_path_key(db)}-*.csv")):
        if old != out:
            try:
                old.unlink()
            except OSError:
                pass
    return out


def _truthy(v: str) -> bool:
    return (v or "").strip().lower() in ("true", "1")


def _words(v) -> str:
    """XMage stores lists as \"CREATURE@@@ARTIFACT@@@\"."""
    return " ".join(x.title() for x in (v or "").split("@@@") if x)


class CardIndex:
    """In-memory index (SETCODE, CARDNUMBER) -> list[XMageCard]."""

    def __init__(self):
        self._by_key: dict = {}
        self._by_name: dict = {}
        self.count = 0

    @classmethod
    def from_csv(cls, path: Path) -> "CardIndex":
        idx = cls()
        with path.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                row = {k.upper(): v for k, v in row.items()}
                second = None
                if _truthy(row.get("DOUBLEFACED", "")) and row.get("SECONDSIDENAME"):
                    second = row["SECONDSIDENAME"]
                elif _truthy(row.get("MODALDOUBLEFACESCARD", "")) and row.get("MODALDOUBLEFACESSECONDSIDENAME"):
                    second = row["MODALDOUBLEFACESSECONDSIDENAME"]
                elif _truthy(row.get("DOUBLEFACEDCARD", "")) and row.get("DOUBLEFACEDSECONDSIDENAME"):
                    second = row["DOUBLEFACEDSECONDSIDENAME"]
                colors = "".join(ch for ch, col in zip("WUBRG", ("WHITE", "BLUE", "BLACK", "RED", "GREEN"))
                                  if _truthy(row.get(col, "")))
                try:
                    mv = int(float(row.get("MANAVALUE") or 0))
                except ValueError:
                    mv = 0
                card = XMageCard(
                    name=row["NAME"], set_code=row["SETCODE"].upper(), card_number=row["CARDNUMBER"],
                    various_art=_truthy(row["VARIOUSART"]),
                    night_card=_truthy(row.get("NIGHTCARD", "")),
                    flip_card=_truthy(row.get("FLIPCARD", "")),
                    split_half=_truthy(row.get("SPLITCARDHALF", "")),
                    second_side_name=second,
                    mana_value=mv, rarity=(row.get("RARITY") or "").title(),
                    types=_words(row.get("TYPES")), subtypes=_words(row.get("SUBTYPES")),
                    supertypes=_words(row.get("SUPERTYPES")),
                    colors=colors, mana_cost=(row.get("MANACOSTS") or "").split("@@@")[0],
                )
                idx._by_key.setdefault((card.set_code, card.card_number.lower()), []).append(card)
                idx.count += 1
                if not card.night_card and not card.split_half:
                    idx._by_name.setdefault(card.name.lower(), []).append(card)
        return idx

    def lookup(self, set_code: str, xmage_number: str) -> list:
        return self._by_key.get((set_code.upper(), xmage_number.lower()), [])

    def by_name(self, name: str) -> list:
        """Front-face XMage entries with this card name (all printings)."""
        return self._by_name.get(name.lower(), [])

    def all_cards(self):
        for rows in self._by_key.values():
            yield from rows
