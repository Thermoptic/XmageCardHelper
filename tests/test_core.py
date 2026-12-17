import os
from pathlib import Path

import pytest

from xmage_image_helper.domain.models import Face, ImagePlan, Printing
from xmage_image_helper.services import image_downloader as dl
from xmage_image_helper.services.image_validator import jpeg_size, validate_jpeg_bytes
from xmage_image_helper.services.scryfall_url import parse_scryfall_card_url
from xmage_image_helper.services.xmage_directory import decode_java_pref, validate_images_dir
from xmage_image_helper.services.xmage_naming import (XMageCard, collector_as_file_name, fix_set_folder,
                                                       image_file_name, plan_for_printing,
                                                       prepare_card_name_for_file, scryfall_to_xmage_number)


def make_jpeg(w=300, h=400, size=8000):
    sof = b"\xff\xc0\x00\x11\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big") + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01"
    body = b"\xff\xd8\xff\xe0\x00\x04\x00\x00" + sof + b"\x00" * size
    return body + b"\xff\xd9"


# --- URL parsing ---------------------------------------------------------
@pytest.mark.parametrize("url,exp", [
    ("https://scryfall.com/card/blb/49/eluge-the-shoreless-sea", ("blb", "49")),
    ("https://scryfall.com/card/blb/49", ("blb", "49")),
    ("https://scryfall.com/card/blb/49/", ("blb", "49")),
    ("https://www.scryfall.com/card/BLB/49/x?utm_source=a#frag", ("blb", "49")),
    ("scryfall.com/card/a25/270%E2%98%85/x", ("a25", "270\u2605")),
    ("https://scryfall.com/card/mh2/1%2F2", None),
    ("https://evil.com/card/blb/49", None),
    ("https://scryfall.com.evil.com/card/blb/49", None),
    ("https://scryfall.com/sets/blb", None),
    ("ftp://scryfall.com/card/blb/49", None),
])
def test_url(url, exp):
    assert parse_scryfall_card_url(url) == exp


# --- naming (cases verified against XMage source + DB + ZIP contents) --------
def test_name_rules():
    assert prepare_card_name_for_file("Assure // Assemble") == "Assure - Assemble"
    assert prepare_card_name_for_file('A: B? "C" <D> |E| \\F/') == "A B C D E F"
    assert collector_as_file_name("347*") == "347star"
    assert collector_as_file_name("270\u2605") == "270star"
    assert fix_set_folder("con") == "COX" and fix_set_folder("zen") == "ZEN"
    assert scryfall_to_xmage_number("270\u2605") == "270*"
    assert scryfall_to_xmage_number("12\u2020") == "12+"
    assert scryfall_to_xmage_number("1\u03a6") == "1Ph"
    assert image_file_name("Forest", "246a", True) == "Forest.246a.full.jpg"
    assert image_file_name("Swords to Plowshares", "40", False) == "Swords to Plowshares.full.jpg"


def printing(layout, names, set_code="isd", num="51"):
    return Printing("id", "o", names[0], set_code, "S", num, "A", "2020-01-01", layout, "", "", "", "en",
                    tuple(Face(n, {"large": "https://cards.scryfall.io/x.jpg"}) for n in names))


def test_plan_transform(tmp_path):
    rows = [XMageCard("Delver of Secrets", "ISD", "51", False, second_side_name="Insectile Aberration"),
            XMageCard("Insectile Aberration", "ISD", "51", False, night_card=True)]
    plan = plan_for_printing(tmp_path, printing("transform", ["Delver of Secrets", "Insectile Aberration"]), rows)
    assert plan.supported
    assert [f.path.relative_to(tmp_path).as_posix() for f in plan.files] == [
        "ISD/Delver of Secrets.full.jpg", "ISD/Insectile Aberration.full.jpg"]


def test_plan_mdfc_uses_front_number(tmp_path):
    rows = [XMageCard("Valakut Awakening", "ZNR", "174", True, second_side_name="Valakut Stoneforge")]
    plan = plan_for_printing(tmp_path, printing("modal_dfc", ["Valakut Awakening", "Valakut Stoneforge"], "znr", "174"), rows)
    assert [f.path.name for f in plan.files] == ["Valakut Awakening.174.full.jpg", "Valakut Stoneforge.174.full.jpg"]


