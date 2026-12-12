"""Monte-Carlo : reproductible à graine égale, statistiques conformes à la théorie (tolérance 5 erreurs-types)."""

import math

import numpy as np
import pytest

from chainecotes.core.chaine import capabilites, solveurChaine
from chainecotes.core.montecarlo import intervalleWilson, simulerMonteCarlo
from chainecotes.core.nombres import ppmLisible, ppmSimule
from chainecotes.services.exemples import chargerExemple

N = 200_000
Z = 5  # erreurs-types


@pytest.fixture(scope="module")
def res():
    return solveurChaine(chargerExemple("ajustements_h7_h6_n7"))


def test_meme_graine_memes_tirages(res):
    assert np.array_equal(simulerMonteCarlo(res, 1000, 7)["J"], simulerMonteCarlo(res, 1000, 7)["J"])


def test_graines_differentes_tirages_differents(res):
    assert not np.array_equal(simulerMonteCarlo(res, 1000, 1)["J"], simulerMonteCarlo(res, 1000, 2)["J"])


def test_moyenne_et_ecart_type_theoriques(res):
    """Moyenne : erreur-type σ/√n ; écart-type d'un échantillon normal : erreur-type σ/√(2n)."""
    mc = simulerMonteCarlo(res, N, 1)
    s = res["CF_sigma"]
    assert abs(mc["moyenne"] - res["CF_moy"]) <= Z * s / math.sqrt(N)
    assert abs(mc["ecartType"] - s) <= Z * s / math.sqrt(2 * N)


def test_loi_uniforme_bornee():
    """Chaque cote uniforme reste dans [C_moy − IT/2 ; C_moy + IT/2], donc le jeu dans [J_min ; J_max] du pire cas."""
    p = chargerExemple("validation_100_40_59")
    for m in p["maillons"]:
        m["loi"] = "uniforme"
    r = solveurChaine(p)
    mc = simulerMonteCarlo(r, N, 3)
    assert mc["J"].min() >= r["CF_min"] - 1e-12
    assert mc["J"].max() <= r["CF_max"] + 1e-12
    # σ_J = √Σ (IT_i/√12)² ; écart-type d'échantillon : erreur-type ≈ σ/√(2n) (marge large, loi non normale)
    s = math.sqrt(sum((it / math.sqrt(12)) ** 2 for it in r["IT"]))
    assert r["CF_sigma"] == pytest.approx(s, rel=1e-12)
    assert abs(mc["moyenne"] - r["CF_moy"]) <= Z * s / math.sqrt(N)
    assert abs(mc["ecartType"] - s) <= 2 * Z * s / math.sqrt(2 * N)


def test_ppm_nul_si_tout_dans_les_limites():
    """Lois uniformes et limites au pire des cas : aucun tirage ne peut sortir."""
    p = chargerExemple("validation_100_40_59")
    for m in p["maillons"]:
        m["loi"] = "uniforme"
    r = solveurChaine(p)
    r["condition"] = {"nom": "Jeu J", "jmin": r["CF_min"], "jmax": r["CF_max"]}
    mc = simulerMonteCarlo(r, 20_000, 1)
    assert mc["nHors"] == 0 and mc["ppm"] == 0
    assert mc["resolutionPpm"] == pytest.approx(1e6 / 20_000)


@pytest.mark.parametrize(("n", "borne"), [(10_000, 299.5), (100_000, 29.96), (200_000, 14.98)])
def test_borne_95_sans_rebut(n, borne):
    p = chargerExemple("validation_100_40_59")
    for m in p["maillons"]:
        m["loi"] = "uniforme"
    r = solveurChaine(p)
    r["condition"] = {"nom": "Jeu J", "jmin": r["CF_min"], "jmax": r["CF_max"]}
    mc = simulerMonteCarlo(r, n, 1)
    assert mc["nHors"] == 0
    assert mc["bornePpm95"] == pytest.approx(borne, rel=5e-4)
    if n == 100_000:
        assert ppmSimule(mc) == "< 30 ppm (0 rebut sur 100 000, confiance 95 %)"
        assert ppmSimule(mc, False) == "< 30 (0 rebut sur 100 000, confiance 95 %)"


