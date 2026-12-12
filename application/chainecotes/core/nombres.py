"""Écriture des nombres à la française (virgule décimale), partagée par les graphiques, le PDF et les textes.

Ce module n'importe ni streamlit ni plotly.
"""

import math
import re

_HAUT = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")
_BAS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")
_EXPOSANT = re.compile(r"[eE]([+-]?)0*(\d+)")
_EXPOSANT_ECRIT = re.compile(r"·10([⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)")


def exposants(texte: str) -> str:
    """Remplace un exposant écrit « e+07 » par « ·10⁷ » (« e-05 » par « ·10⁻⁵ »).

    Entrée : texte (nombre déjà écrit). Sortie : texte lisible, inchangé s'il n'y a pas d'exposant.
    """
    def _remplacer(m: re.Match) -> str:
        signe = "-" if m.group(1) == "-" else ""
        return "·10" + (signe + m.group(2)).translate(_HAUT)

    return _EXPOSANT.sub(_remplacer, texte)


def versTableur(texte: str) -> str:
    """Remet les exposants écrits « ·10⁵ » en « e5 », que le tableur lit comme un nombre (« 1,2·10⁵ » y serait du texte).

    Entrée : texte (cases d'un tableau copié pour Excel). Sortie : texte, inchangé s'il n'y a pas d'exposant.
    """
    return _EXPOSANT_ECRIT.sub(lambda m: "e" + m.group(1).translate(_BAS), texte)


def fr(v: float, fmt: str = ".4f") -> str:
    """Nombre écrit à la française (virgule décimale), « +∞ » / « −∞ » pour l'infini, « — » pour nan ou vide.

    Entrées : v (nombre ou None), fmt (format Python, ex. « .4f », « .3g »). Sortie : texte.
    Un nombre non nul que le format à virgule fixe écrirait « 0,0000 » (ou « -0,0000 ») est écrit avec 3 chiffres
    significatifs (« -2·10⁻⁵ ») : un jeu de −0,00002 mm hors limites ne doit pas s'afficher comme un zéro.
    """
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    if math.isinf(v):
        return "+∞" if v > 0 else "−∞"
    if abs(v) < 1e-12:
        v = 0.0
    texte = format(v, fmt)
    if v != 0 and fmt.endswith("f") and not any(ch in "123456789" for ch in texte):
        texte = format(v, ("+" if "+" in fmt else "") + ".3g")
    return exposants(texte).replace(".", ",")


def ppmLisible(x: float | None, unite: bool = True) -> str:
    """Taux hors tolérance lisible : « < 0,001 ppm » sous 0,001 plutôt qu'un exposant comme 2,887e-07.

    Entrées : x (ppm, None ou nan acceptés), unite (False : sans « ppm », pour une colonne). Sortie : texte.
    """
    petit = x is not None and not math.isnan(x) and x < 1e-3
    texte = "< 0,001" if petit else fr(x, ".4g")
    return f"{texte} ppm" if unite and texte != "—" else texte


def ppmSimule(mc: dict, unite: bool = True) -> str:
    """Taux simulé avec son intervalle de confiance : « 119 ppm (95 % : 80 à 150) » (Wilson) ; sans aucun rebut, sa
    borne à 95 % : « < 30 ppm (0 rebut sur 100 000, confiance 95 %) ».

    Entrées : mc (sortie de simulerMonteCarlo), unite (False : sans « ppm », pour une colonne). Sortie : texte,
    « — » sans tirage ou sans limite à dépasser.
    """
    if mc["nHors"] or not mc["n"]:
        texte = ppmLisible(mc["ppm"], unite)
        bas, haut = mc.get("ppmBas95", math.nan), mc.get("ppmHaut95", math.nan)
        if mc["nHors"] and math.isfinite(bas) and math.isfinite(haut):
            texte += f" (95 % : {ppmLisible(bas, False)} à {ppmLisible(haut, False)})"
        return texte
    if math.isnan(mc["bornePpm95"]):
        return "—"
    tirages = f"{mc['n']:,}".replace(",", " ")  # insécable : « 100 000 » ne se coupe pas
    return f"< {fr(mc['bornePpm95'], '.3g')}{' ppm' if unite else ''} (0 rebut sur {tirages}, confiance 95 %)"
