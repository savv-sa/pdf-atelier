import os

import pikepdf
import pypdf
import pytest
from PIL import Image
import random

from conftest import make_pdf, page_texts
from pdfatelier.core import compress, convert, ocr, security
from pdfatelier.core.errors import (FichierInvalide, FichierProtege, MotDePasseIncorrect,
                                    OutilIndisponible, ParametreInvalide)
from pdfatelier.core.images import ImageLayout, images_to_pdf


# ------------------------------------------------------------------ compression
@pytest.fixture
def heavy_pdf(tmp):
    random.seed(1)
    paths = []
    for i in range(3):
        img = Image.new("RGB", (2400, 3200))
        px = img.load()
        for y in range(0, 3200, 4):
            for x in range(0, 2400, 4):
                c = ((x * 7 + i * 40) % 255, (y * 3) % 255, random.randint(0, 255))
                for dy in range(4):
                    for dx in range(4):
                        px[x + dx, y + dy] = c
        p = tmp / f"lourd{i}.png"
        img.save(p)
        paths.append(p)
    return images_to_pdf(paths, tmp / "lourd.pdf", ImageLayout(page_format="A4", margin_mm=0))


@pytest.mark.parametrize("level", ["legere", "recommandee", "forte"])
def test_compress_reduces_size(heavy_pdf, tmp, level):
    res = compress.compress_pdf(heavy_pdf, tmp / f"c-{level}.pdf", level)
    assert res.size_after < res.size_before * 0.6
    assert res.images_processed == 3
    assert len(pypdf.PdfReader(str(res.output)).pages) == 3


def test_compress_levels_ordered(heavy_pdf, tmp):
    sizes = [compress.compress_pdf(heavy_pdf, tmp / f"{l}.pdf", l).size_after
             for l in ("legere", "recommandee", "forte")]
    assert sizes[0] > sizes[1] > sizes[2]


def test_compress_keeps_text(pdf3, tmp):
    res = compress.compress_pdf(pdf3, tmp / "c.pdf")
    assert res.size_after <= res.size_before
    assert "Alpha page 2" in page_texts(res.output)[1]


def test_compress_corrupted(corrupted, tmp):
    with pytest.raises(FichierInvalide):
        compress.compress_pdf(corrupted, tmp / "x.pdf")


# ------------------------------------------------------------------ protection
def test_protect_and_unlock(pdf3, tmp):
    locked = security.protect_pdf(pdf3, tmp / "p.pdf", "motdepasse",
                                  permissions=security.Permissions(imprimer=True, copier=False))
    info = security.protection_info(locked)
    assert info.encrypted and info.needs_password_to_open
    with pytest.raises(pikepdf.PasswordError):
        pikepdf.open(str(locked))
    with pikepdf.open(str(locked), password="motdepasse") as pdf:
        assert pdf.encryption.stream_method.name == "aesv3"
        assert pdf.allow.print_highres and not pdf.allow.extract
    with pytest.raises(MotDePasseIncorrect):
        security.remove_protection(locked, tmp / "u.pdf", "mauvais")
    out = security.remove_protection(locked, tmp / "u.pdf", "motdepasse")
    assert not security.protection_info(out).encrypted
    assert "Alpha page 1" in page_texts(out)[0]


def test_unlock_requires_owner_for_restrictions(pdf3, tmp):
    """Document ouvrable sans mot de passe mais restreint : seul le mot de passe
    propriétaire permet de lever les restrictions (pas de contournement)."""
    locked = security.protect_pdf(pdf3, tmp / "r.pdf", "", owner_password="proprio",
                                  permissions=security.Permissions(copier=False, modifier=False))
    info = security.protection_info(locked)
    assert info.encrypted and not info.needs_password_to_open and info.has_restrictions
    with pytest.raises((FichierProtege, MotDePasseIncorrect)):
        security.remove_protection(locked, tmp / "u.pdf", "nimportequoi")
    out = security.remove_protection(locked, tmp / "u.pdf", "proprio")
    assert not security.protection_info(out).encrypted


def test_user_password_cannot_lift_owner_restrictions(pdf3, tmp):
    locked = security.protect_pdf(pdf3, tmp / "r.pdf", "lecteur", owner_password="auteur",
                                  permissions=security.Permissions(copier=False))
    with pytest.raises(FichierProtege):
        security.remove_protection(locked, tmp / "u.pdf", "lecteur")
    security.remove_protection(locked, tmp / "u.pdf", "auteur")


def test_protect_errors(pdf3, tmp):
    with pytest.raises(ParametreInvalide):
        security.protect_pdf(pdf3, tmp / "x.pdf", "")
    with pytest.raises(ParametreInvalide):
        security.protect_pdf(pdf3, tmp / "x.pdf", "abc")
    with pytest.raises(ParametreInvalide):
        security.remove_protection(pdf3, tmp / "x.pdf", "abcd")


def test_protected_file_detected_everywhere(pdf3, tmp):
    from pdfatelier.core import fileio, render
    locked = security.protect_pdf(pdf3, tmp / "p.pdf", "secret")
    with pytest.raises(FichierProtege):
        fileio.open_pdf(locked)
    with pytest.raises(MotDePasseIncorrect):
        fileio.open_pdf(locked, "faux")
    assert len(fileio.open_pdf(locked, "secret").pages) == 3
    with pytest.raises(FichierProtege):
        render.render_page(locked, 0)
    assert render.render_page(locked, 0, password="secret").width > 0


