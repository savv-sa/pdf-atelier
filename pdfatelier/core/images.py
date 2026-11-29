"""Conversion d'images (JPG, JPEG, PNG, WEBP) en PDF."""

from __future__ import annotations

import io
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence, Tuple

from PIL import Image, ImageOps, UnidentifiedImageError
from reportlab.lib.pagesizes import A3, A4, A5, LETTER, LEGAL
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from .errors import FichierInvalide, ParametreInvalide
from .fileio import IMAGE_EXTENSIONS, Progress, atomic_output, check_cancel, check_exists, no_progress

# Protection contre les « bombes de décompression » tout en acceptant de très grandes photos.
Image.MAX_IMAGE_PIXELS = 300_000_000

PAGE_FORMATS = {
    "A4": A4,
    "A3": A3,
    "A5": A5,
    "Lettre US": LETTER,
    "Légal US": LEGAL,
    "Taille de l'image": None,
}

MARGINS_MM = {"Aucune": 0, "Petite (10 mm)": 10, "Grande (20 mm)": 20}

MM = 72 / 25.4


@dataclass
class ImageLayout:
    page_format: str = "A4"
    orientation: str = "auto"      # "auto", "portrait", "paysage"
    fit: str = "ajuster"           # "ajuster", "remplir", "etirer", "taille-reelle"
    margin_mm: float = 10
    jpeg_quality: int = 92


def load_image(path: os.PathLike | str) -> Image.Image:
    p = check_exists(path)
    if p.suffix.lower() not in IMAGE_EXTENSIONS:
        raise FichierInvalide(f"« {p.name} » n'est pas une image JPG, PNG ou WEBP.")
    try:
        img = Image.open(p)
        img.load()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise FichierInvalide(f"L'image « {p.name} » est endommagée ou illisible.", details=str(exc)) from exc
    except Image.DecompressionBombError as exc:
        raise FichierInvalide(f"L'image « {p.name} » est beaucoup trop grande.", details=str(exc)) from exc
    img = ImageOps.exif_transpose(img)  # respecte l'orientation de l'appareil photo
    return img


def _prepare(img: Image.Image, quality: int) -> Tuple[ImageReader, int, int]:
    """Prépare l'image pour l'intégrer au PDF (JPEG pour les photos, PNG sinon)."""
    has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
    buf = io.BytesIO()
    if has_alpha:
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[-1])
        bg.save(buf, format="PNG", optimize=False)
    elif img.format == "PNG" or img.mode in ("1", "P", "L") and img.format != "JPEG":
        img.convert("RGB" if img.mode not in ("L", "1") else "L").save(buf, format="PNG")
    else:
        img.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    buf.seek(0)
    return ImageReader(buf), img.width, img.height


def _image_dpi(img: Image.Image) -> float:
    dpi = img.info.get("dpi")
    try:
        if dpi and float(dpi[0]) > 1:
            return float(dpi[0])
    except (TypeError, ValueError, IndexError):
        pass
    return 96.0


def compute_placement(img_w: float, img_h: float, page_w: float, page_h: float,
                      margin: float, fit: str) -> Tuple[float, float, float, float]:
    """Retourne (x, y, largeur, hauteur) de l'image sur la page, en points."""
    box_w, box_h = page_w - 2 * margin, page_h - 2 * margin
    if box_w <= 0 or box_h <= 0:
        raise ParametreInvalide("Les marges sont trop grandes pour ce format de page.")
    if fit == "etirer":
        w, h = box_w, box_h
    elif fit == "remplir":
        s = max(box_w / img_w, box_h / img_h)
        w, h = img_w * s, img_h * s
    elif fit == "taille-reelle":
        w, h = img_w, img_h
        if w > box_w or h > box_h:  # trop grande : on réduit pour ne rien perdre
            s = min(box_w / w, box_h / h)
            w, h = w * s, h * s
    else:  # ajuster
        s = min(box_w / img_w, box_h / img_h)
        w, h = img_w * s, img_h * s
    x = (page_w - w) / 2
    y = (page_h - h) / 2
    return x, y, w, h


def images_to_pdf(images: Sequence[os.PathLike | str], output: os.PathLike | str,
                  layout: ImageLayout = ImageLayout(), progress: Progress = no_progress) -> Path:
    if not images:
        raise ParametreInvalide("Ajoutez au moins une image.")
    if layout.page_format not in PAGE_FORMATS:
        raise ParametreInvalide(f"Format de page inconnu : {layout.page_format}")
    n = len(images)
    with atomic_output(output, images) as tmp:
        c = canvas.Canvas(str(tmp), pageCompression=1)
        c.setTitle(Path(output).stem)
        c.setCreator("PDF Atelier")
        for k, path in enumerate(images):
            check_cancel(progress, k / (n + 1), f"Image {k + 1}/{n} : {Path(path).name}")
            img = load_image(path)
            reader, iw, ih = _prepare(img, layout.jpeg_quality)
            dpi = _image_dpi(img)
            nat_w, nat_h = iw * 72 / dpi, ih * 72 / dpi  # taille « réelle » en points
            base = PAGE_FORMATS[layout.page_format]
            if base is None:  # page à la taille de l'image
                margin = layout.margin_mm * MM
                page_w, page_h = nat_w + 2 * margin, nat_h + 2 * margin
            else:
                pw, ph = base
                landscape_img = iw > ih
                if layout.orientation == "paysage" or (layout.orientation == "auto" and landscape_img):
                    page_w, page_h = max(pw, ph), min(pw, ph)
                else:
                    page_w, page_h = min(pw, ph), max(pw, ph)
                margin = layout.margin_mm * MM
            c.setPageSize((page_w, page_h))
            x, y, w, h = compute_placement(nat_w if layout.fit == "taille-reelle" else iw,
                                           nat_h if layout.fit == "taille-reelle" else ih,
                                           page_w, page_h, margin, layout.fit)
            if layout.fit == "remplir":
                # on découpe ce qui dépasse de la zone utile
                c.saveState()
                p = c.beginPath()
                p.rect(margin, margin, page_w - 2 * margin, page_h - 2 * margin)
                c.clipPath(p, stroke=0, fill=0)
                c.drawImage(reader, x, y, w, h)
                c.restoreState()
            else:
                c.drawImage(reader, x, y, w, h)
            c.showPage()
            img.close()
        check_cancel(progress, n / (n + 1), "Enregistrement du PDF…")
        c.save()
    progress(1.0, "PDF créé")
    return Path(output)
