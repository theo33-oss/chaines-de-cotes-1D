"""Fichiers : aller-retour JSON des problèmes, refus des fichiers invalides, exports xlsx et csv."""

import copy
import io
import json

import pandas as pd
import pytest

from chainecotes.core.errors import ErreurChaine
from chainecotes.services.calcul import calculerChaine
from chainecotes.services.exemples import chargerExemple, listeExemples
from chainecotes.services.projet_io import (
    exporterProbleme,
    exporterProjet,
    exporterResultatsCsv,
    exporterResultatsXlsx,
    importerProbleme,
    importerProjet,
)
from chainecotes.services.tolerance import lireTolerance

IDS = [e["id"] for e in listeExemples()]


@pytest.mark.parametrize("ident", IDS)
def test_aller_retour_exact(ident):
    p = chargerExemple(ident)
    texte = exporterProbleme(p)
    d = json.loads(texte)
    assert d["application"] == "chaines-de-cotes-1d" and d["version"] == 1
    assert importerProbleme(texte) == p


def test_nan_exporte_en_null():
    p = chargerExemple("ajustements_h7_h6_n7")
    p["maillons"][0]["es"] = float("nan")
    assert importerProbleme(exporterProbleme(p))["maillons"][0]["es"] is None


def _enveloppe(**modif):
    d = {"application": "chaines-de-cotes-1d", "version": 1, "probleme": chargerExemple("tableau_depart")}
    d.update(modif)
    return d


def _avec(chemin, valeur):
    """Enveloppe valide dont le champ « chemin » (liste de clés) vaut valeur (supprimé si valeur est _SUPPR)."""
    d = _enveloppe()
    cible = d["probleme"]
    for cle in chemin[:-1]:
        cible = cible[cle]
    if valeur is _SUPPR:
        del cible[chemin[-1]]
    else:
        cible[chemin[-1]] = valeur
    return d


_SUPPR = object()

CAS_INVALIDES = {
    "json_illisible": "{pas du json",
    "pas_un_dict": json.dumps([1, 2]),
    "autre_application": json.dumps(_enveloppe(application="MecaStruct RdM Pro")),
    "version_future": json.dumps(_enveloppe(version=2)),
    "version_texte": json.dumps(_enveloppe(version="1")),
    "cle_inconnue_enveloppe": json.dumps(_enveloppe(extra=1)),
    "cle_inconnue_probleme": json.dumps(_avec(["id"], "x")),
    "probleme_absent": json.dumps({"application": "chaines-de-cotes-1d", "version": 1}),
    "condition_absente": json.dumps(_avec(["condition"], _SUPPR)),
    "reglages_absents": json.dumps(_avec(["reglages"], _SUPPR)),
    "maillons_absents": json.dumps(_avec(["maillons"], _SUPPR)),
    "condition_liste": json.dumps(_avec(["condition"], [1])),
    "reglages_texte": json.dumps(_avec(["reglages"], "x")),
    "maillons_dict": json.dumps(_avec(["maillons"], {"a": 1})),
    "maillon_pas_dict": json.dumps(_avec(["maillons", 0], 3)),
    "trop_de_maillons": json.dumps(_avec(["maillons"], [chargerExemple("tableau_depart")["maillons"][0]] * 201)),
    "nan": json.dumps(_avec(["maillons", 0, "cote"], float("nan"))),
    "infini": json.dumps(_avec(["condition", "jmin"], float("inf"))),
    "cote_texte": json.dumps(_avec(["maillons", 0, "cote"], "100")),
    "cote_booleen": json.dumps(_avec(["maillons", 0, "cote"], True)),
    "cote_absente": json.dumps(_avec(["maillons", 0, "cote"], _SUPPR)),
    "cote_vide": json.dumps(_avec(["maillons", 0, "cote"], None)),
    "sens": json.dumps(_avec(["maillons", 0, "sens"], "x")),
    "loi": json.dumps(_avec(["maillons", 0, "loi"], "gaussienne")),
    "modeT": json.dumps(_avec(["reglages", "modeT"], "variable")),
    "kSigma_texte": json.dumps(_avec(["reglages", "kSigma"], "3")),
    "texte_long": json.dumps(_avec(["maillons", 0, "nom"], "x" * 201)),
    "nom_condition_nombre": json.dumps(_avec(["condition", "nom"], 3)),
    "cle_inconnue_maillon": json.dumps(_avec(["maillons", 0, "couleur"], "rouge")),
}


