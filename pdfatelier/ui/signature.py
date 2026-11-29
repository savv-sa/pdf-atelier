"""Fenêtre de création de signature : dessiner, importer une image, ou réutiliser
une signature mémorisée (stockée uniquement sur cet ordinateur)."""

from __future__ import annotations

import io
import time
from pathlib import Path
from typing import List, Optional

from PIL import Image
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QSlider,
                               QTabWidget, QVBoxLayout, QWidget)

from . import theme
from .settings import last_dir, signatures_dir
from .widgets import button, label

INK_COLORS = {"Noir": "#111111", "Bleu foncé": "#1A3A8F", "Bleu": "#2459D6"}


def crop_transparent(png: bytes, pad: int = 6) -> bytes:
    img = Image.open(io.BytesIO(png)).convert("RGBA")
    bbox = img.getchannel("A").getbbox()
    if not bbox:
        return b""
    l, t, r, b = bbox
    img = img.crop((max(0, l - pad), max(0, t - pad), min(img.width, r + pad), min(img.height, b + pad)))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def remove_white_background(img: Image.Image, threshold: int = 225) -> Image.Image:
    """Rend transparent le fond clair d'une signature scannée ou photographiée."""
    img = img.convert("RGBA")
    gray = img.convert("L")
    alpha = gray.point(lambda v: 0 if v >= threshold else min(255, int((threshold - v) * 255 / max(1, threshold - 90))))
    img.putalpha(alpha)
    return img


