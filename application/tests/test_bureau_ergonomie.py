"""Ergonomie du bureau : collage, refus signalés, annulation, touches de tableau, focus, fichiers récents, ouverture."""

import copy
from unittest import mock

import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QLineEdit, QScrollArea

import main as application
from chainecotes.bureau import editeur, state, widgets
from chainecotes.services import projet_io
from chainecotes.bureau.libre_modele import ModeleLibre
from chainecotes.services.exemples import chargerExemple

CTRL = Qt.KeyboardModifier.ControlModifier


def _etude_en_attente():
    """Étude dont un maillon est dessiné sans étalonnage (cote en attente), les autres saisis."""
    p = chargerExemple("tableau_depart")
    for x in p["maillons"]:
        x.update(es=0.1, ei=-0.1)
    m = ModeleLibre(p)
    a, b = m.creerPoint(100, 300), m.creerPoint(400, 300)
    m.finirMaillon(a["id"], b["id"])
    return p, p["maillons"][-1]


def _activer(f, qtbot) -> None:
    f.activateWindow()
    qtbot.waitUntil(f.isActiveWindow)


@pytest.fixture
def fenetre(qtbot, tmp_path):
    state.v.clear()
    state.init()
    f = application.Fenetre()
    qtbot.addWidget(f)
    f.show()
    state.definirProbleme(chargerExemple("tableau_depart"))
    state.nouvelleEtude(str(tmp_path / "etude.json"))
    f.aller("calcul")
    f._surveiller()
    qtbot.wait(20)
    _activer(f, qtbot)
    return f


def _table(f) -> widgets.TableauEditable:
    return f.pages["calcul"][1].findChild(widgets.TableauEditable)


def _colonne(table, cle: str) -> int:
    return next(j for j, c in enumerate(table.colonnes) if c.cle == cle)


def _message(f) -> str:
    t = getattr(f, "_messageFlottant", None)
    return t.text() if t is not None else ""


def _fichierEtude(chemin, nom: str) -> str:
    p = chargerExemple("tableau_depart")
    p["condition"]["nom"] = nom
    chemin.write_text(projet_io.exporterProjet(p, []), encoding="utf-8")
    return str(chemin)


def test_ctrl_v_colle_un_bloc_en_une_seule_annulation(fenetre, qtbot):
    table = _table(fenetre)
    avant = copy.deepcopy(state.probleme())
    table.setFocus()
    table.setCurrentCell(0, _colonne(table, "nom"))
    QApplication.clipboard().setText("Alpha\t+\t12,5\r\nBeta\t-\t1 234,5\r\n")
    qtbot.keyClick(table, Qt.Key.Key_V, CTRL)
    qtbot.wait(600)
    m = state.probleme()["maillons"]
    assert [m[0]["nom"], m[0]["sens"], m[0]["cote"]] == ["Alpha", "+", 12.5]
    assert [m[1]["nom"], m[1]["sens"], m[1]["cote"]] == ["Beta", "-", 1234.5]
    fenetre.annuler()
    assert state.probleme() == avant


@pytest.mark.parametrize("cle,texte,attendu", [("cote", "0,1 mm", "0,1 mm"), ("cote", "-5", "-5")])
def test_case_refusee_le_dit(fenetre, qtbot, cle, texte, attendu):
    table = _table(fenetre)
    avant = state.probleme()["maillons"][0][cle]
    table.item(0, _colonne(table, cle)).setText(texte)
    qtbot.wait(20)
    assert state.probleme()["maillons"][0][cle] == avant
    assert attendu in _message(fenetre)


def test_ctrl_v_dans_les_revisions_affiche_le_bloc(fenetre, qtbot):
    recus = []
    table = widgets.TableauEditable([widgets.Colonne("a", "A")], lambda *x: None, surBloc=recus.append)
    table.setParent(fenetre)
    table.charger([{}])
    table.setCurrentCell(0, 0)
    QApplication.clipboard().setText("x\ny")
    qtbot.keyClick(table, Qt.Key.Key_V, CTRL)
    qtbot.waitUntil(lambda: bool(recus))  # le bloc est envoyé en différé
    assert recus == [[(0, "a", "x")]] and "1 ligne(s) en trop" in _message(fenetre)


