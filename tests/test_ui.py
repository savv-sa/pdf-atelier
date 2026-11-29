"""Tests de l'interface : chaque outil est piloté comme le ferait un utilisateur
(fichiers déposés, options choisies, clic sur le bouton principal) et le
fichier produit est vérifié."""

import time
from pathlib import Path

import pypdf
import pytest

from conftest import make_image, make_pdf, page_texts

QtWidgets = pytest.importorskip("PySide6.QtWidgets")
from PySide6.QtCore import QCoreApplication, QPointF, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402


@pytest.fixture(scope="session")
def app():
    QCoreApplication.setOrganizationName("PDFAtelierTests")
    a = QApplication.instance() or QApplication([])
    from pdfatelier.ui.theme import STYLESHEET
    a.setStyleSheet(STYLESHEET)
    return a


@pytest.fixture
def win(app):
    from pdfatelier.ui.main_window import MainWindow
    w = MainWindow()
    w.show()
    yield w
    w.close()


def wait(page, timeout=60):
    app = QApplication.instance()
    end = time.time() + timeout
    while True:
        app.processEvents()
        if page.task is None:
            break
        if time.time() > end:
            raise TimeoutError("opération trop longue")
        time.sleep(0.01)
    for _ in range(5):
        app.processEvents()


def click_primary(page, out=None, folder=None, monkeypatch=None, confirm=True):
    if out is not None:
        monkeypatch.setattr(page, "ask_save", lambda *a, **k: Path(out))
    if folder is not None:
        monkeypatch.setattr(page, "ask_folder", lambda *a, **k: Path(folder))
    monkeypatch.setattr(page, "confirm", lambda *a, **k: confirm)
    assert page.go.isEnabled(), page.status.text()
    page.go.click()
    wait(page)


def banner_ok(page):
    assert page.banner.isVisible() and page.banner.property("kind") == "success", page.banner.text.text()


def wait_thumbs(grid, timeout=10):
    app = QApplication.instance()
    end = time.time() + timeout
    while len(grid._base) < grid.count() and time.time() < end:
        app.processEvents()
        time.sleep(0.01)


# ------------------------------------------------------------------ navigation
def test_all_tools_open_and_home(win):
    from pdfatelier.ui.main_window import TOOL_CLASSES
    for cls in TOOL_CLASSES:
        win.open_tool(cls.TOOL_ID, [])
        assert win.stack.currentWidget() is win.tools[cls.TOOL_ID]
        # aucun bouton principal actif sans fichier : pas de bouton qui « ne fait rien »
        assert not win.tools[cls.TOOL_ID].go.isEnabled()
    win.home_btn.click()
    assert win.stack.currentWidget() is win.home


def test_home_search(win):
    win.home.filter("signer")
    visible = [c.tool_id for c in win.home.cards if c.isVisibleTo(win.home)]
    assert "signer" in visible and "fusionner" not in visible
    win.home.filter("zzzz")
    assert win.home.no_result.isVisibleTo(win.home)
    win.home.filter("")


def test_home_drop_single_choice_opens_tool(win, tmp):
    img = make_image(tmp / "a.png")
    # deux outils acceptent les images (Images -> PDF et OCR) : un menu s'ouvre ;
    # un fichier Word n'est accepté que par un seul outil : ouverture directe.
    import docx
    d = tmp / "lettre.docx"
    docx.Document().save(d)
    win.home.files_dropped([str(d)])
    assert win.stack.currentWidget() is win.tools["documents-pdf"]
    assert win.tools["documents-pdf"].list.files() == [str(d)]


# ------------------------------------------------------------------ outils essentiels
def test_ui_merge(win, tmp, monkeypatch):
    a, b = make_pdf(tmp / "a.pdf", 2, "A"), make_pdf(tmp / "b.pdf", 3, "B")
    win.open_tool("fusionner", [str(a), str(b)])
    page = win.tools["fusionner"]
    page.list.list.setCurrentRow(1)
    page.list.move_selected(-1)            # B avant A
    assert page.list.files() == [str(b), str(a)]
    out = tmp / "fusion.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    t = page_texts(out)
    assert len(t) == 5 and "B page 1" in t[0] and "A page 1" in t[3]


def test_ui_merge_rejects_corrupted(win, tmp, corrupted):
    win.open_tool("fusionner", [str(corrupted)])
    page = win.tools["fusionner"]
    assert page.list.files() == []
    assert page.banner.property("kind") == "error"


def test_ui_split(win, tmp, monkeypatch, pdf5):
    win.open_tool("diviser", [str(pdf5)])
    page = win.tools["diviser"]
    page.ranges.setText("1-2, 5")
    out = tmp / "split"
    out.mkdir()
    click_primary(page, folder=out, monkeypatch=monkeypatch)
    banner_ok(page)
    assert len(list(out.glob("*.pdf"))) == 2


