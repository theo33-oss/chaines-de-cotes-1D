"""ppm exacts quand des maillons sont en loi uniforme ou triangulaire : valeurs de référence et Monte-Carlo."""

import pytest

from chainecotes.core.chaine import ppmExact, solveurChaine
from chainecotes.core.montecarlo import simulerMonteCarlo
from chainecotes.services.calcul import calculerChaine
from chainecotes.services.exemples import chargerExemple


def _chaine(lois, jmin, jmax, tols=(0.1, 0.1)):
    maillons = [{"nom": "A", "sens": "+", "cote": 1.0, "es": tols[0], "ei": -tols[0], "loi": lois[0]}]
    maillons.append({"nom": "B", "sens": "-", "cote": 0.0001, "es": tols[1], "ei": -tols[1], "loi": lois[1]})
    return {
        "condition": {"nom": "J", "jmin": jmin, "jmax": jmax},
        "reglages": {"kSigma": 3, "tref": 20.0, "modeT": "uniforme", "tservice": 20.0},
        "maillons": maillons,
    }


def test_deux_uniformes_limites_sur_le_support_donnent_zero():
    """J est triangulaire sur [0,8 ; 1,2] : il ne peut pas sortir de [0,7 ; 1,3] (la formule normale dit 238 ppm)."""
    res = solveurChaine(_chaine(("uniforme", "uniforme"), 0.7, 1.3))
    assert ppmExact(res) == pytest.approx(0.0, abs=1e-6)


def test_deux_uniformes_queue_connue():
    """Somme de deux uniformes ±0,1 : P(J > 1 + 0,19) = (0,2 − 0,19)² / (2·0,2²) = 1,25 e-3 par côté."""
    res = solveurChaine(_chaine(("uniforme", "uniforme"), 0.81, 1.19))
    attendu = 2 * (0.01**2) / (2 * 0.2**2) * 1e6  # 2 côtés, ppm
    assert ppmExact(res) == pytest.approx(attendu, rel=0.02)


def test_tout_normal_renvoie_none():
    assert ppmExact(solveurChaine(_chaine(("normale", "normale"), 0.7, 1.3))) is None


def test_accord_avec_monte_carlo():
    """Chaîne mixte (normale + triangulaire + uniforme) : l'exact et 4·10⁶ tirages donnent le même taux."""
    p = chargerExemple("boitier_electronique")
    res = solveurChaine(p)
    exact = ppmExact(res)
    assert exact is not None and 0 < exact < 1000
    # on resserre les limites pour avoir assez de tirages hors limites : exact et simulation à ± 3 écarts types
    c = res["condition"]
    demi = (c["jmax"] - c["jmin"]) / 2
    p["condition"]["jmin"], p["condition"]["jmax"] = c["jmin"] + 0.4 * demi, c["jmax"] - 0.4 * demi
    res = solveurChaine(p)
    exact = ppmExact(res)
    mc = simulerMonteCarlo(res, 4_000_000, 1)
    sigma = (exact * 1e-6 * (1 - exact * 1e-6) / 4_000_000) ** 0.5 * 1e6
    assert abs(exact - mc["ppm"]) < 4 * sigma + 1.0, (exact, mc["ppm"])


def test_boitier_electronique_bien_en_dessous_de_la_formule_normale():
    b = calculerChaine(chargerExemple("boitier_electronique"), monteCarlo=False)
    assert b["ppmExact"] is not None
    assert b["ppmExact"] < b["verdicts"]["ppm"] / 5  # l'audit : 2,9 ppm exacts contre 114,7 par la formule normale


# Lot 2 : ppm exacts au chiffre près, références par formule fermée ou intégration numérique (scipy).

from scipy import integrate, stats

from chainecotes.core.chaine import ppmRetenu, verdicts


def _jeu(lois, tols, jmin, jmax):
    """J = A − B = 10 − 5 = 5 mm ; A ± tols[0] de loi lois[0], B ± tols[1] de loi lois[1]."""
    return {
        "condition": {"nom": "J", "jmin": jmin, "jmax": jmax},
        "reglages": {"kSigma": 3, "tref": 20.0, "modeT": "uniforme", "tservice": 20.0},
        "maillons": [{"nom": "A", "sens": "+", "cote": 10.0, "es": tols[0], "ei": -tols[0], "loi": lois[0]},
                     {"nom": "B", "sens": "-", "cote": 5.0, "es": tols[1], "ei": -tols[1], "loi": lois[1]}],
    }