def test_plan_split(tmp_path):
    rows = [XMageCard("Assure // Assemble", "GRN", "221", False)]
    plan = plan_for_printing(tmp_path, printing("split", ["Assure // Assemble"], "grn", "221"), rows)
    assert [f.path.name for f in plan.files] == ["Assure - Assemble.full.jpg"]


def test_plan_refusals(tmp_path):
    assert not plan_for_printing(tmp_path, printing("flip", ["X"]), [XMageCard("X", "ISD", "51", False)]).supported
    assert not plan_for_printing(tmp_path, printing("normal", ["X"]), []).supported
    # face count mismatch -> refuse instead of guessing
    rows = [XMageCard("A", "ISD", "51", False, second_side_name="B")]
    assert not plan_for_printing(tmp_path, printing("normal", ["A"]), rows).supported


def test_con_folder(tmp_path):
    rows = [XMageCard("Ajani", "CON", "1", False)]
    plan = plan_for_printing(tmp_path, printing("normal", ["Ajani"], "con", "1"), rows)
    assert plan.files[0].path.parent.name == "COX"


# --- validator ------------------------------------------------------------
def test_validator():
    assert validate_jpeg_bytes(make_jpeg()) is None
    assert jpeg_size(make_jpeg(300, 400)) == (300, 400)
    assert "HTML" in validate_jpeg_bytes(b"<!DOCTYPE html><html>" + b"x" * 9000)
    assert "empty" in validate_jpeg_bytes(b"")
    assert "small" in validate_jpeg_bytes(make_jpeg(size=100))
    assert "truncated" in validate_jpeg_bytes(make_jpeg()[:-2] + b"\x00\x00")
    assert "signature" in validate_jpeg_bytes(b"\x89PNG" + b"x" * 9000)


# --- directory ---------------------------------------------------------------
def test_decode_java_pref():
    assert decode_java_pref("/E:///Games///Xmage//xmage//mage-client//plugins//images") == \
        "E:/Games/Xmage/xmage/mage-client/plugins/images"


def test_validate_dir(tmp_path):
    d = tmp_path / "images"
    d.mkdir()
    st = validate_images_dir(d)
    assert st.ok and st.empty and not list(d.iterdir())  # probe removed
    (d / "keep.txt").write_text("x")
    assert validate_images_dir(d).ok and (d / "keep.txt").read_text() == "x"
    assert not validate_images_dir(tmp_path / "missing").ok
    assert not validate_images_dir(d / "keep.txt").ok
    parent = tmp_path / "Mage"
    (parent / "images").mkdir(parents=True)
    assert not validate_images_dir(parent).ok


# --- downloader --------------------------------------------------------------
class FakeClient:
    def __init__(self, data):
        self.data, self.calls = data, 0

    def download_image(self, url, progress=None):
        self.calls += 1
        return self.data


def plan_one(tmp_path):
    from xmage_image_helper.domain.models import PlannedFile
    p = printing("normal", ["Card"])
    plan = ImagePlan(files=[PlannedFile(tmp_path / "SET" / "Card.full.jpg", "Card", 0)])
    dl.refresh_status(plan, p, "large")
    return plan


def test_download_new(tmp_path):
    plan = plan_one(tmp_path)
    c = FakeClient(make_jpeg())
    res = dl.install_plan(plan, tmp_path, c)
    assert res.saved and not res.failed
    assert (tmp_path / "SET" / "Card.full.jpg").read_bytes() == make_jpeg()
    assert not list((tmp_path / "downloading").glob("*"))  # temp cleaned
    assert not list(tmp_path.rglob("*.zip"))


def test_existing_valid_not_redownloaded(tmp_path):
    (tmp_path / "SET").mkdir()
    (tmp_path / "SET" / "Card.full.jpg").write_bytes(make_jpeg(size=9000))
    plan = plan_one(tmp_path)
    assert plan.files[0].status == "valid"
    c = FakeClient(make_jpeg())
    res = dl.install_plan(plan, tmp_path, c)
    assert res.existing and c.calls == 0
    assert (tmp_path / "SET" / "Card.full.jpg").read_bytes() == make_jpeg(size=9000)


def test_invalid_needs_consent(tmp_path):
    (tmp_path / "SET").mkdir()
    bad = tmp_path / "SET" / "Card.full.jpg"
    bad.write_bytes(b"<html>oops</html>")
    plan = plan_one(tmp_path)
    assert plan.files[0].status == "invalid"
    c = FakeClient(make_jpeg())
    res = dl.install_plan(plan, tmp_path, c)
    assert res.skipped_invalid and bad.read_bytes() == b"<html>oops</html>" and c.calls == 0
    plan = plan_one(tmp_path)
    res = dl.install_plan(plan, tmp_path, c, replace_invalid=True)
    assert res.saved and bad.read_bytes() == make_jpeg()