@pytest.mark.parametrize("cas", CAS_INVALIDES)
def test_import_refuse(cas):
    with pytest.raises(ErreurChaine) as e:
        importerProbleme(CAS_INVALIDES[cas])
    assert e.value.message.startswith("Fichier non reconnu : ")


def test_import_accepte_vides_et_200_maillons():
    d = _enveloppe()
    d["probleme"]["condition"]["jmin"] = None
    d["probleme"]["reglages"]["tservice"] = None
    d["probleme"]["maillons"] = [copy.deepcopy(d["probleme"]["maillons"][0]) for _ in range(200)]
    d["probleme"]["maillons"][0].update(nom=None, iso=None, es=None, materiau=None, alpha=None, tservice=None)
    d["probleme"]["maillons"][1]["nom"] = "x" * 200
    assert importerProbleme(json.dumps(d)) == d["probleme"]


@pytest.fixture(scope="module")
def bundles():
    return {i: calculerChaine(chargerExemple(i), n=5000) for i in ("ajustements_h7_h6_n7", "thermique_alu_acier")}


def test_xlsx_relu(bundles):
    b = bundles["ajustements_h7_h6_n7"]
    feuilles = pd.read_excel(io.BytesIO(exporterResultatsXlsx(b)), sheet_name=None)
    assert list(feuilles) == ["Synthèse", "Maillons", "Contributions", "Monte-Carlo"]
    m = feuilles["Maillons"]
    assert list(m["Maillon"]) == b["res"]["Nom"]
    assert m["Cote moyenne (mm)"].tolist() == pytest.approx(list(b["res"]["C_moy"]))
    assert m["Intervalle de tolérance IT (mm)"].tolist() == pytest.approx(list(b["res"]["IT"]))
    s = feuilles["Synthèse"].set_index("Grandeur")["Valeur"]
    assert float(s["Jeu moyen"]) == pytest.approx(b["res"]["CF_moy"])
    assert float(s["Cpk"]) == pytest.approx(b["verdicts"]["cpk"])
    assert s["Verdict au pire des cas"] == "non conforme"
    c = feuilles["Contributions"]
    assert c["Part de la variance (%)"].sum() == pytest.approx(100)
    mc = feuilles["Monte-Carlo"].set_index("Grandeur")["Valeur"]
    assert int(mc["Nombre de tirages"]) == 5000
    assert float(mc["Hors tolérance simulé"]) == pytest.approx(b["mc"]["ppm"])


def test_xlsx_sans_monte_carlo(bundles):
    b = bundles["thermique_alu_acier"]
    assert b["mc"] is None
    feuilles = pd.read_excel(io.BytesIO(exporterResultatsXlsx(b)), sheet_name=None)
    assert "non calculé" in str(feuilles["Monte-Carlo"]["Valeur"][0])


def test_xlsx_neutralise_formule():
    p = chargerExemple("ajustements_h7_h6_n7")
    p["maillons"][0]["nom"] = "=1+1"
    b = calculerChaine(p, monteCarlo=False)
    m = pd.read_excel(io.BytesIO(exporterResultatsXlsx(b)), sheet_name="Maillons")
    assert m["Maillon"][0] == "'=1+1"


