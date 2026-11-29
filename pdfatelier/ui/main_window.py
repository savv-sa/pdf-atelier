"""Fenêtre principale : barre latérale de navigation + espace de travail."""

from __future__ import annotations

import sys
from typing import Dict, List

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
                               QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from .. import APP_NAME, APP_VERSION
from . import icons, theme
from .home import CATEGORIES, HomePage
from .settings import last_dir, remember_dir, settings
from .tools.convert import DocumentsToPdfTool, ImagesToPdfTool, PdfToImagesTool, PdfToWordTool
from .tools.editor import AnnotateTool, EditorTool, SignTool
from .tools.organize import DeletePagesTool, MergeTool, OrganizeTool, RotateTool, SplitTool
from .tools.secure import CompressTool, OcrTool, ProtectTool, UnlockTool

TOOL_CLASSES = [
    MergeTool, SplitTool, DeletePagesTool, OrganizeTool, RotateTool,
    ImagesToPdfTool, PdfToImagesTool, DocumentsToPdfTool, PdfToWordTool,
    EditorTool, SignTool, AnnotateTool,
    CompressTool, OcrTool, ProtectTool, UnlockTool,
]

SHORT_NAMES = {
    "fusionner": "Fusionner", "diviser": "Diviser", "supprimer": "Supprimer des pages",
    "organiser": "Organiser les pages", "pivoter": "Faire pivoter", "images-pdf": "Images → PDF",
    "pdf-images": "PDF → Images", "documents-pdf": "Word, Excel… → PDF", "pdf-word": "PDF → Word",
    "modifier": "Remplir et modifier", "signer": "Signer", "annoter": "Annoter",
    "compresser": "Compresser", "ocr": "Reconnaissance de texte", "proteger": "Protéger",
    "deverrouiller": "Retirer une protection",
}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1080, 720)
        self.setUnifiedTitleAndToolBarOnMac(True)
        central = QWidget()
        self.setCentralWidget(central)
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # ---------------- barre latérale
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(236)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 18, 0, 10)
        sl.setSpacing(2)
        brand = QHBoxLayout()
        brand.setContentsMargins(18, 0, 18, 12)
        logo = QLabel()
        logo.setPixmap(icons.pixmap("pdf", theme.ACCENT, 28))
        brand.addWidget(logo)
        brand.addWidget(QLabel(APP_NAME, objectName="SidebarBrand"))
        brand.addStretch()
        sl.addLayout(brand)
        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        self.nav_buttons: Dict[str, QPushButton] = {}
        self.home_btn = self._nav_button("home", "Accueil", "home")
        sl.addWidget(self.home_btn)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background: transparent;")
        inner = QWidget()
        inner.setObjectName("Sidebar")
        il = QVBoxLayout(inner)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(2)
        for cat, title in CATEGORIES:
            il.addWidget(QLabel(title.upper(), objectName="SidebarSection"))
            for cls in TOOL_CLASSES:
                if cls.CATEGORY == cat:
                    il.addWidget(self._nav_button(cls.TOOL_ID, SHORT_NAMES.get(cls.TOOL_ID, cls.TITLE), cls.ICON))
        il.addStretch()
        scroll.setWidget(inner)
        sl.addWidget(scroll, 1)
        sl.addWidget(QLabel(f"Version {APP_VERSION} · 100 % local", objectName="SidebarFooter"))
        lay.addWidget(side)

        # ---------------- espace de travail
        self.stack = QStackedWidget()
        self.stack.setObjectName("Content")
        lay.addWidget(self.stack, 1)
        self.home = HomePage(TOOL_CLASSES)
        self.home.openTool.connect(self.open_tool)
        self.stack.addWidget(self.home)
        self.tools: Dict[str, QWidget] = {}
        self.home_btn.setChecked(True)
        self._build_menus()
        geo = settings().value("geometry")
        if geo is not None:
            self.restoreGeometry(geo)
        else:
            self.resize(1280, 820)

    def _nav_button(self, tid: str, text: str, icon_name: str) -> QPushButton:
        b = QPushButton(text)
        b.setIcon(icons.icon(icon_name, "#C9CEDB", 18))
        b.setIconSize(QSize(18, 18))
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self.go_home() if tid == "home" else self.open_tool(tid, []))
        self.nav.addButton(b)
        self.nav_buttons[tid] = b
        return b

    def tool(self, tid: str):
        if tid not in self.tools:
            cls = next(c for c in TOOL_CLASSES if c.TOOL_ID == tid)
            page = cls()
            self.tools[tid] = page
            self.stack.addWidget(page)
        return self.tools[tid]

    def open_tool(self, tid: str, files: List[str]):
        page = self.tool(tid)
        self.stack.setCurrentWidget(page)
        self.nav_buttons[tid].setChecked(True)
        self.setWindowTitle(f"{page.TITLE} — {APP_NAME}")
        if files:
            page.load_files(files)

    def go_home(self):
        self.stack.setCurrentWidget(self.home)
        self.home_btn.setChecked(True)
        self.setWindowTitle(APP_NAME)

    def current_tool(self):
        w = self.stack.currentWidget()
        return w if w is not self.home else None

    # ---------------- menus (barre de menus macOS)
    def _build_menus(self):
        mb = self.menuBar()
        m_file = mb.addMenu("Fichier")
        a_open = QAction("Ouvrir un fichier…", self)
        a_open.setShortcut(QKeySequence.Open)
        a_open.triggered.connect(self.open_file_dialog)
        m_file.addAction(a_open)
        a_home = QAction("Retour à l'accueil", self)
        a_home.setShortcut(QKeySequence("Ctrl+Shift+H"))
        a_home.triggered.connect(self.go_home)
        m_file.addAction(a_home)
        m_file.addSeparator()
        a_quit = QAction("Quitter", self)
        a_quit.setShortcut(QKeySequence.Quit)
        a_quit.setMenuRole(QAction.QuitRole)
        a_quit.triggered.connect(self.close)
        m_file.addAction(a_quit)
        m_tools = mb.addMenu("Outils")
        for cat, title in CATEGORIES:
            sub = m_tools.addMenu(title)
            for cls in TOOL_CLASSES:
                if cls.CATEGORY == cat:
                    act = sub.addAction(icons.icon(cls.ICON), cls.TITLE)
                    act.triggered.connect(lambda _=False, t=cls.TOOL_ID: self.open_tool(t, []))
        m_help = mb.addMenu("Aide")
        a_about = QAction(f"À propos de {APP_NAME}", self)
        a_about.setMenuRole(QAction.AboutRole)
        a_about.triggered.connect(self.about)
        m_help.addAction(a_about)
        a_guide = QAction("Guide d'utilisation", self)
        a_guide.triggered.connect(self.show_guide)
        m_help.addAction(a_guide)

    def open_file_dialog(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Ouvrir", last_dir(),
                                                "Fichiers pris en charge (*.pdf *.jpg *.jpeg *.png *.webp *.txt "
                                                "*.doc *.docx *.xls *.xlsx *.ppt *.pptx *.odt *.ods *.odp)")
        if not files:
            return
        remember_dir(files[0])
        page = self.current_tool()
        from pathlib import Path
        if page and {Path(f).suffix.lower() for f in files} <= set(page.ACCEPTS):
            page.load_files(files)
        else:
            self.go_home()
            self.home.files_dropped(files)

    def about(self):
        QMessageBox.about(self, f"À propos de {APP_NAME}",
                          f"<h3>{APP_NAME} {APP_VERSION}</h3>"
                          "<p>Logiciel de gestion de PDF, gratuit, sans publicité ni abonnement.</p>"
                          "<p>Tous les traitements ont lieu sur votre ordinateur : aucun document n'est envoyé "
                          "sur Internet et aucune donnée personnelle n'est collectée.</p>"
                          "<p>Composants libres : Qt / PySide6 (LGPL), pypdf (BSD), pikepdf (MPL 2.0), "
                          "PDFium / pypdfium2 (Apache 2.0 / BSD), Pillow (licence HPND), ReportLab (BSD), "
                          "python-docx (MIT), polices DejaVu (licence libre).</p>")

    def show_guide(self):
        from .guide import GuideDialog
        GuideDialog(self).exec()

    def closeEvent(self, e):
        busy = [t for t in self.tools.values() if t.is_busy()]
        if busy and QMessageBox.question(
                self, "Opération en cours",
                "Une opération est en cours. Voulez-vous vraiment quitter ?\nLe fichier en cours de création ne sera pas enregistré.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            e.ignore()
            return
        for t in busy:
            t.cancel_task()
        settings().setValue("geometry", self.saveGeometry())
        from . import worker
        worker.wait_all(10000)
        e.accept()
