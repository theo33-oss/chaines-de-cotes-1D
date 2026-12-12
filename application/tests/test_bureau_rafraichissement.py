"""Lot 16 : à la saisie, seul ce qui suit la saisie est redessiné (verdict, schéma, bandeau « périmé »).

Les onglets de résultats, leur défilement et la vue du schéma restent ; le résultat affiché n'est jamais périmé sans
le dire ; F5 calcule bien la saisie ; une page statique n'est pas rebâtie à chaque visite.
"""

from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: F401 : à importer avant QApplication

import pytest
from PySide6.QtWidgets import QLabel, QScrollArea, QTabWidget

import main as application
from chainecotes.bureau import state, tache, widgets
from chainecotes.plots._common import fr
from chainecotes.services.calcul import apercuChaine
from chainecotes.services.exemples import chargerExemple

PERIME = "Le problème a changé depuis le dernier calcul"


@pytest.fixture
def fenetre(qtbot, tmp_path):
    state.v.clear()
    state.init()
    f = application.Fenetre()
    qtbot.addWidget(f)
    f.resize(1400, 800)
    f.show()
    state.definirProbleme(chargerExemple("tableau_depart"))
    state.nouvelleEtude(str(tmp_path / "etude.json"))
    f.aller("calcul")
    f._surveiller()
    qtbot.wait(20)
    return f


def _calculer(f, qtbot) -> None:
    f.calculer()
    qtbot.waitUntil(lambda: not tache.occupe(), timeout=120000)
    qtbot.wait(50)


def _textes(w) -> list[str]:
    return [lab.text() for lab in w.findChildren(QLabel)]


def _perime(page) -> bool:
    return any(PERIME in t for t in _textes(page.droite))


def _changerCote(f, qtbot, valeur: float) -> None:
    table = f.pages["calcul"][1].findChild(widgets.TableauEditable)
    j = next(j for j, c in enumerate(table.colonnes) if c.cle == "cote")
    table.item(0, j).setText(fr(valeur))
    qtbot.waitUntil(lambda: state.probleme()["maillons"][0]["cote"] == pytest.approx(valeur))
    qtbot.wait(20)


def test_saisie_garde_onglets_defilement_et_schema(fenetre, qtbot):
    page = fenetre.pages["calcul"][1]
    _calculer(fenetre, qtbot)
    onglets = page.droite.findChild(QTabWidget)
    aire = onglets.currentWidget()
    assert isinstance(aire, QScrollArea)
    barre = aire.verticalScrollBar()
    assert barre.maximum() > 0, "l'onglet doit défiler pour que le test ait un sens"
    barre.setValue(min(237, barre.maximum()))
    defilement = barre.value()
    vue = next(v for v in page.droite.findChildren(widgets.VueFigure) if v.cle == "schema")
    assert not _perime(page)

    nouvelle = state.probleme()["maillons"][0]["cote"] + 0.5
    _changerCote(fenetre, qtbot, nouvelle)
    qtbot.waitUntil(lambda: _perime(page))  # le résultat n'est plus celui de la saisie : c'est dit

    assert page.droite.findChild(QTabWidget) is onglets  # onglets non reconstruits
    assert barre.value() == defilement  # défilement conservé
    assert next(v for v in page.droite.findChildren(widgets.VueFigure) if v.cle == "schema") is vue  # schéma gardé
    jeuMin = apercuChaine(state.probleme())["verdicts"]["pireCas"]["min"]
    assert any(t == f"{fr(jeuMin)} mm" for t in _textes(page.droite))  # verdict de la nouvelle saisie


def test_f5_apres_saisie_donne_un_resultat_a_jour(fenetre, qtbot):
    page = fenetre.pages["calcul"][1]
    _calculer(fenetre, qtbot)
    onglets = page.droite.findChild(QTabWidget)
    nouvelle = state.probleme()["maillons"][0]["cote"] + 0.25
    _changerCote(fenetre, qtbot, nouvelle)
    page.maj()  # dessin encore en attente : F5 le fait d'abord
    _calculer(fenetre, qtbot)
    assert not page._minuteur.isActive()
    assert state.resultat()["probleme"]["maillons"][0]["cote"] == pytest.approx(nouvelle)
    assert not _perime(page)
    assert page.droite.findChild(QTabWidget) is not onglets  # nouveau calcul : onglets refaits


def test_saisie_sans_calcul_met_a_jour_le_verdict(fenetre, qtbot):
    page = fenetre.pages["calcul"][1]
    nouvelle = state.probleme()["maillons"][0]["cote"] + 0.5
    _changerCote(fenetre, qtbot, nouvelle)
    jeuMin = apercuChaine(state.probleme())["verdicts"]["pireCas"]["min"]
    qtbot.waitUntil(lambda: any(t == f"{fr(jeuMin)} mm" for t in _textes(page.droite)))
    assert page.droite.findChild(QTabWidget) is None


def test_page_statique_pas_rebatie_sauf_changement_d_apparence(fenetre, qtbot):
    fenetre.aller("materiaux")
    page = fenetre.pages["materiaux"][1]
    premier = page.findChildren(QLabel)[0]
    fenetre.aller("calcul")
    fenetre.aller("materiaux")
    assert page.findChildren(QLabel)[0] is premier  # même visite, même page
    fenetre.basculerTheme()
    try:
        assert premier not in page.findChildren(QLabel)  # thème changé : la page est redessinée
    finally:
        fenetre.basculerTheme()
