"""Fusion de plusieurs PDF en un seul."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Optional, Sequence

import pypdf

from .errors import ParametreInvalide
from .fileio import Progress, atomic_output, check_cancel, no_progress, open_pdf


def merge_pdfs(inputs: Sequence[os.PathLike | str], output: os.PathLike | str,
               progress: Progress = no_progress,
               passwords: Optional[Dict[str, str]] = None) -> Path:
    """Fusionne `inputs` dans l'ordre donné et écrit `output`."""
    if len(inputs) < 2:
        raise ParametreInvalide("Ajoutez au moins deux fichiers PDF à fusionner.")
    passwords = passwords or {}
    writer = pypdf.PdfWriter()
    total = len(inputs)
    for i, path in enumerate(inputs):
        check_cancel(progress, i / (total + 1), f"Ajout de « {Path(path).name} » ({i + 1}/{total})")
        reader = open_pdf(path, passwords.get(str(path)))
        writer.append(reader, outline_item=Path(path).stem)
    check_cancel(progress, total / (total + 1), "Enregistrement du fichier fusionné…")
    with atomic_output(output, inputs) as tmp:
        with open(tmp, "wb") as fh:
            writer.write(fh)
    progress(1.0, "Fusion terminée")
    return Path(output)
