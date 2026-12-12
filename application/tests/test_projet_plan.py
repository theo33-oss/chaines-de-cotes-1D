"""Bloc facultatif « plan » du fichier d'étude (dessin libre : points, flèches, échelle ; jamais l'image)."""

import copy
import json
import sys
from pathlib import Path

import pytest

from chainecotes.core.errors import ErreurChaine
from chainecotes.services import projet_io

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "docs"))

BASE = {
    "condition": {"nom": "Jeu", "jmin": 0.1, "jmax": 0.9},
    "reglages": {},
    "maillons": [{"sens": "+", "cote": 10.0}, {"sens": "-", "cote": 9.5}],
}
PLAN = {
    "axe": "h",
    "echelle": 0.25,
    "etalon": [0, 0, 100, 0, 25.0],
    "image": {"nom": "plan.png", "largeur": 800, "hauteur": 600, "empreinte": "abc123"},
    "points": [{"id": "a", "nom": "A", "x": 1.5, "y": 2}, {"id": "b", "nom": "", "x": 40, "y": 2}],
    "fleches": [{"de": "a", "vers": "b", "lien": 1, "coteEcrite": 9.5}, {"de": "b", "vers": "a", "lien": None, "coteEcrite": None}],
    "jeu": {"de": "a", "vers": "b"},
}


def _texte(plan=None, **autres):
    p = copy.deepcopy(BASE)
    if plan is not None:
        p["plan"] = plan
    p.update(autres)
    return projet_io.exporterProjet(p)


def _plan(**modifs):
    p = copy.deepcopy(PLAN)
    p.update(modifs)
    return p


def test_aller_retour_complet():
    lu = projet_io.importerProjet(_texte(PLAN))
    assert lu["probleme"]["plan"] == PLAN


def test_sans_plan_inchange():
    texte = _texte()
    assert "plan" not in json.loads(texte)["probleme"]
    assert "plan" not in projet_io.importerProjet(texte)["probleme"]


def test_plan_minimal():
    projet_io.importerProjet(_texte({"axe": "v", "points": [], "fleches": []}))


@pytest.mark.parametrize("plan", [
    _plan(inconnue=1),
    _plan(points=[{"id": "a", "x": 0, "y": 0, "couleur": "r"}]),
    _plan(points=[{"id": "a", "x": 0, "y": 0}], fleches=[{"de": "a", "vers": "a", "autre": 1}], jeu=None),
    _plan(image={"nom": "x", "largeur": 1, "hauteur": 1, "empreinte": "e", "data": "..."}),
    _plan(axe="z"),
    _plan(echelle=0),
    _plan(etalon=[0, 0, 1, 1]),
    _plan(etalon=[0, 0, 1, 1, 0]),
    _plan(image={"nom": "x" * 81, "largeur": 1, "hauteur": 1, "empreinte": "e"}),
    _plan(image={"nom": "x", "largeur": 0, "hauteur": 1, "empreinte": "e"}),
    _plan(points=[{"id": "", "x": 0, "y": 0}], fleches=[], jeu=None),
    _plan(points=[{"id": "a" * 21, "x": 0, "y": 0}], fleches=[], jeu=None),
    _plan(points=[{"id": "a", "nom": "n" * 41, "x": 0, "y": 0}], fleches=[], jeu=None),
])
def test_refus_de_forme(plan):
    with pytest.raises(ErreurChaine) as e:
        projet_io.importerProjet(_texte(plan))
    assert "Fichier non reconnu" in e.value.message


@pytest.mark.parametrize("valeur", ["NaN", "Infinity"])
def test_nombre_non_fini_refuse(valeur):
    texte = json.dumps(json.loads(_texte(PLAN))).replace('"x": 1.5', f'"x": {valeur}')
    with pytest.raises(ErreurChaine):
        projet_io.importerProjet(texte)


