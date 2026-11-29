"""Dossier de validation en résumé court ou complet : texte, Word, Excel et HTML disent la même chose."""

import base64
import io
import json
import sys
from pathlib import Path

import pytest
from docx import Document
from openpyxl import load_workbook

from chainecotes.services.calcul import calculerChaine
from chainecotes.services.dossier_formats import Nombre, enExcel, enHtml, enTexte, enWord, pageHtml, structureDossier
from chainecotes.services.exemples import chargerExemple, listeExemples
from chainecotes.services.validation import dossierValidation

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "docs"))

CARTOUCHE = {
    "projet": "Réducteur R12",
    "indice": "B",
    "auteur": "T. Brun",
    "revisions": [{"indice": "A", "date": "2026-10-01", "auteur": "T. Brun", "objet": "Création"}],
}
SECTIONS = {
    "resume": ["Cartouche", "Cote condition", "Maillons", "Résultats", "Conclusion", "Contrôles"],
    "complet": [
        "Cartouche",
        "Saisie",
        "Résultats",
        "Conclusion",
        "Hypothèses",
        "Contrôles",
        "Bilan",
        "Avertissements",
    ],
}


@pytest.fixture(scope="module")
def etude():
    p = {**chargerExemple("ajustements_h7_h6_n7"), "cartouche": CARTOUCHE}
    b = calculerChaine(p, n=5000)
    return p, b, dossierValidation(p, b)


def _texteWord(octets: bytes) -> str:
    d = Document(io.BytesIO(octets))
    cases = [c.text for t in d.tables for ligne in t.rows for c in ligne.cells]
    return "\n".join([p.text for p in d.paragraphs] + cases)


def _cases(octets: bytes):
    classeur = load_workbook(io.BytesIO(octets))
    return [c for ws in classeur for ligne in ws.iter_rows() for c in ligne if c.value is not None]


@pytest.mark.parametrize("contenu", ["resume", "complet"])
def test_les_quatre_formats_disent_la_meme_chose(etude, contenu):
    p, b, d = etude
    s = structureDossier(p, b, contenu, d, "01/10/2026 10:00")
    assert [x["titre"] for x in s["sections"]] == SECTIONS[contenu]
    excel = enExcel(s)
    sorties = {
        "texte": enTexte(s),
        "word": _texteWord(enWord(s)),
        "excel": "\n".join(str(c.value) for c in _cases(excel)),
        "html": pageHtml(s),
    }
    for nom, sortie in sorties.items():
        mots = ("Réducteur R12", "Alésage", "Arbre", "Entretoise", "Pire des cas", "Monte-Carlo", "Création")
        for mot in (*mots, d["bilan"]):
            assert mot in sortie, (nom, mot)
        assert ("Chaîne linéaire à une dimension" in sortie) == (contenu == "complet"), nom
    assert load_workbook(io.BytesIO(excel)).sheetnames == SECTIONS[contenu]
    assert sorties["html"].startswith("<!doctype html>") and "<script" not in sorties["html"]


@pytest.mark.parametrize("contenu", ["resume", "complet"])
def test_nombres_francais_dans_les_textes_et_vrais_nombres_dans_excel(etude, contenu):
    p, b, d = etude
    s = structureDossier(p, b, contenu, d)
    mini = b["verdicts"]["pireCas"]["min"]
    assert "1,0080" in enTexte(s) and "1,0080" in enHtml(s) and "1,0080" in _texteWord(enWord(s))
    nombres = [c for c in _cases(enExcel(s)) if c.data_type == "n"]
    assert any(c.value == pytest.approx(mini, abs=1e-12) and c.number_format == "0.0000" for c in nombres)


def test_complet_contient_tous_les_controles(etude):
    p, b, d = etude
    s = structureDossier(p, b, "complet", d)
    section = next(x for x in s["sections"] if x["titre"] == "Contrôles")
    assert sum(len(x["lignes"]) for x in section["blocs"] if x["type"] == "tableau") == d["nTotal"]
    texte = enTexte(s)
    assert all(c["nom"] in texte for c in d["controles"])


