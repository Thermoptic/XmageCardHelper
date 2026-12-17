"""CardGrid: a scrollable wall of cards grouped in collapsible sections, in the view modes of Moxfield.

Modes: Text, Text Compact, Image Grid, Image Grid Compact, Image Stacks, Image Stacks (Split).
Only what is on screen is painted, and thumbnails are loaded from disk in the background, so thousands of cards stay
fast. The card size is set from outside (slider) and everything re-flows to fit the width."""
from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractScrollArea

from . import colors as C

ASPECT = 488 / 680           # card width / height
MARGIN, GAP, HEADER_H, SEC_GAP = 24, 18, 46, 14
CACHE_MAX = 900              # thumbnails kept in memory

VIEWS = ["Text", "Text Compact", "Image Grid", "Image Grid Compact", "Image Stacks", "Image Stacks (Split)",
         "Custom View"]
CUSTOM = "Custom View"
COL_GAP = 40                 # between the columns of the custom view; also the drop zone for a new column
DEFAULT_VIEW = "Image Grid"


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
    break_at = None                            # group index that starts a new row (Separate creatures)
    peek = Signal(object)                      # middle button pressed on a card
    unpeek = Signal()                          # middle button released
    context = Signal(object, QPoint)           # right-click on a card, global position
    selected = Signal(object)
    external_drop = Signal(dict, object)       # a card dragged in from the Imports list: (card data, drop target or None)
    custom_request = Signal(object, object)    # a card was dragged in a normal view: (card, viewport pos) -> make it a Custom View
    drop_request = Signal(object, object)      # custom view: (source (section, column, index), target dict)

    def __init__(self):
        super().__init__()
        self.setFrameShape(QAbstractScrollArea.NoFrame)
        self.viewport().setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAcceptDrops(True)
        self.viewport().setMouseTracking(True)
        self.ext_factory = None                # dict -> card to draw, for a card dragged in from a side panel
        self._ext = None
        self._hover = None                     # (section, item) of a stacked card lifted to full view while the mouse is on it
        self.verticalScrollBar().valueChanged.connect(lambda _v: self._set_hover(None))
        self.viewport().setAcceptDrops(True)
        self.verticalScrollBar().setSingleStep(48)
        self.tile_w = 170
        self.show_names = True
        self.view = DEFAULT_VIEW
        self.groups: list = []                 # [(title, [card])]
        self.collapsed: set = set()
        self.sel = None                        # selected card
        self.counts: dict = {}                 # card.key -> copies in the deck being edited
        self._secs: list = []                  # laid out sections: {title, cards, y, h, hh, items:[(card, QRectF)]}
        self._total = 0
        self._cache: OrderedDict = OrderedDict()
        self._pending: set = set()
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(3)
        self._sig = _Signals()
        self._sig.loaded.connect(self._thumb_loaded)
        self.empty_text = ""
        self.custom: list = []                 # custom view: [{"title", "side", "cols": [[card, ...], ...]}]
        self._press_plain = None               # (viewport pos, card) of a left press in a normal (not custom) view
        self._press = None                     # (viewport pos, (section, column, index)) of a left press on a card
        self._drag = None                      # {"src": (section, column, index), "card": card, "pos": QPoint}
        self._drop = None                      # where the dragged card would land
        self._scroller = QTimer(self)          # scrolls while a card is dragged to the top or bottom edge
        self._scroller.setInterval(30)
        self._scroller.timeout.connect(self._auto_scroll)

    # ------------------------------------------------------------ data / size
    def set_groups(self, groups: list, keep_scroll: bool = False, break_at=None):
        """break_at: index of the first group that must start a new row (Separate creatures)."""
        self.groups = groups
        self.break_at = break_at
        self._relayout(keep_scroll=keep_scroll)

    def set_tile_width(self, w: int):
        if w != self.tile_w:
            self.tile_w = w
            self._cache.clear()
            self._pending.clear()
            self._relayout()

    def set_show_names(self, on: bool):
        self.show_names = on
        self._relayout()

    def set_custom(self, sections: list, keep_scroll: bool = True):
        self.custom = sections
        self.break_at = None
        self.groups = [(sec["title"], sum(sec["cols"], [])) for sec in sections]
        self._relayout(keep_scroll=keep_scroll)

    def set_view(self, view: str):
        if view in VIEWS and view != self.view:
            self.view = view
            self._relayout(keep_scroll=False)

    # ------------------------------------------------------------ layout
    @property
    def tile_h(self) -> int:
        return int(self.tile_w / ASPECT)

    @property
    def _text(self) -> bool:
        return self.view.startswith("Text")

    @property
    def _custom(self) -> bool:
        return self.view == CUSTOM

    @property
    def _stacks(self) -> bool:
        return self.view.startswith("Image Stacks") or self._custom

    @property
    def _names(self) -> bool:
        """Names under the cards: only in the plain grid."""
        return self.show_names and self.view == "Image Grid"

    @property
    def label_h(self) -> int:
        return 40 if self._names else 0

    @property
    def _gap(self) -> int:
        return 8 if self.view == "Image Grid Compact" else GAP

    @property
    def _stack_off(self) -> float:
        return self.tile_h * 0.13

    @property
    def _row_h(self) -> int:
        return 20 if self.view == "Text Compact" else 28

    @property
    def _text_w(self) -> int:
        return 250 if self.view == "Text Compact" else 320

    def _cols(self) -> int:
        return max(1, (self.viewport().width() - 2 * MARGIN + self._gap) // (self.tile_w + self._gap))

    def _expand(self, cards: list) -> list:
        """Image Stacks (Split) shows every copy as its own card."""
        if self.view != "Image Stacks (Split)":
            return cards
        out = []
        for c in cards:
            out.extend([c] * max(1, self.counts.get(c.key, 1)))
        return out

    def _relayout(self, keep_scroll: bool = True):
        multi = len(self.groups) > 1 or (self.groups and self.groups[0][0] != "ALL CARDS")
        vw = self.viewport().width()
        self._secs = []
        if self._custom:
            y = self._layout_custom(vw)
        elif self._text or self._stacks:
            y = self._layout_flow(multi, vw)
        else:
            y = self._layout_grid(multi)
        self._total = y + 20
        vb = self.verticalScrollBar()
        old = vb.value()
        vb.setRange(0, max(0, self._total - self.viewport().height()))
        vb.setPageStep(self.viewport().height())
        vb.setValue(old if keep_scroll else 0)
        self.viewport().update()

    def _layout_grid(self, multi: bool) -> int:
        cols, gap, y = self._cols(), self._gap, 12
        row_h = self.tile_h + self.label_h + gap
        for title, cards in self.groups:
            hh = HEADER_H if multi else 0
            items = []
            if title not in self.collapsed:
                for i, c in enumerate(cards):
                    r, col = divmod(i, cols)
                    items.append((c, QRectF(MARGIN + col * (self.tile_w + gap), y + hh + r * row_h,
                                            self.tile_w, self.tile_h)))
            h = hh + (-(-len(items) // cols) * row_h if items else 0)
            self._secs.append({"title": title, "cards": cards, "y": y, "h": h, "hh": hh, "items": items,
                               "w": self.viewport().width() - 2 * MARGIN})
            y += h + SEC_GAP
        return y

    def _layout_custom(self, vw: int) -> int:
        """Custom view: every area (main deck, sideboard) is rows of columns; each column is a stack of cards."""
        w, th, off, hh = self.tile_w, self.tile_h, self._stack_off, HEADER_H - 8
        y = 12
        for si, area in enumerate(self.custom):
            cols = area["cols"]
            collapsed = area["title"] in self.collapsed
            items, pos, colrects, bands = [], [], [], []
            top = y + hh
            if collapsed:
                bottom = top
            elif not cols:
                bottom = top + th * 0.5
            else:
                x, row_top, row_h, first = MARGIN, top, 0.0, 0
                brk = area.get("brk")                                  # Separate creatures: this column starts row two
                for ci, col in enumerate(cols):
                    if x > MARGIN and (x + w > vw - MARGIN or ci == brk):           # wrap to the next row of columns
                        bands.append((row_top, row_top + row_h, first, ci))
                        x, row_top, row_h, first = MARGIN, row_top + row_h + SEC_GAP, 0.0, ci
                    ch = th + (len(col) - 1) * off
                    colrects.append(QRectF(x, row_top, w, ch))
                    for ii, card in enumerate(col):
                        items.append((card, QRectF(x, row_top + ii * off, w, th)))
                        pos.append((ci, ii))
                    row_h = max(row_h, ch)
                    x += w + COL_GAP
                bands.append((row_top, row_top + row_h, first, len(cols)))
                bottom = row_top + row_h
            self._secs.append({"title": area["title"], "cards": sum(cols, []), "y": y, "h": bottom - y, "hh": hh,
                               "items": items, "pos": pos, "colrects": colrects, "bands": bands, "side": area["side"],
                               "x": MARGIN, "w": vw - 2 * MARGIN, "empty": not cols and not collapsed,
                               "ncols": len(cols)})
            y = bottom + SEC_GAP + 10
        return y

    def _layout_flow(self, multi: bool, vw: int) -> int:
        """Stacks and text lists: every section is a column; columns sit side by side and wrap."""
        gap = 24 if self._text else 16
        w = self._text_w if self._text else self.tile_w
        hh = HEADER_H - 8 if multi else 0
        x, y, row_top, row_bottom = MARGIN, 12, 12, 12
        for gi, (title, cards) in enumerate(self.groups):
            cards = self._expand(cards)
            collapsed = title in self.collapsed
            if gi == self.break_at and x > MARGIN:
                x, row_top = MARGIN, row_bottom + SEC_GAP
            if self._text:
                body = 0 if collapsed else len(cards) * self._row_h
            else:
                body = 0 if collapsed or not cards else self.tile_h + (len(cards) - 1) * self._stack_off
            h = hh + body
            if x > MARGIN and x + w > vw - MARGIN:           # does not fit on this row: wrap
                x, row_top = MARGIN, row_bottom + SEC_GAP
            top = row_top
            items = []
            if not collapsed:
                for i, c in enumerate(cards):
                    if self._text:
                        items.append((c, QRectF(x, top + hh + i * self._row_h, w, self._row_h)))
                    else:
                        items.append((c, QRectF(x, top + hh + i * self._stack_off, w, self.tile_h)))
            self._secs.append({"title": title, "cards": cards, "y": top, "h": h, "hh": hh, "items": items,
                               "x": x, "w": w})
            row_bottom = max(row_bottom, top + h)
            x += w + gap
        return row_bottom

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    def scrollContentsBy(self, dx, dy):
        self.viewport().update()

    # ------------------------------------------------------------ thumbnails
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

    # ------------------------------------------------------------ painting
    def paintEvent(self, e):
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.viewport().rect(), QColor(C.PANEL))
        top = self.verticalScrollBar().value()
        bottom = top + self.viewport().height()
        p.translate(0, -top)
        if not self.groups and not self._custom:
            p.setPen(QColor(C.MUTED))
            p.drawText(QRectF(0, top, self.viewport().width(), self.viewport().height()), Qt.AlignCenter,
                       self.empty_text)
            return
        small = QFont(self.font())
        small.setPixelSize(12)
        bold = QFont(small)
        bold.setBold(True)
        radius = self.tile_w * 0.047
        for sec in self._secs:
            if sec["y"] + sec["h"] < top or sec["y"] > bottom:
                continue
            if sec["hh"]:
                self._paint_header(p, sec)
            if sec.get("empty"):
                p.setPen(QColor(C.MUTED))
                p.setFont(small)
                p.drawText(QRectF(MARGIN, sec["y"] + sec["hh"], sec["w"], self.tile_h * 0.5), Qt.AlignCenter,
                           "Drop cards here")
            for n_, (card, r) in enumerate(sec["items"]):
                if r.bottom() + self.label_h < top or r.top() > bottom:
                    continue
                if self._hover == (self._secs.index(sec), n_) and not self._drag:
                    continue                          # painted last, on top
                dim = (self._drag is not None and self._drag["src"][0] == self._secs.index(sec)
                       and self._drag["src"][1:] == sec["pos"][n_])
                if dim:
                    p.setOpacity(0.3)
                if self._text:
                    self._paint_row(p, card, r)
                else:
                    self._paint_tile(p, card, r, radius, small, bold)
                if dim:
                    p.setOpacity(1.0)
            if self._hover is not None and not self._drag and self._secs[self._hover[0]] is sec:
                card, r = sec["items"][self._hover[1]]
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 70))
                p.drawRoundedRect(r.adjusted(-2, 0, 4, 5), radius, radius)
                self._paint_tile(p, card, r, radius, small, bold)
            if self._stacks and self.sel is not None and not self._drag:
                for card, r in sec["items"]:           # the selection outline goes on top of the overlapping cards
                    if card is self.sel and not (r.bottom() < top or r.top() > bottom):
                        p.setPen(QPen(QColor(C.ACCENT), 3))
                        p.setBrush(Qt.NoBrush)
                        p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), radius, radius)
                        break
        if self._drag is not None:
            self._paint_drag(p)
        elif self._drop is not None and self._custom:
            self._paint_landing(p, self._ext)

    def _paint_landing(self, p: QPainter, card):
        """A ghost of the card where it would land, and the line that marks the gap."""
        drop = self._drop
        if not drop:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C.ACCENT))
        p.drawRoundedRect(drop["rect"], 3, 3)
        g, radius = drop["ghost"], self.tile_w * 0.047
        p.setOpacity(0.5)
        if card is not None:
            self._paint_tile(p, card, g, radius, QFont(self.font()), QFont(self.font()))
        p.setOpacity(1.0)
        p.setPen(QPen(QColor(C.ACCENT), 2, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(g, radius, radius)

    def _paint_drag(self, p: QPainter):
        """The card under the cursor and the place where it would land."""
        d = self._drag
        self._paint_landing(p, d["card"])
        pos = d["pos"]
        r = QRectF(pos.x() - self.tile_w / 2, pos.y() + self.verticalScrollBar().value() - self.tile_h * 0.15,
                   self.tile_w, self.tile_h)
        p.setOpacity(0.85)
        self._paint_tile(p, d["card"], r, self.tile_w * 0.047, QFont(self.font()), QFont(self.font()))
        p.setOpacity(1.0)

    def _paint_header(self, p: QPainter, sec: dict):
        y, x, w = sec["y"], sec.get("x", MARGIN), sec.get("w", self.viewport().width() - 2 * MARGIN)
        f = QFont(self.font())
        f.setPixelSize(13 if (self._text or self._stacks) else 15)
        f.setBold(True)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 0.6)
        p.setFont(f)
        arrow = "▸" if sec["title"] in self.collapsed else "▾"
        p.setPen(QColor(C.MUTED))
        p.drawText(QRectF(x, y, 20, sec["hh"]), Qt.AlignVCenter | Qt.AlignLeft, arrow)
        p.setPen(QColor(C.TEXT))
        n = len(sec["cards"])
        if self._text and self.counts:
            n = sum(self.counts.get(c.key, 1) for c in sec["cards"])
        p.drawText(QRectF(x + 20, y, w - 20, sec["hh"]), Qt.AlignVCenter | Qt.AlignLeft, f"{sec['title']} ({n})")
        p.setPen(QPen(QColor(C.BORDER), 1))
        ly = int(y + sec["hh"] - 6)
        p.drawLine(int(x), ly, int(x + w), ly)

    def _paint_row(self, p: QPainter, card, r: QRectF):
        if card is self.sel:
            p.fillRect(r, QColor(C.SEL))
        f = QFont(self.font())
        f.setPixelSize(12 if self.view == "Text Compact" else 14)
        p.setFont(f)
        n = self.counts.get(card.key, 0)
        p.setPen(QColor(C.MUTED))
        p.drawText(QRectF(r.x() + 4, r.y(), 26, r.height()), Qt.AlignVCenter | Qt.AlignRight, str(n) if n else "")
        cost = getattr(card, "cost", "")
        cw = QFontMetrics(f).horizontalAdvance(cost) + 6 if cost else 0
        p.setPen(QColor(C.MUTED))
        if cost:
            p.drawText(QRectF(r.right() - cw - 4, r.y(), cw, r.height()), Qt.AlignVCenter | Qt.AlignRight, cost)
        p.setPen(QColor(C.TEXT) if card.path is not None else QColor(C.MUTED))
        name = QFontMetrics(f).elidedText(card.name, Qt.ElideRight, int(r.width() - 44 - cw))
        p.drawText(QRectF(r.x() + 38, r.y(), r.width() - 38 - cw, r.height()), Qt.AlignVCenter | Qt.AlignLeft, name)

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
                p.drawText(r.adjusted(8, 8, -8, -8), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, card.name)
        p.restore()
        if self._stacks:                                      # a thin edge so overlapping cards stay readable
            p.setPen(QPen(QColor(0, 0, 0, 90), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, radius, radius)
        elif card is self.sel:
            p.setPen(QPen(QColor(C.ACCENT), 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), radius, radius)
        if self._names:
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
    def _set_hover(self, h):
        if h != self._hover:
            self._hover = h
            self.viewport().update()

    def _raised_at(self, x, y):
        """The lifted card, when the point is on it (it covers the cards in front of it)."""
        if self._hover is None:
            return None
        si, n_ = self._hover
        if si < len(self._secs) and n_ < len(self._secs[si]["items"]) and self._secs[si]["items"][n_][1].contains(x, y):
            return self._hover
        return None

    def _top_item_at(self, x, y):
        for si, sec in enumerate(self._secs):
            for n_ in range(len(sec["items"]) - 1, -1, -1):
                if sec["items"][n_][1].contains(x, y):
                    return (si, n_)
        return None

    def leaveEvent(self, e):
        self._set_hover(None)
        super().leaveEvent(e)

    def _hit(self, pos: QPoint):
        """('header', title) / ('card', card) / None for a viewport position."""
        x, y = pos.x(), pos.y() + self.verticalScrollBar().value()
        up = self._raised_at(x, y)
        if up is not None:
            return ("card", self._secs[up[0]]["items"][up[1]][0])
        for sec in self._secs:
            flow = self._text or self._stacks
            sx, sw = sec.get("x", MARGIN), sec.get("w", self.viewport().width())
            if not (sec["y"] <= y < sec["y"] + max(sec["h"], 1)):
                continue
            if flow and not (sx <= x < sx + sw):
                continue
            if sec["hh"] and y < sec["y"] + sec["hh"]:
                return ("header", sec["title"])
            for card, r in reversed(sec["items"]):            # topmost first (stacks overlap)
                if r.adjusted(0, 0, 0, self.label_h).contains(x, y):
                    return ("card", card)
        return None

    # ---- custom view: dragging cards between and into columns
    def _locate(self, pos: QPoint):
        """(section index, column, index) of the card under a viewport position, or None."""
        x, y = pos.x(), pos.y() + self.verticalScrollBar().value()
        hit = self._raised_at(x, y) or self._top_item_at(x, y)
        return (hit[0],) + self._secs[hit[0]]["pos"][hit[1]] if hit else None

    def _drop_target(self, pos: QPoint):
        """Where a card dropped at this viewport position would go: into a column, or into a new column."""
        x, y = pos.x(), pos.y() + self.verticalScrollBar().value()
        if not self._secs:
            return None
        si = len(self._secs) - 1
        for i, sec in enumerate(self._secs):
            if y < sec["y"] + sec["h"] + (SEC_GAP + 10) / 2:
                si = i
                break
        sec, w, off, th = self._secs[si], self.tile_w, self._stack_off, self.tile_h
        if sec["title"] in self.collapsed:
            return None
        if not sec["colrects"]:                                   # an empty area: the first column
            r = QRectF(MARGIN, sec["y"] + sec["hh"], 6, th * 0.5)
            return {"sec": si, "col": 0, "idx": 0, "new": True, "rect": r, "ghost": QRectF(MARGIN, r.top(), w, th)}
        band = sec["bands"][-1]                                    # which row of columns the cursor is in
        for b in sec["bands"]:
            if y < b[1] + SEC_GAP / 2:
                band = b
                break
        top, bottom, first, end = band
        inner = 10                                                  # the edges of a column count as the gap beside it
        for ci in range(first, end):
            cr = sec["colrects"][ci]
            if cr.left() + inner <= x <= cr.right() - inner:
                n = len(self._cols_of(sec, ci))
                idx = int(max(0, min(n, round((y - cr.top()) / off - 0.35)))) if n > 1 else (1 if y > cr.top() + th / 2 else 0)
                iy = cr.top() + (idx * off if idx < n else (n - 1) * off + th)
                return {"sec": si, "col": ci, "idx": idx, "new": False,
                        "rect": QRectF(cr.left(), iy - 3, cr.width(), 6),
                        "ghost": QRectF(cr.left(), cr.top() + idx * off, w, th)}
        for ci in range(first, end):                                # otherwise: a new column before the nearest one
            cr = sec["colrects"][ci]
            if x < cr.center().x():
                lx = cr.left() - COL_GAP / 2
                return {"sec": si, "col": ci, "idx": 0, "new": True,
                        "rect": QRectF(lx - 3, top, 6, bottom - top), "ghost": QRectF(lx - w / 2, top, w, th)}
        cr = sec["colrects"][end - 1]
        lx = cr.right() + COL_GAP / 2
        return {"sec": si, "col": end, "idx": 0, "new": True,
                "rect": QRectF(lx - 3, top, 6, bottom - top), "ghost": QRectF(lx - w / 2, top, w, th)}

    @staticmethod
    def _cols_of(sec: dict, ci: int) -> list:
        return [c for c, (cc, _) in zip((c for c, _ in sec["items"]), sec["pos"]) if cc == ci]

    def _auto_scroll(self):
        if not self._drag:
            self._scroller.stop()
            return
        y, h = self._drag["pos"].y(), self.viewport().height()
        vb = self.verticalScrollBar()
        if y < 50:
            vb.setValue(vb.value() - 24)
        elif y > h - 50:
            vb.setValue(vb.value() + 24)
        self._drop = self._drop_target(self._drag["pos"])
        self.viewport().update()

    def begin_drag(self, key: str, pos: QPoint):
        """Start dragging the card with this key right away (used when a normal view just became a Custom View)."""
        for si, sec in enumerate(self.custom):
            for ci, col in enumerate(sec["cols"]):
                for ii, card in enumerate(col):
                    if card.key == key:
                        self._press = None
                        self._drag = {"src": (si, ci, ii), "card": card, "pos": pos}
                        self._drop = self._drop_target(pos)
                        self.viewport().setCursor(Qt.ClosedHandCursor)
                        self._scroller.start()
                        self.viewport().update()
                        return

    def _end_drag(self):
        self._drag = self._drop = self._press = self._press_plain = None
        self._scroller.stop()
        self.viewport().unsetCursor()
        self.viewport().update()

    def mouseMoveEvent(self, e):
        if self._stacks and not (e.buttons() & Qt.LeftButton) and self._drag is None:
            x, y = e.position().x(), e.position().y() + self.verticalScrollBar().value()
            self._set_hover(self._raised_at(x, y) or self._top_item_at(x, y))
        if not self._custom and not self._text and self._press_plain is not None and (e.buttons() & Qt.LeftButton):
            pos = e.position().toPoint()
            if (pos - self._press_plain[0]).manhattanLength() > 10:
                card = self._press_plain[1]
                self._press_plain = None
                self.custom_request.emit(card, pos)          # the editor turns this view into a Custom View ...
                if self._drag is not None:
                    return
        if self._custom and (e.buttons() & Qt.LeftButton):
            pos = e.position().toPoint()
            if self._drag is None and self._press is not None:
                if (pos - self._press[0]).manhattanLength() > 10:
                    si, ci, ii = self._press[1]
                    self._drag = {"src": (si, ci, ii), "card": self.custom[si]["cols"][ci][ii], "pos": pos}
                    self.viewport().setCursor(Qt.ClosedHandCursor)
                    self._scroller.start()
            if self._drag is not None:
                self._drag["pos"] = pos
                self._drop = self._drop_target(pos)
                self.viewport().update()
                return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MiddleButton:
            self.unpeek.emit()
        if self._drag is not None:
            src, drop = self._drag["src"], self._drop
            self._end_drag()
            if drop is not None:
                self.drop_request.emit(src, drop)
            return
        self._press = self._press_plain = None
        super().mouseReleaseEvent(e)

    # ---- cards dragged in from the Imports list
    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat("application/x-xmage-helper-card"):
            e.acceptProposedAction()
            import json
            try:
                c = json.loads(bytes(e.mimeData().data("application/x-xmage-helper-card")).decode("utf-8"))
                self._ext = self.ext_factory(c) if self.ext_factory else None
            except (ValueError, KeyError):
                self._ext = None

    def dragMoveEvent(self, e):
        if e.mimeData().hasFormat("application/x-xmage-helper-card"):
            e.acceptProposedAction()
            if self._custom:
                self._drop = self._drop_target(e.position().toPoint())
                self.viewport().update()

    def dragLeaveEvent(self, e):
        self._drop = self._ext = None
        self.viewport().update()

    def dropEvent(self, e):
        import json
        if not e.mimeData().hasFormat("application/x-xmage-helper-card"):
            return
        card = json.loads(bytes(e.mimeData().data("application/x-xmage-helper-card")).decode("utf-8"))
        drop = self._drop_target(e.position().toPoint()) if self._custom else None
        self._drop = self._ext = None
        self.viewport().update()
        e.acceptProposedAction()
        self.external_drop.emit(card, drop)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self._drag is not None:
            self._end_drag()
            return
        super().keyPressEvent(e)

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
                self._press_plain = None if self._custom or self._text else (e.position().toPoint(), hit[1])
                if self._custom:
                    loc = self._locate(e.position().toPoint())
                    self._press = (e.position().toPoint(), loc[:3]) if loc else None
        elif e.button() == Qt.MiddleButton and hit and hit[0] == "card":
            self.peek.emit(hit[1])
        elif e.button() == Qt.RightButton and hit and hit[0] == "card":
            self.sel = hit[1]
            self.selected.emit(hit[1])
            self.viewport().update()
            self.context.emit(hit[1], e.globalPosition().toPoint())
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        hit = self._hit(e.position().toPoint())
        if e.button() == Qt.LeftButton and hit and hit[0] == "card":
            self.activated.emit(hit[1])
