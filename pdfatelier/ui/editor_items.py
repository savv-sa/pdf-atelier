"""Éléments graphiques posés sur la page dans l'éditeur (déplaçables, redimensionnables).

L'unité de la scène est le point PDF (1/72 de pouce) : l'aperçu correspond
exactement au document enregistré.
"""

from __future__ import annotations

import copy
import math
from typing import List, Optional

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QGraphicsItem, QGraphicsObject

from ..core.overlay import Element, _wrap, font_name, text_block_size

QT_FAMILIES = {
    "Helvetica": ["Helvetica", "Arial", "DejaVu Sans"],
    "Times": ["Times", "Times New Roman", "DejaVu Serif"],
    "Courier": ["Courier", "Courier New", "DejaVu Sans Mono"],
    "DejaVu Sans": ["DejaVu Sans"],
    "DejaVu Serif": ["DejaVu Serif"],
    "DejaVu Mono": ["DejaVu Sans Mono"],
}

BOX_KINDS = {"textbox", "image", "highlight", "rect", "ellipse", "whiteout"}
RESIZABLE = BOX_KINDS | {"checkbox", "text", "date"}
KIND_LABELS = {
    "text": "Texte", "date": "Date", "checkbox": "Case à cocher", "textbox": "Zone de texte",
    "image": "Image / signature", "highlight": "Surlignage", "rect": "Rectangle", "ellipse": "Ellipse",
    "line": "Ligne", "arrow": "Flèche", "ink": "Dessin", "note": "Commentaire", "whiteout": "Masquage blanc",
}


def qfont(el: Element, px: float = 100.0) -> QFont:
    f = QFont()
    f.setFamilies(QT_FAMILIES.get(el.font, ["Helvetica"]))
    f.setPixelSize(int(px))
    f.setBold(el.bold)
    f.setItalic(el.italic)
    return f


