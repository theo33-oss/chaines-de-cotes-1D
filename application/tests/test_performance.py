"""Temps de calcul : garde-fous contre une régression grossière (boucle en trop, cache perdu).

Budgets volontairement larges, au moins 3 à 5 fois la mesure sur un PC ordinaire (mesure en commentaire) : la CI est
plus lente et irrégulière.
"""

import time

import pytest

from chainecotes.core.chaine import solveurChaine
from chainecotes.core.montecarlo import simulerMonteCarlo
from chainecotes.services.calcul import apercuChaine, calculerChaine
from chainecotes.services.exemples import chargerExemple
from chainecotes.services.rapport_pdf import rapportPdf
from chainecotes.services.validation import dossierValidation


def _grande(n: int = 200) -> dict:
    return {
        "condition": {"nom": "J", "jmin": -5, "jmax": 5},
        "reglages": {},
        "maillons": [
            {"nom": str(i), "sens": "+" if i % 2 else "-", "cote": 10.0, "es": 0.01, "ei": -0.01} for i in range(n)
        ],
    }


def _duree(travail) -> float:
    debut = time.perf_counter()
    travail()
    return time.perf_counter() - debut


@pytest.mark.parametrize("travail,budget", [
    (lambda: solveurChaine(_grande()), 1),  # mesuré : 0,002 s
    (lambda: apercuChaine(_grande()), 1),  # 0,003 s
    (lambda: calculerChaine(_grande()), 8),  # 1,1 s (200 maillons, 200 000 tirages)
], ids=["solveur_200", "apercu_200", "calcul_200"])  # fmt: skip
def test_calcul_dans_le_budget(travail, budget):
    assert _duree(travail) < budget


def test_monte_carlo_dans_le_budget():
    res = solveurChaine(chargerExemple("tableau_depart"))
    assert _duree(lambda: simulerMonteCarlo(res, 200_000)) < 2  # 0,05 s


def test_dossier_et_rapport_dans_le_budget():
    p = chargerExemple("tableau_depart")
    bundle = calculerChaine(p)
    assert _duree(lambda: dossierValidation(p, bundle)) < 2  # 0,015 s
    assert _duree(lambda: rapportPdf(p, bundle, "2026-01-01")) < 8  # 0,4 s, polices comprises
