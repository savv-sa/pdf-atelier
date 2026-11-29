"""Préférences locales (dernier dossier utilisé, etc.). Aucune donnée n'est envoyée."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths


def settings() -> QSettings:
    return QSettings()


def last_dir() -> str:
    d = settings().value("last_dir", "")
    if d and os.path.isdir(d):
        return d
    docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation)
    return docs or str(Path.home())


def remember_dir(path: str) -> None:
    p = Path(path)
    settings().setValue("last_dir", str(p if p.is_dir() else p.parent))


def app_data_dir() -> Path:
    d = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation) or Path.home() / ".pdfatelier")
    d.mkdir(parents=True, exist_ok=True)
    return d


def signatures_dir() -> Path:
    d = app_data_dir() / "signatures"
    d.mkdir(parents=True, exist_ok=True)
    return d
