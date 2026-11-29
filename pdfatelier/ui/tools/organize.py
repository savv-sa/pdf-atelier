"""Outils « Organiser » : fusionner, diviser, supprimer, organiser, faire pivoter."""

from __future__ import annotations

import os
from pathlib import Path
from typing import List

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLineEdit,
                               QRadioButton, QSpinBox, QVBoxLayout, QWidget)

from ..pdfview import PdfPicker
from ..widgets import DropZone, FileList, button, label, tool_button
from .base import ToolPage
from ...core import fileio, merge, pages
from ...core.ranges import format_pages, parse_pages, parse_ranges


def _describe_pdf(page: ToolPage):
    def describe(path: str) -> str:
        n = fileio.page_count(path, page.passwords.get(path))
        return f"{n} page{'s' if n > 1 else ''}  ·  {fileio.human_size(os.path.getsize(path))}"
    return describe


# ====================================================================== Fusionner
class MergeTool(ToolPage):
    TOOL_ID = "fusionner"
    TITLE = "Fusionner des PDF"
    DESCRIPTION = "Réunissez plusieurs PDF en un seul document, dans l'ordre de votre choix."
    ICON = "merge"
    CATEGORY = "organiser"
    KEYWORDS = "assembler combiner joindre regrouper"

    def build(self, body):
        self.drop = DropZone("Glissez vos PDF ici", "Ajoutez au moins deux fichiers. Vous pourrez ensuite changer leur ordre.",
                             [".pdf"], dialog_filter="Documents PDF (*.pdf)", compact=True)
        self.drop.filesDropped.connect(self.load_files)
        body.addWidget(self.drop)
        self.list = FileList([".pdf"], describe=_describe_pdf(self))
        self.list.addRequested.connect(self.drop.browse)
        self.list.changed.connect(self.refresh_state)
        self.list.setMinimumHeight(280)
        self.list.list.model().rowsInserted.connect(lambda *a: None)
        body.addWidget(self.list, 1)
        self.go = self.add_primary("Fusionner les PDF", "merge", self.do_merge)
        self.refresh_state()

    def load_files(self, files: List[str]):
        ok = [f for f in files if self.ensure_readable(f)]
        if ok:
            self.list.add_files(ok)

    def reset(self):
        self.list.clear()
        self.banner.hide()

    def refresh_state(self):
        files = self.list.files()
        self.go.setEnabled(len(files) >= 2)
        if len(files) < 2:
            self.status.setText("Ajoutez au moins deux fichiers PDF.")
        else:
            try:
                total = sum(fileio.page_count(f, self.passwords.get(f)) for f in files)
                self.status.setText(f"Le document final comptera {total} pages.")
            except Exception:
                self.status.setText("")

    def do_merge(self):
        files = self.list.files()
        out = self.ask_save(fileio.suggested_output(files[0], "fusionné"))
        if not out:
            return
        pw = dict(self.passwords)
        self.run(lambda progress: merge.merge_pdfs(files, out, progress, passwords=pw),
                 lambda res: self.banner.success("Fusion réussie",
                                                 f"Le fichier « {Path(res).name} » a été créé.", [res]),
                 "Fusion en cours…")


