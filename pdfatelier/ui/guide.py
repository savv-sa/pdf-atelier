"""Guide d'utilisation intégré (menu Aide)."""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout

GUIDE_HTML = """
<h2>Bienvenue dans PDF Atelier</h2>
<p><b>Principe :</b> choisissez un outil dans la barre de gauche (ou sur l'accueil), glissez votre fichier dans la
zone prévue, réglez les options, puis cliquez sur le bouton rouge en bas à droite. Le logiciel vous demande
où enregistrer le résultat : <b>votre fichier d'origine n'est jamais modifié</b>.</p>
<h3>Organiser</h3>
<ul>
<li><b>Fusionner</b> : ajoutez plusieurs PDF, glissez-les pour changer l'ordre, cliquez sur « Fusionner ».</li>
<li><b>Diviser</b> : indiquez des plages comme <i>1-3, 5, 8-fin</i>. Chaque plage devient un fichier.</li>
<li><b>Supprimer des pages</b> : double-cliquez sur les pages à retirer (elles se barrent en rouge).</li>
<li><b>Organiser</b> : glissez les miniatures ; flèches pour déplacer, boutons pour pivoter ou retirer.</li>
<li><b>Faire pivoter</b> : choisissez « Tout le document » ou « Pages sélectionnées », puis l'angle.</li>
</ul>
<h3>Convertir</h3>
<ul>
<li><b>Images → PDF</b> : JPG, PNG, WEBP ; format de page, orientation, marges.</li>
<li><b>PDF → Images</b> : JPG ou PNG, résolution et qualité au choix.</li>
<li><b>Word, Excel, PowerPoint → PDF</b> : nécessite LibreOffice (gratuit). Les fichiers texte (.txt) se
convertissent directement.</li>
<li><b>PDF → Word</b> : récupère le texte dans un document Word modifiable.</li>
</ul>
<h3>Modifier et signer</h3>
<ul>
<li>Choisissez un outil dans la barre (Texte, Date, Case, Signature…), puis cliquez sur la page.</li>
<li>Pour déplacer un élément : outil « Sélectionner », puis faites-le glisser. La poignée bleue en bas
à droite permet de l'agrandir. Le panneau de droite permet de régler police, taille, couleur et position au
millimètre près.</li>
<li>Touche <b>Suppr</b> ou <b>⌫</b> : supprimer l'élément sélectionné. <b>⌘Z</b> : annuler.</li>
<li>Formulaires : si le PDF contient des champs, l'onglet « Formulaire » apparaît à droite.</li>
</ul>
<h3>Optimiser et sécuriser</h3>
<ul>
<li><b>Compresser</b> : trois niveaux ; la taille avant/après s'affiche.</li>
<li><b>Reconnaissance de texte (OCR)</b> : rend un scan consultable (recherche, copie du texte).</li>
<li><b>Protéger</b> : mot de passe (chiffrement AES 256 bits) et autorisations.</li>
<li><b>Retirer une protection</b> : uniquement avec le mot de passe du document.</li>
</ul>
<h3>Confidentialité</h3>
<p>Aucun fichier n'est envoyé sur Internet. Aucune publicité, aucun abonnement, aucune collecte de données.</p>
"""


class GuideDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Guide d'utilisation")
        self.resize(720, 640)
        lay = QVBoxLayout(self)
        tb = QTextBrowser()
        tb.setHtml(GUIDE_HTML)
        tb.setOpenExternalLinks(True)
        lay.addWidget(tb)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText("Fermer")
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
