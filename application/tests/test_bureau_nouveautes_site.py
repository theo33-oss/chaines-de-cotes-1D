"""Bureau : nouveautés reprises du site (réglages multiples, défaut géométrique lié, échelle du schéma, bloc plan)."""

import copy
import json
import os
import sys
from pathlib import Path

import pytest
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: F401 : à importer avant QApplication

os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import main as application  # noqa: E402
from chainecotes.bureau import editeur, state, widgets  # noqa: E402
from chainecotes.services import projet_io  # noqa: E402
from chainecotes.services.exemples import chargerExemple  # noqa: E402
from test_projet_plan import PLAN, _texte  # noqa: E402


@pytest.fixture
def fenetre(qtbot):
    state.v.clear()
    state.init()
    f = application.Fenetre()
    qtbot.addWidget(f)
    f.show()
    return f


def test_defaut_geometrique_ligne_liee():
    maillons = [{"nom": "Pièce A", "sens": "-", "cote": 10.0}, {"nom": "B", "sens": "+", "cote": 5.0}]
    m = editeur.maillonDefautPiece(maillons, 0, "cylindricite", 0.04, "-")
    assert m["nom"] == "Pièce A : cylindricité"
    assert (m["es"], m["ei"], m["loi"], m["sens"], m["cote"]) == (0.02, -0.02, "uniforme", "-", 0.0)
    assert "facteur" not in m and "levier" not in m
    maillons.insert(1, m)
    assert editeur.maillonDefautPiece(maillons, 0, "cylindricite", 0.04, "-")["nom"] == "Pièce A : cylindricité (2)"
    for t in ("circularite", "profil_ligne", "profil_surface"):
        assert editeur.maillonDefautPiece(maillons, 2, t, 0.1, "+")["geometrie"] == t


def test_ajout_sous_la_piece_choisie_et_liens_du_plan(fenetre):
    p = copy.deepcopy(chargerExemple("tableau_depart"))
    p["plan"] = {**copy.deepcopy(PLAN), "fleches": [{"de": "a", "vers": "b", "lien": 2, "coteEcrite": None}]}
    state.definirProbleme(p)
    cle = editeur.P + "geo."
    state.v.update({cle + "piece": 0, cle + "type": "planeite", cle + "valeur": 0.05, cle + "sens": "+"})
    n = len(state.probleme()["maillons"])
    editeur._ajouterGeometrie(cle)
    maillons = state.probleme()["maillons"]
    assert len(maillons) == n + 1 and maillons[1]["geometrie"] == "planeite"
    assert maillons[1]["nom"].endswith(" : planéité")
    assert state.probleme()["plan"]["fleches"][0]["lien"] == 3  # le lien suit son maillon


def test_suppression_ne_laisse_pas_de_lien_invalide(fenetre):
    p = copy.deepcopy(chargerExemple("tableau_depart"))
    p["plan"] = {**copy.deepcopy(PLAN), "fleches": [{"de": "a", "vers": "b", "lien": len(p["maillons"]) - 1, "coteEcrite": None}]}
    state.definirProbleme(p)
    state.v[editeur.CLE_SELECTION] = len(p["maillons"]) - 1
    editeur._supprimer()
    assert state.probleme()["plan"]["fleches"][0]["lien"] is None
    projet_io.importerProjet(projet_io.exporterProjet(state.probleme()))  # le fichier reste relisible


def test_plan_conserve_par_le_bureau():
    lu = projet_io.importerProjet(_texte(PLAN))
    assert json.loads(projet_io.exporterProjet(lu["probleme"], lu["revisions"]))["probleme"]["plan"] == PLAN


def test_repartition_plusieurs_reglages_et_pieces_modifiables(fenetre, qtbot):
    p = fenetre.pages["inverse"][1]
    fenetre.aller("inverse")
    c = state.probleme()["condition"]
    c["jmin"], c["jmax"] = 0.1, 0.4
    p.tout()
    libres = [i for i in range(len(state.probleme()["maillons"]))]
    state.v[p.cleReglages], state.v[p.cleModifiables] = libres[:1], libres[1:2]
    p._calculer()
    qtbot.wait(20)
    sortie = state.v["inv.resultat"]["sortie"]
    assert set(sortie["absorbeurs"]) == set(libres[:2])
    p._appliquer()
    assert state.probleme()["maillons"][libres[1]]["cote"] == sortie["maillons"][libres[1]]["cote"]


def test_echelle_du_schema(fenetre, qtbot):
    fenetre.aller("calcul")
    qtbot.wait(20)
    page = fenetre.pages["calcul"][1]
    bouton = next(b for b in page.findChildren(widgets.QPushButton) if b.text().startswith("Schéma : "))
    assert bouton.text() == "Schéma : à l'échelle"
    bouton.click()
    qtbot.waitUntil(lambda: state.v.get(widgets.CLE_ECHELLE) is False, timeout=3000)


def _importer(fenetre, mode):
    from chainecotes.bureau.pages import calcul

    p = copy.deepcopy(chargerExemple("tableau_depart"))
    p["plan"] = {**copy.deepcopy(PLAN), "fleches": [{"de": "a", "vers": "b", "lien": 1, "coteEcrite": None}]}
    state.definirProbleme(p)
    fenetre.aller("calcul")
    state.v["calc.import.texte"] = "Maillon;Sens;Cote nominale (mm);ES (mm);EI (mm);Loi\nA;+;40;0,02;-0,02;normale\nB;-;10;0,01;-0,01;normale\n"
    state.v["calc.import.mode"] = mode
    fenetre.pages["calcul"][1]._lireImport()
    assert state.v["calc.import.texte"] == ""  # l'import a abouti
    return state.probleme()


def test_import_qui_remplace_detache_les_liens_du_plan(fenetre):
    from chainecotes.bureau.pages import calcul

    p = _importer(fenetre, calcul.MODE_REMPLACER)
    assert len(p["maillons"]) == 2 and p["plan"]["fleches"][0]["lien"] is None
    projet_io.importerProjet(projet_io.exporterProjet(p))  # le fichier reste relisible


def test_import_qui_ajoute_garde_les_liens_du_plan(fenetre):
    from chainecotes.bureau.pages import calcul

    p = _importer(fenetre, calcul.MODE_AJOUTER)
    assert len(p["maillons"]) > 2 and p["plan"]["fleches"][0]["lien"] == 1
    projet_io.importerProjet(projet_io.exporterProjet(p))


def test_echelle_du_schema_sur_exemples_et_parcours(fenetre, qtbot):
    from PySide6.QtWidgets import QToolButton

    def boutons(page):
        return [b for b in page.findChildren(widgets.QPushButton) if b.text().startswith("Schéma : ")]

    fenetre.aller("parcours")
    parcours = fenetre.pages["parcours"][1]
    for _ in range(2):  # Départ -> Condition -> Maillons : l'étape qui montre le schéma
        next(x for x in parcours.findChildren(widgets.QPushButton) if x.text() == "Suivant").click()
        qtbot.wait(20)
    assert boutons(parcours)
    fenetre.aller("exemples")
    qtbot.wait(20)
    page = fenetre.pages["exemples"][1]
    tete = next(b for b in page.findChildren(QToolButton) if b.text().startswith("Schéma : "))
    tete.click()  # le schéma n'est bâti qu'à l'ouverture
    qtbot.waitUntil(lambda: bool(boutons(page)), timeout=3000)
    boutons(page)[0].click()
    qtbot.waitUntil(lambda: state.v.get(widgets.CLE_ECHELLE) is False, timeout=3000)
