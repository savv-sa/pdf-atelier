"""Ajout d'éléments sur les pages : texte, dates, cases cochées, zones de texte,
signatures/images, surlignage, formes, flèches, dessin libre et commentaires.

Les coordonnées des éléments sont exprimées en points (1/72 de pouce) dans le
repère de la page *telle qu'elle s'affiche* : origine en haut à gauche, axe Y
vers le bas. Le module se charge de la conversion vers le repère PDF, y compris
pour les pages pivotées.
"""

from __future__ import annotations

import io
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import pypdf
from pypdf import Transformation
from pypdf.annotations import Text as TextAnnotation
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from ..resources import resource_path
from .errors import FichierInvalide, ParametreInvalide
from .fileio import Progress, atomic_output, check_cancel, no_progress, open_pdf

# --------------------------------------------------------------------------- polices

FONT_FAMILIES = ["Helvetica", "Times", "Courier", "DejaVu Sans", "DejaVu Serif", "DejaVu Mono"]

_STANDARD = {
    ("Helvetica", False, False): "Helvetica", ("Helvetica", True, False): "Helvetica-Bold",
    ("Helvetica", False, True): "Helvetica-Oblique", ("Helvetica", True, True): "Helvetica-BoldOblique",
    ("Times", False, False): "Times-Roman", ("Times", True, False): "Times-Bold",
    ("Times", False, True): "Times-Italic", ("Times", True, True): "Times-BoldItalic",
    ("Courier", False, False): "Courier", ("Courier", True, False): "Courier-Bold",
    ("Courier", False, True): "Courier-Oblique", ("Courier", True, True): "Courier-BoldOblique",
}
_TTF = {
    ("DejaVu Sans", False): "DejaVuSans.ttf", ("DejaVu Sans", True): "DejaVuSans-Bold.ttf",
    ("DejaVu Serif", False): "DejaVuSerif.ttf", ("DejaVu Serif", True): "DejaVuSerif-Bold.ttf",
    ("DejaVu Mono", False): "DejaVuSansMono.ttf", ("DejaVu Mono", True): "DejaVuSansMono-Bold.ttf",
}


def _register_ttf(family: str, bold: bool) -> str:
    fname = _TTF[(family, bold)]
    name = Path(fname).stem
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(resource_path("fonts", fname))))
    return name


def _encodable(text: str) -> bool:
    try:
        text.encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False


def font_name(family: str, bold: bool = False, italic: bool = False, text: str = "") -> str:
    """Nom de police ReportLab. Bascule sur DejaVu si le texte contient des
    caractères absents des polices standard (ex. alphabets non latins)."""
    if family in ("Helvetica", "Times", "Courier"):
        if _encodable(text):
            return _STANDARD[(family, bool(bold), bool(italic))]
        family = {"Helvetica": "DejaVu Sans", "Times": "DejaVu Serif", "Courier": "DejaVu Mono"}[family]
    if (family, bool(bold)) not in _TTF:
        family = "DejaVu Sans"
    return _register_ttf(family, bool(bold))


# --------------------------------------------------------------------------- modèle

KINDS = ("text", "date", "checkbox", "textbox", "image", "highlight", "rect", "ellipse",
         "line", "arrow", "ink", "note", "whiteout")


@dataclass
class Element:
    kind: str
    page: int
    x: float = 0.0          # coin haut-gauche (ou point de départ pour line/arrow)
    y: float = 0.0
    w: float = 0.0          # largeur/hauteur (ou point d'arrivée x2/y2 via x2, y2)
    h: float = 0.0
    x2: float = 0.0
    y2: float = 0.0
    text: str = ""
    font: str = "Helvetica"
    size: float = 12.0
    bold: bool = False
    italic: bool = False
    color: str = "#000000"
    fill: Optional[str] = None
    stroke_width: float = 1.5
    opacity: float = 1.0
    checked: bool = True
    check_style: str = "coche"          # "coche" (✓) ou "croix" (✗)
    image_path: Optional[str] = None
    image_bytes: Optional[bytes] = None
    points: List[Tuple[float, float]] = field(default_factory=list)
    author: str = ""

    def validate(self, page_w: float, page_h: float) -> None:
        if self.kind not in KINDS:
            raise ParametreInvalide(f"Type d'élément inconnu : {self.kind}")
        if self.size <= 0 or self.size > 500:
            raise ParametreInvalide("La taille du texte doit être comprise entre 1 et 500.")
        if self.kind in ("textbox", "image", "highlight", "rect", "ellipse", "whiteout"):
            if self.w <= 0 or self.h <= 0:
                raise ParametreInvalide("La largeur et la hauteur doivent être positives.")
        if self.kind == "ink" and len(self.points) < 2:
            raise ParametreInvalide("Le dessin est vide.")
        if self.kind == "image" and not (self.image_bytes or self.image_path):
            raise ParametreInvalide("Aucune image n'a été choisie pour la signature.")


