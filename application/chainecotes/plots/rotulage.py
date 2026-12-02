"""Schéma du rotulage : coupe d'un alésage et de son arbre incliné dans le jeu, jeu amplifié.

Placement des textes (aucun chevauchement, quels que soient L/D et la largeur) : le titre puis les valeurs, en lignes
courtes, dans la marge du haut (positions en pixels) ; la légende sous le dessin ; dans le dessin, θ et sa valeur à
droite de l'arbre, les cotes L et R hors des pièces.
"""

import math

import plotly.graph_objects as go

from chainecotes.core.rotulage import angleExact, angleRotulage, critereLiaison, formaterDMS
from chainecotes.plots._common import BLEU, GRIS, ROUGE, TEXTE, VERMILLON, figureMessage, fr, miseEnPage, teinte

_TITRE = "Rotulage dans le jeu"
_JEU_DESSINE = 0.25  # jeu visé sur le dessin, en fraction du diamètre (moins si L/D est plus petit)
_PAROI = 0.22  # épaisseur dessinée de la paroi de l'alésage, en diamètres


def _amplification(jeuRelatif: float, rapport: float) -> float:
    """Facteur d'amplification du jeu (deux chiffres significatifs, jamais sous 1)."""
    k = min(_JEU_DESSINE, rapport) / jeuRelatif
    if k <= 1:
        return 1.0
    return float(round(k, 1 - math.floor(math.log10(k))))


def _texteFacteur(k: float) -> str:
    """« 12 000 », « 4,5 » : facteur écrit à la française."""
    return f"{k:,.0f}".replace(",", " ") if k >= 10 else fr(k, ".2g")


def _cote(x: list, y: list, bouts: tuple[str, str]) -> go.Scatter:
    """Ligne de cote : un trait et un triangle à chaque bout."""
    return go.Scatter(
        x=x, y=y, mode="lines+markers", line={"color": TEXTE, "width": 1},
        marker={"color": TEXTE, "size": 8, "symbol": [f"triangle-{b}" for b in bouts]},
        hoverinfo="skip", showlegend=False,
    )  # fmt: skip


