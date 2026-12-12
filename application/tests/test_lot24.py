"""Lot 24 : exclusions ISO 286 jusqu'à 1 mm, js, ajustement à une seule cote, chaînes en double, table ISO 286."""

import pytest

from chainecotes.core import iso286
from chainecotes.core.ajustement import detailAjustement, maillonsAjustement
from chainecotes.core.construction import construireChaines
from chainecotes.core.errors import ErreurChaine


@pytest.mark.parametrize("texte", ["0,8 a11", "1 b11", "0,8 A11", "1 B11", "0,8 N9", "1 N11"])
def test_positions_exclues_jusqu_a_1_mm(texte):
    with pytest.raises(ErreurChaine, match="1 mm"):
        iso286.lireDesignation(texte)


@pytest.mark.parametrize("texte", ["1,2 a11", "1,2 N9", "0,8 N8", "0,8 c11", "0,8 h11"])
def test_positions_permises(texte):
    iso286.lireDesignation(texte)


def test_js_a_la_source_vaut_plus_ou_moins_la_moitie_de_it():
    assert (iso286.shaftDeviations(25, "js", 7)["es"], iso286.shaftDeviations(25, "js", 7)["ei"]) == (10.5, -10.5)
    assert (iso286.holeDeviations(25, "JS", 7)["ES"], iso286.holeDeviations(25, "JS", 7)["EI"]) == (10.5, -10.5)


def test_cote_ecrite_dans_l_ajustement_vaut_pour_les_deux_pieces():
    for texte in ("40 H7/g6", "H7/40 g6"):
        d = detailAjustement(texte, 50)
        assert d["cote"] == d["alesage"]["cote"] == d["arbre"]["cote"] == 40
    assert [m["cote"] for m in maillonsAjustement("40 H7/g6", 50)] == [40, 40]


def test_deux_cotes_differentes_dans_l_ajustement_refusees():
    with pytest.raises(ErreurChaine, match="même cote"):
        detailAjustement("40 H7/50 g6", 40)


def test_chaines_identiques_proposees_une_seule_fois():
    cotes = [
        {"piece": "P", "de": "a", "vers": "b", "cote": 10.0},
        {"piece": "Q", "de": "c", "vers": "d", "cote": 8.0},
        {"piece": "R", "de": "e", "vers": "f", "cote": 5.0},
    ]
    contacts = [{"a": "P.a", "b": "Q.c"}, {"a": "P.a", "b": "R.e"}, {"a": "R.e", "b": "Q.c"}]
    chaines = construireChaines(cotes, contacts, "P.b", "Q.d")
    assert [c["cotes"] for c in chaines] == [[0, 1]]


# Valeurs publiées (tableaux de l'ISO 286-2), en µm : (es, ei) pour les cotes 8, 25, 40 et 100 mm.
PUBLIEES = {
    "d8": [(-40, -62), (-65, -98), (-80, -119), (-120, -174)],
    "d9": [(-40, -76), (-65, -117), (-80, -142), (-120, -207)],
    "d10": [(-40, -98), (-65, -149), (-80, -180), (-120, -260)],
    "d11": [(-40, -130), (-65, -195), (-80, -240), (-120, -340)],
    "h8": [(0, -22), (0, -33), (0, -39), (0, -54)],
    "h9": [(0, -36), (0, -52), (0, -62), (0, -87)],
    "h10": [(0, -58), (0, -84), (0, -100), (0, -140)],
    "h11": [(0, -90), (0, -130), (0, -160), (0, -220)],
    "k6": [(10, 1), (15, 2), (18, 2), (25, 3)],
    "k8": [(22, 0), (33, 0), (39, 0), (54, 0)],
    "m6": [(15, 6), (21, 8), (25, 9), (35, 13)],
    "m8": [(28, 6), (41, 8), (48, 9), (67, 13)],
}


@pytest.mark.parametrize("classe", PUBLIEES)
def test_valeurs_publiees(classe):
    lettre, q = classe.rstrip("0123456789"), int(classe.lstrip("dhkm"))
    obtenu = [iso286.shaftDeviations(d, lettre, q) for d in (8, 25, 40, 100)]
    assert [(r["es"], r["ei"]) for r in obtenu] == PUBLIEES[classe]


def test_table_it_croissante_en_qualite_et_en_cote():
    t = iso286._table()
    for q in range(1, 19):
        ligne = t["it"][str(q)]
        assert len(ligne) == len(t["bornes"])
        assert all(a <= b for a, b in zip(ligne, ligne[1:])), q
        if q > 1:
            assert all(a < b for a, b in zip(t["it"][str(q - 1)], ligne)), q
