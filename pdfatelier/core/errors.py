"""Erreurs métier avec des messages compréhensibles par tous, en français."""


class PdfAtelierError(Exception):
    """Erreur affichable directement à l'utilisateur."""

    def __init__(self, message: str, details: str = ""):
        super().__init__(message)
        self.message = message
        self.details = details

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.message


class FichierIntrouvable(PdfAtelierError):
    pass


class FichierInvalide(PdfAtelierError):
    """Fichier corrompu, vide ou qui n'est pas du type attendu."""


class FichierProtege(PdfAtelierError):
    """Le PDF est chiffré et le mot de passe est absent ou incorrect."""


class MotDePasseIncorrect(FichierProtege):
    pass


class EcrasementInterdit(PdfAtelierError):
    """Tentative d'enregistrer par-dessus un fichier d'origine."""


class OperationAnnulee(PdfAtelierError):
    def __init__(self):
        super().__init__("Opération annulée.")


class OutilIndisponible(PdfAtelierError):
    """Un composant externe nécessaire (ex. LibreOffice) n'est pas installé."""


class ParametreInvalide(PdfAtelierError):
    pass