def test_csv_relu(bundles):
    b = bundles["ajustements_h7_h6_n7"]
    brut = exporterResultatsCsv(b)
    assert brut.startswith(b"\xef\xbb\xbf")
    texte = brut.decode("utf-8-sig")
    maillons, synthese = texte.split("\r\n\r\n")
    m = pd.read_csv(io.StringIO(maillons), sep=";", decimal=",")
    assert list(m["Maillon"]) == b["res"]["Nom"]
    assert m["Cote moyenne (mm)"].tolist() == pytest.approx(list(b["res"]["C_moy"]))
    s = pd.read_csv(io.StringIO(synthese), sep=";").set_index("Grandeur")["Valeur"]
    assert float(s["Jeu moyen"].replace(",", ".")) == pytest.approx(b["res"]["CF_moy"])
    assert "Limite basse Jmin" in s.index


def test_import_refuse_une_chaine_sans_maillon():
    import pytest

    from chainecotes.core.errors import ErreurChaine
    from chainecotes.services.exemples import chargerExemple
    from chainecotes.services.projet_io import exporterProbleme, importerProbleme

    p = chargerExemple("tableau_depart")
    p["maillons"] = []
    with pytest.raises(ErreurChaine, match="aucun maillon"):
        importerProbleme(exporterProbleme(p))


def test_inclinaison_de_l_image_relue():
    """imageAngle (page web : inclinaison de la silhouette d'une pièce) est enregistré et relu, sans effet sur le calcul."""
    p = chargerExemple("ajustements_h7_h6_n7")
    p["maillons"][0]["image"] = "arbre"
    p["maillons"][0]["imageAngle"] = 30.0
    assert importerProbleme(exporterProbleme(p))["maillons"][0]["imageAngle"] == 30.0
    p["maillons"][0]["imageAngle"] = "oblique"
    with pytest.raises(ErreurChaine):
        importerProbleme(exporterProbleme(p))


@pytest.mark.parametrize("texte", ["±0,1", "+0,1/-0,02", "0/-0,05", "+0.1 -0.02"])
def test_fichier_identique_tolerance_ou_ecarts_saisis(texte):
    """Le champ « Tolérance » écrit ES et EI : le fichier d'étude est le même qu'avec les écarts saisis à la main."""
    lu = lireTolerance(texte)
    a, b = chargerExemple(IDS[0]), chargerExemple(IDS[0])
    a["maillons"][0].update(iso="", es=lu["es"], ei=lu["ei"])
    b["maillons"][0].update(iso="", es=float(lu["es"]), ei=float(lu["ei"]))
    assert exporterProbleme(a) == exporterProbleme(b)
    assert importerProbleme(exporterProbleme(a))["maillons"][0]["es"] == lu["es"]


def test_fichier_identique_tolerance_iso_ou_designation_saisie():
    a, b = chargerExemple(IDS[0]), chargerExemple(IDS[0])
    for p, texte in ((a, "H7"), (b, "H7")):
        iso = lireTolerance(texte)["iso"]
        p["maillons"][0].update(iso=iso, es=None, ei=None)
    assert exporterProbleme(a) == exporterProbleme(b)


# ---------------------------------------------------------------- bloc facultatif « pieces » (saisie par pièces du site)

PIECES = {
    "cotes": [
        {"piece": "Carter", "de": "a", "vers": "b", "cote": "100,0", "iso": "", "es": "0,05", "ei": -0.05, "loi": "normale",
         "nom": "Carter", "lien": 0},
        {"piece": "Arbre", "de": "a", "vers": "b", "cote": 99, "iso": "h7", "es": "", "ei": "", "loi": "uniforme", "nom": "Arbre",
         "lien": 1},
    ],
    "contacts": [{"a": "Carter.b", "b": "Arbre.b"}],
    "depart": "Carter.a",
    "arrivee": "Arbre.a",
    "choix": 1,
}


def _etude_avec_pieces(pieces=None):
    p = chargerExemple("tableau_depart")
    p["pieces"] = copy.deepcopy(PIECES if pieces is None else pieces)
    return p


