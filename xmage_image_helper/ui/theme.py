"""Solar Mono theme (light/dark + accent) and font loading."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase

from . import colors as C

PREFERRED = ("Lato", "IBM Plex Mono", "JetBrains Mono")
FAMILY = PREFERRED[0]
_family = FAMILY
_check = ""


def _asset(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / rel


def load_font(app) -> str:
    """Load bundled fonts; use IBM Plex Mono if bundled, else JetBrains Mono, else Consolas."""
    global _family
    for f in _asset("assets/fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))
    have = set(QFontDatabase.families())
    _family = next((f for f in PREFERRED if f in have), "Consolas")
    font = QFont(_family, 10)
    app.setFont(font)
    return _family


def apply_theme(app, mode: str, accent: str) -> None:
    C.apply(mode, accent)
    from ..config.paths import app_data_dir
    from .icons import write_check_png
    global _check
    _check = write_check_png(app_data_dir() / "theme" / "check.png").as_posix()
    app.setStyleSheet(build_style(_family))


def build_style(family: str | None = None) -> str:
    family = family or _family
    c = C
    hover = c.blend(c.ACCENT, c.TEXT if c.MODE == "light" else "#FFFFFF", 0.14)
    dis = c.blend(c.ACCENT, c.BG, 0.62)
    warn_bg = c.blend(c.WARN, c.PANEL, 0.88)
    return f"""
* {{ font-family: "{family}", "Segoe UI", sans-serif; font-size: 10pt; }}
QWidget {{ background: {c.BG}; color: {c.TEXT}; }}
QLabel {{ background: transparent; }}
QWidget#plain {{ background: transparent; }}
QLabel#appTitle {{ font-size: 12pt; font-weight: 700; }}
QLabel#section {{ color: {c.TEXT}; font-size: 9pt; font-weight: 700; letter-spacing: 1px; }}
QLabel#muted {{ color: {c.MUTED}; }}
QLabel#cardname {{ font-size: 14pt; font-weight: 700; }}
QLabel#preview {{ background: transparent; border: 0; color: {c.MUTED}; }}
QFrame#colDeck, QFrame#colCard {{ background: {c.BG}; border: 0; }}
QFrame#infobox {{ background: {c.PANEL}; border: 0; border-top: 2px solid {c.TEXT}; border-bottom: 2px solid {c.TEXT};
  border-left: 1px solid {c.BORDER}; border-right: 1px solid {c.BORDER}; border-radius: 0; }}
QFrame#infobox QLabel {{ background: transparent; }}
QFrame#card, QFrame#zipcard {{ background: {c.PANEL}; border: 1px solid {c.BORDER}; border-radius: 10px; }}
QFrame#zipcard {{ border: 1px solid {c.ACCENT}; }}
QFrame#card QLabel, QFrame#card QCheckBox, QFrame#zipcard QLabel {{ background: transparent; }}
QFrame#warnbox {{ background: {warn_bg}; border: 1px solid {c.WARN}; border-radius: 8px; }}
QFrame#warnbox QLabel {{ background: transparent; }}
QFrame#colDeck QLabel, QFrame#colDeck QCheckBox, QFrame#colCard QLabel, QFrame#colCard QCheckBox {{ background: transparent; }}
QWidget#side {{ background: {c.SIDE}; border-right: 1px solid {c.BORDER}; }}
QWidget#side QLabel {{ background: transparent; }}
QPushButton#nav {{ background: transparent; border: 0; border-left: 3px solid transparent; border-radius: 0;
  padding: 11px 16px; text-align: left; color: {c.TEXT}; font-size: 11pt; }}
QToolButton#copybtn {{ background: transparent; border: 0; border-radius: 6px; padding: 0; }}
QToolButton#copybtn:hover {{ background: {c.SEL}; }}
QPushButton#nav:hover {{ background: {c.SEL}; }}
QPushButton#nav:checked {{ background: {c.SEL}; font-weight: 700; border-left: 3px solid {c.ACCENT}; }}
QWidget#titlebar {{ background: {c.HD}; border: 0; }}
QWidget#titlebar QLabel {{ background: transparent; color: #FFFFFF; font-size: 11pt; font-weight: 700; }}
QPushButton#winbtn, QPushButton#winclose {{ background: transparent; border: 0; border-radius: 0; padding: 0;
  min-width: 48px; max-width: 48px; min-height: 40px; max-height: 40px; color: #FFFFFF; font-size: 12pt; }}
QPushButton#winbtn:hover {{ background: rgba(255,255,255,0.16); }}
QPushButton#winclose:hover {{ background: #D32F2F; color: #FFFFFF; }}
QWidget#statusbar {{ background: {c.HD}; }}
QLabel#statusbar {{ background: transparent; color: #FFFFFF; font-weight: 700; font-size: 9pt; }}

QLineEdit, QPlainTextEdit, QComboBox {{
  background: {c.PANEL}; border: 1px solid {c.BORDER2}; border-radius: 4px; padding: 8px 12px;
  selection-background-color: {c.SEL}; selection-color: {c.TEXT}; }}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {c.ACCENT}; }}
QPlainTextEdit {{ padding: 8px 10px; }}
QComboBox::drop-down {{ border: 0; width: 26px; }}
QComboBox QAbstractItemView {{ background: {c.PANEL}; border: 1px solid {c.BORDER2}; outline: 0;
  padding: 6px; font-size: 11pt; color: {c.TEXT}; selection-background-color: {c.SEL}; selection-color: {c.TEXT}; }}
