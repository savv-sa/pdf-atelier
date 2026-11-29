"""Reconnaissance de texte (OCR) sur les PDF scannés et les images.

Deux moteurs, tous deux 100 % locaux et gratuits :
* **Apple Vision** (intégré à macOS 11 et plus) : utilisé en priorité sur Mac ;
* **Tesseract** : utilisé s'il est installé (ex. `brew install tesseract tesseract-lang`).

Le texte reconnu est ajouté au PDF sous forme de calque invisible placé
exactement sur les mots : le document garde son apparence, mais devient
consultable (recherche) et le texte peut être sélectionné et copié.
"""

from __future__ import annotations

import io
import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import pypdf
from pypdf import Transformation
from PIL import Image
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from .errors import OutilIndisponible, ParametreInvalide
from .fileio import Progress, atomic_output, check_cancel, no_progress, open_pdf
from .images import ImageLayout, images_to_pdf
from .overlay import display_to_user_matrix, displayed_size, font_name
from .render import PDFIUM_LOCK, open_document

# Langues proposées : code interne -> (libellé, code Tesseract, code Apple Vision)
LANGUAGES: Dict[str, Tuple[str, str, str]] = {
    "fr": ("Français", "fra", "fr-FR"),
    "en": ("Anglais", "eng", "en-US"),
    "de": ("Allemand", "deu", "de-DE"),
    "es": ("Espagnol", "spa", "es-ES"),
    "it": ("Italien", "ita", "it-IT"),
    "pt": ("Portugais", "por", "pt-BR"),
}


@dataclass
class Word:
    text: str
    x: float  # pixels, origine en haut à gauche
    y: float
    w: float
    h: float


@dataclass
class OcrResult:
    output: Optional[Path]
    text_by_page: List[str]
    pages_ocr: int
    pages_skipped: int
    engine: str

    @property
    def full_text(self) -> str:
        parts = []
        for i, t in enumerate(self.text_by_page):
            parts.append(f"——— Page {i + 1} ———\n{t.strip()}")
        return "\n\n".join(parts)


# --------------------------------------------------------------------------- moteurs

def find_tesseract() -> Optional[str]:
    candidates = [os.environ.get("PDFATELIER_TESSERACT")]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(os.path.join(base, "tesseract", "bin", "tesseract"))
    candidates += ["/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract", shutil.which("tesseract")]
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def tesseract_languages() -> List[str]:
    exe = find_tesseract()
    if not exe:
        return []
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = exe
    try:
        return list(pytesseract.get_languages(config=""))
    except Exception:
        return []


def vision_available() -> bool:
    if sys.platform != "darwin":
        return False
    try:
        import Vision  # noqa: F401  (pyobjc-framework-Vision)
        return True
    except Exception:
        return False


def available_engines() -> List[str]:
    engines = []
    if vision_available():
        engines.append("vision")
    if find_tesseract():
        engines.append("tesseract")
    return engines


def engine_label(engine: str) -> str:
    return {"vision": "Apple Vision (intégré à macOS)", "tesseract": "Tesseract"}.get(engine, engine)


def _ocr_tesseract(img: Image.Image, langs: Sequence[str]) -> Tuple[List[Word], str]:
    import pytesseract
    exe = find_tesseract()
    if not exe:
        raise OutilIndisponible("Le moteur OCR Tesseract n'est pas installé.")
    pytesseract.pytesseract.tesseract_cmd = exe
    installed = set(tesseract_languages())
    codes = [LANGUAGES[l][1] for l in langs if LANGUAGES[l][1] in installed]
    if not codes:
        missing = ", ".join(LANGUAGES[l][0] for l in langs)
        raise OutilIndisponible(f"La langue demandée ({missing}) n'est pas installée pour Tesseract.")
    data = pytesseract.image_to_data(img, lang="+".join(codes), config="--psm 3",
                                     output_type=pytesseract.Output.DICT)
    words = []
    for i, txt in enumerate(data["text"]):
        txt = (txt or "").strip()
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1
        if txt and conf >= 0:
            words.append(Word(txt, data["left"][i], data["top"][i], data["width"][i], data["height"][i]))
    # Remet les sauts de ligne pour le texte copié
    words_lines = []
    last_key = None
    for i, txt in enumerate(data["text"]):
        if (txt or "").strip():
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            words_lines.append((key != last_key and last_key is not None, txt.strip()))
            last_key = key
    text = "".join(("\n" if nl else (" " if k else "")) + t for k, (nl, t) in enumerate(words_lines))
    return words, text


def _ocr_vision(img: Image.Image, langs: Sequence[str]) -> Tuple[List[Word], str]:  # pragma: no cover - macOS uniquement
    import Vision
    from Foundation import NSData
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()
    data = NSData.dataWithBytes_length_(raw, len(raw))
    handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, None)
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    req.setUsesLanguageCorrection_(True)
    req.setRecognitionLanguages_([LANGUAGES[l][2] for l in langs])
    ok, err = handler.performRequests_error_([req], None)
    if not ok:
        raise OutilIndisponible(f"La reconnaissance de texte de macOS a échoué : {err}")
    W, H = img.size
    words: List[Word] = []
    lines: List[str] = []
    results = list(req.results() or [])
    # ordre de lecture : de haut en bas, puis de gauche à droite
    results.sort(key=lambda o: (-round(o.boundingBox().origin.y, 2), o.boundingBox().origin.x))
    for obs in results:
        cands = obs.topCandidates_(1)
        if not cands:
            continue
        text = str(cands[0].string())
        bb = obs.boundingBox()
        x = bb.origin.x * W
        y = (1 - bb.origin.y - bb.size.height) * H
        words.append(Word(text, x, y, bb.size.width * W, bb.size.height * H))
        lines.append(text)
    return words, "\n".join(lines)


