"""Lot 4 : « conforme » après une répartition des tolérances veut dire conforme partout (mêmes verdicts que le calcul).

Valeurs de référence calculées à la main dans chaque test (pas reprises du code testé).
"""

import itertools
import json
import math
import sys
from pathlib import Path

import pytest
from chainecotes.core.chaine import solveurChaine, verdicts
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.geometrie import maillonGeometrique
from chainecotes.core.inverse import repartirTolerances
from chainecotes.services import repartition as rep
from chainecotes.services.exemples import chargerExemple

racine = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(racine / "application"), str(racine / "docs")]
import pont


def _quatre(**reglages) -> dict:
    """A 30 (+), B 29,6 (−), C 10 (+), D 10 (−), [0,2 ; 0,6], k = 3 : jeu nominal 0,4 = milieu, budget 0,4."""
    reg = {"kSigma": 3, "tref": 20, "modeT": "uniforme", "tservice": 20, **reglages}
    return {
        "condition": {"nom": "J", "jmin": 0.2, "jmax": 0.6},
        "reglages": reg,
        "maillons": [
            {"nom": "A", "sens": "+", "cote": 30.0, "es": 0.1, "ei": -0.1},
            {"nom": "B", "sens": "-", "cote": 29.6, "es": 0.1, "ei": -0.1},
            {"nom": "C", "sens": "+", "cote": 10.0, "es": 0.1, "ei": -0.1},
            {"nom": "D", "sens": "-", "cote": 10.0, "es": 0.1, "ei": -0.1},
        ],
    }


def test_sigma_mesure_compte_dans_le_critere():
    """D a un σ mesuré de 0,04 mm : 6·√(3·(IT/6)² + 0,04²) = 0,4, d'où IT = √(12·((0,4/6)² − 0,04²)) = 0,18475 mm."""
    p = _quatre()
    p["maillons"][3]["sigma_reel"] = 0.04
    r = repartirTolerances(p, "egale", "statistique")
    attendu = math.sqrt(12 * ((0.4 / 6) ** 2 - 0.04**2))
    assert attendu == pytest.approx(0.184752, abs=1e-6)
    assert [m["IT"] for m in r["maillons"][:3]] == pytest.approx([attendu] * 3, rel=1e-9)
    assert 6 * r["verification"]["CF_sigma"] == pytest.approx(0.4, rel=1e-9)
    assert r["tenue"]  # avant : σ mesuré ignoré par le critère, 2kσ_J = 0,4214 > 0,4 et tenue = False


def test_sigma_mesure_trop_grand_consomme_le_budget():
    p = _quatre()
    p["maillons"][3]["sigma_reel"] = 0.07  # 6 × 0,07 = 0,42 > 0,4 à lui seul
    with pytest.raises(ErreurChaine) as e:
        repartirTolerances(p, "egale", "statistique")
    assert "consomment déjà" in e.value.message


def test_statistique_verifie_la_moyenne_du_procede():
    """Décentrage 1,5 σ : σ_J = 0,4/6, Cpk = (0,2 − 1,5 σ_J)/(3 σ_J) = 1,5/3 = 0,50 : non conforme."""
    r = repartirTolerances(_quatre(decentrage=1.5), "egale", "statistique")
    v = verdicts(r["verification"])
    assert v["cpk"] == pytest.approx(0.5, abs=1e-9)
    assert v["rssK"]["ok"] and not v["rssProc"]["ok"]
    assert not r["tenue"]  # avant : bandeau vert avec un Cpk de 0,50
    verdict = rep.verdictRepartition(r)
    assert verdict["niveau"] == "erreur" and "Cpk 0,50" in verdict["message"]
    assert repartirTolerances(_quatre(), "egale", "statistique")["tenue"]  # sans décentrage : conforme


def test_pire_des_cas_verifie_les_moyennes_mesurees():
    """A mesuré à 30,05 au lieu de 30 : la plage du pire des cas [0,2 ; 0,6] glisse de +0,05 et sort de Jmax."""
    p = _quatre()
    p["maillons"][0]["moyenne_reelle"] = 30.05
    r = repartirTolerances(p, "egale", "pire_cas")
    assert r["verification"]["CF_max"] == pytest.approx(0.6) and not r["tenue"]
    assert "moyennes mesurées" in r["message"]


def test_absorbeur_par_defaut_agit_sur_le_jeu():
    """A à 90° (sans effet) : B absorbe. Jeu nominal 0 − 29,6 + 10 − 10 + 0,4 = −29,2 ; B (coef −1) décalé de −29,6."""
    p = _quatre()
    p["maillons"][0]["angle"] = 89.99999999999
    p["maillons"].append({"nom": "E", "sens": "+", "cote": 0.4, "es": 0.0, "ei": 0.0})
    r = repartirTolerances(p, "egale", "pire_cas")
    assert r["absorbeurs"] == [1] and r["maillons"][0]["decalage"] == 0.0
    assert r["maillons"][1]["decalage"] == pytest.approx(-29.6)
    assert r["verification"]["CF_moy"] == pytest.approx(0.4) and r["tenue"]  # avant : A « décalé de +0,0 µm »
    assert "+0,0 µm" not in rep.explicationRepartition(r)[-1]["texte"]


