"""Identité visuelle : couleurs, typographie et feuille de style de l'application."""

ACCENT = "#E5533D"          # rouge-corail : couleur de marque
ACCENT_DARK = "#C8402C"
ACCENT_SOFT = "#FDECE8"
SIDEBAR_BG = "#1F2433"
SIDEBAR_TEXT = "#C9CEDB"
SIDEBAR_HOVER = "#2B3144"
SIDEBAR_ACTIVE = "#363D54"
BG = "#F4F5F8"
CARD = "#FFFFFF"
BORDER = "#E3E6EE"
TEXT = "#1D2230"
MUTED = "#6B7286"
SUCCESS = "#1F9D55"
SUCCESS_SOFT = "#E6F6EC"
ERROR = "#D64545"
ERROR_SOFT = "#FDECEC"
INFO = "#2F6FDE"
INFO_SOFT = "#E8F0FD"

CATEGORY_COLORS = {
    "organiser": "#E5533D",
    "convertir": "#2F6FDE",
    "modifier": "#8B5CF6",
    "securite": "#1F9D55",
}

STYLESHEET = f"""
* {{
    font-size: 13px;
    color: {TEXT};
}}
QMainWindow, #Content {{ background: {BG}; }}
#BottomBar {{ background: white; border-top: 1px solid {BORDER}; }}
QToolTip {{ background: {TEXT}; color: white; border: none; padding: 6px 8px; border-radius: 6px; }}

/* ---------- barre latérale ---------- */
#Sidebar {{ background: {SIDEBAR_BG}; }}
#Sidebar QLabel {{ color: {SIDEBAR_TEXT}; }}
#SidebarBrand {{ color: white; font-size: 17px; font-weight: 700; }}
#SidebarSection {{ color: #7D849A; font-size: 11px; font-weight: 700; letter-spacing: 1px; padding: 14px 18px 4px 18px; }}
#Sidebar QPushButton {{
    color: {SIDEBAR_TEXT}; background: transparent; border: none; text-align: left;
    padding: 7px 14px; border-radius: 8px; margin: 0 8px;
}}
#Sidebar QPushButton:hover {{ background: {SIDEBAR_HOVER}; color: white; }}
#Sidebar QPushButton:checked {{ background: {SIDEBAR_ACTIVE}; color: white; font-weight: 600; }}
#SidebarFooter {{ color: #7D849A; font-size: 11px; padding: 10px 18px; }}

/* ---------- titres ---------- */
#PageTitle {{ font-size: 24px; font-weight: 700; }}
#PageSubtitle {{ color: {MUTED}; font-size: 14px; }}
#SectionTitle {{ font-size: 15px; font-weight: 700; margin-top: 6px; }}
#Muted {{ color: {MUTED}; }}
#Hero {{ font-size: 30px; font-weight: 800; }}

/* ---------- cartes ---------- */
#Card, #ToolCard {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
#ToolCard:hover {{ border: 1px solid {ACCENT}; background: #FFFDFC; }}
#ToolCardTitle {{ font-size: 14px; font-weight: 700; }}
#ToolCardDesc {{ color: {MUTED}; font-size: 12px; }}

/* ---------- boutons ---------- */
QPushButton {{
    background: {CARD}; border: 1px solid {BORDER}; border-radius: 8px; padding: 7px 14px;
}}
QPushButton:hover {{ border-color: #C5CAD6; background: #FAFBFC; }}
QPushButton:pressed {{ background: #EEF0F4; }}
QPushButton:disabled {{ color: #A9AEBC; background: #F3F4F7; }}
QPushButton#Primary {{
    background: {ACCENT}; color: white; border: none; font-weight: 700; padding: 10px 22px; font-size: 14px;
}}
QPushButton#Primary:hover {{ background: {ACCENT_DARK}; }}
QPushButton#Primary:disabled {{ background: #F0B5AB; color: white; }}
QPushButton#Danger {{ color: {ERROR}; }}
QPushButton#Link {{ border: none; background: transparent; color: {INFO}; padding: 2px 4px; text-decoration: underline; }}
QToolButton {{ border: 1px solid transparent; border-radius: 8px; padding: 6px; background: transparent; }}
QToolButton:hover {{ background: #ECEEF3; }}
QToolButton:checked {{ background: {ACCENT_SOFT}; border: 1px solid {ACCENT}; }}

/* ---------- champs ---------- */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
    background: white; border: 1px solid {BORDER}; border-radius: 8px; padding: 6px 8px;
    selection-background-color: {ACCENT};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border: 1px solid {ACCENT}; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}

/* ---------- listes ---------- */
QListWidget {{ background: white; border: 1px solid {BORDER}; border-radius: 10px; padding: 4px; outline: none; }}
QListWidget::item {{ border-radius: 8px; padding: 6px; }}
QListWidget::item:selected {{ background: {ACCENT_SOFT}; color: {TEXT}; }}
QListWidget::item:hover {{ background: #F6F7FA; }}

/* ---------- progression ---------- */
QProgressBar {{ background: #E9EBF0; border: none; border-radius: 6px; height: 12px; text-align: center; font-size: 11px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 6px; }}

/* ---------- zones de dépôt ---------- */
#DropZone {{ background: white; border: 2px dashed #C9CEDA; border-radius: 14px; }}
#DropZone[hover="true"] {{ border-color: {ACCENT}; background: {ACCENT_SOFT}; }}
#DropTitle {{ font-size: 16px; font-weight: 700; }}

/* ---------- bandeaux de message ---------- */
#Banner {{ border-radius: 10px; }}
#Banner[kind="success"] {{ background: {SUCCESS_SOFT}; border: 1px solid #B7E3C7; }}
#Banner[kind="error"] {{ background: {ERROR_SOFT}; border: 1px solid #F3C1C1; }}
#Banner[kind="info"] {{ background: {INFO_SOFT}; border: 1px solid #C3D6F7; }}

QTabWidget::pane {{ border: 1px solid {BORDER}; border-radius: 10px; background: white; top: -1px; }}
QTabBar::tab {{ padding: 8px 14px; border: none; color: {MUTED}; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; font-weight: 600; }}
QScrollArea {{ border: none; background: transparent; }}
QGraphicsView {{ border: 1px solid {BORDER}; border-radius: 10px; background: #E7E9EF; }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 10px; margin-top: 14px; padding: 10px; background: white; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; }}
"""


def soft(hex_color: str, alpha: float = 0.12) -> str:
    """Couleur translucide au format CSS de Qt (rgba)."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r}, {g}, {b}, {int(alpha * 255)})"
