"""Pont du site (docs/pont.py) : figures demandées onglet par onglet, gabarit Plotly réduit, recentrage évité."""

import json
import sys
from pathlib import Path

import pytest

racine = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(racine / "application"), str(racine / "docs")]
import pont
from chainecotes.plots.schema import figureSchema
from chainecotes.services.exemples import chargerExemple

ONGLETS = ("statistiques", "graphiques", "sensibilite")


@pytest.fixture(scope="module")
def etude() -> str:
    return pont.charger("reducteur_jeu_axial")


def test_calculer_ne_construit_aucune_figure(etude):
    r = json.loads(pont.calculer(etude))
    assert "figuresStatistiques" not in r and "figuresGraphiques" not in r
    assert set(r["sensibilite"]) == {"table"} and r["sensibilite"]["table"]["lignes"]


def test_figures_reprennent_le_dernier_calcul(etude, monkeypatch):
    pont.calculer(etude)
    monkeypatch.setattr(pont, "calculerChaine", lambda *a, **k: pytest.fail("calcul refait"))
    ids = {o: [f["id"] for f in json.loads(pont.figures(etude, o))["figures"]] for o in ONGLETS}
    assert ids["statistiques"] == ["montecarlo", "distribution", "risque"]
    assert ids["graphiques"][:2] == ["comparaison", "pareto"]
    assert ids["sensibilite"] == ["sensibilite"]


def test_figures_recalculees_si_un_autre_calcul_a_eu_lieu(etude):
    pont.calculer(etude)
    attendu = pont.figures(etude, "graphiques")
    pont.calculer(pont.charger("tableau_depart"))
    assert pont.figures(etude, "graphiques") == attendu


def test_figures_saisie_refusee():
    assert json.loads(pont.figures(json.dumps({"condition": {}, "reglages": {}, "maillons": []}), "graphiques"))["erreur"]


def test_gabarit_reduit_sans_changer_la_figure():
    fig = figureSchema(chargerExemple("reducteur_jeu_axial"))[0]
    complet, reduit = json.loads(fig.to_json()), pont._figJson(fig)
    assert len(json.dumps(reduit["layout"]["template"])) < len(json.dumps(complet["layout"]["template"])) / 3
    types = {t.get("type", "scatter") for t in complet["data"]}
    gabarit = complet["layout"]["template"]
    assert reduit["layout"]["template"]["data"] == {k: v for k, v in gabarit["data"].items() if k in types}
    assert all(reduit["layout"]["template"]["layout"][k] == v for k, v in gabarit["layout"].items() if k in pont._GABARIT)
    # réglages du gabarit complet écartés : seulement ceux d'axes ou de couleurs que barres et courbes n'utilisent pas
    assert set(gabarit["layout"]) - set(pont._GABARIT) <= {
        "coloraxis", "colorscale", "geo", "mapbox", "polar", "scene", "ternary", "updatemenudefaults", "sliderdefaults"}
    reduit["layout"].pop("template")
    complet["layout"].pop("template")
    assert reduit == complet


def test_recentrage_non_cherche_si_le_verdict_est_bon(monkeypatch):
    texte = json.dumps({
        "condition": {"nom": "J", "jmin": 0.0, "jmax": 2.0}, "reglages": {},
        "maillons": [{"nom": "A", "sens": "+", "cote": 11.0, "es": 0.01, "ei": -0.01},
                     {"nom": "B", "sens": "-", "cote": 10.0, "es": 0.01, "ei": -0.01}],
    })
    monkeypatch.setattr(pont, "recentrerJeu", lambda *a, **k: pytest.fail("recentrage cherché"))
    assert json.loads(pont.recentrer(texte)) == {"propositions": []}
