"""Parité du calcul du mode « Libre » : docs/js/librecalc.js (site, fait foi) et services/librecalc.py (bureau).

Une soixantaine de cas variés sont envoyés en un seul appel Node ; les résultats sont comparés à 1e-9 près.
Les valeurs spéciales sont écrites "@NaN", "@Inf", "@-Inf" dans les arguments.
"""

import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

from chainecotes.services import librecalc as py

RACINE = Path(__file__).resolve().parents[2]
SCRIPT = RACINE / "docs" / "js" / "librecalc.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node absent")

PROGRAMME_NODE = """
const l = require(process.argv[1]);
const cas = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const conv = (v) => v === '@NaN' ? NaN : v === '@Inf' ? Infinity : v === '@-Inf' ? -Infinity
  : Array.isArray(v) ? v.map(conv) : (v && typeof v === 'object') ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, conv(x)])) : v;
const sortie = cas.map(([f, args]) => {
  try { return { ok: l[f](...conv(args)) }; } catch (e) { return { erreur: e.message }; }
});
console.log(JSON.stringify(sortie, (k, v) => (typeof v === 'number' && !Number.isFinite(v)) ? '@nonfini' : v));
"""


def _conv(v):
    if v == "@NaN":
        return math.nan
    if v == "@Inf":
        return math.inf
    if v == "@-Inf":
        return -math.inf
    if isinstance(v, list):
        return [_conv(x) for x in v]
    if isinstance(v, dict):
        return {k: _conv(x) for k, x in v.items()}
    return v


def _normaliser(v):
    """Même convention que JSON.stringify côté Node : non fini -> « @nonfini »."""
    if isinstance(v, float) and not math.isfinite(v):
        return "@nonfini"
    if isinstance(v, tuple):
        v = list(v)
    if isinstance(v, list):
        return [_normaliser(x) for x in v]
    if isinstance(v, dict):
        return {k: _normaliser(x) for k, x in v.items()}
    return v


def _egal(a, b, chemin=""):
    if isinstance(a, bool) or isinstance(b, bool):
        assert a is b, f"{chemin} : {a!r} != {b!r}"
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
        assert abs(a - b) <= 1e-9, f"{chemin} : {a!r} != {b!r}"
        # -0 : le JSON de Node l'écrit « 0 » ; on vérifie côté Python qu'aucun -0.0 ne traîne
        assert not (a == 0 and math.copysign(1, a) < 0), f"{chemin} : -0 en sortie"
    elif isinstance(a, list) and isinstance(b, list):
        assert len(a) == len(b), f"{chemin} : longueurs {a!r} != {b!r}"
        for i, (x, y) in enumerate(zip(a, b)):
            _egal(x, y, f"{chemin}[{i}]")
    elif isinstance(a, dict) and isinstance(b, dict):
        assert sorted(a) == sorted(b), f"{chemin} : clés {sorted(a)} != {sorted(b)}"
        for k in a:
            _egal(a[k], b[k], f"{chemin}.{k}")
    else:
        assert a == b, f"{chemin} : {a!r} != {b!r}"


PTS = [{"id": "P1", "x": 100, "y": 100}, {"id": "P2", "x": 300, "y": 100}, {"id": "P3", "x": 200, "y": 240}]
PB = [{"id": f"P{i}", "x": 10 * i, "y": 0} for i in range(1, 7)]


