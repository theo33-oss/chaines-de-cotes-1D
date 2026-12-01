"""Données de référence de l'onglet Tolérances (data/references_tolerances.json) : structure et cohérence."""

import math
import unicodedata

import pytest

from chainecotes.core.donnees import chargerJson
from chainecotes.core.geometrie import TYPES

PARTIES = ("generales", "geometriques", "rugosite")
DATES = {"2026-11-30", "2026-12-01"}


@pytest.fixture(scope="module")
def ref():
    return chargerJson("references_tolerances.json")


def _citations(noeud):
    """Tous les identifiants de sources cités dans une partie."""
    if isinstance(noeud, dict):
        for cle, valeur in noeud.items():
            if cle in ("sources", "classes_sources"):
                yield from valeur
            elif cle == "releves":
                yield from valeur
            else:
                yield from _citations(valeur)
    elif isinstance(noeud, list):
        for valeur in noeud:
            yield from _citations(valeur)


def test_sources_presentes_pour_chaque_partie(ref):
    sources = {s["id"]: s for s in ref["sources"]}
    assert len(sources) == len(ref["sources"])
    for s in ref["sources"]:
        # adresse vide : document consulté hors du web (norme ou cours)
        assert s["titre"] and s["editeur"] and s["consulte"] in DATES
        assert s["url"] == "" or s["url"].startswith("https://")
        assert s["sert_a"] and set(s["sert_a"]) <= set(PARTIES)
    for partie in PARTIES:
        editeurs = {s["editeur"] for s in ref["sources"] if partie in s["sert_a"]}
        assert len(editeurs) >= 2, partie
        citees = set(_citations(ref[partie]))
        assert citees, partie
        for identifiant in citees:
            assert partie in sources[identifiant]["sert_a"], (partie, identifiant)


def _tables_generales(ref):
    g = ref["generales"]
    g2 = g["geometriques_2768_2"]
    for nom in ("lineaires_complement", "aretes_abattues", "angles"):
        yield nom, g[nom], ("f", "m", "c", "v")
    for nom in ("rectitude_planeite", "perpendicularite", "symetrie"):
        yield nom, g2[nom], ("H", "K", "L")


def test_tables_generales_coherentes(ref):
    for nom, table, classes in _tables_generales(ref):
        assert tuple(table["ecarts"]) == classes, nom
        assert len(table["sources"]) >= 2, nom
        bornes = [math.inf if b is None else b for b in table["bornes"]]
        assert bornes == sorted(set(bornes)) and table["inferieure"] < bornes[0], nom
        for classe in classes:
            assert len(table["ecarts"][classe]) == len(bornes), (nom, classe)
        # d'une classe à la suivante (plus grossière), la tolérance ne diminue jamais
        for colonne in zip(*(table["ecarts"][c] for c in classes), strict=True):
            valeurs = [v for v in colonne if v is not None]
            assert valeurs == sorted(valeurs) and all(v > 0 for v in valeurs), nom
    runout = ref["generales"]["geometriques_2768_2"]["battement_circulaire"]["valeurs"]
    assert runout["H"] < runout["K"] < runout["L"]


def test_complement_prolonge_la_table_existante_sans_la_recopier(ref):
    base = chargerJson("iso2768.json")
    suite = ref["generales"]["lineaires_complement"]
    assert suite["inferieure"] == base["bornes"][-1] and suite["bornes"][-1] == 4000
    assert "0,5" not in suite["titre"]
    for classe, valeurs in suite["ecarts"].items():
        assert valeurs[0] is None or valeurs[0] >= base["ecarts"][classe][-1]


def test_statut_des_normes(ref):
    etats = {s["norme"]: s["remplacee_par"] for s in ref["generales"]["statut"]}
    assert etats["ISO 2768-1:1989"] == "ISO 2768:2026"
    assert etats["ISO 2768-2:1989"] == "ISO 22081:2021"
    etats = {s["norme"]: s["remplacee_par"] for s in ref["rugosite"]["normes"]}
    assert etats["ISO 1302:2002"] == "ISO 21920-1:2021" and etats["ISO 4287:1997"] == "ISO 21920-2:2021"


def test_symboles_geometriques(ref):
    g = ref["geometriques"]
    symboles = {s["id"]: s for s in g["symboles"]}
    assert len(symboles) == len(g["symboles"]) == 14
    assert {s["famille"] for s in symboles.values()} == {f["id"] for f in g["familles"]}
    for s in symboles.values():
        assert s["reference"] in ("oui", "non", "selon le cas")
        assert len(s["symbole"]) == 1 and s["unicode"] == f"U+{ord(s['symbole']):04X}"
        assert unicodedata.name(s["symbole"], "")
        assert s["nom"] and s["zone"] and s["lecture"]
        assert s["exemple"][0] == s["symbole"] and len(s["exemple"]) >= 2
        references = s["exemple"][2:]
        if s["reference"] == "oui":
            assert references, s["id"]
        if s["reference"] == "non":
            assert not references and s["famille"] == "forme", s["id"]


def test_symboles_accordes_au_calcul(ref):
    """Les types déjà connus de core/geometrie.py gardent le même identifiant, symbole et famille."""
    symboles = {s["id"]: s for s in ref["geometriques"]["symboles"]}
    for identifiant, (_, symbole, famille) in TYPES.items():
        assert (symboles[identifiant]["symbole"], symboles[identifiant]["famille"]) == (symbole, famille)


def test_classes_de_rugosite(ref):
    r = ref["rugosite"]
    assert [c["classe"] for c in r["classes"]] == [f"N{i}" for i in range(1, 13)]
    ra = [c["ra"] for c in r["classes"]]
    assert ra == r["ra_serie_preferee"] == [0.025, 0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 6.3, 12.5, 25, 50]
    assert set(r["ra_courants"]) <= set(ra)
    assert sorted(u["ra"] for u in r["usages"]) == ra
    assert all(len(u["sources"]) >= 2 for u in r["usages"])
    assert [p["id"] for p in r["parametres"]] == ["Ra", "Rz"]


def test_correspondance_ra_rz_indicative(ref):
    r = ref["rugosite"]
    c = r["correspondance_ra_rz"]
    assert c["indicative"] is True and c["avertissement"] and len(c["sources"]) >= 2
    for classe in r["classes"]:
        attendu = [classe["ra"] * c["facteur_min"], classe["ra"] * c["facteur_max"]]
        assert classe["rz_indicatif"] == pytest.approx(attendu)


def test_procedes_recoupes(ref):
    procedes = ref["rugosite"]["procedes"]
    assert len({p["id"] for p in procedes}) == len(procedes)
    for p in procedes:
        releves = list(p["releves"].values())
        assert len(releves) >= 2 and p["indicatif"] is True, p["id"]
        assert all(0 < bas <= haut for bas, haut in releves), p["id"]
        # plage retenue : celle qu'atteint la majorité des relevés (les deux s'il n'y en a que deux)
        k = len(releves) // 2 + 1
        assert p["ra_min"] == sorted(bas for bas, _ in releves)[k - 1], p["id"]
        assert p["ra_max"] == sorted((haut for _, haut in releves), reverse=True)[k - 1], p["id"]
        assert p.get("faible", False) == (set(p["releves"]) == {"mechanical-engineering", "aobosteel"}), p["id"]
