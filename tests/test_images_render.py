import pypdf
import pytest
from PIL import Image

from conftest import make_image, make_pdf
from pdfatelier.core import render
from pdfatelier.core.errors import FichierInvalide, ParametreInvalide
from pdfatelier.core.images import ImageLayout, compute_placement, images_to_pdf


def _sizes(path):
    return [(round(float(p.mediabox.width)), round(float(p.mediabox.height)))
            for p in pypdf.PdfReader(str(path)).pages]


def test_images_to_pdf_all_formats(images, tmp):
    out = images_to_pdf(images, tmp / "images.pdf")
    sizes = _sizes(out)
    assert len(sizes) == 4
    assert sizes[0] == (842, 595)   # photo paysage -> A4 paysage (auto)
    assert sizes[1] == (595, 842)   # portrait
    # le rendu de la 1re page est bien rouge au centre
    img = render.render_page(out, 0, dpi=36)
    r, g, b = img.getpixel((img.width // 2, img.height // 2))
    assert r > 150 and g < 100 and b < 100


def test_images_order_respected(tmp):
    a = make_image(tmp / "a.png", (300, 300), (255, 0, 0))
    b = make_image(tmp / "b.png", (300, 300), (0, 0, 255))
    out = images_to_pdf([b, a], tmp / "ordre.pdf", ImageLayout(page_format="A5"))
    p0 = render.render_page(out, 0, dpi=36)
    assert p0.getpixel((p0.width // 2, p0.height // 2))[2] > 200


@pytest.mark.parametrize("fmt,expected", [("A4", (595, 842)), ("A3", (842, 1191)), ("Lettre US", (612, 792))])
def test_page_formats(tmp, fmt, expected):
    a = make_image(tmp / "p.png", (300, 400))
    out = images_to_pdf([a], tmp / "f.pdf", ImageLayout(page_format=fmt, orientation="portrait"))
    assert _sizes(out)[0] == expected


def test_image_size_page(tmp):
    a = make_image(tmp / "p.png", (720, 360))
    a_img = Image.open(a)
    a_img.save(a, dpi=(72, 72))
    out = images_to_pdf([a], tmp / "f.pdf", ImageLayout(page_format="Taille de l'image", margin_mm=0))
    assert _sizes(out)[0] == (720, 360)


def test_placement_modes():
    assert compute_placement(100, 50, 200, 200, 0, "ajuster") == (0, 50, 200, 100)
    x, y, w, h = compute_placement(100, 50, 200, 200, 0, "remplir")
    assert (w, h) == (400, 200)
    assert compute_placement(100, 50, 200, 200, 10, "etirer") == (10, 10, 180, 180)
    with pytest.raises(ParametreInvalide):
        compute_placement(100, 50, 20, 20, 15, "ajuster")


def test_bad_image(tmp):
    bad = tmp / "casse.jpg"
    bad.write_bytes(b"\xff\xd8\xff\xe0 pas une vraie image")
    with pytest.raises(FichierInvalide):
        images_to_pdf([bad], tmp / "x.pdf")
    txt = tmp / "note.txt"
    txt.write_text("x")
    with pytest.raises(FichierInvalide):
        images_to_pdf([txt], tmp / "x.pdf")
    assert not (tmp / "x.pdf").exists()


def test_exif_orientation(tmp):
    img = Image.new("RGB", (400, 200), (0, 255, 0))
    exif = img.getexif()
    exif[0x0112] = 6  # pivoté de 90°
    p = tmp / "exif.jpg"
    img.save(p, exif=exif)
    out = images_to_pdf([p], tmp / "e.pdf", ImageLayout(page_format="Taille de l'image", margin_mm=0))
    w, h = _sizes(out)[0]
    assert h > w


# ------------------------------------------------------------------ PDF -> images
def test_pdf_to_png_and_jpg(pdf3, tmp):
    files = render.pdf_to_images(pdf3, tmp, fmt="png", dpi=100)
    assert len(files) == 3 and all(f.suffix == ".png" for f in files)
    im = Image.open(files[0])
    assert abs(im.width - round(595 * 100 / 72)) <= 1
    jpgs = render.pdf_to_images(pdf3, tmp, fmt="jpg", dpi=72, quality=50, indices=[1])
    assert len(jpgs) == 1 and jpgs[0].name == "trois pages - page 2.jpg"
    hq = render.pdf_to_images(pdf3, tmp, fmt="jpg", dpi=72, quality=95, indices=[1])
    assert hq[0].stat().st_size > jpgs[0].stat().st_size


def test_pdf_to_images_errors(pdf3, tmp, corrupted):
    with pytest.raises(ParametreInvalide):
        render.pdf_to_images(pdf3, tmp, fmt="gif")
    with pytest.raises(ParametreInvalide):
        render.pdf_to_images(pdf3, tmp, dpi=5000)
    with pytest.raises(FichierInvalide):
        render.pdf_to_images(corrupted, tmp)


def test_thumbnails(pdf5):
    thumbs = list(render.render_thumbnails(pdf5, max_size=120))
    assert [i for i, _ in thumbs] == [0, 1, 2, 3, 4]
    assert max(thumbs[0][1].size) == 120


def test_render_rotated_page(tmp):
    src = make_pdf(tmp / "rot.pdf", 1, rotate=90)
    img = render.render_page(src, 0, dpi=36)
    assert img.width > img.height
