"""Page d'accueil : recherche, outils par catégories, dépôt de fichier rapide."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QScrollArea, QVBoxLayout, QWidget)

from . import icons, theme
from .widgets import DropZone, label

CATEGORIES = [
    ("organiser", "Organiser"),
    ("convertir", "Convertir"),
    ("modifier", "Modifier et signer"),
    ("securite", "Optimiser et sécuriser"),
]


class ToolCard(QFrame):
    clicked = Signal(str)

    def __init__(self, tool_cls):
        super().__init__()
        self.tool_id = tool_cls.TOOL_ID
        self.search_text = " ".join([tool_cls.TITLE, tool_cls.DESCRIPTION, tool_cls.KEYWORDS]).lower()
        self.setObjectName("ToolCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(230, 120)
        self.setToolTip(tool_cls.DESCRIPTION)
        self.setAccessibleName(tool_cls.TITLE)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        color = theme.CATEGORY_COLORS.get(tool_cls.CATEGORY, theme.ACCENT)
        ic = QLabel()
        ic.setPixmap(icons.pixmap(tool_cls.ICON, color, 26))
        ic.setFixedSize(42, 42)
        ic.setAlignment(Qt.AlignCenter)
        ic.setStyleSheet(f"background: {theme.soft(color)}; border-radius: 10px; border: none;")
        lay.addWidget(ic)
        t = label(tool_cls.TITLE, "ToolCardTitle", wrap=True)
        d = label(tool_cls.DESCRIPTION, "ToolCardDesc", wrap=True)
        for w in (t, d):
            w.setStyleSheet("border: none; background: transparent;")
        lay.addWidget(t)
        lay.addWidget(d)
        lay.addStretch()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.tool_id)


class HomePage(QWidget):
    openTool = Signal(str, list)   # identifiant, fichiers

    def __init__(self, tool_classes: List[type], parent=None):
        super().__init__(parent)
        self.tool_classes = {c.TOOL_ID: c for c in tool_classes}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("Content")
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        root = QVBoxLayout(inner)
        root.setContentsMargins(40, 34, 40, 30)
        root.setSpacing(16)

        hero = QHBoxLayout()
        col = QVBoxLayout()
        col.addWidget(label("Que voulez-vous faire avec vos PDF ?", "Hero", wrap=True))
        sub = label("Tous vos documents sont traités sur cet ordinateur. Rien n'est envoyé sur Internet, "
                    "et vos fichiers d'origine ne sont jamais modifiés.", "PageSubtitle", wrap=True)
        col.addWidget(sub)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher un outil… (ex. : fusionner, signer, compresser)")
        self.search.addAction(icons.icon("search", theme.MUTED), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumHeight(38)
        self.search.textChanged.connect(self.filter)
        col.addWidget(self.search)
        hero.addLayout(col, 3)
        hero.addSpacing(20)
        exts = sorted({e for c in tool_classes for e in c.ACCEPTS})
        self.drop = DropZone("Déposez un fichier ici", "Nous vous proposerons les outils adaptés",
                             exts, multiple=True, compact=True,
                             dialog_filter="Fichiers pris en charge (" + " ".join("*" + e for e in exts) + ")")
        self.drop.filesDropped.connect(self.files_dropped)
        hero.addWidget(self.drop, 2)
        root.addLayout(hero)

        self.sections: List[tuple] = []
        self.cards: List[ToolCard] = []
        for cat, title in CATEGORIES:
            members = [c for c in tool_classes if c.CATEGORY == cat]
            if not members:
                continue
            head = label(title, "SectionTitle")
            root.addWidget(head)
            grid_w = QWidget()
            grid = QGridLayout(grid_w)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(12)
            cards = []
            for i, c in enumerate(members):
                card = ToolCard(c)
                card.clicked.connect(lambda tid: self.openTool.emit(tid, []))
                grid.addWidget(card, i // 4, i % 4)
                cards.append(card)
                self.cards.append(card)
            for k in range(4):
                grid.setColumnStretch(k, 1)
            root.addWidget(grid_w)
            self.sections.append((head, grid_w, grid, cards))
        self.no_result = label("Aucun outil ne correspond à votre recherche.", "Muted")
        self.no_result.hide()
        root.addWidget(self.no_result)
        root.addStretch()

    def filter(self, text: str):
        words = text.lower().split()
        any_visible = False
        for head, grid_w, grid, cards in self.sections:
            visible = [c for c in cards if all(w in c.search_text for w in words)]
            for c in cards:
                grid.removeWidget(c)
                c.setVisible(c in visible)
            for i, c in enumerate(visible):
                grid.addWidget(c, i // 4, i % 4)
            head.setVisible(bool(visible))
            grid_w.setVisible(bool(visible))
            any_visible |= bool(visible)
        self.no_result.setVisible(not any_visible)

    def files_dropped(self, files: List[str]):
        ext = {Path(f).suffix.lower() for f in files}
        candidates = [c for c in self.tool_classes.values() if ext <= set(c.ACCEPTS)]
        if not candidates:
            return
        if len(candidates) == 1:
            self.openTool.emit(candidates[0].TOOL_ID, files)
            return
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        title = "Que voulez-vous faire avec ce fichier ?" if len(files) == 1 else \
            f"Que voulez-vous faire avec ces {len(files)} fichiers ?"
        head = menu.addAction(title)
        head.setEnabled(False)
        menu.addSeparator()
        for c in candidates:
            act = menu.addAction(icons.icon(c.ICON, theme.CATEGORY_COLORS.get(c.CATEGORY, theme.ACCENT)), c.TITLE)
            act.triggered.connect(lambda _=False, tid=c.TOOL_ID: self.openTool.emit(tid, files))
        menu.exec(self.drop.mapToGlobal(self.drop.rect().center()))
