"""Conversions entre formats : TXT -> PDF, Word/Excel/PowerPoint -> PDF, PDF -> Word.

* TXT -> PDF : intégré, sans dépendance externe.
* Word / Excel / PowerPoint -> PDF : utilise LibreOffice (gratuit, open source)
  s'il est installé sur l'ordinateur. Sans lui, l'outil l'indique clairement.
* PDF -> Word : récupère le texte de chaque page dans un document Word modifiable
  (la mise en page complexe, les tableaux et les images ne sont pas reproduits).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from .errors import FichierInvalide, OutilIndisponible, ParametreInvalide
from .fileio import Progress, atomic_output, check_cancel, check_exists, no_progress
from .overlay import font_name, _wrap
from .render import document_text

OFFICE_EXTENSIONS = {
    ".doc": "Word", ".docx": "Word", ".odt": "Word", ".rtf": "Word",
    ".xls": "Excel", ".xlsx": "Excel", ".ods": "Excel", ".csv": "Excel",
    ".ppt": "PowerPoint", ".pptx": "PowerPoint", ".odp": "PowerPoint",
}

# ------------------------------------------------------------------ TXT -> PDF


def _read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    if b"\x00" in raw[:4096] and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise FichierInvalide(f"« {path.name} » n'est pas un fichier texte.")
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            if enc == "utf-16" and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
                continue
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")  # pragma: no cover


def txt_to_pdf(source, output, font: str = "DejaVu Sans", size: float = 11,
               margin_mm: float = 20, progress: Progress = no_progress) -> Path:
    p = check_exists(source)
    if size < 6 or size > 72:
        raise ParametreInvalide("La taille du texte doit être comprise entre 6 et 72.")
    text = _read_text_file(p).replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    fname = font_name(font, text=text)
    W, H = A4
    m = margin_mm * 72 / 25.4
    lead = size * 1.35
    lines = _wrap(text, fname, size, W - 2 * m)
    per_page = max(1, int((H - 2 * m) // lead))
    total_pages = max(1, -(-len(lines) // per_page))
    with atomic_output(output, [source]) as tmp:
        c = canvas.Canvas(str(tmp), pagesize=A4)
        c.setTitle(p.stem)
        c.setCreator("PDF Atelier")
        for pg in range(total_pages):
            check_cancel(progress, pg / total_pages, f"Page {pg + 1}/{total_pages}")
            c.setFont(fname, size)
            y = H - m - size
            for line in lines[pg * per_page:(pg + 1) * per_page]:
                c.drawString(m, y, line)
                y -= lead
            c.setFont(fname, 8)
            c.drawCentredString(W / 2, m / 2, f"{pg + 1} / {total_pages}")
            c.showPage()
        c.save()
    progress(1.0, "PDF créé")
    return Path(output)


# ------------------------------------------------------------------ Office -> PDF (LibreOffice)


def find_libreoffice() -> Optional[str]:
    candidates = [
        os.environ.get("PDFATELIER_SOFFICE"),
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
        os.path.expanduser("~/Applications/LibreOffice.app/Contents/MacOS/soffice"),
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        r"C:\Program Files\LibreOffice\program\soffice.exe",
    ]
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


_ZIP_FORMATS = {".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp"}
_OLE_FORMATS = {".doc", ".xls", ".ppt"}


def _check_office_signature(p: Path) -> None:
    """Refuse les fichiers dont le contenu ne correspond pas à l'extension
    (sinon LibreOffice les importerait silencieusement comme du texte brut)."""
    import zipfile
    ext = p.suffix.lower()
    with open(p, "rb") as fh:
        head = fh.read(8)
    ok = True
    if ext in _ZIP_FORMATS:
        ok = zipfile.is_zipfile(p)
    elif ext in _OLE_FORMATS:
        ok = head.startswith(bytes.fromhex("D0CF11E0A1B11AE1")) or head.startswith(b"PK")
    elif ext == ".rtf":
        ok = head.startswith(b"{\\rtf")
    if not ok:
        raise FichierInvalide(f"« {p.name} » est endommagé ou n'est pas un vrai fichier {OFFICE_EXTENSIONS[ext]}.")


def office_to_pdf(source, output, timeout: int = 300, progress: Progress = no_progress) -> Path:
    p = check_exists(source)
    if p.suffix.lower() not in OFFICE_EXTENSIONS:
        raise FichierInvalide(f"« {p.name} » n'est pas un document Word, Excel ou PowerPoint.")
    _check_office_signature(p)
    exe = find_libreoffice()
    if not exe:
        raise OutilIndisponible(
            "Cette conversion utilise LibreOffice, un logiciel gratuit qui n'est pas installé "
            "sur cet ordinateur. Installez-le depuis https://fr.libreoffice.org puis réessayez.")
    progress(0.1, f"Conversion de « {p.name} » avec LibreOffice…")
    with tempfile.TemporaryDirectory(prefix="pdfatelier-lo-") as d:
        profile = Path(d) / "profil"
        outdir = Path(d) / "sortie"
        outdir.mkdir()
        # copie avec un nom simple : évite les soucis de caractères spéciaux
        src_copy = Path(d) / ("document" + p.suffix.lower())
        shutil.copyfile(p, src_copy)
        cmd = [exe, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore",
               "--nolockcheck", "--convert-to", "pdf", "--outdir", str(outdir), str(src_copy)]
        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
                                 **({"creationflags": 0x08000000} if sys.platform == "win32" else {}))
        except subprocess.TimeoutExpired as exc:
            raise FichierInvalide("La conversion a pris trop de temps et a été interrompue.") from exc
        produced = outdir / "document.pdf"
        if res.returncode != 0 or not produced.exists() or produced.stat().st_size == 0:
            raise FichierInvalide(
                f"LibreOffice n'a pas pu convertir « {p.name} ». Le fichier est peut-être "
                "endommagé ou protégé par un mot de passe.",
                details=(res.stderr or b"").decode("utf-8", "replace"))
        progress(0.9, "Enregistrement…")
        with atomic_output(output, [source]) as tmp:
            shutil.copyfile(produced, tmp)
    progress(1.0, "Conversion terminée")
    return Path(output)


# ------------------------------------------------------------------ PDF -> Word


def pdf_to_word(source, output, password: Optional[str] = None, progress: Progress = no_progress) -> Path:
    import docx
    from docx.enum.text import WD_BREAK
    from docx.shared import Pt

    progress(0.05, "Lecture du texte du PDF…")
    pages = document_text(source, password)
    if not any(t.strip() for t in pages):
        raise ParametreInvalide(
            "Ce PDF ne contient pas de texte (document scanné ?). "
            "Utilisez d'abord l'outil « Reconnaissance de texte (OCR) », puis réessayez.")
    document = docx.Document()
    style = document.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    n = len(pages)
    for i, text in enumerate(pages):
        check_cancel(progress, 0.1 + 0.8 * i / n, f"Page {i + 1}/{n}")
        paragraphs = _paragraphs(text)
        for para in paragraphs:
            document.add_paragraph(_clean_xml(para))
        if i < n - 1:
            document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    with atomic_output(output, [source]) as tmp:
        document.save(str(tmp))
    progress(1.0, "Document Word créé")
    return Path(output)


def _clean_xml(s: str) -> str:
    return "".join(ch for ch in s if ch in "\t\n" or ord(ch) >= 32)


def _paragraphs(text: str) -> List[str]:
    """Regroupe les lignes en paragraphes : une ligne vide, une ligne courte ou une
    ligne finissant par une ponctuation forte termine le paragraphe."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    longest = max((len(l.strip()) for l in lines), default=0)
    out: List[str] = []
    cur: List[str] = []
    for line in lines:
        s = line.strip()
        if not s:
            if cur:
                out.append(" ".join(cur))
                cur = []
            continue
        cur.append(s)
        if s.endswith((".", "!", "?", ":", "»")) or len(s) < 0.6 * longest:
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out
