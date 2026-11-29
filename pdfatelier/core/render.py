"""Affichage des pages (miniatures, aperçu) et export PDF -> images, via PDFium.

PDFium n'étant pas « thread-safe », tous les accès passent par un verrou unique.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import List, Optional, Sequence

import pypdfium2 as pdfium
from PIL import Image

from .errors import FichierInvalide, FichierProtege, MotDePasseIncorrect, ParametreInvalide
from .fileio import Progress, atomic_output, check_cancel, check_exists, no_progress, unique_path

PDFIUM_LOCK = threading.RLock()


def open_document(path: os.PathLike | str, password: Optional[str] = None) -> pdfium.PdfDocument:
    p = check_exists(path)
    with PDFIUM_LOCK:
        try:
            return pdfium.PdfDocument(str(p), password=password)
        except pdfium.PdfiumError as exc:
            msg = str(exc).lower()
            if "password" in msg:
                if password:
                    raise MotDePasseIncorrect(f"Le mot de passe de « {p.name} » est incorrect.") from exc
                raise FichierProtege(f"« {p.name} » est protégé par un mot de passe.") from exc
            raise FichierInvalide(f"Le fichier « {p.name} » est endommagé ou n'est pas un PDF.",
                                  details=str(exc)) from exc


def render_page(path, index: int, dpi: float = 72, password: Optional[str] = None,
                max_size: Optional[int] = None) -> Image.Image:
    """Rend une page en image PIL (RGB). `max_size` limite le plus grand côté en pixels."""
    with PDFIUM_LOCK:
        doc = open_document(path, password)
        try:
            if not (0 <= index < len(doc)):
                raise ParametreInvalide(f"La page {index + 1} n'existe pas.")
            page = doc[index]
            w, h = page.get_size()
            scale = dpi / 72
            if max_size:
                scale = min(scale, max_size / max(w, h, 1))
            bitmap = page.render(scale=scale, may_draw_forms=True)
            img = bitmap.to_pil().convert("RGB")
            page.close()
            return img
        finally:
            doc.close()


def render_thumbnails(path, max_size: int = 220, password: Optional[str] = None,
                      indices: Optional[Sequence[int]] = None, progress: Progress = no_progress):
    """Génère (indice, image) pour chaque page demandée. Générateur : affichage progressif."""
    with PDFIUM_LOCK:
        doc = open_document(path, password)
        count = len(doc)
    try:
        wanted = list(range(count)) if indices is None else list(indices)
        for k, i in enumerate(wanted):
            check_cancel(progress, k / max(1, len(wanted)), f"Miniature {k + 1}/{len(wanted)}")
            with PDFIUM_LOCK:
                page = doc[i]
                w, h = page.get_size()
                scale = max_size / max(w, h, 1)
                img = page.render(scale=scale).to_pil().convert("RGB")
                page.close()
            yield i, img
    finally:
        with PDFIUM_LOCK:
            doc.close()


def page_text(path, index: int, password: Optional[str] = None) -> str:
    with PDFIUM_LOCK:
        doc = open_document(path, password)
        try:
            page = doc[index]
            tp = page.get_textpage()
            txt = tp.get_text_range()
            tp.close()
            page.close()
            return txt
        finally:
            doc.close()


def document_text(path, password: Optional[str] = None) -> List[str]:
    with PDFIUM_LOCK:
        doc = open_document(path, password)
        try:
            out = []
            for i in range(len(doc)):
                page = doc[i]
                tp = page.get_textpage()
                out.append(tp.get_text_range())
                tp.close()
                page.close()
            return out
        finally:
            doc.close()


def pdf_to_images(source, output_dir, fmt: str = "png", dpi: int = 150, quality: int = 90,
                  indices: Optional[Sequence[int]] = None, password: Optional[str] = None,
                  progress: Progress = no_progress) -> List[Path]:
    """Exporte les pages en images JPG ou PNG. Retourne les fichiers créés."""
    fmt = fmt.lower()
    if fmt not in ("png", "jpg", "jpeg"):
        raise ParametreInvalide("Format d'image non pris en charge (JPG ou PNG).")
    if not (36 <= dpi <= 600):
        raise ParametreInvalide("La résolution doit être comprise entre 36 et 600 DPI.")
    if not (10 <= quality <= 100):
        raise ParametreInvalide("La qualité doit être comprise entre 10 et 100.")
    out_dir = Path(output_dir)
    if not out_dir.is_dir():
        raise ParametreInvalide(f"Le dossier « {out_dir} » n'existe pas.")
    ext = ".png" if fmt == "png" else ".jpg"
    with PDFIUM_LOCK:
        doc = open_document(source, password)
        count = len(doc)
    base = Path(source).stem
    created: List[Path] = []
    try:
        wanted = list(range(count)) if indices is None else list(indices)
        if not wanted:
            raise ParametreInvalide("Sélectionnez au moins une page à exporter.")
        width = len(str(count))
        for k, i in enumerate(wanted):
            if not (0 <= i < count):
                raise ParametreInvalide(f"La page {i + 1} n'existe pas.")
            check_cancel(progress, k / len(wanted), f"Export de la page {i + 1} ({k + 1}/{len(wanted)})")
            with PDFIUM_LOCK:
                page = doc[i]
                img = page.render(scale=dpi / 72).to_pil().convert("RGB")
                page.close()
            target = unique_path(out_dir / f"{base} - page {str(i + 1).zfill(width)}{ext}")
            with atomic_output(target, [source]) as tmp:
                if ext == ".png":
                    img.save(tmp, format="PNG", dpi=(dpi, dpi), optimize=False)
                else:
                    img.save(tmp, format="JPEG", quality=quality, dpi=(dpi, dpi), optimize=True)
            created.append(target)
            img.close()
    finally:
        with PDFIUM_LOCK:
            doc.close()
    progress(1.0, "Export terminé")
    return created
