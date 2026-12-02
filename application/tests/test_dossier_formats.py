"""Dossier de validation en résumé court ou complet : texte, Word, Excel et HTML disent la même chose."""

import base64
import io
import json
import re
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


# ---------------------------------------------------------------- options : sections, sensibilité, mise, logo


def _png(largeur: int = 4, hauteur: int = 2) -> bytes:
    import struct
    import zlib

    def bloc(nom: bytes, donnees: bytes) -> bytes:
        return struct.pack(">I", len(donnees)) + nom + donnees + struct.pack(">I", zlib.crc32(nom + donnees))

    ihdr = struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0)
    brut = b"".join(b"\x00" + b"\xff\x00\x00" * largeur for _ in range(hauteur))
    return b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", ihdr) + bloc(b"IDAT", zlib.compress(brut)) + bloc(b"IEND", b"")


def _images_word(octets: bytes) -> int:
    return len(Document(io.BytesIO(octets)).inline_shapes) + sum(
        len(s.header._element.xpath(".//w:drawing")) for s in Document(io.BytesIO(octets)).sections
    )


@pytest.mark.parametrize("contenu", ["resume", "complet"])
def test_options_par_defaut_ne_changent_rien(etude, contenu):
    p, b, d = etude
    sans = structureDossier(p, b, contenu, d, "01/10/2026 10:00")
    avec = structureDossier(p, b, contenu, d, "01/10/2026 10:00", {"sections": None, "logo": None, "mise": "standard"})
    assert sans == avec and "logo" not in sans and "mise" not in sans


@pytest.mark.parametrize("contenu", ["resume", "complet"])
def test_chaque_section_a_un_id_stable(etude, contenu):
    p, b, d = etude
    ids = [x["id"] for x in structureDossier(p, b, contenu, d)["sections"]]
    attendus = {
        "resume": ["cartouche", "cote_condition", "maillons", "resultats", "conclusion", "controles"],
        "complet": ["cartouche", "saisie", "resultats", "conclusion", "hypotheses", "controles", "bilan", "avertissements"],
    }
    assert ids == attendus[contenu]
    assert all(re.fullmatch(r"[a-z_]+", i) for i in ids)


def test_options_sections_filtre(etude):
    p, b, d = etude
    s = structureDossier(p, b, "complet", d, options={"sections": ["conclusion", "saisie"]})
    assert [x["id"] for x in s["sections"]] == ["saisie", "conclusion"]  # ordre du dossier, pas de la demande
    assert structureDossier(p, b, "complet", d, options={"sections": []})["sections"] == []
    with pytest.raises(ValueError):
        structureDossier(p, b, "complet", d, options={"sections": ["inexistante"]})


@pytest.mark.parametrize("contenu", ["resume", "complet"])
def test_section_sensibilite(etude, contenu):
    from chainecotes.core.sensibilite import gainSiResserre, indicesSensibilite

    p, b, d = etude
    assert "sensibilite" not in [x["id"] for x in structureDossier(p, b, contenu, d)["sections"]]
    s = structureDossier(p, b, contenu, d, options={"sections": ["resultats", "sensibilite"]})
    assert [x["id"] for x in s["sections"]] == ["resultats", "sensibilite"]
    section = s["sections"][1]
    assert section["titre"] == "Sensibilité"
    tableau = next(x for x in section["blocs"] if x["type"] == "tableau")
    indices = indicesSensibilite(b["res"])
    assert len(tableau["lignes"]) == len(indices)
    assert [ligne[0] for ligne in tableau["lignes"]] == [str(i) for i in range(1, len(indices) + 1)]  # classés par rang
    plus_influent = next(i["nom"] for i in indices if i["rang"] == 1)
    assert tableau["lignes"][0][1] == plus_influent
    gain = next(g for g, i in zip(gainSiResserre(b["res"], 0.5), indices, strict=True) if i["rang"] == 1)
    assert tableau["lignes"][0][4].valeur == pytest.approx(gain["gainSigmaPct"])
    assert plus_influent in enTexte(s) and plus_influent in _texteWord(enWord(s))
    assert plus_influent in "\n".join(str(c.value) for c in _cases(enExcel(s)))


def test_mise_revue_ajoute_seulement_des_champs(etude):
    p, b, d = etude
    standard = structureDossier(p, b, "resume", d, "01/10/2026 10:00")
    revue = structureDossier(p, b, "resume", d, "01/10/2026 10:00", {"mise": "revue"})
    assert revue["sections"][0]["id"] == "revue" and revue["sections"][1:] == standard["sections"]
    cases = [c for t in revue["sections"][0]["blocs"] for ligne in t["lignes"] for c in ligne]
    assert {"Relecteur", "Date de revue", "Visa"} <= set(cases)
    assert "Relecteur" in _texteWord(enWord(revue)) and "Relecteur" not in _texteWord(enWord(standard))
    with pytest.raises(ValueError):
        structureDossier(p, b, "resume", d, options={"mise": "autre"})


def test_logo_valide_en_entete_word(etude):
    p, b, d = etude
    logo = _png()
    s = structureDossier(p, b, "resume", d, options={"logo": logo})
    assert s["logo"] == logo
    assert _images_word(enWord(s)) == 1
    assert _images_word(enWord(structureDossier(p, b, "resume", d), logo=logo)) == 1
    assert _images_word(enWord(structureDossier(p, b, "resume", d))) == 0
    assert "logo" not in json.dumps(p) and "logo" not in p  # le .json d'étude ne reçoit jamais le logo


