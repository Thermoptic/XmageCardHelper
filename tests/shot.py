"""Render the main window to a PNG: python tests/shot.py <images_dir> <client_dir> <deck.dck> <out.png>"""
import os, sys, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
from PySide6.QtCore import QEventLoop
from PySide6.QtWidgets import QApplication
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from xmage_image_helper.config.settings_store import Settings, SettingsStore
from xmage_image_helper.ui.main_window import MainWindow
from xmage_image_helper.ui.theme import apply_theme, load_font
images, client, deck, out = sys.argv[1:5]
mode = sys.argv[5] if len(sys.argv) > 5 else "light"; acc = sys.argv[6] if len(sys.argv) > 6 else "Orange"
app = QApplication([]); fam = load_font(app); apply_theme(app, mode, acc); print("font:", fam)
w = MainWindow(SettingsStore(Path(tempfile.mkdtemp()) / "s.json"), Settings(images_dir=images, client_dir=client)); w.show()
def wait(cond, secs=120):
    t0 = time.time()
    while not cond() and time.time() - t0 < secs: app.processEvents(QEventLoop.AllEvents, 50)
    assert cond(), "timeout"
wait(lambda: w.index is not None)
w.deck_panel.text.setPlainText(Path(deck).read_text(encoding="utf-8")); w.deck_panel.scan(); wait(lambda: w.deck_panel.items)
w.input.setText("https://scryfall.com/card/znr/174/valakut-awakening-valakut-stoneforge"); w.find_card()
wait(lambda: not w._busy and w.resolution is not None)
wait(lambda: w._cur_pm is not None and w._cur_pm is not w._back, 30)
for _ in range(20): app.processEvents(QEventLoop.AllEvents, 50)
w.grab().save(out); print("saved", out)
