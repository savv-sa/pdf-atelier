# Licences des composants utilisés

Tous les composants sont gratuits et leurs licences autorisent leur intégration dans une application
distribuée gratuitement ou commercialement.

| Composant | Rôle | Licence | Conséquence |
|---|---|---|---|
| Qt 6 / PySide6 | Interface | LGPL v3 | Utilisation libre ; Qt est inclus sous forme de bibliothèques séparées remplaçables |
| pypdf | Manipulation PDF | BSD-3-Clause | Aucune contrainte particulière |
| cryptography | Déchiffrement AES | Apache 2.0 / BSD | Aucune contrainte particulière |
| pikepdf | Compression, chiffrement | MPL 2.0 | Fichiers de pikepdf inchangés : aucune contrainte |
| qpdf (inclus dans pikepdf) | Moteur PDF | Apache 2.0 | Aucune contrainte particulière |
| PDFium / pypdfium2 | Rendu des pages | Apache 2.0 / BSD-3 | Aucune contrainte particulière |
| Pillow | Images | MIT-CMU (HPND) | Aucune contrainte particulière |
| ReportLab (open source) | Génération PDF | BSD | Aucune contrainte particulière |
| python-docx | Export Word | MIT | Aucune contrainte particulière |
| pytesseract | Liaison Tesseract (facultatif) | Apache 2.0 | Aucune contrainte particulière |
| PyObjC (Vision) | OCR macOS | MIT | Aucune contrainte particulière |
| Polices DejaVu | Texte Unicode | Licence libre Bitstream Vera / domaine public | Voir `pdfatelier/resources/fonts/LICENCE-DejaVu.txt` |
| PyInstaller | Empaquetage | GPL v2 avec exception | L'exception autorise la distribution d'applications construites avec lui |

**Volontairement écarté :** PyMuPDF / MuPDF (AGPL v3 — imposerait de publier le code de toute
application qui l'intègre, ou d'acheter une licence commerciale).

**Composants externes facultatifs (non inclus) :** LibreOffice (MPL 2.0) pour convertir Word, Excel
et PowerPoint ; Tesseract (Apache 2.0) comme moteur OCR alternatif.
