"""Lecture sûre des fichiers et écriture protégée des résultats.

Règles appliquées partout dans le logiciel :
* les fichiers d'origine ne sont jamais modifiés ni écrasés ;
* un résultat est d'abord écrit dans un fichier temporaire, puis renommé
  d'un seul coup : en cas d'erreur ou de coupure, aucun fichier à moitié écrit ;
* chaque fichier importé est vérifié avant traitement.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path
from typing import Callable, Iterable, Iterator, Optional

import pypdf
from pypdf.errors import FileNotDecryptedError, PdfReadError

from .errors import (
    EcrasementInterdit,
    FichierIntrouvable,
    FichierInvalide,
    FichierProtege,
    MotDePasseIncorrect,
    OperationAnnulee,
)

# Type des fonctions de suivi de progression : (fraction 0..1, message) -> None.
# Elles peuvent lever OperationAnnulee pour interrompre le traitement.
Progress = Callable[[float, str], None]


def no_progress(_fraction: float, _message: str = "") -> None:
    return None


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
PDF_EXTENSIONS = {".pdf"}


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.exists() and b.exists() and os.path.samefile(a, b)
    except OSError:
        return False


def check_output_path(output: os.PathLike | str, inputs: Iterable[os.PathLike | str] = ()) -> Path:
    """Vérifie qu'on n'écrit pas par-dessus un fichier d'origine."""
    out = Path(output).expanduser()
    if not out.name:
        raise FichierInvalide("Le nom du fichier de destination est vide.")
    for src in inputs:
        src = Path(src).expanduser()
        if out.resolve() == src.resolve() or _same_file(out, src):
            raise EcrasementInterdit(
                "Pour protéger vos documents, le résultat ne peut pas remplacer "
                f"le fichier d'origine « {src.name} ». Choisissez un autre nom."
            )
    if not out.parent.exists():
        raise FichierIntrouvable(f"Le dossier de destination « {out.parent} » n'existe pas.")
    if not os.access(out.parent, os.W_OK):
        raise FichierInvalide(
            f"Impossible d'écrire dans le dossier « {out.parent} ». Vérifiez les autorisations."
        )
    return out


@contextlib.contextmanager
def atomic_output(output: os.PathLike | str, inputs: Iterable[os.PathLike | str] = ()) -> Iterator[Path]:
    """Fournit un chemin temporaire ; le résultat n'apparaît qu'en cas de succès.

    Exemple ::

        with atomic_output("resultat.pdf", inputs=[source]) as tmp:
            writer.write(tmp)
    """
    out = check_output_path(output, inputs)
    fd, tmp_name = tempfile.mkstemp(prefix=".pdfatelier-", suffix=out.suffix or ".tmp", dir=out.parent)
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        yield tmp
        if not tmp.exists() or tmp.stat().st_size == 0:
            raise FichierInvalide("Le fichier produit est vide : l'opération a échoué.")
        os.replace(tmp, out)
    finally:
        with contextlib.suppress(OSError):
            if tmp.exists():
                tmp.unlink()


def unique_path(path: os.PathLike | str) -> Path:
    """Retourne `path`, ou « nom (2).ext », « nom (3).ext »… s'il existe déjà."""
    p = Path(path)
    if not p.exists():
        return p
    i = 2
    while True:
        candidate = p.with_name(f"{p.stem} ({i}){p.suffix}")
        if not candidate.exists():
            return candidate
        i += 1


def suggested_output(source: os.PathLike | str, suffix: str, ext: str = ".pdf",
                     folder: Optional[os.PathLike | str] = None) -> Path:
    """Nom de sortie proposé : « Contrat - fusionné.pdf » dans le même dossier."""
    src = Path(source)
    base = Path(folder) if folder else src.parent
    return unique_path(base / f"{src.stem} - {suffix}{ext}")


def check_exists(path: os.PathLike | str) -> Path:
    p = Path(path).expanduser()
    if not p.exists():
        raise FichierIntrouvable(f"Le fichier « {p.name} » est introuvable. A-t-il été déplacé ou supprimé ?")
    if p.is_dir():
        raise FichierInvalide(f"« {p.name} » est un dossier, pas un fichier.")
    if p.stat().st_size == 0:
        raise FichierInvalide(f"Le fichier « {p.name} » est vide.")
    return p


def is_pdf_file(path: os.PathLike | str) -> bool:
    try:
        with open(path, "rb") as fh:
            head = fh.read(1024)
        return b"%PDF-" in head
    except OSError:
        return False


def open_pdf(path: os.PathLike | str, password: Optional[str] = None) -> pypdf.PdfReader:
    """Ouvre un PDF en vérifiant qu'il est lisible ; messages clairs sinon."""
    p = check_exists(path)
    if not is_pdf_file(p):
        raise FichierInvalide(f"« {p.name} » n'est pas un fichier PDF valide.")
    try:
        reader = pypdf.PdfReader(str(p), strict=False)
    except (PdfReadError, ValueError, OSError, KeyError, TypeError) as exc:
        raise FichierInvalide(
            f"Le fichier « {p.name} » est endommagé et ne peut pas être lu.", details=str(exc)
        ) from exc
    if reader.is_encrypted:
        try:
            result = reader.decrypt(password or "")
        except Exception as exc:  # algorithmes non pris en charge, etc.
            raise FichierProtege(
                f"« {p.name} » est protégé par un chiffrement qui n'est pas pris en charge.",
                details=str(exc),
            ) from exc
        if result == 0:
            if password:
                raise MotDePasseIncorrect(f"Le mot de passe de « {p.name} » est incorrect.")
            raise FichierProtege(
                f"« {p.name} » est protégé par un mot de passe. "
                "Utilisez l'outil « Retirer la protection » avec le mot de passe."
            )
    try:
        count = len(reader.pages)
    except (PdfReadError, FileNotDecryptedError, ValueError, KeyError, TypeError, RecursionError) as exc:
        raise FichierInvalide(
            f"Le fichier « {p.name} » est endommagé : ses pages ne peuvent pas être lues.",
            details=str(exc),
        ) from exc
    if count == 0:
        raise FichierInvalide(f"Le fichier « {p.name} » ne contient aucune page.")
    return reader


def page_count(path: os.PathLike | str, password: Optional[str] = None) -> int:
    return len(open_pdf(path, password).pages)


def check_cancel(progress: Progress, fraction: float, message: str = "") -> None:
    """Appelle le suivi de progression (qui peut lever OperationAnnulee)."""
    progress(max(0.0, min(1.0, fraction)), message)


def human_size(n_bytes: int) -> str:
    size = float(n_bytes)
    for unit in ("octets", "Ko", "Mo", "Go"):
        if size < 1024 or unit == "Go":
            if unit == "octets":
                return f"{int(size)} octets"
            return f"{size:.1f} {unit}".replace(".", ",")
        size /= 1024
    return f"{size:.1f} Go"  # pragma: no cover


__all__ = [
    "Progress", "no_progress", "check_output_path", "atomic_output", "unique_path",
    "suggested_output", "check_exists", "is_pdf_file", "open_pdf", "page_count",
    "check_cancel", "human_size", "IMAGE_EXTENSIONS", "PDF_EXTENSIONS", "OperationAnnulee",
]
