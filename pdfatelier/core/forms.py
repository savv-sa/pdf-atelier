"""Lecture et remplissage des champs de formulaire interactifs existants (AcroForm)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import pypdf
from pypdf.generic import NameObject

from .errors import ParametreInvalide
from .fileio import Progress, atomic_output, check_cancel, no_progress, open_pdf


@dataclass
class FormField:
    name: str
    label: str
    kind: str                      # "texte", "case", "choix", "radio", "signature", "autre"
    value: str = ""
    options: List[str] = field(default_factory=list)
    on_value: str = "/Yes"         # valeur « cochée » pour les cases
    read_only: bool = False
    multiline: bool = False
    page: int = -1


def _on_states(obj) -> List[str]:
    states = []
    kids = obj.get("/Kids") or [obj]
    for kid in kids:
        kid = kid.get_object()
        ap = kid.get("/AP")
        if ap and "/N" in ap:
            for k in ap["/N"].keys():
                if k != "/Off" and k not in states:
                    states.append(k)
    return states


def list_fields(source, password: Optional[str] = None) -> List[FormField]:
    reader = open_pdf(source, password)
    raw = reader.get_fields() or {}
    page_of: Dict[str, int] = {}
    for i, page in enumerate(reader.pages):
        for a in page.get("/Annots") or []:
            a = a.get_object()
            if a.get("/Subtype") != "/Widget":
                continue
            parent = a.get("/Parent")
            names = []
            node = a
            while node is not None:
                if "/T" in node:
                    names.append(str(node["/T"]))
                node = node.get("/Parent").get_object() if node.get("/Parent") else None
            if names:
                page_of.setdefault(".".join(reversed(names)), i)
            del parent
    fields: List[FormField] = []
    for name, f in raw.items():
        ft = f.get("/FT")
        flags = int(f.get("/Ff", 0) or 0)
        value = f.get("/V")
        label = str(f.get("/TU") or name)
        ff = FormField(name=name, label=label, kind="autre", read_only=bool(flags & 1), page=page_of.get(name, -1))
        if ft == "/Tx":
            ff.kind = "texte"
            ff.multiline = bool(flags & (1 << 12))
            ff.value = "" if value is None else str(value)
        elif ft == "/Btn":
            if flags & (1 << 16):  # bouton poussoir : rien à remplir
                continue
            try:
                obj = f.indirect_reference.get_object() if getattr(f, "indirect_reference", None) else None
            except Exception:
                obj = None
            states = _on_states(obj) if obj is not None else []
            if flags & (1 << 15):
                ff.kind = "radio"
                ff.options = [s.lstrip("/") for s in states] or [s.lstrip("/") for s in (f.get("/_States_") or []) if s != "/Off"]
                ff.value = "" if value in (None, "/Off") else str(value).lstrip("/")
            else:
                ff.kind = "case"
                ff.on_value = states[0] if states else "/Yes"
                ff.value = "oui" if value not in (None, "/Off", "") else ""
        elif ft == "/Ch":
            ff.kind = "choix"
            opts = []
            for o in f.get("/Opt") or []:
                o = o.get_object() if hasattr(o, "get_object") else o
                opts.append(str(o[1] if isinstance(o, list) and len(o) > 1 else (o[0] if isinstance(o, list) else o)))
            ff.options = opts
            ff.value = "" if value is None else str(value)
        elif ft == "/Sig":
            ff.kind = "signature"
        else:
            continue
        fields.append(ff)
    return fields


def fill_fields(source, values: Dict[str, object], output, password: Optional[str] = None,
                flatten: bool = False, progress: Progress = no_progress) -> Path:
    """Remplit les champs. `values` : nom -> texte, ou booléen pour les cases à cocher."""
    reader = open_pdf(source, password)
    if not reader.get_fields():
        raise ParametreInvalide("Ce document ne contient aucun champ de formulaire à remplir.")
    known = {f.name: f for f in list_fields(source, password)}
    unknown = [k for k in values if k not in known]
    if unknown:
        raise ParametreInvalide(f"Champ inconnu : {unknown[0]}")
    writer = pypdf.PdfWriter(clone_from=reader)
    pdf_values: Dict[str, object] = {}
    for name, val in values.items():
        f = known[name]
        if f.read_only:
            continue
        if f.kind == "case":
            pdf_values[name] = f.on_value if (val is True or str(val).lower() in ("oui", "true", "1", "yes")) else "/Off"
        elif f.kind == "radio":
            pdf_values[name] = "/" + str(val).lstrip("/") if val else "/Off"
        else:
            pdf_values[name] = "" if val is None else str(val)
    n = len(writer.pages)
    for i, page in enumerate(writer.pages):
        check_cancel(progress, i / (n + 1), f"Remplissage de la page {i + 1}/{n}")
        if page.get("/Annots"):
            writer.update_page_form_field_values(page, pdf_values, auto_regenerate=False)
    writer.set_need_appearances_writer(True)
    with atomic_output(output, [source]) as tmp:
        with open(tmp, "wb") as fh:
            writer.write(fh)
        if flatten:
            _flatten_with_pdfium(tmp)
    progress(1.0, "Formulaire enregistré")
    return Path(output)


def _flatten_with_pdfium(path) -> None:
    """Fige les champs remplis dans le contenu des pages (plus modifiables ensuite)."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as raw
    from .render import PDFIUM_LOCK
    with PDFIUM_LOCK:
        doc = pdfium.PdfDocument(str(path))
        try:
            doc.init_forms()
        except Exception:
            pass
        for i in range(len(doc)):
            page = doc[i]
            raw.FPDFPage_Flatten(page, raw.FLAT_NORMALDISPLAY)
            page.close()
        tmp = Path(str(path) + ".flat")
        doc.save(str(tmp))
        doc.close()
    # Retire la définition des champs : le formulaire n'est plus modifiable
    import pikepdf
    with pikepdf.open(str(tmp)) as pdf:
        if "/AcroForm" in pdf.Root:
            del pdf.Root["/AcroForm"]
        for page in pdf.pages:
            annots = page.obj.get("/Annots")
            if annots is not None:
                keep = [a for a in annots if a.get("/Subtype") != "/Widget"]
                if keep:
                    page.obj["/Annots"] = pikepdf.Array(keep)
                else:
                    del page.obj["/Annots"]
        pdf.save(str(path))
    tmp.unlink(missing_ok=True)
