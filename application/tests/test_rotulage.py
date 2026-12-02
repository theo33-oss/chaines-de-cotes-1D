"""Tests du rotulage arbre / alésage et du convertisseur d'angles (valeurs calculées à la main)."""

import math
import re

import pytest

from chainecotes.core.errors import ErreurChaine
from chainecotes.core.rotulage import (
    angleExact,
    angleRotulage,
    convertirAngle,
    critereLiaison,
    degresVersDMS,
    dmsVersDegres,
    formaterDMS,
    rotulageAjustement,
    rotulageJeux,
)
from chainecotes.plots.rotulage import figureRotulage


def test_conversionDepuisDegres():
    r = convertirAngle(1.5, "deg")
    assert (r["arcmin"], r["mrad"], r["rad"]) == pytest.approx((90, 26.17993878, 0.02617993878))
    assert r["dms"] == {"negatif": False, "degres": 1, "minutes": 30, "secondes": 0}
    assert r["texteDMS"] == "1° 30′ 00,0″"


@pytest.mark.parametrize(
    "valeur, unite",
    [(1.5, "deg"), ((1, 30, 0), "dms"), (90, "arcmin"), (26.17993877991494, "mrad"), (math.pi / 120, "rad")],
)
def test_conversionToutesUnites(valeur, unite):
    assert convertirAngle(valeur, unite)["deg"] == pytest.approx(1.5)


def test_degresMinutesSecondes():
    # 12,3456° = 12° + 20,736' = 12° 20' 44,16"
    a = degresVersDMS(12.3456)
    assert (a["degres"], a["minutes"], a["secondes"]) == (12, 20, pytest.approx(44.16))
    assert dmsVersDegres(12, 20, 44.16) == pytest.approx(12.3456)
    assert dmsVersDegres(0, -30) == -0.5
    assert formaterDMS(-0.5, 0) == "-0° 30′ 00″"
    assert formaterDMS(0.9999999999) == "1° 00′ 00,0″"  # retenue, jamais 60 secondes
    assert degresVersDMS(-1e-12)["negatif"] is False


def test_petitAngle():
    # J = 0,02 mm sur L = 40 mm : 0,5 mrad depuis l'axe, 1 mrad au total, soit 103,13"
    r = angleRotulage(0.02, 40)
    assert r["rotulage"] and r["angle"] == pytest.approx(0.0005)
    assert r["debattement"] == pytest.approx(0.001)
    assert r["unites"]["arcmin"] == pytest.approx(1.718873385)
    assert r["unites"]["texteDMS"] == "0° 01′ 43,1″"
    assert r["angleExact"] is None and r["angleExactArbreCourt"] is None


def test_anglesExactsTriangle345():
    # cos = 0,8 et sin = 0,6. Alésage court : D·cos - L·sin = 10·0,8 - 5·0,6 = 5 = d
    assert angleExact(5, 5, 10, "alesage") == pytest.approx(math.atan(0.75))
    # arbre court : L·sin + d·cos = 10·0,6 + 5·0,8 = 10 = D
    assert angleExact(5, 10, 10, "arbre") == pytest.approx(math.atan(0.75))
    assert angleExact(5, 5, 10, "arbre") is None  # 5² + 5² < 10² : l'arbre court se retourne


@pytest.mark.parametrize("longueur", [2.5, 25, 125])
def test_anglesExactsVerifientLeurCondition(longueur):
    J, D = 0.041, 25.0
    d = D - J
    r = angleRotulage(J, longueur, D)
    t, u = r["angleExact"], r["angleExactArbreCourt"]
    assert longueur * math.sin(t) + d == pytest.approx(D * math.cos(t), abs=1e-12)
    assert longueur * math.sin(u) + d * math.cos(u) == pytest.approx(D, abs=1e-12)
    ecart = J * D / longueur**2
    assert t == pytest.approx(r["angle"], rel=ecart) and u == pytest.approx(r["angle"], rel=ecart)
    assert t < r["angle"] < u


@pytest.mark.parametrize("jeu, mot", [(0.0, "nul"), (-0.01, "Serrage")])
def test_sansJeuPasDeRotulage(jeu, mot):
    r = angleRotulage(jeu, 20, 25)
    assert not r["rotulage"] and r["angle"] == 0 and r["angleExact"] == 0
    assert mot in r["message"] and "pas de rotulage" in r["message"]


@pytest.mark.parametrize(
    "longueur, diametre, genre",
    [
        (2, 20, "lineaire_annulaire"),
        (9.9, 20, "lineaire_annulaire"),
        (10, 20, "intermediaire"),
        (30, 20, "intermediaire"),
        (1.05, 0.7, "intermediaire"),  # 1,5 malgré l'arrondi binaire
        (31, 20, "pivot_glissant"),
    ],
)
def test_critereDuCours(longueur, diametre, genre):
    c = critereLiaison(longueur, diametre)
    assert c["type"] == genre and "théorie des mécanismes" in c["source"]


def test_ajustementAvecJeu():
    # H7/g6 à 25 mm : jeu 0,007 à 0,041 mm ; sur L = 41 mm le maxi vaut exactement 1 mrad
    r = rotulageAjustement("H7/g6", 25, 41)
    assert (r["jeuMini"], r["jeuMaxi"]) == pytest.approx((0.007, 0.041))
    assert r["mini"]["angle"] == pytest.approx(0.007 / 41)
    assert r["maxi"]["angle"] == pytest.approx(0.001)
    assert r["critere"]["rapport"] == pytest.approx(1.64) and r["critere"]["type"] == "pivot_glissant"
    t = r["maxi"]["angleExact"]  # alésage maxi 25,021 et arbre mini 24,980
    assert 41 * math.sin(t) + 24.980 == pytest.approx(25.021 * math.cos(t), abs=1e-12)


