"""Base commune à tous les outils : en-tête, zone de travail, barre d'action,
progression, messages, choix de l'emplacement de sortie, mots de passe."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QScrollArea, QVBoxLayout, QWidget)

from .. import icons, theme, worker
from ..settings import last_dir, remember_dir
from ..widgets import Banner, ProgressPanel, button, label
from ...core import fileio
from ...core.errors import FichierProtege, MotDePasseIncorrect, OperationAnnulee, PdfAtelierError


class ToolPage(QWidget):
    """Page d'outil. Sous-classes : définir TOOL_ID, TITLE, DESCRIPTION, ICON, CATEGORY,
    construire leur interface dans `build(body)` et accepter des fichiers dans `load_files`."""

    TOOL_ID = ""
    TITLE = ""
    DESCRIPTION = ""
    ICON = "file"
    CATEGORY = "organiser"
    ACCEPTS: tuple = (".pdf",)       # extensions acceptées en glisser-déposer depuis l'accueil
    KEYWORDS = ""

    busyChanged = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.passwords: Dict[str, str] = {}
        self.task: Optional[worker.Task] = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget()
        inner.setObjectName("Content")
        scroll.setWidget(inner)
        self.scroll = scroll
        self.root = QVBoxLayout(inner)
        self.root.setContentsMargins(32, 26, 32, 20)
        self.root.setSpacing(14)

        head = QHBoxLayout()
        ic = QLabel()
        color = theme.CATEGORY_COLORS.get(self.CATEGORY, theme.ACCENT)
        ic.setPixmap(icons.pixmap(self.ICON, color, 34))
        ic.setFixedSize(52, 52)
        ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet(f"background: {theme.soft(color)}; border-radius: 12px;")
        head.addWidget(ic)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label(self.TITLE, "PageTitle"))
        col.addWidget(label(self.DESCRIPTION, "PageSubtitle", wrap=True))
        head.addLayout(col, 1)
        self.root.addLayout(head)

        self.banner = Banner()
        self.root.addWidget(self.banner)

        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        self.root.addLayout(self.body, 1)

        self.progress = ProgressPanel()
        self.progress.cancelRequested.connect(self.cancel_task)
        outer.addWidget(scroll, 1)

        bottom = QWidget()
        bottom.setObjectName("BottomBar")
        bottom.setAttribute(Qt.WA_StyledBackground, True)
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(32, 10, 32, 12)
        bl.addWidget(self.progress)
        self.action_bar = QHBoxLayout()
        self.status = label("", "Muted", wrap=True)
        self.action_bar.addWidget(self.status, 1)
        bl.addLayout(self.action_bar)
        self.bottom = bottom
        outer.addWidget(bottom)
        self.build(self.body)

    # ---------------------------------------------------------------- à surcharger
    def build(self, body: QVBoxLayout) -> None:  # pragma: no cover
        raise NotImplementedError

    def load_files(self, files: List[str]) -> None:
        """Fichiers déposés sur l'accueil ou via le menu « Ouvrir »."""

    def reset(self) -> None:
        """Remet l'outil à zéro (appelé au retour à l'accueil si rien n'est en cours)."""

    # ---------------------------------------------------------------- actions
    def add_primary(self, text: str, icon_name: str, callback: Callable) -> "QPushButton":
        b = button(text, icon_name, primary=True)
        b.clicked.connect(callback)
        self.action_bar.addWidget(b)
        return b

    def is_busy(self) -> bool:
        return self.task is not None

    def run(self, fn: Callable, on_success: Callable, start_message: str = "Traitement en cours…"):
        """Lance `fn(progress)` en arrière-plan ; `on_success(result)` à la fin."""
        if self.task is not None:
            return
        self.banner.hide()
        self.progress.start(start_message)
        self.setCursor(Qt.BusyCursor)
        self._set_inputs_enabled(False)
        task = worker.Task(fn)
        task.signals.progress.connect(self.progress.update)
        task.signals.finished.connect(lambda res: self._finish(on_success, res))
        task.signals.failed.connect(self._fail)
        task.signals.done.connect(self._done)
        self.task = task
        self.busyChanged.emit(True)
        worker.start(task)

    def cancel_task(self):
        if self.task:
            self.task.cancel()

    def _finish(self, on_success, result):
        try:
            on_success(result)
        except PdfAtelierError as exc:
            self.banner.error(exc)

    def _fail(self, exc):
        if isinstance(exc, OperationAnnulee):
            self.banner.info("Opération annulée", "Aucun fichier n'a été créé. Vos documents sont intacts.")
        else:
            self.banner.error(exc)

    def _done(self):
        self.task = None
        self.progress.stop()
        self.unsetCursor()
        self._set_inputs_enabled(True)
        self.busyChanged.emit(False)
        self.scroll.verticalScrollBar().setValue(0)

    def _set_inputs_enabled(self, on: bool):
        for i in range(self.action_bar.count()):
            w = self.action_bar.itemAt(i).widget()
            if w is not None and w is not self.status:
                w.setEnabled(on)
        self.scroll.widget().setEnabled(on)
        if on:
            self.refresh_state()

    def refresh_state(self):
        """Met à jour l'état des boutons (surcharge facultative)."""

    # ---------------------------------------------------------------- fichiers
    def ask_save(self, suggested: Path, filter_: str = "Document PDF (*.pdf)",
                 title: str = "Enregistrer le résultat sous…") -> Optional[Path]:
        start = str(suggested if suggested.parent.exists() else Path(last_dir()) / suggested.name)
        path, _ = QFileDialog.getSaveFileName(self, title, start, filter_)
        if not path:
            return None
        p = Path(path)
        ext = filter_.split("*")[-1].rstrip(")").strip() if "*" in filter_ else ""
        if ext and p.suffix.lower() != ext.lower():
            p = p.with_name(p.name + ext)
        remember_dir(str(p))
        return p

    def ask_folder(self, start: Optional[str] = None, title: str = "Choisir le dossier de destination") -> Optional[Path]:
        d = QFileDialog.getExistingDirectory(self, title, start or last_dir())
        if not d:
            return None
        remember_dir(d)
        return Path(d)

    def ensure_readable(self, path: str) -> bool:
        """Vérifie qu'un PDF peut être lu ; demande le mot de passe s'il est protégé.
        Retourne False (et affiche l'erreur) si le fichier est inutilisable."""
        try:
            fileio.open_pdf(path, self.passwords.get(path))
            return True
        except FichierProtege:
            pass
        except PdfAtelierError as exc:
            self.banner.error(exc, "Ce fichier ne peut pas être utilisé")
            return False
        name = Path(path).name
        for attempt in range(3):
            pwd, ok = QInputDialog.getText(
                self, "Document protégé",
                f"« {name} » est protégé par un mot de passe.\nSaisissez-le pour l'utiliser :"
                + ("\n\nMot de passe incorrect, réessayez." if attempt else ""),
                QLineEdit.Password)
            if not ok:
                self.banner.info("Fichier ignoré", f"« {name} » n'a pas été ajouté (mot de passe non fourni).")
                return False
            try:
                fileio.open_pdf(path, pwd)
                self.passwords[path] = pwd
                return True
            except MotDePasseIncorrect:
                continue
            except PdfAtelierError as exc:
                self.banner.error(exc)
                return False
        self.banner.error("Mot de passe incorrect.", "Fichier non ajouté")
        return False

    def confirm(self, title: str, text: str, ok_text: str = "Confirmer") -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(title)
        box.setText(title)
        box.setInformativeText(text)
        ok = box.addButton(ok_text, QMessageBox.AcceptRole)
        box.addButton("Annuler", QMessageBox.RejectRole)
        box.setDefaultButton(ok)
        box.exec()
        return box.clickedButton() is ok
