"""Chargement d'un PDF unique avec aperçu des pages en miniatures (chargées en
arrière-plan pour rester fluide, même avec des centaines de pages)."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from . import icons, theme
from .widgets import DropZone, PageGrid, button, label
from ..core import fileio, render


def pil_to_qimage(img) -> QImage:
    img = img.convert("RGB")
    data = img.tobytes("raw", "RGB")
    return QImage(data, img.width, img.height, img.width * 3, QImage.Format_RGB888).copy()


class _ThumbSignals(QObject):
    thumb = Signal(int, int, QImage)  # génération, indice, image
    error = Signal(int, str)


class ThumbLoader(QRunnable):
    def __init__(self, generation: int, path: str, password: Optional[str], size: int):
        super().__init__()
        self.generation, self.path, self.password, self.size = generation, path, password, size
        self.signals = _ThumbSignals()
        self.stop = threading.Event()

    def run(self):
        try:
            for i, img in render.render_thumbnails(self.path, self.size, self.password):
                if self.stop.is_set():
                    return
                self.signals.thumb.emit(self.generation, i, pil_to_qimage(img))
        except Exception as exc:  # affiché sous forme de message, sans planter
            self.signals.error.emit(self.generation, str(exc))


class PdfPicker(QWidget):
    """Zone de dépôt -> une fois le fichier choisi : en-tête + grille de pages."""

    loaded = Signal(str)
    cleared = Signal()

    def __init__(self, page: "ToolPage", reorderable: bool = False, thumb_size: int = 150,
                 show_grid: bool = True, title: str = "Glissez votre PDF ici",
                 subtitle: str = "ou cliquez pour le choisir sur votre Mac"):
        super().__init__()
        self.page = page
        self.path: Optional[str] = None
        self.count = 0
        self._gen = 0
        self._loader: Optional[ThumbLoader] = None
        self.show_grid = show_grid
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack)
        self.drop = DropZone(title, subtitle, [".pdf"], multiple=False,
                             dialog_filter="Documents PDF (*.pdf)")
        self.drop.filesDropped.connect(lambda f: self.set_file(f[0]))
        self.stack.addWidget(self.drop)

        loaded = QWidget()
        ll = QVBoxLayout(loaded)
        ll.setContentsMargins(0, 0, 0, 0)
        head = QFrame()
        head.setObjectName("Card")
        hl = QHBoxLayout(head)
        hl.setContentsMargins(14, 10, 14, 10)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("pdf", theme.ACCENT, 28))
        hl.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.name_label = label("", "SectionTitle")
        self.info_label = label("", "Muted")
        col.addWidget(self.name_label)
        col.addWidget(self.info_label)
        hl.addLayout(col, 1)
        change = button("Changer de fichier", "folder")
        change.clicked.connect(self.drop.browse)
        hl.addWidget(change)
        ll.addWidget(head)
        self.grid = PageGrid(reorderable=reorderable, thumb_size=thumb_size)
        self.grid.setMinimumHeight(360)
        self.grid.setVisible(show_grid)
        ll.addWidget(self.grid, 1)
        self.stack.addWidget(loaded)

    @property
    def password(self) -> Optional[str]:
        return self.page.passwords.get(self.path) if self.path else None

    def set_file(self, path: str) -> bool:
        if not self.page.ensure_readable(path):
            return False
        try:
            count = fileio.page_count(path, self.page.passwords.get(path))
        except Exception as exc:
            self.page.banner.error(exc)
            return False
        self.page.banner.hide()
        self.path, self.count = path, count
        size = fileio.human_size(os.path.getsize(path))
        self.name_label.setText(Path(path).name)
        prot = "  ·  protégé par mot de passe" if path in self.page.passwords else ""
        self.info_label.setText(f"{count} page{'s' if count > 1 else ''}  ·  {size}{prot}")
        self.stack.setCurrentIndex(1)
        if self.show_grid:
            self.load_thumbnails()
        self.loaded.emit(path)
        return True

    def load_thumbnails(self):
        if self._loader:
            self._loader.stop.set()
        self._gen += 1
        self.grid.set_page_count(self.count)
        loader = ThumbLoader(self._gen, self.path, self.password, self.grid.thumb_size * 2)
        loader.signals.thumb.connect(self._on_thumb)
        self._loader = loader
        QThreadPool.globalInstance().start(loader)

    def _on_thumb(self, gen: int, index: int, img: QImage):
        if gen != self._gen:
            return
        px = QPixmap.fromImage(img)
        px.setDevicePixelRatio(2.0)
        self.grid.set_thumbnail(index, px)

    def clear(self):
        if self._loader:
            self._loader.stop.set()
        self.path, self.count = None, 0
        self.grid.clear()
        self.stack.setCurrentIndex(0)
        self.cleared.emit()