def test_ui_delete(win, tmp, monkeypatch, pdf5):
    win.open_tool("supprimer", [str(pdf5)])
    page = win.tools["supprimer"]
    page.picker.grid.toggle_mark([1, 3])
    page.refresh_state()
    out = tmp / "del.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    assert len(page_texts(out)) == 3


def test_ui_delete_cancelled_confirmation(win, tmp, monkeypatch, pdf5):
    win.open_tool("supprimer", [str(pdf5)])
    page = win.tools["supprimer"]
    page.picker.grid.toggle_mark([0])
    page.refresh_state()
    out = tmp / "del.pdf"
    click_primary(page, out, monkeypatch=monkeypatch, confirm=False)
    assert not out.exists()


def test_ui_organize(win, tmp, monkeypatch, pdf5):
    win.open_tool("organiser", [str(pdf5)])
    page = win.tools["organiser"]
    g = page.picker.grid
    wait_thumbs(g)
    g.move_rows([4], -1)       # page 5 avant la page 4
    g.rotate_items([0], 90)
    g.toggle_mark([1])
    page.refresh_state()
    out = tmp / "org.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    t = page_texts(out)
    assert len(t) == 4
    assert "page 1" in t[0] and "page 3" in t[1] and "page 5" in t[2] and "page 4" in t[3]
    assert int(pypdf.PdfReader(str(out)).pages[0].get("/Rotate", 0)) == 90


def test_ui_rotate_selected(win, tmp, monkeypatch, pdf3):
    win.open_tool("pivoter", [str(pdf3)])
    page = win.tools["pivoter"]
    page.r_sel.setChecked(True)
    page.picker.grid.item(1).setSelected(True)
    page.preview_rotate(180)
    page.refresh_state()
    out = tmp / "rot.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    rots = [int(p.get("/Rotate", 0) or 0) for p in pypdf.PdfReader(str(out)).pages]
    assert rots == [0, 180, 0]


def test_ui_images_to_pdf(win, tmp, monkeypatch, images):
    win.open_tool("images-pdf", [str(p) for p in images])
    page = win.tools["images-pdf"]
    page.fmt.setCurrentText("A5")
    out = tmp / "img.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    assert len(pypdf.PdfReader(str(out)).pages) == 4


def test_ui_pdf_to_images(win, tmp, monkeypatch, pdf3):
    win.open_tool("pdf-images", [str(pdf3)])
    page = win.tools["pdf-images"]
    page.fmt.setCurrentIndex(1)  # PNG
    page.pages.setText("2-3")
    out = tmp / "imgs"
    out.mkdir()
    click_primary(page, folder=out, monkeypatch=monkeypatch)
    assert sorted(p.name for p in out.iterdir()) == ["trois pages - page 2.png", "trois pages - page 3.png"]


# ------------------------------------------------------------------ éditeur
def _editor(win, tid, path):
    win.open_tool(tid, [str(path)])
    return win.tools[tid]


def test_ui_editor_text_date_checkbox(win, tmp, monkeypatch, pdf3):
    from pdfatelier.ui.tools import editor as ed
    page = _editor(win, "modifier", pdf3)
    monkeypatch.setattr(ed.QInputDialog, "getMultiLineText", staticmethod(lambda *a, **k: ("Bonjour Amir", True)))
    page.p_size.setValue(20)
    page.p_color.set_color("#CC0000")
    page.set_tool("text")
    t = page.view.template
    from pdfatelier.core.overlay import Element
    page.view.created.emit(Element("text", 0, x=100, y=200, size=t.size, color=t.color))
    page.set_tool("date")
    page.view.created.emit(Element("date", 0, x=100, y=300))
    page.set_tool("checkbox")
    page.view.created.emit(Element("checkbox", 0, x=100, y=400, size=14))
    page.show_page(2)
    page.view.created.emit(Element("textbox", 2, x=50, y=50, w=200, h=60))  # outil zone de texte
    assert sum(len(v) for v in page.items.values()) == 4
    # précision : on place le texte à 20 mm / 30 mm via le panneau
    it = page.items[0][0]
    page.view.scene().clearSelection()
    page.show_page(0)
    it.setSelected(True)
    page.g_x.setValue(20)
    page.g_y.setValue(30)
    assert abs(it.pos().x() - 20 * ed.MM) < 0.5
    out = tmp / "mod.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    t = page_texts(out)
    import datetime as dt
    assert "Bonjour Amir" in t[0] and dt.date.today().strftime("%d/%m/%Y") in t[0]
    assert "Bonjour Amir" in t[2]
    # l'original n'a pas bougé
    assert "Bonjour" not in page_texts(pdf3)[0]