def test_pas_de_borne_avec_rebut_ou_sans_limite(res):
    r = dict(res, condition={"nom": "Jeu J", "jmin": res["CF_moy"], "jmax": math.inf})
    mc = simulerMonteCarlo(r, 1000, 1)
    assert mc["nHors"] > 0 and math.isnan(mc["bornePpm95"])
    # avec des rebuts : le taux et son intervalle de Wilson à 95 %
    attendu = f"{ppmLisible(mc['ppm'])} (95 % : {ppmLisible(mc['ppmBas95'], False)} à {ppmLisible(mc['ppmHaut95'], False)})"
    assert ppmSimule(mc) == attendu
    r["condition"] = {"nom": "Jeu J", "jmin": -math.inf, "jmax": math.inf}
    mc = simulerMonteCarlo(r, 1000, 1)
    assert math.isnan(mc["bornePpm95"]) and ppmSimule(mc) == "—"
    assert math.isnan(mc["ppmBas95"]) and math.isnan(mc["ppmHaut95"])


def test_intervalle_wilson_valeurs_de_newcombe():
    """Newcombe (1998, Statistics in Medicine 17, méthode 3, sans correction de continuité) : 81/263 → 0,2553–0,3662 ;
    15/148 → 0,0624–0,1605 ; 0/20 → 0–0,1611 ; 1/29 → 0,0061–0,1718."""
    for x, n, bas, haut in [(81, 263, 0.2553, 0.3662), (15, 148, 0.0624, 0.1605), (0, 20, 0.0, 0.1611),
                            (1, 29, 0.0061, 0.1718)]:
        b, h = intervalleWilson(x, n)
        assert b == pytest.approx(bas, abs=6e-5) and h == pytest.approx(haut, abs=6e-5)


def test_intervalle_monte_carlo_couvre_le_taux_exact():
    """Preuve de l'audit : avec des rebuts, le taux simulé varie de graine en graine (80 à 130 ppm pour ~120 exacts)
    sans intervalle affiché. Jeu normal : ppm exact = 2·10⁶·Φ(−z) ; l'intervalle de Wilson doit le couvrir pour
    presque toutes les graines (95 % attendus ; on exige 17 sur 20)."""
    p = {
        "condition": {"nom": "J", "jmin": -0.0385, "jmax": 0.0385},  # σ_J = 0,03 / 3 = 0,01 mm : ± 3,85 σ
        "reglages": {"kSigma": 3, "tref": 20.0, "modeT": "uniforme", "tservice": 20.0},
        "maillons": [{"nom": "A", "sens": "+", "cote": 1.0, "es": 0.0, "ei": 0.0},
                     {"nom": "B", "sens": "-", "cote": 1.0, "es": 0.03, "ei": -0.03}],
    }
    r = solveurChaine(p)
    assert r["CF_sigma"] == pytest.approx(0.01, rel=1e-12)
    exact = 2e6 * 0.5 * math.erfc(3.85 / math.sqrt(2))  # 2·10⁶·Φ(−3,85) = 118,1 ppm
    assert exact == pytest.approx(118.1, abs=0.05)
    couverts = 0
    for graine in range(1, 21):
        mc = simulerMonteCarlo(r, 200_000, graine)
        assert mc["nHors"] > 0 and mc["ppmBas95"] < mc["ppm"] < mc["ppmHaut95"]
        couverts += mc["ppmBas95"] <= exact <= mc["ppmHaut95"]
    assert couverts >= 17


def test_cp_cpk_coherents(res):
    mc = simulerMonteCarlo(res, N, 1)
    c = res["condition"]
    cap = capabilites(mc["moyenne"], mc["ecartType"], c["jmin"], c["jmax"])
    assert mc["cp"] == cap["cp"] and mc["cpk"] == cap["cpk"]
    assert mc["cpk"] <= mc["cp"]
    assert mc["ppm"] == pytest.approx(1e6 * mc["nHors"] / N, rel=1e-12)
    assert mc["quantiles"]["bas"] < mc["quantiles"]["mediane"] < mc["quantiles"]["haut"]


def test_tampon_memes_tirages_que_la_formule_directe():
    p = chargerExemple("ajustements_h7_h6_n7")
    p["maillons"][0]["sigma_reel"] = 0.004
    res = solveurChaine(p)
    rng = np.random.default_rng(5)
    J = np.zeros(1000)
    for i in range(len(res["loi"])):
        s = res["IT"][i] / (2 * res["k_sigma"]) if np.isnan(res["sigma_reel"][i]) else res["sigma_reel"][i]
        J += res["coef"][i] * (res["C_moy"][i] + s * rng.standard_normal(1000))
    assert np.array_equal(simulerMonteCarlo(res, 1000, 5)["J"], J + res["decalage"])
