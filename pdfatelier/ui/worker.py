"""Exécution des opérations longues en arrière-plan : l'interface reste fluide,
la progression s'affiche, et l'utilisateur peut annuler."""

from __future__ import annotations

import threading
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from ..core.errors import OperationAnnulee, PdfAtelierError


class _Signals(QObject):
    progress = Signal(float, str)
    finished = Signal(object)
    failed = Signal(object)          # PdfAtelierError ou Exception
    done = Signal()


class Task(QRunnable):
    """Lance `fn(progress=callback)` dans un fil d'exécution séparé."""

    def __init__(self, fn: Callable[..., Any]):
        super().__init__()
        self.fn = fn
        self.signals = _Signals()
        self._cancel = threading.Event()
        self.setAutoDelete(False)

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def _progress(self, fraction: float, message: str = "") -> None:
        if self._cancel.is_set():
            raise OperationAnnulee()
        self.signals.progress.emit(float(fraction), message or "")

    def run(self) -> None:  # exécuté dans le fil secondaire
        try:
            result = self.fn(progress=self._progress)
        except PdfAtelierError as exc:
            self.signals.failed.emit(exc)
        except MemoryError:
            self.signals.failed.emit(PdfAtelierError(
                "Mémoire insuffisante pour traiter ce document. Fermez d'autres applications "
                "ou traitez le document en plusieurs parties."))
        except Exception as exc:  # erreur inattendue : message clair + détails techniques
            err = PdfAtelierError(
                "Une erreur inattendue est survenue. Votre fichier d'origine n'a pas été modifié.",
                details="".join(traceback.format_exception(exc)))
            self.signals.failed.emit(err)
        else:
            self.signals.finished.emit(result)
        finally:
            self.signals.done.emit()


_running: set = set()


def start(task: Task) -> Task:
    _running.add(task)
    task.signals.done.connect(lambda: _running.discard(task))
    QThreadPool.globalInstance().start(task)
    return task


def wait_all(timeout_ms: int = 30000) -> bool:
    return QThreadPool.globalInstance().waitForDone(timeout_ms)
