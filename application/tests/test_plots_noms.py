"""Un nom saisi qui contient une balise reste du texte dans les figures."""

from chainecotes.plots.mecanisme import figureCpkMecanisme
from chainecotes.plots.schema import figureSchema

NOM = 'd\'axe <a href="https://exemple.test">x</a> & y'


def _probleme() -> dict:
    maillon = {"nom": NOM, "sens": "+", "cote": 10.0, "es": 0.1, "ei": -0.1}
    autre = {"nom": "B", "sens": "-", "cote": 9.0, "es": 0.1, "ei": -0.1}
    return {"condition": {"nom": "<b>J</b>", "jmin": 0.0, "jmax": 2.0}, "reglages": {}, "maillons": [maillon, autre]}


def _textes(fig) -> str:
    return " ".join(str(a.text) for a in fig.layout.annotations)


def test_schema_echappe_les_noms():
    fig, _ = figureSchema(_probleme())
    textes = _textes(fig)
    assert "<a href" not in textes
    assert "&lt;a href" in textes and "d'axe" in textes  # les apostrophes restent lisibles
    assert "&lt;b&gt;J&lt;/b&gt;" in textes


def test_mecanisme_echappe_les_noms_de_chaine():
    fig, _ = figureCpkMecanisme([{"nom": NOM, "cpk": 1.5}], 1.33)
    assert all("<a" not in str(y) for y in fig.data[0].y)
