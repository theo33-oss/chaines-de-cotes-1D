"""Angle de rotulage d'une liaison arbre / alésage selon la longueur de guidage, et conversions d'angles.

Référence : un cours de théorie des mécanismes.
- Les jeux d'une liaison donnent de petits déplacements, dont les rotations ρ autour des axes perpendiculaires à
  l'axe de la liaison : c'est le rotulage calculé ici.
- Critère L/D : L/D < 0,5 centrage court (linéaire annulaire) ; L/D > 1,5 centrage long (pivot glissant).
- Le cours ne donne pas de formule pour l'angle : elle est établie ici par la géométrie de la coupe.

Convention : l'angle θ est mesuré DEPUIS L'AXE de l'alésage ; l'arbre prend toute position entre -θ et +θ, soit un
débattement TOTAL de 2θ. Avec J = D - d (jeu diamétral) et L la longueur de guidage :
- petit angle (valeur retenue) : θ = J / L ;
- exact, alésage de longueur L traversé par l'arbre (contact aux bords de l'alésage) : L·sin θ + d = D·cos θ ;
- exact, arbre de longueur L dans un alésage plus long (contact aux bords de l'arbre) : L·sin θ + d·cos θ = D.
Les deux formules exactes valent J / L au premier ordre ; l'écart relatif est de l'ordre de J·D / (2·L²).
"""

import math

from chainecotes.core.ajustement import detailAjustement
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.nombres import fr

UNITES = ("deg", "dms", "arcmin", "mrad", "rad")
LIMITE_COURT = 0.5  # L/D en dessous : centrage court
LIMITE_LONG = 1.5  # L/D au-dessus : centrage long
SOURCE_CRITERE = "un cours de théorie des mécanismes"
_ID = "Chaine:Rotulage:saisie"


def _nombre(valeur, nom: str) -> float:
    """Nombre fini, sinon ErreurChaine."""
    try:
        x = float(valeur)
    except (TypeError, ValueError):
        x = math.nan
    if not math.isfinite(x):
        raise ErreurChaine(_ID, f"{nom} : nombre attendu, reçu {valeur!r}.")
    return x


def _positif(valeur, nom: str) -> float:
    """Nombre fini strictement positif, sinon ErreurChaine."""
    x = _nombre(valeur, nom)
    if x <= 0:
        raise ErreurChaine(_ID, f"{nom} doit être strictement positif (reçu {fr(x, 'g')}).")
    return x


def dmsVersDegres(degres: float, minutes: float = 0.0, secondes: float = 0.0) -> float:
    """Degrés-minutes-secondes vers degrés décimaux.

    Entrées : degres, minutes, secondes ; l'angle est négatif si l'une des trois valeurs est négative (ex.
    -0° 30' s'écrit (0, -30)). Sortie : degrés. Erreur : ErreurChaine si une valeur n'est pas un nombre fini.
    """
    parts = [_nombre(v, n) for v, n in ((degres, "Degrés"), (minutes, "Minutes"), (secondes, "Secondes"))]
    total = abs(parts[0]) + abs(parts[1]) / 60 + abs(parts[2]) / 3600
    return -total if min(parts) < 0 else total


def degresVersDMS(degres: float, decimales: int = 4) -> dict:
    """Degrés décimaux vers degrés-minutes-secondes, retenue comprise (jamais 60 secondes ni 60 minutes).

    Entrées : degres, decimales (arrondi des secondes). Sortie : dict negatif (bool), degres (entier), minutes
    (entier), secondes (nombre) ; les trois valeurs sont positives. Erreur : ErreurChaine si degres n'est pas fini.
    """
    x = _nombre(degres, "Angle")
    total = round(abs(x) * 3600, decimales)
    minutes, secondes = divmod(total, 60)
    d, m = divmod(int(minutes), 60)
    return {"negatif": x < 0 and total > 0, "degres": d, "minutes": m, "secondes": round(secondes, decimales)}


def formaterDMS(degres: float, decimales: int = 1) -> str:
    """Angle écrit « 1° 03′ 07,5″ ». Entrées : degres, decimales (des secondes). Sortie : texte."""
    a = degresVersDMS(degres, decimales)
    largeur = decimales + 3 if decimales > 0 else 2
    secondes = f"{a['secondes']:0{largeur}.{decimales}f}".replace(".", ",")
    return f"{'-' if a['negatif'] else ''}{a['degres']}° {a['minutes']:02d}′ {secondes}″"


