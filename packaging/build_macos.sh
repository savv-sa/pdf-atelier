#!/bin/bash
# Construit « PDF Atelier.app » et l'image d'installation « PDF-Atelier-<version>-<arch>.dmg ».
# À lancer sur un Mac depuis la racine du projet :  bash packaging/build_macos.sh
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION=$(python3 -c "import pdfatelier; print(pdfatelier.APP_VERSION)")
ARCH=$(uname -m)
APP="dist/PDF Atelier.app"
DMG="dist/PDF-Atelier-${VERSION}-macOS-${ARCH}.dmg"

echo "==> Icône (.icns)"
mkdir -p build/app.iconset
for s in 16 32 128 256 512; do
  sips -z $s $s pdfatelier/resources/icons/app.png --out build/app.iconset/icon_${s}x${s}.png >/dev/null
  d=$((s * 2))
  sips -z $d $d pdfatelier/resources/icons/app.png --out build/app.iconset/icon_${s}x${s}@2x.png >/dev/null
done
iconutil -c icns build/app.iconset -o build/app.icns

echo "==> Application (.app)"
rm -rf "$APP" "dist/PDF Atelier"
pyinstaller --noconfirm --clean packaging/pdfatelier.spec

echo "==> Signature ad hoc (nécessaire sur les Mac Apple Silicon)"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

echo "==> Compatibilité : macOS 12 minimum pour tous les composants"
python3 packaging/check_macos_min.py "$APP" 12.0

echo "==> Vérification de l'application construite"
QT_QPA_PLATFORM=offscreen "$APP/Contents/MacOS/PDF Atelier" --auto-test

echo "==> Image disque (.dmg)"
STAGE=build/dmg
rm -rf "$STAGE" "$DMG"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp packaging/LISEZ-MOI-installation.txt "$STAGE/LISEZ-MOI.txt"
hdiutil create -volname "PDF Atelier" -srcfolder "$STAGE" -ov -format UDZO "$DMG"
echo "Terminé : $DMG"
