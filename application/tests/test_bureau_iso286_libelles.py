"""Page « Tables ISO 286 » : libellés de js/JS (± IT/2 pour l'édition 2010, arrondi permis par celle de 1988)."""

import pytest
from PySide6.QtWidgets import QLabel

import main as application
from chainecotes.bureau import state


@pytest.fixture
def fenetre(qtbot):
    state.v.clear()
    state.init()
    f = application.Fenetre()
    qtbot.addWidget(f)
    f.show()
    return f


def _ecrits(f, qtbot, designation: str) -> str:
    state.v["iso286.mode"] = "Désignation"
    state.v["iso286.designation"] = designation
    f.aller("iso286")
    page = f.pages["iso286"][1]
    qtbot.wait(20)
    return "\n".join(w.text() for w in page.findChildren(QLabel))


def test_js7_impair(fenetre, qtbot):
    """10 js7 : IT7 = 15 µm, donc ± 0,0075 mm (ISO 286-1:2010) ; ± 0,007 mm est l'arrondi de 1988."""
    t = _ecrits(fenetre, qtbot, "10 js7")
    exacte = t.index("Valeur ISO 286-1:2010, ± IT/2 (utilisée par le calcul de la chaîne)")
    arrondie = t.index("Valeur arrondie, permise par l'édition de 1988")
    assert exacte < arrondie
    assert "0,0075" in t and "0,007" in t
    assert "normalisée" not in t and "MATLAB" not in t


def test_sans_ecart_entre_editions(fenetre, qtbot):
    t = _ecrits(fenetre, qtbot, "50 H7")
    assert "50 H7 : valeur ISO 286-1:2010" in t
    assert "1988, annulée" in t  # règle de lecture de js/JS
    assert "normalisée" not in t and "MATLAB" not in t
