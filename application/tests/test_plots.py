"""Tests des figures Plotly : chaque figure se construit sur chaque exemple ; couleurs et échelle du schéma."""

import copy

import plotly.graph_objects as go
import pytest

from chainecotes.plots import (
    figureComparaison,
    figureDistribution,
    figureEffetThermique,
    figureJeuTemperature,
    figureMonteCarlo,
    figurePareto,
    figureRisqueCp,
    figureSchema,
)
from chainecotes.plots._common import GRIS, ROUGE, VERT
from chainecotes.services.calcul import calculerChaine
from chainecotes.services.exemples import chargerExemple, listeExemples

IDS = [e["id"] for e in listeExemples()]
GRAPHIQUES = [
    figurePareto,
    figureMonteCarlo,
    figureComparaison,
    figureDistribution,
    figureRisqueCp,
    figureEffetThermique,
    figureJeuTemperature,
]


@pytest.fixture(scope="module")
def bundles():
    return {i: calculerChaine(chargerExemple(i), n=20_000) for i in IDS}


def _nonVide(fig, legende):
    assert isinstance(fig, go.Figure)
    assert fig.data or fig.layout.annotations or fig.layout.shapes
    assert isinstance(legende, str) and legende.strip()


def _fleche(fig, nom):
    return next(a for a in fig.layout.annotations if a.name == nom)


@pytest.mark.parametrize("ident", IDS)
@pytest.mark.parametrize("fonction", GRAPHIQUES, ids=lambda f: f.__name__)
def test_graphique_sur_chaque_exemple(bundles, ident, fonction):
    _nonVide(*fonction(bundles[ident]))


@pytest.mark.parametrize("ident", IDS)
def test_schema_sur_chaque_exemple(ident):
    _nonVide(*figureSchema(chargerExemple(ident)))


def test_schema_vert_si_conforme():
    fig, legende = figureSchema(chargerExemple("validation_100_40_59"))
    assert _fleche(fig, "condition").arrowcolor == VERT
    assert " dans " in legende


def test_schema_rouge_si_non_conforme():
    fig, legende = figureSchema(chargerExemple("ajustements_h7_h6_n7"))
    assert _fleche(fig, "condition").arrowcolor == ROUGE
    assert "1,0080" in legende and "1,0840" in legende and "hors de" in legende


def test_schema_gris_si_saisie_invalide():
    p = chargerExemple("ajustements_h7_h6_n7")
    p["maillons"][1]["sens"] = "+"
    p["maillons"][2]["sens"] = "+"
    fig, legende = figureSchema(p)
    assert _fleche(fig, "condition").arrowcolor == GRIS
    assert "non fermée" in legende
    assert any("non fermée" in (a.text or "") for a in fig.layout.annotations)


def test_fleches_proportionnelles_aux_cotes():
    p = chargerExemple("validation_100_40_59")
    fig, _ = figureSchema(p)
    for i, m in enumerate(p["maillons"]):
        a = _fleche(fig, f"maillon:{i}")
        attendu = m["cote"] if m["sens"] == "+" else -m["cote"]
        assert a.x - a.ax == pytest.approx(attendu)
    # bout à bout : chaque flèche part de la fin de la précédente, la condition va de l'origine à la fin
    fins = [_fleche(fig, f"maillon:{i}").x for i in range(len(p["maillons"]))]
    assert [_fleche(fig, f"maillon:{i}").ax for i in range(1, len(fins))] == pytest.approx(fins[:-1])
    cond = _fleche(fig, "condition")
    assert (cond.ax, cond.x) == pytest.approx((0.0, fins[-1]))


def _deux_cotes(c1: float, c2: float) -> dict:
    """Chaîne de deux maillons (+ c1, − c2) : le jeu nominal vaut c1 − c2."""
    base = chargerExemple("validation_100_40_59")
    m = base["maillons"][0]
    maillons = [dict(copy.deepcopy(m), nom="Petite", sens="+", cote=c1, es=0.05, ei=-0.05), dict(copy.deepcopy(m), nom="Grande", sens="-", cote=c2, es=0.05, ei=-0.05)]
    return {**base, "maillons": maillons, "condition": {**base["condition"], "jmin": 0.0, "jmax": 100.0}}


def _longueur(fig, nom):
    a = _fleche(fig, nom)
    return abs(a.x - a.ax)