# ====================================================================== Diviser
class SplitTool(ToolPage):
    TOOL_ID = "diviser"
    TITLE = "Diviser un PDF"
    DESCRIPTION = "Extrayez des pages ou découpez un document en plusieurs fichiers."
    ICON = "split"
    CATEGORY = "organiser"
    KEYWORDS = "séparer découper extraire scinder"

    def build(self, body):
        self.picker = PdfPicker(self, thumb_size=120)
        self.picker.loaded.connect(lambda p: self.refresh_state())
        self.picker.grid.selectionChangedSignal.connect(self._sync_from_grid)
        body.addWidget(self.picker, 1)

        opts = QFrame()
        opts.setObjectName("Card")
        g = QGridLayout(opts)
        g.setContentsMargins(16, 14, 16, 14)
        g.addWidget(label("Comment voulez-vous diviser le document ?", "SectionTitle"), 0, 0, 1, 3)
        self.mode = QButtonGroup(self)
        self.r_ranges = QRadioButton("Par plages de pages : un fichier par plage")
        self.r_extract = QRadioButton("Extraire les pages choisies dans un seul fichier")
        self.r_every = QRadioButton("Toutes les")
        self.r_single = QRadioButton("Une page par fichier")
        for i, r in enumerate((self.r_ranges, self.r_extract, self.r_every, self.r_single)):
            self.mode.addButton(r, i)
        self.r_ranges.setChecked(True)
        self.ranges = QLineEdit()
        self.ranges.setPlaceholderText("Exemple : 1-3, 5, 8-fin")
        self.ranges.textChanged.connect(self.refresh_state)
        self.every = QSpinBox()
        self.every.setRange(1, 10000)
        self.every.setValue(2)
        self.every.setSuffix(" pages")
        g.addWidget(self.r_ranges, 1, 0)
        g.addWidget(self.r_extract, 2, 0)
        g.addWidget(label("Pages :"), 1, 1, 2, 1, Qt.AlignRight)
        g.addWidget(self.ranges, 1, 2, 2, 1)
        row = QHBoxLayout()
        row.addWidget(self.r_every)
        row.addWidget(self.every)
        row.addWidget(label("dans chaque fichier"))
        row.addStretch()
        g.addLayout(row, 3, 0, 1, 3)
        g.addWidget(self.r_single, 4, 0)
        g.addWidget(label("Astuce : vous pouvez aussi sélectionner les pages dans les miniatures "
                          "(⌘ ou ⇧ pour en choisir plusieurs).", "Muted", wrap=True), 5, 0, 1, 3)
        g.setColumnStretch(2, 1)
        self.mode.idToggled.connect(lambda *_: self.refresh_state())
        body.addWidget(opts)
        self.go = self.add_primary("Diviser le PDF", "split", self.do_split)
        self.refresh_state()

    def load_files(self, files):
        self.picker.set_file(files[0])

    def reset(self):
        self.picker.clear()
        self.ranges.clear()
        self.banner.hide()

    def _sync_from_grid(self):
        sel = self.picker.grid.selected_pages()
        if sel:
            self.ranges.setText(format_pages(sel))

    def refresh_state(self):
        if not self.picker.path:
            self.go.setEnabled(False)
            self.status.setText("Choisissez un PDF à diviser.")
            return
        mode = self.mode.checkedId()
        self.ranges.setEnabled(mode in (0, 1))
        self.every.setEnabled(mode == 2)
        n = self.picker.count
        try:
            if mode == 0:
                groups = parse_ranges(self.ranges.text(), n)
                msg = f"{len(groups)} fichier(s) seront créés."
            elif mode == 1:
                pg = parse_pages(self.ranges.text(), n)
                msg = f"1 fichier de {len(pg)} page(s) sera créé."
            elif mode == 2:
                msg = f"{-(-n // self.every.value())} fichier(s) seront créés."
            else:
                msg = f"{n} fichier(s) seront créés."
            self.go.setEnabled(True)
            self.status.setText(msg)
        except Exception as exc:
            self.go.setEnabled(False)
            self.status.setText(getattr(exc, "message", str(exc)) if self.ranges.text() else
                                "Indiquez les pages à extraire.")

    def do_split(self):
        src, pw, n = self.picker.path, self.picker.password, self.picker.count
        mode = self.mode.checkedId()
        if mode == 1:
            pg = parse_pages(self.ranges.text(), n)
            out = self.ask_save(fileio.suggested_output(src, f"pages {format_pages(pg)}"))
            if not out:
                return
            self.run(lambda progress: pages.extract_pages(src, pg, out, pw, progress),
                     lambda res: self.banner.success("Extraction réussie", f"« {Path(res).name} » a été créé.", [res]))
            return
        folder = self.ask_folder(str(Path(src).parent))
        if not folder:
            return
        if mode == 0:
            groups = parse_ranges(self.ranges.text(), n)
            fn = lambda progress: pages.split_by_groups(src, groups, folder, password=pw, progress=progress)
        else:
            every = 1 if mode == 3 else self.every.value()
            fn = lambda progress: pages.split_every(src, every, folder, pw, progress)
        self.run(fn, lambda files: self.banner.success(
            "Division réussie", f"{len(files)} fichier(s) créé(s) dans « {folder.name} ».", files))