def test_bad_download_leaves_nothing(tmp_path):
    plan = plan_one(tmp_path)
    res = dl.install_plan(plan, tmp_path, FakeClient(b"<!DOCTYPE html>" + b"x" * 9000))
    assert res.failed and not (tmp_path / "SET" / "Card.full.jpg").exists()
    assert not list((tmp_path / "downloading").glob("*"))


def test_prepare_single_file(tmp_path):
    rows = [XMageCard("Encouraging Aviator", "SOS", "46", False)]
    p = printing("prepare", ["Encouraging Aviator"], "sos", "46")
    plan = plan_for_printing(tmp_path, p, rows)
    assert [f.path.name for f in plan.files] == ["Encouraging Aviator.full.jpg"]


def test_deck_parser():
    from xmage_image_helper.services.deck_parser import parse_deck_text
    e = parse_deck_text("NAME:x\n1 [ZNR:316] Archpriest of Iona\nSB: 2 [FRF:90] Alesha, Who Smiles at Death\n"
                        "LAYOUT SIDEBOARD:(0,0)(NONE,false,50)|\n4 Lightning Bolt\n2x Sol Ring\nCounterspell\n"
                        "1 Island (M21) 270\n")
    assert [(x.qty, x.name, x.set_code, x.number, x.sideboard) for x in e] == [
        (1, "Archpriest of Iona", "ZNR", "316", False), (2, "Alesha, Who Smiles at Death", "FRF", "90", True),
        (4, "Lightning Bolt", None, None, False), (2, "Sol Ring", None, None, False),
        (1, "Counterspell", None, None, False), (1, "Island", "M21", "270", False)]


def test_disable_zip_mode_changes_only_that_value():
    import winreg
    from xmage_image_helper.services import xmage_directory as xd
    key = r"Software\XMageImageHelperTest"
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, xd.ZIP_VALUE, 0, winreg.REG_SZ, "true")
            winreg.SetValueEx(k, "other/Value", 0, winreg.REG_SZ, "keep")
        ok, _ = xd.disable_zip_mode(key)
        assert ok
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            assert winreg.QueryValueEx(k, xd.ZIP_VALUE)[0] == "false"
            assert winreg.QueryValueEx(k, "other/Value")[0] == "keep"
        assert xd.disable_zip_mode(key) == (True, "ZIP mode was already off.")
        assert xd.enable_zip_mode(key)[0]
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            assert winreg.QueryValueEx(k, xd.ZIP_VALUE)[0] == "true"
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


def test_history_store(tmp_path):
    from xmage_image_helper.services.history_store import HistoryStore
    h = HistoryStore(tmp_path / "history.json")
    assert h.load() == []
    a = h.add("Deck A", "C:/a.dck", "1 Sol Ring", 3, 10)
    b = h.add("Pasted list", None, "1 Island", 0, 1, failed=1)
    items = h.load()
    assert [i["name"] for i in items][0] in ("Deck A", "Pasted list") and len(items) == 2
    h.remove(a["id"])
    assert [i["id"] for i in h.load()] == [b["id"]]
    h.clear()
    assert h.load() == []


def test_commander_colors():
    from types import SimpleNamespace as N
    from xmage_image_helper.services import deck_colors as dc
    class Fake:
        def collection(self, ids):
            return [{"color_identity": ["R", "W"]}], []
    items = [N(sideboard=False, name="Sol Ring", printing=None), N(sideboard=True, name="Bre", printing=N(id="x"))]
    assert dc.commander_colors(items, Fake()) == "WR"
    assert dc.commander_colors(items[:1], Fake()) == ""


def test_history_limits_per_kind(tmp_path):
    from xmage_image_helper.services.history_store import HistoryStore, MAX_PER_KIND
    h = HistoryStore(tmp_path / "h.json")
    for i in range(MAX_PER_KIND + 5):
        h.add(f"deck{i}", None, "t", 1, 1)
        h.add_card(f"card{i}", "znr", "Zendikar", str(i), "u", 1)
    assert len(h.load("deck")) == MAX_PER_KIND and len(h.load("card")) == MAX_PER_KIND
    assert h.load("card")[0]["name"] == f"card{MAX_PER_KIND + 4}"
    assert "deck0" not in [d["name"] for d in h.load("deck")]


