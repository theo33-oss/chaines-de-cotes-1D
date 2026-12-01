"""Références des méthodes de calcul (data/references_methodes.json) : structure."""

from chainecotes.core.donnees import chargerJson

RUBRIQUES = {"etude", "optimiser", "ajustements", "exemples"}


def test_references_completes():
    sources = chargerJson("references_methodes.json")["sources"]
    assert {s["rubrique"] for s in sources} == RUBRIQUES
    assert len({s["titre"] for s in sources}) == len(sources)
    for s in sources:
        assert set(s) == {"rubrique", "titre", "editeur", "url", "consulte", "appuie"}
        assert s["titre"] and s["editeur"] and s["consulte"] and s["appuie"]
        assert s["url"] == "" or s["url"].startswith("https://")
