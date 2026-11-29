"""Éditeur visuel : remplir et modifier, signer, annoter.

Un seul éditeur, trois présentations (barres d'outils adaptées à chaque usage).
"""

from __future__ import annotations

import copy
import datetime as dt
import tempfile
from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFormLayout,
                               QFrame, QGraphicsPathItem, QGraphicsPixmapItem, QGraphicsRectItem, QGraphicsScene,
                               QGraphicsView, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSpinBox, QSplitter, QStackedWidget, QTabWidget, QToolButton,
                               QVBoxLayout, QWidget)

from .. import icons, theme
from ..editor_items import BOX_KINDS, KIND_LABELS, ElementItem
from ..pdfview import PdfPicker, pil_to_qimage
from ..signature import SignatureDialog
from ..widgets import PageGrid, button, label, tool_button
from .base import ToolPage
from ...core import fileio, forms, render
from ...core.overlay import FONT_FAMILIES, Element, apply_elements

MM = 72 / 25.4
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
        "octobre", "novembre", "décembre"]
DATE_FORMATS = ["29/11/2026", "29 novembre 2026", "Le 29 novembre 2026", "2026-11-29", "29.11.2026"]


def format_date(d: dt.date, fmt_index: int) -> str:
    if fmt_index == 1:
        return f"{d.day} {MOIS[d.month - 1]} {d.year}"
    if fmt_index == 2:
        return f"Le {d.day} {MOIS[d.month - 1]} {d.year}"
    if fmt_index == 3:
        return d.isoformat()
    if fmt_index == 4:
        return d.strftime("%d.%m.%Y")
    return d.strftime("%d/%m/%Y")


# Outils de création : (identifiant, icône, libellé, type d'interaction)
TOOLS = {
    "select": ("cursor", "Sélectionner / déplacer", None),
    "text": ("text", "Texte libre", "click"),
    "textbox": ("textbox", "Zone de texte (cadre)", "drag"),
    "date": ("calendar", "Date", "click"),
    "checkbox": ("checkbox", "Case cochée", "click"),
    "signature": ("signature", "Signature", "click"),
    "image": ("image", "Image", "click"),
    "highlight": ("highlight", "Surligner", "drag"),
    "note": ("note", "Commentaire (note)", "click"),
    "ink": ("pencil", "Dessin à main levée", "drag"),
    "arrow": ("arrow", "Flèche", "drag"),
    "line": ("line", "Ligne", "drag"),
    "rect": ("square", "Rectangle", "drag"),
    "ellipse": ("circle", "Ellipse", "drag"),
    "whiteout": ("eraser", "Masquer (rectangle blanc)", "drag"),
}


