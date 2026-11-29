"""Compression des PDF : ré-encodage des images et optimisation de la structure."""

from __future__ import annotations

import io
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pikepdf
from PIL import Image

from .errors import FichierInvalide, FichierProtege, MotDePasseIncorrect
from .fileio import Progress, atomic_output, check_cancel, check_exists, is_pdf_file, no_progress


@dataclass(frozen=True)
class CompressionLevel:
    label: str
    description: str
    max_dpi: int
    jpeg_quality: int
    grayscale: bool = False


LEVELS = {
    "legere": CompressionLevel("Légère", "Qualité maximale, réduction modérée", 220, 85),
    "recommandee": CompressionLevel("Recommandée", "Bon équilibre entre taille et qualité", 150, 72),
    "forte": CompressionLevel("Forte", "Fichier le plus léger, qualité suffisante pour l'écran", 100, 55),
}


@dataclass
class CompressionResult:
    output: Path
    size_before: int
    size_after: int
    images_processed: int

    @property
    def saved_ratio(self) -> float:
        if self.size_before <= 0:
            return 0.0
        return 1 - self.size_after / self.size_before


def open_pikepdf(path, password: Optional[str] = None) -> pikepdf.Pdf:
    p = check_exists(path)
    if not is_pdf_file(p):
        raise FichierInvalide(f"« {p.name} » n'est pas un fichier PDF valide.")
    try:
        return pikepdf.open(str(p), password=password or "")
    except pikepdf.PasswordError as exc:
        if password:
            raise MotDePasseIncorrect(f"Le mot de passe de « {p.name} » est incorrect.") from exc
        raise FichierProtege(f"« {p.name} » est protégé par un mot de passe.") from exc
    except pikepdf.PdfError as exc:
        raise FichierInvalide(f"Le fichier « {p.name} » est endommagé et ne peut pas être lu.",
                              details=str(exc)) from exc


def _max_page_side(pdf: pikepdf.Pdf) -> float:
    m = 0.0
    for page in pdf.pages:
        try:
            box = page.mediabox
            m = max(m, abs(float(box[2]) - float(box[0])), abs(float(box[3]) - float(box[1])))
        except Exception:
            continue
    return m or 842.0


def _recompress_image(obj: pikepdf.Stream, level: CompressionLevel, max_px: int) -> bool:
    """Ré-encode une image en JPEG si cela réduit sa taille. Retourne True si modifiée."""
    if obj.get("/ImageMask", False):
        return False
    if int(obj.get("/BitsPerComponent", 8)) != 8:
        return False
    filt = obj.get("/Filter")
    filters = [str(f) for f in filt] if isinstance(filt, pikepdf.Array) else ([str(filt)] if filt else [])
    if any(f in ("/JBIG2Decode", "/CCITTFaxDecode", "/JPXDecode") for f in filters):
        return False
    try:
        pim = pikepdf.PdfImage(obj)
        if pim.colorspace not in ("/DeviceRGB", "/DeviceGray", "/ICCBased", "/Indexed"):
            return False
        img = pim.as_pil_image()
    except Exception:
        return False  # image exotique : on la laisse intacte
    if img.mode not in ("RGB", "L"):
        try:
            img = img.convert("RGB")
        except Exception:
            return False
    w, h = img.size
    if max(w, h) > max_px:
        scale = max_px / max(w, h)
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    if level.grayscale and img.mode != "L":
        img = img.convert("L")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=level.jpeg_quality, optimize=True)
    data = buf.getvalue()
    original_len = len(obj.read_raw_bytes())
    if len(data) >= original_len * 0.95:
        return False
    obj.write(data, filter=pikepdf.Name.DCTDecode)
    obj.Width, obj.Height = img.size
    obj.ColorSpace = pikepdf.Name.DeviceGray if img.mode == "L" else pikepdf.Name.DeviceRGB
    obj.BitsPerComponent = 8
    for key in ("/DecodeParms", "/Decode", "/SMaskInData"):
        if key in obj:
            del obj[key]
    return True


def compress_pdf(source, output, level: str = "recommandee", password: Optional[str] = None,
                 progress: Progress = no_progress) -> CompressionResult:
    if level not in LEVELS:
        raise ValueError(level)
    lv = LEVELS[level]
    size_before = os.path.getsize(check_exists(source))
    pdf = open_pikepdf(source, password)
    processed = 0
    try:
        max_px = int(_max_page_side(pdf) / 72 * lv.max_dpi)
        seen = set()
        images = []
        for page in pdf.pages:
            getter = getattr(page, "get_images", None)
            found = getter() if getter else page.images
            for _name, raw in found.items():
                key = raw.objgen
                if key in seen or key == (0, 0):
                    continue
                seen.add(key)
                images.append(raw)
        n = len(images)
        for k, raw in enumerate(images):
            check_cancel(progress, 0.85 * k / max(1, n), f"Optimisation des images ({k + 1}/{n})")
            if _recompress_image(raw, lv, max_px):
                processed += 1
        check_cancel(progress, 0.9, "Optimisation de la structure du fichier…")
        try:
            pdf.remove_unreferenced_resources()
        except Exception:
            pass
        with atomic_output(output, [source]) as tmp:
            pdf.save(str(tmp), compress_streams=True, recompress_flate=True,
                     object_stream_mode=pikepdf.ObjectStreamMode.generate,
                     stream_decode_level=pikepdf.StreamDecodeLevel.generalized,
                     linearize=False)
            after = os.path.getsize(tmp)
            if after >= size_before:
                # aucun gain : on garde une copie fidèle de l'original
                import shutil
                shutil.copyfile(check_exists(source), tmp)
                after = size_before
    finally:
        pdf.close()
    progress(1.0, "Compression terminée")
    return CompressionResult(Path(output), size_before, after, processed)