def test_pieces_aller_retour_exact():
    """Étude avec pièces : le bloc revient tel quel, à l'ouverture comme à l'enregistrement suivant (bureau compris)."""
    p = _etude_avec_pieces()
    texte = exporterProjet(p)
    d = json.loads(texte)
    assert d["version"] == 1 and d["probleme"]["pieces"] == PIECES
    relu = importerProjet(texte)
    assert relu["probleme"] == p
    assert exporterProjet(relu["probleme"], relu["revisions"]) == texte  # ouvrir puis enregistrer : mêmes octets


def test_pieces_bureau_ouvre_modifie_et_enregistre_en_gardant_le_bloc():
    """Le bureau garde le dict de l'étude, retouche des champs sur place (cartouche, écarts) et réécrit le même bloc."""
    relu = importerProjet(exporterProjet(_etude_avec_pieces()))["probleme"]
    relu["cartouche"] = {"projet": "Essai"}
    relu["maillons"][0]["es"] = 0.07
    apres = importerProjet(exporterProjet(relu))["probleme"]
    assert apres["pieces"] == PIECES and apres["maillons"][0]["es"] == 0.07


@pytest.mark.parametrize("ident", IDS)
def test_etude_sans_pieces_inchangee_octet_pour_octet(ident):
    """Un fichier sans pièces n'en gagne pas : ouvrir puis enregistrer redonne exactement le même texte."""
    p = chargerExemple(ident)
    texte = exporterProjet(p)
    relu = importerProjet(texte)
    assert "pieces" not in relu["probleme"]
    assert exporterProjet(relu["probleme"], relu["revisions"]) == texte
    assert texte == exporterProbleme(p)


def test_pieces_bloc_vide_ou_minimal_accepte():
    assert importerProbleme(exporterProbleme(_etude_avec_pieces({"cotes": [], "contacts": []})))["pieces"]["cotes"] == []
    c = {"loi": "normale"}  # cote ajoutée à la main, rien d'autre de saisi
    assert importerProbleme(exporterProbleme(_etude_avec_pieces({"cotes": [c], "contacts": [{}]})))["pieces"]["contacts"] == [{}]


def _pieces_avec(modif):
    p = copy.deepcopy(PIECES)
    modif(p)
    return p


CAS_PIECES_INVALIDES = {
    "pas_un_dict": "x",
    "cotes_absentes": _pieces_avec(lambda b: b.pop("cotes")),
    "contacts_dict": _pieces_avec(lambda b: b.update(contacts={"a": 1})),
    "cle_inconnue": _pieces_avec(lambda b: b.update(couleur="rouge")),
    "cle_inconnue_cote": _pieces_avec(lambda b: b["cotes"][0].update(couleur="rouge")),
    "cle_inconnue_contact": _pieces_avec(lambda b: b["contacts"][0].update(c="x")),
    "trop_de_cotes": _pieces_avec(lambda b: b.update(cotes=[{"loi": "normale"}] * 201)),
    "trop_de_contacts": _pieces_avec(lambda b: b.update(contacts=[{}] * 201)),
    "cote_pas_dict": _pieces_avec(lambda b: b["cotes"].append(3)),
    "texte_long": _pieces_avec(lambda b: b["cotes"][0].update(piece="x" * 201)),
    "depart_long": _pieces_avec(lambda b: b.update(depart="x" * 201)),
    "nombre_infini": _pieces_avec(lambda b: b["cotes"][0].update(cote=float("inf"))),
    "nombre_nan": _pieces_avec(lambda b: b["cotes"][1].update(es=float("nan"))),
    "cote_booleen": _pieces_avec(lambda b: b["cotes"][0].update(cote=True)),
    "cote_liste": _pieces_avec(lambda b: b["cotes"][0].update(cote=[1])),
    "loi_inconnue": _pieces_avec(lambda b: b["cotes"][0].update(loi="gaussienne")),
    "lien_texte": _pieces_avec(lambda b: b["cotes"][0].update(lien="0")),
    "lien_negatif": _pieces_avec(lambda b: b["cotes"][0].update(lien=-1)),
    "choix_decimal": _pieces_avec(lambda b: b.update(choix=1.5)),
    "choix_negatif": _pieces_avec(lambda b: b.update(choix=-1)),
    "choix_booleen": _pieces_avec(lambda b: b.update(choix=True)),
    "contact_nombre": _pieces_avec(lambda b: b["contacts"][0].update(a=3)),
}


