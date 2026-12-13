"""Lot 21 : révisions, enregistrement relu avant écriture, liens pièce -> maillon, dossiers temporaires."""

import copy
import json
import os
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QMessageBox, QPushButton

import main as application
from chainecotes.bureau import etude, state, widgets
from chainecotes.bureau.pages import mecanisme
from chainecotes.services.exemples import chargerExemple
from chainecotes.services.mecanisme import exporterMecanisme
from chainecotes.services.projet_io import exporterProjet, importerProjet
from chainecotes.services.revisions import indiceSuivant, nouvelleRevision


@pytest.fixture
def fenetre(qtbot):
    state.v.clear()
    state.init()
    f = application.Fenetre()
    qtbot.addWidget(f)
    return f


def page(f, ident):
    f.aller(ident)
    return f.pages[ident][1]


def test_supprimer_une_revision_demande_confirmation(fenetre, qtbot, monkeypatch):
    state.definirRevisions([nouvelleRevision(state.probleme(), "A", "2026-12-01")])
    p = page(fenetre, "calcul")
    reponses = iter([False, True])
    monkeypatch.setattr(etude, "_demanderSupprimer", lambda parent, libelle: next(reponses))

    def supprimer():
        [b for b in p.findChildren(QPushButton) if b.text() == "Supprimer"][-1].click()
        qtbot.wait(20)

    supprimer()
    assert [r["indice"] for r in state.revisions()] == ["A"]
    supprimer()
    assert state.revisions() == []


def test_etude_impossible_a_rouvrir_non_ecrite(fenetre, tmp_path, monkeypatch):
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: messages.append(a[2]))
    chemin = tmp_path / "etude.json"
    chemin.write_text("ancien contenu", encoding="utf-8")
    fenetre.fichierReprise = tmp_path / "reprise.json"
    fenetre._garderReprise()
    state.nouvelleEtude(None, propre=False)
    fenetre._garderReprise()
    copie = fenetre.fichierReprise.read_bytes()

    state.probleme()["maillons"][0]["nom"] = "x" * 201
    assert not fenetre._ecrire(str(chemin))
    assert chemin.read_text(encoding="utf-8") == "ancien contenu"
    assert "201 caractères" in messages[0]
    fenetre._garderReprise()  # la copie de secours lisible n'est pas remplacée par une copie illisible
    assert fenetre.fichierReprise.read_bytes() == copie
    assert isinstance(application.projet_io.importerProjet(copie.decode("utf-8")), dict)


def test_indice_suit_le_plus_grand():
    def revs(*indices):
        return [{"indice": i} for i in indices]

    assert indiceSuivant(revs("A", "C")) == "D"  # B supprimée : pas de second C
    assert indiceSuivant(revs("B")) == "C"
    assert indiceSuivant(revs("Z", "B2")) == "C2"
    assert indiceSuivant(revs("1", "2")) == "C"  # indices libres : comme avant, d'après le nombre
    assert indiceSuivant(revs("C", "1")) == "D"


def _avecPieces(*liens):
    p = chargerExemple("tableau_depart")
    p["pieces"] = {"cotes": [{"piece": "P", "lien": k} for k in liens], "contacts": []}
    return p


def test_lien_piece_hors_des_maillons_detache():
    """Le fichier reste ouvrable (rien n'est perdu), le lien sans maillon est seulement détaché."""
    p = _avecPieces(0, 999)
    revision = nouvelleRevision(copy.deepcopy(p), "A", "2026-12-01")
    lu = importerProjet(exporterProjet(p, [revision]))
    for q in (lu["probleme"], lu["revisions"][0]["probleme"]):
        assert [c["lien"] for c in q["pieces"]["cotes"]] == [0, None]


def test_recalage_des_liens_des_pieces():
    avant = state.v.get("probleme")
    try:
        state.definirProbleme(_avecPieces(0, 1, None))
        state.recalerPlan(lambda k: {0: 1, 1: 0}.get(k, k))  # monter ou descendre un maillon
        assert [c["lien"] for c in state.probleme()["pieces"]["cotes"]] == [1, 0, None]
        state.recalerPlan(lambda k: None if k == 0 else k - 1)  # supprimer le premier
        assert [c["lien"] for c in state.probleme()["pieces"]["cotes"]] == [0, None, None]
    finally:
        state.v["probleme"] = avant