QComboBox QAbstractItemView::item {{ min-height: 34px; padding: 0 12px; margin: 2px 0; border-radius: 4px; }}
QComboBox QAbstractItemView::item:hover {{ background: {c.SEL}; }}
QComboBox QAbstractItemView::item:selected {{ background: {c.SEL}; color: {c.TEXT}; }}

QPushButton, QToolButton {{
  background: {c.PANEL}; border: 1px solid {c.ACCENT_TEXT}; color: {c.ACCENT_TEXT}; border-radius: 4px; padding: 8px 18px; }}
QPushButton:hover, QToolButton:hover {{ background: {c.SEL}; }}
QPushButton:disabled, QToolButton:disabled {{ color: {c.BORDER2}; background: {c.BG}; border-color: {c.BORDER}; }}
QPushButton#primary {{ background: {c.ACCENT}; border: 1px solid {c.ACCENT}; color: {c.ON_ACCENT}; font-weight: 700; }}
QPushButton#primary:hover {{ background: {hover}; border-color: {hover}; }}
QPushButton#primary:disabled {{ background: {dis}; border-color: {dis}; color: {c.ON_ACCENT}; }}
QToolButton {{ padding: 8px 14px; }}

QTreeWidget {{ background: {c.PANEL}; border: 1px solid {c.BORDER}; border-radius: 4px; outline: 0;
  selection-background-color: {c.SEL}; selection-color: {c.TEXT}; }}
QTreeWidget::item {{ padding: 0 8px; }}
QTreeWidget::item:selected {{ background: {c.SEL}; color: {c.TEXT}; }}
QTableWidget {{ background: {c.PANEL}; border: 1px solid {c.BORDER}; border-radius: 4px; outline: 0;
  selection-background-color: {c.SEL}; selection-color: {c.TEXT}; }}
QTableWidget::item {{ padding: 2px 10px; border-bottom: 1px solid {c.BORDER}; }}
QListWidget#maybelist {{ background: {c.PANEL}; border: 1px solid {c.BORDER}; border-radius: 4px; outline: 0; }}
QListWidget#maybelist::item {{ padding: 8px 12px; border-bottom: 1px solid {c.BORDER}; color: {c.TEXT}; }}
QListWidget#maybelist::item:selected {{ background: {c.SEL}; color: {c.TEXT}; }}
QHeaderView::section {{ background: {c.HD}; color: #FFFFFF; border: 0; padding: 8px 10px; font-size: 9pt;
  font-weight: 700; text-align: left; }}
QTableCornerButton::section {{ background: {c.HD}; border: 0; }}

QProgressBar {{ background: {c.BORDER}; border: 0; border-radius: 3px; min-height: 6px; max-height: 6px; }}
QProgressBar::chunk {{ background: {c.ACCENT}; border-radius: 3px; }}

QFrame#rail {{ background: {c.PANEL}; border-left: 1px solid {c.BORDER}; }}
QToolButton#railbtn {{ background: transparent; border: 0; border-radius: 8px; padding: 0; }}
QToolButton#railbtn:hover {{ background: {c.SEL}; }}
QToolButton#railbtn:checked {{ background: {c.SEL}; }}
QLabel#fieldlabel {{ color: {c.MUTED}; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }}
QFrame#toolbar {{ background: {c.PANEL}; border: 1px solid {c.BORDER}; border-radius: 8px; }}
QFrame#toolbar QLabel, QFrame#toolbar QWidget {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 4px; background: {c.BORDER}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c.ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c.ACCENT}; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c.BORDER2}; border-radius: 3px; min-height: 28px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {c.BORDER2}; border-radius: 3px; min-width: 28px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QCheckBox {{ spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 20px; height: 20px; border: 1px solid {c.BORDER2}; border-radius: 3px; background: {c.PANEL}; }}
QCheckBox::indicator:hover {{ border-color: {c.ACCENT}; }}
QCheckBox::indicator:checked {{ background: {c.ACCENT}; border-color: {c.ACCENT}; image: url({_check}); }}
QSplitter::handle {{ background: {c.BORDER}; }}
QMenu {{ background: {c.PANEL}; color: {c.TEXT}; border: 1px solid {c.BORDER2}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ background: transparent; padding: 8px 26px 8px 14px; margin: 1px 0; border-radius: 6px; }}
QMenu::item:selected {{ background: {c.SEL}; color: {c.TEXT}; }}
QMenu::item:disabled {{ color: {c.BORDER2}; background: transparent; }}
QMenu::separator {{ height: 1px; background: {c.BORDER}; margin: 6px 8px; }}
QToolTip {{ background: {c.TEXT}; color: {c.BG}; border: 0; padding: 4px 8px; }}
QDialog, QMessageBox {{ background: {c.BG}; }}
"""


def styled_menu(parent=None):
    """A QMenu with real rounded corners (needs a translucent, frameless popup window)."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMenu
    m = QMenu(parent)
    m.setWindowFlags(m.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    m.setAttribute(Qt.WA_TranslucentBackground, True)
    return m


def _box(parent, title: str, text: str, buttons):
    from PySide6.QtWidgets import QMessageBox
    b = QMessageBox(parent)
    b.setIcon(QMessageBox.NoIcon)   # no icon: the text gets the whole dialog width
    b.setWindowTitle(title)
    b.setText(text)
    b.setStandardButtons(buttons)
    return b


def confirm(parent, title: str, text: str) -> bool:
    from PySide6.QtWidgets import QMessageBox
    b = _box(parent, title, text, QMessageBox.Yes | QMessageBox.No)
    b.setDefaultButton(QMessageBox.Yes)
    return b.exec() == QMessageBox.Yes


def notify(parent, title: str, text: str) -> None:
    from PySide6.QtWidgets import QMessageBox
    _box(parent, title, text, QMessageBox.Ok).exec()
