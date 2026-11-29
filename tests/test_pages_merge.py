import pypdf
import pytest

from conftest import make_pdf, page_texts
from pdfatelier.core import merge, pages
from pdfatelier.core.errors import (EcrasementInterdit, FichierInvalide, FichierProtege,
                                    OperationAnnulee, ParametreInvalide)


def _rot(path):
    return [int(p.get("/Rotate", 0) or 0) % 360 for p in pypdf.PdfReader(str(path)).pages]


# ------------------------------------------------------------------ fusion
def test_merge_order_and_count(pdf3, pdf5, tmp):
    out = tmp / "fusion.pdf"
    calls = []
    merge.merge_pdfs([pdf5, pdf3], out, progress=lambda f, m: calls.append(f))
    t = page_texts(out)
    assert len(t) == 8
    assert "Beta page 1" in t[0] and "Alpha page 1" in t[5] and "Alpha page 3" in t[7]
    assert calls[-1] == 1.0 and calls == sorted(calls)
    # signets par fichier
    assert len(pypdf.PdfReader(str(out)).outline) == 2


def test_merge_needs_two_files(pdf3, tmp):
    with pytest.raises(ParametreInvalide):
        merge.merge_pdfs([pdf3], tmp / "x.pdf")


def test_merge_corrupted_file_reports_name(pdf3, corrupted, tmp):
    with pytest.raises(FichierInvalide) as e:
        merge.merge_pdfs([pdf3, corrupted], tmp / "x.pdf")
    assert "abime.pdf" in e.value.message
    assert not (tmp / "x.pdf").exists()


def test_merge_cannot_overwrite_input(pdf3, pdf5):
    with pytest.raises(EcrasementInterdit):
        merge.merge_pdfs([pdf3, pdf5], pdf3)


def test_merge_cancel(pdf3, pdf5, tmp):
    def stop(f, m):
        if f > 0.3:
            raise OperationAnnulee()
    with pytest.raises(OperationAnnulee):
        merge.merge_pdfs([pdf3, pdf5, pdf3], tmp / "x.pdf", progress=stop)
    assert not (tmp / "x.pdf").exists()


def test_merge_encrypted_needs_password(pdf3, tmp):
    from pdfatelier.core.security import protect_pdf
    locked = tmp / "verrou.pdf"
    protect_pdf(pdf3, locked, "secret1")
    with pytest.raises(FichierProtege):
        merge.merge_pdfs([pdf3, locked], tmp / "x.pdf")
    merge.merge_pdfs([pdf3, locked], tmp / "y.pdf", passwords={str(locked): "secret1"})
    assert len(page_texts(tmp / "y.pdf")) == 6


# ------------------------------------------------------------------ division
def test_split_ranges(pdf5, tmp):
    from pdfatelier.core.ranges import parse_ranges
    outdir = tmp / "sortie"
    outdir.mkdir()
    files = pages.split_by_groups(pdf5, parse_ranges("1-2, 4, 5", 5), outdir)
    assert [f.name for f in files] == ["cinq - pages 1-2.pdf", "cinq - page 4.pdf", "cinq - page 5.pdf"]
    assert [len(page_texts(f)) for f in files] == [2, 1, 1]
    assert "Beta page 4" in page_texts(files[1])[0]


def test_split_every(pdf5, tmp):
    files = pages.split_every(pdf5, 2, tmp)
    assert [len(page_texts(f)) for f in files] == [2, 2, 1]
    files1 = pages.split_every(pdf5, 1, tmp)
    assert len(files1) == 5


def test_split_does_not_overwrite_existing(pdf5, tmp):
    a = pages.split_every(pdf5, 5, tmp)
    b = pages.split_every(pdf5, 5, tmp)
    assert a[0] != b[0] and a[0].exists() and b[0].exists()


def test_extract_pages(pdf5, tmp):
    out = pages.extract_pages(pdf5, [4, 0], tmp / "ext.pdf")
    t = page_texts(out)
    assert "Beta page 5" in t[0] and "Beta page 1" in t[1]


# ------------------------------------------------------------------ suppression
def test_delete_pages(pdf5, tmp):
    out = pages.delete_pages(pdf5, [1, 3], tmp / "del.pdf")
    t = page_texts(out)
    assert len(t) == 3 and "page 3" in t[1] and "page 5" in t[2]
    assert len(page_texts(pdf5)) == 5  # l'original est intact


def test_delete_all_pages_refused(pdf3, tmp):
    with pytest.raises(ParametreInvalide):
        pages.delete_pages(pdf3, [0, 1, 2], tmp / "x.pdf")
    with pytest.raises(ParametreInvalide):
        pages.delete_pages(pdf3, [], tmp / "x.pdf")
    with pytest.raises(ParametreInvalide):
        pages.delete_pages(pdf3, [7], tmp / "x.pdf")


# ------------------------------------------------------------------ organisation
def test_reorder_with_rotation(pdf5, tmp):
    out = pages.reorder_pages(pdf5, [4, 3, 2, 1, 0], tmp / "ord.pdf", rotations={0: 90})
    t = page_texts(out)
    assert "page 5" in t[0] and "page 1" in t[4]
    assert _rot(out) == [0, 0, 0, 0, 90]


def test_reorder_duplicates_allowed(pdf3, tmp):
    out = pages.reorder_pages(pdf3, [0, 0, 2], tmp / "dup.pdf")
    assert len(page_texts(out)) == 3


# ------------------------------------------------------------------ rotation
@pytest.mark.parametrize("angle", [90, 180, 270])
def test_rotate_all(pdf3, tmp, angle):
    out = pages.rotate_pages(pdf3, angle, tmp / f"r{angle}.pdf")
    assert _rot(out) == [angle] * 3


def test_rotate_selected_and_cumulative(tmp):
    src = make_pdf(tmp / "deja.pdf", 3, rotate=90)
    out = pages.rotate_pages(src, 270, tmp / "r.pdf", indices=[0, 2])
    assert _rot(out) == [0, 90, 0]


def test_rotate_invalid_angle(pdf3, tmp):
    for a in (0, 45, 360):
        with pytest.raises(ParametreInvalide):
            pages.rotate_pages(pdf3, a, tmp / "x.pdf")


# ------------------------------------------------------------------ gros fichiers
def test_large_document(tmp):
    big = make_pdf(tmp / "gros.pdf", 600, "Gros")
    out = pages.rotate_pages(big, 90, tmp / "gros-r.pdf", indices=range(0, 600, 2))
    r = pypdf.PdfReader(str(out))
    assert len(r.pages) == 600
    files = pages.split_every(big, 100, tmp)
    assert len(files) == 6
    merged = merge.merge_pdfs(files, tmp / "regroupe.pdf")
    assert len(pypdf.PdfReader(str(merged)).pages) == 600