def test_champ_refuse_ou_borne_le_dit(fenetre, qtbot):
    champ = widgets.ChampNombre(1.0, 2, 0.0, 5.0, False, lambda x: None)
    champ.setParent(fenetre)
    champ.setText("0,1 mm")
    champ.editingFinished.emit()
    assert "0,1 mm" in _message(fenetre) and champ.text() == "1,00"
    champ.setText("9")
    champ.editingFinished.emit()
    assert "5,00" in _message(fenetre) and champ.text() == "5,00"


def test_ctrl_z_garde_la_position(fenetre, qtbot):
    fenetre.resize(1000, 500)
    state.probleme()["maillons"][0]["cote"] += 1
    fenetre._surveiller()
    page = fenetre.pages["calcul"][1]
    page.tout()
    aire = page.volets.zones[0]  # la saisie : la plus longue des deux colonnes, désignée et non devinée
    barre = aire.verticalScrollBar()

    def enPlace() -> bool:  # la mise en page se fait en plusieurs passes, pas en un temps fixé d'avance
        contenu = aire.widget()
        return barre.maximum() > 100 and contenu.height() == max(contenu.sizeHint().height(), aire.viewport().height())

    qtbot.waitUntil(enPlace)
    barre.setValue(100)
    fenetre.annuler()
    qtbot.wait(100)
    assert barre.value() == 100


def test_ctrl_z_depuis_un_champ_valide_annule_l_etude(fenetre, qtbot):
    avant = state.probleme()["condition"].get("jmin")
    page = fenetre.pages["calcul"][1]
    champ = next(c for c in page.findChildren(widgets.ChampNombre) if c.isVisible() and c.valeur == avant)
    champ.setFocus()
    champ.selectAll()
    qtbot.keyClicks(champ, "0,333")
    qtbot.keyClick(champ, Qt.Key.Key_Return)
    qtbot.wait(600)
    assert state.probleme()["condition"]["jmin"] == pytest.approx(0.333)
    assert QApplication.focusWidget() is champ
    qtbot.keyClick(champ, Qt.Key.Key_Z, CTRL)
    qtbot.wait(50)
    assert state.probleme()["condition"].get("jmin") == avant


def test_entree_descend_et_suppr_efface(fenetre, qtbot):
    table = _table(fenetre)
    j = _colonne(table, "cote")
    table.setFocus()
    table.setCurrentCell(0, j)
    qtbot.keyClick(table, Qt.Key.Key_Return)
    assert table.currentRow() == 1
    table.editItem(table.item(1, j))
    champ = QApplication.focusWidget()
    assert isinstance(champ, QLineEdit)
    champ.selectAll()
    qtbot.keyClicks(champ, "7")
    qtbot.keyClick(champ, Qt.Key.Key_Return)
    # la case est validée en file d'attente, puis surChange en différé : on attend l'effet, pas une durée
    qtbot.waitUntil(lambda: state.probleme()["maillons"][1]["cote"] == 7.0)
    assert table.currentRow() == 2
    table.setCurrentCell(0, _colonne(table, "nom"))
    qtbot.keyClick(table, Qt.Key.Key_Delete)
    qtbot.waitUntil(lambda: state.probleme()["maillons"][0]["nom"] == "")


def test_apres_ajouter_le_focus_est_sur_la_nouvelle_ligne(fenetre, qtbot):
    page = fenetre.pages["calcul"][1]
    state.v[editeur.CLE_SELECTION] = 0
    next(b for b in page.findChildren(application.QPushButton) if b.text() == "Ajouter").click()
    qtbot.wait(100)
    table = _table(fenetre)
    assert QApplication.focusWidget() is table and table.currentRow() == 1


