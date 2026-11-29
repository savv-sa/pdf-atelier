"""Protection par mot de passe (AES-256) et retrait autorisé d'une protection.

Le retrait exige toujours le mot de passe : le logiciel ne contourne jamais une
protection dont l'utilisateur ne détient pas les droits.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pikepdf

from .compress import open_pikepdf
from .errors import FichierProtege, MotDePasseIncorrect, ParametreInvalide
from .fileio import Progress, atomic_output, check_exists, is_pdf_file, no_progress
from .errors import FichierInvalide


@dataclass
class Permissions:
    imprimer: bool = True
    modifier: bool = False
    copier: bool = False
    annoter: bool = False
    remplir_formulaires: bool = True
    assembler: bool = False
    accessibilite: bool = True


@dataclass
class ProtectionInfo:
    encrypted: bool
    needs_password_to_open: bool
    has_restrictions: bool
    method: str = ""


def protect_pdf(source, output, open_password: str, owner_password: Optional[str] = None,
                permissions: Permissions = Permissions(), password: Optional[str] = None,
                progress: Progress = no_progress) -> Path:
    """Chiffre le PDF en AES-256.

    * `open_password` : mot de passe demandé à l'ouverture (peut être vide si l'on
      veut seulement restreindre les droits, mais alors `owner_password` est requis) ;
    * `owner_password` : mot de passe « propriétaire » pour modifier les droits.
    """
    open_password = open_password or ""
    owner_password = owner_password or ""
    if not open_password and not owner_password:
        raise ParametreInvalide("Saisissez au moins un mot de passe.")
    if open_password and len(open_password) < 4:
        raise ParametreInvalide("Le mot de passe doit contenir au moins 4 caractères.")
    if not owner_password:
        owner_password = open_password
    progress(0.1, "Ouverture du document…")
    pdf = open_pikepdf(source, password)
    try:
        allow = pikepdf.Permissions(
            accessibility=permissions.accessibilite,
            extract=permissions.copier,
            modify_annotation=permissions.annoter,
            modify_assembly=permissions.assembler,
            modify_form=permissions.remplir_formulaires,
            modify_other=permissions.modifier,
            print_lowres=permissions.imprimer,
            print_highres=permissions.imprimer,
        )
        progress(0.5, "Chiffrement…")
        with atomic_output(output, [source]) as tmp:
            pdf.save(str(tmp), encryption=pikepdf.Encryption(
                user=open_password, owner=owner_password, R=6, allow=allow, aes=True, metadata=True))
    finally:
        pdf.close()
    progress(1.0, "Document protégé")
    return Path(output)


def protection_info(source) -> ProtectionInfo:
    p = check_exists(source)
    if not is_pdf_file(p):
        raise FichierInvalide(f"« {p.name} » n'est pas un fichier PDF valide.")
    try:
        with pikepdf.open(str(p)) as pdf:
            if not pdf.is_encrypted:
                return ProtectionInfo(False, False, False)
            allow = pdf.allow
            restricted = not all([allow.extract, allow.modify_other, allow.print_highres,
                                  allow.modify_annotation, allow.modify_form, allow.modify_assembly])
            return ProtectionInfo(True, False, restricted, str(pdf.encryption.stream_method))
    except pikepdf.PasswordError:
        return ProtectionInfo(True, True, True)
    except pikepdf.PdfError as exc:
        raise FichierInvalide(f"Le fichier « {p.name} » est endommagé.", details=str(exc)) from exc


def remove_protection(source, output, password: str, progress: Progress = no_progress) -> Path:
    """Enregistre une copie non chiffrée, uniquement avec le bon mot de passe.

    Si le document s'ouvre sans mot de passe mais comporte des restrictions, le
    mot de passe *propriétaire* est exigé pour lever ces restrictions.
    """
    if not password:
        raise ParametreInvalide("Saisissez le mot de passe du document.")
    info = protection_info(source)
    if not info.encrypted:
        raise ParametreInvalide("Ce document n'est pas protégé : il n'y a rien à retirer.")
    p = Path(source)
    progress(0.2, "Vérification du mot de passe…")
    try:
        pdf = pikepdf.open(str(p), password=password)
    except pikepdf.PasswordError as exc:
        raise MotDePasseIncorrect("Le mot de passe est incorrect.") from exc
    try:
        if not info.needs_password_to_open and not pdf.owner_password_matched:
            # Le document s'ouvre librement : seul le mot de passe propriétaire
            # donne le droit de lever les restrictions.
            raise FichierProtege(
                "Ce mot de passe ne donne pas le droit de retirer les restrictions. "
                "Le mot de passe « propriétaire » du document est nécessaire.")
        if info.needs_password_to_open and not (pdf.owner_password_matched or pdf.user_password_matched):
            raise MotDePasseIncorrect("Le mot de passe est incorrect.")
        if info.has_restrictions and not pdf.owner_password_matched and pdf.user_password_matched \
                and info.needs_password_to_open:
            # mot de passe d'ouverture correct mais restrictions posées par l'auteur
            raise FichierProtege(
                "Ce mot de passe permet d'ouvrir le document, mais pas de retirer ses restrictions. "
                "Le mot de passe « propriétaire » est nécessaire.")
        progress(0.6, "Enregistrement d'une copie sans protection…")
        with atomic_output(output, [source]) as tmp:
            pdf.save(str(tmp), encryption=False)
    finally:
        pdf.close()
    progress(1.0, "Protection retirée")
    return Path(output)
