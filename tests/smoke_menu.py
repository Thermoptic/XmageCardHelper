"""Offscreen check: deck double-click -> preview, context-menu helpers."""
import os, sys, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
from PySide6.QtCore import QEventLoop
from PySide6.QtWidgets import QApplication
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from xmage_image_helper.config.settings_store import Settings, SettingsStore
from xmage_image_helper.ui.main_window import MainWindow
from xmage_image_helper.ui.theme import apply_theme, load_font
images, client, deck = sys.argv[1:4]
app = QApplication([]); load_font(app); apply_theme(app, "light", "Purple")
w = MainWindow(SettingsStore(Path(tempfile.mkdtemp()) / "s.json"), Settings(images_dir=images, client_dir=client)); w.show()
def wait(cond, secs=120):
    t0 = time.time()
    while not cond() and time.time() - t0 < secs: app.processEvents(QEventLoop.AllEvents, 50)
    assert cond(), "timeout"
wait(lambda: w.index is not None)
w.deck_panel.text.setPlainText(Path(deck).read_text(encoding="utf-8")); w.deck_panel.scan(); wait(lambda: w.deck_panel.items)
it = w.deck_panel.items[1]
print("url:", w.deck_panel.scryfall_url(it)); print("line:", w.deck_panel.deck_line(it))
w.deck_panel.table.cellDoubleClicked.emit(1, 1)
wait(lambda: not w._busy and w.resolution is not None)
print("preview shows:", w.current_printing().name, w.current_printing().set_code, w.current_printing().collector_number)
