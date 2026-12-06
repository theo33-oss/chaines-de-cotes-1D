"""Modèle sans Qt du mode Libre (bureau/libre_modele.py) : plan et tableau synchronisés, plan relu par projet_io."""

import json
import shutil
import subprocess
from pathlib import Path
from unittest import mock

import pytest

from chainecotes.bureau import state
from chainecotes.bureau.libre_modele import ModeleLibre
from chainecotes.services import librecalc as C

MODELES = Path(__file__).resolve().parents[2] / "docs" / "js" / "libremodeles.js"
CLES_PLAN = {"axe", "echelle", "etalon", "image", "points", "fleches", "jeu", "parallele", "arrondi"}
CLES_FLECHE = {"de", "vers", "lien", "coteEcrite", "liaison", "theorique"}


def _probleme():
    return {"condition": {"nom": "Jeu", "jmin": 0.5, "jmax": 1.5}, "reglages": {},
            "maillons": [{"sens": "+", "cote": 0.0, "nom": "Départ", "loi": "normale", "es": 0.0, "ei": 0.0}]}


def _modeles():
    if not shutil.which("node"):
        pytest.skip("Node absent")
    sortie = subprocess.run(["node", "-e", f"console.log(JSON.stringify(require({json.dumps(str(MODELES))})));"],
                            capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert sortie.returncode == 0, sortie.stderr
    return json.loads(sortie.stdout)


def _verifier(mod):
    """Le plan se relit sans erreur, ne contient que des clés du fichier, et chaque lien vise un maillon."""
    mod.controler()
    plan = mod.probleme.get("plan") or {}
    assert set(plan) <= CLES_PLAN
    for f in plan.get("fleches", []):
        assert set(f) <= CLES_FLECHE
        assert f.get("lien") is None or 0 <= f["lien"] < len(mod.maillons)


def _rejouer(modele):
    """Redessine un modèle du site : points, étalonnage, jeu, puis flèches ; la première ligne reçoit la première flèche."""
    mod = ModeleLibre(_probleme())
    plan = modele["plan"]
    for q in plan["points"]:
        p = mod.creerPoint(q["x"], q["y"])
        assert p["id"] == q["id"] and p["nom"] == q["nom"]
        _verifier(mod)
    e = plan["etalon"]
    mod.etalonner([e[0], e[1]], [e[2], e[3]], e[4])
    _verifier(mod)
    mod.poserJeu(plan["jeu"]["de"], plan["jeu"]["vers"])
    _verifier(mod)
    mod.ligneADessiner = 0
    for fl in plan["fleches"]:
        assert mod.finirMaillon(fl["de"], fl["vers"]) is not None
        _verifier(mod)
    return mod


@pytest.mark.parametrize("indice", [0, 1])
def test_modeles_du_site_rejoues(indice):
    m = _modeles()[indice]
    mod = _rejouer(m)
    assert mod.plan["echelle"] == pytest.approx(m["plan"]["echelle"])
    # mêmes flèches, mêmes liens, mêmes cotes écrites que le modèle du site
    assert [(f["de"], f["vers"], f.get("lien"), bool(f.get("liaison"))) for f in mod.fleches] == \
        [(f["de"], f["vers"], f["lien"], bool(f.get("liaison"))) for f in m["plan"]["fleches"]]
    assert [f["coteEcrite"] for f in mod.fleches] == [f["coteEcrite"] for f in m["plan"]["fleches"]]
    # mêmes maillons que le tableau du modèle (cote, sens)
    assert [(x["cote"], x["sens"]) for x in mod.maillons] == [(float(x["cote"]), x["sens"]) for x in m["maillons"]]
    # la boucle est fermée, le jeu nominal vaut 1 mm
    bc = mod.boucleCourante()
    assert bc["ferme"] is True and bc["horsBoucle"] == []
    nominal = sum(x["cote"] * (1 if x["sens"] == "+" else -1) for x in mod.maillons)
    assert nominal == pytest.approx(1.0)
    assert m["condition"]["jmin"] < nominal < m["condition"]["jmax"]
    # le calcul fait par le modèle ne change plus rien : état stable
    avant = json.dumps(mod.probleme, sort_keys=True)
    mod.recalculerTout()
    assert json.dumps(mod.probleme, sort_keys=True) == avant


def _chaine(prob=None):
    """Chaîne de 3 maillons dessinée à l'échelle 0,1 mm/px : 40 (+), 25 (-), 14 (-) ; deux liaisons verticales."""
    mod = ModeleLibre(prob or _probleme())
    for x, y in [(150, 200), (550, 200), (150, 400), (400, 400), (540, 400), (550, 400)]:
        mod.creerPoint(x, y)
    mod.etalonner([150, 490], [550, 490], 40.0)
    mod.poserJeu("P5", "P6")
    mod.ligneADessiner = 0
    mod.finirMaillon("P1", "P2")
    mod.finirMaillon("P3", "P4")
    mod.finirMaillon("P4", "P5")
    mod.finirMaillon("P3", "P1")
    mod.finirMaillon("P2", "P6")
    return mod


def test_chaine_dessinee_et_tableau():
    mod = _chaine()
    _verifier(mod)
    assert [(m["sens"], m["cote"]) for m in mod.maillons] == [("+", 40.0), ("-", 25.0), ("-", 14.0)]
    assert [f.get("lien") for f in mod.fleches] == [0, 1, 2, None, None]
    assert [bool(f.get("liaison")) for f in mod.fleches] == [False, False, False, True, True]


def test_pas_de_plan_ecrit_avant_la_premiere_modification():
    prob = _probleme()
    mod = ModeleLibre(prob)
    assert "plan" not in prob and mod.points == []
    mod.creerPoint(10, 10)
    assert prob["plan"]["points"][0]["id"] == "P1"
    _verifier(mod)


@pytest.mark.parametrize("operation", ["inserer", "supprimer", "echanger"])
def test_tableau_recale_les_liens(operation):
    """Ajout, suppression et déplacement de maillons depuis le tableau : chaque flèche garde son maillon (même nom)."""
    mod = _chaine()
    for i, m in enumerate(mod.maillons):
        m["nom"] = f"M{i}"
    noms = lambda: [(mod.ligneDe(f) or {}).get("nom") for f in mod.fleches]  # noqa: E731
    assert noms() == ["M0", "M1", "M2", None, None]
    if operation == "inserer":
        mod.insererMaillon(1)
        assert noms() == ["M0", "M1", "M2", None, None] and len(mod.maillons) == 4
        assert [f.get("lien") for f in mod.fleches] == [0, 2, 3, None, None]
    elif operation == "supprimer":
        mod.retirerMaillons([1])
        assert noms() == ["M0", None, "M2", None, None] and len(mod.maillons) == 2
        assert [f.get("lien") for f in mod.fleches] == [0, None, 1, None, None]
    else:
        mod.echangerMaillons(0, 2)
        assert noms() == ["M0", "M1", "M2", None, None]
        assert [f.get("lien") for f in mod.fleches] == [2, 1, 0, None, None]
    _verifier(mod)
    mod.recalculerTout()  # le dessin reste d'accord avec le tableau (sens et cotes inchangés)
    assert noms().count(None) == (3 if operation == "supprimer" else 2)
    _verifier(mod)


def test_tableau_comme_l_editeur_avec_l_etat_global():
    """Le modèle travaille aussi sur le problème de state : l'éditeur du tableau recale avec state.recalerPlan."""
    ancien = state.v.get("probleme")
    try:
        state.definirProbleme(_probleme())
        mod = _chaine(state.probleme())
        mod.maillons[2]["nom"] = "Dernier"
        i = 0  # comme editeur._ajouter : insertion après le maillon 0
        state.recalerPlan(lambda k: k + 1 if k >= i + 1 else k)
        state.probleme()["maillons"].insert(i + 1, {"nom": "Nouveau", "sens": "+", "cote": 1.0})
        assert [f.get("lien") for f in mod.fleches] == [0, 2, 3, None, None]
        assert mod.ligneDe(mod.fleches[2])["nom"] == "Dernier"
        mod.recalculerTout()
        _verifier(mod)
    finally:
        state.v["probleme"] = ancien


def test_autre_probleme_que_celui_de_state_ne_touche_pas_l_etat_global():
    mod = _chaine()
    global_avant = state.probleme()
    mod.insererMaillon(0)
    assert state.probleme() is global_avant
    assert [f.get("lien") for f in mod.fleches] == [1, 2, 3, None, None]


def test_supprimer_le_dernier_maillon_le_garde():
    mod = ModeleLibre(_probleme())
    mod.creerPoint(100, 100)
    mod.creerPoint(300, 100)
    mod.etalonner([100, 300], [300, 300], 20.0)
    f = mod.finirMaillon("P1", "P2")
    assert mod.maillons[0]["nom"] == "Départ" and len(mod.maillons) == 2
    mod.supprimerFleche(f)
    assert len(mod.maillons) == 1 and mod.fleches == []
    mod.retirerMaillons([0])  # dernier maillon : gardé
    assert len(mod.maillons) == 1
    _verifier(mod)


def test_liaison_automatique_puis_retour_a_une_ligne():
    mod = _chaine()
    f = mod.fleches[1]  # P3 -> P4 (25 mm)
    mod.maillons[1].update({"nom": "Pièce 1", "es": 0.0, "ei": -0.1, "iso": "h7"})
    # on tire P4 à la verticale de P3 : la flèche devient perpendiculaire, donc une liaison sans ligne
    mod.deplacerPoint("P4", 150, 300)
    assert f["liaison"] is True and f["lien"] is None and len(mod.maillons) == 2
    assert [g["lien"] for g in mod.fleches if g is not f][:1] == [0]
    assert "liaisonAuto" not in f and "memoire" not in f
    _verifier(mod)
    # elle redevient horizontale : sa ligne revient avec son nom, sa tolérance et sa cote
    mod.deplacerPoint("P4", 400, 400)
    assert f["liaison"] is False and mod.ligneDe(f)["nom"] == "Pièce 1"
    assert mod.ligneDe(f)["ei"] == -0.1 and mod.ligneDe(f)["iso"] == "h7"
    assert mod.ligneDe(f)["cote"] == 25.0 and f["coteEcrite"] == 25.0
    _verifier(mod)


def test_pendant_un_glissement_aucune_ligne_n_est_creee_ni_supprimee():
    mod = _chaine()
    n = len(mod.maillons)
    mod.deplacerPoint("P4", 150, 300, transitions=False)
    assert len(mod.maillons) == n
    mod.deplacerPoint("P4", 400, 400)
    assert len(mod.maillons) == n
    _verifier(mod)


def test_retirer_et_rendre_au_tableau():
    mod = _chaine()
    f = mod.fleches[2]
    mod.retirerDuTableau(f)
    assert f["liaison"] is True and len(mod.maillons) == 2
    _verifier(mod)
    assert mod.rendreAuTableau(f) is True and f["liaison"] is False and len(mod.maillons) == 3
    _verifier(mod)
    assert mod.rendreAuTableau(mod.fleches[3]) is False  # perpendiculaire : pas de maillon possible


def test_cote_ecrite_a_la_main_n_est_plus_ecrasee():
    mod = _chaine()
    f = mod.fleches[1]
    mod.maillons[1]["cote"] = 24.0  # cote retapée dans le tableau (le dessin mesure 25)
    mod.recalculerTout()
    assert mod.maillons[1]["cote"] == 24.0 and f["coteEcrite"] is None
    _verifier(mod)


def test_cote_vide_est_remplie_par_le_dessin():
    mod = _chaine()
    mod.maillons[1]["cote"] = 0.0  # cote vidée
    mod.recalculerTout()
    assert mod.maillons[1]["cote"] == 25.0 and mod.fleches[1]["coteEcrite"] == 25.0


def test_appliquer_cote_deplace_le_point_d_arrivee():
    mod = _chaine()
    f = mod.fleches[1]  # P3 -> P4, 25 mm
    r = mod.appliquerCote(f, 20.0)
    assert r["deplace"] is True
    assert mod.pointPar("P4")["x"] == pytest.approx(350.0)
    assert mod.ligneDe(f)["cote"] == 20.0 and f["coteEcrite"] == 20.0
    assert r["autres"] == 1  # la flèche suivante part de P4 : sa cote a changé
    assert mod.maillons[2]["cote"] == 19.0
    _verifier(mod)
    # même valeur : rien ne bouge
    assert mod.appliquerCote(f, 20.0)["deplace"] is False


def test_appliquer_cote_sans_echelle_ne_deplace_rien():
    mod = ModeleLibre(_probleme())
    mod.creerPoint(100, 100)
    mod.creerPoint(300, 100)
    f = mod.finirMaillon("P1", "P2")
    assert mod.maillons[1]["cote"] == 0.0 and f["coteEcrite"] is None  # plan non étalonné : cote à saisir
    r = mod.appliquerCote(f, 12.0)
    assert r["deplace"] is False and mod.pointPar("P2")["x"] == 300 and mod.maillons[1]["cote"] == 12.0
    _verifier(mod)


def test_synchroniser_tableau_redessine_la_fleche():
    mod = _chaine()
    f = mod.fleches[1]
    mod.maillons[1]["cote"] = 20.0  # saisie dans le tableau
    assert mod.synchroniserTableau() == [f]
    assert mod.pointPar("P4")["x"] == pytest.approx(350.0)
    assert mod.synchroniserTableau() == []  # une seule tentative par saisie
    _verifier(mod)


def test_appliquer_angle_pivote_la_fleche():
    mod = _chaine()
    assert mod.appliquerAngle(mod.fleches[1], 30) is None  # cotes parallèles : pas d'angle
    mod.definirParallele(False)
    f = mod.fleches[1]
    longueur = C.maillonDeFleche([150, 400], [400, 400], 0.1, [1, 0])["longueurMm"]
    assert mod.appliquerAngle(f, 30)["autres"] >= 0
    assert mod.ligneDe(f)["angle"] == pytest.approx(30, abs=0.05)
    a, b = mod.pointPar("P3"), mod.pointPar("P4")
    assert ((b["x"] - a["x"]) ** 2 + (b["y"] - a["y"]) ** 2) ** 0.5 * 0.1 == pytest.approx(longueur, rel=1e-3)
    _verifier(mod)
    mod.definirParallele(True)
    assert "angle" not in mod.ligneDe(f) and "parallele" not in mod.plan
    _verifier(mod)


def test_supprimer_point_retire_ses_fleches_et_le_jeu():
    mod = _chaine()
    mod.supprimerPoint("P4")
    assert [f["de"] + f["vers"] for f in mod.fleches] == ["P1P2", "P3P1", "P2P6"]
    assert len(mod.maillons) == 1 and mod.fleches[0]["lien"] == 0
    assert mod.jeu == {"de": "P5", "vers": "P6"}
    mod.supprimerPoint("P6")
    assert mod.jeu is None
    _verifier(mod)
    mod.supprimerJeu()
    _verifier(mod)


def test_reglages_axe_arrondi_et_etalonnage():
    mod = _chaine()
    mod.definirArrondi(None)
    assert mod.plan["arrondi"] is None
    mod.definirArrondi(0.1)
    assert "arrondi" not in mod.plan
    with pytest.raises(ValueError):
        mod.etalonner([0, 0], [3, 0], 10.0)  # points trop proches
    with pytest.raises(ValueError):
        mod.poserJeu("P1", "P1")
    mod.definirAxe("v")
    assert mod.plan["axe"] == "v"
    _verifier(mod)


def test_supprimer_selection_un_seul_recalcul():
    mod = _chaine()
    n = len(mod.fleches)
    f0, f1 = mod.fleches[0], mod.fleches[1]
    with mock.patch.object(mod, "recalculerTout", wraps=mod.recalculerTout) as calc:
        mod.supprimerSelection([("fleche", f0), ("point", "P4"), ("fleche", f1)])
    assert calc.call_count == 1
    assert all(p["id"] != "P4" for p in mod.points) and not any(f is f0 or f is f1 for f in mod.fleches)
    assert not any("P4" in (f["de"], f["vers"]) for f in mod.fleches) and len(mod.fleches) < n - 2
    assert mod.jeu  # le jeu P5-P6 reste
    _verifier(mod)
    mod.supprimerSelection([("jeu", None), ("point", "P6")])
    assert not mod.jeu and mod.pointPar("P6") is None
    _verifier(mod)


def test_effacer_plan_garde_les_lignes():
    mod = _chaine()
    lignes = len(mod.maillons)
    mod.effacerPlan()
    assert not mod.points and not mod.fleches and not mod.jeu and not mod.echelle
    assert len(mod.maillons) == lignes
    mod.controler()
