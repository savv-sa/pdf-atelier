"""Outils « Optimiser et sécuriser » : compresser, OCR, protéger, retirer une protection."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QLineEdit, QPlainTextEdit, QRadioButton, QVBoxLayout)

from ..pdfview import PdfPicker
from ..widgets import DropZone, button, label
from .base import ToolPage
from ...core import compress, fileio, ocr, security
from ...core.fileio import human_size


# ====================================================================== Compresser
class CompressTool(ToolPage):
    TOOL_ID = "compresser"
    TITLE = "Compresser un PDF"
    DESCRIPTION = "Réduisez la taille du fichier pour l'envoyer plus facilement par e-mail."
    ICON = "compress"
    CATEGORY = "securite"
    KEYWORDS = "réduire alléger taille poids optimiser email"

    def build(self, body):
        self.picker = PdfPicker(self, show_grid=False)
        self.picker.loaded.connect(lambda p: self.refresh_state())
        body.addWidget(self.picker)
        opts = QFrame()
        opts.setObjectName("Card")
        lay = QVBoxLayout(opts)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.addWidget(label("Niveau de compression", "SectionTitle"))
        self.levels = QButtonGroup(self)
        for i, (key, lv) in enumerate(compress.LEVELS.items()):
            r = QRadioButton(f"{lv.label} — {lv.description}")
            r.setProperty("key", key)
            self.levels.addButton(r, i)
            lay.addWidget(r)
            if key == "recommandee":
                r.setChecked(True)
        lay.addWidget(label("Le texte reste net à tous les niveaux : seules les images sont allégées.", "Muted"))
        body.addWidget(opts)
        self.result = QFrame()
        self.result.setObjectName("Card")
        rl = QHBoxLayout(self.result)
        rl.setContentsMargins(16, 14, 16, 14)
        self.before = label("", "SectionTitle")
        self.after = label("", "SectionTitle")
        self.gain = label("", "PageTitle")
        for t, w in (("Avant", self.before), ("Après", self.after)):
            c = QVBoxLayout()
            c.addWidget(label(t, "Muted"))
            c.addWidget(w)
            rl.addLayout(c)
            rl.addSpacing(30)
        c = QVBoxLayout()
        c.addWidget(label("Gain", "Muted"))
        c.addWidget(self.gain)
        rl.addLayout(c)
        rl.addStretch()
        self.result.hide()
        body.addWidget(self.result)
        body.addStretch()
        self.go = self.add_primary("Compresser", "compress", self.do_compress)
        self.refresh_state()

    def load_files(self, files):
        self.picker.set_file(files[0])
        self.result.hide()

    def reset(self):
        self.picker.clear()
        self.result.hide()
        self.banner.hide()

    def refresh_state(self):
        self.go.setEnabled(bool(self.picker.path))
        if self.picker.path:
            import os
            self.status.setText(f"Taille actuelle : {human_size(os.path.getsize(self.picker.path))}")
        else:
            self.status.setText("Choisissez un PDF.")

    def do_compress(self):
        src, pw = self.picker.path, self.picker.password
        key = self.levels.checkedButton().property("key")
        out = self.ask_save(fileio.suggested_output(src, "compressé"))
        if not out:
            return

        def done(res: compress.CompressionResult):
            self.before.setText(human_size(res.size_before))
            self.after.setText(human_size(res.size_after))
            pct = round(res.saved_ratio * 100)
            self.gain.setText(f"−{pct} %" if pct > 0 else "0 %")
            self.result.show()
            if pct > 0:
                self.banner.success("Compression réussie",
                                    f"Le fichier est passé de {human_size(res.size_before)} à {human_size(res.size_after)}.",
                                    [res.output])
            else:
                self.banner.success("Ce fichier est déjà optimisé",
                                    "Aucune réduction n'était possible : une copie identique a été enregistrée.",
                                    [res.output])
        self.run(lambda progress: compress.compress_pdf(src, out, key, pw, progress), done)


# ====================================================================== OCR
class OcrTool(ToolPage):
    TOOL_ID = "ocr"
    TITLE = "Reconnaissance de texte (OCR)"
    DESCRIPTION = ("Rendez un document scanné ou une photo consultable : recherche dans le texte, "
                   "sélection et copie.")
    ICON = "ocr"
    CATEGORY = "securite"
    ACCEPTS = (".pdf", ".jpg", ".jpeg", ".png", ".webp")
    KEYWORDS = "scanner scan texte reconnaître rechercher copier"

    def build(self, body):
        self.files = []
        filt = "PDF ou images (*.pdf *.jpg *.jpeg *.png *.webp)"
        self.drop = DropZone("Glissez un PDF scanné ou des images ici",
                             "PDF, JPG, PNG ou WEBP", list(self.ACCEPTS), dialog_filter=filt, compact=True)
        self.drop.filesDropped.connect(self.load_files)
        body.addWidget(self.drop)
        self.file_label = label("", "SectionTitle", wrap=True)
        body.addWidget(self.file_label)
        opts = QFrame()
        opts.setObjectName("Card")
        g = QGridLayout(opts)
        g.setContentsMargins(16, 14, 16, 14)
        g.addWidget(label("Langue(s) du document", "SectionTitle"), 0, 0, 1, 4)
        self.lang_boxes = {}
        for i, (code, (name, _t, _v)) in enumerate(ocr.LANGUAGES.items()):
            cb = QCheckBox(name)
            cb.setChecked(code == "fr")
            cb.toggled.connect(self.refresh_state)
            self.lang_boxes[code] = cb
            g.addWidget(cb, 1 + i // 3, i % 3)
        self.skip = QCheckBox("Ne pas retraiter les pages qui contiennent déjà du texte")
        self.skip.setChecked(True)
        g.addWidget(self.skip, 3, 0, 1, 3)
        self.engine_label = label("", "Muted", wrap=True)
        g.addWidget(self.engine_label, 4, 0, 1, 3)
        body.addWidget(opts)
        body.addWidget(label("Texte reconnu (vous pouvez le copier)", "SectionTitle"))
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setPlaceholderText("Le texte reconnu apparaîtra ici.")
        self.text.setMinimumHeight(200)
        body.addWidget(self.text, 1)
        row = QHBoxLayout()
        self.copy = button("Copier tout le texte", "copy")
        self.copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.text.toPlainText()))
        self.save_txt = button("Enregistrer le texte (.txt)", "save")
        self.save_txt.clicked.connect(self.do_save_txt)
        row.addWidget(self.copy)
        row.addWidget(self.save_txt)
        row.addStretch()
        body.addLayout(row)
        self.go = self.add_primary("Lancer la reconnaissance", "ocr", self.do_ocr)
        self.refresh_state()

    def load_files(self, files):
        pdfs = [f for f in files if f.lower().endswith(".pdf")]
        imgs = [f for f in files if Path(f).suffix.lower() in self.ACCEPTS and not f.lower().endswith(".pdf")]
        if pdfs:
            if not self.ensure_readable(pdfs[0]):
                return
            self.files = [pdfs[0]]
        else:
            self.files = imgs
        self.text.clear()
        self.refresh_state()

    def reset(self):
        self.files = []
        self.text.clear()
        self.banner.hide()
        self.refresh_state()

    def _langs(self):
        return [c for c, cb in self.lang_boxes.items() if cb.isChecked()]

    def refresh_state(self):
        engines = ocr.available_engines()
        if engines:
            self.engine_label.setText(f"Moteur utilisé : {ocr.engine_label(engines[0])}. "
                                      "Tout est traité sur votre ordinateur.")
        else:
            self.engine_label.setText("⚠︎ Aucun moteur de reconnaissance n'est disponible. Sur Mac, il faut macOS 11 "
                                      "(Big Sur) ou plus récent.")
        if self.files:
            if self.files[0].lower().endswith(".pdf"):
                self.file_label.setText(f"Document : {Path(self.files[0]).name}")
            else:
                self.file_label.setText(f"{len(self.files)} image(s) : " + ", ".join(Path(f).name for f in self.files[:4])
                                        + ("…" if len(self.files) > 4 else ""))
        else:
            self.file_label.setText("")
        has_text = bool(self.text.toPlainText())
        self.copy.setEnabled(has_text)
        self.save_txt.setEnabled(has_text)
        ok = bool(self.files) and bool(self._langs()) and bool(engines)
        self.go.setEnabled(ok)
        self.status.setText("Choisissez un fichier." if not self.files else
                            ("Cochez au moins une langue." if not self._langs() else
                             "Le résultat est un nouveau PDF dans lequel on peut chercher et copier le texte."))

    def do_ocr(self):
        files, langs, skip = list(self.files), self._langs(), self.skip.isChecked()
        is_pdf = files[0].lower().endswith(".pdf")
        out = self.ask_save(fileio.suggested_output(files[0], "texte reconnu", ".pdf"))
        if not out:
            return
        if is_pdf:
            pw = self.passwords.get(files[0])
            fn = lambda progress: ocr.ocr_pdf(files[0], out, langs, skip_text_pages=skip, password=pw,
                                              progress=progress)
        else:
            fn = lambda progress: ocr.ocr_images(files, out, langs, progress=progress)

        def done(res: ocr.OcrResult):
            self.text.setPlainText(res.full_text)
            self.refresh_state()
            msg = f"{res.pages_ocr} page(s) analysée(s)"
            if res.pages_skipped:
                msg += f", {res.pages_skipped} page(s) contenaient déjà du texte"
            self.banner.success("Reconnaissance terminée", msg + ". Le PDF est maintenant consultable.", [res.output])
        self.run(fn, done, "Reconnaissance du texte… (cela peut prendre un moment)")

    def do_save_txt(self):
        base = fileio.suggested_output(self.files[0] if self.files else "texte", "texte", ".txt")
        out = self.ask_save(base, "Fichier texte (*.txt)")
        if out:
            try:
                with fileio.atomic_output(out, self.files) as tmp:
                    tmp.write_text(self.text.toPlainText(), encoding="utf-8")
                self.banner.success("Texte enregistré", f"« {out.name} » a été créé.", [out])
            except Exception as exc:
                self.banner.error(exc)


# ====================================================================== Protéger
class ProtectTool(ToolPage):
    TOOL_ID = "proteger"
    TITLE = "Protéger un PDF"
    DESCRIPTION = "Ajoutez un mot de passe et choisissez ce que les lecteurs ont le droit de faire."
    ICON = "lock"
    CATEGORY = "securite"
    KEYWORDS = "mot de passe chiffrer sécuriser verrouiller permissions"

    def build(self, body):
        self.picker = PdfPicker(self, show_grid=False)
        self.picker.loaded.connect(lambda p: self.refresh_state())
        body.addWidget(self.picker)
        card = QFrame()
        card.setObjectName("Card")
        g = QGridLayout(card)
        g.setContentsMargins(16, 14, 16, 14)
        g.addWidget(label("Mot de passe d'ouverture", "SectionTitle"), 0, 0, 1, 2)
        self.pw1 = QLineEdit()
        self.pw1.setEchoMode(QLineEdit.Password)
        self.pw1.setPlaceholderText("Au moins 4 caractères (8 ou plus recommandé)")
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        self.pw2.setPlaceholderText("Retapez le mot de passe")
        self.show_pw = QCheckBox("Afficher")
        self.show_pw.toggled.connect(lambda on: [w.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password)
                                                 for w in (self.pw1, self.pw2, self.owner)])
        g.addWidget(label("Mot de passe"), 1, 0)
        g.addWidget(self.pw1, 1, 1)
        g.addWidget(self.show_pw, 1, 2)
        g.addWidget(label("Confirmation"), 2, 0)
        g.addWidget(self.pw2, 2, 1)
        g.addWidget(label("Autorisations des lecteurs", "SectionTitle"), 3, 0, 1, 2)
        self.perm = {}
        for i, (key, text, default) in enumerate((
                ("imprimer", "Imprimer", True), ("copier", "Copier le texte et les images", False),
                ("modifier", "Modifier le contenu", False), ("annoter", "Ajouter des commentaires", False),
                ("remplir_formulaires", "Remplir les formulaires", True),
                ("assembler", "Insérer, supprimer ou pivoter des pages", False))):
            cb = QCheckBox(text)
            cb.setChecked(default)
            self.perm[key] = cb
            g.addWidget(cb, 4 + i // 2, i % 2)
        g.addWidget(label("Mot de passe propriétaire (facultatif)", "SectionTitle"), 7, 0, 1, 2)
        self.owner = QLineEdit()
        self.owner.setEchoMode(QLineEdit.Password)
        self.owner.setPlaceholderText("Pour modifier plus tard les autorisations ; par défaut, le même mot de passe")
        g.addWidget(self.owner, 8, 0, 1, 2)
        g.addWidget(label("Chiffrement AES 256 bits. Notez bien votre mot de passe : "
                          "il ne pourra pas être retrouvé en cas d'oubli.", "Muted", wrap=True), 9, 0, 1, 3)
        g.setColumnStretch(1, 1)
        for w in (self.pw1, self.pw2, self.owner):
            w.textChanged.connect(self.refresh_state)
        body.addWidget(card)
        body.addStretch()
        self.go = self.add_primary("Protéger le PDF", "lock", self.do_protect)
        self.refresh_state()

    def load_files(self, files):
        self.picker.set_file(files[0])

    def reset(self):
        self.picker.clear()
        for w in (self.pw1, self.pw2, self.owner):
            w.clear()
        self.banner.hide()

    def refresh_state(self):
        p1, p2 = self.pw1.text(), self.pw2.text()
        problem = ""
        if not self.picker.path:
            problem = "Choisissez un PDF."
        elif len(p1) < 4:
            problem = "Saisissez un mot de passe d'au moins 4 caractères."
        elif p1 != p2:
            problem = "Les deux mots de passe ne sont pas identiques."
        self.go.setEnabled(not problem)
        self.status.setText(problem or "Prêt : une copie protégée va être créée.")

    def do_protect(self):
        src, pw = self.picker.path, self.picker.password
        perms = security.Permissions(**{k: cb.isChecked() for k, cb in self.perm.items()})
        p1, owner = self.pw1.text(), self.owner.text() or None
        out = self.ask_save(fileio.suggested_output(src, "protégé"))
        if not out:
            return
        self.run(lambda progress: security.protect_pdf(src, out, p1, owner, perms, pw, progress),
                 lambda res: (self.banner.success("Document protégé",
                                                  f"« {Path(res).name} » demandera le mot de passe à l'ouverture.", [res]),
                              self.pw1.clear(), self.pw2.clear(), self.owner.clear()))


# ====================================================================== Retirer la protection
class UnlockTool(ToolPage):
    TOOL_ID = "deverrouiller"
    TITLE = "Retirer une protection"
    DESCRIPTION = ("Enregistrez une copie sans mot de passe d'un document dont vous connaissez le mot de passe.")
    ICON = "unlock"
    CATEGORY = "securite"
    KEYWORDS = "déverrouiller enlever mot de passe débloquer"

    def build(self, body):
        self.path = None
        self.drop = DropZone("Glissez le PDF protégé ici", "ou cliquez pour le choisir", [".pdf"], multiple=False,
                             dialog_filter="Documents PDF (*.pdf)", compact=True)
        self.drop.filesDropped.connect(self.load_files)
        body.addWidget(self.drop)
        card = QFrame()
        card.setObjectName("Card")
        g = QGridLayout(card)
        g.setContentsMargins(16, 14, 16, 14)
        self.file_label = label("Aucun fichier choisi", "SectionTitle", wrap=True)
        self.info = label("", "Muted", wrap=True)
        g.addWidget(self.file_label, 0, 0, 1, 2)
        g.addWidget(self.info, 1, 0, 1, 2)
        g.addWidget(label("Mot de passe du document"), 2, 0)
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.textChanged.connect(self.refresh_state)
        self.pw.returnPressed.connect(lambda: self.go.isEnabled() and self.do_unlock())
        g.addWidget(self.pw, 2, 1)
        g.addWidget(label("Par respect des droits des auteurs, le logiciel ne contourne jamais une protection : "
                          "le mot de passe est toujours exigé.", "Muted", wrap=True), 3, 0, 1, 2)
        g.setColumnStretch(1, 1)
        body.addWidget(card)
        body.addStretch()
        self.go = self.add_primary("Retirer la protection", "unlock", self.do_unlock)
        self.refresh_state()

    def load_files(self, files):
        path = files[0]
        try:
            info = security.protection_info(path)
        except Exception as exc:
            self.banner.error(exc)
            return
        self.banner.hide()
        self.path = path
        self.file_label.setText(Path(path).name)
        if not info.encrypted:
            self.info.setText("Ce document n'est pas protégé : il n'y a rien à retirer.")
        elif info.needs_password_to_open:
            self.info.setText("Ce document demande un mot de passe à l'ouverture.")
        else:
            self.info.setText("Ce document s'ouvre librement mais comporte des restrictions "
                              "(impression, copie…). Le mot de passe « propriétaire » est nécessaire.")
        self._info = info
        self.refresh_state()

    def reset(self):
        self.path = None
        self.pw.clear()
        self.file_label.setText("Aucun fichier choisi")
        self.info.setText("")
        self.banner.hide()
        self.refresh_state()

    def refresh_state(self):
        enc = bool(self.path) and getattr(self, "_info", None) is not None and self._info.encrypted
        self.go.setEnabled(enc and bool(self.pw.text()))
        self.status.setText("Choisissez un PDF protégé." if not self.path else
                            ("Saisissez le mot de passe." if enc else ""))

    def do_unlock(self):
        src, pw = self.path, self.pw.text()
        out = self.ask_save(fileio.suggested_output(src, "sans protection"))
        if not out:
            return
        self.run(lambda progress: security.remove_protection(src, out, pw, progress),
                 lambda res: (self.banner.success("Protection retirée",
                                                  f"« {Path(res).name} » s'ouvre désormais sans mot de passe.", [res]),
                              self.pw.clear()))