def test_schema_echelle_respectee_garde_les_proportions():
    p = _deux_cotes(10.0, 100.0)
    fig, legende = figureSchema(p)  # echelle=True par défaut
    assert _longueur(fig, "maillon:1") == pytest.approx(10 * _longueur(fig, "maillon:0"))
    assert "à l'échelle" in fig.layout.title.text and "non proportionnelles" not in legende
    assert fig.layout.xaxis.showticklabels is not False and fig.layout.xaxis.title.text == "Position (mm)"
    # une tolérance très petite (zone élargie pour rester visible) ne change pas la longueur des flèches
    p["maillons"][0].update(es=0.0001, ei=0.0)
    assert _longueur(figureSchema(p)[0], "maillon:1") == pytest.approx(100.0)


def test_schema_lisible_compresse_les_longueurs_en_gardant_signe_et_condition():
    p = _deux_cotes(10.0, 100.0)
    fig, legende = figureSchema(p, echelle=False)
    petite, grande = _longueur(fig, "maillon:0"), _longueur(fig, "maillon:1")
    assert 1 < grande / petite < 10  # racine carrée : 100 / 31,6
    assert _fleche(fig, "maillon:0").x > _fleche(fig, "maillon:0").ax  # sens + vers la droite
    assert _fleche(fig, "maillon:1").x < _fleche(fig, "maillon:1").ax  # sens − vers la gauche
    assert grande == pytest.approx(100.0)  # la plus grande cote garde sa longueur
    # bout à bout et condition cohérente avec les positions dessinées ; le texte garde le jeu réel (10 − 100)
    fin = _fleche(fig, "maillon:1").x
    assert _fleche(fig, "maillon:1").ax == pytest.approx(_fleche(fig, "maillon:0").x)
    cond = _fleche(fig, "condition")
    assert (cond.ax, cond.x) == pytest.approx((0.0, fin))
    assert "serrage" in legende and "non proportionnelles" in fig.layout.title.text and "non proportionnelles" in legende
    assert fig.layout.xaxis.showticklabels is False and not fig.layout.xaxis.title.text
    texte = next(an.text for an in fig.layout.annotations if an.name is None and "Jeu" in (an.text or ""))
    assert "-90,0000 mm" in texte  # le texte du jeu garde la valeur réelle, pas la longueur dessinée


def test_schema_lisible_garde_les_noms_d_annotations_et_la_projection_reelle():
    p = _deux_cotes(10.0, 100.0)
    p["maillons"][1]["angle"] = 60.0
    noms = lambda fig: sorted(str(a.name) for a in fig.layout.annotations)  # noqa: E731
    assert noms(figureSchema(p)[0]) == noms(figureSchema(p, echelle=False)[0])
    assert {"maillon:0", "maillon:1", "condition", "libelle:0", "libelle:1"} <= set(noms(figureSchema(p, echelle=False)[0]))
    texte = next(a.text for a in figureSchema(p, echelle=False)[0].layout.annotations if a.name == "angle:1")
    assert "projection 50" in texte  # 100 × cos 60° : la valeur réelle, pas la longueur dessinée


def test_schema_cinquante_maillons_cote_nulle_et_serrage():
    base = chargerExemple("validation_100_40_59")
    m = base["maillons"][0]
    maillons = [dict(copy.deepcopy(m), nom=f"M{i}", sens="+" if i % 2 else "-", cote=float(i % 7)) for i in range(50)]
    fig, legende = figureSchema({**base, "maillons": maillons})
    _nonVide(fig, legende)
    assert _fleche(fig, "maillon:0").x == _fleche(fig, "maillon:0").ax  # cote nulle
    serrage = copy.deepcopy(base)
    serrage["maillons"][0]["cote"] = 50.0
    fig, legende = figureSchema(serrage)
    assert _fleche(fig, "condition").x < 0
    assert "serrage" in legende


def test_schema_signale_zone_elargie_et_thermique():
    _, legende = figureSchema(chargerExemple("ajustements_h7_h6_n7"))
    assert "élargie" in legende
    _, legende = figureSchema(chargerExemple("cryogenie_azote"))
    assert "en service" in legende


def test_legende_pareto_cite_le_maillon_dominant(bundles):
    for ident in IDS:
        b = bundles[ident]
        dominant = max(b["contributions"], key=lambda c: c["partVariance"])
        if dominant["variance"] > 0:
            assert dominant["nom"] in figurePareto(b)[1]


def test_figures_explicatives_sans_monte_carlo_ni_thermique():
    b = calculerChaine(chargerExemple("validation_100_40_59"), monteCarlo=False)
    assert b["mc"] is None and b["jeuT"] is None
    for f in (figureMonteCarlo, figureEffetThermique, figureJeuTemperature):
        _nonVide(*f(b))
    assert "Monte-Carlo" in figureMonteCarlo(b)[1]


def test_comparaison_verdict_hors_tolerance(bundles):
    _, legende = figureComparaison(bundles["ajustements_h7_h6_n7"])
    assert "pire des cas non conforme" in legende
