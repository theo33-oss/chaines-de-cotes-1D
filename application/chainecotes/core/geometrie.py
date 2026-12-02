"""Tolérances géométriques (ISO 1101) prises en compte dans une chaîne de cotes 1D.

Une zone de tolérance de largeur t (deux plans parallèles, ou cylindre de diamètre t pour une position) laisse la
surface ou l'axe se déplacer de ± t/2 au plus dans le sens de la chaîne. Elle devient donc un maillon de cote nulle,
de sens « + » ou « − », d'intervalle de tolérance IT = t (écarts ± t/2). Au maximum de matière (Ⓜ), la tolérance
géométrique peut être augmentée du « bonus » (écart entre la taille réelle et la taille au maximum de matière) : au pire
des cas, on ajoute au plus l'IT de l'élément. Ce modèle 1D ne remplace pas une analyse 2D ou 3D (zones inclinées,
bascule) : un angle de la zone avec l'axe de la chaîne se règle avec les champs facteur et angle.
Effet de levier d'un défaut d'orientation (parallélisme, perpendicularité, inclinaison, battement axial) : voir
facteurOrientation ; le maillon reste ± t/2 et son facteur vaut 2·d/L. Battement radial, coaxialité et position Ø t
restent ± t/2 (excentration, ou projection d'un disque de diamètre t sur l'axe de la chaîne).
Ce module n'importe ni streamlit ni plotly.
"""

import math

from chainecotes.core.errors import ErreurChaine

# identifiant → (nom, symbole ISO 1101, famille)
TYPES = {
    "rectitude": ("Rectitude", "⏤", "forme"),
    "planeite": ("Planéité", "⏥", "forme"),
    "parallelisme": ("Parallélisme", "∥", "orientation"),
    "perpendicularite": ("Perpendicularité", "⟂", "orientation"),
    "inclinaison": ("Inclinaison", "∠", "orientation"),
    "localisation": ("Localisation", "⌖", "position"),
    "coaxialite": ("Coaxialité", "◎", "position"),
    "symetrie": ("Symétrie", "⌯", "position"),
    "battement": ("Battement circulaire", "↗", "battement"),
}
MAXIMUM_MATIERE = "Ⓜ"
_ID = "Chaine:Geometrie:"


def libelle(identifiant: str) -> str:
    """Nom suivi du symbole ISO 1101 d'un type de tolérance (« Planéité ⏥ »).

    Entrée : identifiant (clé de TYPES). Sortie : texte. Erreur : ErreurChaine si le type est inconnu.
    """
    if identifiant not in TYPES:
        raise ErreurChaine(_ID + "type", f"Tolérance géométrique inconnue : {identifiant!r}.")
    nom, symbole, _ = TYPES[identifiant]
    return f"{nom} {symbole}"


def _nombreFini(v) -> bool:
    """Vrai pour un nombre réel fini (int ou float, pas un booléen)."""
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)


def facteurOrientation(levier: float, longueurRef: float) -> float:
    """Facteur de levier d'un défaut d'orientation, à appliquer au maillon géométrique ± t/2.

    Modèle : la surface tolérée, de longueur de référence L, tient dans une zone de largeur t. Elle peut s'incliner
    au plus de β = t/L (petits angles) autour de son MILIEU. À la distance d de ce milieu, mesurée le long de la
    surface (perpendiculairement à la largeur de la zone), le point lu bouge de ± t·d/L : IT équivalent = 2·t·d/L,
    soit facteur = 2·d/L sur la base ± t/2 du maillon. Attention : d se compte depuis le milieu de la surface, pas
    depuis son bord (sinon le résultat est faux, jusqu'à un facteur 2). La position du milieu de la surface est
    donnée par les autres maillons de la chaîne ; ce facteur ne compte que la bascule.
    Entrées : levier (d, ≥ 0), longueurRef (L, > 0), dans la même unité (mm le plus souvent).
    Sortie : facteur 2·d/L (sans unité). Erreur : ErreurChaine si L ≤ 0, d < 0 ou une valeur non finie.
    """
    if not (_nombreFini(longueurRef) and longueurRef > 0):
        raise ErreurChaine(_ID + "longueurRef", "La longueur de référence L doit être un nombre strictement positif.")
    if not (_nombreFini(levier) and levier >= 0):
        raise ErreurChaine(
            _ID + "levier", "Le levier d (distance au milieu de la surface) doit être un nombre positif ou nul."
        )
    # d depuis le MILIEU de la surface : la surface pivote autour de son milieu, pente maximale t/L.
    return 2.0 * levier / longueurRef


