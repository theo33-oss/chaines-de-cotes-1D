"""docs/depart.json (aperçu affiché à la première visite) correspond au site et au calcul actuels."""

import json
import math
import re
import sys
from pathlib import Path

import pytest

racine = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(racine / "application" / "tools"))
import apercu_depart  # noqa: E402

RELANCER = "docs/depart.json est périmé : relancer « python construire_web.py »"


def depart() -> dict:
    return json.loads(apercu_depart.DEPART.read_text(encoding="utf-8"))


def test_depart_suit_le_site():
    d, texte = depart(), apercu_depart.texteDepart()
    page = (racine / "docs" / "index.html").read_text(encoding="utf-8")
    assert d["texte"] == texte and d["echelle"] is True, RELANCER
    assert d["edition"] == re.search(r'<meta name="build" content="([^"]*)"', page).group(1), RELANCER
    assert d["calcul"] == apercu_depart.empreinteCalcul(texte), RELANCER


def ecart(a, b, chemin=""):
    """Premier endroit où les deux réponses diffèrent (nombres comparés avec tolérance), ou None."""
    if isinstance(a, dict) and isinstance(b, dict) and a.keys() == b.keys():
        return next((e for k in a if (e := ecart(a[k], b[k], f"{chemin}.{k}"))), None)
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return next((e for i, (x, y) in enumerate(zip(a, b)) if (e := ecart(x, y, f"{chemin}[{i}]"))), None)
    if isinstance(a, float) or isinstance(b, float):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9):
            return None
    elif a == b:
        return None
    return f"{chemin} : {a!r} != {b!r}"


def test_depart_correspond_au_calcul():
    d = depart()
    try:
        reponse = apercu_depart.calculer(d["texte"])
    except RuntimeError as e:
        if "No module named 'numpy'" in str(e):
            pytest.skip("numpy absent")
        raise
    assert ecart(json.loads(d["reponse"]), json.loads(reponse)) is None, RELANCER