def test_ecart_signale_dans_les_deux_contenus(etude):
    p, b, _ = etude
    faux = {**b, "res": {**b["res"], "CF_max": b["res"]["CF_max"] * 1.01}}
    d = dossierValidation(p, faux)
    for contenu in ("resume", "complet"):
        t = enTexte(structureDossier(p, faux, contenu, d))
        assert "écart(s) à examiner" in t and "J max" in t and "ÉCART" in t


@pytest.mark.parametrize("contenu", ["resume", "complet"])
def test_aucune_formule_et_html_echappe(contenu):
    p = chargerExemple("ajustements_h7_h6_n7")
    noms = ['=HYPERLINK("http://x";"y")', "+cmd|calc", "@SOMME(A1)\x01"]
    for m, nom in zip(p["maillons"], noms, strict=True):
        m["nom"] = nom
    p["condition"]["nom"] = "-2+3<img src=x>"
    p["cartouche"] = {"projet": "=1+1", "commentaire": "<script>alert(1)</script>"}
    s = structureDossier(p, calculerChaine(p, n=500), contenu)
    cases = _cases(enExcel(s))
    assert not [c.value for c in cases if c.data_type == "f"]
    textes = [c.value for c in cases if isinstance(c.value, str)]
    assert "'=1+1" in textes and "'+cmd|calc" in textes and "'@SOMME(A1)" in textes
    assert not [t for t in textes if t.startswith(("=", "@"))]
    page = pageHtml(s)
    assert "<script" not in page and "<img" not in page and "&lt;img src=x&gt;" in page
    assert "@SOMME(A1)" in _texteWord(enWord(s))


@pytest.mark.parametrize("ident", [e["id"] for e in listeExemples()])
def test_tous_les_exemples_dans_tous_les_formats(ident):
    p = chargerExemple(ident)
    b = calculerChaine(p, n=500)
    d = dossierValidation(p, b)
    for contenu in ("resume", "complet"):
        s = structureDossier(p, b, contenu, d)
        assert enTexte(s) and enHtml(s)
        assert enWord(s)[:2] == b"PK" and enExcel(s)[:2] == b"PK"
        assert "nan" not in enTexte(s).split()


def test_sans_limite_ni_cartouche():
    p = chargerExemple("tableau_depart")
    p["condition"]["jmin"] = p["condition"]["jmax"] = None
    s = structureDossier(p, calculerChaine(p, n=500), "resume")
    t = enTexte(s)
    assert s["sections"][0]["titre"] == "Cote condition"
    assert "aucune" in t and "Sans limite" in t and "Cpk" not in t and "hors tolérance" not in t.lower()


def test_contenu_inconnu(etude):
    with pytest.raises(ValueError):
        structureDossier(etude[0], etude[1], "autre", etude[2])


def test_nombre():
    assert str(Nombre(1.5)) == "1,5000" and str(Nombre(float("inf"))) == "+∞" and str(Nombre(1e-6, "ppm")) == "< 0,001"


def test_pont_dossier_et_fichiers():
    import pont

    p = {**chargerExemple("ajustements_h7_h6_n7"), "cartouche": CARTOUCHE}
    texte = json.dumps(p)
    r = json.loads(pont.dossier(texte))
    assert set(r["contenus"]) == {"resume", "complet"} and r["nOk"] == r["nTotal"]
    for contenu in ("resume", "complet"):
        sortie = r["contenus"][contenu]
        assert sortie["apercu"] and sortie["texte"] and sortie["html"].lstrip().lower().startswith("<!doctype html>")
        for genre in ("docx", "xlsx"):
            f = json.loads(pont.dossierFichier(texte, contenu, genre))
            assert base64.b64decode(f["base64"])[:2] == b"PK"
    pont._dossierGarde.update(cle=None, structures=None)  # rien de gardé : le dossier est refait
    assert "base64" in json.loads(pont.dossierFichier(texte, "resume", "docx"))
    p["maillons"] = []
    assert "erreur" in json.loads(pont.dossierFichier(json.dumps(p), "resume", "docx"))