# ====================================================================== Supprimer des pages
class DeletePagesTool(ToolPage):
    TOOL_ID = "supprimer"
    TITLE = "Supprimer des pages"
    DESCRIPTION = "Sélectionnez les pages à retirer. Une nouvelle version est enregistrée, l'original reste intact."
    ICON = "trash"
    CATEGORY = "organiser"
    KEYWORDS = "retirer enlever effacer pages"

    def build(self, body):
        self.picker = PdfPicker(self, thumb_size=140)
        self.picker.loaded.connect(lambda p: self.refresh_state())
        self.picker.grid.selectionChangedSignal.connect(self.refresh_state)
        self.picker.grid.itemDoubleClicked.connect(lambda it: self.picker.grid.toggle_mark([self.picker.grid.row(it)]))
        body.addWidget(self.picker, 1)
        bar = QHBoxLayout()
        self.b_mark = button("Marquer / démarquer la sélection", "trash")
        self.b_mark.clicked.connect(lambda: (self.picker.grid.toggle_mark(self.picker.grid.selected_rows()),
                                             self.refresh_state()))
        self.b_none = button("Tout démarquer")
        self.b_none.clicked.connect(lambda: (self.picker.grid.toggle_mark(range(self.picker.grid.count()), False),
                                             self.refresh_state()))
        bar.addWidget(self.b_mark)
        bar.addWidget(self.b_none)
        bar.addWidget(label("Double-cliquez sur une page pour la marquer.", "Muted"))
        bar.addStretch()
        body.addLayout(bar)
        self.go = self.add_primary("Supprimer les pages marquées", "trash", self.do_delete)
        self.refresh_state()

    def load_files(self, files):
        self.picker.set_file(files[0])

    def reset(self):
        self.picker.clear()
        self.banner.hide()

    def refresh_state(self):
        has = bool(self.picker.path)
        self.b_mark.setEnabled(has and bool(self.picker.grid.selected_rows()))
        self.b_none.setEnabled(has)
        marked = self.picker.grid.marked_pages() if has else []
        self.go.setEnabled(bool(marked) and len(marked) < self.picker.count)
        if not has:
            self.status.setText("Choisissez un PDF.")
        elif not marked:
            self.status.setText("Sélectionnez les pages à supprimer, puis cliquez sur « Marquer ».")
        elif len(marked) >= self.picker.count:
            self.status.setText("Impossible de supprimer toutes les pages.")
        else:
            self.status.setText(f"{len(marked)} page(s) marquée(s) : {format_pages(marked)}")

    def do_delete(self):
        marked = self.picker.grid.marked_pages()
        if not self.confirm("Supprimer ces pages ?",
                            f"Les pages {format_pages(marked)} seront retirées de la nouvelle version.\n"
                            "Votre fichier d'origine ne sera pas modifié.", "Supprimer"):
            return
        src, pw = self.picker.path, self.picker.password
        out = self.ask_save(fileio.suggested_output(src, "pages supprimées"))
        if not out:
            return
        self.run(lambda progress: pages.delete_pages(src, marked, out, pw, progress),
                 lambda res: self.banner.success("Pages supprimées", f"« {Path(res).name} » a été créé.", [res]))


# ====================================================================== Organiser
class OrganizeTool(ToolPage):
    TOOL_ID = "organiser"
    TITLE = "Organiser les pages"
    DESCRIPTION = "Faites glisser les miniatures pour changer l'ordre, faites pivoter ou retirez des pages."
    ICON = "grid"
    CATEGORY = "organiser"
    KEYWORDS = "réorganiser ordre déplacer trier miniatures"

    def build(self, body):
        self.picker = PdfPicker(self, reorderable=True, thumb_size=140)
        self.picker.loaded.connect(lambda p: self.refresh_state())
        g = self.picker.grid
        g.selectionChangedSignal.connect(self.refresh_state)
        g.orderChanged.connect(self.refresh_state)
        bar = QHBoxLayout()
        self.tb = []
        for ic, tip, fn in (
            ("left", "Déplacer vers la gauche", lambda: g.move_rows(g.selected_rows(), -1)),
            ("right", "Déplacer vers la droite", lambda: g.move_rows(g.selected_rows(), 1)),
            ("rotate-left", "Pivoter à gauche (90°)", lambda: g.rotate_items(g.selected_rows(), 270)),
            ("rotate-right", "Pivoter à droite (90°)", lambda: g.rotate_items(g.selected_rows(), 90)),
            ("trash", "Marquer pour suppression", lambda: g.toggle_mark(g.selected_rows())),
        ):
            b = tool_button(ic, tip)
            b.clicked.connect(fn)
            bar.addWidget(b)
            self.tb.append(b)
        self.b_all = button("Tout sélectionner")
        self.b_all.clicked.connect(g.selectAll)
        self.b_reset = button("Annuler les changements")
        self.b_reset.clicked.connect(lambda: self.picker.set_file(self.picker.path))
        bar.addWidget(self.b_all)
        bar.addWidget(self.b_reset)
        bar.addStretch()
        body.addLayout(bar)
        body.addWidget(self.picker, 1)
        self.go = self.add_primary("Enregistrer le nouvel ordre", "save", self.do_save)
        self.refresh_state()

    def load_files(self, files):
        self.picker.set_file(files[0])

    def reset(self):
        self.picker.clear()
        self.banner.hide()

    def refresh_state(self):
        has = bool(self.picker.path)
        sel = bool(self.picker.grid.selected_rows()) if has else False
        for b in self.tb:
            b.setEnabled(sel)
        self.b_all.setEnabled(has)
        self.b_reset.setEnabled(has)
        mod = has and self.picker.grid.is_modified()
        remaining = len(self.picker.grid.page_specs()) if has else 0
        self.go.setEnabled(bool(mod) and remaining > 0)
        if not has:
            self.status.setText("Choisissez un PDF.")
        elif not mod:
            self.status.setText("Glissez les pages pour changer leur ordre. Sélection multiple : ⌘ ou ⇧.")
        elif remaining == 0:
            self.status.setText("Le document ne peut pas être vide.")
        else:
            self.status.setText(f"Modifications prêtes : le document final comptera {remaining} page(s).")

    def do_save(self):
        src, pw = self.picker.path, self.picker.password
        specs = self.picker.grid.page_specs()
        out = self.ask_save(fileio.suggested_output(src, "réorganisé"))
        if not out:
            return
        self.run(lambda progress: pages.build_document(src, specs, out, pw, progress),
                 lambda res: self.banner.success("Document enregistré", f"« {Path(res).name} » a été créé.", [res]))


