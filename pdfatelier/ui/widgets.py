"""Composants d'interface réutilisables : zone de dépôt, liste de fichiers,
grille de pages, barre de progression, bandeaux de message."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Sequence

from PySide6.QtCore import QEvent, QPoint, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QDragEnterEvent, QDropEvent, QIcon, QImage,
                           QPainter, QPen, QPixmap, QTransform)
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMessageBox, QProgressBar, QPushButton,
                               QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import icons, theme
from ..core.fileio import human_size


# ------------------------------------------------------------------ utilitaires

def pil_to_qpixmap(img) -> QPixmap:
    img = img.convert("RGB")
    data = img.tobytes("raw", "RGB")
    qimg = QImage(data, img.width, img.height, img.width * 3, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(qimg)


def reveal_in_finder(path: os.PathLike | str) -> None:
    """Affiche le fichier dans le Finder (ou l'explorateur du système)."""
    p = str(path)
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", p])
        elif sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", p])
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(p).parent)))
    except OSError:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(p).parent)))


def open_file(path: os.PathLike | str) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def finder_name() -> str:
    return {"darwin": "le Finder", "win32": "l'Explorateur"}.get(sys.platform, "le dossier")


def paths_from_mime(mime, extensions: Optional[Iterable[str]] = None) -> List[str]:
    out = []
    if not mime.hasUrls():
        return out
    exts = {e.lower() for e in extensions} if extensions else None
    for url in mime.urls():
        if not url.isLocalFile():
            continue
        p = url.toLocalFile()
        if os.path.isdir(p):
            for child in sorted(Path(p).iterdir()):
                if child.is_file() and (exts is None or child.suffix.lower() in exts):
                    out.append(str(child))
        elif exts is None or Path(p).suffix.lower() in exts:
            out.append(p)
    return out


def label(text: str, name: Optional[str] = None, wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


def hline() -> QFrame:
    f = QFrame()
    f.setFrameShape(QFrame.HLine)
    f.setStyleSheet(f"color: {theme.BORDER};")
    return f


def tool_button(icon_name: str, tip: str, checkable: bool = False, text: str = "") -> QToolButton:
    b = QToolButton()
    b.setIcon(icons.icon(icon_name))
    b.setIconSize(QSize(20, 20))
    b.setToolTip(tip)
    b.setCheckable(checkable)
    b.setCursor(Qt.PointingHandCursor)
    if text:
        b.setText(text)
        b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
    b.setAccessibleName(tip)
    return b


def button(text: str, icon_name: Optional[str] = None, primary: bool = False,
           color: Optional[str] = None) -> QPushButton:
    b = QPushButton(text)
    if primary:
        b.setObjectName("Primary")
    if icon_name:
        b.setIcon(icons.icon(icon_name, "#FFFFFF" if primary else (color or theme.TEXT)))
        b.setIconSize(QSize(18, 18))
    b.setCursor(Qt.PointingHandCursor)
    return b


# ------------------------------------------------------------------ zone de dépôt

class DropZone(QFrame):
    """Grande zone « Glissez vos fichiers ici, ou cliquez pour les choisir »."""

    filesDropped = Signal(list)

    def __init__(self, title: str, subtitle: str, extensions: Sequence[str], multiple: bool = True,
                 dialog_filter: str = "", parent=None, compact: bool = False):
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.extensions = [e.lower() for e in extensions]
        self.multiple = multiple
        self.dialog_filter = dialog_filter
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(110 if compact else 190)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(6)
        ic = QLabel()
        ic.setPixmap(icons.pixmap("upload", theme.ACCENT, 34 if not compact else 26))
        ic.setAlignment(Qt.AlignCenter)
        t = label(title, "DropTitle")
        t.setAlignment(Qt.AlignCenter)
        s = label(subtitle, "Muted")
        s.setAlignment(Qt.AlignCenter)
        s.setWordWrap(True)
        b = button("Choisir des fichiers…" if multiple else "Choisir un fichier…", "folder")
        b.clicked.connect(self.browse)
        lay.addWidget(ic)
        lay.addWidget(t)
        lay.addWidget(s)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)

    def browse(self) -> None:
        from .settings import last_dir, remember_dir
        if self.multiple:
            files, _ = QFileDialog.getOpenFileNames(self, "Choisir des fichiers", last_dir(), self.dialog_filter)
        else:
            f, _ = QFileDialog.getOpenFileName(self, "Choisir un fichier", last_dir(), self.dialog_filter)
            files = [f] if f else []
        if files:
            remember_dir(files[0])
            self.filesDropped.emit(files)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.browse()

    def _set_hover(self, on: bool):
        self.setProperty("hover", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e: QDragEnterEvent):
        if paths_from_mime(e.mimeData(), self.extensions):
            e.acceptProposedAction()
            self._set_hover(True)
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        self._set_hover(False)

    def dropEvent(self, e: QDropEvent):
        self._set_hover(False)
        files = paths_from_mime(e.mimeData(), self.extensions)
        if not self.multiple:
            files = files[:1]
        if files:
            e.acceptProposedAction()
            self.filesDropped.emit(files)


