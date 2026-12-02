"""Effet de levier d'un défaut d'orientation : facteur 2·d/L sur le maillon géométrique ± t/2."""

import numpy as np
import pytest

from chainecotes.core.chaine import solveurChaine
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.geometrie import facteurOrientation, maillonGeometrique
from chainecotes.services.exemples import chargerExemple
from chainecotes.services.projet_io import exporterProbleme, importerProbleme


def _avec(m):
    p = chargerExemple("ajustements_h7_h6_n7")
    p["maillons"].append(m)
    return p


def test_bascule_au_hasard_donne_t_d_sur_L():
    """Droites tirées au hasard dans la zone de largeur t sur la longueur L (repère : x = 0 au milieu)."""
    t, L = 0.05, 40.0
    rng = np.random.default_rng(20261202)
    y1, y2 = rng.uniform(-t / 2, t / 2, (2, 200_000))  # hauteurs aux deux bouts : la droite reste dans la zone
    for d in (5.0, 20.0, 60.0, 150.0):
        bascule = np.abs((y2 - y1) * d / L)  # déplacement à la distance d du milieu, dû à l'inclinaison seule
        attendu = t * d / L
        assert bascule.max() <= attendu * (1 + 1e-12)  # jamais au-delà de t·d/L
        assert bascule.max() == pytest.approx(attendu, rel=0.02)  # et atteint à 2 % près
        if d >= L / 2:  # hors de la surface, le déplacement absolu (zone centrée sur le nominal) vaut aussi t·d/L
            absolu = np.abs((y1 + y2) / 2 + (y2 - y1) * d / L)
            assert absolu.max() <= attendu * (1 + 1e-12)
            assert absolu.max() == pytest.approx(attendu, rel=0.02)
        if d >= L / 2:
            assert 2 * attendu == pytest.approx(facteurOrientation(d, L) * t)  # IT équivalent = facteur · t


@pytest.mark.parametrize(
    ("d", "L", "facteur"),
    [(100.0, 50.0, 4.0), (20.0, 40.0, 1.0), (25.0, 100.0, 1.0), (0.0, 40.0, 1.0)],  # loin, bord, plancher, nul
)
def test_cas_a_la_main(d, L, facteur):
    t = 0.02
    assert facteurOrientation(d, L) == pytest.approx(facteur)
    m = maillonGeometrique("parallelisme", t, levier=d, longueurRef=L)
    assert (m["facteur"], m["levier"], m["longueurRef"]) == (pytest.approx(facteur), d, L)
    assert (m["es"], m["ei"], m["cote"]) == (pytest.approx(t / 2), pytest.approx(-t / 2), 0.0)  # base ± t/2 inchangée
    ref = solveurChaine(chargerExemple("ajustements_h7_h6_n7"))
    res = solveurChaine(_avec(m))
    assert res["CF_nom"] == pytest.approx(ref["CF_nom"])
    largeur = res["CF_max"] - res["CF_min"] - (ref["CF_max"] - ref["CF_min"])
    assert largeur == pytest.approx(t * facteur)  # IT équivalent = t · max(1, 2d/L)


def test_plancher_sur_la_surface():
    """Un point situé sur la surface (d < L/2) reçoit au moins ± t/2 : facteur 1, jamais moins."""
    for d in (0.0, 1.0, 10.0, 19.99):
        assert facteurOrientation(d, 40.0) == 1.0
    assert facteurOrientation(20.01, 40.0) > 1.0


def test_sans_levier_inchange():
    m = maillonGeometrique("perpendicularite", 0.03)
    assert not {"facteur", "levier", "longueurRef"} & set(m)
    assert "levier" not in exporterProbleme(_avec(m))


@pytest.mark.parametrize(
    ("d", "L"), [(10.0, 0.0), (10.0, -5.0), (-1.0, 40.0), (float("nan"), 40.0), (10.0, float("inf")), (True, 40.0)]
)
def test_facteur_refuse(d, L):
    with pytest.raises(ErreurChaine):
        facteurOrientation(d, L)


@pytest.mark.parametrize(
    "kw",
    [
        {"levier": 10.0},  # L manquant
        {"longueurRef": 40.0},  # d manquant
        {"levier": 10.0, "longueurRef": 0.0},
    ],
)
def test_maillon_refuse(kw):
    with pytest.raises(ErreurChaine):
        maillonGeometrique("parallelisme", 0.02, **kw)


@pytest.mark.parametrize("type_", ["planeite", "localisation", "coaxialite"])
def test_levier_reserve_a_l_orientation(type_):
    with pytest.raises(ErreurChaine, match="orientation"):
        maillonGeometrique(type_, 0.02, levier=10.0, longueurRef=40.0)


def test_battement_et_inclinaison_acceptent_le_levier():
    assert maillonGeometrique("battement", 0.02, levier=30.0, longueurRef=20.0)["facteur"] == pytest.approx(3.0)
    assert maillonGeometrique("inclinaison", 0.02, levier=10.0, longueurRef=20.0)["facteur"] == pytest.approx(1.0)


def test_enregistrer_puis_rouvrir():
    p = _avec(maillonGeometrique("parallelisme", 0.02, "-", levier=100.0, longueurRef=50.0))
    relu = importerProbleme(exporterProbleme(p))["maillons"][-1]
    assert (relu["facteur"], relu["levier"], relu["longueurRef"]) == (4.0, 100.0, 50.0)
    assert relu["geometrie"] == "parallelisme"
    assert solveurChaine(importerProbleme(exporterProbleme(p)))["CF_max"] == pytest.approx(solveurChaine(p)["CF_max"])


def test_le_facteur_stocke_fait_foi():
    m = maillonGeometrique("parallelisme", 0.02, levier=100.0, longueurRef=50.0)
    m["levier"] = 5.0  # incohérent avec facteur 4 : le calcul garde le facteur enregistré
    a = solveurChaine(importerProbleme(exporterProbleme(_avec(m))))
    m["levier"] = None
    b = solveurChaine(_avec(m))
    assert a["CF_max"] == pytest.approx(b["CF_max"]) and a["CF_min"] == pytest.approx(b["CF_min"])


def test_fichier_refuse_un_levier_non_numerique():
    m = maillonGeometrique("parallelisme", 0.02, levier=100.0, longueurRef=50.0)
    m["longueurRef"] = "50"
    with pytest.raises(ErreurChaine):
        importerProbleme(exporterProbleme(_avec(m)))
