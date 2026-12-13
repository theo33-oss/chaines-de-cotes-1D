"""Cartouche d'un dossier de calcul : projet, repère, indice de révision, auteur, vérificateur, statut, historique.

Le cartouche est un bloc optionnel `cartouche` du problème (enregistré dans le fichier .json, repris par les dossiers
HTML, PDF et Word). Ce module n'importe ni streamlit ni plotly.
"""

import hashlib
import json
import math

from chainecotes.core.chaine import estVide
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.iso286 import lireDesignation

CHAMPS = (
    ("projet", "Projet"),
    ("ensemble", "Ensemble ou pièce"),
    ("reference", "Référence du plan"),
    ("indice", "Indice de révision"),
    ("statut", "Statut"),
    ("auteur", "Auteur"),
    ("verificateur", "Vérificateur"),
    ("commentaire", "Remarque"),
)
STATUTS = ("Brouillon", "En revue", "Validé", "Obsolète")
REVISIONS = (("indice", "Indice"), ("date", "Date"), ("auteur", "Auteur"), ("objet", "Modification"))
MAX_REVISIONS = 50


_REGLAGES_DEFAUT = {"kSigma": 3, "tref": 20, "modeT": "uniforme", "decentrage": 0}
_SANS_EFFET = ("image", "imageAngle", "sens2")  # champs d'un maillon qui ne décident pas du calcul
_NEUTRES = {"facteur": 1, "angle": 0, "derive": 0}


def _plein(bloc) -> dict:
    """Bloc sans ses cases vides (absent, None, texte vide ou NaN : même sens)."""
    return {k: v for k, v in bloc.items() if not estVide(v)} if isinstance(bloc, dict) else {}


def _nombres(v):
    """40 et 40.0 donnent la même empreinte (la page web écrit 40, le bureau 40.0)."""
    if isinstance(v, dict):
        return {k: _nombres(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_nombres(x) for x in v]
    return float(v) if isinstance(v, int) and not isinstance(v, bool) and abs(v) < 2**53 else v


def _hacher(base: dict) -> str:
    texte = json.dumps(base, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]


def _retirerEcartsIso(m: dict) -> None:
    """La page web recopie ES et EI à côté de la désignation ISO : ôtés s'ils sont bien ceux de la désignation."""
    try:
        r = lireDesignation(m["iso"], m["cote"])
    except (ErreurChaine, KeyError, TypeError, ValueError):
        return
    for cle in ("es", "ei"):
        v = m.get(cle)
        if isinstance(v, (int, float)) and math.isclose(v, r[cle], abs_tol=1e-9):
            del m[cle]


def empreinte(probleme: dict) -> str:
    """Empreinte (SHA-256, 16 premiers caractères) de ce qui décide du calcul : condition, réglages et maillons.

    Le cartouche n'y est pas : on peut compléter l'auteur ou la remarque d'une étude validée sans changer son empreinte.
    La saisie est d'abord normalisée (cases vides, valeurs par défaut, champs sans effet) : un fichier réenregistré par
    la page web ou le bureau, sans changement de calcul, garde son empreinte.
    """
    condition = {"nom": "Jeu J", **_plein(probleme.get("condition"))}
    reglages = {**_REGLAGES_DEFAUT, **_plein(probleme.get("reglages"))}
    parCote = reglages["modeT"] == "par_cote"
    if parCote:
        reglages.pop("tservice", None)  # chaque maillon a sa température
    else:
        reglages.setdefault("tservice", reglages["tref"])
    maillons = []
    for m in probleme.get("maillons") or []:
        m = {"loi": "normale", **_plein(m)}
        for cle in _SANS_EFFET:
            m.pop(cle, None)
        for cle, neutre in _NEUTRES.items():
            if m.get(cle) == neutre:
                del m[cle]
        if not parCote or m.get("tservice") == reglages["tref"]:
            m.pop("tservice", None)
        if "iso" in m:
            _retirerEcartsIso(m)
        maillons.append(m)
    return _hacher(_nombres({"condition": condition, "reglages": reglages, "maillons": maillons}))


def _empreinteAncienne(probleme: dict) -> str:
    """Empreinte d'avant la normalisation : encore acceptée pour les études déjà validées."""
    base = {k: probleme.get(k) for k in ("condition", "reglages", "maillons")}
    if isinstance(base["maillons"], list):
        base["maillons"] = [
            {k: v for k, v in m.items() if k != "image"} if isinstance(m, dict) else m for m in base["maillons"]
        ]
    return _hacher(base)


def etatValidation(probleme: dict) -> str:
    """État de validation d'une étude : « aucune », « valide » (empreinte enregistrée et identique) ou « modifie ».

    « modifie » : le statut est « Validé » mais le problème n'a plus l'empreinte enregistrée à la validation
    (fichier retouché à la main, ou modifié depuis).
    """
    c = probleme.get("cartouche")
    c = c if isinstance(c, dict) else {}
    if c.get("statut") != "Validé" or estVide(c.get("empreinte")):
        return "aucune"
    return "valide" if c["empreinte"] in (empreinte(probleme), _empreinteAncienne(probleme)) else "modifie"


def _texte(v) -> str:
    return "" if estVide(v) else str(v).strip()


def lignesCartouche(probleme: dict) -> list[tuple[str, str]]:
    """Lignes (libellé, texte) du cartouche qui sont remplies, dans l'ordre de CHAMPS.

    Entrée : probleme (dict ; le bloc « cartouche » est facultatif, tout autre type est ignoré).
    Sortie : liste vide si le cartouche est absent ou vide.
    """
    c = probleme.get("cartouche")
    c = c if isinstance(c, dict) else {}
    lignes = [(libelle, _texte(c.get(cle))) for cle, libelle in CHAMPS if _texte(c.get(cle))]
    if _texte(c.get("empreinte")):
        lignes.append(("Empreinte du problème", _texte(c["empreinte"])))
        if etatValidation(probleme) == "modifie":
            lignes.append(("Contrôle d'intégrité", "ATTENTION : le problème a changé depuis la validation"))
    return lignes


def revisions(probleme: dict) -> list[dict]:
    """Historique des révisions du cartouche : liste de dict indice, date, auteur, objet (textes).

    Les lignes vides sont écartées.

    Entrée : probleme (dict ; « cartouche » → « revisions » est facultatif). Sortie : au plus MAX_REVISIONS lignes.
    """
    c = probleme.get("cartouche")
    brut = c.get("revisions") if isinstance(c, dict) else None
    lignes = [{cle: _texte(r.get(cle)) for cle, _ in REVISIONS} for r in brut if isinstance(r, dict)] if brut else []
    return [r for r in lignes if any(r.values())][:MAX_REVISIONS]