# ------------------------------------------------------------------ liste de fichiers ordonnée

class FileList(QWidget):
    """Liste de fichiers réorganisable (glisser, boutons haut/bas), avec ajout par
    glisser-déposer depuis le Finder."""

    changed = Signal()
    addRequested = Signal()

    def __init__(self, extensions: Sequence[str], describe: Optional[Callable[[str], str]] = None,
                 thumb: Optional[Callable[[str], Optional[QPixmap]]] = None, parent=None):
        super().__init__(parent)
        self.extensions = [e.lower() for e in extensions]
        self.describe = describe
        self.thumb = thumb
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        self.count_label = label("", "SectionTitle")
        bar.addWidget(self.count_label)
        bar.addStretch()
        self.btn_add = button("Ajouter", "plus")
        self.btn_up = tool_button("up", "Monter le fichier sélectionné")
        self.btn_down = tool_button("down", "Descendre le fichier sélectionné")
        self.btn_remove = tool_button("trash", "Retirer le fichier sélectionné de la liste")
        self.btn_clear = button("Tout retirer")
        for w in (self.btn_add, self.btn_up, self.btn_down, self.btn_remove, self.btn_clear):
            bar.addWidget(w)
        lay.addLayout(bar)
        hint = label("Astuce : faites glisser les fichiers dans la liste pour changer leur ordre.", "Muted")
        lay.addWidget(hint)
        self.list = QListWidget()
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setIconSize(QSize(44, 56))
        self.list.setAcceptDrops(True)
        self.list.viewport().setAcceptDrops(True)
        self.list.installEventFilter(self)
        self.list.viewport().installEventFilter(self)
        self.list.model().rowsMoved.connect(lambda *a: self._refresh())
        lay.addWidget(self.list, 1)
        self.btn_add.clicked.connect(self.addRequested.emit)
        self.btn_up.clicked.connect(lambda: self.move_selected(-1))
        self.btn_down.clicked.connect(lambda: self.move_selected(1))
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear.clicked.connect(self.clear)
        self._refresh()

    # glisser-déposer externe dans la liste
    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.DragEnter, QEvent.DragMove) and ev.mimeData().hasUrls():
            if paths_from_mime(ev.mimeData(), self.extensions):
                ev.acceptProposedAction()
                return True
        if ev.type() == QEvent.Drop and ev.mimeData().hasUrls():
            files = paths_from_mime(ev.mimeData(), self.extensions)
            if files:
                self.add_files(files)
                ev.acceptProposedAction()
                return True
        if ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.remove_selected()
            return True
        return super().eventFilter(obj, ev)

    def add_files(self, files: Iterable[str]) -> None:
        for f in files:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, f)
            name = Path(f).name
            extra = ""
            if self.describe:
                try:
                    extra = self.describe(f)
                except Exception as exc:  # pragma: no cover - affichage seulement
                    extra = str(exc)
            item.setText(f"{name}\n{extra}" if extra else name)
            item.setToolTip(f)
            if self.thumb:
                px = self.thumb(f)
                if px is not None:
                    item.setIcon(QIcon(px))
            else:
                item.setIcon(icons.icon("pdf", theme.ACCENT, 28))
            item.setSizeHint(QSize(0, 64))
            self.list.addItem(item)
        self._refresh()

    def files(self) -> List[str]:
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def move_selected(self, delta: int) -> None:
        rows = sorted(self.list.row(i) for i in self.list.selectedItems())
        if not rows:
            return
        if delta < 0 and rows[0] == 0 or delta > 0 and rows[-1] == self.list.count() - 1:
            return
        order = rows if delta < 0 else list(reversed(rows))
        for r in order:
            item = self.list.takeItem(r)
            self.list.insertItem(r + delta, item)
            item.setSelected(True)
        self._refresh()

    def remove_selected(self) -> None:
        for item in self.list.selectedItems():
            self.list.takeItem(self.list.row(item))
        self._refresh()

    def clear(self) -> None:
        self.list.clear()
        self._refresh()

    def _refresh(self) -> None:
        n = self.list.count()
        self.count_label.setText("Aucun fichier" if n == 0 else f"{n} fichier{'s' if n > 1 else ''}")
        for w in (self.btn_up, self.btn_down, self.btn_remove, self.btn_clear):
            w.setEnabled(n > 0)
        self.changed.emit()


# ------------------------------------------------------------------ progression