# ====================================================================== Pivoter
class RotateTool(ToolPage):
    TOOL_ID = "pivoter"
    TITLE = "Faire pivoter des pages"
    DESCRIPTION = "Tournez tout le document ou seulement les pages sélectionnées."
    ICON = "rotate"
    CATEGORY = "organiser"
    KEYWORDS = "tourner rotation orientation paysage portrait"

    def build(self, body):
        self.picker = PdfPicker(self, thumb_size=140)
        self.picker.loaded.connect(lambda p: self.refresh_state())
        g = self.picker.grid
        g.selectionChangedSignal.connect(self.refresh_state)
        g.orderChanged.connect(self.refresh_state)
        body.addWidget(self.picker, 1)
        opts = QFrame()
        opts.setObjectName("Card")
        lay = QHBoxLayout(opts)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(label("Appliquer à :", "SectionTitle"))
        self.target = QButtonGroup(self)
        self.r_sel = QRadioButton("Pages sélectionnées")
        self.r_all = QRadioButton("Tout le document")
        self.r_all.setChecked(True)
        self.target.addButton(self.r_all, 0)
        self.target.addButton(self.r_sel, 1)
        lay.addWidget(self.r_all)
        lay.addWidget(self.r_sel)
        lay.addSpacing(20)
        self.rot_buttons = []
        for angle, text, ic in ((90, "90° à droite", "rotate-right"), (180, "180°", "rotate-right"),
                                (270, "90° à gauche", "rotate-left")):
            b = button(text, ic)
            b.clicked.connect(lambda _=False, a=angle: self.preview_rotate(a))
            lay.addWidget(b)
            self.rot_buttons.append(b)
        lay.addStretch()
        body.addWidget(opts)
        self.target.idToggled.connect(lambda *_: self.refresh_state())
        self.go = self.add_primary("Enregistrer", "save", self.do_save)
        self.refresh_state()

    def load_files(self, files):
        self.picker.set_file(files[0])

    def reset(self):
        self.picker.clear()
        self.banner.hide()

    def preview_rotate(self, angle):
        g = self.picker.grid
        rows = g.selected_rows() if self.r_sel.isChecked() else list(range(g.count()))
        if not rows:
            self.banner.info("Aucune page sélectionnée", "Cliquez sur les pages à faire pivoter.")
            return
        g.rotate_items(rows, angle)

    def refresh_state(self):
        has = bool(self.picker.path)
        sel_ok = self.r_all.isChecked() or bool(self.picker.grid.selected_rows())
        for b in self.rot_buttons:
            b.setEnabled(has and sel_ok)
        mod = has and self.picker.grid.is_modified()
        self.go.setEnabled(bool(mod))
        if not has:
            self.status.setText("Choisissez un PDF.")
        elif not mod:
            self.status.setText("Choisissez un angle : l'aperçu se met à jour, puis enregistrez.")
        else:
            n = sum(1 for _i, r in self.picker.grid.page_specs() if r)
            self.status.setText(f"{n} page(s) pivotée(s). Cliquez sur « Enregistrer ».")

    def do_save(self):
        src, pw = self.picker.path, self.picker.password
        specs = self.picker.grid.page_specs()
        out = self.ask_save(fileio.suggested_output(src, "pivoté"))
        if not out:
            return
        self.run(lambda progress: pages.build_document(src, specs, out, pw, progress),
                 lambda res: self.banner.success("Rotation enregistrée", f"« {Path(res).name} » a été créé.", [res]))