def maillonGeometrique(
    identifiant: str,
    tolerance: float,
    sens: str = "+",
    nom: str | None = None,
    bonus: float = 0.0,
    loi: str = "uniforme",
    levier: float | None = None,
    longueurRef: float | None = None,
) -> dict:
    """Maillon de chaîne représentant une tolérance géométrique.

    Entrées : identifiant (clé de TYPES), tolerance (largeur de zone t en mm, > 0), sens (« + » ou « - »), nom (texte ;
    par défaut le type et la zone), bonus (mm ≥ 0 : bonus maximal au maximum de matière Ⓜ, ajouté à t),
    loi (« uniforme »
    par défaut : la zone est remplie à peu près également ; « normale » ou « triangulaire » possibles),
    levier et longueurRef (facultatifs, ensemble ou pas du tout ; famille orientation ou battement axial seulement) :
    distance d du point lu au MILIEU de la surface et longueur de référence L de la surface, même unité.
    Sortie : dict maillon (cote 0, es = +IT/2, ei = −IT/2, IT = t + bonus, clé geometrie = identifiant du type) ;
    avec levier et longueurRef, il porte aussi facteur = 2·d/L (facteurOrientation), levier et longueurRef.
    Le facteur fait foi pour le calcul ; levier et longueurRef ne servent qu'à le retrouver.
    Erreur : ErreurChaine si le type est inconnu, t ≤ 0, bonus < 0 ou non fini, un seul des deux champs de levier
    donné, levier sur une tolérance qui n'est pas d'orientation ou de battement, d < 0, d = 0 (effet nul), L ≤ 0.
    """
    etiquette = libelle(identifiant)
    if not (math.isfinite(tolerance) and tolerance > 0):
        raise ErreurChaine(_ID + "valeur", "La zone de tolérance géométrique doit être un nombre strictement positif.")
    if not (math.isfinite(bonus) and bonus >= 0):
        raise ErreurChaine(_ID + "bonus", "Le bonus au maximum de matière doit être un nombre positif ou nul.")
    facteur = None
    if levier is not None or longueurRef is not None:
        if levier is None or longueurRef is None:
            raise ErreurChaine(
                _ID + "levier", "Effet de levier : donnez à la fois le levier d et la longueur de référence L."
            )
        if TYPES[identifiant][2] not in ("orientation", "battement"):
            raise ErreurChaine(
                _ID + "levier",
                f"L'effet de levier ne s'applique qu'à une tolérance d'orientation ou au battement axial "
                f"(reçu {etiquette}).",
            )
        facteur = facteurOrientation(levier, longueurRef)
        if facteur == 0:
            raise ErreurChaine(
                _ID + "levier", "Levier nul : la bascule n'a pas d'effet en ce point, le maillon est inutile."
            )
    it = tolerance + bonus
    suffixe = f" {MAXIMUM_MATIERE}" if bonus > 0 else ""
    m = {
        "nom": nom or f"{etiquette} {tolerance:g}{suffixe}",
        "sens": sens,
        "cote": 0.0,
        "iso": None,
        "es": it / 2,
        "ei": -it / 2,
        "loi": loi,
        "materiau": None,
        "alpha": None,
        "tservice": None,
        "geometrie": identifiant,
    }
    if facteur is not None:  # clés écrites seulement quand elles servent : un fichier sans levier est inchangé
        m.update(facteur=facteur, levier=float(levier), longueurRef=float(longueurRef))
    return m