def test_cardmarket_import(tmp_path):
    from xmage_image_helper.services import cardmarket_import as cm
    f = tmp_path / "a.csv"
    f.write_text("idProduct;groupCount;price\n1;2;0.1\n2;1;0.2\n1;1;0.1\n;3;0\n", encoding="utf-8")
    assert cm.read_articles(f) == [("1", 3), ("2", 1)]
    class Fake:
        def card_by_cardmarket(self, pid):
            from xmage_image_helper.services.scryfall_client import ScryfallError
            if pid == "2":
                raise ScryfallError("not_found", "x")
            return {"set": "tdm", "collector_number": "78", "name": "Desperate Measures"}
    lines, missing = cm.to_deck_lines(cm.read_articles(f), Fake())
    assert lines == ["3 [TDM:78] Desperate Measures"] and missing == ["2"]
    bad = tmp_path / "b.csv"
    bad.write_text("foo;bar\n1;2\n", encoding="utf-8")
    import pytest
    with pytest.raises(ValueError):
        cm.read_articles(bad)


def test_history_same_deck_replaces(tmp_path):
    from xmage_image_helper.services.history_store import HistoryStore
    h = HistoryStore(tmp_path / "h.json")
    h.add("Cardmarket Import 2026-12-15", None, "1 A", 0, 1)
    h.set_colors(None, "1 A", "UB")
    h.add("Cardmarket Import 2026-12-15", None, "1 A", 1, 1)
    items = h.load("deck")
    assert len(items) == 1 and items[0]["images"] == 1 and items[0]["colors"] == "UB"


def test_image_library_grouping_and_filter(tmp_path):
    from pathlib import Path
    from xmage_image_helper.services import image_library as lib
    def mk(name, set_, num, **meta):
        c = lib.LibCard(set_, num, name, Path("x.jpg"), 1.0)
        c.meta = meta
        return c
    cards = [mk("Sol Ring", "C21", "263", type_line="Artifact", colors=[], color_identity=[], cmc=1, rarity="uncommon"),
             mk("Bolt", "M11", "146", type_line="Instant", colors=["R"], color_identity=["R"], cmc=1, rarity="common"),
             mk("Elf", "M11", "180", type_line="Creature - Elf", colors=["G"], color_identity=["G"], cmc=1, rarity="common")]
    g = lib.group_cards(cards, "Type", "Name", False)
    assert [t for t, _ in g] == ["CREATURE", "ARTIFACT", "INSTANT"]
    g = lib.group_cards(cards, "Color", "Name", False)
    assert [t for t, _ in g] == ["RED", "GREEN", "COLORLESS"]
    assert [c.name for c in lib.group_cards(cards, "No Grouping", "Name", True)[0][1]] == ["Sol Ring", "Elf", "Bolt"]
    deck = {"kind": "deck", "text": "1 [M11:146] Bolt\n1 Sol Ring\n"}
    assert sorted(c.name for c in lib.filter_by_entries(cards, [deck])) == ["Bolt", "Sol Ring"]
    one = {"kind": "card", "set": "M11", "number": "180", "name": "Elf"}
    assert [c.name for c in lib.filter_by_entries(cards, [one])] == ["Elf"]
    store = lib.MetaStore(tmp_path / "m.json")
    class Fake:
        def collection(self, ids):
            return [{"set": "m11", "collector_number": "146", "type_line": "Instant", "colors": ["R"], "cmc": 1}], []
    c = mk("Bolt", "M11", "146")
    store.fetch([c], Fake())
    assert lib.MetaStore(tmp_path / "m.json").data["M11|146"]["type_line"] == "Instant"


def test_deck_writer_roundtrip(tmp_path):
    from xmage_image_helper.services.deck_writer import Deck, write_dck, read_dck
    d = Deck(name="Test", author="Me")
    d.add("Arcane Signet", "eld", "331", 2)
    d.add("Arcane Signet", "ELD", "331", 1)
    d.add("Bre of Clan Stoutarm", "CMR", "123", 1, side=True)
    d.add("Island", "", "", 5)
    assert d.main_count == 8 and d.side_count == 1
    p = tmp_path / "x.dck"
    write_dck(p, d)
    raw = p.read_bytes().decode("utf-8")
    assert raw.splitlines() == ["NAME:Test", "AUTHOR:Me", "3 [ELD:331] Arcane Signet", "5 Island",
                                "SB: 1 [CMR:123] Bre of Clan Stoutarm"]
    assert "\r\n" in raw
    r = read_dck(p)
    assert (r.name, r.author, r.main_count, r.side_count) == ("Test", "Me", 8, 1)
    r.move("ELD|331", True, 2)
    assert r.find("ELD|331").main == 1 and r.find("ELD|331").side == 2
    r.remove("ELD|331", False)
    assert r.find("ELD|331").main == 0 and r.find("ELD|331").side == 2
    r.remove("ELD|331", True)
    assert r.find("ELD|331") is None