def test_ajustementIncertainEtSerre():
    incertain = rotulageAjustement("H7/k6", 25, 20)
    assert not incertain["mini"]["rotulage"] and incertain["maxi"]["rotulage"]
    assert "Selon les pièces" in incertain["message"]
    serre = rotulageAjustement("H7/p6", 25, 20)
    assert not serre["maxi"]["rotulage"] and "aucun rotulage" in serre["message"]


@pytest.mark.parametrize(
    "appel",
    [
        lambda: angleRotulage(0.02, 0),
        lambda: angleRotulage(0.02, -5),
        lambda: angleRotulage(float("nan"), 20),
        lambda: angleRotulage(30, 20, 25),
        lambda: critereLiaison(20, 0),
        lambda: rotulageJeux(0.05, 0.01, 20, 25),
        lambda: angleExact(0.02, 20, 25, "moyeu"),
        lambda: convertirAngle(1, "grade"),
        lambda: convertirAngle(1, "dms"),
        lambda: convertirAngle("abc", "deg"),
        lambda: figureRotulage(0.02, 0, 25),
    ],
)
def test_erreursDeSaisie(appel):
    with pytest.raises(ErreurChaine):
        appel()


def _trace(fig, nom):
    return [t for t in fig.data if t.name == nom]


@pytest.mark.parametrize("rapport", [0.1, 0.3, 0.5, 1, 1.5, 3, 5])
@pytest.mark.parametrize("jeu", [0.001, 0.041, 0.4])
def test_figureProportionsContactsEtTextes(rapport, jeu):
    fig, legende = figureRotulage(jeu, 25 * rapport, 25)
    assert fig.layout.yaxis.scaleanchor == "x" and fig.layout.yaxis.scaleratio == 1
    paroi = _trace(fig, "Alésage")[0]
    assert max(paroi.x) - min(paroi.x) == pytest.approx(rapport) and min(paroi.y) == 0.5
    # contacts : aux deux extrémités, les bords de l'arbre atteignent la paroi sans la traverser
    (ax, bx, _, ex, _), (ay, by, _, ey, _) = _trace(fig, "Arbre")[0].x, _trace(fig, "Arbre")[0].y
    pente = (by - ay) / (bx - ax)
    angle = math.atan(pente)
    largeur = math.hypot(ex - ax, ey - ay)
    for signe in (1, -1):
        y = signe * (rapport / 2 * pente + largeur / (2 * math.cos(angle)))
        assert y == pytest.approx(0.5 * signe)
    assert 0 < angle < math.radians(45)
    # le bloc de valeurs (lignes courtes, marge du haut), θ hors des pièces, puis les cotes L et R hors du dessin
    bloc, theta, coteL, coteR = fig.layout.annotations
    assert coteL.text.startswith("L = ") and coteL.y < -(0.5 + 0.22)
    assert coteR.text == "R = 12,5 mm" and coteR.x < min(_trace(fig, "Arbre")[0].x)
    assert all(len(ligne) <= 38 for ligne in bloc.text.split("<br>"))
    assert (bloc.yref, bloc.yanchor) == ("paper", "bottom") and fig.layout.margin.t >= 120
    assert theta.text.startswith("θ = ±") and "mrad" in theta.text
    assert theta.x > max(_trace(fig, "Arbre")[0].x) and fig.layout.xaxis.range[1] - theta.x > 0.999
    assert fig.layout.xaxis.range[0] < min(_trace(fig, "Arbre")[0].x)
    assert fig.layout.yaxis.range[1] > max(_trace(fig, "Arbre")[0].y)
    assert "amplifié" in bloc.text and "amplifié" in legende


def test_figureFacteurEcrit():
    # J/D = 0,001 et L/D = 1 : jeu dessiné 0,25 D, soit × 250
    fig, legende = figureRotulage(0.025, 25, 25)
    assert re.search(r"× 250\b", fig.layout.annotations[0].text) and "× 250" in legende


def test_figureSansAmplification():
    fig, legende = figureRotulage(10, 25, 25)
    assert "à l'échelle" in fig.layout.annotations[0].text and "à l'échelle" in legende


@pytest.mark.parametrize("jeu", [0.0, -0.02])
def test_figureSansRotulage(jeu):
    fig, legende = figureRotulage(jeu, 20, 25)
    assert len(fig.data) == 0 and "pas de rotulage" in legende


def test_figureAnglesDansLeurRapportEtSurvolEnMinutes():
    # même référence : le jeu mini se dessine avec un angle plus petit, dans le rapport des jeux
    def pente(jeu):
        fig, _ = figureRotulage(jeu, 25, 25, jeuReference=0.05)
        arbre = _trace(fig, "Arbre")[0]
        return fig, math.atan((arbre.y[1] - arbre.y[0]) / (arbre.x[1] - arbre.x[0]))

    fig, grand = pente(0.05)
    _, petit = pente(0.01)
    assert grand / petit == pytest.approx(5)
    # J/L = 0,05 / 25 = 2 mrad = 6,875 minutes d'angle
    assert "6,875" in _trace(fig, "Angle θ")[0].hovertemplate


def test_ajustementRenvoieLesEcartsIso():
    # 50 H7 = +0,025 / 0 ; 50 g6 = -0,009 / -0,025 (valeurs sûres ISO 286)
    r = rotulageAjustement("H7/g6", 50, 40)
    assert (r["alesage"]["es"], r["alesage"]["ei"]) == pytest.approx((0.025, 0.0))
    assert (r["arbre"]["es"], r["arbre"]["ei"]) == pytest.approx((-0.009, -0.025))