@pytest.mark.parametrize(
    "logo",
    [b"GIF89a" + b"\x00" * 50, b"pas une image", b"", b"\x89PNG\r\n\x1a\n" + b"\x00" * 300_000, "texte", 12],
)
def test_logo_invalide_ignore_sans_planter(etude, logo):
    p, b, d = etude
    s = structureDossier(p, b, "resume", d, options={"logo": logo})
    assert "logo" not in s
    assert _images_word(enWord(s, logo=logo)) == 0


def test_logo_png_corrompu_ignore(etude):
    p, b, d = etude
    corrompu = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40  # en-tête correct, contenu illisible
    octets = enWord(structureDossier(p, b, "resume", d), logo=corrompu)
    assert octets[:2] == b"PK" and _images_word(octets) == 0


def test_pont_dossier_options_et_logo():
    """Page web : options JSON de sections et de mise, logo en base64 (Word seulement), jamais dans le JSON renvoyé."""
    import pont

    donnees = json.loads(pont.dossierOptionsDonnees())
    assert [s["id"] for s in donnees["sections"]][:2] == ["cartouche", "saisie"] and "sensibilite" in [s["id"] for s in donnees["sections"]]
    assert [m["id"] for m in donnees["mises"]] == ["standard", "revue"] and donnees["logoMax"] == 200 * 1024

    texte = json.dumps({**chargerExemple("ajustements_h7_h6_n7"), "cartouche": CARTOUCHE})
    options = json.dumps({"sections": ["resultats", "sensibilite", "conclusion"], "mise": "revue"})
    r = json.loads(pont.dossier(texte, options))
    assert "SENSIBILITÉ" in r["contenus"]["resume"]["texte"] and "Relecteur" in r["contenus"]["resume"]["texte"]
    assert "CONTRÔLES" not in r["contenus"]["complet"]["texte"]
    logo = _png()
    avec = base64.b64decode(json.loads(pont.dossierFichier(texte, "resume", "docx", options, base64.b64encode(logo).decode()))["base64"])
    sans = base64.b64decode(json.loads(pont.dossierFichier(texte, "resume", "docx", options))["base64"])
    illisible = base64.b64decode(json.loads(pont.dossierFichier(texte, "resume", "docx", options, "pas du base64 !"))["base64"])
    assert _images_word(avec) == 1 and _images_word(sans) == 0 and _images_word(illisible) == 0
    assert "erreur" in json.loads(pont.dossier(texte, json.dumps({"sections": ["inconnue"]})))
    assert "erreur" in json.loads(pont.dossier(texte, "[1]"))


def test_pont_options_alignees_sur_dossier_formats():
    """Les listes écrites dans pont.py (sans importer jinja2) suivent celles de dossier_formats."""
    import pont
    from chainecotes.services import dossier_formats as f

    donnees = json.loads(pont.dossierOptionsDonnees())
    assert tuple(s["id"] for s in donnees["sections"]) == f.IDS_SECTIONS
    assert tuple(m["id"] for m in donnees["mises"]) == f.MISES and donnees["logoMax"] == f.LOGO_TAILLE_MAX


def test_pont_dossier_depart_est_la_page_interactive():
    """Sans options, ou avec la sélection de départ, le dossier complet reste la page de validation.py (graphiques Plotly)."""
    import pont

    texte = json.dumps(chargerExemple("ajustements_h7_h6_n7"))
    donnees = json.loads(pont.dossierOptionsDonnees())
    assert "sensibilite" not in donnees["defaut"] and set(donnees["defaut"]) <= {s["id"] for s in donnees["sections"]}
    sans = json.loads(pont.dossier(texte))["contenus"]["complet"]
    depart = json.loads(pont.dossier(texte, json.dumps({"sections": donnees["defaut"], "mise": "standard"})))["contenus"]["complet"]
    assert "plotly-graph-div" in sans["html"] and "plotly-graph-div" in depart["html"]  # page interactive (identifiants aléatoires : pas d'égalité)
    assert "SENSIBILITÉ" not in sans["texte"]

    avec = json.loads(pont.dossier(texte, json.dumps({"sections": [*donnees["defaut"], "sensibilite"], "mise": "standard"})))["contenus"]["complet"]
    assert "SENSIBILITÉ" in avec["texte"] and "Sensibilité" in avec["apercu"]
    assert "plotly-graph-div" not in avec["html"]  # dossier choisi : page des sections, plus la page interactive de départ


def test_pont_dossier_sections_absentes_du_contenu_ignorees():
    """Une section cochée absente d'un contenu est ignorée avec un message clair, jamais une erreur « inconnu »."""
    import pont

    texte = json.dumps(chargerExemple("ajustements_h7_h6_n7"))
    r = json.loads(pont.dossier(texte, json.dumps({"sections": ["cartouche", "saisie", "resultats", "bilan"], "mise": "standard"})))
    assert "erreur" not in r
    resume, complet = r["contenus"]["resume"], r["contenus"]["complet"]
    assert "Saisie" in resume["note"] and "Bilan" in resume["note"] and "ignorées" in resume["note"] and complet["note"] == ""
    seul = json.loads(pont.dossier(texte, json.dumps({"sections": ["saisie"], "mise": "standard"})))["contenus"]["resume"]
    assert "vide" in seul["note"] and seul["texte"] and seul["apercu"]
    assert json.loads(pont.dossier(texte))["contenus"]["resume"]["note"] == ""
