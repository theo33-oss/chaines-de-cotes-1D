"""Lot 22 : entrées limites (angle, résidu de cosinus, valeurs énormes, blocs qui ne sont pas des dictionnaires)."""

import pytest

from chainecotes.core.chaine import solveurChaine
from chainecotes.core.errors import ErreurChaine
from chainecotes.services.controles import controlerProbleme


def _probleme(**maillon):
    return {
        "condition": {"jmin": 0.0, "jmax": 1.0},
        "maillons": [
            {"nom": "A", "sens": "+", "cote": 10.5, "es": 0.1, "ei": -0.1},
            {"nom": "B", "sens": "-", "cote": 10.0, "es": 0.1, "ei": -0.1, **maillon},
        ],
    }


@pytest.mark.parametrize("angle", [90, -90, 120, -180])
def test_angle_de_90_degres_ou_plus_refuse(angle):
    with pytest.raises(ErreurChaine, match="angle"):
        solveurChaine(_probleme(angle=angle))


def test_residu_de_cosinus_mis_a_zero():
    res = solveurChaine(_probleme(angle=89.99999999999))
    assert res["coef"][1] == 0 and res["proj"][1] == 0


@pytest.mark.parametrize("champ", ["cote", "es", "ei", "sigma_reel", "moyenne_reelle", "facteur"])
def test_maillon_au_dela_de_la_borne_refuse(champ):
    with pytest.raises(ErreurChaine, match="1 000 000"):
        solveurChaine(_probleme(**{champ: -2e6 if champ == "ei" else 2e6}))


def test_cote_condition_au_dela_de_la_borne_refusee():
    with pytest.raises(ErreurChaine, match="1 000 000"):
        solveurChaine({**_probleme(), "condition": {"jmin": 0.0, "jmax": 1e300}})


@pytest.mark.parametrize(
    "blocs",
    [{"reglages": "abc"}, {"reglages": [1, 2]}, {"condition": "abc"}, {"condition": 5}, {"maillons": ["abc", "def"]}],
)
def test_bloc_qui_n_est_pas_un_dictionnaire(blocs):
    p = {**_probleme(), **blocs}
    with pytest.raises(ErreurChaine, match="dictionnaire"):
        solveurChaine(p)
    assert any(c["niveau"] == "erreur" for c in controlerProbleme(p))