def convertirAngle(valeur, unite: str = "deg") -> dict:
    """Convertisseur d'angles : une valeur dans une unité, le même angle dans toutes les unités.

    Entrées : valeur (nombre ; pour « dms », suite (degrés, minutes, secondes) d'une à trois valeurs) ; unite
    parmi UNITES (« deg », « dms », « arcmin » = minutes d'angle, « mrad », « rad »).
    Sortie : dict deg, arcmin, mrad, rad, dms (dict de degresVersDMS), texteDMS.
    Erreur : ErreurChaine si l'unité est inconnue ou la valeur illisible.
    """
    if unite not in UNITES:
        raise ErreurChaine(_ID, f"Unité d'angle inconnue : {unite!r} ({', '.join(UNITES)}).")
    if unite == "dms":
        if not isinstance(valeur, (list, tuple)) or not 1 <= len(valeur) <= 3:
            raise ErreurChaine(_ID, "Angle en degrés-minutes-secondes : donner (degrés, minutes, secondes).")
        deg = dmsVersDegres(*valeur)
    else:
        x = _nombre(valeur, "Angle")
        deg = {"deg": x, "arcmin": x / 60, "mrad": math.degrees(x / 1000), "rad": math.degrees(x)}[unite]
    rad = math.radians(deg)
    return {
        "deg": deg, "arcmin": deg * 60, "mrad": rad * 1000, "rad": rad,
        "dms": degresVersDMS(deg), "texteDMS": formaterDMS(deg),
    }  # fmt: skip


def angleExact(jeu: float, longueur: float, diametre: float, longueurDe: str = "alesage") -> float | None:
    """Angle de rotulage exact depuis l'axe (demi-débattement), en radians.

    Entrées : jeu (J = D - d, mm), longueur (L, mm), diametre (D, alésage, mm), longueurDe : pièce qui a la longueur
    L, « alesage » (arbre traversant : L·sin θ + d = D·cos θ) ou « arbre » (arbre court dans un alésage long :
    L·sin θ + d·cos θ = D).
    Sortie : θ en radians ; 0 si jeu ≤ 0 ; None si l'arbre court n'est pas arrêté par l'alésage (L² + d² < D²).
    Erreur : ErreurChaine si L ≤ 0, D ≤ 0, J ≥ D ou longueurDe inconnu.
    """
    J, L, D = _nombre(jeu, "Jeu"), _positif(longueur, "La longueur L"), _positif(diametre, "Le diamètre D")
    if longueurDe not in ("alesage", "arbre"):
        raise ErreurChaine(_ID, f"longueurDe : « alesage » ou « arbre » (reçu {longueurDe!r}).")
    if J >= D:
        raise ErreurChaine(_ID, "Le jeu doit rester plus petit que le diamètre de l'alésage.")
    if J <= 0:
        return 0.0
    # avec t = tan(θ/2), chaque condition est du second degré ; cette écriture évite de soustraire deux valeurs proches
    produit = J * (2 * D - J)  # D² - d²
    sousRacine = L * L + produit if longueurDe == "alesage" else L * L - produit
    if sousRacine < 0:
        return None
    return 2 * math.atan(J / (L + math.sqrt(sousRacine)))


def _texteAngle(rad: float) -> str:
    """« ±0,5 mrad (±0° 01′ 43,1″) »."""
    return f"±{fr(rad * 1000, '.3g')} mrad (±{formaterDMS(math.degrees(rad))})"


def angleRotulage(jeu: float, longueur: float, diametre: float | None = None) -> dict:
    """Angle de rotulage permis par un jeu diamétral sur une longueur de guidage.

    Entrées : jeu (J, mm, diamétral), longueur (L, mm), diametre (D de l'alésage, mm, facultatif : sert aux valeurs
    exactes).
    Sortie : dict jeu, longueur (mm), rotulage (False si jeu ≤ 0), angle (rad, θ = J/L depuis l'axe, 0 sans jeu),
    debattement (rad, total 2θ), unites (convertirAngle de θ), angleExact (rad, alésage de longueur L, None sans
    diamètre), angleExactArbreCourt (rad, arbre de longueur L ; None sans diamètre ou si rien ne l'arrête), message.
    Erreur : ErreurChaine si L ≤ 0, ou, avec un diamètre, D ≤ 0 ou J ≥ D.
    """
    J, L = _nombre(jeu, "Jeu"), _positif(longueur, "La longueur L")
    angle = max(J, 0.0) / L
    exact = court = None
    if diametre is not None:
        exact, court = angleExact(J, L, diametre), angleExact(J, L, diametre, "arbre")
    if J > 0:
        message = f"Rotulage de {_texteAngle(angle)} depuis l'axe, soit {fr(2000 * angle, '.3g')} mrad au total."
    elif J == 0:
        message = "Jeu nul : pas de rotulage."
    else:
        message = "Serrage (jeu négatif) : pas de rotulage."
    return {
        "jeu": J, "longueur": L, "rotulage": J > 0, "angle": angle, "debattement": 2 * angle,
        "unites": convertirAngle(angle, "rad"), "angleExact": exact, "angleExactArbreCourt": court, "message": message,
    }  # fmt: skip