def test_trop_de_points_et_de_fleches():
    pts = [{"id": str(i), "x": 0, "y": 0} for i in range(201)]
    with pytest.raises(ErreurChaine, match="trop d'éléments"):
        projet_io.importerProjet(_texte(_plan(points=pts, fleches=[], jeu=None)))
    ok = [{"id": str(i), "x": 0, "y": 0} for i in range(200)]
    projet_io.importerProjet(_texte(_plan(points=ok, fleches=[], jeu=None)))
    fl = [{"de": "0", "vers": "1"}] * 201
    with pytest.raises(ErreurChaine, match="trop d'éléments"):
        projet_io.importerProjet(_texte(_plan(points=ok, fleches=fl, jeu=None)))


def test_id_duplique():
    pts = [{"id": "a", "x": 0, "y": 0}, {"id": "a", "x": 1, "y": 1}]
    with pytest.raises(ErreurChaine, match="en double"):
        projet_io.importerProjet(_texte(_plan(points=pts, fleches=[], jeu=None)))


def test_references_cassees():
    with pytest.raises(ErreurChaine, match="point inconnu"):
        projet_io.importerProjet(_texte(_plan(fleches=[{"de": "a", "vers": "zz"}])))
    with pytest.raises(ErreurChaine, match="point inconnu"):
        projet_io.importerProjet(_texte(_plan(jeu={"de": "zz", "vers": "a"})))


def test_lien_hors_plage():
    with pytest.raises(ErreurChaine, match="n'existe pas"):
        projet_io.importerProjet(_texte(_plan(fleches=[{"de": "a", "vers": "b", "lien": 2}])))
    with pytest.raises(ErreurChaine):
        projet_io.importerProjet(_texte(_plan(fleches=[{"de": "a", "vers": "b", "lien": -1}])))


def test_sauver_avec_plan():
    import pont

    r = json.loads(pont.sauver(json.dumps({**BASE, "plan": PLAN})))
    assert json.loads(r["contenu"])["probleme"]["plan"] == PLAN
    r = json.loads(pont.sauver(json.dumps(BASE)))
    assert "plan" not in json.loads(r["contenu"])["probleme"]
    r = json.loads(pont.sauver(json.dumps({**BASE, "plan": _plan(axe="z")})))
    assert "erreur" in r


def test_liaison_booleenne_acceptee_et_conservee():
    fleches = [
        {"de": "a", "vers": "b", "lien": 1, "coteEcrite": 9.5, "liaison": False},
        {"de": "b", "vers": "a", "lien": None, "coteEcrite": None, "liaison": True},
    ]
    plan = _plan(fleches=fleches)
    assert projet_io.importerProjet(_texte(plan))["probleme"]["plan"] == plan
    # sans le champ (fichiers existants) : inchangé
    assert "liaison" not in projet_io.importerProjet(_texte(PLAN))["probleme"]["plan"]["fleches"][0]


@pytest.mark.parametrize("valeur", [1, 0, "true", "oui", 1.0, [], {}])
def test_liaison_non_booleenne_refusee(valeur):
    plan = _plan(fleches=[{"de": "a", "vers": "b", "lien": None, "liaison": valeur}])
    with pytest.raises(ErreurChaine) as e:
        projet_io.importerProjet(_texte(plan))
    assert "Fichier non reconnu" in e.value.message


def test_liaison_nulle_acceptee():
    projet_io.importerProjet(_texte(_plan(fleches=[{"de": "a", "vers": "b", "lien": None, "liaison": None}])))


@pytest.mark.parametrize("lien", [-1, -5])
def test_lien_negatif_refuse(lien):
    with pytest.raises(ErreurChaine, match="entier positif ou nul"):
        projet_io.importerProjet(_texte(_plan(fleches=[{"de": "a", "vers": "b", "lien": lien}])))


def test_sauver_avec_liaison():
    import pont

    plan = _plan(fleches=[{"de": "a", "vers": "b", "lien": None, "liaison": True}])
    r = json.loads(pont.sauver(json.dumps({**BASE, "plan": plan})))
    assert json.loads(r["contenu"])["probleme"]["plan"] == plan
    r = json.loads(pont.sauver(json.dumps({**BASE, "plan": _plan(fleches=[{"de": "a", "vers": "b", "liaison": "oui"}])})))
    assert "erreur" in r


