"""Champ « Tolérance » unique d'un maillon : désignation ISO, écarts ES et EI, ou vide.

Module à part de services/import_maillons (qui demande openpyxl) : la page web l'appelle sans charger Excel.
Réutilisable par le bureau. Ce module n'importe ni streamlit ni plotly.
"""

import math
import re

from chainecotes.core.errors import ErreurChaine
from chainecotes.core.iso286 import lireDesignation


_NOMBRE_TOL = r"[+-]?\s*\d+(?:[.,]\d+)?"
_TOL_ISO = re.compile(r"^(?:(\d+(?:[.,]\d+)?)\s*)?([A-Za-z]{1,2})\s*(\d{1,2})$")
_TOL_SYMETRIQUE = re.compile(rf"^(?:±|\+\s*/\s*-|\+-)\s*({_NOMBRE_TOL})$")
_TOL_DEUX = re.compile(rf"^({_NOMBRE_TOL})(?:\s*[/;]\s*|\s+|(?=[+-]))({_NOMBRE_TOL})$")
_AIDE_TOL = "Essayer H7, ±0,1 ou +0,1/-0,02."


def _nombreTol(texte: str) -> float:
    return float(re.sub(r"\s", "", texte).replace(",", "."))


def _fr(v: float) -> str:
    return f"{v:g}".replace(".", ",").replace("-", "−")


def lireTolerance(texte, cote: float | None = None) -> dict:
    """Analyse le champ « Tolérance » d'un maillon : désignation ISO, écarts ou vide.

    Entrées : texte saisi ; cote (mm), facultative : si elle est donnée, une désignation ISO est vérifiée à cette cote.
    Reconnu : « H7 », « g6 », « js5 » (désignation), précédée ou non de la cote du maillon (« 20H7 ») ; « ±0,1 », « +/-0.1 » (symétrique) ; « +0,1/-0,02 »,
    « +0.1 -0.02 », « 0/-0,05 » (ES puis EI, en mm) ; vide (tolérance générale).
    Sortie : dict genre « vide », « iso » (iso) ou « ecarts » (es, ei, en mm).
    Erreur : ErreurChaine, avec une phrase claire, si le texte n'est rien de cela, si ES < EI ou si la désignation
    est inconnue à cette cote.
    """
    t = re.sub(r"\s+", " ", str(texte or "").replace("−", "-").replace("–", "-").replace(" ", " ")).strip()
    t = re.sub(r"\s*mm$", "", t, flags=re.IGNORECASE)
    if not t:
        return {"genre": "vide"}
    m = _TOL_ISO.match(t)
    if m:
        entete, lettres, qualite = m.groups()
        iso = lettres + qualite
        if lettres.upper() == "IT":
            raise ErreurChaine(
                "Chaine:Tolerance:classe",
                f"« {t} » : IT{qualite} donne la largeur de la tolérance, pas sa position. Écrire H{qualite}, "
                f"js{qualite} ou ±0,1.",
            )
        if entete is not None and cote is None:
            raise ErreurChaine(
                "Chaine:Tolerance:cote", f"« {t} » : écrire la cote {entete} dans la colonne Cote, puis {iso}."
            )
        if entete is not None and not math.isclose(_nombreTol(entete), cote, abs_tol=1e-9):
            raise ErreurChaine(
                "Chaine:Tolerance:cote",
                f"« {t} » : la cote écrite ({entete}) diffère de la cote du maillon ({_fr(cote)}).",
            )
        if cote is not None:
            lireDesignation(iso, cote)  # désignation inconnue à cette cote : l'erreur dit pourquoi
        return {"genre": "iso", "iso": iso}
    m = _TOL_SYMETRIQUE.match(t)
    if m:
        demi = abs(_nombreTol(m.group(1)))
        return {"genre": "ecarts", "es": demi, "ei": -demi}
    m = _TOL_DEUX.match(t)
    if m:
        es, ei = _nombreTol(m.group(1)), _nombreTol(m.group(2))
        if es < ei:
            raise ErreurChaine(
                "Chaine:Tolerance:ordre",
                f"ES ({_fr(es)}) doit être au moins égal à EI ({_fr(ei)}) : écrire d'abord l'écart supérieur.",
            )
        return {"genre": "ecarts", "es": es, "ei": ei}
    if re.fullmatch(_NOMBRE_TOL, t):
        raise ErreurChaine("Chaine:Tolerance:seul", f"« {t} » : un seul nombre ne suffit pas. {_AIDE_TOL}")
    raise ErreurChaine("Chaine:Tolerance:illisible", f"« {t} » n'est pas une tolérance. {_AIDE_TOL}")
