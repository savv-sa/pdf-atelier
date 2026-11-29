# Mettre à jour et résoudre les problèmes

## Mettre à jour PDF Atelier

1. Ouvrez la page **[Releases](https://github.com/savv-sa/pdf-atelier/releases/latest)** et téléchargez
   le nouveau `.dmg` (même choix arm64 / x86_64 qu'à l'installation).
2. Quittez PDF Atelier (⌘Q).
3. Ouvrez le `.dmg` et glissez PDF Atelier sur Applications. Choisissez **« Remplacer »**.
4. Vos réglages et signatures mémorisées sont conservés.
5. Si macOS redemande une confirmation, refaites la « Première ouverture » du guide d'installation.

Version installée : menu **PDF Atelier > À propos de PDF Atelier**.

## Comment une nouvelle version est fabriquée (pour vous ou un développeur)

Le code source est dans le dépôt GitHub `savv-sa/pdf-atelier`. À chaque modification envoyée sur la
branche `main`, des Mac de GitHub lancent automatiquement **tous les tests**, puis construisent
l'application et le `.dmg` (onglet **Actions**, le fichier est dans « Artifacts » en bas de la page).
Pour publier une version officielle : changer `APP_VERSION` dans `pdfatelier/__init__.py`, puis créer
l'étiquette correspondante (ex. `v1.0.1`). Le `.dmg` apparaît alors dans **Releases**.

## Problèmes fréquents

| Ce que vous voyez | Solution |
|---|---|
| « PDF Atelier ne peut pas être ouvert car le développeur ne peut pas être vérifié » | Clic droit > Ouvrir, ou Réglages Système > Confidentialité et sécurité > « Ouvrir quand même » (voir le guide d'installation) |
| « PDF Atelier est endommagé » | Vous avez peut-être pris le mauvais fichier (Intel au lieu d'Apple Silicon ou l'inverse). Retéléchargez le bon `.dmg`. |
| « Le fichier est endommagé et ne peut pas être lu » | Le PDF est abîmé. Essayez de l'ouvrir dans Aperçu puis Fichier > Exporter au format PDF, et utilisez le nouveau fichier. |
| On vous demande un mot de passe | Le PDF est protégé : saisissez son mot de passe. Sans lui, le logiciel ne peut pas (et ne doit pas) l'ouvrir. |
| « LibreOffice est nécessaire » | Installez LibreOffice (gratuit) pour convertir Word/Excel/PowerPoint. Les autres outils fonctionnent sans. |
| « Aucun moteur de reconnaissance de texte » | L'OCR intégré demande macOS 11 ou plus récent. Sinon : installez Tesseract avec Homebrew (`brew install tesseract tesseract-lang`). |
| « Mémoire insuffisante » | Fermez d'autres applications, ou divisez d'abord le document en plusieurs parties. |
| Le résultat ne remplace pas votre fichier | C'est voulu : l'original n'est jamais écrasé. Choisissez un autre nom ou supprimez l'ancien vous-même. |
| Une erreur inattendue s'affiche | Cliquez sur « Détails techniques », copiez le texte et transmettez-le (par exemple dans l'onglet « Issues » du dépôt GitHub). Votre fichier d'origine n'a pas été modifié. |

## Réinitialiser les réglages

Quittez l'application, puis supprimez `~/Library/Preferences/fr.pdfatelier.app.plist` et le dossier
`~/Library/Application Support/PDF Atelier` (Finder > Aller > Aller au dossier…).
