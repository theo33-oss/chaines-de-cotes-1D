"""Quelques valeurs sûres : tables ISO 286 recoupées sur des tableaux publiés, calculs refaits à la main.

ISO 286 : écarts en µm relevés dans des tableaux publiés reprenant l'ISO 286-1:2010 et 286-2:2010 (roymech.co.uk,
cobanengineering.com, calculpro.fr, mechsheet.com, machiningdoctor.com). Chaîne et dilatation : chaque valeur
attendue est recalculée ici avec sa formule, sans le solveur.
"""

import math

import pytest

from chainecotes.core import iso286
from chainecotes.core.chaine import solveurChaine, verdicts
from chainecotes.core.donnees import chargerJson
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.materiaux import PERSONNALISE, alphaMateriau, listeMateriaux

REL = 1e-9

# désignation, écart supérieur, écart inférieur (µm)
ECARTS = [
    ("50 H7", 25, 0),
    ("25 g6", -7, -20),
    ("100 s6", 93, 71),
    ("25 K7", 6, -15),  # ES = -2 + Δ7 (8)
    ("25 P7", -14, -35),  # ES = -22 + Δ7 (8)
    ("8 CD7", 71, 56),
    ("2 K9", 0, -25),  # K au-dessus de IT8 : jusqu'à 3 mm seulement
    ("25 JS7", 10.5, -10.5),  # IT7 = 21 : ± IT/2 sans arrondi (ISO 286-1:2010)
    ("25 js7", 10.5, -10.5),
    ("300 M6", -9, -41),  # exception de la norme (le calcul général donnerait -11 / -43)
    ("330 J6", 29, -7),
    ("300 r6", 130, 98),
    ("210 x6", 414, 385),
    ("330 t6", 304, 268),
    ("600 K7", 0, -70),  # au-delà de 500 mm : pas de correction Δ
    ("600 M7", -26, -96),
    ("600 N7", -44, -114),
    ("600 P7", -78, -148),
    ("700 P7", -88, -168),
]


@pytest.mark.parametrize("designation, sup, inf", ECARTS)
def test_ecarts_publies(designation, sup, inf):
    r = iso286.lireDesignation(designation)
    assert (r["es"] * 1000, r["ei"] * 1000) == pytest.approx((sup, inf), abs=1e-9)


@pytest.mark.parametrize(
    "designation",
    ["50 CD7", "50 EF7", "50 FG7", "11 CD7", "14 V7", "600 V7", "600 X7", "18 Y7", "600 Y7", "600 Z7", "600 ZA7",
     "600 ZB7", "600 ZC7", "50 K9", "600 K9", "50 cd7", "600 x7", "24 T7"],  # fmt: skip
)
def test_positions_inexistantes_refusees(designation):
    with pytest.raises(ErreurChaine):
        iso286.lireDesignation(designation)


def test_alesages_absents_comme_les_arbres():
    """De A à H et de P à ZC, un alésage existe là où l'arbre existe, avec l'écart fondamental opposé."""
    t = chargerJson("iso286.json")
    lettres = ("A", "B", "C", "CD", "D", "E", "EF", "F", "FG", "G", "H",
               "P", "R", "S", "T", "U", "V", "X", "Y", "Z", "ZA", "ZB", "ZC")  # fmt: skip
    for lettre in lettres:
        oppose = [None if v is None else -v for v in t["arbre"][lettre.lower()]]
        assert t["alesage"][lettre] == oppose, lettre


def test_js_arrondi_de_1988_sur_demande():
    """arrondiJs=True : IT7 = 21 µm ramené à 20, soit ± 10 µm ; sans lui, ± 10,5 µm et un avertissement."""
    exact = iso286.lireDesignation("25 js7")
    ancien = iso286.lireDesignation("25 js7", arrondiJs=True)
    assert (ancien["es"], ancien["ei"]) == pytest.approx((0.010, -0.010), abs=1e-12)
    assert "1988" in exact["avertissement"] and ancien["avertissement"] == ""
    assert iso286.lireDesignation("40 js7")["avertissement"]  # IT7 = 25
    assert iso286.lireDesignation("50 js6")["avertissement"] == ""  # qualité 6 : jamais d'arrondi


def _maillon(nom, sens, cote, es=None, ei=None, iso=None, alpha=None, tservice=20.0):
    return {"nom": nom, "sens": sens, "cote": cote, "iso": iso, "es": es, "ei": ei, "loi": "normale",
            "materiau": None, "alpha": alpha, "tservice": tservice}  # fmt: skip