def test_ui_editor_undo_delete(win, pdf3):
    from pdfatelier.core.overlay import Element
    page = _editor(win, "annoter", pdf3)
    page.view.created.emit(Element("rect", 0, x=10, y=10, w=50, h=50))
    page.view.created.emit(Element("ellipse", 0, x=100, y=10, w=50, h=50))
    assert len(page.items[0]) == 2
    page.undo()
    assert len(page.items[0]) == 1
    page.items[0][0].setSelected(True)
    page.delete_selected()
    assert page.items[0] == []
    page.undo()
    assert len(page.items[0]) == 1


def test_ui_annotations(win, tmp, monkeypatch, pdf3):
    from pdfatelier.core.overlay import Element
    from pdfatelier.ui.tools import editor as ed
    page = _editor(win, "annoter", pdf3)
    monkeypatch.setattr(ed.QInputDialog, "getMultiLineText", staticmethod(lambda *a, **k: ("À revoir", True)))
    for el in (Element("highlight", 0, x=60, y=100, w=200, h=30, color="#FFE600"),
               Element("note", 0, x=400, y=100), Element("ink", 0, x=0, y=0, points=[(10, 10), (40, 60), (90, 20)]),
               Element("arrow", 0, x=100, y=500, x2=300, y2=450), Element("line", 0, x=100, y=600, x2=300, y2=600),
               Element("rect", 0, x=50, y=650, w=100, h=50), Element("ellipse", 0, x=200, y=650, w=100, h=50)):
        page.view.created.emit(el)
    out = tmp / "annot.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    annots = [a.get_object() for a in pypdf.PdfReader(str(out)).pages[0]["/Annots"]]
    assert any(a["/Subtype"] == "/Text" and a["/Contents"] == "À revoir" for a in annots)


def test_ui_view_drag_creates_rect(win, pdf3):
    """Simule un vrai tracé à la souris dans la vue."""
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QMouseEvent
    page = _editor(win, "annoter", pdf3)
    page.set_tool("rect")
    v = page.view
    a = v.mapFromScene(QPointF(100, 100))
    b = v.mapFromScene(QPointF(200, 180))
    for typ, pos in ((QMouseEvent.MouseButtonPress, a), (QMouseEvent.MouseMove, b), (QMouseEvent.MouseButtonRelease, b)):
        ev = QMouseEvent(typ, QPointF(pos), QPointF(v.viewport().mapToGlobal(pos)), Qt.LeftButton,
                         Qt.LeftButton, Qt.NoModifier)
        {QMouseEvent.MouseButtonPress: v.mousePressEvent, QMouseEvent.MouseMove: v.mouseMoveEvent,
         QMouseEvent.MouseButtonRelease: v.mouseReleaseEvent}[typ](ev)
    items = page.items[0]
    assert len(items) == 1 and items[0].el.kind == "rect"
    el = items[0].to_element()
    assert abs(el.x - 100) < 3 and abs(el.w - 100) < 3 and abs(el.h - 80) < 3


def test_ui_signature(win, tmp, monkeypatch, pdf3):
    from PySide6.QtCore import QPointF
    from pdfatelier.ui import signature as sg
    from pdfatelier.ui.tools import editor as ed
    from pdfatelier.core.overlay import Element
    # la fenêtre de signature : on dessine réellement sur le pavé
    dlg = sg.SignatureDialog()
    dlg.tabs.setCurrentIndex(0)
    pad = dlg.pad
    pad.resize(520, 200)
    from PySide6.QtGui import QPainterPath
    path = QPainterPath(QPointF(30, 120))
    for x in range(30, 400, 10):
        path.lineTo(QPointF(x, 100 + (x % 40)))
    pad.strokes.append(path)
    png = pad.to_png()
    assert png[:4] == b"\x89PNG"
    page = _editor(win, "signer", pdf3)
    monkeypatch.setattr(page, "_ask_signature", lambda: png)
    page.view.created.emit(Element("signature", 0, x=300, y=650))
    it = page.items[0][0]
    assert it.el.kind == "image" and it.el.w == 160
    out = tmp / "signe.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    from pdfatelier.core import render
    img = render.render_page(out, 0, dpi=72)
    box = img.crop((220, 600, 380, 700))
    assert min(c for _n, c in box.getcolors(1 << 20))[0] < 100  # de l'encre est bien visible


