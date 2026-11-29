# Fonctionnalités opérationnelles et limites

Chaque fonctionnalité ci-dessous est couverte par des tests automatiques qui créent de vrais
fichiers et vérifient le résultat (voir [TESTS.md](TESTS.md)). Ces tests passent sous Linux et
sur de vrais Mac (Apple Silicon et Intel) avant chaque construction de l'application.

## Fonctionnalités opérationnelles

| Outil | Ce qui fonctionne |
|---|---|
| **Fusionner** | Plusieurs PDF, ordre modifiable (glisser ou flèches), un signet par fichier, PDF protégés acceptés avec leur mot de passe |
| **Diviser** | Par plages (`1-3, 5, 8-fin`), extraction dans un seul fichier, toutes les N pages, une page par fichier ; sélection par miniatures |
| **Supprimer des pages** | Miniatures, sélection multiple, marquage visuel, confirmation, nouvelle version enregistrée |
| **Organiser les pages** | Glisser-déposer des miniatures, déplacer, pivoter, retirer, annuler les changements |
| **Faire pivoter** | 90°, 180°, 270°, tout le document ou pages sélectionnées, aperçu avant enregistrement |
| **Images → PDF** | JPG, JPEG, PNG, WEBP ; plusieurs images ; ordre ; A4/A3/A5/Lettre/Légal/taille de l'image ; orientation ; 4 modes d'ajustement ; marges ; orientation EXIF des photos respectée ; transparence gérée |
| **PDF → Images** | JPG ou PNG ; 72 à 600 DPI ; qualité JPG ; toutes les pages ou une sélection |
| **TXT → PDF** | UTF-8, UTF-16, Windows-1252 ; retour à la ligne automatique ; numéros de page |
| **Word / Excel / PowerPoint → PDF** | Via LibreOffice s'il est installé (testé avec .docx et .csv) ; message clair sinon ; fichiers corrompus refusés |
| **PDF → Word** | Texte et paragraphes, un saut de page par page |
| **Remplir et modifier** | Texte libre (6 polices, taille, gras, italique, couleur), dates (5 formats), cases cochées (✓ ou ✗), zones de texte avec retour à la ligne, images, masquage blanc ; déplacement, redimensionnement, position au millimètre, dupliquer, supprimer, annuler (⌘Z) ; accents et alphabets non latins |
| **Formulaires** | Détection et remplissage des champs existants (texte, cases, listes, boutons radio), option pour figer les champs |
| **Signer** | Dessin à la souris/trackpad (3 couleurs, épaisseur), import d'image avec fond rendu transparent, signatures mémorisées localement, redimensionnement proportionnel, ajout de date |
| **Annoter** | Surlignage, commentaires (vraies notes PDF visibles dans Aperçu/Acrobat), dessin à main levée, flèches, lignes, rectangles, ellipses, texte |
| **Compresser** | 3 niveaux ; taille avant/après et gain affichés ; texte toujours net ; jamais de fichier plus gros que l'original |
| **OCR** | PDF scannés et images ; texte recherchable et copiable ; aspect du document inchangé ; français, anglais, allemand, espagnol, italien, portugais ; pages contenant déjà du texte ignorées (option) ; texte copiable ou enregistrable en .txt |
| **Protéger** | AES 256 bits ; mot de passe d'ouverture ; mot de passe propriétaire ; 6 autorisations |
| **Retirer une protection** | Uniquement avec le bon mot de passe ; le mot de passe propriétaire est exigé pour lever des restrictions |

## Sécurité et fiabilité (testées)

- L'original n'est **jamais** écrasé : il est impossible de choisir le fichier source comme destination.
- Écriture atomique : aucune trace de fichier partiel en cas d'erreur ou d'annulation.
- Fichiers vides, faux PDF, PDF endommagés, images corrompues : message clair, aucun plantage.
- PDF protégés : demande du mot de passe (3 essais), jamais de contournement.
- Gros documents (testé avec 600 pages) ; annulation des opérations longues.
- Aucune connexion Internet, aucune publicité, aucun abonnement, aucune collecte de données.

## Limites connues

- **Application non signée par Apple** : à la première ouverture, macOS demande une confirmation
  (voir le guide d'installation). Une signature officielle nécessite un compte développeur Apple payant (99 $/an).
- **Word, Excel, PowerPoint → PDF** nécessite LibreOffice (gratuit, à installer séparément).
  Sans lui, seule la conversion TXT → PDF est disponible dans cet outil.
- **PDF → Word** récupère le texte et les paragraphes, mais **pas** la mise en page complexe
  (colonnes, tableaux, images, polices exactes). Un PDF scanné doit d'abord passer par l'OCR.
- **Modifier un texte déjà présent** dans le PDF n'est pas possible : on peut le masquer (rectangle blanc)
  et écrire par-dessus. Le texte masqué reste présent dans le fichier (ce n'est pas une suppression sécurisée).
- **Surlignage, dessins, formes et textes ajoutés** sont intégrés à la page (visibles partout, mais plus
  modifiables ensuite comme des annotations). Seuls les **commentaires** restent de vraies annotations modifiables.
- **Signature** : il s'agit d'une signature visuelle (image), pas d'une signature électronique certifiée
  (certificat numérique, valeur légale renforcée).
- **OCR** : la qualité dépend du scan (une résolution d'au moins 200 DPI est recommandée). L'écriture
  manuscrite est mal reconnue. Le moteur intégré de macOS requiert macOS 11 ou plus récent.
- **Compression** : les PDF composés surtout de texte se réduisent peu (ils sont déjà légers).
- **Polices** : 6 familles proposées (Helvetica, Times, Courier et DejaVu Sans/Serif/Mono).