def test_purge_des_anciens_dossiers_temporaires(tmp_path):
    def dossier(nom, jours=30, fichiers=("plotly.min.js", "0" * 32 + ".html")):
        d = tmp_path / nom
        d.mkdir()
        for f in fichiers:
            (d / f).write_text("x")
        vieux = time.time() - jours * 86400
        os.utime(d, (vieux, vieux))
        return d

    abandonne = dossier("chaines_cotes_aaaaaaaa")
    recent = dossier("chaines_cotes_bbbbbbbb", jours=0)  # sans verrou : peut-être une ancienne version ouverte
    ouvert = dossier("chaines_cotes_cccccccc")
    verrou = QLockFile(str(ouvert / widgets.NOM_VERROU))
    assert verrou.tryLock(0)
    etranger = dossier("chaines_cotes_dddddddd", fichiers=("mon_etude.json",))  # pas à nous
    autreNom = dossier("chaines_cotes_projet_de_stage")

    widgets.purgerVieuxDossiers(tmp_path)
    verrou.unlock()
    assert not abandonne.exists()
    assert recent.exists() and ouvert.exists() and etranger.exists() and autreNom.exists()
    assert (ouvert / "plotly.min.js").exists()
    assert widgets._DOSSIER_FIGURES.exists()


def _fichierDuSite(chaines: int = 2) -> str:
    """Fichier « _2_CF.json » tel que le site l'écrit (docs/js/chaine.js : mecaChaine puis mecaExporter)."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "docs"))
    import pont

    p1 = chargerExemple("modele_guidage_glissant")
    p2 = copy.deepcopy(p1)
    p2["condition"] = {"nom": "Jeu K", "jmin": 0.0, "jmax": 2.0}
    p2["maillons"] = p2["maillons"][:-1]
    valides = [json.loads(pont.mecaChaine(json.dumps(p)))["probleme"] for p in (p1, p2)[:chaines]]
    return json.loads(pont.mecaExporter(json.dumps({"nom": "Étude à deux cotes condition", "chaines": valides})))["contenu"]


def test_fichier_deux_cf_du_site_ouvert_et_reecrit_sans_perte(fenetre, tmp_path):
    texte = _fichierDuSite()
    import pont  # docs/ est sur sys.path depuis _fichierDuSite

    chemin = tmp_path / "etude_2_CF.json"
    chemin.write_text(texte, encoding="utf-8")
    avant = copy.deepcopy(state.probleme())
    assert fenetre.ouvrirChemin(str(chemin))
    assert fenetre.pile.currentWidget() is fenetre.pages["mecanisme"][1] and state.probleme() == avant
    reecrit = exporterMecanisme(mecanisme._mecanisme())
    assert json.loads(reecrit) == json.loads(texte)
    fusion = [json.loads(pont.cfFusionner(json.dumps({"chaines": json.loads(pont.mecaImporter(t))["chaines"]})))
              for t in (texte, reecrit)]  # fmt: skip
    assert fusion[0] == fusion[1] and "condition2" in fusion[0]["commun"]


@pytest.mark.parametrize("ident, cle", [("calcul", "calc"), ("parcours", None)])
def test_pages_etude_acceptent_le_fichier_deux_cf(fenetre, ident, cle):
    p = page(fenetre, ident)
    args = [[("etude_2_CF.json", _fichierDuSite().encode("utf-8"))]] + ([cle] if cle else [])
    p._ouvrirFichier(*args)
    assert fenetre.pile.currentWidget() is fenetre.pages["mecanisme"][1] and len(mecanisme._chaines()) == 2


def test_mecanisme_d_une_chaine_ouvert_en_etude_sans_reecrire_le_fichier(fenetre, tmp_path):
    chemin = tmp_path / "une.json"
    chemin.write_text(_fichierDuSite(1), encoding="utf-8")
    assert fenetre.ouvrirChemin(str(chemin))
    assert state.probleme()["condition"]["nom"] and state.chemin() is None