def test_ui_forms(win, tmp, monkeypatch, form_pdf):
    page = _editor(win, "modifier", form_pdf)
    assert {f.name for f in page.form_fields} >= {"nom", "ville", "accepte", "pays"}
    page.form_widgets["nom"].setText("Amir")
    page.form_widgets["accepte"].setChecked(True)
    page.form_widgets["pays"].setCurrentText("Belgique")
    page.refresh_state()
    out = tmp / "rempli.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    vals = {k: v.get("/V") for k, v in pypdf.PdfReader(str(out)).get_fields().items()}
    assert vals["nom"] == "Amir" and vals["pays"] == "Belgique" and vals["accepte"] not in (None, "/Off")


# ------------------------------------------------------------------ outils avancés
def test_ui_compress(win, tmp, monkeypatch, images):
    from pdfatelier.core.images import images_to_pdf
    src = images_to_pdf(images, tmp / "src.pdf")
    win.open_tool("compresser", [str(src)])
    page = win.tools["compresser"]
    out = tmp / "c.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    assert page.result.isVisibleTo(page) and out.exists()


def test_ui_protect_then_unlock(win, tmp, monkeypatch, pdf3):
    win.open_tool("proteger", [str(pdf3)])
    page = win.tools["proteger"]
    page.pw1.setText("secret12")
    page.pw2.setText("different")
    assert not page.go.isEnabled()
    page.pw2.setText("secret12")
    out = tmp / "p.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    assert pypdf.PdfReader(str(out)).is_encrypted
    win.open_tool("deverrouiller", [str(out)])
    un = win.tools["deverrouiller"]
    un.pw.setText("mauvais")
    out2 = tmp / "u.pdf"
    click_primary(un, out2, monkeypatch=monkeypatch)
    assert un.banner.property("kind") == "error" and not out2.exists()
    un.pw.setText("secret12")
    click_primary(un, out2, monkeypatch=monkeypatch)
    banner_ok(un)
    assert not pypdf.PdfReader(str(out2)).is_encrypted


def test_ui_protected_file_asks_password(win, tmp, monkeypatch, pdf3):
    from pdfatelier.core.security import protect_pdf
    from pdfatelier.ui.tools import base
    locked = protect_pdf(pdf3, tmp / "l.pdf", "motdepasse")
    answers = iter([("faux", True), ("motdepasse", True)])
    monkeypatch.setattr(base.QInputDialog, "getText", staticmethod(lambda *a, **k: next(answers)))
    win.open_tool("pivoter", [str(locked)])
    page = win.tools["pivoter"]
    assert page.picker.path == str(locked) and page.picker.count == 3


@pytest.mark.skipif(not __import__("pdfatelier.core.ocr", fromlist=["x"]).available_engines(),
                    reason="aucun moteur OCR")
def test_ui_ocr(win, tmp, monkeypatch, scanned_pdf):
    win.open_tool("ocr", [str(scanned_pdf)])
    page = win.tools["ocr"]
    out = tmp / "ocr.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    assert "Bonjour" in page.text.toPlainText()
    assert page.copy.isEnabled()


def test_ui_txt_to_pdf_and_pdf_to_word(win, tmp, monkeypatch, pdf3):
    txt = tmp / "notes.txt"
    txt.write_text("Liste de courses : pain, café", encoding="utf-8")
    win.open_tool("documents-pdf", [str(txt)])
    page = win.tools["documents-pdf"]
    out = tmp / "notes.pdf"
    click_primary(page, out, monkeypatch=monkeypatch)
    banner_ok(page)
    assert "café" in page_texts(out)[0]
    win.open_tool("pdf-word", [str(pdf3)])
    pw = win.tools["pdf-word"]
    docx_out = tmp / "w.docx"
    click_primary(pw, docx_out, monkeypatch=monkeypatch)
    banner_ok(pw)
    assert docx_out.stat().st_size > 1000


def test_ui_cancel_long_operation(win, tmp, monkeypatch):
    big = make_pdf(tmp / "gros.pdf", 400, "G")
    win.open_tool("pivoter", [str(big)])
    page = win.tools["pivoter"]
    page.preview_rotate(90)
    out = tmp / "r.pdf"
    monkeypatch.setattr(page, "ask_save", lambda *a, **k: out)
    page.go.click()
    page.cancel_task()
    wait(page)
    kind = page.banner.property("kind")
    # soit l'annulation a eu lieu (aucun fichier), soit l'opération était déjà finie
    assert (kind == "info" and not out.exists()) or (kind == "success" and out.exists())


def test_ui_error_message_is_readable(win, tmp, monkeypatch, pdf3):
    win.open_tool("diviser", [str(pdf3)])
    page = win.tools["diviser"]
    page.ranges.setText("1-99")
    assert not page.go.isEnabled()
    assert "n'existe pas" in page.status.text()