# ------------------------------------------------------------------ OCR
needs_ocr = pytest.mark.skipif(not ocr.available_engines(), reason="aucun moteur OCR installé")


@needs_ocr
def test_ocr_scanned_pdf(scanned_pdf, tmp):
    from pdfatelier.core import render
    assert render.page_text(scanned_pdf, 0).strip() == ""
    res = ocr.ocr_pdf(scanned_pdf, tmp / "ocr.pdf", langs=["fr"])
    assert res.pages_ocr == 1
    assert "Bonjour" in res.full_text and "Facture" in res.full_text
    searchable = render.page_text(res.output, 0)
    assert "Bonjour" in searchable and "2026" in searchable
    # le texte ajouté est invisible : l'aspect de la page ne change pas
    a = render.render_page(scanned_pdf, 0, dpi=50)
    b = render.render_page(res.output, 0, dpi=50)
    diff = sum(abs(x - y) for x, y in zip(a.tobytes(), b.tobytes()))
    assert diff / len(a.tobytes()) < 1


@needs_ocr
def test_ocr_skips_text_pages(pdf3, tmp):
    res = ocr.ocr_pdf(pdf3, tmp / "o.pdf", langs=["fr"])
    assert res.pages_skipped == 3 and res.pages_ocr == 0


@needs_ocr
def test_ocr_images(tmp):
    from PIL import ImageDraw, ImageFont
    from conftest import ROOT
    img = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(img).text((50, 120), "Recherche possible", fill="black",
                             font=ImageFont.truetype(str(ROOT / "pdfatelier/resources/fonts/DejaVuSans.ttf"), 70))
    p = tmp / "photo.png"
    img.save(p)
    res = ocr.ocr_images([p], tmp / "img-ocr.pdf", langs=["fr", "en"])
    assert "Recherche" in res.full_text


def test_ocr_bad_params(scanned_pdf, tmp):
    with pytest.raises(ParametreInvalide):
        ocr.ocr_pdf(scanned_pdf, tmp / "x.pdf", langs=[])
    with pytest.raises(ParametreInvalide):
        ocr.ocr_pdf(scanned_pdf, tmp / "x.pdf", langs=["xx"])
    with pytest.raises(OutilIndisponible):
        ocr.ocr_pdf(scanned_pdf, tmp / "x.pdf", engine="inexistant")


# ------------------------------------------------------------------ conversions
def test_txt_to_pdf(tmp):
    src = tmp / "note.txt"
    src.write_text("Première ligne é à ç\n" + "Une longue phrase qui doit revenir à la ligne. " * 300,
                   encoding="utf-8")
    out = convert.txt_to_pdf(src, tmp / "note.pdf")
    t = page_texts(out)
    assert len(t) >= 2 and "Première ligne é à ç" in t[0]


def test_txt_cp1252(tmp):
    src = tmp / "ancien.txt"
    src.write_bytes("Café crème".encode("cp1252"))
    assert "Café crème" in page_texts(convert.txt_to_pdf(src, tmp / "a.pdf"))[0]


def test_txt_binary_rejected(tmp):
    src = tmp / "bin.txt"
    src.write_bytes(b"\x00\x01\x02" * 100)
    with pytest.raises(FichierInvalide):
        convert.txt_to_pdf(src, tmp / "x.pdf")


def test_pdf_to_word(pdf3, tmp):
    import docx
    out = convert.pdf_to_word(pdf3, tmp / "d.docx")
    text = "\n".join(p.text for p in docx.Document(str(out)).paragraphs)
    assert "Alpha page 1" in text and "Alpha page 3" in text


def test_pdf_to_word_scanned(scanned_pdf, tmp):
    with pytest.raises(ParametreInvalide):
        convert.pdf_to_word(scanned_pdf, tmp / "d.docx")


needs_lo = pytest.mark.skipif(not convert.find_libreoffice(), reason="LibreOffice absent")


@needs_lo
def test_word_to_pdf(tmp):
    import docx
    d = docx.Document()
    d.add_paragraph("Contrat de location — été 2026")
    src = tmp / "contrat.docx"
    d.save(src)
    out = convert.office_to_pdf(src, tmp / "contrat.pdf")
    assert "Contrat de location" in page_texts(out)[0]


@needs_lo
def test_excel_to_pdf(tmp):
    src = tmp / "budget.csv"
    src.write_text("Poste,Montant\nLoyer,800\n", encoding="utf-8")
    out = convert.office_to_pdf(src, tmp / "budget.pdf")
    assert "Loyer" in page_texts(out)[0]


def test_office_missing_libreoffice(tmp, monkeypatch):
    monkeypatch.setattr(convert, "find_libreoffice", lambda: None)
    import docx
    src = tmp / "a.docx"
    docx.Document().save(src)
    with pytest.raises(OutilIndisponible):
        convert.office_to_pdf(src, tmp / "a.pdf")


@needs_lo
def test_office_corrupted(tmp):
    src = tmp / "casse.docx"
    src.write_bytes(b"pas un docx")
    with pytest.raises(FichierInvalide):
        convert.office_to_pdf(src, tmp / "x.pdf", timeout=120)
