"""Collage de cellules d'un tableur sur le site (docs/js/chaine.js) : bloc « collage » exécuté sous Node sans navigateur."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[2] / "docs"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node absent")


def node(code: str):
    def extrait(fichier, debut, fin):
        source = (SITE / fichier).read_text(encoding="utf-8")
        return source[source.index(debut):source.index(fin)]

    nombres = extrait("app.js", "// ---------- nombres et textes", "const echapper")
    bloc = extrait("js/chaine.js", "// ---------- collage depuis un tableur", "// ---------- sauvegarde automatique")
    programme = (
        "const ecartsEcrits = (r) => ({ iso: '', es: String(r.es), ei: String(r.ei) });\n"
        f"const App = (() => {{ {nombres}\nreturn {{ nombre, sansMilliers }}; }})();\n"
        "const MAILLON_VIDE = { nom: '', sens: '+', cote: '', es: '', ei: '', iso: '' };\n"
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


# ---------- cellules vides : les colonnes restent en place ----------

@pytest.mark.parametrize("texte, attendu", [
    ("A\t+\t40\t\t-0,1", {"nom": "A", "sens": "+", "cote": "40", "ei": "-0,1"}),  # ES vide
    ("A\t+\t\t0,1\t-0,1", {"nom": "A", "sens": "+", "es": "0,1", "ei": "-0,1"}),  # cote vide
    ("\t+\t40\t0,1\t-0,1", {"sens": "+", "cote": "40", "es": "0,1", "ei": "-0,1"}),  # commence par une tabulation
    ("\t\t40\t\t-0,1", {"cote": "40", "ei": "-0,1"}),
    ("A\t+\t40\t\t0,1\t-0,1", {"nom": "A", "sens": "+", "cote": "40", "es": "0,1", "ei": "-0,1"}),  # colonne ISO vide
    ("A\t+\t40\t\t\t-0,1", {"nom": "A", "sens": "+", "cote": "40", "ei": "-0,1"}),  # colonne ISO et ES vides
    ("A;+;40;;-0,1", {"nom": "A", "sens": "+", "cote": "40", "ei": "-0,1"}),
    ("A;+;1 250,00;0,1;-0,1", {"nom": "A", "sens": "+", "cote": "1250,00", "es": "0,1", "ei": "-0,1"}),
    ("A\t+\t40\t0,1;-0,1", {"nom": "A", "sens": "+", "tol": "0,1;-0,1", "cote": "40"}),  # « ; » dans une cellule
])
def test_cellule_vide_garde_la_colonne(texte, attendu):
    assert collage(texte) == [attendu]


def test_cellules_vides_sur_plusieurs_lignes():
    assert collage("A\t+\t40\t0,1\t-0,1\r\nB\t-\t\t0,2\t\r\nC\t-\t12\t\t-0,3") == [
        {"nom": "A", "sens": "+", "cote": "40", "es": "0,1", "ei": "-0,1"},
        {"nom": "B", "sens": "-", "es": "0,2"},
        {"nom": "C", "sens": "-", "cote": "12", "ei": "-0,3"},
    ]


@pytest.mark.parametrize("texte, attendu", [
    ("A\t40\nB\t+\t30", [{"nom": "A", "cote": "40"}, {"nom": "B", "sens": "+", "cote": "30"}]),
    ("40\t0,1\t-0,1", [{"cote": "40", "es": "0,1", "ei": "-0,1"}]),
    ("A\t+\th7\t40", [{"nom": "A", "sens": "+", "iso": "h7", "cote": "40"}]),
])
def test_sans_cellule_vide_inchange(texte, attendu):
    assert collage(texte) == attendu


def test_cellule_vide_ne_modifie_pas_le_champ():
    ligne = node("const l = collage('A\\t+\\t\\t0,2\\t')[0]; return fusionLigne({ cote: '40', ei: '-0.1', iso: '' }, l, false);")
    assert ligne["cote"] == "40" and ligne["es"] == "0,2" and ligne["ei"] == "-0.1"
    iso = node("const l = collage('A\\t+\\t50')[0]; const m = collage('A\\t\\t50')[0]; return [fusionLigne({ iso: 'h7' }, l, false).iso, fusionLigne({ iso: 'h7' }, m, false).iso];")
    assert iso == ["", "h7"]


@pytest.mark.parametrize("texte, tableau", [("A;+;40", True), ("40\t1", True), ("40\n41", True), ("0,1;-0,1", False), ("1 250,00", False), ("40\r\n", False)])
def test_texte_colle_reparti_dans_le_tableau(texte, tableau):
    assert node(f"return estTableau({json.dumps(texte)});") is tableau


# ---------- une seule cellule : nombre() de la page ----------

@pytest.mark.parametrize("saisie, lu", [
    ("1 250,00", 1250), ("1\u00a0250,5", 1250.5), ("1\u202f000", 1000), ("1.250,00", 1250), ("\u22121 250", -1250),
    ("1.250", 1.25), ("0,1", 0.1), ("", ""), ("12 5", "12 5"), ("abc", "abc"),
])
def test_nombre_dans_une_seule_cellule(saisie, lu):
    assert node(f"return App.nombre({json.dumps(saisie)});") == lu
