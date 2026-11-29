"""Lecture des plages de pages saisies par l'utilisateur : « 1-3, 5, 8-10 »."""

from __future__ import annotations

import re
from typing import List

from .errors import ParametreInvalide

_PART = re.compile(r"^\s*(\d+)\s*(?:[-–à]\s*(\d+|fin))?\s*$", re.IGNORECASE)


def parse_ranges(text: str, total_pages: int) -> List[List[int]]:
    """Convertit « 1-3, 5, 8-fin » en groupes d'indices (base 0).

    Chaque élément séparé par une virgule ou un point-virgule devient un groupe.
    Les numéros saisis par l'utilisateur commencent à 1.
    """
    if total_pages <= 0:
        raise ParametreInvalide("Le document ne contient aucune page.")
    text = (text or "").strip()
    if not text:
        raise ParametreInvalide("Indiquez au moins une page ou une plage de pages (ex. : 1-3, 5).")
    groups: List[List[int]] = []
    for raw in re.split(r"[,;]", text):
        if not raw.strip():
            continue
        m = _PART.match(raw)
        if not m:
            raise ParametreInvalide(
                f"« {raw.strip()} » n'est pas compris. Utilisez par exemple : 1-3, 5, 8-10."
            )
        start = int(m.group(1))
        end_txt = m.group(2)
        if end_txt is None:
            end = start
        elif end_txt.lower() == "fin":
            end = total_pages
        else:
            end = int(end_txt)
        if start < 1 or end < 1:
            raise ParametreInvalide("Les numéros de page commencent à 1.")
        if start > total_pages or end > total_pages:
            raise ParametreInvalide(
                f"La page {max(start, end)} n'existe pas : le document compte {total_pages} page(s)."
            )
        if end < start:
            raise ParametreInvalide(f"La plage « {raw.strip()} » est à l'envers ({start} > {end}).")
        groups.append(list(range(start - 1, end)))
    if not groups:
        raise ParametreInvalide("Indiquez au moins une page ou une plage de pages (ex. : 1-3, 5).")
    return groups


def parse_pages(text: str, total_pages: int) -> List[int]:
    """Comme parse_ranges mais renvoie une liste plate, sans doublon, dans l'ordre saisi."""
    seen = set()
    out: List[int] = []
    for group in parse_ranges(text, total_pages):
        for i in group:
            if i not in seen:
                seen.add(i)
                out.append(i)
    return out


def format_pages(indices) -> str:
    """[0,1,2,4] -> « 1-3, 5 »."""
    nums = sorted({i + 1 for i in indices})
    if not nums:
        return ""
    parts = []
    start = prev = nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
            continue
        parts.append(f"{start}-{prev}" if prev != start else f"{start}")
        start = prev = n
    parts.append(f"{start}-{prev}" if prev != start else f"{start}")
    return ", ".join(parts)
