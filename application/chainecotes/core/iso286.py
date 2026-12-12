"""Écarts normalisés ISO 286 (tables de data/iso286.json, reprises de MecaStruct RdM Pro).

Port de mecastruct/core/fits.py (shaftDeviations, holeDeviations : mêmes règles, même table), complété par la
lecture d'une désignation comme « 40 h7 », « H7 » ou « 40JS6 » et par la tolérance IT seule (problème inverse).
"""

import re

from chainecotes.core.donnees import chargerJson
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.nombres import fr

LETTRES_ARBRE = ("a", "b", "c", "cd", "d", "e", "ef", "f", "fg", "g", "h", "js", "j", "k", "m", "n", "p", "r", "s",
                 "t", "u", "v", "x", "y", "z", "za", "zb", "zc")  # fmt: skip
LETTRES_ALESAGE = tuple(x.upper() for x in LETTRES_ARBRE)
QUALITES = tuple(range(1, 19))
_ID = "Chaine:Iso286:saisie"
_DESIGNATION = re.compile(r"^\s*(?:(\d+(?:[.,]\d+)?)\s*)?([A-Za-z]{1,2})\s*(\d{1,2})\s*$")

COTES_USUELLES = [
    1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 14, 15, 16, 18, 20, 22, 25, 28, 30, 32, 35, 38, 40, 42, 45, 48, 50, 55,
    60, 63, 65, 70, 75, 80, 85, 90, 95, 100, 110, 120, 125, 130, 140, 150, 160, 170, 180, 200, 220, 250, 280, 300,
    315, 350, 400, 450, 500, 560, 630, 710, 800, 900, 1000, 1250, 1600, 2000, 2500, 3150,
]  # fmt: skip
USAGE_QUALITE = {
    1: "étalons", 4: "calibres", 5: "précision", 6: "précision", 7: "ajustements courants", 8: "usage courant",
    9: "usage courant", 11: "grossier", 12: "grossier", 14: "brut", 16: "brut",
}  # fmt: skip


def libellesPlages(bornes: list[float]) -> list[str]:
    """Libellés des plages de cotes nominales de la table (« jusqu'à 3 », « 3 à 6 »…).

    Entrée : bornes (mm, borne supérieure de chaque plage). Sortie : liste de textes (mm).
    """
    return [
        f"jusqu'à {fr(b, 'g')}" if i == 0 else f"{fr(bornes[i - 1], 'g')} à {fr(b, 'g')}" for i, b in enumerate(bornes)
    ]


def _table() -> dict:
    return chargerJson("iso286.json")


def _ligne(t: dict, d: float) -> int:
    """Indice de la plage de diamètre contenant d (mm) : première borne supérieure ≥ d."""
    if not 0 < d <= t["bornes"][-1]:
        limite = fr(t["bornes"][-1], "g")
        raise ErreurChaine(_ID, f"Cote nominale hors des tables ISO 286 : {fr(d, 'g')} mm (0 < d ≤ {limite} mm).")
    return next(i for i, b in enumerate(t["bornes"]) if d <= b)


def _it(t: dict, i: int, q: int) -> float:
    if q not in QUALITES:
        raise ErreurChaine(_ID, f"Qualité IT{q} hors des tables (1 à 18).")
    return t["it"][str(q)][i]


def _val(v, quoi: str) -> float:
    if v is None:
        raise ErreurChaine(_ID, f"{quoi} n'existe pas dans l'ISO 286 pour cette cote.")
    return v


def _exclure(d: float, nom: str, exclu: bool) -> None:
    """Positions que l'ISO 286-1 interdit d'employer pour les cotes nominales jusqu'à 1 mm."""
    if exclu and d <= 1:
        raise ErreurChaine(_ID, f"{nom} n'est pas utilisé par l'ISO 286-1 pour les cotes jusqu'à 1 mm.")


def _js(it: float, q: int) -> float:
    """Demi-intervalle arrondi de js/JS (permis par l'ISO 286-1:1988, annulée) : IT/2, un IT impair étant ramené au
    pair inférieur pour les qualités 7 à 11. L'ISO 286-1:2010 donne ± IT/2 sans arrondi (voir lireDesignation)."""
    if 7 <= q <= 11 and it % 2 == 1:
        it -= 1
    return it / 2


def _plage(t: dict, i: int) -> str:
    bas = 0 if i == 0 else t["bornes"][i - 1]
    return f"au-delà de {fr(bas, 'g')} jusqu'à {fr(t['bornes'][i], 'g')} mm"