def recognize_image(img: Image.Image, langs: Sequence[str], engine: str) -> Tuple[List[Word], str]:
    if engine == "vision":
        return _ocr_vision(img, langs)
    if engine == "tesseract":
        return _ocr_tesseract(img, langs)
    raise OutilIndisponible("Aucun moteur de reconnaissance de texte n'est disponible.")


# --------------------------------------------------------------------------- calque texte

def _text_layer(words: List[Word], img_w: int, img_h: int, W: float, H: float) -> pypdf.PageObject:
    sx, sy = W / img_w, H / img_h
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    for wd in words:
        if wd.w <= 0 or wd.h <= 0:
            continue
        fname = font_name("Helvetica", text=wd.text)
        size = max(1.0, wd.h * sy * 0.85)
        tw = pdfmetrics.stringWidth(wd.text, fname, size)
        t = c.beginText()
        t.setTextRenderMode(3)  # texte invisible mais sélectionnable
        t.setFont(fname, size)
        if tw > 0:
            t.setHorizScale(100.0 * (wd.w * sx) / tw)
        baseline = H - (wd.y + wd.h) * sy + wd.h * sy * 0.18
        t.setTextOrigin(wd.x * sx, baseline)
        t.textOut(wd.text)
        c.drawText(t)
    c.showPage()
    c.save()
    buf.seek(0)
    return pypdf.PdfReader(buf).pages[0]


def ocr_pdf(source, output, langs: Sequence[str] = ("fr",), engine: Optional[str] = None,
            dpi: int = 300, skip_text_pages: bool = True, password: Optional[str] = None,
            progress: Progress = no_progress) -> OcrResult:
    """Rend chaque page consultable. Les pages qui contiennent déjà du texte sont
    conservées telles quelles si `skip_text_pages` est vrai."""
    if not langs:
        raise ParametreInvalide("Choisissez au moins une langue.")
    for l in langs:
        if l not in LANGUAGES:
            raise ParametreInvalide(f"Langue inconnue : {l}")
    engines = available_engines()
    if engine is None:
        if not engines:
            raise OutilIndisponible(
                "Aucun moteur de reconnaissance de texte n'est disponible sur cet ordinateur. "
                "Sur Mac, la reconnaissance intégrée nécessite macOS 11 ou plus récent.")
        engine = engines[0]
    elif engine not in engines:
        raise OutilIndisponible(f"Le moteur « {engine_label(engine)} » n'est pas disponible.")

    reader = open_pdf(source, password)
    writer = pypdf.PdfWriter(clone_from=reader)
    with PDFIUM_LOCK:
        doc = open_document(source, password)
    texts: List[str] = []
    done = skipped = 0
    n = len(writer.pages)
    try:
        for i in range(n):
            check_cancel(progress, i / (n + 1), f"Reconnaissance du texte : page {i + 1}/{n}")
            with PDFIUM_LOCK:
                page = doc[i]
                tp = page.get_textpage()
                existing = tp.get_text_range()
                tp.close()
            if skip_text_pages and len(existing.strip()) >= 3:
                texts.append(existing)
                skipped += 1
                with PDFIUM_LOCK:
                    page.close()
                continue
            with PDFIUM_LOCK:
                img = page.render(scale=dpi / 72).to_pil().convert("RGB")
                page.close()
            words, text = recognize_image(img, langs, engine)
            texts.append(text)
            wpage = writer.pages[i]
            W, H, _ = displayed_size(wpage)
            if words:
                layer = _text_layer(words, img.width, img.height, W, H)
                wpage.merge_transformed_page(layer, Transformation(display_to_user_matrix(wpage)), over=True)
            done += 1
            img.close()
    finally:
        with PDFIUM_LOCK:
            doc.close()
    out_path = None
    if output is not None:
        check_cancel(progress, n / (n + 1), "Enregistrement du PDF consultable…")
        with atomic_output(output, [source]) as tmp:
            with open(tmp, "wb") as fh:
                writer.write(fh)
        out_path = Path(output)
    progress(1.0, "Reconnaissance terminée")
    return OcrResult(out_path, texts, done, skipped, engine)


def ocr_images(images: Sequence[os.PathLike | str], output, langs: Sequence[str] = ("fr",),
               engine: Optional[str] = None, progress: Progress = no_progress) -> OcrResult:
    """Images -> PDF consultable (une page par image, à la taille de l'image)."""
    import tempfile
    with tempfile.TemporaryDirectory(prefix="pdfatelier-ocr-") as d:
        tmp_pdf = Path(d) / "images.pdf"
        images_to_pdf(images, tmp_pdf, ImageLayout(page_format="Taille de l'image", margin_mm=0,
                                                   fit="ajuster", jpeg_quality=95),
                      progress=lambda f, m: progress(f * 0.2, m))
        return ocr_pdf(tmp_pdf, output, langs, engine, skip_text_pages=False,
                       progress=lambda f, m: progress(0.2 + f * 0.8, m))
