import logging
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from xmage_image_helper.config.paths import app_data_dir
from xmage_image_helper.config.settings_store import SettingsStore
from xmage_image_helper.services import xmage_card_db, xmage_directory as xd
from xmage_image_helper.ui.first_run_setup import FirstRunSetup
from xmage_image_helper.ui.main_window import MainWindow
from xmage_image_helper.ui.icons import app_icon
from xmage_image_helper.ui.theme import apply_theme, load_font


def ensure_setup(store: SettingsStore, s) -> bool:
    """Revalidate the saved folder; otherwise run first-run / recovery setup."""
    if s.images_dir and xd.validate_images_dir(s.images_dir).ok:
        if not s.client_dir:
            d = xd.derive_client_dir(Path(s.images_dir))
            if d:
                s.client_dir = str(d)
                store.save(s)
        if s.client_dir:
            return True
        message = "The XMage client folder is needed to look up exact image file names."
    elif s.images_dir:
        st = xd.validate_images_dir(s.images_dir)
        message = f"The saved folder is no longer usable ({'; '.join(st.errors)}). Please choose it again."
    else:
        message = "Choose the folder XMage reads card images from."
    images, source = s.images_dir, ""
    if not images:
        for c in xd.candidates():
            if xd.validate_images_dir(c.path).ok:
                images, source = str(c.path), c.source
                break
        if source:
            message = f"Found automatically via {source}. Check it and continue."
        else:
            message = ("Automatic detection did not find a usable XMage image folder. XMage's default is "
                       "'plugins\\images' inside its client folder (not %APPDATA%). Please Browse for it.")
    client = s.client_dir or (str(xd.derive_client_dir(Path(images))) if images and xd.derive_client_dir(Path(images)) else "")
    dlg = FirstRunSetup(message, images, client)
    if dlg.exec():
        s.images_dir, s.client_dir = dlg.panel.images_dir(), dlg.panel.client_dir()
        store.save(s)
        return True
    return False


def main() -> int:
    logging.basicConfig(filename=str(app_data_dir() / "app.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = QApplication(sys.argv)
    load_font(app)
    app.setWindowIcon(app_icon())
    store = SettingsStore()
    settings = store.load()
    apply_theme(app, settings.theme, settings.accent)
    if not ensure_setup(store, settings):
        return 0
    win = MainWindow(store, settings)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