def toleranceIT(d: float, q: int) -> float:
    """Tolérance normalisée IT d'une qualité pour une cote nominale.

    Entrées : d (mm), q (qualité 1 à 18).
    Sortie : IT (µm). Erreur ErreurChaine si la cote ou la qualité sort des tables.
    """
    t = _table()
    return _it(t, _ligne(t, d), q)


def shaftDeviations(d: float, lettre: str, q: int) -> dict:
    """Écarts d'un arbre ISO 286 (ex. « r », 6) pour la cote nominale d.

    Entrées : d (mm), lettre (a à zc, js), q (qualité 1 à 18).
    Sortie : dict es, ei, IT (µm), plage (texte), fondamental (« es » ou « ei »).
    Erreur : ErreurChaine (cote, lettre ou qualité hors table, écart inexistant).
    """
    t = _table()
    if lettre not in LETTRES_ARBRE:
        raise ErreurChaine(_ID, f"Position d'arbre inconnue : {lettre!r}.")
    i = _ligne(t, d)
    it = _it(t, i, q)
    nom = f"{lettre}{q}"
    _exclure(d, nom, lettre in ("a", "b"))
    if lettre == "js":
        es, ei, fond = it / 2, -it / 2, "es"
    elif LETTRES_ARBRE.index(lettre) <= LETTRES_ARBRE.index("h"):
        es = _val(t["arbre"][lettre][i], nom)
        ei, fond = es - it, "es"
    else:
        if lettre == "j":
            col = {5: "j5-6", 6: "j5-6", 7: "j7", 8: "j8"}.get(q)
            if col is None:
                raise ErreurChaine(_ID, f"{nom} n'existe pas : j est défini pour les qualités 5 à 8.")
        elif lettre == "k":
            col = "k4-7" if 4 <= q <= 7 else "k"
        else:
            col = lettre
        ei = _val(t["arbre"][col][i], nom)
        es, fond = ei + it, "ei"
    return {"es": es, "ei": ei, "IT": it, "plage": _plage(t, i), "fondamental": fond}


def holeDeviations(d: float, lettre: str, q: int) -> dict:
    """Écarts d'un alésage ISO 286 (ex. « H », 7) pour la cote nominale d.

    Entrées : d (mm), lettre (A à ZC, JS), q (qualité 1 à 18).
    Sortie : dict ES, EI, IT, delta (µm, correction Δ ajoutée à ES, 0 sinon), plage, fondamental (« EI » ou « ES »).
    Cas particulier de l'ISO 286-1 : M6 au-delà de 250 jusqu'à 315 mm a ES = -9 µm (et non -11 µm).
    Erreur : ErreurChaine.
    """
    t = _table()
    if lettre not in LETTRES_ALESAGE:
        raise ErreurChaine(_ID, f"Position d'alésage inconnue : {lettre!r}.")
    i = _ligne(t, d)
    it = _it(t, i, q)
    nom = f"{lettre}{q}"
    delta = 0.0
    _exclure(d, nom, lettre in ("A", "B") or (lettre == "N" and q > 8))
    if lettre == "JS":
        ES, EI, fond = it / 2, -it / 2, "EI"
    elif LETTRES_ALESAGE.index(lettre) <= LETTRES_ALESAGE.index("H"):
        EI = _val(t["alesage"][lettre][i], nom)
        ES, fond = EI + it, "EI"
    else:
        if lettre == "J":
            if q not in (6, 7, 8):
                raise ErreurChaine(_ID, f"{nom} n'existe pas : J est défini pour les qualités 6 à 8.")
            col = f"J{q}"
        elif lettre in ("K", "M", "N"):
            col = f"{lettre}<=8" if q <= 8 else lettre
        else:
            col = lettre
        ES = _val(t["alesage"][col][i], nom)
        avec_delta = (lettre in ("K", "M", "N") and 3 <= q <= 8) or (
            LETTRES_ALESAGE.index(lettre) >= LETTRES_ALESAGE.index("P") and 3 <= q <= 7
        )
        if avec_delta:
            delta = _val(t["delta"][str(q)][i], f"Δ pour {nom}")
            ES += delta
        if lettre == "M" and q == 6 and 250 < d <= 315:
            ES = -9.0  # exception notée dans l'ISO 286-1 ; le calcul général donnerait -20 + 9 = -11 µm
        EI, fond = ES - it, "ES"
    return {"ES": ES, "EI": EI, "IT": it, "delta": delta, "plage": _plage(t, i), "fondamental": fond}


