# -*- mode: python ; coding: utf-8 -*-
# Recette PyInstaller : construit « PDF Atelier.app » (macOS) ou un dossier exécutable (Windows/Linux).
# Utilisation : pyinstaller --noconfirm packaging/pdfatelier.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from pdfatelier import APP_NAME, APP_VERSION, BUNDLE_ID  # noqa: E402

datas = [(str(ROOT / "pdfatelier" / "resources"), "pdfatelier/resources")]
datas += collect_data_files("reportlab")
datas += collect_data_files("docx")
datas += collect_data_files("pypdfium2_raw")
datas += collect_data_files("pypdfium2")
binaries = collect_dynamic_libs("pypdfium2_raw")

hidden = ["pypdfium2_raw", "pikepdf._core", "docx", "reportlab.graphics.barcode"]
if sys.platform == "darwin":
    hidden += ["Vision", "Foundation", "objc"]

# Modules Qt inutiles : on les écarte pour alléger l'application
excludes = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtMultimedia", "PySide6.QtQuick",
    "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtBluetooth",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "tkinter", "matplotlib", "numpy.tests", "PIL.ImageQt",
]

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

icon_png = ROOT / "pdfatelier" / "resources" / "icons" / "app.png"
icon_icns = ROOT / "build" / "app.icns"
icon = str(icon_icns) if (sys.platform == "darwin" and icon_icns.exists()) else str(icon_png)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
    icon=icon,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=APP_NAME)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name=f"{APP_NAME}.app",
        icon=icon,
        bundle_identifier=BUNDLE_ID,
        version=APP_VERSION,
        info_plist={
            "CFBundleName": APP_NAME,
            "CFBundleDisplayName": APP_NAME,
            "CFBundleShortVersionString": APP_VERSION,
            "CFBundleVersion": APP_VERSION,
            "CFBundleDevelopmentRegion": "fr",
            "CFBundleLocalizations": ["fr"],
            "LSMinimumSystemVersion": "11.0",
            "NSHighResolutionCapable": True,
            "NSRequiresAquaSystemAppearance": True,
            "LSApplicationCategoryType": "public.app-category.productivity",
            "NSHumanReadableCopyright": "PDF Atelier — logiciel libre, 100 % local",
            "CFBundleDocumentTypes": [
                {"CFBundleTypeName": "Document PDF", "CFBundleTypeRole": "Editor",
                 "LSHandlerRank": "Alternate", "LSItemContentTypes": ["com.adobe.pdf"]},
                {"CFBundleTypeName": "Image", "CFBundleTypeRole": "Viewer", "LSHandlerRank": "Alternate",
                 "LSItemContentTypes": ["public.jpeg", "public.png", "org.webmproject.webp"]},
            ],
        },
    )