# --------------------------------------------------------------------------- géométrie

def displayed_size(page: pypdf.PageObject) -> Tuple[float, float, int]:
    box = page.cropbox
    w, h = float(box.width), float(box.height)
    rot = int(page.get("/Rotate", 0) or 0) % 360
    if rot in (90, 270):
        return h, w, rot
    return w, h, rot


def display_to_user_matrix(page: pypdf.PageObject) -> Tuple[float, float, float, float, float, float]:
    """Matrice (a,b,c,d,e,f) qui convertit le repère « page affichée » (origine en
    bas à gauche) vers le repère utilisateur du PDF."""
    box = page.cropbox
    llx, lly = float(box.left), float(box.bottom)
    W, H = float(box.width), float(box.height)
    rot = int(page.get("/Rotate", 0) or 0) % 360
    if rot == 90:
        a, b, c, d, e, f = 0, 1, -1, 0, W, 0
    elif rot == 180:
        a, b, c, d, e, f = -1, 0, 0, -1, W, H
    elif rot == 270:
        a, b, c, d, e, f = 0, -1, 1, 0, 0, H
    else:
        a, b, c, d, e, f = 1, 0, 0, 1, 0, 0
    return a, b, c, d, e + llx, f + lly


def _apply(m, x, y):
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


# --------------------------------------------------------------------------- dessin

def _color(hex_color: Optional[str]):
    try:
        return HexColor(hex_color or "#000000")
    except (ValueError, TypeError):
        return HexColor("#000000")


def _wrap(text: str, fname: str, size: float, max_w: float) -> List[str]:
    lines: List[str] = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for word in words:
            trial = f"{cur} {word}" if cur else word
            if pdfmetrics.stringWidth(trial, fname, size) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def text_block_size(el: Element) -> Tuple[float, float]:
    """Taille (largeur, hauteur) occupée par un texte libre, en points."""
    fname = font_name(el.font, el.bold, el.italic, el.text)
    lines = (el.text or " ").split("\n")
    width = max(pdfmetrics.stringWidth(l, fname, el.size) for l in lines)
    return width, len(lines) * el.size * 1.2


def _draw_element(c: canvas.Canvas, el: Element, H: float) -> None:
    """Dessine `el` sur le canvas d'une page affichée de hauteur H (Y inversé)."""
    col = _color(el.color)
    c.saveState()
    if el.opacity < 1:
        c.setFillAlpha(el.opacity)
        c.setStrokeAlpha(el.opacity)
    c.setStrokeColor(col)
    c.setFillColor(col)
    c.setLineWidth(el.stroke_width)
    c.setLineCap(1)
    c.setLineJoin(1)

    if el.kind in ("text", "date"):
        fname = font_name(el.font, el.bold, el.italic, el.text)
        c.setFont(fname, el.size)
        lead = el.size * 1.2
        for i, line in enumerate((el.text or "").split("\n")):
            baseline = H - el.y - el.size * 0.95 - i * lead
            c.drawString(el.x, baseline, line)

    elif el.kind == "textbox":
        pad = 4
        if el.fill:
            c.setFillColor(_color(el.fill))
            c.rect(el.x, H - el.y - el.h, el.w, el.h, stroke=0, fill=1)
        if el.stroke_width > 0:
            c.rect(el.x, H - el.y - el.h, el.w, el.h, stroke=1, fill=0)
        fname = font_name(el.font, el.bold, el.italic, el.text)
        c.setFillColor(col)
        c.setFont(fname, el.size)
        lead = el.size * 1.2
        for i, line in enumerate(_wrap(el.text or "", fname, el.size, max(10, el.w - 2 * pad))):
            baseline = H - el.y - pad - el.size * 0.95 - i * lead
            if baseline < H - el.y - el.h:  # on ne déborde pas de la zone
                break
            c.drawString(el.x + pad, baseline, line)

    elif el.kind == "checkbox":
        s = el.size
        x0, y0 = el.x, H - el.y - s
        c.setLineWidth(max(0.8, s / 14))
        c.rect(x0, y0, s, s, stroke=1, fill=0)
        if el.checked:
            c.setLineWidth(max(1.2, s / 8))
            if el.check_style == "croix":
                c.line(x0 + s * .22, y0 + s * .22, x0 + s * .78, y0 + s * .78)
                c.line(x0 + s * .22, y0 + s * .78, x0 + s * .78, y0 + s * .22)
            else:
                p = c.beginPath()
                p.moveTo(x0 + s * .2, y0 + s * .52)
                p.lineTo(x0 + s * .42, y0 + s * .25)
                p.lineTo(x0 + s * .82, y0 + s * .8)
                c.drawPath(p, stroke=1, fill=0)

    elif el.kind == "image":
        try:
            src = io.BytesIO(el.image_bytes) if el.image_bytes else str(el.image_path)
            reader = ImageReader(src)
        except Exception as exc:
            raise FichierInvalide("L'image de la signature est illisible.", details=str(exc)) from exc
        c.drawImage(reader, el.x, H - el.y - el.h, el.w, el.h, mask="auto", preserveAspectRatio=False)

    elif el.kind == "highlight":
        c.setFillColor(_color(el.color or "#FFE600"))
        c.setFillAlpha(min(el.opacity, 0.4) if el.opacity < 1 else 0.35)
        c.rect(el.x, H - el.y - el.h, el.w, el.h, stroke=0, fill=1)

    elif el.kind == "whiteout":
        c.setFillColor(_color(el.fill or "#FFFFFF"))
        c.rect(el.x, H - el.y - el.h, el.w, el.h, stroke=0, fill=1)

    elif el.kind == "rect":
        if el.fill:
            c.setFillColor(_color(el.fill))
        c.rect(el.x, H - el.y - el.h, el.w, el.h, stroke=1, fill=1 if el.fill else 0)

    elif el.kind == "ellipse":
        if el.fill:
            c.setFillColor(_color(el.fill))
        c.ellipse(el.x, H - el.y - el.h, el.x + el.w, H - el.y, stroke=1, fill=1 if el.fill else 0)

    elif el.kind in ("line", "arrow"):
        x1, y1, x2, y2 = el.x, H - el.y, el.x2, H - el.y2
        c.line(x1, y1, x2, y2)
        if el.kind == "arrow":
            import math
            ang = math.atan2(y2 - y1, x2 - x1)
            L = max(8.0, el.stroke_width * 4)
            p = c.beginPath()
            p.moveTo(x2, y2)
            p.lineTo(x2 - L * math.cos(ang - math.pi / 7), y2 - L * math.sin(ang - math.pi / 7))
            p.lineTo(x2 - L * math.cos(ang + math.pi / 7), y2 - L * math.sin(ang + math.pi / 7))
            p.close()
            c.drawPath(p, stroke=1, fill=1)

    elif el.kind == "ink":
        p = c.beginPath()
        (sx, sy), rest = el.points[0], el.points[1:]
        p.moveTo(sx, H - sy)
        for px, py in rest:
            p.lineTo(px, H - py)
        c.drawPath(p, stroke=1, fill=0)

    c.restoreState()


