# Architecture technique

## Choix de la technologie

| Besoin | Choix | Pourquoi |
|---|---|---|
| Langage | Python 3.12 | Écosystème PDF le plus riche en bibliothèques libres et fiables |
| Interface | Qt 6 via PySide6 | Vraie application native macOS (barre de menus, raccourcis ⌘, Retina, glisser-déposer du Finder) |
| Lecture/écriture PDF | pypdf | Fusion, découpe, rotation, formulaires, annotations — pur Python, très éprouvé |
| Optimisation, chiffrement | pikepdf (qpdf) | Compression des structures, AES-256, gestion fine des permissions |
| Affichage des pages | PDFium (pypdfium2) | Le moteur de rendu de Google Chrome : rapide et fidèle |
| Texte, dessins, signatures | ReportLab | Génération PDF vectorielle, polices intégrées |
| OCR | Apple Vision (intégré à macOS) ; Tesseract en option | Gratuit, local, excellent en français |
| Word | python-docx ; LibreOffice (facultatif) pour Office → PDF | Pas de service en ligne ni payant |
| Empaquetage | PyInstaller → `.app`, `hdiutil` → `.dmg` | Application autonome, toutes dépendances incluses |

**Écarté volontairement :** PyMuPDF (licence AGPL, trop contraignante) ; tout service en ligne de conversion.

## Organisation du code

```
pdfatelier/
├── core/              Cœur métier — AUCUNE dépendance à l'interface, testable seul
│   ├── errors.py      Erreurs avec messages clairs en français
│   ├── fileio.py      Vérification des fichiers, écriture atomique, interdiction d'écraser l'original
│   ├── ranges.py      Lecture des plages « 1-3, 5, 8-fin »
│   ├── merge.py       Fusion
│   ├── pages.py       Extraction, division, suppression, réorganisation, rotation
│   ├── images.py      Images → PDF
│   ├── render.py      Aperçus, miniatures, PDF → images, extraction de texte (PDFium)
│   ├── overlay.py     Texte, dates, cases, zones de texte, signatures, formes, surlignage, notes
│   ├── forms.py       Champs de formulaire (lecture, remplissage, aplatissement)
│   ├── compress.py    Compression à 3 niveaux
│   ├── ocr.py         Reconnaissance de texte → calque de texte invisible
│   ├── security.py    Protection AES-256, retrait avec mot de passe uniquement
│   └── convert.py     TXT → PDF, Office → PDF (LibreOffice), PDF → Word
├── ui/                Interface Qt
│   ├── main_window.py Fenêtre : barre latérale + pile de pages, menus macOS
│   ├── home.py        Accueil : recherche, cartes d'outils, dépôt de fichier
│   ├── tools/         Un écran par outil (base.py = squelette commun)
│   ├── editor_items.py, signature.py   Éditeur visuel et création de signature
│   ├── widgets.py, pdfview.py          Composants réutilisables (dépôt, listes, miniatures…)
│   ├── worker.py      Exécution en arrière-plan + progression + annulation
│   └── theme.py, icons.py              Identité visuelle (couleurs, icônes vectorielles)
├── resources/         Polices DejaVu (Unicode), icône de l'application
└── app.py             Démarrage (localisation française, fichiers ouverts depuis le Finder)
```

## Principes de fiabilité

1. **Original jamais modifié** : chaque outil enregistre un *nouveau* fichier ; il est impossible
   de choisir le fichier d'origine comme destination (`fileio.check_output_path`).
2. **Écriture atomique** : le résultat est écrit dans un fichier temporaire caché, puis renommé
   d'un coup. Une panne ou une annulation ne laisse jamais de fichier à moitié écrit.
3. **Vérification à l'import** : fichier vide, faux PDF, PDF endommagé ou protégé → message clair.
4. **Opérations longues en arrière-plan** avec barre de progression et bouton « Annuler ».
5. **Gros fichiers** : miniatures chargées progressivement, traitement page par page.
6. **Aucune connexion réseau** : le logiciel n'ouvre aucune connexion, ne collecte rien.
