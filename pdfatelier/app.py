"""Point d'entrée de l'application graphique."""

from __future__ import annotations

import os
import sys
import traceback


def _install_excepthook():
    from PySide6.QtWidgets import QMessageBox

    def hook(exc_type, exc, tb):
        details = "".join(traceback.format_exception(exc_type, exc, tb))
        sys.stderr.write(details)
        try:
            box = QMessageBox()
            box.setIcon(QMessageBox.Warning)
            box.setWindowTitle("Erreur inattendue")
            box.setText("Une erreur inattendue est survenue. Vos fichiers d'origine n'ont pas été modifiés.")
            box.setDetailedText(details[-6000:])
            box.exec()
        except Exception:
            pass
    sys.excepthook = hook


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    from PySide6.QtCore import QCoreApplication, QLocale, QTranslator, QLibraryInfo, Qt
    from PySide6.QtGui import QFontDatabase, QIcon
    from PySide6.QtWidgets import QApplication

    from . import APP_NAME, BUNDLE_ID, ORG_NAME
    from .resources import resource_path

    QCoreApplication.setOrganizationName(ORG_NAME)
    QCoreApplication.setOrganizationDomain(BUNDLE_ID)
    QCoreApplication.setApplicationName(APP_NAME)
    from PySide6.QtCore import QEvent

    class Application(QApplication):
        """Reçoit les fichiers ouverts depuis le Finder (« Ouvrir avec », dépôt sur l'icône du Dock)."""
        pending: list = []
        window = None

        def event(self, e):
            if e.type() == QEvent.FileOpen and e.file():
                if self.window is not None:
                    self.window.home.files_dropped([e.file()])
                else:
                    self.pending.append(e.file())
                return True
            return super().event(e)

    app = Application(argv)
    app.setApplicationDisplayName(APP_NAME)
    QLocale.setDefault(QLocale(QLocale.French, QLocale.France))
    # Traductions françaises des boîtes de dialogue standard de Qt
    tr = QTranslator(app)
    if tr.load(QLocale(QLocale.French), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(tr)
    for f in resource_path("fonts").glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))
    icon_file = resource_path("icons", "app.png")
    if icon_file.exists():
        app.setWindowIcon(QIcon(str(icon_file)))
    from .ui.theme import STYLESHEET
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
    _install_excepthook()

    from .ui.main_window import MainWindow
    win = MainWindow()
    app.window = win
    win.show()
    if "--auto-test" in argv:
        return _auto_test(app, win)
    files = [a for a in argv[1:] if os.path.isfile(a)] + app.pending
    if files:
        win.home.files_dropped(files)
    return app.exec()


def _auto_test(app, win) -> int:
    """Vérification de l'application empaquetée : ouvre tous les outils et réalise
    une vraie fusion, une compression, une protection et un export d'images."""
    import tempfile
    from pathlib import Path
    from reportlab.pdfgen import canvas
    from .core import compress, merge, ocr, overlay, render, security
    from .ui.main_window import TOOL_CLASSES
    for cls in TOOL_CLASSES:
        win.open_tool(cls.TOOL_ID, [])
        app.processEvents()
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for name in ("a", "b"):
            c = canvas.Canvas(str(d / f"{name}.pdf"))
            c.drawString(72, 700, f"Document {name} — éàç")
            c.showPage()
            c.save()
        merged = merge.merge_pdfs([d / "a.pdf", d / "b.pdf"], d / "m.pdf")
        overlay.apply_elements(merged, [overlay.Element("text", 0, x=50, y=50, text="Signé", font="DejaVu Sans")],
                               d / "t.pdf")
        compress.compress_pdf(d / "t.pdf", d / "c.pdf")
        security.protect_pdf(d / "c.pdf", d / "p.pdf", "test1234")
        render.pdf_to_images(merged, d, fmt="png", dpi=50)
        assert "Signé" in render.page_text(d / "t.pdf", 0)
        engines = ocr.available_engines()
        print("Moteurs OCR disponibles :", engines or "aucun")
        if engines:
            from PIL import Image, ImageDraw, ImageFont
            from .resources import resource_path
            img = Image.new("RGB", (1400, 300), "white")
            font = ImageFont.truetype(str(resource_path("fonts", "DejaVuSans.ttf")), 72)
            ImageDraw.Draw(img).text((40, 100), "Bonjour le monde", fill="black", font=font)
            img.save(d / "ocr.png")
            res = ocr.ocr_images([d / "ocr.png"], d / "ocr.pdf", ["fr"])
            assert "Bonjour" in res.full_text, res.full_text
            assert "Bonjour" in render.page_text(d / "ocr.pdf", 0)
            print("OCR OK :", res.full_text.splitlines()[-1])
    print("AUTO-TEST OK")
    return 0


def _log_startup_error() -> None:
    """Écrit un rapport si l'application ne parvient pas à démarrer."""
    from pathlib import Path
    log_dir = Path.home() / "Library" / "Logs" / "PDF Atelier" if sys.platform == "darwin" \
        else Path.home() / ".pdfatelier" / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "erreur-demarrage.log").write_text(traceback.format_exc(), encoding="utf-8")
    except OSError:
        pass


def run() -> int:
    try:
        return main()
    except SystemExit:
        raise
    except BaseException:
        _log_startup_error()
        raise


if __name__ == "__main__":
    sys.exit(run())
