"""Opérations sur les pages : extraire, diviser, supprimer, réorganiser, pivoter."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

import pypdf

from .errors import ParametreInvalide
from .fileio import Progress, atomic_output, check_cancel, no_progress, open_pdf, unique_path


def _write(writer: pypdf.PdfWriter, output, inputs) -> Path:
    with atomic_output(output, inputs) as tmp:
        with open(tmp, "wb") as fh:
            writer.write(fh)
    return Path(output)


def _check_indices(indices: Iterable[int], total: int) -> List[int]:
    out = list(indices)
    for i in out:
        if not (0 <= i < total):
            raise ParametreInvalide(f"La page {i + 1} n'existe pas (le document compte {total} page(s)).")
    return out


def build_document(source, page_specs: Sequence[tuple], output, password: Optional[str] = None,
                   progress: Progress = no_progress) -> Path:
    """Construit un nouveau PDF à partir d'une liste (indice_page, rotation_supplémentaire).

    C'est la brique commune à l'organisation, la suppression et la rotation :
    l'ordre de la liste donne l'ordre des pages ; une page absente est supprimée.
    """
    reader = open_pdf(source, password)
    total = len(reader.pages)
    if not page_specs:
        raise ParametreInvalide("Le document final doit contenir au moins une page.")
    writer = pypdf.PdfWriter()
    n = len(page_specs)
    for k, (idx, extra_rotation) in enumerate(page_specs):
        _check_indices([idx], total)
        if extra_rotation % 90 != 0:
            raise ParametreInvalide("La rotation doit être un multiple de 90 degrés.")
        check_cancel(progress, k / (n + 1), f"Page {k + 1}/{n}")
        page = writer.add_page(reader.pages[idx])
        if extra_rotation % 360:
            page.rotate(extra_rotation % 360)
    _copy_metadata(reader, writer)
    check_cancel(progress, n / (n + 1), "Enregistrement…")
    result = _write(writer, output, [source])
    progress(1.0, "Terminé")
    return result


def _copy_metadata(reader: pypdf.PdfReader, writer: pypdf.PdfWriter) -> None:
    try:
        if reader.metadata:
            writer.add_metadata({k: str(v) for k, v in reader.metadata.items() if isinstance(k, str)})
    except Exception:  # métadonnées abîmées : on les ignore, ce n'est pas bloquant
        pass


def extract_pages(source, indices: Sequence[int], output, password: Optional[str] = None,
                  progress: Progress = no_progress) -> Path:
    """Crée un PDF contenant uniquement les pages `indices` (base 0), dans cet ordre."""
    if not indices:
        raise ParametreInvalide("Sélectionnez au moins une page à extraire.")
    return build_document(source, [(i, 0) for i in indices], output, password, progress)


def delete_pages(source, indices_to_delete: Iterable[int], output, password: Optional[str] = None,
                 progress: Progress = no_progress) -> Path:
    reader = open_pdf(source, password)
    total = len(reader.pages)
    to_delete = set(_check_indices(indices_to_delete, total))
    if not to_delete:
        raise ParametreInvalide("Sélectionnez au moins une page à supprimer.")
    keep = [i for i in range(total) if i not in to_delete]
    if not keep:
        raise ParametreInvalide("Impossible de supprimer toutes les pages : le document serait vide.")
    return build_document(source, [(i, 0) for i in keep], output, password, progress)


def reorder_pages(source, new_order: Sequence[int], output, password: Optional[str] = None,
                  rotations: Optional[Dict[int, int]] = None, progress: Progress = no_progress) -> Path:
    rotations = rotations or {}
    return build_document(source, [(i, rotations.get(i, 0)) for i in new_order], output, password, progress)


def rotate_pages(source, angle: int, output, indices: Optional[Iterable[int]] = None,
                 password: Optional[str] = None, progress: Progress = no_progress) -> Path:
    """Pivote les pages `indices` (toutes si None) de `angle` degrés (90, 180, 270)."""
    if angle % 90 != 0 or angle % 360 == 0:
        raise ParametreInvalide("Choisissez une rotation de 90, 180 ou 270 degrés.")
    reader = open_pdf(source, password)
    total = len(reader.pages)
    targets = set(range(total)) if indices is None else set(_check_indices(indices, total))
    if not targets:
        raise ParametreInvalide("Sélectionnez au moins une page à faire pivoter.")
    specs = [(i, angle if i in targets else 0) for i in range(total)]
    return build_document(source, specs, output, password, progress)


def split_by_groups(source, groups: Sequence[Sequence[int]], output_dir, base_name: Optional[str] = None,
                    password: Optional[str] = None, progress: Progress = no_progress) -> List[Path]:
    """Crée un fichier par groupe de pages. Retourne la liste des fichiers créés."""
    out_dir = Path(output_dir)
    if not out_dir.is_dir():
        raise ParametreInvalide(f"Le dossier « {out_dir} » n'existe pas.")
    if not groups:
        raise ParametreInvalide("Aucune page à extraire.")
    reader = open_pdf(source, password)
    total = len(reader.pages)
    base = base_name or Path(source).stem
    created: List[Path] = []
    n = len(groups)
    for k, group in enumerate(groups):
        group = _check_indices(group, total)
        if not group:
            continue
        check_cancel(progress, k / n, f"Création du fichier {k + 1}/{n}")
        first, last = group[0] + 1, group[-1] + 1
        label = f"page {first}" if len(group) == 1 else f"pages {first}-{last}"
        target = unique_path(out_dir / f"{base} - {label}.pdf")
        writer = pypdf.PdfWriter()
        for i in group:
            writer.add_page(reader.pages[i])
        created.append(_write(writer, target, [source]))
    progress(1.0, "Division terminée")
    return created


def split_every(source, every: int, output_dir, password: Optional[str] = None,
                progress: Progress = no_progress) -> List[Path]:
    """Découpe tous les `every` pages (1 = une page par fichier)."""
    if every < 1:
        raise ParametreInvalide("Le nombre de pages par fichier doit être au moins 1.")
    total = len(open_pdf(source, password).pages)
    groups = [list(range(s, min(s + every, total))) for s in range(0, total, every)]
    return split_by_groups(source, groups, output_dir, password=password, progress=progress)


def page_sizes(source, password: Optional[str] = None) -> List[tuple]:
    """(largeur, hauteur, rotation) de chaque page, en points."""
    reader = open_pdf(source, password)
    out = []
    for p in reader.pages:
        box = p.mediabox
        out.append((float(box.width), float(box.height), int(p.get("/Rotate", 0) or 0) % 360))
    return out