@pytest.mark.parametrize("cas", CAS_PIECES_INVALIDES)
def test_pieces_invalides_refusees(cas):
    d = _enveloppe()
    d["probleme"]["pieces"] = CAS_PIECES_INVALIDES[cas]
    texte = json.dumps(d)  # float('nan') et inf sortent en NaN/Infinity : refusés aussi
    with pytest.raises(ErreurChaine) as e:
        importerProbleme(texte)
    assert e.value.message.startswith("Fichier non reconnu : ")
    assert "pieces" in e.value.message or "cote" in e.value.message or "contact" in e.value.message or "nombre" in e.value.message


def test_pieces_message_clair_et_version_inchangee():
    from chainecotes.services import projet_io

    assert projet_io.VERSION == 1
    d = _enveloppe()
    d["probleme"]["pieces"] = _pieces_avec(lambda b: b["cotes"][1].update(vers="x" * 250))
    with pytest.raises(ErreurChaine) as e:
        importerProbleme(json.dumps(d))
    assert "« vers »" in e.value.message and "la cote 2 du bloc « pieces »" in e.value.message and "trop long" in e.value.message


def test_pieces_hors_des_revisions_ne_gene_pas_leur_lecture():
    """Les révisions gardent leur forme : un problème de révision sans pièces reste lisible à côté d'une étude avec pièces."""
    p = _etude_avec_pieces()
    sans = chargerExemple("tableau_depart")
    rev = {"indice": "A", "date": "", "auteur": "", "objet": "", "probleme": sans}
    relu = importerProjet(exporterProjet(p, [rev]))
    assert "pieces" not in relu["revisions"][0]["probleme"] and relu["probleme"]["pieces"] == PIECES


def test_pieces_conservees_par_l_etat_du_bureau():
    """Chemin du bureau (calcul.py _ouvrirFichier puis main.py enregistrer) sans Qt : le bloc traverse state.probleme()."""
    from chainecotes.bureau import state

    avant = state.v.get("probleme"), state.v.get("revisions")
    try:
        ouvert = importerProjet(exporterProjet(_etude_avec_pieces()))
        state.definirProbleme(ouvert["probleme"])
        state.definirRevisions(ouvert["revisions"])
        state.probleme()["maillons"][0]["es"] = 0.07  # les éditeurs retouchent le dict sur place
        ecrit = json.loads(exporterProjet(state.probleme(), state.revisions()))
        assert ecrit["probleme"]["pieces"] == PIECES and ecrit["probleme"]["maillons"][0]["es"] == 0.07
        assert state.sansCartouche(state.probleme())["pieces"] == PIECES
    finally:
        if avant[0] is not None:
            state.v["probleme"] = avant[0]
        if avant[1] is not None:
            state.v["revisions"] = avant[1]


def test_revision_du_bureau_avec_pieces_relue_sans_erreur():
    """Le bureau copie tout state.probleme() dans une révision, pièces comprises (voulu) : le fichier doit se relire."""
    from chainecotes.services.revisions import nouvelleRevision

    p = _etude_avec_pieces()
    rev = nouvelleRevision(p, "A", "2026-12-01", "Essai", "Avec pièces")
    assert rev["probleme"]["pieces"] == PIECES
    texte = exporterProjet(p, [rev])
    relu = importerProjet(texte)
    assert relu["revisions"][0]["probleme"]["pieces"] == PIECES and relu["probleme"]["pieces"] == PIECES
    assert exporterProjet(relu["probleme"], relu["revisions"]) == texte