def test_zone_geometrique_ni_absorbeur_ni_repartie():
    """Planéité 0,02 en tête, B à 29,5 : jeu nominal 0,5, milieu 0,4 ; A (coef +1) se décale de −0,1."""
    p = _quatre()
    p["maillons"][1]["cote"] = 29.5
    p["maillons"].insert(0, maillonGeometrique("planeite", 0.02, "+", nom="Plan"))
    for methode in ("egale", "proportionnelle", "iso", "cout_minimal"):
        r = repartirTolerances(p, methode, "pire_cas")
        plan = r["maillons"][0]
        assert plan["fige"] and plan["IT"] == pytest.approx(0.02) and plan["es"] == pytest.approx(0.01)
        assert plan["decalage"] == 0.0 and r["absorbeurs"] == [1]
        assert r["maillons"][1]["decalage"] == pytest.approx(-0.1) and r["tenue"]
    # avant : IT de 0,04 µm en proportionnelle, erreur « cote > 0 » en iso et en coût minimal


def test_gains_calcules_avant_arrondi():
    """Arrondir ne change pas l'optimum continu : mêmes gains qu'sans arrondi, et le surcoût d'arrondi est ≥ 0."""
    ex = chargerExemple("ajustements_h7_h6_n7")
    procedes = list(rep.procedesDisponibles())[:4]
    n = len(ex["maillons"])
    cas = 0
    for critere in ("pire_cas", "statistique"):
        for paire in itertools.product(procedes, repeat=2):
            choix = [paire[i % 2] for i in range(n)]
            try:
                arrondi = rep.repartir(ex, "cout_minimal", critere, [], None, choix, None, True)["sortie"]["cout"]
            except ErreurChaine:  # procédés trop grossiers pour ce jeu : aucune solution, rien à comparer
                continue
            continu = rep.repartir(ex, "cout_minimal", critere, [], None, choix, None, False)["sortie"]["cout"]
            assert arrondi["gainEgale"] == pytest.approx(continu["gainEgale"], rel=1e-9)
            assert arrondi["gainProportionnelle"] == pytest.approx(continu["gainProportionnelle"], rel=1e-9)
            assert arrondi["gainEgale"] >= -1e-12 and arrondi["gainProportionnelle"] >= -1e-12
            assert arrondi["continu"] == pytest.approx(continu["total"], rel=1e-9)
            assert arrondi["surcoutArrondi"] == pytest.approx(arrondi["total"] / continu["total"] - 1, rel=1e-9)
            assert arrondi["surcoutArrondi"] >= -1e-12 and continu["surcoutArrondi"] == 0.0
            cas += 1
    assert cas >= 10  # avant : 11 des 16 cas faisables avaient un gain négatif


def test_explication_triangulaire():
    """4 lois triangulaires : 6·2·IT/(2√6) = 0,4, d'où IT = 0,4·√6/6 = 0,16330 et σᵢ = IT/(2√6) = 0,03333."""
    p = _quatre()
    for m in p["maillons"]:
        m["loi"] = "triangulaire"
    r = repartirTolerances(p, "egale", "statistique")
    assert r["maillons"][0]["IT"] == pytest.approx(0.4 * math.sqrt(6) / 6, rel=1e-9)
    bloc = rep.explicationRepartition(r)[0]
    assert "triangulaire" in bloc["texte"]
    assert "0{,}03333^2" in bloc["formules"][0] and bloc["formules"][0].endswith("= 0{,}4000")  # avant : 0,5657


def test_appliquer_garde_les_maillons_figes():
    p = _quatre()
    p["maillons"][0].update(iso="h7", es=None, ei=None)
    garde = rep.repartir(p, "egale", "pire_cas", [0], [1])
    apres = rep.problemeRepartition(garde)
    assert apres["maillons"][0] == p["maillons"][0]  # avant : désignation h7 vidée
    assert apres["maillons"][1]["iso"] is None and apres["maillons"][1]["es"] == pytest.approx(garde["sortie"]["maillons"][1]["es"])
    assert solveurChaine(apres)["IT"][0] == pytest.approx(0.021)  # h7 sur 30 mm : IT7 = 21 µm
    web = json.loads(pont.repartir(json.dumps(p), "egale", "pire_cas", "[0]", "[1]"))
    assert web["ecarts"][0] is None and web["ecarts"][1]["es"] == pytest.approx(garde["sortie"]["maillons"][1]["es"])
