"""Accès aux ressources embarquées (polices, icônes), y compris dans l'application empaquetée."""

from __future__ import annotations

import sys
from pathlib import Path


def resource_dir() -> Path:
    base = getattr(sys, "_MEIPASS", None)  # application construite avec PyInstaller
    if base:
        return Path(base) / "pdfatelier" / "resources"
    return Path(__file__).resolve().parent


def resource_path(*parts: str) -> Path:
    return resource_dir().joinpath(*parts)
