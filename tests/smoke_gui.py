"""Manual smoke test: drives the real window offscreen. Usage: python tests/smoke_gui.py <images_dir> <client_dir>"""
import os, sys, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from pathlib import Path
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from xmage_image_helper.config.settings_store import Settings, SettingsStore
from xmage_image_helper.ui.main_window import MainWindow
from xmage_image_helper.ui.theme import build_style, load_font

images, client = sys.argv[1], sys.argv[2]
app = QApplication([]); app.setStyleSheet(build_style(load_font(app)))
store = SettingsStore(Path(tempfile.mkdtemp()) / "s.json")
w = MainWindow(store, Settings(images_dir=images, client_dir=client)); w.show()

def wait(cond, secs=90):
    t0 = time.time()
    while not cond() and time.time() - t0 < secs:
        app.processEvents(QEventLoop.AllEvents, 50)
    assert cond(), "timeout"

wait(lambda: w.index is not None)
print("index:", w.index_msg)
w.input.setText(sys.argv[3] if len(sys.argv) > 3 else "https://scryfall.com/card/blb/49/eluge-the-shoreless-sea")
w.find_card(); wait(lambda: not w._busy and w.resolution is not None)
p = w.current_printing()
print("selected:", p.label(), "| visible", len(w.visible), "of", len(w.resolution.printings), "|", w.lbl_pos.text())
print("dest:", w.dest.toPlainText().replace("\n", " / "))
wait(lambda: w.preview.pixmap() is not None and not w.preview.pixmap().isNull(), 30); print("preview ok")
print("download enabled:", w.btn_dl.isEnabled())
w.step(1); print("after next:", w.lbl_pos.text(), "|", w.current_printing().label())
w.step(-1)
if w.btn_dl.isEnabled():
    w.download(); wait(lambda: not w._busy and "Saved" in w.status.text() or "Failed" in w.status.text())
    print("status:", w.status.text()[-300:])
    print("files:", [str(f) for f in Path(images).rglob("*") if f.is_file()])
