"""Outils « Convertir » : images -> PDF, PDF -> images, documents -> PDF, PDF -> Word."""

from __future__ import annotations

from pathlib import Path
from typing import List

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QLineEdit, QRadioButton, QSlider, QSpinBox, QVBoxLayout)

from ..pdfview import PdfPicker
from ..widgets import DropZone, FileList, button, label
from .base import ToolPage
from ...core import convert, fileio, render
from ...core.images import MARGINS_MM, PAGE_FORMATS, ImageLayout, images_to_pdf
from ...core.ranges import parse_pages

IMG_FILTER = "Images (*.jpg *.jpeg *.png *.webp *.JPG *.JPEG *.PNG *.WEBP)"


def _image_thumb(path: str):
    px = QPixmap(path)
    if px.isNull():
        return None
    return px.scaled(88, 112, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def _image_desc(path: str) -> str:
    px = QPixmap(path)
    import os
    dims = f"{px.width()} × {px.height()} px  ·  " if not px.isNull() else "image illisible  ·  "
    return dims + fileio.human_size(os.path.getsize(path))


# ====================================================================== Images -> PDF
class ImagesToPdfTool(ToolPage):
    TOOL_ID = "images-pdf"
    TITLE = "Convertir des images en PDF"
    DESCRIPTION = "Transformez vos photos et images (JPG, PNG, WEBP) en un document PDF."
    ICON = "image"
    CATEGORY = "convertir"
    ACCEPTS = (".jpg", ".jpeg", ".png", ".webp")
    KEYWORDS = "photo jpg jpeg png webp image scanner"

    def build(self, body):
        self.drop = DropZone("Glissez vos images ici", "JPG, JPEG, PNG ou WEBP — plusieurs images à la fois",
                             list(self.ACCEPTS), dialog_filter=IMG_FILTER, compact=True)
        self.drop.filesDropped.connect(self.load_files)
        body.addWidget(self.drop)
        self.list = FileList(list(self.ACCEPTS), describe=_image_desc, thumb=_image_thumb)
        self.list.addRequested.connect(self.drop.browse)
        self.list.changed.connect(self.refresh_state)
        self.list.setMinimumHeight(260)
        body.addWidget(self.list, 1)

        opts = QFrame()
        opts.setObjectName("Card")
        g = QGridLayout(opts)
        g.setContentsMargins(16, 14, 16, 14)
        g.addWidget(label("Mise en page", "SectionTitle"), 0, 0, 1, 4)
        self.fmt = QComboBox()
        self.fmt.addItems(list(PAGE_FORMATS))
        self.orient = QComboBox()
        self.orient.addItem("Automatique (selon l'image)", "auto")
        self.orient.addItem("Portrait", "portrait")
        self.orient.addItem("Paysage", "paysage")
        self.fit = QComboBox()
        self.fit.addItem("Ajuster à la page (sans déformer)", "ajuster")
        self.fit.addItem("Remplir la page (rogner les bords)", "remplir")
        self.fit.addItem("Étirer sur toute la page", "etirer")
        self.fit.addItem("Taille réelle", "taille-reelle")
        self.margin = QComboBox()
        for k, v in MARGINS_MM.items():
            self.margin.addItem(k, v)
        self.margin.setCurrentIndex(1)
        g.addWidget(label("Format de page"), 1, 0)
        g.addWidget(self.fmt, 1, 1)
        g.addWidget(label("Orientation"), 1, 2)
        g.addWidget(self.orient, 1, 3)
        g.addWidget(label("Ajustement"), 2, 0)
        g.addWidget(self.fit, 2, 1)
        g.addWidget(label("Marges"), 2, 2)
        g.addWidget(self.margin, 2, 3)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        self.fmt.currentTextChanged.connect(lambda t: self.orient.setEnabled(PAGE_FORMATS[t] is not None))
        body.addWidget(opts)
        self.go = self.add_primary("Créer le PDF", "pdf", self.do_convert)
        self.refresh_state()

    def load_files(self, files: List[str]):
        self.list.add_files([f for f in files if Path(f).suffix.lower() in self.ACCEPTS])

    def reset(self):
        self.list.clear()
        self.banner.hide()

    def refresh_state(self):
        n = len(self.list.files())
        self.go.setEnabled(n > 0)
        self.status.setText("Ajoutez une ou plusieurs images." if n == 0 else
                            f"Le PDF comptera {n} page{'s' if n > 1 else ''} (une par image).")

    def do_convert(self):
        files = self.list.files()
        layout = ImageLayout(page_format=self.fmt.currentText(), orientation=self.orient.currentData(),
                             fit=self.fit.currentData(), margin_mm=self.margin.currentData())
        out = self.ask_save(fileio.suggested_output(files[0], "images", folder=Path(files[0]).parent)
                            .with_name(f"{Path(files[0]).stem} - converti.pdf"))
        if not out:
            return
        self.run(lambda progress: images_to_pdf(files, out, layout, progress),
                 lambda res: self.banner.success("PDF créé", f"« {Path(res).name} » a été créé.", [res]))


# ====================================================================== PDF -> images
class PdfToImagesTool(ToolPage):
    TOOL_ID = "pdf-images"
    TITLE = "Convertir un PDF en images"
    DESCRIPTION = "Enregistrez les pages en images JPG ou PNG, avec la qualité et la résolution de votre choix."
    ICON = "pdf2img"
    CATEGORY = "convertir"
    KEYWORDS = "jpg png image exporter capture"

    def build(self, body):
        self.picker = PdfPicker(self, thumb_size=120)
        self.picker.loaded.connect(lambda p: self.refresh_state())
        self.picker.grid.selectionChangedSignal.connect(self.refresh_state)
        body.addWidget(self.picker, 1)
        opts = QFrame()
        opts.setObjectName("Card")
        g = QGridLayout(opts)
        g.setContentsMargins(16, 14, 16, 14)
        g.addWidget(label("Options d'export", "SectionTitle"), 0, 0, 1, 4)
        self.fmt = QComboBox()
        self.fmt.addItem("JPG (photos, fichiers légers)", "jpg")
        self.fmt.addItem("PNG (qualité parfaite, texte net)", "png")
        self.dpi = QComboBox()
        for d, t in ((72, "72 DPI — écran, très léger"), (150, "150 DPI — standard"),
                     (200, "200 DPI — bonne qualité"), (300, "300 DPI — impression"),
                     (600, "600 DPI — très haute qualité")):
            self.dpi.addItem(t, d)
        self.dpi.setCurrentIndex(1)
        self.quality = QSlider(Qt.Horizontal)
        self.quality.setRange(30, 100)
        self.quality.setValue(90)
        self.q_label = label("90 %")
        self.quality.valueChanged.connect(lambda v: self.q_label.setText(f"{v} %"))
        self.fmt.currentIndexChanged.connect(lambda: self.quality.setEnabled(self.fmt.currentData() == "jpg"))
        g.addWidget(label("Format"), 1, 0)
        g.addWidget(self.fmt, 1, 1)
        g.addWidget(label("Résolution"), 1, 2)
        g.addWidget(self.dpi, 1, 3)
        g.addWidget(label("Qualité JPG"), 2, 0)
        qrow = QHBoxLayout()
        qrow.addWidget(self.quality, 1)
        qrow.addWidget(self.q_label)
        g.addLayout(qrow, 2, 1)
        self.which = QButtonGroup(self)
        self.r_all = QRadioButton("Toutes les pages")
        self.r_some = QRadioButton("Pages :")
        self.r_all.setChecked(True)
        self.which.addButton(self.r_all, 0)
        self.which.addButton(self.r_some, 1)
        self.pages = QLineEdit()
        self.pages.setPlaceholderText("ex. 1, 3-5 (ou sélectionnez les miniatures)")
        self.pages.textChanged.connect(lambda: (self.r_some.setChecked(True), self.refresh_state()))
        prow = QHBoxLayout()
        prow.addWidget(self.r_all)
        prow.addWidget(self.r_some)
        prow.addWidget(self.pages, 1)
        g.addWidget(label("Pages"), 2, 2)
        g.addLayout(prow, 2, 3)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        self.which.idToggled.connect(lambda *_: self.refresh_state())
        self.picker.grid.selectionChangedSignal.connect(self._from_grid)
        body.addWidget(opts)
        self.go = self.add_primary("Exporter en images", "pdf2img", self.do_export)
        self.refresh_state()

    def _from_grid(self):
        from ...core.ranges import format_pages
        sel = self.picker.grid.selected_pages()
        if sel:
            self.pages.setText(format_pages(sel))

    def load_files(self, files):
        self.picker.set_file(files[0])

    def reset(self):
        self.picker.clear()
        self.banner.hide()

    def _indices(self):
        if self.r_all.isChecked():
            return None
        return parse_pages(self.pages.text(), self.picker.count)

    def refresh_state(self):
        if not self.picker.path:
            self.go.setEnabled(False)
            self.status.setText("Choisissez un PDF.")
            return
        try:
            idx = self._indices()
            n = self.picker.count if idx is None else len(idx)
            self.go.setEnabled(True)
            self.status.setText(f"{n} image(s) seront créées.")
        except Exception as exc:
            self.go.setEnabled(False)
            self.status.setText(getattr(exc, "message", str(exc)))

    def do_export(self):
        src, pw = self.picker.path, self.picker.password
        idx = self._indices()
        folder = self.ask_folder(str(Path(src).parent))
        if not folder:
            return
        fmt, dpi, q = self.fmt.currentData(), self.dpi.currentData(), self.quality.value()
        self.run(lambda progress: render.pdf_to_images(src, folder, fmt, dpi, q, idx, pw, progress),
                 lambda files: self.banner.success("Export terminé",
                                                   f"{len(files)} image(s) créée(s) dans « {folder.name} ».", files))


# ====================================================================== Documents -> PDF
class DocumentsToPdfTool(ToolPage):
    TOOL_ID = "documents-pdf"
    TITLE = "Convertir des documents en PDF"
    DESCRIPTION = "Word, Excel, PowerPoint ou fichier texte (TXT) vers PDF."
    ICON = "doc2pdf"
    CATEGORY = "convertir"
    ACCEPTS = (".txt",) + tuple(convert.OFFICE_EXTENSIONS)
    KEYWORDS = "word excel powerpoint docx xlsx pptx txt texte office"

    def build(self, body):
        filt = "Documents (" + " ".join("*" + e for e in self.ACCEPTS) + ")"
        self.drop = DropZone("Glissez vos documents ici",
                             "Word (.docx, .doc), Excel (.xlsx, .xls), PowerPoint (.pptx, .ppt), texte (.txt)",
                             list(self.ACCEPTS), dialog_filter=filt, compact=True)
        self.drop.filesDropped.connect(self.load_files)
        body.addWidget(self.drop)
        self.lo_info = label("", "Muted", wrap=True)
        body.addWidget(self.lo_info)
        self.list = FileList(list(self.ACCEPTS), describe=self._desc)
        self.list.addRequested.connect(self.drop.browse)
        self.list.changed.connect(self.refresh_state)
        self.list.setMinimumHeight(240)
        body.addWidget(self.list, 1)
        self.go = self.add_primary("Convertir en PDF", "pdf", self.do_convert)
        self.refresh_state()

    def _desc(self, path):
        ext = Path(path).suffix.lower()
        kind = "Texte" if ext == ".txt" else convert.OFFICE_EXTENSIONS.get(ext, "?")
        import os
        return f"{kind}  ·  {fileio.human_size(os.path.getsize(path))}"

    def load_files(self, files):
        self.list.add_files([f for f in files if Path(f).suffix.lower() in self.ACCEPTS])

    def reset(self):
        self.list.clear()
        self.banner.hide()

    def refresh_state(self):
        lo = convert.find_libreoffice()
        if lo:
            self.lo_info.setText("✓ LibreOffice est installé : les conversions Word, Excel et PowerPoint sont disponibles.")
        else:
            self.lo_info.setText("ℹ︎ Les fichiers texte (.txt) se convertissent directement. Pour Word, Excel et "
                                 "PowerPoint, installez gratuitement LibreOffice (fr.libreoffice.org), puis revenez ici.")
        files = self.list.files()
        office = [f for f in files if Path(f).suffix.lower() != ".txt"]
        self.go.setEnabled(bool(files) and (bool(lo) or not office))
        if not files:
            self.status.setText("Ajoutez un ou plusieurs documents.")
        elif office and not lo:
            self.status.setText("LibreOffice est nécessaire pour les fichiers Word, Excel et PowerPoint.")
        else:
            self.status.setText(f"{len(files)} PDF seront créés (un par document).")

    def do_convert(self):
        files = self.list.files()
        if len(files) == 1:
            out = self.ask_save(fileio.suggested_output(files[0], "PDF").with_name(Path(files[0]).stem + ".pdf"))
            if not out:
                return
            targets = [out]
        else:
            folder = self.ask_folder(str(Path(files[0]).parent))
            if not folder:
                return
            targets = [fileio.unique_path(folder / (Path(f).stem + ".pdf")) for f in files]

        def job(progress):
            done = []
            n = len(files)
            for k, (src, dst) in enumerate(zip(files, targets)):
                sub = lambda f, m, k=k: progress((k + f) / n, m)
                if Path(src).suffix.lower() == ".txt":
                    done.append(convert.txt_to_pdf(src, dst, progress=sub))
                else:
                    done.append(convert.office_to_pdf(src, dst, progress=sub))
            return done
        self.run(job, lambda res: self.banner.success("Conversion terminée", f"{len(res)} PDF créé(s).", res))


# ====================================================================== PDF -> Word
class PdfToWordTool(ToolPage):
    TOOL_ID = "pdf-word"
    TITLE = "Convertir un PDF en Word"
    DESCRIPTION = "Récupérez le texte d'un PDF dans un document Word (.docx) modifiable."
    ICON = "pdf2word"
    CATEGORY = "convertir"
    KEYWORDS = "word docx modifier texte extraire"

    def build(self, body):
        self.picker = PdfPicker(self, thumb_size=110)
        self.picker.loaded.connect(lambda p: self.refresh_state())
        body.addWidget(self.picker, 1)
        body.addWidget(label(
            "À savoir : le texte et les paragraphes sont récupérés page par page. La mise en page "
            "complexe (colonnes, tableaux, images) n'est pas reproduite. Pour un PDF scanné, "
            "utilisez d'abord l'outil « Reconnaissance de texte (OCR) ».", "Muted", wrap=True))
        self.go = self.add_primary("Convertir en Word", "pdf2word", self.do_convert)
        self.refresh_state()

    def load_files(self, files):
        self.picker.set_file(files[0])

    def reset(self):
        self.picker.clear()
        self.banner.hide()

    def refresh_state(self):
        self.go.setEnabled(bool(self.picker.path))
        self.status.setText("" if self.picker.path else "Choisissez un PDF.")

    def do_convert(self):
        src, pw = self.picker.path, self.picker.password
        out = self.ask_save(fileio.unique_path(Path(src).with_suffix(".docx")), "Document Word (*.docx)")
        if not out:
            return
        self.run(lambda progress: convert.pdf_to_word(src, out, pw, progress),
                 lambda res: self.banner.success("Document Word créé", f"« {Path(res).name} » a été créé.", [res]))
