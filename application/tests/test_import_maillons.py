"""Import des maillons depuis un csv, un classeur Excel ou un texte collé."""

import io

import pytest
from openpyxl import Workbook

from chainecotes.core.chaine import solveurChaine
from chainecotes.core.errors import ErreurChaine
from chainecotes.services.exemples import chargerExemple
from chainecotes.services.feuille_chaine import exporterFeuilleChaine
from chainecotes.services.import_maillons import MODELE_CSV, lireMaillons
from chainecotes.services.tolerance import lireTolerance

COLLE = (
    "Maillon\tSens\tCote nominale (mm)\tISO 286\tES (mm)\tEI (mm)\tLoi\n"
    "Alésage\t+\t40\tH7\t\t\tnormale\n"
    "Cale\t-\t1,5\t\t0,02\t-0,02\tuniforme\n"
    "Arbre\t−\t38,5\t\t0\t−0,1\t\n"
)


def test_texte_colle_depuis_excel():
    r = lireMaillons(COLLE)
    assert r["erreurs"] == []
    a, c, b = r["maillons"]
    assert (a["nom"], a["sens"], a["cote"], a["iso"], a["es"]) == ("Alésage", "+", 40.0, "H7", None)
    assert (c["sens"], c["cote"], c["es"], c["ei"], c["loi"]) == ("-", 1.5, 0.02, -0.02, "uniforme")
    assert (b["sens"], b["ei"], b["loi"]) == ("-", -0.1, "normale")  # signe moins typographique, loi vide


def test_modele_csv_calcule():
    r = lireMaillons(MODELE_CSV)
    assert r["erreurs"] == [] and len(r["maillons"]) == 3 and r["maillons"][2]["materiau"] == "Acier C45"
    res = solveurChaine({"condition": {"jmin": 0, "jmax": 1}, "reglages": {}, "maillons": r["maillons"]})
    assert res["CF_nom"] == pytest.approx(40 - 1.5 - 38.5)


def test_csv_windows_et_virgule_decimale():
    texte = "Nom;Sens;Cote;ES;EI\r\nA;+;12,5;0,1;-0,1\r\nB;-;12,4;0,05;-0,05\r\n"
    r = lireMaillons(texte.encode("cp1252"))
    assert r["erreurs"] == [] and r["maillons"][0]["cote"] == 12.5


def test_tolerance_symetrique_et_cote_signee():
    r = lireMaillons("Maillon;Cote;± tolérance\nA;10;0,2\nB;-4;0,1\n")
    assert [(m["sens"], m["cote"], m["es"], m["ei"]) for m in r["maillons"]] == [
        ("+", 10.0, 0.2, -0.2),
        ("-", 4.0, 0.1, -0.1),
    ]
    assert lireMaillons("Maillon;Cote;IT\nA;10;0,2\n")["maillons"][0]["es"] == pytest.approx(0.1)


def test_feuille_exportee_se_relit():
    p = chargerExemple("reducteur_jeu_axial")
    relus = lireMaillons(exporterFeuilleChaine(p))
    assert relus["erreurs"] == [] and len(relus["maillons"]) == len(p["maillons"])
    res = solveurChaine(p)
    neuf = solveurChaine({**p, "maillons": relus["maillons"]})
    assert neuf["CF_min"] == pytest.approx(res["CF_min"]) and neuf["CF_max"] == pytest.approx(res["CF_max"])


def test_classeur_avec_titre_au_dessus():
    wb = Workbook()
    ws = wb.active
    ws.append(["Étude du jeu axial"])
    ws.append([])
    ws.append(["Désignation", "Sens", "Dimension", "Écart sup", "Écart inf"])
    ws.append(["A", "plus", 10, 0.1, -0.1])
    ws.append(["B", "moins", 9.5, 0.05, -0.05])
    ws.append([])
    ws.append(["Total", None, "ne pas lire"])
    tampon = io.BytesIO()
    wb.save(tampon)
    r = lireMaillons(tampon.getvalue())
    assert r["erreurs"] == [] and [m["nom"] for m in r["maillons"]] == ["A", "B"]


def test_erreurs_par_ligne():
    r = lireMaillons("Maillon;Sens;Cote;ES;EI;Loi;Matériau\nA;x;abc;0;0;;\nB;+;5;0;;gamma;Cuivre magique\nC;+;5;;;;\n")
    texte = " ".join(r["erreurs"])
    for attendu in ("Ligne 2", "sens", "abc", "Ligne 3", "loi", "matériau", "Ligne 4"):
        assert attendu in texte


