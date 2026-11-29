"""Fabrique des documents de test réalistes (PDF, images, formulaires, fichiers abîmés)."""

import io
import os
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def make_pdf(path: Path, pages: int = 3, label: str = "Doc", size=A4, rotate=None) -> Path:
    c = canvas.Canvas(str(path), pagesize=size)
    for i in range(pages):
        c.setFont("Helvetica", 28)
        c.drawString(72, size[1] - 120, f"{label} page {i + 1}")
        c.showPage()
    c.save()
    if rotate:
        import pypdf
        r = pypdf.PdfReader(str(path))
        w = pypdf.PdfWriter()
        for p in r.pages:
            w.add_page(p).rotate(rotate)
        with open(path, "wb") as fh:
            w.write(fh)
    return path


def page_texts(path, password=None):
    import pypdf
    r = pypdf.PdfReader(str(path))
    if r.is_encrypted:
        r.decrypt(password or "")
    return [p.extract_text() or "" for p in r.pages]


@pytest.fixture
def tmp(tmp_path):
    return tmp_path


@pytest.fixture
def pdf3(tmp_path):
    return make_pdf(tmp_path / "trois pages.pdf", 3, "Alpha")


@pytest.fixture
def pdf5(tmp_path):
    return make_pdf(tmp_path / "cinq.pdf", 5, "Beta")


@pytest.fixture
def corrupted(tmp_path):
    p = tmp_path / "abime.pdf"
    p.write_bytes(b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >>\nendobj\ngarbage garbage\n%%EOF")
    return p


@pytest.fixture
def not_a_pdf(tmp_path):
    p = tmp_path / "faux.pdf"
    p.write_text("Ceci n'est pas un PDF")
    return p


@pytest.fixture
def empty_file(tmp_path):
    p = tmp_path / "vide.pdf"
    p.write_bytes(b"")
    return p


def make_image(path: Path, size=(800, 600), color=(30, 120, 200), text=None, mode="RGB", fmt=None):
    img = Image.new(mode, size, color if mode != "RGBA" else color + (128,))
    d = ImageDraw.Draw(img)
    if text:
        try:
            font = ImageFont.truetype(str(ROOT / "pdfatelier/resources/fonts/DejaVuSans.ttf"), 48)
        except OSError:
            font = None
        d.text((40, 40), text, fill=(0, 0, 0) if mode != "L" else 0, font=font)
    img.save(path, format=fmt)
    return path


@pytest.fixture
def images(tmp_path):
    return [
        make_image(tmp_path / "photo.jpg", (1200, 800), (200, 50, 50)),
        make_image(tmp_path / "scan.png", (600, 900), (50, 200, 50)),
        make_image(tmp_path / "web.webp", (500, 500), (50, 50, 200)),
        make_image(tmp_path / "transparent.png", (400, 300), (255, 0, 0), mode="RGBA"),
    ]


@pytest.fixture
def form_pdf(tmp_path):
    p = tmp_path / "formulaire.pdf"
    c = canvas.Canvas(str(p), pagesize=A4)
    c.drawString(72, 780, "Formulaire d'inscription")
    form = c.acroForm
    c.drawString(72, 740, "Nom :")
    form.textfield(name="nom", tooltip="Nom", x=150, y=730, width=250, height=20)
    c.drawString(72, 700, "Ville :")
    form.textfield(name="ville", tooltip="Ville", x=150, y=690, width=250, height=20)
    c.drawString(72, 660, "Accepte :")
    form.checkbox(name="accepte", tooltip="Accepte", x=150, y=655, size=16)
    form.choice(name="pays", tooltip="Pays", value="France", options=["France", "Belgique", "Suisse"],
                x=150, y=620, width=150, height=20)
    c.showPage()
    c.save()
    return p


@pytest.fixture
def scanned_pdf(tmp_path):
    """PDF « scanné » : une image contenant du texte, sans calque texte."""
    img_path = tmp_path / "scan.png"
    img = Image.new("RGB", (1654, 2339), "white")  # A4 à 200 dpi
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(str(ROOT / "pdfatelier/resources/fonts/DejaVuSans.ttf"), 60)
    d.text((150, 200), "Bonjour le monde", fill="black", font=font)
    d.text((150, 350), "Facture numéro 2026", fill="black", font=font)
    img.save(img_path, dpi=(200, 200))
    from pdfatelier.core.images import ImageLayout, images_to_pdf
    out = tmp_path / "scanne.pdf"
    images_to_pdf([img_path], out, ImageLayout(page_format="A4", margin_mm=0, fit="etirer"))
    return out
