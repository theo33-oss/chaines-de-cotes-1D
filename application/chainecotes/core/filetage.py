"""Filetages : métrique ISO à pas gros (M) et à pas fin (MF), gaz cylindrique G (ISO 228-1) (data/filetages.json).

Métrique : classes 6H (écrou) et 6g (vis), formules du profil ISO (ISO 68-1, ISO 724) et tolérances ISO 965-1.
Gaz : classe unique pour l'écrou, classes A et B pour la vis. Une valeur non normalisée ou non recoupée vaut None
et une remarque le dit. Longueurs en mm, angles en degrés.
"""

import math

from chainecotes.core.donnees import chargerJson
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.nombres import fr

STANDARDS = ("M", "MF", "G")
ELEMENTS = ("ecrou", "vis")
NOMS = {"M": "Métrique ISO, pas gros", "MF": "Métrique ISO, pas fin", "G": "Gaz cylindrique (ISO 228)"}
_CLASSES_METRIQUES = {"ecrou": ["6H"], "vis": ["6g"]}
_CLASSES_GAZ = {"ecrou": [], "vis": ["A", "B"]}
_ID = "Chaine:Filetage:saisie"


def _table() -> dict:
    return chargerJson("filetages.json")


def _verifierStandard(standard: str) -> None:
    if standard not in STANDARDS:
        raise ErreurChaine(_ID, f"Standard de filetage inconnu : {standard!r} (M, MF ou G attendu).")


def _nombre(v, quoi: str) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        raise ErreurChaine(_ID, f"{quoi} : nombre attendu, reçu {v!r}.") from None


def _lignes(standard: str, diametre) -> list[list]:
    """Lignes de la table d'un standard pour un diamètre (désignation en pouces pour G, mm sinon)."""
    _verifierStandard(standard)
    if standard == "G":
        taille = str(diametre).strip().removeprefix("G").strip()
        lignes = [x for x in _table()["gaz"]["tailles"] if x[0] == taille]
        ecrit = f"G {taille}"
    else:
        d = _nombre(diametre, "Diamètre nominal")
        lignes = [x for x in _table()["metrique"][standard] if math.isclose(x[0], d)]
        ecrit = f"{standard} de diamètre {fr(d, 'g')} mm"
    if not lignes:
        raise ErreurChaine(_ID, f"Filetage {ecrit} absent des tables.")
    return lignes


def _ligne(standard: str, diametre, pas) -> list:
    lignes = _lignes(standard, diametre)
    choix = ", ".join(fr(p, "g") for p in pasDisponibles(standard, diametre))
    if pas is None:
        if len(lignes) > 1:
            raise ErreurChaine(_ID, f"Précisez le pas (mm) : {choix}.")
        return lignes[0]
    p = _nombre(pas, "Pas")
    i = 2 if standard == "G" else 1
    for x in lignes:
        if math.isclose(x[i], p):
            return x
    raise ErreurChaine(_ID, f"Pas {fr(p, 'g')} mm absent des tables pour ce filetage (disponible : {choix}).")


def standards() -> list[dict]:
    """Standards disponibles, pour une liste déroulante.

    Sortie : liste de {"code" : « M », « MF » ou « G », "nom" : libellé}.
    """
    return [{"code": c, "nom": NOMS[c]} for c in STANDARDS]


def diametres(standard: str) -> list:
    """Diamètres nominaux d'un standard, dans l'ordre croissant.

    Entrée : standard (« M », « MF » ou « G »). Sortie : liste de nombres (mm) pour M et MF, de désignations en
    pouces (« 1/2 », « 1 1/4 »…) pour G. Erreur : ErreurChaine si le standard est inconnu.
    """
    _verifierStandard(standard)
    lignes = _table()["gaz"]["tailles"] if standard == "G" else _table()["metrique"][standard]
    return list(dict.fromkeys(x[0] for x in lignes))


def pasDisponibles(standard: str, diametre) -> list[float]:
    """Pas (mm) disponibles pour un diamètre.

    Entrées : standard, diametre (tel que rendu par diametres). Sortie : liste de pas croissants.
    Erreur : ErreurChaine si le standard ou le diamètre est absent des tables.
    """
    i = 2 if standard == "G" else 1
    return [x[i] for x in _lignes(standard, diametre)]


def classes(standard: str, element: str) -> list[str]:
    """Classes de tolérance proposées, la première étant celle par défaut.

    Entrées : standard, element (« ecrou » ou « vis »). Sortie : liste ; vide pour l'écrou G (classe unique, sans
    lettre). Erreur : ErreurChaine si le standard ou l'élément est inconnu.
    """
    _verifierStandard(standard)
    if element not in ELEMENTS:
        raise ErreurChaine(_ID, f"Élément inconnu : {element!r} (« ecrou » ou « vis » attendu).")
    return list((_CLASSES_GAZ if standard == "G" else _CLASSES_METRIQUES)[element])


def _limites(mini: float | None, maxi: float | None) -> dict:
    return {"min": None if mini is None else round(mini, 3), "max": None if maxi is None else round(maxi, 3)}


def _angle(pas: float, d2: float) -> float:
    return round(math.degrees(math.atan(pas / (math.pi * d2))), 3)