def figureRotulage(
    jeu: float, longueur: float, diametre: float, libelleJeu: str = "jeu maxi", jeuReference: float | None = None
) -> tuple[go.Figure, str]:
    """Coupe de l'alésage et de l'arbre incliné, au contact aux deux extrémités de la longueur de guidage.

    Entrées : jeu (J diamétral, mm), longueur (L, mm), diametre (D, mm), libelleJeu (nom court du jeu dessiné),
    jeuReference (mm : le plus grand jeu à comparer, qui fixe l'amplification ; deux dessins de même référence ont des
    angles dans leur vrai rapport).
    Sortie : (figure Plotly, légende). Les axes sont à la même échelle, en diamètres : L/D est en vraie proportion,
    les cotes L et R = D/2 sont portées, seul le jeu (donc l'angle) est amplifié. Sans jeu : figure explicative.
    Erreur : ErreurChaine si L ≤ 0, D ≤ 0 ou jeu ≥ D.
    """
    r = angleRotulage(jeu, longueur, diametre)
    if not r["rotulage"]:
        cause = "Jeu nul" if r["jeu"] == 0 else "Serrage (jeu négatif)"
        fig, _ = figureMessage(_TITRE, f"{cause} :<br>pas de rotulage.")
        return fig, f"{cause} : pas de rotulage."
    critere = critereLiaison(longueur, diametre)
    rapport = critere["rapport"]
    reference = max(r["jeu"], jeuReference or 0)
    k = _amplification(reference / diametre, rapport)

    # dessin en diamètres : alésage de diamètre 1 et de longueur L/D, centré sur l'origine
    # angle dessiné proportionnel au jeu ; le diamètre de l'arbre en découle, pour qu'il touche aux deux bouts
    theta = angleExact(k * reference / diametre, rapport, 1.0) * r["jeu"] / reference
    c, s = math.cos(theta), math.sin(theta)
    jeuDessin = 1 - c + rapport * s
    demi = rapport / 2 + 0.35  # demi-longueur dessinée de l'arbre, qui dépasse de l'alésage
    rArc = demi + 0.2
    rAxe = rArc + 0.15
    rayon = (1 - jeuDessin) / 2

    def tourner(points):
        return [x * c - y * s for x, y in points], [x * s + y * c for x, y in points]

    fig = go.Figure()

    def tracer(x, y, nom, **style):
        fig.add_trace(go.Scatter(x=x, y=y, name=nom, hoverinfo="skip", **style))

    xa = [-rapport / 2, rapport / 2, rapport / 2, -rapport / 2, -rapport / 2]
    for signe in (1, -1):
        tracer(
            xa, [signe * v for v in (0.5, 0.5, 0.5 + _PAROI, 0.5 + _PAROI, 0.5)], "Alésage", mode="lines",
            fill="toself", fillcolor=teinte(GRIS, 0.45), line={"color": GRIS, "width": 1.5},
            legendgroup="alesage", showlegend=signe > 0,
        )  # fmt: skip
    x, y = tourner([(-demi, -rayon), (demi, -rayon), (demi, rayon), (-demi, rayon), (-demi, -rayon)])
    tracer(x, y, "Arbre", mode="lines", fill="toself", fillcolor=teinte(BLEU, 0.22), line={"color": BLEU, "width": 1.5})
    tracer([-rAxe, rAxe], [0, 0], "Axe alésage", mode="lines", line={"color": TEXTE, "width": 1, "dash": "dashdot"})
    x, y = tourner([(-rAxe, 0), (rAxe, 0)])
    tracer(x, y, "Axe arbre", mode="lines", line={"color": VERMILLON, "width": 1.5, "dash": "dashdot"})
    degres = math.degrees(r["angle"])
    survol = (
        f"θ = ±{fr(60 * degres, '.4g')}′ (minutes d'angle)<br>"
        f"= ±{fr(degres, '.4g')}° = ±{fr(1000 * r['angle'], '.3g')} mrad<br>1′ = 1/60 de degré"
    )
    angles = [theta * i / 30 for i in range(31)]
    # points transparents le long de l'arc : zone de survol assez large pour la souris
    fig.add_trace(
        go.Scatter(
            x=[rArc * math.cos(a) for a in angles], y=[rArc * math.sin(a) for a in angles], name="Angle θ",
            mode="lines+markers", line={"color": VERMILLON, "width": 2.5}, marker={"size": 18, "opacity": 0},
            hovertemplate=survol + "<extra></extra>", showlegend=False,
        )
    )  # fmt: skip
    tracer(
        [rapport / 2, -rapport / 2], [0.5, -0.5], "Contacts", mode="markers",
        marker={"color": ROUGE, "size": 8},
    )  # fmt: skip

    lignes = [
        f"L = {fr(r['longueur'], '.6g')} mm · D = {fr(float(diametre), '.6g')} mm",
        f"L/D = {fr(rapport, '.3g')} : {critere['liaison']}",
        f"J = {fr(r['jeu'], '.4g')} mm ({libelleJeu})",
        f"θ = ±{fr(1000 * r['angle'], '.3g')} mrad (±{formaterDMS(math.degrees(r['angle']))})",
        f"Jeu amplifié × {_texteFacteur(k)} sur le dessin" if k > 1 else "Jeu dessiné à l'échelle",
    ]
    fig.add_annotation(
        x=0, y=1, xref="paper", yref="paper", xanchor="left", yanchor="bottom", yshift=4, align="left",
        text="<br>".join(lignes), showarrow=False, font={"size": 12.5},
    )  # fmt: skip
    # θ et sa valeur sous l'axe de l'alésage, à droite du bout de l'arbre : aucune surface ni aucun autre texte là
    xTheta = demi * c + rayon * s + 0.04
    fig.add_annotation(
        x=xTheta, y=0, xanchor="left", yanchor="top", yshift=-2, align="left", showarrow=False,
        text=f"θ = ±{fr(60 * degres, '.4g')}′<br>±{fr(1000 * r['angle'], '.3g')} mrad",
        font={"size": 13, "color": VERMILLON}, hovertext=survol,
    )  # fmt: skip

    # cotes : L sous l'alésage, R à gauche de tout le dessin (le bout gauche de l'arbre descend : le haut reste libre)
    yL = -(0.5 + _PAROI + 0.14)
    xR = -rAxe - 0.12
    trait = {"color": GRIS, "width": 1}
    for x in (-rapport / 2, rapport / 2):
        fig.add_shape(type="line", x0=x, x1=x, y0=-(0.5 + _PAROI), y1=yL - 0.05, line=trait)
    fig.add_shape(type="line", x0=xR - 0.05, x1=-rapport / 2, y0=0.5, y1=0.5, line=trait)
    fig.add_shape(type="line", x0=xR - 0.05, x1=-rAxe, y0=0, y1=0, line=trait)
    fig.add_trace(_cote([-rapport / 2, rapport / 2], [yL, yL], ("left", "right")))
    fig.add_trace(_cote([xR, xR], [0, 0.5], ("down", "up")))
    fig.add_annotation(
        x=0, y=yL, text=f"L = {fr(r['longueur'], '.6g')} mm", xanchor="center", yanchor="top", yshift=-3,
        showarrow=False, font={"size": 13},
    )  # fmt: skip
    fig.add_annotation(
        x=xR, y=0.25, text=f"R = {fr(float(diametre) / 2, '.6g')} mm", textangle=-90, xanchor="right",
        yanchor="middle", xshift=-4, showarrow=False, font={"size": 13},
    )  # fmt: skip

    yMax = max(0.5 + _PAROI, demi * s + rayon * c, rAxe * s) + 0.1
    miseEnPage(fig, _TITRE, 440)
    fig.update_layout(
        title={"y": 1, "yref": "container", "yanchor": "top", "pad": {"t": 10}},
        margin={"l": 10, "r": 10, "t": 130, "b": 70}, hovermode="closest",
        legend={"x": 0, "y": 0, "xanchor": "left", "yanchor": "top", "font": {"size": 12}, "itemclick": False,
                "itemdoubleclick": False},
    )  # fmt: skip
    # à droite, la place de la valeur de θ (environ 80 pixels), même sur un téléphone : un quart de la largeur
    xMin = xR - 0.4
    xMax = max(rAxe + 0.05, xTheta + max(1.0, (xTheta - xMin) / 3))
    fig.update_xaxes(range=[xMin, xMax], visible=False, fixedrange=True)
    bas = min(-yMax, yL - 0.35)
    fig.update_yaxes(range=[bas, yMax], scaleanchor="x", scaleratio=1, visible=False, fixedrange=True)

    amplifie = (
        f"le jeu, donc l'angle, est amplifié × {_texteFacteur(k)} pour être visible"
        if k > 1
        else "le jeu est à l'échelle"
    )
    legende = (
        "Coupe : l'arbre incliné touche l'alésage aux deux extrémités de la longueur L. "
        f"L et R sont à la même échelle (L/D en vraie proportion) ; {amplifie}. Angle réel : ±{fr(1000 * r['angle'], '.3g')} mrad depuis l'axe de "
        f"l'alésage, soit {fr(2000 * r['angle'], '.3g')} mrad au total. {critere['explication']}"
    )
    return fig, legende