@pytest.mark.parametrize("jmax", [5.05003, 5.0501, 5.099999])
def test_une_uniforme_part_de_cellule(jmax):
    """Preuve de l'audit (± 62,5 ppm) : J uniforme sur [4,9 ; 5,1] : P(J > x) = (5,1 − x) / 0,2 exactement.
    Avant : 249 812,5 ppm à 5,05003 au lieu de 249 850."""
    res = solveurChaine(_jeu(("uniforme", "normale"), (0.1, 0.0), None, jmax))
    assert ppmExact(res) == pytest.approx(1e6 * (5.1 - jmax) / 0.2, rel=1e-9)


@pytest.mark.parametrize("x", [0.19, 0.1999, 0.19999])
def test_deux_uniformes_queue_au_chiffre_pres(x):
    """Preuve de l'audit (− 37 % en queue) : P(J − 5 > x) = (0,2 − x)² / (2 · 0,2²) ; à x = 0,1999 : 0,125 ppm
    (avant 0,078)."""
    res = solveurChaine(_jeu(("uniforme", "uniforme"), (0.1, 0.1), None, 5 + x))
    assert ppmExact(res) == pytest.approx(1e6 * (0.2 - x) ** 2 / 0.08, rel=1e-6)


@pytest.mark.parametrize("tn,x", [(0.03, 0.13), (0.03, 0.16), (0.003, 0.103), (0.1, 0.12)])
def test_normale_plus_uniforme_formule_fermee(tn, x):
    """N(0, σ²) + U[−h ; h] : P(> x) = σ/(2h) · [G((h − x)/σ) − G((−h − x)/σ)], G(z) = z Φ(z) + φ(z)."""
    h, s = 0.1, tn / 3

    def G(z):
        return z * stats.norm.cdf(z) + stats.norm.pdf(z)

    attendu = 1e6 * s / (2 * h) * (G((h - x) / s) - G((-h - x) / s))
    res = solveurChaine(_jeu(("uniforme", "normale"), (h, tn), None, 5 + x))
    assert ppmExact(res) == pytest.approx(attendu, rel=1e-6)


@pytest.mark.parametrize("x", [0.1, 0.14])
def test_normale_plus_triangulaire_integration(x):
    """N(0, 0,01²) + triangulaire ± 0,1 : référence par intégration numérique de la densité triangulaire."""
    h, s = 0.1, 0.01
    attendu = 1e6 * integrate.quad(lambda t: (h - abs(t)) / h**2 * stats.norm.sf((x - t) / s), -h, h,
                                   points=[0.0], epsabs=1e-16, epsrel=1e-12, limit=500)[0]
    res = solveurChaine(_jeu(("triangulaire", "normale"), (h, 0.03), None, 5 + x))
    assert ppmExact(res) == pytest.approx(attendu, rel=1e-6)


def test_sigma_nul_hors_limites_un_million():
    """Preuve de l'audit : aucune tolérance, J = 5 hors de [5,1 ; 5,2] : tous les jeux sont hors tolérance (avant « — »)."""
    res = solveurChaine(_jeu(("normale", "normale"), (0.0, 0.0), 5.1, 5.2))
    assert verdicts(res)["ppm"] == 1e6 and ppmRetenu(res) == 1e6
    res = solveurChaine(_jeu(("normale", "normale"), (0.0, 0.0), 4.9, 5.2))
    assert verdicts(res)["ppm"] == 0.0


def test_ppm_retenu_selon_les_lois():
    """Deux uniformes ± 0,1, limites ± 0,2 : support [4,8 ; 5,2], 0 ppm ; la formule normale en donne 14 306."""
    res = solveurChaine(_jeu(("uniforme", "uniforme"), (0.1, 0.1), 4.8, 5.2))
    assert ppmRetenu(res) == 0.0 and verdicts(res)["ppm"] == pytest.approx(1e6 * 2 * stats.norm.sf(0.2 / res["CF_sigma"]))
    res = solveurChaine(_jeu(("normale", "normale"), (0.1, 0.1), 4.8, 5.2))
    assert ppmRetenu(res) == verdicts(res)["ppm"]
