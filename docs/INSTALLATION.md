# Installer PDF Atelier sur votre Mac

Durée : 2 minutes. Aucune connaissance technique nécessaire.

## 1. Savoir quel modèle de Mac vous avez

1. Cliquez sur la pomme  en haut à gauche de l'écran, puis sur **« À propos de ce Mac »**.
2. Regardez la ligne **« Puce »** ou **« Processeur »** :
   - « Apple M1 », « M2 », « M3 », « M4 »… → vous avez un **Mac Apple Silicon** ;
   - « Intel » → vous avez un **Mac Intel**.

macOS 12 (Monterey) ou plus récent est nécessaire.

## 2. Télécharger

1. Ouvrez la page **[Releases](https://github.com/savv-sa/pdf-atelier/releases/latest)**.
2. Dans la partie **« Assets »**, cliquez sur :
   - `PDF-Atelier-…-macOS-arm64.dmg` pour un Mac Apple Silicon ;
   - `PDF-Atelier-…-macOS-x86_64.dmg` pour un Mac Intel.
3. Le fichier arrive dans votre dossier **Téléchargements**.

## 3. Installer

1. Double-cliquez sur le fichier `.dmg` téléchargé. Une fenêtre s'ouvre.
2. **Faites glisser l'icône « PDF Atelier » sur le dossier « Applications »** dans cette même fenêtre.
3. Fermez la fenêtre, puis éjectez le disque « PDF Atelier » (clic droit > Éjecter).

## 4. Première ouverture (une seule fois)

L'application n'est pas vendue sur l'App Store : macOS demande une confirmation la première fois.

1. Ouvrez le **Finder** > **Applications**.
2. Faites un **clic droit** (ou Ctrl + clic) sur **PDF Atelier**, puis choisissez **« Ouvrir »**.
3. Dans la fenêtre qui apparaît, cliquez sur **« Ouvrir »**.

Si macOS affiche seulement « Placer dans la corbeille » ou « Terminé » :

1. Cliquez sur **« Terminé »**.
2. Ouvrez **Réglages Système** > **Confidentialité et sécurité**.
3. Descendez jusqu'au message *« PDF Atelier a été bloqué… »* et cliquez sur **« Ouvrir quand même »**.
4. Confirmez avec votre mot de passe ou Touch ID.

C'est terminé : les fois suivantes, PDF Atelier s'ouvre normalement depuis le Launchpad, le Dock ou
le dossier Applications. Astuce : pendant que l'application est ouverte, faites un clic droit sur son
icône dans le Dock > Options > **Garder dans le Dock**.

## Raccourci sur le Bureau (facultatif)

Dans Applications, faites glisser PDF Atelier sur le Bureau **en maintenant les touches ⌥ Option et ⌘ Cmd** :
cela crée un raccourci (alias) sans déplacer l'application.

## Désinstaller

Faites glisser **PDF Atelier** du dossier Applications vers la **Corbeille**. Pour effacer aussi les
réglages et les signatures mémorisées, supprimez le dossier
`~/Library/Application Support/PDF Atelier` (Finder > menu Aller > Aller au dossier…).

## Fonction facultative : Word, Excel, PowerPoint → PDF

Cette conversion utilise **LibreOffice**, un logiciel gratuit. Installez-le depuis
<https://fr.libreoffice.org/download/telecharger-libreoffice/> ; PDF Atelier le détecte automatiquement.
Les autres outils n'en ont pas besoin.
