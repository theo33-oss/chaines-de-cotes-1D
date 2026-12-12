"""Les raccourcis rapides de plots/_common.py (poser, axes, traitAxe) donnent les mêmes figures que Plotly."""

import copy

import pytest

from chainecotes.core.derive import deriveSerie
from chainecotes.plots import _common, comparatif, graphiques, schema
from chainecotes.services.calcul import calculerChaine
from chainecotes.services.comparatif import comparerColonnes
from chainecotes.services.exemples import chargerExemple, listeExemples


def _poser(objet, **valeurs):
    objet.update(**valeurs)


def _axes(fig, lettre, row=None, col=None, **valeurs):
    (fig.update_xaxes if lettre == "x" else fig.update_yaxes)(row=row, col=col, **valeurs)


def _traitAxe(fig, sens, valeur, line, texte=None, couleurTexte=None, row=None, col=None):
    options = {"annotation_text": texte} if texte is not None else {}
    if couleurTexte:
        options["annotation_font_color"] = couleurTexte
    (fig.add_vline if sens == "v" else fig.add_hline)(valeur, line=line, row=row, col=col, **options)


def _probleme(identifiant: str) -> dict:
    """Exemple tel quel, ou variante avec une cote inclinée et une dérive (traits et textes en plus)."""
    if identifiant != "inclinee":
        return chargerExemple(identifiant)
    p = copy.deepcopy(chargerExemple("cryogenie_azote"))
    p["maillons"][0].update(angle=30.0, derive=3.0)
    return p


def _figures(p: dict, b: dict) -> dict:
    sortie = {f.__name__: f(b) for f in (getattr(graphiques, n) for n in dir(graphiques) if n.startswith("figure"))
              if f.__name__ not in ("figureDerive", "figureMessage")}  # fmt: skip
    for seuil in (None, 100.0):
        sortie[f"derive {seuil}"] = graphiques.figureDerive(b, deriveSerie(p, 100_000, 1000, seuil), seuil)
    for echelle in (True, False):
        sortie[f"schema {echelle}"] = schema.figureSchema(p, echelle=echelle)
    r = comparerColonnes([{"nom": "A", "probleme": p}, {"nom": "B", "probleme": p}], n=2000)
    for f in comparatif.figuresComparatif(r):
        sortie[f["id"]] = (f["fig"], f["description"])
    return {nom: (fig.to_plotly_json(), legende) for nom, (fig, legende) in sortie.items()}


@pytest.mark.parametrize("identifiant", [*(e["id"] for e in listeExemples()), "inclinee"])
def test_memes_figures_qu_avec_plotly(identifiant, monkeypatch):
    p = _probleme(identifiant)
    b = calculerChaine(p, n=2000)
    rapides = _figures(p, b)
    for module in (_common, graphiques, schema, comparatif):
        for nom, natif in (("poser", _poser), ("axes", _axes), ("traitAxe", _traitAxe)):
            if hasattr(module, nom):
                monkeypatch.setattr(module, nom, natif)
    natives = _figures(p, b)
    assert rapides.keys() == natives.keys()
    for nom, (figure, legende) in rapides.items():
        # dict de la figure : toute forme, annotation ou propriété d'axe différente fait échouer
        assert legende == natives[nom][1], nom
        _comparer(figure, natives[nom][0], nom)


def _comparer(a, b, chemin):
    """Égalité profonde de deux fig.to_plotly_json() (les tableaux numpy se comparent élément par élément)."""
    if isinstance(a, dict):
        assert a.keys() == b.keys(), chemin
        for cle in a:
            _comparer(a[cle], b[cle], f"{chemin}.{cle}")
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), chemin
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            _comparer(x, y, f"{chemin}[{i}]")
    elif hasattr(a, "tolist"):
        _comparer(a.tolist(), b.tolist(), chemin)
    else:
        assert a == b or (a != a and b != b), f"{chemin} : {a!r} != {b!r}"
