# Tests

`QT_QPA_PLATFORM=offscreen python3 -m pytest` — 109 tests, regroupés ainsi :

| Fichier | Ce qui est testé |
|---|---|
| `test_fileio_ranges.py` | Plages de pages, interdiction d'écraser l'original, écriture atomique, fichiers vides/corrompus/faux PDF, dossiers inexistants |
| `test_pages_merge.py` | Fusion (ordre, signets, annulation, PDF protégés, fichiers abîmés), division, extraction, suppression, réorganisation, rotation (90/180/270, cumulée), document de 600 pages |
| `test_images_render.py` | Images → PDF (JPG/PNG/WEBP, transparence, EXIF, formats de page, ajustements, images corrompues), PDF → images (PNG/JPG, qualité, résolution), miniatures, pages pivotées |
| `test_overlay_forms.py` | Position exacte des éléments sur des pages pivotées à 0/90/180/270°, texte (accents, €, cyrillique), tous les types d'éléments, signatures, commentaires, formulaires (lecture, remplissage, figer) |
| `test_advanced.py` | Compression (3 niveaux ordonnés, texte préservé), protection AES-256 et permissions, retrait de protection (mot de passe utilisateur / propriétaire), OCR (PDF scanné et image, texte invisible, recherche), TXT/Word/Excel → PDF, PDF → Word |
| `test_ui.py` | L'interface pilotée comme un utilisateur : chaque outil reçoit des fichiers, ses options sont réglées, le bouton principal est cliqué et le fichier produit est vérifié ; tracé à la souris dans l'éditeur ; dessin d'une signature ; mot de passe demandé ; annulation ; messages d'erreur |

L'application construite est aussi vérifiée : `PDF Atelier.app/Contents/MacOS/PDF Atelier --auto-test`
ouvre les 16 outils et réalise une fusion, un ajout de texte, une compression, une protection et un
export d'images avec les bibliothèques réellement embarquées.

Les tests LibreOffice sont ignorés automatiquement si LibreOffice n'est pas installé (c'est le cas sur
les Mac de GitHub) ; ils sont exécutés sous Linux. Les tests OCR s'exécutent avec Apple Vision sur Mac
et avec Tesseract sous Linux.