def test_fichiers_recents_et_dossier_memorise(fenetre, qtbot, monkeypatch, tmp_path):
    a = _fichierEtude(tmp_path / "a.json", "A")
    b = _fichierEtude(tmp_path / "b.json", "B")
    departs = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *x: departs.append(x[2]) or (a, ""))
    fenetre.ouvrir()
    assert fenetre.ouvrirChemin(b)
    assert [x for x in fenetre.recents][:2] == [b, a]
    fenetre._remplirRecents()
    fenetre.menuRecents.actions()[1].trigger()
    qtbot.wait(20)
    assert state.probleme()["condition"]["nom"] == "A" and fenetre.recents[0] == a
    fenetre.ouvrir()
    assert departs[-1] == str(tmp_path)


def test_glisser_deposer_ouvre_l_etude(fenetre, qtbot, tmp_path):
    a = _fichierEtude(tmp_path / "a.json", "Déposée")
    donnees = QMimeData()
    donnees.setUrls([QUrl.fromLocalFile(a)])
    evenement = QDropEvent(QPoint(5, 5), Qt.DropAction.CopyAction, donnees, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier)  # fmt: skip
    assert fenetre.acceptDrops()
    fenetre.dropEvent(evenement)
    qtbot.wait(50)
    assert state.probleme()["condition"]["nom"] == "Déposée"


def test_argument_ouvre_sans_ecraser_la_reprise(fenetre, qtbot, monkeypatch, tmp_path):
    a = _fichierEtude(tmp_path / "a.json", "Argument")
    assert application.fichierEnArgument(["main.py", a]) == a
    assert application.fichierEnArgument(["main.py", "--verifier", a]) is None
    reprise = tmp_path / "derniere_etude.json"
    _fichierEtude(reprise, "Reprise")
    fenetre.fichierReprise = reprise
    monkeypatch.setattr(application, "_demander", lambda parent: "annuler")
    fenetre.demarrer(a)
    assert state.probleme()["condition"]["nom"] == "Reprise" and reprise.exists()


@pytest.mark.parametrize("nom", ["inverse", "optimisation"])
def test_optimiser_et_comparer_refusent_sans_cote(fenetre, qtbot, nom):
    p, ligne = _etude_en_attente()
    p["condition"].update(jmin=0.05, jmax=0.5)
    state.definirProbleme(p)
    fenetre.aller(nom)
    page = fenetre.pages[nom][1]
    if nom == "optimisation":
        state.v["opt.scen.source"] = "Exemple de la bibliothèque"
        page.scenG.rafraichir()
    with mock.patch("chainecotes.bureau.tache.lancer") as lancer, mock.patch(
        "chainecotes.bureau.pages.inverse.repartir"
    ) as repartir:
        page._calculer()
        qtbot.wait(20)
        assert not lancer.called and not repartir.called
        textes = [w.text() for w in page.findChildren(QLabel)]
        assert any("Calcul impossible" in t and ligne["nom"] in t for t in textes)


def test_comparer_des_fichiers_ecarte_celui_sans_cote(fenetre, qtbot):
    p, ligne = _etude_en_attente()
    state.v["opt.onglet"] = "Comparer des fichiers"
    fenetre.aller("optimisation")
    page = fenetre.pages["optimisation"][1]
    state.v["opt.fich.depot"] = [("attente.json", projet_io.exporterProjet(p, []).encode("utf-8"))]
    recus = []
    with mock.patch("chainecotes.bureau.tache.lancer", lambda travail, fini, echec: recus.append(fini)):
        page._comparer()
    recus[0]({"lignes": [], "erreurs": []})
    erreurs = state.v["opt.fich.resultat"]["erreurs"]
    assert erreurs[0]["fichier"] == "attente.json" and ligne["nom"] in erreurs[0]["message"]
