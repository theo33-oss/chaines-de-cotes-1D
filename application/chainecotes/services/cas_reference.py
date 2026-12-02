"""Cas de référence de la page « Formules et cas de référence » (data/cas_reference.json).

Chaque cas donne un problème (même format qu'un fichier d'étude), des valeurs attendues calculées à la main (jamais par
le solveur), une tolérance, une source et le calcul écrit en français. verifierCas() recalcule chaque problème avec le
solveur et compare à ces valeurs.
"""

import copy
import math

from chainecotes.core.chaine import solveurChaine, verdicts
from chainecotes.core.donnees import chargerJson
from chainecotes.core.montecarlo import N_DEFAUT, GRAINE_DEFAUT, simulerMonteCarlo

FICHIER = "cas_reference.json"
_TOLERANCE_DEFAUT = {"rel": 1e-9, "abs": 1e-12}


def listeCas() -> list[dict]:
    """Cas de référence, dans l'ordre du fichier.

    Sortie : liste de dict id, titre, famille, probleme, attendu, tolerance, source, calcul (et monteCarlo si le cas
    simule). Copie : on peut la modifier sans toucher aux données.
    """
    return copy.deepcopy(chargerJson(FICHIER)["cas"])


def _obtenu(cas: dict) -> dict:
    """Valeurs calculées par le solveur pour les clés de cas['attendu'] (listes comprises)."""
    attendu = cas["attendu"]
    res = solveurChaine(cas["probleme"])
    v = verdicts(res)
    sortie = {}
    mc = None
    for cle in attendu:
        if cle.startswith("mc_"):
            if mc is None:
                reglage = cas.get("monteCarlo") or {}
                mc = simulerMonteCarlo(res, reglage.get("n", N_DEFAUT), reglage.get("graine", GRAINE_DEFAUT))
            sortie[cle] = {"mc_moyenne": mc["moyenne"], "mc_ecartType": mc["ecartType"], "mc_ppm": mc["ppm"]}[cle]
        elif cle in ("cp", "cpk", "ppm"):
            sortie[cle] = v[cle]
        else:
            valeur = res[cle]
            sortie[cle] = [float(x) for x in valeur] if hasattr(valeur, "__len__") else float(valeur)
    return sortie


def _tolerance(cas: dict, cle: str) -> tuple[float, float]:
    """Tolérance (relative, absolue) d'une clé : celle de parCle si elle y est, sinon celle du cas."""
    t = cas.get("tolerance") or {}
    t = t.get("parCle", {}).get(cle, t)
    return float(t.get("rel", _TOLERANCE_DEFAUT["rel"])), float(t.get("abs", _TOLERANCE_DEFAUT["abs"]))


def _ecart(obtenu, attendu) -> float:
    """Plus grand écart absolu entre deux nombres ou deux listes de nombres (nan si une valeur n'est pas un nombre)."""
    if isinstance(attendu, list):
        if not isinstance(obtenu, list) or len(obtenu) != len(attendu):
            return math.nan
        return max(abs(o - a) for o, a in zip(obtenu, attendu))
    return abs(obtenu - attendu)


def _concorde(cas: dict, cle: str, obtenu, attendu) -> bool:
    rel, absolu = _tolerance(cas, cle)
    paires = zip(obtenu, attendu) if isinstance(attendu, list) else [(obtenu, attendu)]
    return all(abs(o - a) <= absolu + rel * abs(a) for o, a in paires)  # nan : faux


def verifierCas() -> list[dict]:
    """Recalcule chaque cas avec le solveur et le compare à ses valeurs attendues, dans la tolérance du cas.

    Sortie : liste de dict id, titre, ok (bool : toutes les clés concordent), ecart (plus grand écart absolu, mêmes
    unités que la clé), attendu et obtenu (dict clé → valeur), cles (liste de dict cle, ok, ecart, attendu, obtenu).
    Une erreur du solveur ne passe pas sous silence : le cas est « ok » faux, avec le message dans « erreur ».
    """
    sortie = []
    for cas in listeCas():
        base = {"id": cas["id"], "titre": cas["titre"], "attendu": cas["attendu"]}
        try:
            obtenu = _obtenu(cas)
        except Exception as e:  # noqa: BLE001 : un cas en échec ne doit pas cacher les autres
            sortie.append({**base, "ok": False, "ecart": math.nan, "obtenu": {}, "cles": [], "erreur": str(e)})
            continue
        cles = [
            {
                "cle": cle,
                "ok": _concorde(cas, cle, obtenu[cle], att),
                "ecart": _ecart(obtenu[cle], att),
                "attendu": att,
                "obtenu": obtenu[cle],
            }
            for cle, att in cas["attendu"].items()
        ]
        ecarts = [c["ecart"] for c in cles]
        sortie.append(
            {**base, "ok": all(c["ok"] for c in cles), "ecart": max(ecarts) if ecarts else 0.0, "obtenu": obtenu, "cles": cles}
        )
    return sortie