def test_deck_resolve_missing_printing():
    from xmage_image_helper.services.deck_writer import Deck
    d = Deck()
    d.add("Island", "", "", 2)
    d.add("Island", "M11", "234", 1)
    d.add("Mystery", "", "", 1)
    bad = d.resolve(lambda n: ("m11", "234") if n == "Island" else None)
    assert [c.name for c in bad] == ["Mystery"]
    assert d.find("M11|234").main == 3


def test_card_search():
    from xmage_image_helper.services.xmage_naming import XMageCard
    from xmage_image_helper.services import card_search as cs
    class Idx:
        def all_cards(self):
            yield XMageCard("Lightning Bolt", "3ED", "162", False, mana_value=1, rarity="Common", types="Instant", colors="R")
            yield XMageCard("Lightning Bolt", "M11", "149", False, mana_value=1, rarity="Common", types="Instant", colors="R")
            yield XMageCard("Birds of Paradise", "M12", "165", False, mana_value=1, rarity="Rare", types="Creature", subtypes="Bird", colors="G")
            yield XMageCard("Sol Ring", "C21", "263", False, mana_value=1, rarity="Uncommon", types="Artifact")
            yield XMageCard("Night Side", "X", "1", False, night_card=True)
    cat = cs.build_catalog(Idx())
    assert [e.name for e in cat] == ["Birds of Paradise", "Lightning Bolt", "Sol Ring"]
    assert len(cat[1].printings) == 2
    r, n = cs.search(cat, "bolt")
    assert [e.name for e in r] == ["Lightning Bolt"] and n == 1
    assert cs.search(cat, color="Colorless")[0][0].name == "Sol Ring"
    assert cs.search(cat, type_="Creature")[0][0].name == "Birds of Paradise"
    assert cs.search(cat, rarity="Rare")[1] == 1
    assert cs.search(cat, owned_names={"solring"})[1] == 1
    assert cs.search(cat, mv="1")[1] == 3 and cs.search(cat, mv="2")[1] == 0


def test_card_search_ranking():
    from xmage_image_helper.services.xmage_naming import XMageCard
    from xmage_image_helper.services import card_search as cs
    class Idx:
        def all_cards(self):
            for n in ("Abolt", "Bolt Bend", "Bolt", "Lightning Bolt"):
                yield XMageCard(n, "X", n, False)
    r, _ = cs.search(cs.build_catalog(Idx()), "bolt")
    assert [e.name for e in r] == ["Bolt", "Bolt Bend", "Abolt", "Lightning Bolt"]


def test_deck_custom_layout(tmp_path):
    from xmage_image_helper.services.deck_writer import Deck, write_dck, read_dck
    d = Deck(name="L")
    d.add("A", "ELD", "1", 2)
    d.add("B", "ELD", "2", 1)
    d.add("C", "ELD", "3", 1, side=True)
    d.seed_layout([["ELD|1", "ELD|1"], ["ELD|2"]], [["ELD|3"]])
    d.add("D", "ELD", "4", 1)                         # a new card opens its own column at the end
    assert d.layout["main"] == [["ELD|1", "ELD|1"], ["ELD|2"], ["ELD|4"]]
    d.add("A", "ELD", "1", 1)                         # another copy joins the column of the same card
    assert d.layout["main"][0] == ["ELD|1", "ELD|1", "ELD|1"]
    d.layout_move(False, 1, 0, False, 0, 1, False)    # B into column 0, between the A's
    assert d.layout["main"] == [["ELD|1", "ELD|2", "ELD|1", "ELD|1"], ["ELD|4"]]
    d.layout_move(False, 1, 0, False, 0, 0, True)     # D to a new first column; the others are pushed aside
    assert d.layout["main"][0] == ["ELD|4"] and len(d.layout["main"]) == 2
    d.layout_move(False, 0, 0, True, 0, 1, False)     # D moves to the sideboard
    assert d.find("ELD|4").side == 1 and d.find("ELD|4").main == 0
    assert d.layout["side"] == [["ELD|3", "ELD|4"]]
    p = tmp_path / "l.dck"
    write_dck(p, d)
    text = p.read_text(encoding="utf-8")
    assert "LAYOUT MAIN:(1,1)(NONE,false,50)|([ELD:1],[ELD:2],[ELD:1],[ELD:1])" in text
    assert "LAYOUT SIDEBOARD:(1,1)(NONE,false,50)|([ELD:3],[ELD:4])" in text
    r = read_dck(p)
    assert r.layout == d.layout and r.main_count == 4 and r.side_count == 2
    d.remove("ELD|2", False)
    assert "ELD|2" not in sum(d.layout["main"], [])


