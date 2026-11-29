import io

import pypdf
import pytest
from PIL import Image

from conftest import make_pdf, page_texts
from pdfatelier.core import forms, render
from pdfatelier.core.errors import FichierInvalide, ParametreInvalide
from pdfatelier.core.overlay import Element, apply_elements


def _px(path, page, x_pt, y_pt, dpi=72):
    img = render.render_page(path, page, dpi=dpi)
    s = dpi / 72
    return img.getpixel((int(x_pt * s), int(y_pt * s)))


@pytest.mark.parametrize("rotation", [None, 90, 180, 270])
def test_elements_land_where_displayed(tmp, rotation):
    src = make_pdf(tmp / "p.pdf", 1, rotate=rotation)
    els = [Element("rect", 0, x=40, y=60, w=50, h=30, color="#FF0000", fill="#FF0000")]
    out = apply_elements(src, els, tmp / "o.pdf")
    r, g, b = _px(out, 0, 65, 75)
    assert r > 200 and g < 60 and b < 60, (rotation, (r, g, b))
    # en dehors du rectangle : blanc
    assert _px(out, 0, 150, 75)[1] > 200


def test_text_font_size_color(tmp, pdf3):
    els = [
        Element("text", 1, x=72, y=300, text="Bonjour Éloïse, ça va ? 25 €", size=18, color="#0000FF"),
        Element("text", 1, x=72, y=340, text="Здравствуйте", font="Helvetica", size=14),
        Element("date", 2, x=300, y=700, text="29/11/2026", font="Times", bold=True, size=11),
    ]
    out = apply_elements(pdf3, els, tmp / "t.pdf")
    t = page_texts(out)
    assert "Bonjour Éloïse, ça va ? 25 €" in t[1]
    assert "Здравствуйте" in t[1]            # bascule automatique vers une police Unicode
    assert "29/11/2026" in t[2]
    # couleur bleue présente sur l'aperçu
    img = render.render_page(out, 1, dpi=72)
    blues = [c for _n, c in img.crop((72, 300, 340, 322)).getcolors(1 << 20) if c[2] > 180 and c[0] < 80]
    assert blues


def test_all_element_kinds(tmp, pdf3):
    sig = Image.new("RGBA", (300, 100), (0, 0, 0, 0))
    for x in range(20, 280):
        sig.putpixel((x, 50), (0, 0, 120, 255))
    buf = io.BytesIO()
    sig.save(buf, "PNG")
    els = [
        Element("checkbox", 0, x=50, y=200, size=16, checked=True),
        Element("checkbox", 0, x=80, y=200, size=16, checked=True, check_style="croix"),
        Element("checkbox", 0, x=110, y=200, size=16, checked=False),
        Element("textbox", 0, x=50, y=250, w=200, h=80, text="Un long texte " * 20, size=10, fill="#FFFFEE"),
        Element("image", 0, x=300, y=600, w=150, h=50, image_bytes=buf.getvalue()),
        Element("highlight", 0, x=70, y=100, w=200, h=30, color="#FFE600"),
        Element("ellipse", 0, x=300, y=200, w=80, h=40, color="#00AA00"),
        Element("line", 0, x=50, y=400, x2=200, y2=420),
        Element("arrow", 0, x=50, y=450, x2=200, y2=500, stroke_width=2),
        Element("ink", 0, points=[(300, 300), (320, 320), (340, 300), (360, 330)]),
        Element("whiteout", 0, x=400, y=50, w=100, h=30),
        Element("note", 0, x=500, y=100, text="Vérifier ce montant", author="Amir"),
    ]
    out = apply_elements(pdf3, els, tmp / "all.pdf")
    r = pypdf.PdfReader(str(out))
    annots = [a.get_object() for a in r.pages[0].get("/Annots", [])]
    notes = [a for a in annots if a["/Subtype"] == "/Text"]
    assert len(notes) == 1 and notes[0]["/Contents"] == "Vérifier ce montant"
    assert "Un long texte" in page_texts(out)[0]
    # surlignage : jaune translucide, texte d'origine toujours là
    assert "Alpha page 1" in page_texts(out)[0]
    px = _px(out, 0, 360, 625)  # signature
    assert px[2] > px[0]


def test_invalid_elements(tmp, pdf3):
    with pytest.raises(ParametreInvalide):
        apply_elements(pdf3, [], tmp / "x.pdf")
    with pytest.raises(ParametreInvalide):
        apply_elements(pdf3, [Element("text", 9, text="x")], tmp / "x.pdf")
    with pytest.raises(ParametreInvalide):
        apply_elements(pdf3, [Element("image", 0, w=10, h=10)], tmp / "x.pdf")
    with pytest.raises(FichierInvalide):
        apply_elements(pdf3, [Element("image", 0, w=10, h=10, image_bytes=b"zzz")], tmp / "x.pdf")
    assert not (tmp / "x.pdf").exists()


# ------------------------------------------------------------------ formulaires
def test_list_fields(form_pdf):
    fields = {f.name: f for f in forms.list_fields(form_pdf)}
    assert fields["nom"].kind == "texte"
    assert fields["accepte"].kind == "case"
    assert fields["pays"].kind == "choix" and "Belgique" in fields["pays"].options
    assert fields["nom"].page == 0


def test_fill_fields(form_pdf, tmp):
    out = forms.fill_fields(form_pdf, {"nom": "Amir Dupont", "ville": "Lyon", "accepte": True,
                                       "pays": "Suisse"}, tmp / "rempli.pdf")
    vals = {k: v.get("/V") for k, v in pypdf.PdfReader(str(out)).get_fields().items()}
    assert vals["nom"] == "Amir Dupont" and vals["ville"] == "Lyon"
    assert vals["accepte"] not in (None, "/Off")
    assert vals["pays"] == "Suisse"
    again = {f.name: f.value for f in forms.list_fields(out)}
    assert again["accepte"] == "oui"


def test_fill_fields_flatten(form_pdf, tmp):
    out = forms.fill_fields(form_pdf, {"nom": "Texte figé"}, tmp / "fige.pdf", flatten=True)
    assert "Texte figé" in render.page_text(out, 0)
    assert not pypdf.PdfReader(str(out)).get_fields()


def test_fill_fields_errors(form_pdf, pdf3, tmp):
    with pytest.raises(ParametreInvalide):
        forms.fill_fields(pdf3, {"a": "b"}, tmp / "x.pdf")
    with pytest.raises(ParametreInvalide):
        forms.fill_fields(form_pdf, {"inconnu": "b"}, tmp / "x.pdf")
