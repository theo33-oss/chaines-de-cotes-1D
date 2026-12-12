"""Synthèses (mécanisme, comparatif, scénarios, révisions) : verdict global honnête et ppm selon la loi des maillons.

Cas établi à la main : J = 20 ± 0,1 − 10 ± 0,1, deux lois uniformes, limites au pire des cas [9,8 ; 10,2].
Le jeu ne sort jamais : 0 ppm. La formule normale (σ_J = 0,4/√24 = 0,081650, z = 2,449490) annonce 14 306 ppm.
Limites [9,9 ; 10,1] : la somme des deux uniformes est triangulaire sur ± 0,2, P(|S| > 0,1) = 0,25, soit 250 000 ppm.
"""

import copy
import io

import pytest
from openpyxl import load_workbook

from chainecotes.services.calcul import calculerChaine
from chainecotes.services.comparatif import comparerColonnes
from chainecotes.services.mecanisme import calculerMecanisme, exporterTableauDeBord, verdictGlobal
from chainecotes.services.revisions import comparerRevisions
from chainecotes.services.scenarios import comparerScenarios

N = 2000


def _uniforme(jmin=9.8, jmax=10.2, nom="J"):
    maillon = {"iso": None, "es": 0.1, "ei": -0.1, "loi": "uniforme", "materiau": None}
    return {
        "condition": {"nom": nom, "jmin": jmin, "jmax": jmax},
        "reglages": {"kSigma": 3},
        "maillons": [
            {"nom": "A", "sens": "+", "cote": 20.0, **maillon},
            {"nom": "B", "sens": "-", "cote": 10.0, **maillon},
        ],
    }


def _cassee():
    p = _uniforme(nom="K")
    p["maillons"][0].update(iso="ZZ99", es=None, ei=None)
    return p


def test_chaine_en_erreur_passe_le_bandeau_au_rouge():
    r = calculerMecanisme({"nom": "M", "chaines": [_uniforme(), _cassee()]}, N, 1)
    assert r["global"]["enErreur"] == ["K"] and not r["global"]["ok"]
    niveau, phrase = verdictGlobal(r)
    assert niveau == "erreur" and "erreur" in phrase and "K" in phrase


def test_erreur_et_hors_tolerance_nommees_toutes_les_deux():
    r = calculerMecanisme({"nom": "M", "chaines": [_uniforme(50, 51, "H"), _cassee()]}, N, 1)
    niveau, phrase = verdictGlobal(r)
    assert niveau == "erreur" and phrase.index("K") < phrase.index("H")  # l'erreur d'abord


def test_chaine_sans_limite_indicative():
    r = calculerMecanisme({"nom": "M", "chaines": [_uniforme(None, None)]}, N, 1)
    assert r["lignes"][0]["verdict"] == "indicatif" and r["global"]["indicatives"] == ["J"]
    assert verdictGlobal(r)[0] == "info"
    mixte = calculerMecanisme({"nom": "M", "chaines": [_uniforme(), _uniforme(None, None, "L")]}, N, 1)
    niveau, phrase = verdictGlobal(mixte)
    assert niveau == "info" and "L" in phrase and "Les 2 chaînes" not in phrase


def test_ppm_du_mecanisme_selon_les_lois():
    r = calculerMecanisme({"nom": "M", "chaines": [_uniforme()]}, N, 1)
    ligne = r["lignes"][0]
    assert ligne["ppm"] == pytest.approx(0, abs=1e-6)
    assert ligne["ppmFormule"] == pytest.approx(14306, abs=1)
    feuille = load_workbook(io.BytesIO(exporterTableauDeBord(r)))["Tableau de bord"]
    t = {c.value: feuille.cell(2, c.column).value for c in feuille[1]}
    assert t["ppm hors tolérance"] == "< 0,001" and t["ppm (loi normale)"] == "1,431·10⁴"


def test_ppm_du_comparatif_selon_les_lois():
    colonnes = [{"nom": "A", "probleme": _uniforme()}, {"nom": "B", "probleme": _uniforme(9.9, 10.1)}]
    lignes = {x["libelle"]: x for x in comparerColonnes(colonnes, n=N)["lignes"]}
    exact = lignes["Hors tolérance (ppm)"]
    assert exact["nombres"] == pytest.approx([0, 250_000], abs=1)
    assert exact["meilleur"] == 0
    normal = lignes["Hors tolérance, loi normale (ppm)"]
    assert normal["nombres"][0] == pytest.approx(14306, abs=1) and normal["meilleur"] is None


@pytest.mark.parametrize("comparer", ["scenarios", "revisions"])
def test_ppm_des_scenarios_et_des_revisions(comparer):
    a, b = _uniforme(), _uniforme(9.9, 10.1)
    if comparer == "scenarios":
        r = comparerScenarios(calculerChaine(a, False), calculerChaine(copy.deepcopy(b), False))
    else:
        r = comparerRevisions(a, b)["resultats"]
    assert (r["ppm"]["a"], r["ppm"]["b"]) == pytest.approx((0, 250_000), abs=1)
    assert r["ppmNormal"]["a"] == pytest.approx(14306, abs=1)
    phrase = next(p for p in r["phrases"] if "ppm" in p)
    assert "de 0,0 à 250" in phrase