def _cas():
    c = []
    # étalonnage (dont erreurs)
    c += [("etalonner", [[0, 0], [200, 0], 100]), ("etalonner", [[0, 0], [10, 0], 5]), ("etalonner", [[3, 4], [30, 44], 123.4]),
          ("etalonner", [[0, 0], [9, 0], 100]), ("etalonner", [[0, 0], [100, 0], 0]), ("etalonner", [[0, 0], [100, 0], "@NaN"]),
          ("etalonner", [None, [100, 0], 5])]
    # orientation de l'axe
    c += [("orienterAxe", ["h", None, None, 1]), ("orienterAxe", ["v", [0, 10], [0, 90], 1]), ("orienterAxe", ["h", [90, 0], [10, 0], 0.5]),
          ("orienterAxe", ["v", [0, 90], [0, 10], None]), ("orienterAxe", ["h", [0, 0], [0, 50], 1])]
    # maillons : directions variées, axes variés, avec et sans échelle
    for deg in (0, 0.3, 1, 29.9, 45, 89.4, 89.6, 90, 135, 180, 200, 269.7, 315):
        rad = math.radians(deg)
        fin = [100 * math.cos(rad), -100 * math.sin(rad)]
        c.append(("maillonDeFleche", [[0, 0], fin, 0.37, [1, 0]]))
    c += [("maillonDeFleche", [[10, 10], [60, 15], None, [0, 1]]), ("maillonDeFleche", [[5, 5], [5, 5], 1, [1, 0]]),
          ("maillonDeFleche", [[0, 0], [12.34, 0], 1, [1, 0], {"arrondi": 0.5}]), ("maillonDeFleche", [[0, 0], [12.34, 0], 1, [1, 0], {"arrondi": None}]),
          ("maillonDeFleche", [[0, 0], [12.34, 0], 1, [-1, 0], {"arrondi": 1}]), ("maillonDeFleche", [[0, 0], [10, 0], 0.5, "x"]),
          ("maillonDeFleche", [[0, 100], [86.60254, 50], 1, [1, 0], {"parallele": True}]),
          ("maillonDeFlecheParallele", [[100, 50], [0, 100], 1, [1, 0]]), ("maillonDeFlecheParallele", [[50, 100], [10, 0], 2, [0, 1], {"arrondi": 1}]),
          ("maillonDeFlecheParallele", [[0, 0], [100, 0], None, [1, 0]]), ("maillonDeFlecheParallele", [[0, 0], [0, 80], 1, [1, 0]])]
    # arrondi : demi-pas
    for x, pas in ((0.05, 0.1), (0.15, 0.1), (0.25, 0.1), (0.35, 0.1), (-0.05, 0.1), (-0.15, 0.1), (0.25, 0.5), (0.75, 0.5), (2.5, 1),
                   (-2.5, 1), (1.5, 1), (12.34, 0.1), (33.33333333333, None), (0.1 + 0.2, 0), (7, -1), ("@NaN", 0.1)):
        c.append(("arrondirCote", [x, pas]))
    c += [("arrondirCote", [12.34]), ("arrondirCote", [0.05])]
    # sens effectif
    c += [("sensEffectif", ["+", 1, {"alEnvers": [1]}]), ("sensEffectif", ["-", 1, {"alEnvers": [1]}]), ("sensEffectif", ["-", 0, None]),
          ("sensEffectif", ["+", 2, {"alEnvers": []}])]
    # cote pilotante
    c += [("pointPourCote", [[100, 200], [200, 160], 0.5, [1, 0], 120, True]), ("pointPourCote", [[100, 200], [200, 160], 0.5, [1, 0], 100, False]),
          ("pointPourCote", [[300, 100], [200, 100], 1, [1, 0], 150, True]), ("pointPourCote", [[50, 300], [70, 200], 2, [0, 1], 300, True]),
          ("pointPourCote", [[0, 0], [0, 0], 1, [1, 0], 10, False]), ("pointPourCote", [[0, 0], [100, 0], None, [1, 0], 10, True]),
          ("pointPourCote", [[0, 0], [100, 0], 1, [1, 0], "@Inf", True]), ("pointPourCote", [[0, 0], [100, 0], 1, [1, 0], -3, True])]
    # longueur au clavier et sélection au rectangle
    c += [("pointALongueur", [[100, 200], [130, 160], 0.5, [1, 0], 40, p]) for p in (True, False)]
    c += [("pointALongueur", a) for a in ([[50, 50], [50, 10], 2, [1, 0], 30, True], [[50, 50], [10, 90], 1, [0, 1], 12.5, True],
                                           [[0, 0], [0, 0], 1, [1, 0], 10, False], [[0, 0], [1, 0], None, [1, 0], 10, False],
                                           [[0, 0], [1, 0], 1, [1, 0], 0, False], [[0, 0], [1, 0], 1, [1, 0], "@NaN", False],
                                           [None, [1, 0], 1, [1, 0], 5, False], [[0, 0], [3, 4], 1, "x", 9, True])]
    fr = [{"de": "P1", "vers": "P2"}, {"de": "P2", "vers": "P3"}]
    c += [("elementsDansRectangle", [PTS, fr, {"de": "P1", "vers": "P3"}, a, b])
          for a, b in (([0, 0], [400, 400]), ([300, 100], [100, 100]), ([150, 0], [400, 400]), ([0, 0], [1, 1]))]
    c += [("elementsDansRectangle", [None, None, None, [0, 0], [1, 1]]), ("elementsDansRectangle", [PTS, fr, None, None, [1, 1]])]
    # géométrie de cote
    c += [("geometrieCote", [[100, 200], [300, 200], 24, {"ecart": 3, "depassement": 5}]), ("geometrieCote", [[300, 200], [100, 200], -24, {"boite": [40, 18]}]),
          ("geometrieCote", [[50, 50], [50, 250], 20, {"boite": [40, 18], "espace": 2}]), ("geometrieCote", [[0, 100], [100, 0], 10, {"ecart": 2, "depassement": 4, "boite": [30, 12]}]),
          ("geometrieCote", [[5, 5], [5, 5], 10]), ("geometrieCote", [[0, 0], [100, 0], None])]
    # angle
    c += [("pointApresAngle", [[100, 100], [300, 100], a, [1, 0]]) for a in (-60, 0, 33.3, 80)]
    c += [("pointApresAngle", [[300, 100], [100, 100], 30, [1, 0]]), ("pointApresAngle", [[100, 300], [100, 100], -25, [0, 1]]),
          ("pointApresAngle", [[0, 0], [100, 0], 90, [1, 0]]), ("pointApresAngle", [[0, 0], [0, 0], 30, [1, 0]]),
          ("pointApresAngle", [[0, 0], [100, 50], 10, [1, 1]])]
    c += [("geometrieAngle", [[100, 100], [200, 42.26], [1, 0], 40, {"ecartTexte": 15, "prolongement": 6}]), ("geometrieAngle", [[0, 0], [100, 50], [1, 0], 20]),
          ("geometrieAngle", [[100, 100], [0, 50], [1, 0], 20]), ("geometrieAngle", [[0, 0], [200, -1], [1, 0], 20]),
          ("geometrieAngle", [[100, 100], [100, 20], [0, 1], 30]), ("geometrieAngle", [[0, 0], [100, 50], [1, 0], 0])]
    # aimantation
    c += [("aimanter", [[105, 104], None, PTS, {}]), ("aimanter", [[200, 103], [200, 400], PTS, {}]), ("aimanter", [[302, 250], None, PTS, {}]),
          ("aimanter", [[220, 52], [0, 50], PTS, {}]), ("aimanter", [[253, 80], [250, 0], [], {}]), ("aimanter", [[-3, 20], [0, 100], [], {}]),
          ("aimanter", [[40, 101], [100, 100], [], {}]), ("aimanter", [[150, 140], [50, 100], [], {}]),
          ("aimanter", [[200, 148], [100, 100], [], {"pas15": True}]), ("aimanter", [[108, 100], None, PTS, {"zoom": 2}]),
          ("aimanter", [[112, 112], None, PTS, {"zoom": 0.5}]), ("aimanter", [[105, 104], [0, 0], PTS, {"desactive": True}]),
          ("aimanter", [[220, 130], [100, 100], PTS, {"desactive": True, "axe": [1, 0]}]), ("aimanter", [[10, 120], [100, 100], [], {"axe": [0, 1]}]),
          ("aimanter", [[200, 100], [100, 100], [], {"axe": [1, 1]}]), ("aimanter", [[100, 140], [100, 100], [], {"axe": [1, 0]}]),
          ("aimanter", [[150, 140], [50, 100], [], {"axe": [0, 0]}]), ("aimanter", [[207, 100], [100, 100], [], {"seuilAngle": 2}])]
    # lot 8 : angle + alignement, Maj avec accroche, avertissements
    proches = [{"id": "P9", "x": 203, "y": 40}, {"id": "P8", "x": 400, "y": 104}]
    c += [("aimanter", [[200, 103], [0, 100], proches, {}]), ("aimanter", [[200, 148], [100, 100], [{"id": "P1", "x": 190, "y": 5}], {"pas15": True}]),
          ("aimanter", [[101, 60], [100, 200], [{"id": "P1", "x": 30, "y": 62}], {}]), ("aimanter", [[301, 107], [100, 100], PTS, {"axe": [1, 0], "desactive": True}]),
          ("aimanter", [[105, 104], [0, 0], PTS, {"desactive": True, "zoom": 2}])]
    # lot 9 : cote parallèle à l'axe, points entraînés, jeu du tableau contre jeu dessiné
    oc = {"ecart": 3, "depassement": 5, "boite": [40, 18], "espace": 2}
    c += [("geometrieCoteAxe", [[100, 200], [300, 120], [1, 0], 24, oc]), ("geometrieCoteAxe", [[300, 120], [100, 200], [-1, 0], -24, oc]),
          ("geometrieCoteAxe", [[50, 50], [90, 250], [0, 1], 20, oc]), ("geometrieCoteAxe", [[50, 250], [10, 50], [0, -1], 20]),
          ("geometrieCoteAxe", [[100, 200], [300, 200], [1, 0], 24, oc]), ("geometrieCoteAxe", [[0, 0], [100, 60], [1, 1], 10, {}]),
          ("geometrieCoteAxe", [[5, 5], [5, 80], [1, 0], 10]), ("geometrieCoteAxe", [[0, 0], [100, 0], "x", None]),
          ("geometrieCoteAxe", [None, [100, 0], [1, 0], 10])]
    fe = [{"de": "P1", "vers": "P2"}, {"de": "P2", "vers": "P3"}, {"de": "P4", "vers": "P3"}, {"de": "P4", "vers": "P5"}, {"de": "P6", "vers": "P6"}]
    c += [("pointsEntraines", [fe, i]) for i in range(-1, 6)]
    c += [("pointsEntraines", [fe + [{"de": "P5", "vers": "P2"}], 1]), ("pointsEntraines", [None, 0])]
    termes = [{"sens": "+", "cote": 40}, {"sens": "-", "cote": 25}, {"sens": "-", "cote": 14, "angle": 0}]
    c += [("avertissementSomme", [termes, 1, 0.06, 0]), ("avertissementSomme", [termes + [{"sens": "+", "cote": 15}], 1, 0.06, 1]),
          ("avertissementSomme", [termes, 1.2, 0.06, 0]), ("avertissementSomme", [termes, "@NaN", 0.06, 0]), ("avertissementSomme", [termes, None, 0.06, 0]),
          ("avertissementSomme", [[{"sens": "+", "cote": 40 / 0.866025, "angle": 30}, {"sens": "-", "cote": 39}], 1, 0.06, 0]),
          ("avertissementSomme", [[{"sens": "+", "cote": 0}, {"sens": "-", "cote": "", "angle": 5}], 3, 0.06, 0]),
          ("avertissementSomme", [[{"sens": "-", "cote": 12.3456}], 1.25, None, 2.7])]
    c += [("avertissementJeu", [a, [0, 0], p]) for a in ("h", "v") for p in ([100, 0], [0, -100], [86.6, -50], [50, -86.6], [-3, 100], [0, 0])]
    c += [("avertissementJeu", ["h", None, [1, 1]])]
    c += [("avertissementEtalonnage", [[0, 0], [d, 0]]) for d in (5, 10, 11, 37.4, 100, 199.7, 200, 640)]
    c += [("avertissementEtalonnage", [None, [1, 1]])]
    # boucle
    jeu = {"de": "P1", "vers": "P4"}

    def fl(*paires):
        return [{"de": a, "vers": b} for a, b in paires]
    c += [("boucle", [PB, fl(("P1", "P2"), ("P2", "P3"), ("P3", "P4")), jeu]), ("boucle", [PB, fl(("P1", "P2"), ("P2", "P3")), jeu]),
          ("boucle", [PB, [], jeu]), ("boucle", [PB, fl(("P1", "P2"), ("P3", "P4")), jeu]), ("boucle", [PB, fl(("P1", "P2"), ("P3", "P2"), ("P3", "P4")), jeu]),
          ("boucle", [PB, fl(("P2", "P1"), ("P3", "P2"), ("P4", "P3")), jeu]),
          ("boucle", [PB, fl(("P1", "P2"), ("P5", "P6"), ("P2", "P3"), ("P3", "P4"), ("P2", "P6")), jeu]),
          ("boucle", [PB, fl(("P1", "P2")), None]), ("boucle", [PB, fl(("P1", "P2")), {"de": "P1", "vers": "ZZ"}]),
          ("boucle", [PB, fl(("P1", "P2"), ("P1", "P5"), ("P2", "P2")), {"de": "P1", "vers": "P6"}]),
          ("boucle", [PB, fl(("P1", "P2"), ("P1", "P5")), {"de": "P1", "vers": "P4"}]), ("boucle", [PB, fl(("P1", "P2")), {"de": "P1", "vers": "P1"}])]
    # purge, noms, identifiants, étiquette
    ent = [{"cle": "vieux", "date": 0}, {"cle": "a", "date": 5}, {"cle": "b", "date": 4}, {"cle": "c", "date": 3}, {"cle": "d"}, {"cle": "e", "date": 4}]
    c += [("clesAPurger", [ent, [], 2]), ("clesAPurger", [ent, ["vieux", None], 2]), ("clesAPurger", [ent, [], 10]), ("clesAPurger", [None, None, 5]), ("clesAPurger", [ent, [], 0])]
    lettres = [{"nom": chr(65 + i)} for i in range(26)]
    c += [("nomSuivant", [[]]), ("nomSuivant", [[{"nom": "A"}, {"nom": "C"}]]), ("nomSuivant", [lettres]), ("nomSuivant", [lettres + [{"nom": "AA"}]]),
          ("idSuivant", [[]]), ("idSuivant", [[{"id": "P1"}, {"id": "P3"}]]), ("idSuivant", [[{"id": "P2"}]])]
    c += [("coteEtiquette", [[0, 0], [0, -1], [[0, -20]]]), ("coteEtiquette", [[0, 0], [0, -1], [[0, 20]]]), ("coteEtiquette", [[0, 0], [0, -1], []]),
          ("coteEtiquette", [[0, 0], [1, 0], [[5, 0], [-5, 0]]])]
    return c


def _python(nom, args):
    try:
        return {"ok": _normaliser(getattr(py, nom)(*_conv(args)))}
    except ValueError as e:
        return {"erreur": str(e)}


def test_parite_js_python():
    cas = _cas()
    assert len(cas) >= 60
    sortie = subprocess.run(["node", "-e", PROGRAMME_NODE, str(SCRIPT)], input=json.dumps(cas), capture_output=True,
                            text=True, encoding="utf-8", timeout=60)
    assert sortie.returncode == 0, sortie.stderr
    attendu = json.loads(sortie.stdout)
    assert len(attendu) == len(cas)
    for (nom, args), js in zip(cas, attendu):
        _egal(_python(nom, args), js, f"{nom}({json.dumps(args)})")
