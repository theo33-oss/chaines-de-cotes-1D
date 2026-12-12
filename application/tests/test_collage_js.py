"""Collage de cellules d'un tableur sur le site (docs/js/chaine.js) : bloc « collage » exécuté sous Node sans navigateur."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "docs" / "js" / "chaine.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node absent")


def node(code: str):
    source = SCRIPT.read_text(encoding="utf-8")
    bloc = source[source.index("// ---------- collage depuis un tableur"):source.index("// ---------- sauvegarde automatique")]
    programme = (
        "const ecartsEcrits = (r) => ({ iso: '', es: String(r.es), ei: String(r.ei) });\n"
        f"{bloc}\nconsole.log(JSON.stringify((() => {{ {code} }})()));"
    )
    sortie = subprocess.run(["node", "-"], input=programme, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert sortie.returncode == 0, sortie.stderr
    return json.loads(sortie.stdout)


def collage(texte: str):
    return node(f"return collage({json.dumps(texte)});")


@pytest.mark.parametrize("cellule, lue", [
    ("1 250,00", "1250,00"),
    ("1 000,00", "1000,00"),
    ("1 250,00", "1250,00"),
    ("1 250,5", "1250,5"),
    ("1 250", "1250"),
    ("12 000 000,1", "12000000,1"),
    ("1.250,00", "1250,00"),
    ("1.250.000", "1250000"),
    ("−1 250,00", "-1250,00"),
    ("1.250", "1.250"),  # un seul point, sans virgule : décimale
    ("0,1", "0,1"),
])
def test_milliers_lus_comme_une_seule_cote(cellule, lue):
    assert collage(f"A\t+\t{cellule}\t0,1\t-0,1") == [{"nom": "A", "sens": "+", "cote": lue, "es": "0,1", "ei": "-0,1"}]


@pytest.mark.parametrize("tol", ["0,1 / -0,1", "0,1/-0,1", "0,1;-0,1", "+0,1 -0,1", "0,1 -0,1", "±0,1", "+/- 0,1", "0 -0,1"])
def test_tolerance_en_une_cellule_gardee(tol):
    assert collage(f"A\t-\t1 250,00\t{tol}") == [{"nom": "A", "sens": "-", "tol": tol, "cote": "1250,00"}]


def test_fins_de_ligne_windows_cellules_vides_et_titres():
    assert collage("Maillon\tSens\tCote\tES\tEI\r\nA\t+\t1 250,00\t\t0,1\t-0,1\r\nB\t-\t40\th7\t\t\r\n\r\n") == [
        {"nom": "A", "sens": "+", "cote": "1250,00", "es": "0,1", "ei": "-0,1"},
        {"nom": "B", "sens": "-", "iso": "h7", "cote": "40"},
    ]


def test_tolerance_refusee_avant_la_cote_rien_de_decale():
    ligne = node("const l = collage('A\\t+\\t-0,1/0,1\\t40\\t5')[0]; poserToleranceCollee(l, { erreur: 'x' }); return l;")
    assert ligne == {"nom": "A", "sens": "+"}


def test_tolerance_refusee_apres_la_cote_la_cote_reste():
    ligne = node("const l = collage('A\\t+\\t40\\t-0,1/0,1')[0]; poserToleranceCollee(l, { erreur: 'x' }); return l;")
    assert ligne == {"nom": "A", "sens": "+", "cote": "40"}


def test_tolerance_acceptee_ecrite():
    ligne = node("const l = collage('A\\t+\\t\\u00b10,1\\t40')[0]; poserToleranceCollee(l, { es: 0.1, ei: -0.1 }); return l;")
    assert ligne == {"nom": "A", "sens": "+", "cote": "40", "iso": "", "es": "0.1", "ei": "-0.1"}
