"""Tolérances géométriques (ISO 1101) prises en compte dans une chaîne de cotes 1D.

Règle unique : un défaut devient un maillon de cote nulle, de sens « + » ou « − », d'intervalle de tolérance IT = t
(écarts ± t/2), de facteur 1 et de loi uniforme, placé sous la pièce qu'il accompagne, dans le même sens. Ce modèle 1D
ne remplace pas une analyse 2D ou 3D ; un angle de la zone avec l'axe de la chaîne se règle avec les champs facteur et angle.
Zones flottantes (forme, orientation) : la largeur t est juste, mais la zone n'est pas située ; son centre peut être décalé de
t/2 côté matière. Le maillon s'ajoute donc à l'IT de la pièce au pire des cas (IT effectif = IT de la pièce + t) et, en
statistique, √(σ² + t²/12). La forme ne s'ajoute pas si la cote porte l'exigence de l'enveloppe Ⓔ, qui la borne déjà.
Zones placées (position, profil avec référence) : la zone situe la surface par rapport aux références ; la cote théorique
est encadrée (sans ±) et la ligne REMPLACE l'IT de la cote : ne pas additionner les deux.
Circularité, cylindricité, coaxialité et battement radial donnent t sur le RAYON : la surface ou l'axe bouge de ± t/2 sur le
rayon ; dans une chaîne écrite en diamètres, le facteur est 2 (colonne Facteur).
Effet de levier d'un défaut d'orientation (parallélisme, perpendicularité, inclinaison, battement axial) : voir
facteurOrientation ; le maillon reste ± t/2 et son facteur vaut max(1, 2·d/L). Le formulaire du site n'envoie plus L ni d, mais
le calcul et le format de fichier les gardent (un ancien fichier garde son facteur).
Ce module n'importe ni streamlit ni plotly.
"""

import math

from chainecotes.core.errors import ErreurChaine

# identifiant → (nom, symbole ISO 1101, famille)
TYPES = {
    "rectitude": ("Rectitude", "⏤", "forme"),
    "planeite": ("Planéité", "⏥", "forme"),
    "circularite": ("Circularité", "○", "forme"),
    "cylindricite": ("Cylindricité", "⌭", "forme"),
    "profil_ligne": ("Profil d'une ligne", "⌒", "forme"),
    "profil_surface": ("Profil d'une surface", "⌓", "forme"),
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

    d est la distance du point de la chaîne au milieu de la surface tolérée, mesurée le long de la surface, et L sa
    longueur ; pour un battement axial, d = rayon du point d'appui et L = diamètre où le battement est mesuré.
    Le maillon vaut ± t/2 × 2d/L et ne dépasse ± t/2 que si le point est hors de la surface (d > L/2) ; sur la
    surface, la zone ± t/2 couvre déjà la bascule et la forme. Une tolérance d'orientation ne place pas la surface :
    gardez la cote qui la situe ; si celle-ci borne déjà toute la surface (enveloppe Ⓔ, localisation, profil), ce
    maillon compte t/2 de trop, du côté de la sécurité. Le levier est réservé au battement axial ; le battement
    radial reste ± t/2.
    Entrées : levier (d, ≥ 0), longueurRef (L, > 0), dans la même unité (mm le plus souvent).
    Sortie : facteur max(1, 2·d/L) (sans unité). Erreur : ErreurChaine si L ≤ 0, d < 0 ou une valeur non finie.
    """
    if not (_nombreFini(longueurRef) and longueurRef > 0):
        raise ErreurChaine(_ID + "longueurRef", "La longueur de référence L doit être un nombre strictement positif.")
    if not (_nombreFini(levier) and levier >= 0):
        raise ErreurChaine(
            _ID + "levier", "Le levier d (distance au milieu de la surface) doit être un nombre positif ou nul."
        )
    # d depuis le MILIEU de la surface ; plancher 1 : sur la surface, la zone ± t/2 est atteinte en tout point.
    return max(1.0, 2.0 * levier / longueurRef)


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
    distance d du point au MILIEU de la surface et longueur de référence L de la surface, même unité.
    Sortie : dict maillon (cote 0, es = +IT/2, ei = −IT/2, IT = t + bonus, clé geometrie = identifiant du type) ;
    avec levier et longueurRef, il porte aussi facteur = max(1, 2·d/L) (facteurOrientation), levier et longueurRef.
    Le facteur fait foi pour le calcul ; levier et longueurRef ne servent qu'à le retrouver.
    Erreur : ErreurChaine si le type est inconnu, t ≤ 0, bonus < 0 ou non fini, un seul des deux champs de levier
    donné, levier sur une tolérance qui n'est pas d'orientation ou de battement, d < 0, L ≤ 0.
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
