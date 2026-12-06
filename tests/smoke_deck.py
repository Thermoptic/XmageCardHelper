"""Manual smoke test of the deck dialog: python tests/smoke_deck.py <images_dir> <client_dir> <deck.dck>"""
import os, sys, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
from PySide6.QtCore import QEventLoop
from PySide6.QtWidgets import QApplication, QMessageBox
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from xmage_image_helper.config.settings_store import Settings, SettingsStore
from xmage_image_helper.ui.main_window import MainWindow
from xmage_image_helper.ui.deck_dialog import DeckDialog
from xmage_image_helper.ui.theme import STYLE

images, client, deck = sys.argv[1:4]
app = QApplication([]); app.setStyleSheet(STYLE)
w = MainWindow(SettingsStore(Path(tempfile.mkdtemp()) / "s.json"), Settings(images_dir=images, client_dir=client))
def wait(cond, secs=180):
    t0 = time.time()
    while not cond() and time.time() - t0 < secs:
        app.processEvents(QEventLoop.AllEvents, 50)
    assert cond(), "timeout"
wait(lambda: w.index is not None)
d = DeckDialog(w)
d.text.setPlainText(Path(deck).read_text(encoding="utf-8"))
d.scan(); wait(lambda: d.items)
print("scan:", d.summary.text()[-200:], "| rows", d.table.rowCount(), "| btn:", d.b_dl.text())
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
d.download(); wait(lambda: d.b_scan.isEnabled() and "Saved" in d.summary.text())
print("after:", d.summary.text()[:300].replace("<br>", " | "))
d.scan(); wait(lambda: d.b_scan.isEnabled() and d.items and all(i.status == "have" for i in d.items) or False, 60)
print("rescan:", d.summary.text()[-120:])