# ---------- clés facultatives : parallele, arrondi, theorique ----------

def test_parallele_et_arrondi_conserves():
    for extra in ({"parallele": False}, {"parallele": True}, {"arrondi": 0.5}, {"arrondi": None}, {"arrondi": 0}, {"parallele": False, "arrondi": 1}):
        plan = _plan(**extra)
        assert projet_io.importerProjet(_texte(plan))["probleme"]["plan"] == plan
    # absents (fichiers existants) : le fichier reste inchangé
    lu = projet_io.importerProjet(_texte(PLAN))["probleme"]["plan"]
    assert "parallele" not in lu and "arrondi" not in lu


@pytest.mark.parametrize("extra", [
    {"parallele": 1}, {"parallele": 0}, {"parallele": "oui"}, {"parallele": []},
    {"arrondi": -0.1}, {"arrondi": "0,1"}, {"arrondi": True},
])
def test_parallele_et_arrondi_invalides_refuses(extra):
    with pytest.raises(ErreurChaine) as e:
        projet_io.importerProjet(_texte(_plan(**extra)))
    assert "Fichier non reconnu" in e.value.message


def test_cote_theorique_conservee_et_controlee():
    fl = [{"de": "a", "vers": "b", "lien": None, "liaison": True, "theorique": 50.5}, {"de": "b", "vers": "a", "lien": None, "liaison": True, "theorique": None}]
    plan = _plan(fleches=fl)
    assert projet_io.importerProjet(_texte(plan))["probleme"]["plan"] == plan
    for mauvaise in ("50", True, []):
        with pytest.raises(ErreurChaine):
            projet_io.importerProjet(_texte(_plan(fleches=[{"de": "a", "vers": "b", "lien": None, "liaison": True, "theorique": mauvaise}])))


def test_drapeau_mesuree_facultatif():
    """Lot 9 : « mesuree » (cote mesurée sur le dessin) est relu ; absent, l'ancien fichier se relit inchangé ; mal typé, refusé."""
    fl = [{"de": "a", "vers": "b", "lien": 1, "coteEcrite": 9.5, "mesuree": True}, {"de": "b", "vers": "a", "lien": None, "coteEcrite": None}]
    plan = _plan(fleches=fl)
    assert projet_io.importerProjet(_texte(plan))["probleme"]["plan"] == plan
    assert all("mesuree" not in f for f in projet_io.importerProjet(_texte(PLAN))["probleme"]["plan"]["fleches"])
    for mauvaise in ("oui", 1, []):
        with pytest.raises(ErreurChaine):
            projet_io.importerProjet(_texte(_plan(fleches=[{"de": "a", "vers": "b", "lien": None, "mesuree": mauvaise}])))


@pytest.mark.parametrize("valeur", ["NaN", "Infinity"])
def test_nouvelles_cles_non_finies_refusees(valeur):
    plan = _plan(arrondi=0.5, fleches=[{"de": "a", "vers": "b", "lien": None, "liaison": True, "theorique": 7.25}])
    brut = json.dumps(json.loads(_texte(plan)))
    for avant in ('"arrondi": 0.5', '"theorique": 7.25'):
        with pytest.raises(ErreurChaine):
            projet_io.importerProjet(brut.replace(avant, avant.split(":")[0] + f": {valeur}"))


def test_sauver_avec_nouvelles_cles():
    import pont

    plan = _plan(parallele=False, arrondi=0.5, fleches=[{"de": "a", "vers": "b", "lien": None, "liaison": True, "theorique": 12.5}])
    r = json.loads(pont.sauver(json.dumps({**BASE, "plan": plan})))
    assert json.loads(r["contenu"])["probleme"]["plan"] == plan
    r = json.loads(pont.sauver(json.dumps({**BASE, "plan": _plan(arrondi=-1)})))
    assert "erreur" in r
