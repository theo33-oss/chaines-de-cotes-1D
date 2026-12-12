"""Assistant de choix d'ajustement ISO 286 : classe les ajustements recommandés selon la fonction souhaitée.

Les ajustements et leurs usages viennent de data/ajustements.json ; les jeux sont toujours calculés par
chainecotes.core.iso286 (jamais recopiés).
"""

from chainecotes.core.donnees import chargerJson
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.iso286 import lireDesignation, toleranceIT

SYSTEMES = ("alesage", "arbre")
_ID = "Chaine:Ajustement:saisie"
_CLE = {"alesage": "alesageNormal", "arbre": "arbreNormal"}


def fonctionsDisponibles() -> dict:
    """Fonctions d'ajustement proposées. Sortie : dict {code: libellé}."""
    return dict(chargerJson("ajustements.json")["fonctions"])


def _nature(jeuMini: float, jeuMaxi: float) -> str:
    """« avec jeu » si jeu mini ≥ 0, « serré » si jeu maxi ≤ 0 (serrage garanti), sinon « incertain »."""
    if jeuMini >= 0:
        return "avec jeu"
    return "serré" if jeuMaxi <= 0 else "incertain"


def choisirAjustement(cote: float, fonction: str, systeme: str = "alesage", arrondiJs: bool = False) -> list[dict]:
    """Classe les ajustements candidats pour une fonction, une cote nominale et un système.

    Entrées : cote (mm) ; fonction (code de fonctionsDisponibles()) ; systeme « alesage » (alésage normal H) ou
    « arbre » (arbre normal h) ; arrondiJs : arrondi ISO des js/JS impairs (False = comportement MATLAB, voir
    iso286.lireDesignation).
    Sortie : liste triée par adéquation décroissante (à égalité, ordre du fichier de données) de dicts :
    rang (1 = meilleur), designation (ex. « H7/g6 »), famille, jeuMini, jeuMaxi (mm, jeu = alésage - arbre ;
    négatif = serrage), nature (« avec jeu », « incertain », « serré »), ITAlesage, ITArbre (µm), risque, usage,
    description, avertissement (vide sauf js/JS impair ou nature différente de l'usage courant de la table).
    Les ajustements dont une pièce n'existe pas pour cette cote (hors table, qualité non définie) sont écartés.
    Erreur : ErreurChaine si fonction ou système inconnu, ou cote hors des tables ISO 286.
    """
    d = chargerJson("ajustements.json")
    if fonction not in d["fonctions"]:
        raise ErreurChaine(_ID, f"Fonction d'ajustement inconnue : {fonction!r} ({', '.join(d['fonctions'])}).")
    if systeme not in SYSTEMES:
        raise ErreurChaine(_ID, f"Système inconnu : {systeme!r} (« alesage » ou « arbre »).")
    toleranceIT(cote, 7)  # lève ErreurChaine si la cote est hors des tables
    candidats = []
    for a in d["ajustements"]:
        score = a["adequation"].get(fonction, 0)
        if score <= 0:
            continue
        desig = a[_CLE[systeme]]
        try:
            trou, arbre = (lireDesignation(p, cote, arrondiJs) for p in desig.split("/"))
        except ErreurChaine:
            continue
        jeuMini, jeuMaxi = round(trou["ei"] - arbre["es"], 9), round(trou["es"] - arbre["ei"], 9)
        nature = _nature(jeuMini, jeuMaxi)
        avert = " ".join(x for x in (trou["avertissement"], arbre["avertissement"]) if x)
        if nature != a["natureAttendue"]:
            attendu = a["natureAttendue"]
            avert = f"{avert} À cette cote l'ajustement est « {nature} » (usage courant : « {attendu} »).".strip()
        candidats.append((-score, len(candidats), {
            "designation": desig, "famille": a["famille"], "jeuMini": jeuMini, "jeuMaxi": jeuMaxi,
            "nature": nature, "ITAlesage": trou["IT"], "ITArbre": arbre["IT"], "risque": a["risque"],
            "usage": a["usage"], "description": a["description"], "avertissement": avert,
        }))  # fmt: skip
    return [{"rang": i, **c[2]} for i, c in enumerate(sorted(candidats, key=lambda c: c[:2]), 1)]