def _probleme(maillons, tservice=20.0, jmin=None, jmax=None):
    return {
        "condition": {"nom": "Jeu J", "jmin": jmin, "jmax": jmax},
        "reglages": {"kSigma": 3, "tref": 20.0, "modeT": "uniforme", "tservice": tservice},
        "maillons": maillons,
    }


def test_chaine_iso_et_capabilite():
    """J = 50 H7 − 30 h7 − 19,9 ± 0,05, limites 0,08 à 0,17 mm.

    H7 sur 50 : 0 / +0,025 ; h7 sur 30 : −0,021 / 0 ; σ = √(Σ IT²) / 6 ; Cp = (Jmax − Jmin) / 6σ ;
    Cpk = min(μ − Jmin, Jmax − μ) / 3σ ; ppm = 10⁶ [Φ((Jmin − μ)/σ) + 1 − Φ((Jmax − μ)/σ)].
    """
    res = solveurChaine(
        _probleme(
            [
                _maillon("Alésage", "+", 50.0, iso="H7"),
                _maillon("Arbre", "-", 30.0, iso="h7"),
                _maillon("Entretoise", "-", 19.9, 0.05, -0.05),
            ],
            jmin=0.08,
            jmax=0.17,
        )
    )
    mu = (50 + 0.025 / 2) - (30 - 0.021 / 2) - 19.9  # 0,123
    sigma = math.sqrt(0.025**2 + 0.021**2 + 0.1**2) / 6
    assert res["CF_nom"] == pytest.approx(0.1, rel=REL)
    assert res["CF_moy"] == pytest.approx(mu, rel=REL)
    assert res["CF_min"] == pytest.approx(50 - 30 - 19.95, rel=REL)
    assert res["CF_max"] == pytest.approx(50.025 - 29.979 - 19.85, rel=REL)
    assert res["CF_sigma"] == pytest.approx(sigma, rel=REL)
    v = verdicts(res)
    assert v["cp"] == pytest.approx((0.17 - 0.08) / (6 * sigma), rel=REL)
    assert v["cpk"] == pytest.approx(min(mu - 0.08, 0.17 - mu) / (3 * sigma), rel=REL)
    bas = 0.5 * math.erfc((mu - 0.08) / sigma / math.sqrt(2))
    haut = 0.5 * math.erfc((0.17 - mu) / sigma / math.sqrt(2))
    assert v["ppm"] == pytest.approx(1e6 * (bas + haut), rel=REL)


def test_dilatation_aluminium_acier():
    """De 20 à 120 °C : ΔJ = (100 × 23,6e-6 − 99,9 × 11,5e-6) × 100 = 0,236 − 0,114885 = 0,121115 mm."""
    res = solveurChaine(
        _probleme(
            [
                _maillon("Carter alu", "+", 100.0, 0.0, 0.0, alpha=23.6, tservice=120.0),
                _maillon("Arbre acier", "-", 99.9, 0.0, 0.0, alpha=11.5, tservice=120.0),
            ],
            tservice=120.0,
        )
    )
    assert res["dJ_th"] == pytest.approx(0.121115, rel=REL)
    assert res["CF_moy"] == pytest.approx(0.1 + 0.121115, rel=REL)
    assert res["CF_moy_ref"] == pytest.approx(0.1, rel=REL)


def test_alpha_des_materiaux():
    """α à Tref = valeur du tableau ; sans courbe, α constant ; α moyen entre 100 et 200 °C déduit de ceux depuis 20 °C."""
    for m in listeMateriaux():
        nom, a0 = m["nom"], m["alpha"]
        if nom == PERSONNALISE:
            assert math.isnan(alphaMateriau(nom, 100.0)["alpha"])
            continue
        assert alphaMateriau(nom, 20.0)["alpha"] == pytest.approx(a0, rel=REL), nom
        a100, a200 = alphaMateriau(nom, 100.0)["alpha"], alphaMateriau(nom, 200.0)["alpha"]
        # ΔL(100→200) = ΔL(20→200) − ΔL(20→100), rapporté à 100 K
        assert alphaMateriau(nom, 200.0, 100.0)["alpha"] == pytest.approx((180 * a200 - 80 * a100) / 100, rel=REL), nom
        if len(m["courbe"]) == 0 or (m["recale"] and m["courbe"][:, 0].max() >= 100):
            assert a100 == pytest.approx(a0, rel=REL), nom  # courbe recalée : α moyen 20-100 °C = α du tableau


def test_alpha_aluminium_1050a():
    """Valeur de référence des recueils : 23,6e-6 1/K entre 20 et 100 °C."""
    assert alphaMateriau("Aluminium 1050A", 100.0)["alpha"] == pytest.approx(23.6e-6, rel=0.01)