def critereLiaison(longueur: float, diametre: float) -> dict:
    """Liaison équivalente à un contact cylindrique d'après le rapport L/D (critère du cours).

    Entrées : longueur (L, mm), diametre (D, mm). Sortie : dict rapport (L/D), type (« lineaire_annulaire »,
    « intermediaire », « pivot_glissant »), liaison (libellé), explication, source.
    Erreur : ErreurChaine si L ≤ 0 ou D ≤ 0.
    """
    rapport = round(_positif(longueur, "La longueur L") / _positif(diametre, "Le diamètre D"), 9)
    if rapport < LIMITE_COURT:
        genre, liaison = "lineaire_annulaire", "linéaire annulaire"
        explication = "Centrage court (L/D < 0,5) : le contact cylindrique laisse l'arbre rotuler."
    elif rapport > LIMITE_LONG:
        genre, liaison = "pivot_glissant", "pivot glissant"
        explication = "Centrage long (L/D > 1,5) : le rotulage n'est plus que le défaut d'orientation dû au jeu."
    else:
        genre, liaison = "intermediaire", "zone intermédiaire"
        explication = (
            "Entre 0,5 et 1,5, la règle générale du cours ne tranche pas. Son exemple d'un emmanchement H6/g6, "
            "avec L/D compris entre 1 et 2,2, est toutefois modélisé par une pivot glissant."
        )
    return {"rapport": rapport, "type": genre, "liaison": liaison, "explication": explication,
            "source": SOURCE_CRITERE}  # fmt: skip


def rotulageJeux(jeuMini: float, jeuMaxi: float, longueur: float, diametre: float) -> dict:
    """Rotulage aux jeux mini et maxi d'une liaison, avec la liaison équivalente.

    Entrées : jeuMini, jeuMaxi (mm, diamétraux, négatifs = serrage), longueur (L, mm), diametre (D, mm).
    Sortie : dict longueur, diametre (mm), mini et maxi (dicts de angleRotulage), critere (dict de critereLiaison),
    message (résumé). Erreur : ErreurChaine si jeu mini > jeu maxi, L ≤ 0, D ≤ 0 ou jeu ≥ D.
    """
    jMini, jMaxi = _nombre(jeuMini, "Jeu mini"), _nombre(jeuMaxi, "Jeu maxi")
    if jMini > jMaxi:
        raise ErreurChaine(_ID, "Le jeu mini dépasse le jeu maxi.")
    critere = critereLiaison(longueur, diametre)
    mini, maxi = angleRotulage(jMini, longueur, diametre), angleRotulage(jMaxi, longueur, diametre)
    if not maxi["rotulage"]:
        message = "Jeu maxi nul ou négatif : aucun rotulage, quelles que soient les pièces."
    elif not mini["rotulage"]:
        message = (
            f"Selon les pièces : pas de rotulage au jeu mini (nul ou serrage), jusqu'à {_texteAngle(maxi['angle'])} "
            "au jeu maxi."
        )
    else:
        message = f"Rotulage de {_texteAngle(mini['angle'])} au jeu mini à {_texteAngle(maxi['angle'])} au jeu maxi."
    return {
        "longueur": maxi["longueur"], "diametre": float(diametre), "mini": mini, "maxi": maxi,
        "critere": critere, "message": message,
    }  # fmt: skip


def rotulageAjustement(designation: str, cote: float, longueur: float) -> dict:
    """Rotulage d'un ajustement ISO 286 « alésage/arbre » (ex. « H7/g6 ») à une cote, sur une longueur de guidage.

    Entrées : designation, cote (diamètre nominal, mm), longueur (L, mm).
    Sortie : dict de rotulageJeux (diametre = cote nominale, utilisée pour L/D ; les angles exacts prennent les
    alésages limites) complété de designation, cote, jeuMini, jeuMaxi (mm), nature, avertissement, alesage et arbre (écarts es, ei en mm).
    Erreur : ErreurChaine (désignation ou cote hors des tables, longueur ≤ 0).
    """
    a = detailAjustement(designation, cote)
    res = rotulageJeux(a["jeuMini"], a["jeuMaxi"], longueur, a["cote"])
    # jeu mini : plus petit alésage avec plus gros arbre ; jeu maxi : l'inverse
    res["mini"] = angleRotulage(a["jeuMini"], longueur, a["Dmini"])
    res["maxi"] = angleRotulage(a["jeuMaxi"], longueur, a["Dmaxi"])
    return {**res, **{k: a[k] for k in ("designation", "cote", "jeuMini", "jeuMaxi", "nature", "avertissement", "alesage", "arbre")}}
