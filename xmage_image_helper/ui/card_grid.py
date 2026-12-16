"""CardGrid: a scrollable wall of card images grouped in collapsible sections (like Scryfall's grid view).

Only the tiles on screen are painted, and their thumbnails are loaded from disk in the background, so thousands of
cards stay fast. The tile size is set from outside (slider) and the grid re-flows to fit the width."""
from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import QObject, QPoint, QRectF, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea

from . import colors as C

ASPECT = 488 / 680           # card width / height
MARGIN, GAP, HEADER_H, SEC_GAP = 24, 18, 46, 14
CACHE_MAX = 900              # thumbnails kept in memory


class _Signals(QObject):
    loaded = Signal(str, int, QImage)


class _Thumb(QRunnable):
    def __init__(self, path: str, w: int, sig: _Signals):
        super().__init__()
        self.path, self.w, self.sig = path, w, sig

    def run(self):
        r = QImageReader(self.path)
        r.setAutoTransform(True)
        size = r.size()
        if size.isValid() and size.width() > 0:
            r.setScaledSize(QSize(self.w, max(int(self.w * size.height() / size.width()), 1)))
        img = r.read()
        self.sig.loaded.emit(self.path, self.w, img)


class CardGrid(QAbstractScrollArea):
    activated = Signal(object)                 # double-click on a card (LibCard)
    context = Signal(object, QPoint)           # right-click on a card, global position
    selected = Signal(object)

    def __init__(self):
        super().__init__()
        self.setFrameShape(QAbstractScrollArea.NoFrame)
        self.viewport().setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.verticalScrollBar().setSingleStep(48)
        self.tile_w = 170
        self.show_names = True
        self.groups: list = []                 # [(title, [LibCard])]
        self.collapsed: set = set()
        self.sel = None                        # selected LibCard
        self.counts: dict = {}                 # card.key -> copies in the deck being edited (shown as a badge)
        self._secs: list = []
        self._total = 0
        self._cache: OrderedDict = OrderedDict()
        self._pending: set = set()
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(3)
        self._sig = _Signals()
        self._sig.loaded.connect(self._thumb_loaded)
        self.empty_text = ""
        self.setMouseTracking(False)

    # ------------------------------------------------------------ data / size
    def set_groups(self, groups: list):
        self.groups = groups
        self._relayout(keep_scroll=False)

    def set_tile_width(self, w: int):
        if w != self.tile_w:
            self.tile_w = w
            self._cache.clear()
            self._pending.clear()
            self._relayout()

    def set_show_names(self, on: bool):
        self.show_names = on
        self._relayout()

    # ------------------------------------------------------------ layout
    @property
    def tile_h(self) -> int:
        return int(self.tile_w / ASPECT)

    @property
    def label_h(self) -> int:
        return 40 if self.show_names else 0

    def _cols(self) -> int:
        return max(1, (self.viewport().width() - 2 * MARGIN + GAP) // (self.tile_w + GAP))

    def _relayout(self, keep_scroll: bool = True):
        cols, y = self._cols(), 12
        self._secs = []
        row_h = self.tile_h + self.label_h + GAP
        multi = len(self.groups) > 1 or (self.groups and self.groups[0][0] != "ALL CARDS")
        for title, cards in self.groups:
            hh = HEADER_H if multi else 0
            rows = 0 if title in self.collapsed else -(-len(cards) // cols)
            h = hh + rows * row_h
            self._secs.append({"title": title, "cards": cards, "y": y, "h": h, "hh": hh, "cols": cols})
            y += h + SEC_GAP
        self._total = y + 20
        vb = self.verticalScrollBar()
        old = vb.value()
        vb.setRange(0, max(0, self._total - self.viewport().height()))
        vb.setPageStep(self.viewport().height())
        vb.setValue(old if keep_scroll else 0)
        self.viewport().update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    def scrollContentsBy(self, dx, dy):
        self.viewport().update()

    # ------------------------------------------------------------ painting
    def _tile_rect(self, sec: dict, i: int) -> QRectF:
        cols = sec["cols"]
        r, c = divmod(i, cols)
        x = MARGIN + c * (self.tile_w + GAP)
        y = sec["y"] + sec["hh"] + r * (self.tile_h + self.label_h + GAP)
        return QRectF(x, y, self.tile_w, self.tile_h)

    def _thumb(self, card):
        if card.path is None:
            return None                        # a card you have no image for: drawn as a name plate
        key = (str(card.path), self.tile_w)
        pm = self._cache.get(key)
        if pm is not None:
            self._cache.move_to_end(key)
            return pm
        if key not in self._pending:
            self._pending.add(key)
            self._pool.start(_Thumb(str(card.path), int(self.tile_w * self.devicePixelRatioF()), self._sig))
        return None

    def _thumb_loaded(self, path: str, w: int, img: QImage):
        w_logical = int(round(w / self.devicePixelRatioF()))
        key = (path, w_logical)
        self._pending.discard(key)
        if img.isNull() or w_logical != self.tile_w:
            return
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(self.devicePixelRatioF())
        self._cache[key] = pm
        while len(self._cache) > CACHE_MAX:
            self._cache.popitem(last=False)
        self.viewport().update()

    def paintEvent(self, e):
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.viewport().rect(), QColor(C.PANEL))
        top = self.verticalScrollBar().value()
        bottom = top + self.viewport().height()
        p.translate(0, -top)
        if not self.groups:
            p.setPen(QColor(C.MUTED))
            p.drawText(QRectF(0, top, self.viewport().width(), self.viewport().height()), Qt.AlignCenter,
                       self.empty_text)
            return
        small = QFont(self.font())
        small.setPixelSize(12)
        bold = QFont(small)
        bold.setBold(True)
        radius = self.tile_w * 0.047
        row_h = self.tile_h + self.label_h + GAP
        for sec in self._secs:
            if sec["y"] + sec["h"] < top or sec["y"] > bottom:
                continue
            if sec["hh"]:
                self._paint_header(p, sec)
            if sec["title"] in self.collapsed:
                continue
            cards, cols = sec["cards"], sec["cols"]
            first = max(0, int((top - sec["y"] - sec["hh"]) // row_h)) * cols
            last = min(len(cards), (int((bottom - sec["y"] - sec["hh"]) // row_h) + 1) * cols)
            for i in range(first, last):
                self._paint_tile(p, cards[i], self._tile_rect(sec, i), radius, small, bold)

    def _paint_header(self, p: QPainter, sec: dict):
        y = sec["y"]
        p.setPen(QColor(C.TEXT))
        f = QFont(self.font())
        f.setPixelSize(15)
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.6)
        p.setFont(f)
        arrow = "▸" if sec["title"] in self.collapsed else "▾"
        p.setPen(QColor(C.MUTED))
        p.drawText(QRectF(MARGIN, y, 24, HEADER_H), Qt.AlignVCenter | Qt.AlignLeft, arrow)
        p.setPen(QColor(C.TEXT))
        text = f"{sec['title']} ({len(sec['cards'])})"
        p.drawText(QRectF(MARGIN + 24, y, self.viewport().width() - 2 * MARGIN, HEADER_H),
                   Qt.AlignVCenter | Qt.AlignLeft, text)
        p.setPen(QPen(QColor(C.BORDER), 1))
        p.drawLine(MARGIN, int(y + HEADER_H - 6), self.viewport().width() - MARGIN, int(y + HEADER_H - 6))

    def _paint_tile(self, p: QPainter, card, r: QRectF, radius: float, small: QFont, bold: QFont):
        path = QPainterPath()
        path.addRoundedRect(r, radius, radius)
        pm = self._thumb(card)
        p.save()
        p.setClipPath(path)
        if pm is not None:
            p.drawPixmap(r.toRect(), pm)
        else:
            p.fillRect(r, QColor(C.BORDER))
            if card.path is None:
                p.setPen(QColor(C.MUTED))
                p.setFont(bold)
                p.drawText(r.adjusted(8, 8, -8, -8), Qt.AlignCenter | Qt.TextWordWrap, card.name)
        p.restore()
        if card is self.sel:
            p.setPen(QPen(QColor(C.ACCENT), 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), radius, radius)
        n = self.counts.get(card.key, 0)
        if n:
            d = max(22.0, self.tile_w * 0.16)
            b = QRectF(r.right() - d * 0.75, r.top() - d * 0.25, d, d)
            p.setPen(QPen(QColor(C.PANEL), 2))
            p.setBrush(QColor(C.ACCENT))
            p.drawEllipse(b)
            f = QFont(small)
            f.setBold(True)
            f.setPixelSize(int(d * 0.5))
            p.setFont(f)
            p.setPen(QColor(C.ON_ACCENT))
            p.drawText(b, Qt.AlignCenter, str(n))
        if self.show_names:
            w = int(r.width())
            p.setFont(bold)
            p.setPen(QColor(C.TEXT))
            fm = QFontMetrics(bold)
            p.drawText(QRectF(r.x(), r.bottom() + 5, w, 16), Qt.AlignLeft | Qt.AlignVCenter,
                       fm.elidedText(card.name, Qt.ElideRight, w))
            p.setFont(small)
            p.setPen(QColor(C.MUTED))
            p.drawText(QRectF(r.x(), r.bottom() + 21, w, 16), Qt.AlignLeft | Qt.AlignVCenter, card.label)

    # ------------------------------------------------------------ mouse
    def _hit(self, pos: QPoint):
        """('header', title) / ('card', LibCard) / None for a viewport position."""
        y = pos.y() + self.verticalScrollBar().value()
        for sec in self._secs:
            if not (sec["y"] <= y < sec["y"] + sec["h"] + (0 if sec["h"] else 1)):
                continue
            if sec["hh"] and y < sec["y"] + sec["hh"]:
                return ("header", sec["title"])
            if sec["title"] in self.collapsed:
                return None
            for i in range(len(sec["cards"])):
                r = self._tile_rect(sec, i)
                if r.top() > y:
                    break
                if r.adjusted(0, 0, 0, self.label_h).contains(pos.x(), y):
                    return ("card", sec["cards"][i])
        return None

    def mousePressEvent(self, e):
        hit = self._hit(e.position().toPoint())
        if e.button() == Qt.LeftButton and hit:
            if hit[0] == "header":
                self.collapsed ^= {hit[1]}
                self._relayout()
            else:
                self.sel = hit[1]
                self.selected.emit(hit[1])
                self.viewport().update()
        elif e.button() == Qt.RightButton and hit and hit[0] == "card":
            self.sel = hit[1]
            self.viewport().update()
            self.context.emit(hit[1], e.globalPosition().toPoint())
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        hit = self._hit(e.position().toPoint())
        if e.button() == Qt.LeftButton and hit and hit[0] == "card":
            self.activated.emit(hit[1])