class ProgressPanel(QFrame):
    cancelRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        col = QVBoxLayout()
        self.msg = label("", None)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        col.addWidget(self.msg)
        col.addWidget(self.bar)
        lay.addLayout(col, 1)
        self.cancel = button("Annuler")
        self.cancel.clicked.connect(self._cancel)
        lay.addWidget(self.cancel)
        self.hide()

    def _cancel(self):
        self.cancel.setEnabled(False)
        self.msg.setText("Annulation en cours…")
        self.cancelRequested.emit()

    def start(self, message: str = "Traitement en cours…"):
        self.bar.setValue(0)
        self.msg.setText(message)
        self.cancel.setEnabled(True)
        self.show()

    def update(self, fraction: float, message: str):
        self.bar.setValue(int(fraction * 1000))
        if message:
            pct = int(fraction * 100)
            self.msg.setText(f"{message}  —  {pct} %")

    def stop(self):
        self.hide()


# ------------------------------------------------------------------ bandeau de message

class Banner(QFrame):
    """Message de réussite / d'erreur clair, avec actions (« Ouvrir », « Afficher »)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Banner")
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(14, 12, 10, 12)
        self.icon = QLabel()
        self.lay.addWidget(self.icon, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.title = label("", None, wrap=True)
        self.title.setStyleSheet("font-weight: 700;")
        self.text = label("", None, wrap=True)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(self.title)
        col.addWidget(self.text)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        col.addLayout(self.actions)
        self.lay.addLayout(col, 1)
        close = tool_button("close", "Fermer le message")
        close.clicked.connect(self.hide)
        self.lay.addWidget(close, 0, Qt.AlignTop)
        self.hide()

    def _clear_actions(self):
        while self.actions.count():
            w = self.actions.takeAt(0).widget()
            if w:
                w.deleteLater()

    def show_message(self, kind: str, title: str, text: str = "",
                     actions: Sequence[tuple] = ()):
        self.setProperty("kind", kind)
        self.style().unpolish(self)
        self.style().polish(self)
        color = {"success": theme.SUCCESS, "error": theme.ERROR}.get(kind, theme.INFO)
        name = {"success": "check", "error": "alert"}.get(kind, "info")
        self.icon.setPixmap(icons.pixmap(name, color, 22))
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        self._clear_actions()
        for text_, cb in actions:
            b = button(text_)
            b.clicked.connect(cb)
            self.actions.addWidget(b)
        self.actions.addStretch()
        self.show()

    def success(self, title: str, text: str = "", files: Sequence[os.PathLike | str] = ()):
        acts = []
        files = [Path(f) for f in files]
        if len(files) == 1:
            acts.append(("Ouvrir le fichier", lambda: open_file(files[0])))
            acts.append((f"Afficher dans {finder_name()}", lambda: reveal_in_finder(files[0])))
        elif files:
            acts.append((f"Afficher dans {finder_name()}", lambda: reveal_in_finder(files[0])))
        self.show_message("success", title, text, acts)

    def error(self, exc_or_text, title: str = "L'opération n'a pas pu aboutir"):
        message = getattr(exc_or_text, "message", None) or str(exc_or_text)
        details = getattr(exc_or_text, "details", "")
        acts = []
        if details:
            acts.append(("Détails techniques", lambda: QMessageBox.information(
                self, "Détails techniques", details[-4000:])))
        self.show_message("error", title, message, acts)

    def info(self, title: str, text: str = ""):
        self.show_message("info", title, text)


# ------------------------------------------------------------------ grille de pages

class PageGrid(QListWidget):
    """Miniatures des pages : sélection multiple, réorganisation par glisser,
    rotation et marquage visuel des pages à supprimer."""

    selectionChangedSignal = Signal()
    orderChanged = Signal()

    def __init__(self, reorderable: bool = False, thumb_size: int = 150, parent=None):
        super().__init__(parent)
        self.thumb_size = thumb_size
        self.setViewMode(QListWidget.IconMode)
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Snap if reorderable else QListWidget.Static)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setIconSize(QSize(thumb_size, thumb_size))
        self.setGridSize(QSize(thumb_size + 34, thumb_size + 48))
        self.setSpacing(6)
        self.setUniformItemSizes(True)
        self.setWordWrap(True)
        if reorderable:
            self.setDragDropMode(QAbstractItemView.InternalMove)
            self.setDefaultDropAction(Qt.MoveAction)
            self.model().rowsMoved.connect(lambda *a: (self._renumber(), self.orderChanged.emit()))
        else:
            self.setDragDropMode(QAbstractItemView.NoDragDrop)
        self.itemSelectionChanged.connect(self.selectionChangedSignal.emit)
        self._base: dict = {}  # indice d'origine -> QPixmap

    # Chaque élément porte : UserRole = indice d'origine ; UserRole+1 = rotation ; UserRole+2 = marqué
    def set_page_count(self, count: int):
        self.clear()
        self._base.clear()
        placeholder = QPixmap(int(self.thumb_size * 0.7), self.thumb_size)
        placeholder.fill(QColor("#FFFFFF"))
        for i in range(count):
            it = QListWidgetItem(QIcon(placeholder), f"Page {i + 1}")
            it.setData(Qt.UserRole, i)
            it.setData(Qt.UserRole + 1, 0)
            it.setData(Qt.UserRole + 2, False)
            it.setTextAlignment(Qt.AlignHCenter)
            self.addItem(it)

    def set_thumbnail(self, index: int, pixmap: QPixmap):
        self._base[index] = pixmap
        for row in range(self.count()):
            it = self.item(row)
            if it.data(Qt.UserRole) == index:
                self._update_icon(it)

    def _update_icon(self, it: QListWidgetItem):
        base = self._base.get(it.data(Qt.UserRole))
        if base is None:
            return
        rot = it.data(Qt.UserRole + 1) or 0
        px = base.transformed(QTransform().rotate(rot), Qt.SmoothTransformation) if rot else base
        # cadre + éventuelle croix rouge « à supprimer »
        canvas = QPixmap(px.size())
        canvas.fill(Qt.transparent)
        p = QPainter(canvas)
        p.drawPixmap(0, 0, px)
        p.setPen(QPen(QColor("#C9CEDA"), 2))
        p.drawRect(0, 0, px.width() - 1, px.height() - 1)
        if it.data(Qt.UserRole + 2):
            p.fillRect(canvas.rect(), QColor(214, 69, 69, 90))
            p.setPen(QPen(QColor(theme.ERROR), max(4, px.width() // 25)))
            p.drawLine(10, 10, px.width() - 10, px.height() - 10)
            p.drawLine(px.width() - 10, 10, 10, px.height() - 10)
        p.end()
        it.setIcon(QIcon(canvas))

    def _renumber(self):
        for row in range(self.count()):
            it = self.item(row)
            orig = it.data(Qt.UserRole)
            rot = it.data(Qt.UserRole + 1) or 0
            txt = f"Page {orig + 1}"
            if row != orig:
                txt += f"  → position {row + 1}"
            if rot:
                txt += f"  ↻{rot}°"
            if it.data(Qt.UserRole + 2):
                txt += "\nà supprimer"
            it.setText(txt)

    def selected_rows(self) -> List[int]:
        return sorted(self.row(i) for i in self.selectedItems())

    def selected_pages(self) -> List[int]:
        """Indices d'origine des pages sélectionnées, dans l'ordre affiché."""
        return [self.item(r).data(Qt.UserRole) for r in self.selected_rows()]

    def rotate_items(self, rows: Iterable[int], angle: int):
        for r in rows:
            it = self.item(r)
            it.setData(Qt.UserRole + 1, ((it.data(Qt.UserRole + 1) or 0) + angle) % 360)
            self._update_icon(it)
        self._renumber()
        self.orderChanged.emit()

    def toggle_mark(self, rows: Iterable[int], value: Optional[bool] = None):
        for r in rows:
            it = self.item(r)
            it.setData(Qt.UserRole + 2, (not it.data(Qt.UserRole + 2)) if value is None else value)
            self._update_icon(it)
        self._renumber()
        self.orderChanged.emit()

    def marked_pages(self) -> List[int]:
        return [self.item(r).data(Qt.UserRole) for r in range(self.count()) if self.item(r).data(Qt.UserRole + 2)]

    def page_specs(self, include_marked: bool = False) -> List[tuple]:
        """[(indice d'origine, rotation)] dans l'ordre affiché, sans les pages marquées."""
        out = []
        for r in range(self.count()):
            it = self.item(r)
            if it.data(Qt.UserRole + 2) and not include_marked:
                continue
            out.append((it.data(Qt.UserRole), it.data(Qt.UserRole + 1) or 0))
        return out

    def move_rows(self, rows: List[int], delta: int):
        if not rows:
            return
        if delta < 0 and rows[0] == 0 or delta > 0 and rows[-1] >= self.count() - 1:
            return
        order = rows if delta < 0 else list(reversed(rows))
        self.blockSignals(True)
        for r in order:
            it = self.takeItem(r)
            self.insertItem(r + delta, it)
        self.blockSignals(False)
        for r in rows:
            self.item(r + delta).setSelected(True)
        self._renumber()
        self.orderChanged.emit()

    def is_modified(self) -> bool:
        specs = self.page_specs(include_marked=True)
        return any(i != r or rot for r, (i, rot) in enumerate(specs)) or bool(self.marked_pages())