class SignaturePad(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(520, 200)
        self.strokes: List[QPainterPath] = []
        self.current: Optional[QPainterPath] = None
        self.color = QColor(INK_COLORS["Noir"])
        self.width_px = 3.0
        self.setCursor(Qt.CrossCursor)
        self.setAttribute(Qt.WA_StaticContents)

    def clear(self):
        self.strokes.clear()
        self.update()

    def is_empty(self) -> bool:
        return not self.strokes

    def mousePressEvent(self, e):
        self.current = QPainterPath(e.position())
        self.current.lineTo(e.position() + QPointF(0.1, 0.1))
        self.strokes.append(self.current)
        self.update()

    def mouseMoveEvent(self, e):
        if self.current is not None:
            self.current.lineTo(e.position())
            self.update()

    def mouseReleaseEvent(self, e):
        self.current = None

    def _paint(self, p: QPainter, scale: float = 1.0):
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(self.color, self.width_px * scale, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.scale(scale, scale)
        pen.setWidthF(self.width_px)
        p.setPen(pen)
        for s in self.strokes:
            p.drawPath(s)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("white"))
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.setPen(QPen(QColor("#B8BECC"), 1, Qt.DashLine))
        y = int(self.height() * 0.75)
        p.drawLine(30, y, self.width() - 30, y)
        p.setPen(QColor("#9AA1B2"))
        p.drawText(30, y + 18, "Signez au-dessus de la ligne")
        self._paint(p)
        p.end()

    def to_png(self, scale: float = 3.0) -> bytes:
        img = QImage(int(self.width() * scale), int(self.height() * scale), QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        self._paint(p, scale)
        p.end()
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        img.save(buf, "PNG")
        return crop_transparent(bytes(ba))


def png_pixmap(png: bytes, max_w: int = 220, max_h: int = 80) -> QPixmap:
    px = QPixmap()
    px.loadFromData(png, "PNG")
    return px.scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class SignatureDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Créer ma signature")
        self.setMinimumWidth(600)
        self.result_png: Optional[bytes] = None
        self.imported_png: Optional[bytes] = None
        lay = QVBoxLayout(self)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)

        # --- dessiner
        draw = QWidget()
        dl = QVBoxLayout(draw)
        self.pad = SignaturePad()
        dl.addWidget(self.pad)
        row = QHBoxLayout()
        row.addWidget(label("Couleur :"))
        self.color = QComboBox()
        self.color.addItems(list(INK_COLORS))
        self.color.currentTextChanged.connect(lambda t: (setattr(self.pad, "color", QColor(INK_COLORS[t])), self.pad.update()))
        row.addWidget(self.color)
        row.addWidget(label("Épaisseur :"))
        self.thick = QSlider(Qt.Horizontal)
        self.thick.setRange(1, 8)
        self.thick.setValue(3)
        self.thick.valueChanged.connect(lambda v: (setattr(self.pad, "width_px", float(v)), self.pad.update()))
        row.addWidget(self.thick)
        row.addStretch()
        clear = button("Effacer")
        clear.clicked.connect(self.pad.clear)
        row.addWidget(clear)
        dl.addLayout(row)
        self.tabs.addTab(draw, "Dessiner")

        # --- importer
        imp = QWidget()
        il = QVBoxLayout(imp)
        il.addWidget(label("Choisissez une photo ou un scan de votre signature (JPG, PNG, WEBP).", "Muted", wrap=True))
        choose = button("Choisir une image…", "image")
        choose.clicked.connect(self.choose_image)
        il.addWidget(choose, 0, Qt.AlignLeft)
        self.remove_bg = QCheckBox("Rendre le fond blanc transparent")
        self.remove_bg.setChecked(True)
        self.remove_bg.toggled.connect(self._reprocess)
        il.addWidget(self.remove_bg)
        self.preview = QLabel()
        self.preview.setMinimumHeight(120)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet(f"background: white; border: 1px solid {theme.BORDER}; border-radius: 8px;")
        il.addWidget(self.preview)
        self._source_img: Optional[Image.Image] = None
        self.tabs.addTab(imp, "Importer une image")

        # --- mes signatures
        saved = QWidget()
        sl = QVBoxLayout(saved)
        self.saved = QListWidget()
        self.saved.setIconSize(QSize(220, 80))
        self.saved.itemDoubleClicked.connect(lambda _: self.accept_current())
        sl.addWidget(self.saved)
        del_btn = button("Supprimer la signature sélectionnée", "trash")
        del_btn.clicked.connect(self.delete_saved)
        sl.addWidget(del_btn, 0, Qt.AlignLeft)
        self.tabs.addTab(saved, "Mes signatures")
        self.load_saved()

        self.remember = QCheckBox("Mémoriser cette signature sur cet ordinateur")
        lay.addWidget(self.remember)
        self.error = label("", None)
        self.error.setStyleSheet(f"color: {theme.ERROR};")
        lay.addWidget(self.error)
        bb = QDialogButtonBox()
        ok = bb.addButton("Utiliser cette signature", QDialogButtonBox.AcceptRole)
        ok.setObjectName("Primary")
        bb.addButton("Annuler", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept_current)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.tabs.currentChanged.connect(lambda i: self.remember.setVisible(i != 2))
        if self.saved.count():
            self.tabs.setCurrentIndex(2)

    def load_saved(self):
        self.saved.clear()
        for f in sorted(signatures_dir().glob("*.png"), reverse=True):
            data = f.read_bytes()
            it = QListWidgetItem(QIcon(png_pixmap(data)), "")
            it.setData(Qt.UserRole, str(f))
            self.saved.addItem(it)
        if self.saved.count():
            self.saved.setCurrentRow(0)

    def delete_saved(self):
        it = self.saved.currentItem()
        if it:
            Path(it.data(Qt.UserRole)).unlink(missing_ok=True)
            self.load_saved()

    def choose_image(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choisir l'image de la signature", last_dir(),
                                           "Images (*.jpg *.jpeg *.png *.webp)")
        if not f:
            return
        try:
            from PIL import ImageOps
            img = ImageOps.exif_transpose(Image.open(f))
            img.load()
            if max(img.size) > 2000:
                img.thumbnail((2000, 2000))
            self._source_img = img
            self.error.setText("")
        except Exception:
            self.error.setText("Cette image est illisible.")
            return
        self._reprocess()

    def _reprocess(self):
        if self._source_img is None:
            return
        img = remove_white_background(self._source_img) if self.remove_bg.isChecked() else self._source_img.convert("RGBA")
        buf = io.BytesIO()
        img.save(buf, "PNG")
        self.imported_png = crop_transparent(buf.getvalue()) or buf.getvalue()
        self.preview.setPixmap(png_pixmap(self.imported_png, 400, 140))

    def accept_current(self):
        tab = self.tabs.currentIndex()
        png = None
        if tab == 0:
            if self.pad.is_empty():
                self.error.setText("Dessinez votre signature dans le cadre blanc.")
                return
            png = self.pad.to_png()
        elif tab == 1:
            png = self.imported_png
            if not png:
                self.error.setText("Choisissez d'abord une image.")
                return
        else:
            it = self.saved.currentItem()
            if not it:
                self.error.setText("Aucune signature mémorisée pour l'instant.")
                return
            png = Path(it.data(Qt.UserRole)).read_bytes()
        if not png:
            self.error.setText("La signature est vide.")
            return
        if tab != 2 and self.remember.isChecked():
            (signatures_dir() / f"signature-{int(time.time())}.png").write_bytes(png)
        self.result_png = png
        self.accept()