class EditorView(QGraphicsView):
    created = Signal(object)          # Element
    clickedEmpty = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        self.setDragMode(QGraphicsView.NoDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setAcceptDrops(False)
        self.tool = "select"
        self.page_index = 0
        self.page_rect = QRectF()
        self.page_item: Optional[QGraphicsPixmapItem] = None
        self._start: Optional[QPointF] = None
        self._preview = None
        self._ink: List[QPointF] = []
        self.zoom = 1.0
        self.template: Element = Element("text", 0)

    def set_page(self, pixmap: QPixmap, w_pt: float, h_pt: float, scale: float):
        sc = self.scene()
        for it in list(sc.items()):
            if not isinstance(it, ElementItem):
                sc.removeItem(it)
        self.page_item = QGraphicsPixmapItem(pixmap)
        self.page_item.setTransformationMode(Qt.SmoothTransformation)
        self.page_item.setScale(1 / scale)
        self.page_item.setZValue(0)
        sc.addItem(self.page_item)
        shadow = QGraphicsRectItem(2, 2, w_pt, h_pt)
        shadow.setBrush(QColor(0, 0, 0, 35))
        shadow.setPen(Qt.NoPen)
        shadow.setZValue(-1)
        sc.addItem(shadow)
        self.page_rect = QRectF(0, 0, w_pt, h_pt)
        sc.setSceneRect(self.page_rect.adjusted(-30, -30, 30, 30))

    def set_zoom(self, z: float):
        self.zoom = max(0.2, min(5.0, z))
        self.resetTransform()
        self.scale(self.zoom, self.zoom)

    def fit_width(self):
        if self.page_rect.width() > 0:
            self.set_zoom((self.viewport().width() - 40) / (self.page_rect.width() + 60))

    def wheelEvent(self, e):
        if e.modifiers() & (Qt.ControlModifier | Qt.MetaModifier):
            self.set_zoom(self.zoom * (1.1 if e.angleDelta().y() > 0 else 1 / 1.1))
            e.accept()
            return
        super().wheelEvent(e)

    def _clamp(self, p: QPointF) -> QPointF:
        r = self.page_rect
        return QPointF(min(max(p.x(), r.left()), r.right()), min(max(p.y(), r.top()), r.bottom()))

    def mousePressEvent(self, e):
        if self.tool == "select" or e.button() != Qt.LeftButton:
            super().mousePressEvent(e)
            if not self.itemAt(e.position().toPoint()) or isinstance(self.itemAt(e.position().toPoint()), QGraphicsPixmapItem):
                self.clickedEmpty.emit()
            return
        p = self._clamp(self.mapToScene(e.position().toPoint()))
        kind = TOOLS[self.tool][2]
        if kind == "click":
            el = copy.deepcopy(self.template)
            el.kind, el.page, el.x, el.y = self.tool, self.page_index, p.x(), p.y()
            self.created.emit(el)
            return
        self._start = p
        if self.tool == "ink":
            self._ink = [p]
            self._preview = QGraphicsPathItem()
        elif self.tool in ("line", "arrow"):
            self._preview = QGraphicsPathItem()
        else:
            self._preview = QGraphicsRectItem()
        pen = QPen(QColor(self.template.color if self.tool != "whiteout" else "#888888"),
                   max(1.0, self.template.stroke_width), Qt.DashLine if self.tool not in ("ink",) else Qt.SolidLine)
        self._preview.setPen(pen)
        self._preview.setZValue(50)
        self.scene().addItem(self._preview)

    def mouseMoveEvent(self, e):
        if self._start is None:
            super().mouseMoveEvent(e)
            return
        p = self._clamp(self.mapToScene(e.position().toPoint()))
        if self.tool == "ink":
            self._ink.append(p)
            path = QPainterPath(self._ink[0])
            for q in self._ink[1:]:
                path.lineTo(q)
            self._preview.setPath(path)
        elif self.tool in ("line", "arrow"):
            path = QPainterPath(self._start)
            path.lineTo(p)
            self._preview.setPath(path)
        else:
            self._preview.setRect(QRectF(self._start, p).normalized())

    def mouseReleaseEvent(self, e):
        if self._start is None:
            super().mouseReleaseEvent(e)
            return
        p = self._clamp(self.mapToScene(e.position().toPoint()))
        start = self._start
        self._start = None
        if self._preview is not None:
            self.scene().removeItem(self._preview)
            self._preview = None
        el = copy.deepcopy(self.template)
        el.kind, el.page = self.tool, self.page_index
        if self.tool == "ink":
            pts = [(q.x(), q.y()) for q in self._ink]
            if len(pts) < 2:
                return
            xs, ys = [q[0] for q in pts], [q[1] for q in pts]
            el.x, el.y = min(xs), min(ys)
            el.points = pts
        elif self.tool in ("line", "arrow"):
            if (p - start).manhattanLength() < 4:
                return
            el.x, el.y, el.x2, el.y2 = start.x(), start.y(), p.x(), p.y()
        else:
            r = QRectF(start, p).normalized()
            if r.width() < 4 or r.height() < 4:
                if self.tool == "textbox":
                    r = QRectF(start, QSize(200, 60))
                elif self.tool == "highlight":
                    return
                else:
                    r = QRectF(start, QSize(80, 50))
            el.x, el.y, el.w, el.h = r.x(), r.y(), r.width(), r.height()
        self.created.emit(el)


class ColorButton(QPushButton):
    colorChanged = Signal(str)

    def __init__(self, color: str = "#000000", allow_none: bool = False):
        super().__init__()
        self.allow_none = allow_none
        self.setFixedWidth(70)
        self.set_color(color)
        self.clicked.connect(self.pick)

    def set_color(self, c: Optional[str]):
        self.color = c
        if c:
            self.setText("")
            self.setStyleSheet(f"background: {c}; border: 1px solid {theme.BORDER}; border-radius: 6px; min-height: 22px;")
        else:
            self.setText("Aucun")
            self.setStyleSheet("")

    def pick(self):
        c = QColorDialog.getColor(QColor(self.color or "#FFFFFF"), self, "Choisir une couleur")
        if c.isValid():
            self.set_color(c.name())
            self.colorChanged.emit(c.name())


class EditorTool(ToolPage):
    TOOL_ID = "modifier"
    TITLE = "Remplir et modifier un PDF"
    DESCRIPTION = "Ajoutez du texte, des dates, des cases cochées, et remplissez les formulaires."
    ICON = "edit"
    CATEGORY = "modifier"
    KEYWORDS = "écrire texte formulaire remplir champ date case cocher modifier"
    TOOLBAR = ["select", "text", "textbox", "date", "checkbox", "signature", "image", "whiteout", "note"]
    SUFFIX = "modifié"
    DEFAULT_TOOL = "text"

    def build(self, body):
        self.items: Dict[int, List[ElementItem]] = {}
        self.undo_stack: List[tuple] = []
        self.current_page = 0
        self.form_fields: List[forms.FormField] = []
        self.form_widgets: Dict[str, QWidget] = {}
        self.pending_image: Optional[bytes] = None
        self._loading_props = False

        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self.picker = PdfPicker(self, show_grid=False)
        self.picker.loaded.connect(self._on_loaded)
        self.stack.addWidget(self.picker)

        work = QWidget()
        wl = QVBoxLayout(work)
        wl.setContentsMargins(0, 0, 0, 0)
        # en-tête fichier (réutilise celui du sélecteur)
        top = QHBoxLayout()
        self.file_label = label("", "SectionTitle")
        top.addWidget(self.file_label)
        top.addStretch()
        change = button("Changer de fichier", "folder")
        change.clicked.connect(self._change_file)
        top.addWidget(change)
        wl.addLayout(top)

        # barre d'outils
        bar = QFrame()
        bar.setObjectName("Card")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(8, 4, 8, 4)
        self.tool_group = QButtonGroup(self)
        self.tool_group.setExclusive(True)
        for tid in self.TOOLBAR:
            ic, tip, _ = TOOLS[tid]
            b = tool_button(ic, tip, checkable=True, text=tip.split(" (")[0].split(" /")[0])
            b.setProperty("tool", tid)
            b.setMinimumWidth(76)
            self.tool_group.addButton(b)
            bl.addWidget(b)
        self.tool_group.buttonClicked.connect(lambda b: self.set_tool(b.property("tool")))
        bl.addStretch()
        self.undo_btn = tool_button("undo", "Annuler la dernière action (⌘Z)")
        self.undo_btn.clicked.connect(self.undo)
        bl.addWidget(self.undo_btn)
        wl.addWidget(bar)
        self.hint = label("", "Muted")
        wl.addWidget(self.hint)

        split = QSplitter(Qt.Horizontal)
        # miniatures
        self.thumbs = PageGrid(thumb_size=90)
        self.thumbs.setFixedWidth(150)
        self.thumbs.setGridSize(QSize(120, 140))
        self.thumbs.setSelectionMode(PageGrid.SingleSelection)
        self.thumbs.currentRowChanged.connect(lambda r: r >= 0 and r != self.current_page and self.show_page(r))
        split.addWidget(self.thumbs)
        # vue centrale
        center = QWidget()
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        nav = QHBoxLayout()
        self.prev_b = tool_button("left", "Page précédente")
        self.next_b = tool_button("right", "Page suivante")
        self.page_lbl = label("", None)
        self.prev_b.clicked.connect(lambda: self.show_page(self.current_page - 1))
        self.next_b.clicked.connect(lambda: self.show_page(self.current_page + 1))
        zo = tool_button("zoom-out", "Zoom arrière")
        zi = tool_button("zoom-in", "Zoom avant")
        fit = tool_button("fit", "Ajuster à la largeur")
        self.zoom_lbl = label("100 %", "Muted")
        zo.clicked.connect(lambda: self._zoom(1 / 1.2))
        zi.clicked.connect(lambda: self._zoom(1.2))
        fit.clicked.connect(lambda: (self.view.fit_width(), self._update_zoom_label()))
        for w in (self.prev_b, self.page_lbl, self.next_b):
            nav.addWidget(w)
        nav.addStretch()
        for w in (zo, self.zoom_lbl, zi, fit):
            nav.addWidget(w)
        cl.addLayout(nav)
        self.view = EditorView()
        self.view.created.connect(self._on_created)
        self.view.scene().selectionChanged.connect(self._on_selection)
        self.view.setMinimumHeight(480)
        cl.addWidget(self.view, 1)
        split.addWidget(center)
        # panneau de droite
        self.side = QTabWidget()
        self.side.setMinimumWidth(270)
        self.side.setMaximumWidth(340)
        self.side.addTab(self._build_props(), "Propriétés")
        self.forms_tab = self._build_forms_tab()
        split.addWidget(self.side)
        split.setStretchFactor(1, 1)
        wl.addWidget(split, 1)
        self.stack.addWidget(work)

        QShortcut(QKeySequence.Undo, self, activated=self.undo)
        QShortcut(QKeySequence.Delete, self, activated=self.delete_selected)
        QShortcut(QKeySequence(Qt.Key_Backspace), self, activated=self.delete_selected)
        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=lambda: self.set_tool("select"))
        self.go = self.add_primary("Enregistrer une copie", "save", self.do_save)
        self.refresh_state()

    # ------------------------------------------------------------------ panneau propriétés
    def _build_props(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        f.setLabelAlignment(Qt.AlignRight)
        self.sel_title = label("Style des nouveaux éléments", "SectionTitle", wrap=True)
        f.addRow(self.sel_title)
        self.p_font = QComboBox()
        self.p_font.addItems(FONT_FAMILIES)
        self.p_size = QDoubleSpinBox()
        self.p_size.setRange(4, 200)
        self.p_size.setValue(12)
        self.p_size.setSuffix(" pt")
        self.p_bold = QCheckBox("Gras")
        self.p_italic = QCheckBox("Italique")
        bi = QHBoxLayout()
        bi.addWidget(self.p_bold)
        bi.addWidget(self.p_italic)
        self.p_color = ColorButton("#000000")
        self.p_fill = ColorButton(None)
        self.p_fill_none = QPushButton("Sans fond")
        self.p_fill_none.clicked.connect(lambda: (self.p_fill.set_color(None), self._apply_props()))
        fill_row = QHBoxLayout()
        fill_row.addWidget(self.p_fill)
        fill_row.addWidget(self.p_fill_none)
        self.p_stroke = QDoubleSpinBox()
        self.p_stroke.setRange(0, 20)
        self.p_stroke.setValue(1.5)
        self.p_stroke.setSingleStep(0.5)
        self.p_stroke.setSuffix(" pt")
        self.p_check = QComboBox()
        self.p_check.addItems(["Coche ✓", "Croix ✗"])
        self.p_date = QComboBox()
        self.p_date.addItems(DATE_FORMATS)
        f.addRow("Police", self.p_font)
        f.addRow("Taille", self.p_size)
        f.addRow("", bi)
        f.addRow("Couleur", self.p_color)
        f.addRow("Fond", fill_row)
        f.addRow("Épaisseur", self.p_stroke)
        f.addRow("Case", self.p_check)
        f.addRow("Format date", self.p_date)
        for sig in (self.p_font.currentIndexChanged, self.p_size.valueChanged, self.p_bold.toggled,
                    self.p_italic.toggled, self.p_stroke.valueChanged, self.p_check.currentIndexChanged):
            sig.connect(self._apply_props)
        self.p_color.colorChanged.connect(self._apply_props)
        self.p_fill.colorChanged.connect(self._apply_props)

        self.geo_box = QWidget()
        g = QFormLayout(self.geo_box)
        g.setContentsMargins(0, 8, 0, 0)
        g.addRow(label("Position précise (en mm)", "SectionTitle"))
        self.g_x, self.g_y, self.g_w, self.g_h = (QDoubleSpinBox() for _ in range(4))
        for sp in (self.g_x, self.g_y, self.g_w, self.g_h):
            sp.setRange(-2000, 5000)
            sp.setDecimals(1)
            sp.setSingleStep(1)
            sp.valueChanged.connect(self._apply_geometry)
        g.addRow("Gauche (X)", self.g_x)
        g.addRow("Haut (Y)", self.g_y)
        g.addRow("Largeur", self.g_w)
        g.addRow("Hauteur", self.g_h)
        acts = QHBoxLayout()
        self.b_edit = button("Modifier le texte")
        self.b_edit.clicked.connect(lambda: self._selected() and self.edit_text(self._selected()))
        self.b_dup = button("Dupliquer")
        self.b_dup.clicked.connect(self.duplicate_selected)
        acts.addWidget(self.b_edit)
        acts.addWidget(self.b_dup)
        g.addRow(acts)
        self.b_del = button("Supprimer l'élément", "trash", color=theme.ERROR)
        self.b_del.setObjectName("Danger")
        self.b_del.clicked.connect(self.delete_selected)
        g.addRow(self.b_del)
        f.addRow(self.geo_box)
        self.geo_box.hide()
        self.elements_count = label("", "Muted", wrap=True)
        f.addRow(self.elements_count)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(w)
        return sc

    def _template(self) -> Element:
        return Element(
            "text", 0, font=self.p_font.currentText(), size=self.p_size.value(), bold=self.p_bold.isChecked(),
            italic=self.p_italic.isChecked(), color=self.p_color.color or "#000000", fill=self.p_fill.color,
            stroke_width=self.p_stroke.value(), check_style="croix" if self.p_check.currentIndex() == 1 else "coche")

    def _selected(self) -> Optional[ElementItem]:
        sel = [i for i in self.view.scene().selectedItems() if isinstance(i, ElementItem)]
        return sel[0] if len(sel) == 1 else None

    def _on_selection(self):
        it = self._selected()
        self._loading_props = True
        if it:
            el = it.el
            self.sel_title.setText(f"Élément sélectionné : {KIND_LABELS.get(el.kind, el.kind)}")
            self.p_font.setCurrentText(el.font)
            self.p_size.setValue(el.size)
            self.p_bold.setChecked(el.bold)
            self.p_italic.setChecked(el.italic)
            self.p_color.set_color(el.color)
            self.p_fill.set_color(el.fill)
            self.p_stroke.setValue(el.stroke_width)
            self.p_check.setCurrentIndex(1 if el.check_style == "croix" else 0)
            self.b_edit.setVisible(el.kind in ("text", "date", "textbox", "note"))
            self._load_geometry(it)
            self.geo_box.show()
        else:
            self.sel_title.setText("Style des nouveaux éléments")
            self.geo_box.hide()
        self._loading_props = False

    def _load_geometry(self, it: ElementItem):
        self._loading_props = True
        r = it.content_rect()
        self.g_x.setValue((it.pos().x() + r.x()) / MM)
        self.g_y.setValue((it.pos().y() + r.y()) / MM)
        self.g_w.setValue(r.width() / MM)
        self.g_h.setValue(r.height() / MM)
        box = it.el.kind in BOX_KINDS
        self.g_w.setEnabled(box)
        self.g_h.setEnabled(box)
        self._loading_props = False

    def _apply_props(self, *_):
        self.view.template = self._template()
        if self._loading_props:
            return
        it = self._selected()
        if not it:
            return
        t = self.view.template
        el = it.el
        el.font, el.size, el.bold, el.italic = t.font, t.size, t.bold, t.italic
        el.color, el.stroke_width, el.check_style = t.color, t.stroke_width, t.check_style
        if el.kind in ("textbox", "rect", "ellipse", "whiteout"):
            el.fill = t.fill if el.kind != "whiteout" else (t.fill or "#FFFFFF")
        it.refresh()
        self._load_geometry(it)

    def _apply_geometry(self, *_):
        if self._loading_props:
            return
        it = self._selected()
        if not it:
            return
        r = it.content_rect()
        it.setPos(self.g_x.value() * MM - r.x(), self.g_y.value() * MM - r.y())
        if it.el.kind in BOX_KINDS:
            it.prepareGeometryChange()
            it.el.w, it.el.h = max(1, self.g_w.value() * MM), max(1, self.g_h.value() * MM)
            it.update()

    # ------------------------------------------------------------------ formulaire
    def _build_forms_tab(self) -> QWidget:
        w = QWidget()
        self.forms_layout = QFormLayout(w)
        self.forms_layout.setLabelAlignment(Qt.AlignRight)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(w)
        return sc

    def _load_forms(self):
        while self.forms_layout.rowCount():
            self.forms_layout.removeRow(0)
        self.form_widgets.clear()
        idx = self.side.indexOf(self.forms_tab)
        if idx >= 0:
            self.side.removeTab(idx)
        try:
            self.form_fields = [f for f in forms.list_fields(self.picker.path, self.picker.password)
                                if f.kind in ("texte", "case", "choix", "radio")]
        except Exception:
            self.form_fields = []
        if not self.form_fields:
            return
        self.forms_layout.addRow(label(f"Ce document contient {len(self.form_fields)} champ(s) à remplir.",
                                       "SectionTitle", wrap=True))
        for fld in self.form_fields:
            name = fld.label if len(fld.label) < 40 else fld.label[:37] + "…"
            if fld.page >= 0:
                name += f" (p. {fld.page + 1})"
            if fld.kind == "texte":
                wdg = QLineEdit(fld.value)
            elif fld.kind == "case":
                wdg = QCheckBox()
                wdg.setChecked(fld.value == "oui")
            else:
                wdg = QComboBox()
                wdg.addItem("")
                wdg.addItems(fld.options)
                wdg.setEditable(fld.kind == "choix")
                wdg.setCurrentText(fld.value)
            wdg.setEnabled(not fld.read_only)
            wdg.setToolTip(fld.name)
            self.form_widgets[fld.name] = wdg
            self.forms_layout.addRow(name, wdg)
        self.flatten = QCheckBox("Figer les champs après remplissage\n(ils ne seront plus modifiables)")
        self.forms_layout.addRow(self.flatten)
        self.side.addTab(self.forms_tab, f"Formulaire ({len(self.form_fields)})")
        self.side.setCurrentWidget(self.forms_tab)

    def _form_values(self) -> Dict[str, object]:
        out: Dict[str, object] = {}
        for fld in self.form_fields:
            w = self.form_widgets.get(fld.name)
            if w is None or fld.read_only:
                continue
            if isinstance(w, QCheckBox):
                v: object = w.isChecked()
                if v != (fld.value == "oui"):
                    out[fld.name] = v
            elif isinstance(w, QComboBox):
                if w.currentText() != fld.value:
                    out[fld.name] = w.currentText()
            elif w.text() != fld.value:
                out[fld.name] = w.text()
        return out

    # ------------------------------------------------------------------ chargement et pages
    def load_files(self, files):
        self.picker.set_file(files[0])

    def _change_file(self):
        if self._has_changes() and not self.confirm(
                "Abandonner les modifications ?", "Les éléments ajoutés et non enregistrés seront perdus.", "Abandonner"):
            return
        self.reset()

    def reset(self):
        self.view.scene().clear()
        self.view.page_item = None
        self.items.clear()
        self.undo_stack.clear()
        self.picker.clear()
        self.stack.setCurrentIndex(0)
        self.banner.hide()
        self.refresh_state()

    def _on_loaded(self, path):
        self.view.scene().clear()
        self.items.clear()
        self.undo_stack.clear()
        self.file_label.setText(Path(path).name)
        self.stack.setCurrentIndex(1)
        self.thumbs.set_page_count(self.picker.count)
        from ..pdfview import ThumbLoader
        from PySide6.QtCore import QThreadPool
        loader = ThumbLoader(0, path, self.picker.password, 180)
        loader.signals.thumb.connect(lambda g, i, img: self._thumb(i, img))
        self._thumb_loader = loader
        QThreadPool.globalInstance().start(loader)
        self._load_forms()
        self.current_page = -1
        self.show_page(0)
        self.view.fit_width()
        self._update_zoom_label()
        self.set_tool(self.DEFAULT_TOOL)
        self.refresh_state()

    def _thumb(self, i, img):
        px = QPixmap.fromImage(img)
        px.setDevicePixelRatio(2.0)
        self.thumbs.set_thumbnail(i, px)

    def show_page(self, index: int):
        if not self.picker.path or not (0 <= index < self.picker.count):
            return
        sc = self.view.scene()
        for it in self.items.get(self.current_page, []):
            it.setSelected(False)
            if it.scene() is sc:
                sc.removeItem(it)
        self.current_page = index
        self.view.page_index = index
        scale = 2.0
        try:
            img = render.render_page(self.picker.path, index, dpi=72 * scale, password=self.picker.password)
        except Exception as exc:
            self.banner.error(exc)
            return
        px = QPixmap.fromImage(pil_to_qimage(img))
        self.view.set_page(px, img.width / scale, img.height / scale, scale)
        for it in self.items.get(index, []):
            sc.addItem(it)
        self.page_lbl.setText(f"Page {index + 1} / {self.picker.count}")
        self.prev_b.setEnabled(index > 0)
        self.next_b.setEnabled(index < self.picker.count - 1)
        self.thumbs.blockSignals(True)
        self.thumbs.setCurrentRow(index)
        self.thumbs.blockSignals(False)

    def _zoom(self, f):
        self.view.set_zoom(self.view.zoom * f)
        self._update_zoom_label()

    def _update_zoom_label(self):
        self.zoom_lbl.setText(f"{round(self.view.zoom * 100)} %")

    # ------------------------------------------------------------------ outils
    HINTS = {
        "select": "Cliquez sur un élément pour le sélectionner, faites-le glisser pour le déplacer. "
                  "Poignée bleue : redimensionner. Double-clic : modifier le texte.",
        "text": "Cliquez sur la page à l'endroit où écrire.",
        "textbox": "Tracez un cadre sur la page, puis saisissez le texte.",
        "date": "Cliquez sur la page pour ajouter la date du jour (format réglable à droite).",
        "checkbox": "Cliquez sur la page pour ajouter une case cochée. Double-clic pour cocher/décocher.",
        "signature": "Cliquez sur la page à l'endroit où signer.",
        "image": "Cliquez sur la page à l'endroit où placer l'image.",
        "highlight": "Tracez un rectangle sur le texte à surligner.",
        "note": "Cliquez sur la page pour ajouter un commentaire (visible comme une note dans les lecteurs PDF).",
        "ink": "Dessinez librement sur la page en maintenant le bouton de la souris.",
        "arrow": "Tracez la flèche du point de départ vers la pointe.",
        "line": "Tracez la ligne.",
        "rect": "Tracez le rectangle.",
        "ellipse": "Tracez l'ellipse.",
        "whiteout": "Tracez un rectangle blanc pour masquer une zone (le contenu dessous reste dans le fichier).",
    }

    def set_tool(self, tid: str):
        if tid not in TOOLS:
            tid = "select"
        self.view.tool = tid
        self.view.template = self._template()
        for b in self.tool_group.buttons():
            b.setChecked(b.property("tool") == tid)
        self.view.setCursor(Qt.ArrowCursor if tid == "select" else Qt.CrossCursor)
        self.view.viewport().setCursor(Qt.ArrowCursor if tid == "select" else Qt.CrossCursor)
        if tid == "highlight" and self.p_color.color in ("#000000", None):
            self.p_color.set_color("#FFE600")
            self.view.template = self._template()
        self.hint.setText(self.HINTS.get(tid, ""))

    def _on_created(self, el: Element):
        if el.kind in ("text", "textbox", "note"):
            title = {"text": "Texte", "textbox": "Zone de texte", "note": "Commentaire"}[el.kind]
            txt, ok = QInputDialog.getMultiLineText(self, title, "Saisissez le texte :", "")
            if not ok or not txt.strip():
                return
            el.text = txt
            if el.kind == "note" and el.color == "#000000":
                el.color = "#FFD400"
        elif el.kind == "date":
            el.kind = "date"
            el.text = format_date(dt.date.today(), self.p_date.currentIndex())
        elif el.kind == "checkbox":
            el.size = max(8.0, min(40.0, el.size))
            el.y -= el.size / 2
            el.x -= el.size / 2
        elif el.kind in ("signature", "image"):
            png = self._ask_signature() if el.kind == "signature" else self._ask_image()
            if not png:
                return
            from PIL import Image
            import io
            im = Image.open(io.BytesIO(png))
            target_w = 160.0 if el.kind == "signature" else 200.0
            el.kind = "image"
            el.image_bytes = png
            el.w = target_w
            el.h = target_w * im.height / max(1, im.width)
            el.x -= el.w / 2
            el.y -= el.h / 2
        elif el.kind == "whiteout":
            el.fill = "#FFFFFF"
        if el.kind in ("text", "date"):
            el.y -= el.size * 0.6
        self.add_item(el)
        if self.view.tool in ("text", "textbox", "signature", "image", "note", "date"):
            self.set_tool("select")

    def _ask_signature(self) -> Optional[bytes]:
        d = SignatureDialog(self)
        if d.exec() and d.result_png:
            return d.result_png
        return None

    def _ask_image(self) -> Optional[bytes]:
        from PySide6.QtWidgets import QFileDialog
        from ..settings import last_dir
        f, _ = QFileDialog.getOpenFileName(self, "Choisir une image", last_dir(), "Images (*.jpg *.jpeg *.png *.webp)")
        if not f:
            return None
        try:
            from ...core.images import load_image
            import io
            img = load_image(f)
            if max(img.size) > 2500:
                img.thumbnail((2500, 2500))
            buf = io.BytesIO()
            img.save(buf, "PNG")
            return buf.getvalue()
        except Exception as exc:
            self.banner.error(exc)
            return None

    def add_item(self, el: Element, record: bool = True) -> ElementItem:
        it = ElementItem(el)
        it.changed.connect(lambda it=it: self._item_changed(it))
        it.editRequested.connect(self.edit_text)
        self.items.setdefault(el.page, []).append(it)
        if el.page == self.current_page:
            self.view.scene().addItem(it)
            self.view.scene().clearSelection()
            it.setSelected(True)
        if record:
            self.undo_stack.append(("add", it))
        self.refresh_state()
        return it

    def _item_changed(self, it):
        if it is self._selected():
            self._loading_props = True
            self.p_size.setValue(it.el.size)
            self._loading_props = False
            self._load_geometry(it)

    def edit_text(self, it: ElementItem):
        title = KIND_LABELS.get(it.el.kind, "Texte")
        txt, ok = QInputDialog.getMultiLineText(self, title, "Modifiez le texte :", it.el.text)
        if ok and txt.strip():
            it.el.text = txt
            it.refresh()

    def delete_selected(self):
        if self.stack.currentIndex() != 1:
            return
        for it in [i for i in self.view.scene().selectedItems() if isinstance(i, ElementItem)]:
            self.view.scene().removeItem(it)
            page_items = self.items.get(it.el.page, [])
            if it in page_items:
                page_items.remove(it)
            self.undo_stack.append(("delete", it))
        self.refresh_state()

    def duplicate_selected(self):
        it = self._selected()
        if it:
            el = it.to_element()
            el.x += 12
            el.y += 12
            el.x2 += 12
            el.y2 += 12
            el.points = [(x + 12, y + 12) for x, y in el.points]
            self.add_item(el)

    def undo(self):
        if not self.undo_stack:
            return
        action, it = self.undo_stack.pop()
        page = it.el.page
        if action == "add":
            if it.scene():
                it.scene().removeItem(it)
            if it in self.items.get(page, []):
                self.items[page].remove(it)
        else:
            self.items.setdefault(page, []).append(it)
            if page == self.current_page:
                self.view.scene().addItem(it)
        self.refresh_state()

    # ------------------------------------------------------------------ enregistrement
    def all_elements(self) -> List[Element]:
        return [it.to_element() for page in sorted(self.items) for it in self.items[page]]

    def _has_changes(self) -> bool:
        return bool(self.all_elements()) or bool(self._form_values())

    def refresh_state(self):
        if not hasattr(self, "go"):
            return
        loaded = bool(self.picker.path)
        n = sum(len(v) for v in self.items.values())
        nf = len(self._form_values()) if loaded and self.form_fields else 0
        flat = bool(self.form_fields) and getattr(self, "flatten", None) is not None and self.flatten.isChecked()
        self.go.setEnabled(bool(loaded and (n > 0 or nf > 0 or flat)))
        self.undo_btn.setEnabled(bool(self.undo_stack))
        if not loaded:
            self.status.setText("Choisissez un PDF.")
        else:
            parts = []
            if n:
                parts.append(f"{n} élément(s) ajouté(s)")
            if self.form_fields:
                parts.append("pensez à remplir l'onglet « Formulaire »" if not nf else f"{nf} champ(s) rempli(s)")
            self.status.setText(" · ".join(parts) or "Ajoutez des éléments sur la page.")
            self.elements_count.setText(f"{n} élément(s) sur l'ensemble du document." if n else "")

    def do_save(self):
        self.refresh_state()
        src, pw = self.picker.path, self.picker.password
        elements = self.all_elements()
        values = self._form_values()
        flatten = bool(self.form_fields) and self.flatten.isChecked()
        if not elements and not values and not flatten:
            self.banner.info("Rien à enregistrer", "Ajoutez du texte, une signature ou remplissez un champ.")
            return
        out = self.ask_save(fileio.suggested_output(src, self.SUFFIX))
        if not out:
            return

        def job(progress):
            if values or flatten:
                if not elements:
                    return forms.fill_fields(src, values, out, pw, flatten, progress)
                with tempfile.TemporaryDirectory(prefix="pdfatelier-") as d:
                    tmp = Path(d) / "formulaire.pdf"
                    forms.fill_fields(src, values, tmp, pw, flatten, lambda f, m: progress(f * 0.5, m))
                    return apply_elements(tmp, elements, out, None, lambda f, m: progress(0.5 + f * 0.5, m))
            return apply_elements(src, elements, out, pw, progress)

        def done(res):
            self.banner.success("Document enregistré",
                                f"« {Path(res).name} » a été créé. Votre fichier d'origine n'a pas été modifié.", [res])
        self.run(job, done, "Enregistrement…")


class SignTool(EditorTool):
    TOOL_ID = "signer"
    TITLE = "Signer un PDF"
    DESCRIPTION = "Dessinez ou importez votre signature, placez-la sur le document et ajoutez la date."
    ICON = "signature"
    KEYWORDS = "signature signer parapher date contrat"
    TOOLBAR = ["select", "signature", "date", "text", "checkbox"]
    SUFFIX = "signé"
    DEFAULT_TOOL = "signature"


class AnnotateTool(EditorTool):
    TOOL_ID = "annoter"
    TITLE = "Annoter un PDF"
    DESCRIPTION = "Surlignez, commentez, dessinez, ajoutez des flèches, des formes et des notes."
    ICON = "annotate"
    KEYWORDS = "surligner commentaire note dessiner flèche forme rectangle cercle annotation"
    TOOLBAR = ["select", "highlight", "note", "ink", "arrow", "line", "rect", "ellipse", "text", "textbox"]
    SUFFIX = "annoté"
    DEFAULT_TOOL = "highlight"