def lireDesignation(texte: str, cote: float | None = None, arrondiJs: bool = False) -> dict:
    """Lit une désignation ISO 286 (« 40 h7 », « H7 », « 40JS6 ») et calcule ses écarts.

    Entrées : texte de la désignation ; cote (mm) utilisée si le texte ne contient pas de cote ;
    arrondiJs : False (défaut) = js/JS à ± IT/2 exactement (ISO 286-1:2010) ; True = arrondi permis par
    l'édition de 1988 (IT impair ramené au pair inférieur pour les qualités 7 à 11).
    Sortie : dict designation (normalisée, ex. « 40 h7 »), cote (mm), lettre, qualite, type (« arbre » ou
    « alésage »), es, ei (mm, écart supérieur et inférieur), IT (µm), plage (texte), avertissement (texte,
    vide sauf js/JS d'IT impair en qualités 7 à 11, quand arrondiJs est False).
    Erreur : ErreurChaine si le texte est illisible, sans cote, ou hors des tables.
    """
    m = _DESIGNATION.match(str(texte or ""))
    if not m:
        raise ErreurChaine(
            _ID, f"Désignation ISO 286 illisible : {texte!r} (exemples : « 40 h7 », « H7 », « 25 JS6 »)."
        )
    if m.group(1):
        cote = float(m.group(1).replace(",", "."))
    if cote is None:
        raise ErreurChaine(_ID, f"Cote nominale manquante pour {texte!r}.")
    lettre, q = m.group(2), int(m.group(3))
    if lettre.lower() == "js":
        lettre = "JS" if lettre[0].isupper() else "js"
    if lettre.isupper():
        r = holeDeviations(cote, lettre, q)
        es, ei, typ = r["ES"], r["EI"], "alésage"
    elif lettre.islower():
        r = shaftDeviations(cote, lettre, q)
        es, ei, typ = r["es"], r["ei"], "arbre"
    else:
        raise ErreurChaine(_ID, f"Position {lettre!r} : écrire tout en majuscules (alésage) ou en minuscules (arbre).")
    avertissement = ""
    if lettre in ("js", "JS") and 7 <= q <= 11 and r["IT"] % 2 == 1:
        demi = r["IT"] / 2
        avertissement = (
            f"{lettre}{q} : IT{q} = {fr(r['IT'], 'g')} µm est impair. L'ISO 286-1:2010 donne ± {fr(demi, 'g')} µm, "
            f"valeur gardée par le calcul. L'édition de 1988 permettait d'arrondir à ± {fr(demi - 0.5, 'g')} µm : "
            "certains tableaux l'impriment encore."
        )
        if arrondiJs:
            es, ei = _js(r["IT"], q), -_js(r["IT"], q)
    return {
        "designation": f"{cote:g} {lettre}{q}",
        "cote": cote,
        "lettre": lettre,
        "qualite": q,
        "type": typ,
        "es": es / 1000,
        "ei": ei / 1000,
        "IT": r["IT"],
        "plage": r["plage"],
        "avertissement": avertissement if not arrondiJs else "",
    }


def plusProche(lettre: str, q: int, cote: float) -> tuple[str, int] | None:
    """Désignation valide la plus proche de « lettre + qualité » à une cote (quand elle n'existe pas dans l'ISO 286).

    Entrées : lettre (a à zc, A à ZC, js, JS), q (qualité), cote (mm). On garde la position et on prend la qualité
    valide la plus proche (à égalité, la plus petite) ; si aucune qualité n'existe pour cette position à cette cote,
    la position la plus proche dans la liste, avec la qualité demandée puis la plus proche.
    Sortie : (lettre, qualité), ou None si rien n'existe (cote hors tables). Une désignation déjà valide est rendue telle quelle.
    """
    liste = LETTRES_ALESAGE if lettre.isupper() else LETTRES_ARBRE
    base = liste.index(lettre) if lettre in liste else 0

    def existe(l: str, k: int) -> bool:
        try:
            lireDesignation(f"{l}{k}", cote)
            return True
        except ErreurChaine:
            return False

    positions = sorted(range(len(liste)), key=lambda i: (abs(i - base), i))
    for i in positions:
        for k in sorted(QUALITES, key=lambda k: (abs(k - q), k)):
            if existe(liste[i], k):
                return liste[i], k
    return None