def pieces(designation: str, cote: float) -> tuple[dict, dict]:
    """Lit les deux pièces d'un ajustement « H7/g6 » à une cote (écarts de l'application MATLAB).

    Entrées : designation (texte « alésage/arbre »), cote (mm, remplacée par la cote écrite dans la désignation,
    qui vaut alors pour les deux pièces). Sortie : (alésage, arbre) = dicts de lireDesignation
    (es, ei en mm ; IT en µm). Erreur : ErreurChaine si une désignation est illisible, hors table, ou si les deux
    pièces portent des cotes différentes.
    """
    a, b = designation.split("/")
    trou = lireDesignation(a, cote)
    arbre = lireDesignation(b, trou["cote"])
    if arbre["cote"] != trou["cote"]:
        trou = lireDesignation(a, arbre["cote"])  # cote écrite côté arbre seulement : l'alésage la prend
        if trou["cote"] != arbre["cote"]:
            raise ErreurChaine(_ID, f"L'alésage et l'arbre doivent avoir la même cote : {designation!r}.")
    return trou, arbre


def detailAjustement(designation: str, cote: float) -> dict:
    """Jeux et diamètres limites d'un ajustement quelconque « alésage/arbre » (ex. « H8/e7 ») à une cote.

    Entrées : designation (texte « alésage/arbre »), cote (mm). Sortie : dict designation, cote (mm), alesage et
    arbre (dicts de lireDesignation), jeuMini, jeuMaxi, jeuMoyen (mm, alésage - arbre ; négatif = serrage),
    nature (« avec jeu », « incertain », « serré »), Dmini, Dmaxi (alésage), dmini, dmaxi (arbre) en mm,
    avertissement (vide sauf js/JS de qualité impaire). Erreur : ErreurChaine si la désignation est illisible,
    hors table, ou si l'alésage et l'arbre ne sont pas dans cet ordre.
    """
    if designation.count("/") != 1:
        raise ErreurChaine(_ID, f"Ajustement illisible : {designation!r} (exemple : « H7/g6 »).")
    trou, arbre = pieces(designation, cote)
    if (trou["type"], arbre["type"]) != ("alésage", "arbre"):
        raise ErreurChaine(_ID, f"Écrire l'alésage (majuscules) puis l'arbre (minuscules) : {designation!r}.")
    jeuMini, jeuMaxi = round(trou["ei"] - arbre["es"], 9), round(trou["es"] - arbre["ei"], 9)
    d = trou["cote"]
    return {
        "designation": designation, "cote": d, "alesage": trou, "arbre": arbre,
        "jeuMini": jeuMini, "jeuMaxi": jeuMaxi, "jeuMoyen": round((jeuMini + jeuMaxi) / 2, 9),
        "nature": _nature(jeuMini, jeuMaxi),
        "Dmini": round(d + trou["ei"], 9), "Dmaxi": round(d + trou["es"], 9),
        "dmini": round(d + arbre["ei"], 9), "dmaxi": round(d + arbre["es"], 9),
        "avertissement": " ".join(x for x in (trou["avertissement"], arbre["avertissement"]) if x),
    }  # fmt: skip


def _nomLibre(nom: str, pris: set[str]) -> str:
    """Nom de maillon qui n'existe pas encore : « Arbre », puis « Arbre (2) », « Arbre (3) »…"""
    candidat, i = nom, 2
    while candidat in pris:
        candidat, i = f"{nom} ({i})", i + 1
    return candidat


def maillonsAjustement(designation: str, cote: float, nomsPris=(), tref: float = 20.0) -> list[dict]:
    """Les deux maillons d'un ajustement : l'alésage (sens +) puis l'arbre (sens −), prêts à ajouter à une chaîne.

    Entrées : designation (« H7/g6 »), cote (mm), nomsPris (noms déjà utilisés : les nouveaux sont numérotés),
    tref (°C, température de service des maillons). Sortie : liste de deux dicts de maillon.
    Erreur : ErreurChaine si la désignation est illisible.
    """
    trou, arbre = pieces(designation, cote)
    pris, sortie = set(nomsPris), []
    for piece, nom, sens in ((trou, "Alésage", "+"), (arbre, "Arbre", "-")):
        nom = _nomLibre(nom, pris)
        pris.add(nom)
        sortie.append(
            {
                "nom": nom, "sens": sens, "cote": piece["cote"], "iso": piece["designation"].split()[-1],
                "es": None, "ei": None, "loi": "normale", "materiau": None, "alpha": None,
                "tservice": float(tref), "derive": 0.0,
            }
        )  # fmt: skip
    return sortie
