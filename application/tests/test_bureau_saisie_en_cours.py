"""La valeur encore en cours de saisie (case ou champ non validé) est prise en compte par F5, Ctrl+S et la fermeture."""

import copy

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QLineEdit

import main as application
from chainecotes.bureau import state, tache, widgets
from chainecotes.bureau.pages import calcul as page_calcul
from chainecotes.services import projet_io
from chainecotes.services.cartouche import empreinte
from chainecotes.services.exemples import chargerExemple


def _activer(f, qtbot) -> None:
    """La fenêtre doit être active pour recevoir le clavier ; à refaire si une page a recréé la fenêtre."""
    f.activateWindow()
    qtbot.waitUntil(f.isActiveWindow)


@pytest.fixture
def fenetre(qtbot, tmp_path, monkeypatch):
    state.v.clear()
    state.init()
    f = application.Fenetre()
    qtbot.addWidget(f)
    f.show()
    state.definirProbleme(chargerExemple("tableau_depart"))
    state.nouvelleEtude(str(tmp_path / "etude.json"))  # étude « propre » : rien à enregistrer au départ
    f.aller("calcul")
    f._surveiller()  # la fenêtre prend acte de cette étude : son historique part d'ici
    qtbot.wait(20)
    _activer(f, qtbot)
    return f


def _taperDansCase(f, qtbot) -> float:
    """Tape 99 dans la cote du premier maillon sans valider ; renvoie la valeur attendue."""
    table = f.pages["calcul"][1].findChild(widgets.TableauEditable)
    j = next(j for j, c in enumerate(table.colonnes) if c.cle == "cote")
    _activer(f, qtbot)
    table.setFocus()
    table.setCurrentCell(0, j)
    table.editItem(table.item(0, j))
    editeur = QApplication.focusWidget()
    assert isinstance(editeur, QLineEdit)
    editeur.selectAll()
    qtbot.keyClicks(editeur, "99")
    return 99.0


def _taperDansChamp(f, qtbot) -> float:
    """Tape 0,333 dans le champ Jmin sans valider ; renvoie la valeur attendue."""
    jmin = state.probleme()["condition"].get("jmin")
    page = f.pages["calcul"][1]
    champ = next(c for c in page.findChildren(widgets.ChampNombre) if c.isVisible() and c.valeur == jmin)
    _activer(f, qtbot)
    champ.setFocus()
    champ.selectAll()
    qtbot.keyClicks(champ, "0,333")
    return 0.333


def _lue(probleme: dict, ou: str) -> float:
    return probleme["maillons"][0]["cote"] if ou == "case" else probleme["condition"]["jmin"]


SAISIES = {"case": _taperDansCase, "champ": _taperDansChamp}


@pytest.mark.parametrize("ou", SAISIES)
def test_f5_calcule_avec_la_valeur_tapee(fenetre, qtbot, monkeypatch, ou):
    recus = []
    vrai = page_calcul.calculerChaine

    def espion(probleme, **k):
        recus.append(copy.deepcopy(probleme))
        return vrai(probleme, **k)

    monkeypatch.setattr(page_calcul, "calculerChaine", espion)
    attendu = SAISIES[ou](fenetre, qtbot)
    qtbot.keyClick(QApplication.focusWidget(), Qt.Key.Key_F5)
    qtbot.waitUntil(lambda: bool(recus) and not tache.occupe(), timeout=120000)
    assert _lue(recus[0], ou) == pytest.approx(attendu)


@pytest.mark.parametrize("ou", SAISIES)
def test_ctrl_s_enregistre_la_valeur_tapee(fenetre, qtbot, ou):
    attendu = SAISIES[ou](fenetre, qtbot)
    qtbot.keyClick(QApplication.focusWidget(), Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
    with open(state.chemin(), encoding="utf-8-sig") as fichier:
        ecrit = projet_io.importerProjet(fichier.read())["probleme"]
    assert _lue(ecrit, ou) == pytest.approx(attendu)
    qtbot.wait(20)
    assert not state.modifiee()


@pytest.mark.parametrize("ou", SAISIES)
def test_fermer_demande_avant_de_perdre_la_valeur(fenetre, qtbot, monkeypatch, ou):
    questions = []
    monkeypatch.setattr(application, "_demander", lambda parent: questions.append(1) or "annuler")
    attendu = SAISIES[ou](fenetre, qtbot)
    assert fenetre.close() is False
    assert questions == [1]
    assert _lue(state.probleme(), ou) == pytest.approx(attendu)


@pytest.mark.parametrize("accepte", [True, False])
def test_ctrl_s_sur_une_etude_validee_demande_a_deverrouiller(fenetre, qtbot, monkeypatch, accepte):
    p = state.probleme()
    p["cartouche"] = (p.get("cartouche") or {}) | {"statut": "Validé", "empreinte": empreinte(p)}
    fenetre._surveiller()
    avant = p["maillons"][0]["cote"]
    questions = []
    monkeypatch.setattr(application, "_demanderDeverrouiller", lambda parent: questions.append(1) or accepte)
    fenetre.pages["calcul"][1].afficher()
    qtbot.wait(20)
    attendu = _taperDansCase(fenetre, qtbot)
    assert fenetre.enregistrer()
    with open(state.chemin(), encoding="utf-8-sig") as fichier:
        ecrit = projet_io.importerProjet(fichier.read())["probleme"]
    assert questions == [1]
    assert ecrit["maillons"][0]["cote"] == (attendu if accepte else avant)
    assert ecrit["cartouche"]["statut"] == ("Brouillon" if accepte else "Validé")


@pytest.mark.parametrize("geste", ["enregistrerSous", "ouvrir", "annuler"])
def test_les_autres_gestes_prennent_la_saisie(fenetre, qtbot, monkeypatch, tmp_path, geste):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "copie.json"), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: ("", ""))
    avant = state.probleme()["maillons"][0]["cote"]
    attendu = _taperDansCase(fenetre, qtbot)
    getattr(fenetre, geste)()
    # annuler défait la saisie, une fois celle-ci prise en compte
    assert state.probleme()["maillons"][0]["cote"] == (avant if geste == "annuler" else attendu)
    if geste == "annuler":
        fenetre.retablir()
        assert state.probleme()["maillons"][0]["cote"] == attendu
