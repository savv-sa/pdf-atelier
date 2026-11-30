## PDF Atelier — notes de version

**Quel fichier télécharger ?**
- Mac avec puce Apple (M1, M2, M3, M4) : le fichier se terminant par `arm64.dmg`
- Mac avec processeur Intel : le fichier se terminant par `x86_64.dmg`

(Pour savoir : menu  > « À propos de ce Mac » > ligne « Puce » ou « Processeur ».)

**Installation :** ouvrez le `.dmg`, glissez PDF Atelier dans Applications, puis la première fois
faites clic droit > Ouvrir. Guide complet : docs/INSTALLATION.md.

### Version 1.0.1
- Correction : l'application s'arrêtait au démarrage sur macOS 13 (Ventura) et plus ancien.
  Elle fonctionne désormais dès macOS 12 (Monterey). Un contrôle automatique vérifie
  maintenant ce point à chaque construction.
- Formulaires « figés » : les champs sont entièrement retirés après remplissage.
- En cas d'erreur au démarrage, un rapport est écrit dans ~/Library/Logs/PDF Atelier/.

### Version 1.0.0
Première version : 16 outils (fusion, division, suppression, organisation, rotation, images ↔ PDF,
documents → PDF, PDF → Word, remplissage et modification, signature, annotations, compression,
OCR, protection, retrait de protection).
