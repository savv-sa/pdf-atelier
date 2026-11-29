import pytest

from pdfatelier.core import fileio
from pdfatelier.core.errors import (EcrasementInterdit, FichierIntrouvable, FichierInvalide,
                                    ParametreInvalide)
from pdfatelier.core.ranges import format_pages, parse_pages, parse_ranges


def test_parse_ranges_basic():
    assert parse_ranges("1-3, 5, 8-fin", 10) == [[0, 1, 2], [4], [7, 8, 9]]
    assert parse_ranges("2 à 4; 6", 6) == [[1, 2, 3], [5]]


@pytest.mark.parametrize("bad", ["", "abc", "0", "3-1", "11", "1-20", "1--2"])
def test_parse_ranges_errors(bad):
    with pytest.raises(ParametreInvalide):
        parse_ranges(bad, 10)


def test_parse_pages_dedup_and_format():
    assert parse_pages("3, 1-3", 5) == [2, 0, 1]
    assert format_pages([0, 1, 2, 4, 6, 7]) == "1-3, 5, 7-8"
    assert format_pages([]) == ""


def test_never_overwrite_original(pdf3):
    with pytest.raises(EcrasementInterdit):
        fileio.check_output_path(pdf3, [pdf3])


def test_atomic_output_leaves_nothing_on_error(tmp):
    target = tmp / "resultat.pdf"
    with pytest.raises(RuntimeError):
        with fileio.atomic_output(target) as t:
            t.write_bytes(b"partiel")
            raise RuntimeError("panne")
    assert not target.exists()
    assert not [p for p in tmp.iterdir() if p.name.startswith(".pdfatelier-")]


def test_atomic_output_rejects_empty_result(tmp):
    with pytest.raises(FichierInvalide):
        with fileio.atomic_output(tmp / "x.pdf"):
            pass
    assert not (tmp / "x.pdf").exists()


def test_unique_path(tmp):
    p = tmp / "a.pdf"
    p.write_bytes(b"1")
    assert fileio.unique_path(p).name == "a (2).pdf"
    (tmp / "a (2).pdf").write_bytes(b"1")
    assert fileio.unique_path(p).name == "a (3).pdf"


def test_open_pdf_errors(corrupted, not_a_pdf, empty_file, tmp):
    with pytest.raises(FichierInvalide):
        fileio.open_pdf(corrupted)
    with pytest.raises(FichierInvalide):
        fileio.open_pdf(not_a_pdf)
    with pytest.raises(FichierInvalide):
        fileio.open_pdf(empty_file)
    with pytest.raises(FichierIntrouvable):
        fileio.open_pdf(tmp / "absent.pdf")


def test_missing_output_folder(pdf3, tmp):
    with pytest.raises(FichierIntrouvable):
        fileio.check_output_path(tmp / "nope" / "x.pdf", [pdf3])


def test_human_size():
    assert fileio.human_size(500) == "500 octets"
    assert fileio.human_size(2048) == "2,0 Ko"
    assert fileio.human_size(5 * 1024 * 1024) == "5,0 Mo"