def _overlay_page(elements: Sequence[Element], W: float, H: float) -> pypdf.PageObject:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    for el in elements:
        _draw_element(c, el, H)
    c.showPage()
    c.save()
    buf.seek(0)
    return pypdf.PdfReader(buf).pages[0]


def _add_note(writer: pypdf.PdfWriter, page_index: int, el: Element, matrix, H: float) -> None:
    """Commentaire PDF « post-it », lisible dans Aperçu, Acrobat, etc."""
    px, py = _apply(matrix, el.x, H - el.y)
    rect = (px, py - 20, px + 20, py)
    annot = TextAnnotation(rect=rect, text=el.text or "", open=False)
    annot[pypdf.generic.NameObject("/T")] = pypdf.generic.TextStringObject(el.author or "PDF Atelier")
    rgb = _color(el.color or "#FFD400")
    annot[pypdf.generic.NameObject("/C")] = pypdf.generic.ArrayObject(
        [pypdf.generic.FloatObject(v) for v in (rgb.red, rgb.green, rgb.blue)])
    writer.add_annotation(page_number=page_index, annotation=annot)


def apply_elements(source, elements: Sequence[Element], output, password: Optional[str] = None,
                   progress: Progress = no_progress) -> Path:
    """Applique les éléments sur une copie du document et l'enregistre dans `output`."""
    reader = open_pdf(source, password)
    writer = pypdf.PdfWriter(clone_from=reader)
    by_page: Dict[int, List[Element]] = {}
    for el in elements:
        if not (0 <= el.page < len(writer.pages)):
            raise ParametreInvalide(f"La page {el.page + 1} n'existe pas.")
        by_page.setdefault(el.page, []).append(el)
    if not by_page:
        raise ParametreInvalide("Ajoutez au moins un élément sur le document avant d'enregistrer.")
    n = len(by_page)
    for k, (idx, items) in enumerate(sorted(by_page.items())):
        check_cancel(progress, k / (n + 1), f"Page {idx + 1}…")
        page = writer.pages[idx]
        W, H, _rot = displayed_size(page)
        for el in items:
            el.validate(W, H)
        drawn = [e for e in items if e.kind != "note"]
        matrix = display_to_user_matrix(page)
        if drawn:
            ov = _overlay_page(drawn, W, H)
            page.merge_transformed_page(ov, Transformation(matrix), over=True, expand=False)
        for el in items:
            if el.kind == "note":
                _add_note(writer, idx, el, matrix, H)
    check_cancel(progress, n / (n + 1), "Enregistrement…")
    with atomic_output(output, [source]) as tmp:
        with open(tmp, "wb") as fh:
            writer.write(fh)
    progress(1.0, "Document enregistré")
    return Path(output)