def _metrique(ligne: list, element: str) -> dict:
    t = _table()["metrique"]
    k = t["coefficients"]
    d, p, percage = ligne
    cle = format(p, "g")
    plage = format(next(b for b in t["plages"] if d <= b), "g")
    # Diamètres de base arrondis au micromètre avant d'ajouter les écarts, comme dans les tables publiées.
    d2 = round(d - k["D2"] * p, 3)
    d1 = round(d - k["D1"] * p, 3)
    remarques = []
    if element == "ecrou":
        base = {"exterieur": float(d), "flancs": d2, "interieur": d1}
        exterieur = _limites(d, None)
        flancs = _limites(d2, d2 + t["TD2_6"][plage][cle] / 1000)
        interieur = _limites(d1, d1 + t["TD1_6"][cle] / 1000)
        profondeur, rayon, rayonMin = k["H1"] * p, None, None
        remarques.append("Diamètre extérieur maximal de l'écrou : non normalisé.")
        remarques.append("Rayon à fond de filet de l'écrou : aucune valeur recoupée.")
        if percage is None:
            remarques.append("Diamètre de perçage : aucune valeur recoupée pour ce filetage.")
    else:
        es = t["es_g"][cle] / 1000
        base = {"exterieur": float(d), "flancs": d2, "interieur": round(d - k["d3"] * p, 3)}
        exterieur = _limites(d + es - t["Td_6"][cle] / 1000, d + es)
        d2Min = round(d2 + es - t["Td2_6"][plage][cle] / 1000, 3)
        flancs = _limites(d2Min, d2 + es)
        interieur = _limites(d2Min - k["d3min"] * p, d1 + es)
        profondeur, rayon, rayonMin = k["h3"] * p, k["R"] * p, k["Rmin"] * p
        percage = None
        remarques.append(
            "Diamètre intérieur maximal de la vis : limite au maximum de matière du profil de base (fond plat) ; "
            "un fond arrondi reste en dessous."
        )
        remarques.append("Rayon minimal à fond de filet : exigé pour les classes de qualité 8.8 et plus.")
    return {
        "diametre": float(d), "pas": float(p), "filetsParPouce": None, "base": base, "exterieur": exterieur,
        "flancs": flancs, "interieur": interieur, "profondeurFilet": round(profondeur, 3),
        "rayonFond": None if rayon is None else round(rayon, 3),
        "rayonFondMin": None if rayonMin is None else round(rayonMin, 3),
        "angleHelice": _angle(p, d2), "percage": percage, "remarques": remarques,
    }  # fmt: skip


def _gaz(ligne: list, element: str, classe: str | None) -> dict:
    t = _table()["gaz"]
    k = t["coefficients"]
    _, filets, p, d, d2, d1, groupe, percage = ligne
    tol = t["tolerances"][groupe]
    remarques = []
    if element == "ecrou":
        exterieur = _limites(d, None)
        flancs = _limites(d2, d2 + tol["TD2"])
        interieur = _limites(d1, d1 + tol["TD1"])
        remarques.append("Diamètre extérieur maximal de l'écrou : non normalisé.")
        if percage is None:
            remarques.append("Diamètre de perçage : les tables publiées ne concordent pas ou manquent.")
    else:
        td2 = tol["Td2A"] * (2 if classe == "B" else 1)
        exterieur = _limites(d - tol["Td"], d)
        flancs = _limites(d2 - td2, d2)
        interieur = _limites(None, d1)
        percage = None
        remarques.append("Diamètre intérieur minimal de la vis : non normalisé.")
    rayon = round(k["r"] * p, 3)
    return {
        "diametre": d, "pas": p, "filetsParPouce": filets,
        "base": {"exterieur": d, "flancs": d2, "interieur": d1}, "exterieur": exterieur, "flancs": flancs,
        "interieur": interieur, "profondeurFilet": round(k["h"] * p, 3), "rayonFond": rayon, "rayonFondMin": None,
        "angleHelice": _angle(p, d2), "percage": percage, "remarques": remarques,
    }  # fmt: skip


def calculFiletage(standard: str, diametre, pas: float | None = None, element: str = "ecrou",
                   classe: str | None = None) -> dict:  # fmt: skip
    """Dimensions d'un filetage, côté écrou (taraudage) ou côté vis.

    Entrées : standard (« M », « MF » ou « G ») ; diametre (mm pour M et MF, désignation en pouces pour G, ex.
    « 1/2 ») ; pas (mm, facultatif s'il n'y en a qu'un) ; element (« ecrou » ou « vis ») ; classe (facultative :
    6H ou 6g en métrique, A ou B pour la vis G, aucune pour l'écrou G).

    Sortie (dict) : "standard", "element", "classe" (None pour l'écrou G), "designation" ; "diametre" (extérieur
    nominal, mm), "pas" (mm), "filetsParPouce" (G seulement) ; "base" {"exterieur", "flancs", "interieur"}
    (diamètres sans tolérance ; l'intérieur d'une vis métrique est le d3 du profil nominal) ; "exterieur",
    "flancs", "interieur" : {"min", "max"} (mm) ; "profondeurFilet", "rayonFond" (nominal), "rayonFondMin" (mm) ;
    "angleHelice" (degrés, sur le diamètre sur flancs de base) ; "percage" (foret avant taraudage, écrou
    seulement) ; "remarques" (liste de textes). Une valeur absente vaut None.

    Erreur : ErreurChaine si le standard, le diamètre, le pas, l'élément ou la classe n'est pas disponible.
    """
    possibles = classes(standard, element)
    ligne = _ligne(standard, diametre, pas)
    if classe is None:
        classe = possibles[0] if possibles else None
    elif classe not in possibles:
        attendu = " ou ".join(possibles) if possibles else "aucune"
        raise ErreurChaine(_ID, f"Classe {classe!r} indisponible pour ce filetage (attendu : {attendu}).")
    if standard == "G":
        res = _gaz(ligne, element, classe)
        designation = f"G {ligne[0]}" + (f" {classe}" if classe else "")
    else:
        res = _metrique(ligne, element)
        taille = f"M{fr(ligne[0], 'g')}" + (f"×{fr(ligne[1], 'g')}" if standard == "MF" else "")
        designation = f"{taille} - {classe}"
    return {"standard": standard, "element": element, "classe": classe, "designation": designation, **res}