def test_maybeboard_store(tmp_path):
    from xmage_image_helper.services.maybeboard import Maybeboard
    p = tmp_path / "maybeboard.json"
    m = Maybeboard(p)
    assert m.add("Sol Ring", "c21", "263") and not m.add("sol ring")
    m.add("Counterspell")
    assert [c["name"] for c in Maybeboard(p).cards] == ["Sol Ring", "Counterspell"]
    assert Maybeboard(p).cards[0]["set"] == "C21"
    m.remove("SOL RING")
    assert [c["name"] for c in Maybeboard(p).cards] == ["Counterspell"]
    p.write_text("not json")
    assert Maybeboard(p).cards == []


def test_deck_add_at_layout():
    from xmage_image_helper.services.deck_writer import Deck
    d = Deck()
    d.add("A", "ELD", "1", 1)
    d.add("B", "ELD", "2", 1)
    d.seed_layout([["ELD|1", "ELD|2"], []], [])
    d.add_at("C", "ELD", "3", 1, False, 0, 1, False)           # between A and B in column 0
    assert d.layout["main"][0] == ["ELD|1", "ELD|3", "ELD|2"]
    d.add_at("D", "ELD", "4", 2, False, 0, 0, True)            # a new first column with both copies
    assert d.layout["main"][0] == ["ELD|4", "ELD|4"] and len(d.layout["main"]) == 2
    d.add_at("A", "ELD", "1", 1, False, 1, 3, False)           # another A at the bottom of column 1
    assert d.layout["main"][1] == ["ELD|1", "ELD|3", "ELD|2", "ELD|1"]
    assert d.find("ELD|1").main == 2


def test_deck_layout_separate_creatures_rows(tmp_path):
    """XMage writes two rows (creatures, other cards) with padding "()" and keeps sort / card size: so do we."""
    from xmage_image_helper.services.deck_writer import write_dck, read_dck
    src = ("NAME:t\n2 [ELD:1] A\n1 [ELD:2] B\n1 [ELD:3] C\n1 [ELD:4] D\n"
           "LAYOUT MAIN:(2,3)(CMC,true,68)|()([ELD:1],[ELD:1])([ELD:2])([ELD:3])()([ELD:4])\n"
           "LAYOUT SIDEBOARD:(1,0)(NONE,false,50)|\n")
    p = tmp_path / "t.dck"
    p.write_text(src, encoding="utf-8")
    d = read_dck(p)
    assert d.layout["main"] == [["ELD|1", "ELD|1"], ["ELD|2"], ["ELD|3"], ["ELD|4"]]
    assert d.layout["sep"] is True and d.layout["sort"] == "CMC" and d.layout["size"] == 68
    d.layout["brk"] = 2                                   # the editor works this out from the card types
    out = tmp_path / "o.dck"
    write_dck(out, d)
    line = [l for l in out.read_text(encoding="utf-8").splitlines() if l.startswith("LAYOUT MAIN")][0]
    assert line == "LAYOUT MAIN:(2,3)(CMC,true,68)|()([ELD:1],[ELD:1])([ELD:2])([ELD:3])()([ELD:4])"   # exactly as read
    d.layout["brk"] = 1                                   # rows changed: padded with empty stacks
    write_dck(out, d)
    line = [l for l in out.read_text(encoding="utf-8").splitlines() if l.startswith("LAYOUT MAIN")][0]
    assert line == "LAYOUT MAIN:(2,3)(CMC,true,68)|([ELD:1],[ELD:1])()()([ELD:2])([ELD:3])([ELD:4])"