@pytest.mark.parametrize("mauvais", ["", "Nom;Poids\nA;1\n", "Cote\n", b"PK\x03\x04pas un classeur", b"x" * 2_000_001])
def test_contenu_refuse(mauvais):
    with pytest.raises(ErreurChaine):
        lireMaillons(mauvais)


def test_limite_de_maillons():
    lignes = "Cote;ES;EI\n" + "5;0,1;-0,1\n" * 201
    with pytest.raises(ErreurChaine, match="Trop de maillons"):
        lireMaillons(lignes)


# ---------------------------------------------------------------- champ « Tolérance » unique


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("H7", {"genre": "iso", "iso": "H7"}),
        ("g6", {"genre": "iso", "iso": "g6"}),
        ("js5", {"genre": "iso", "iso": "js5"}),
        (" JS 7 ", {"genre": "iso", "iso": "JS7"}),
        ("±0,1", {"genre": "ecarts", "es": 0.1, "ei": -0.1}),
        ("+/-0.1", {"genre": "ecarts", "es": 0.1, "ei": -0.1}),
        ("± 0,05 mm", {"genre": "ecarts", "es": 0.05, "ei": -0.05}),
        ("+0,1/-0,02", {"genre": "ecarts", "es": 0.1, "ei": -0.02}),
        ("+0.1 -0.02", {"genre": "ecarts", "es": 0.1, "ei": -0.02}),
        ("+0,1-0,02", {"genre": "ecarts", "es": 0.1, "ei": -0.02}),
        ("0/-0,05", {"genre": "ecarts", "es": 0.0, "ei": -0.05}),
        ("+0,05 / 0", {"genre": "ecarts", "es": 0.05, "ei": 0.0}),
        ("−0,01 / −0,03", {"genre": "ecarts", "es": -0.01, "ei": -0.03}),
        ("", {"genre": "vide"}),
        ("   ", {"genre": "vide"}),
        (None, {"genre": "vide"}),
    ],
)
def test_tolerance_reconnue(texte, attendu):
    assert lireTolerance(texte) == attendu


@pytest.mark.parametrize(
    ("texte", "morceau"),
    [
        ("abc", "n'est pas une tolérance"),
        ("H", "n'est pas une tolérance"),
        ("0,1", "un seul nombre"),
        ("+0,1/-0,02/3", "n'est pas une tolérance"),
        ("-0,02/+0,1", "doit être au moins égal"),
        ("0,1 0,2", "doit être au moins égal"),
        ("±", "n'est pas une tolérance"),
    ],
)
def test_tolerance_refusee_avec_phrase_claire(texte, morceau):
    with pytest.raises(ErreurChaine) as e:
        lireTolerance(texte)
    assert morceau in e.value.message


def test_tolerance_iso_verifiee_a_la_cote():
    assert lireTolerance("H7", 40) == {"genre": "iso", "iso": "H7"}
    with pytest.raises(ErreurChaine):
        lireTolerance("H77", 40)  # qualité hors des tables


def test_maillon_prioritaire_sur_repere():
    r = lireMaillons("Repère;Maillon;Sens;Cote;ES;EI\nM1;Carter;+;40;0,1;0\n")
    assert r["maillons"][0]["nom"] == "Carter"


def test_colonne_tolerance():
    r = lireMaillons("Maillon;Cote;Tolérance\nA;40;H7\nB;10;±0,1\nC;10;+0,1/-0,02\nD;20;20H7\nE;5;0,2\n")
    assert not r["erreurs"]
    m = r["maillons"]
    assert m[0]["iso"] == "H7" and m[3]["iso"] == "H7"
    assert (m[1]["es"], m[1]["ei"]) == (0.1, -0.1)
    assert (m[2]["es"], m[2]["ei"]) == (0.1, -0.02)
    assert (m[4]["es"], m[4]["ei"]) == (0.2, -0.2)


def test_colonne_tolerance_illisible():
    r = lireMaillons("Maillon;Cote;Tolérance\nA;40;n'importe\n")
    assert any("n'est pas une tolérance" in e for e in r["erreurs"])


def test_cote_negative_avec_sens_plus_signalee():
    r = lireMaillons("Maillon;Sens;Cote;ES;EI\nA;+;-40;0,1;0\nB;-;-10;0,1;0\n")
    assert len(r["erreurs"]) == 1 and "Ligne 2" in r["erreurs"][0] and "négative" in r["erreurs"][0]


def test_cote_en_tete_de_tolerance():
    assert lireTolerance("20H7", 20.0) == {"genre": "iso", "iso": "H7"}
    for texte, cote, mot in (("20H7", 25.0, "diffère"), ("20H7", None, "Cote"), ("IT7", 20.0, "largeur")):
        with pytest.raises(ErreurChaine, match=mot):
            lireTolerance(texte, cote)
