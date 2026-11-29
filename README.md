# PDF Atelier

Logiciel de gestion de PDF pour **macOS**, entièrement en français, gratuit, sans publicité ni abonnement.
Tous les documents sont traités **sur votre ordinateur** : rien n'est envoyé sur Internet.

**[⬇ Télécharger la dernière version](https://github.com/savv-sa/pdf-atelier/releases/latest)** (fichier `.dmg`).
Choisissez `arm64` pour un Mac Apple Silicon (M1, M2, M3, M4), ou `x86_64` pour un Mac Intel.

## Outils

| Organiser | Convertir | Modifier et signer | Optimiser et sécuriser |
|---|---|---|---|
| Fusionner | Images → PDF | Remplir et modifier (texte, dates, cases, formulaires) | Compresser |
| Diviser | PDF → Images (JPG/PNG) | Signer (dessin ou image) | Reconnaissance de texte (OCR) |
| Supprimer des pages | Word / Excel / PowerPoint / TXT → PDF | Annoter (surligner, notes, dessin, flèches, formes) | Protéger par mot de passe |
| Organiser les pages | PDF → Word | | Retirer une protection (avec le mot de passe) |
| Faire pivoter | | | |

## Documentation

- [Installation pas à pas](docs/INSTALLATION.md)
- [Guide d'utilisation](docs/UTILISATION.md)
- [Fonctionnalités opérationnelles et limites](docs/FONCTIONNALITES.md)
- [Mise à jour et dépannage](docs/MISE-A-JOUR-ET-DEPANNAGE.md)
- [Architecture technique](docs/ARCHITECTURE.md)
- [Tests](docs/TESTS.md)
- [Licences des composants](LICENCES-TIERS.md)

## Pour les développeurs

```bash
python3 -m pip install -r requirements-dev.txt
python3 -m pdfatelier              # lancer l'application
QT_QPA_PLATFORM=offscreen python3 -m pytest   # lancer les tests
bash packaging/build_macos.sh      # construire le .app et le .dmg (sur un Mac)
```

Chaque envoi sur la branche `main` déclenche la construction automatique sur des Mac de GitHub
(onglet **Actions**). Chaque étiquette `vX.Y.Z` publie une nouvelle version dans **Releases**.