class ElementItem(QGraphicsObject):
    """Représente un `Element` ; sa position (pos) est le coin haut-gauche / point de départ."""

    changed = Signal()
    editRequested = Signal(object)
    HANDLE = 9.0

    def __init__(self, el: Element):
        super().__init__()
        self.el = copy.deepcopy(el)
        self._resizing = False
        self._pixmap: Optional[QPixmap] = None
        # coordonnées locales des tracés
        self.dx = el.x2 - el.x
        self.dy = el.y2 - el.y
        self.local_points = [(px - el.x, py - el.y) for px, py in el.points]
        self.setPos(el.x, el.y)
        self.setFlags(QGraphicsItem.ItemIsMovable | QGraphicsItem.ItemIsSelectable |
                      QGraphicsItem.ItemSendsGeometryChanges | QGraphicsItem.ItemIsFocusable)
        self.setAcceptHoverEvents(True)
        self.setCursor(Qt.SizeAllCursor)
        self.setZValue(10)
        if el.kind == "image" and el.image_bytes:
            px = QPixmap()
            px.loadFromData(el.image_bytes)
            self._pixmap = px

    # ------------------------------------------------------------ géométrie
    def content_rect(self) -> QRectF:
        el = self.el
        if el.kind in ("text", "date"):
            w, h = text_block_size(el)
            return QRectF(0, 0, max(w, 4), h)
        if el.kind == "checkbox":
            return QRectF(0, 0, el.size, el.size)
        if el.kind == "note":
            return QRectF(0, 0, 20, 20)
        if el.kind in ("line", "arrow"):
            return QRectF(QPointF(0, 0), QPointF(self.dx, self.dy)).normalized()
        if el.kind == "ink":
            xs = [p[0] for p in self.local_points] or [0]
            ys = [p[1] for p in self.local_points] or [0]
            return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
        return QRectF(0, 0, el.w, el.h)

    def boundingRect(self) -> QRectF:
        m = max(self.el.stroke_width, 2) + self.HANDLE
        return self.content_rect().adjusted(-m, -m, m, m)

    def shape(self) -> QPainterPath:
        p = QPainterPath()
        r = self.content_rect()
        if r.width() < 8 or r.height() < 8:
            r = r.adjusted(-6, -6, 6, 6)
        p.addRect(r)
        if self.isSelected() and self.el.kind in RESIZABLE:
            p.addRect(self._handle_rect())
        return p

    def _handle_rect(self) -> QRectF:
        r = self.content_rect()
        h = self.HANDLE
        return QRectF(r.right() - h / 2, r.bottom() - h / 2, h, h)

    # ------------------------------------------------------------ dessin
    def paint(self, p: QPainter, option, widget=None):
        el = self.el
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        col = QColor(el.color or "#000000")
        r = self.content_rect()
        pen = QPen(col, el.stroke_width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        if el.opacity < 1:
            p.setOpacity(el.opacity)
        if el.kind in ("text", "date"):
            self._draw_lines(p, (el.text or "").split("\n"), 0, 0, col)
        elif el.kind == "textbox":
            if el.fill:
                p.fillRect(r, QColor(el.fill))
            if el.stroke_width > 0:
                p.setPen(pen)
                p.drawRect(r)
            fname = font_name(el.font, el.bold, el.italic, el.text)
            lines = _wrap(el.text or "", fname, el.size, max(10, el.w - 8))
            p.save()
            p.setClipRect(r)
            self._draw_lines(p, lines, 4, 4, col)
            p.restore()
        elif el.kind == "checkbox":
            s = el.size
            p.setPen(QPen(col, max(0.8, s / 14)))
            p.drawRect(QRectF(0, 0, s, s))
            if el.checked:
                p.setPen(QPen(col, max(1.2, s / 8), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                if el.check_style == "croix":
                    p.drawLine(QPointF(s * .22, s * .22), QPointF(s * .78, s * .78))
                    p.drawLine(QPointF(s * .22, s * .78), QPointF(s * .78, s * .22))
                else:
                    p.drawPolyline(QPolygonF([QPointF(s * .2, s * .48), QPointF(s * .42, s * .75),
                                              QPointF(s * .82, s * .2)]))
        elif el.kind == "image":
            if self._pixmap:
                p.drawPixmap(r, self._pixmap, QRectF(self._pixmap.rect()))
        elif el.kind == "highlight":
            c = QColor(el.color or "#FFE600")
            c.setAlphaF(0.35)
            p.fillRect(r, c)
        elif el.kind == "whiteout":
            p.fillRect(r, QColor(el.fill or "#FFFFFF"))
            if self.isSelected():
                p.setPen(QPen(QColor("#9AA1B2"), 0.5, Qt.DotLine))
                p.drawRect(r)
        elif el.kind in ("rect", "ellipse"):
            p.setPen(pen)
            p.setBrush(QBrush(QColor(el.fill)) if el.fill else Qt.NoBrush)
            (p.drawRect if el.kind == "rect" else p.drawEllipse)(r)
        elif el.kind in ("line", "arrow"):
            p.setPen(pen)
            a, b = QPointF(0, 0), QPointF(self.dx, self.dy)
            p.drawLine(a, b)
            if el.kind == "arrow":
                ang = math.atan2(self.dy, self.dx)
                L = max(8.0, el.stroke_width * 4)
                pts = [b, QPointF(b.x() - L * math.cos(ang - math.pi / 7), b.y() - L * math.sin(ang - math.pi / 7)),
                       QPointF(b.x() - L * math.cos(ang + math.pi / 7), b.y() - L * math.sin(ang + math.pi / 7))]
                p.setBrush(col)
                p.drawPolygon(QPolygonF(pts))
        elif el.kind == "ink":
            p.setPen(pen)
            if self.local_points:
                p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in self.local_points]))
        elif el.kind == "note":
            c = QColor(el.color or "#FFD400")
            p.setPen(QPen(c.darker(150), 1))
            p.setBrush(c)
            path = QPainterPath()
            path.addRoundedRect(QRectF(0, 0, 20, 16), 3, 3)
            path.moveTo(5, 16)
            path.lineTo(5, 21)
            path.lineTo(10, 16)
            p.drawPath(path)
            p.setPen(QPen(c.darker(200), 1))
            for y in (5, 8, 11):
                p.drawLine(QPointF(4, y), QPointF(16, y))
        if self.isSelected():
            p.setOpacity(1)
            p.setPen(QPen(QColor("#2F6FDE"), 0, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r.adjusted(-2, -2, 2, 2))
            if el.kind in RESIZABLE:
                p.setPen(QPen(QColor("white"), 0))
                p.setBrush(QColor("#2F6FDE"))
                p.drawRect(self._handle_rect())

    def _draw_lines(self, p: QPainter, lines: List[str], ox: float, oy: float, col: QColor):
        el = self.el
        s = el.size / 100.0
        p.save()
        p.setPen(col)
        p.setFont(qfont(el, 100))
        p.translate(ox, oy)
        p.scale(s, s)
        lead = el.size * 1.2
        for i, line in enumerate(lines):
            p.drawText(QPointF(0, (el.size * 0.95 + i * lead) / s), line)
        p.restore()

    # ------------------------------------------------------------ interactions
    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionHasChanged:
            self.changed.emit()
        if change == QGraphicsItem.ItemSelectedHasChanged:
            self.prepareGeometryChange()
        return super().itemChange(change, value)

    def hoverMoveEvent(self, e):
        if self.isSelected() and self.el.kind in RESIZABLE and self._handle_rect().contains(e.pos()):
            self.setCursor(Qt.SizeFDiagCursor)
        else:
            self.setCursor(Qt.SizeAllCursor)
        super().hoverMoveEvent(e)

    def mousePressEvent(self, e):
        if self.isSelected() and self.el.kind in RESIZABLE and self._handle_rect().contains(e.pos()):
            self._resizing = True
            self._start = e.pos()
            self._start_geom = (self.el.w, self.el.h, self.el.size)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._resizing:
            self.prepareGeometryChange()
            el = self.el
            w0, h0, s0 = self._start_geom
            dx = e.pos().x() - self._start.x()
            dy = e.pos().y() - self._start.y()
            if el.kind in BOX_KINDS:
                nw, nh = max(6.0, w0 + dx), max(6.0, h0 + dy)
                if el.kind == "image" and not (e.modifiers() & Qt.ShiftModifier) and w0 > 0:
                    nh = nw * h0 / w0  # garde les proportions (Maj pour déformer)
                el.w, el.h = nw, nh
            elif el.kind == "checkbox":
                el.size = max(6.0, s0 + max(dx, dy))
            else:  # texte : la poignée change la taille de la police
                w, _ = text_block_size(el)
                factor = max(0.2, (w + dx) / max(1.0, w)) if w else 1
                el.size = round(max(4.0, min(200.0, s0 * factor)), 1)
                self._start_geom = (w0, h0, s0)
            self.update()
            self.changed.emit()
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._resizing:
            self._resizing = False
            self.changed.emit()
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def mouseDoubleClickEvent(self, e):
        if self.el.kind in ("text", "date", "textbox", "note"):
            self.editRequested.emit(self)
        elif self.el.kind == "checkbox":
            self.el.checked = not self.el.checked
            self.update()
            self.changed.emit()
        super().mouseDoubleClickEvent(e)

    def refresh(self):
        self.prepareGeometryChange()
        self.update()

    # ------------------------------------------------------------ export
    def to_element(self) -> Element:
        el = copy.deepcopy(self.el)
        x, y = self.pos().x(), self.pos().y()
        el.x, el.y = x, y
        el.x2, el.y2 = x + self.dx, y + self.dy
        el.points = [(x + px, y + py) for px, py in self.local_points]
        return el
