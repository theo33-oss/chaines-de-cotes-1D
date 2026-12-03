"""Pont du site (docs/pont.py) : plafond de 10¹⁸ sur les nombres saisis et phrase française pour les erreurs arithmétiques."""

import copy
import json
import sys
from pathlib import Path

import pytest

racine = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(racine / "application"), str(racine / "docs")]
import pont
from chainecotes.core.errors import ErreurChaine

PROBLEME = {
    "condition": {"nom": "Jeu J", "jmin": 0.1, "jmax": 1.0},
    "reglages": {"kSigma": 3, "tref": 20, "modeT": "uniforme", "tservice": 20},
    "maillons": [
        {"nom": "Carter", "sens": "+", "cote": 100.0, "es": 0.05, "ei": -0.05},
        {"nom": "Arbre", "sens": "-", "cote": 99.0, "es": 0.02, "ei": -0.02},
    ],
}


def _avec(modif) -> dict:
    p = copy.deepcopy(PROBLEME)
    modif(p)
    return p


def _texte(p: dict) -> str:
    return json.dumps(p)


def _sortie(f, *args) -> dict:
    return json.loads(f(*args))


# ---------------------------------------------------------------- plafond de 10¹⁸


def test_cote_trop_grande_refusee_partout():
    t = _texte(_avec(lambda p: p["maillons"][1].update(cote=1e30)))
    for r in (_sortie(pont.calculer, t), _sortie(pont.apercu, t), _sortie(pont.sauver, t), _sortie(pont.mecaChaine, t)):
        assert "10¹⁸" in r["erreur"] and "la cote nominale" in r["erreur"] and "Maillon 2" in r["erreur"], r
        assert "mm" in r["erreur"] and "vérifiez l'unité" in r["erreur"]


def test_apercu_refuse_garde_un_schema():
    r = _sortie(pont.apercu, _texte(_avec(lambda p: p["maillons"][0].update(cote=1e30))))
    assert r["fig"] and r["pireCas"] is None and r["controles"] == []


@pytest.mark.parametrize(
    ("bloc", "champ", "libelle", "unite"),
    [
        ("condition", "jmin", "Jmin", "mm"),
        ("condition", "jmax", "Jmax", "mm"),
        ("reglages", "kSigma", "le procédé garanti k", ""),
        ("reglages", "tref", "la température de référence", "°C"),
        ("reglages", "tservice", "la température de service", "°C"),
        ("reglages", "decentrage", "le décentrage", "σ_J"),
        ("maillon", "cote", "la cote nominale", "mm"),
        ("maillon", "es", "l'écart supérieur", "mm"),
        ("maillon", "ei", "l'écart inférieur", "mm"),
        ("maillon", "derive", "la dérive", "µm"),
        ("maillon", "alpha", "le coefficient de dilatation", "µm/m/K"),
        ("maillon", "facteur", "le facteur", ""),
        ("maillon", "angle", "l'angle", "°"),
        ("maillon", "sigma_reel", "l'écart type mesuré", "mm"),
        ("maillon", "moyenne_reelle", "la moyenne mesurée", "mm"),
        ("maillon", "tservice", "la température de service", "°C"),
    ],
)
@pytest.mark.parametrize("valeur", [1e30, -1e30, "1e30"])
def test_chaque_champ_est_plafonne(bloc, champ, libelle, unite, valeur):
    def modif(p):
        (p["maillons"][1] if bloc == "maillon" else p[bloc])[champ] = valeur

    with pytest.raises(ErreurChaine) as e:
        pont._nettoyer(_avec(modif))
    assert "10¹⁸" in e.value.message and libelle in e.value.message and unite in e.value.message
    if bloc == "maillon":
        assert "Maillon 2" in e.value.message


def test_plafond_exact_accepte_et_juste_au_dessus_refuse():
    for v in (1e18, -1e18):
        pont._nettoyer(_avec(lambda p, v=v: p["maillons"][0].update(cote=abs(v), es=v, ei=-1e18)))  # ne lève pas
    r = _sortie(pont.calculer, _texte(_avec(lambda p: p["maillons"][0].update(cote=1e18))))
    assert "10¹⁸" not in r.get("erreur", "")  # le calcul (hors tables ISO) répond, pas le plafond
    with pytest.raises(ErreurChaine):
        pont._nettoyer(_avec(lambda p: p["maillons"][0].update(cote=1.0000001e18)))


def test_entier_demesure_refuse():
    with pytest.raises(ErreurChaine) as e:
        pont._nettoyer(_avec(lambda p: p["maillons"][0].update(cote=10**400)))
    assert "10¹⁸" in e.value.message


def test_limite_sans_borne_et_infinis_gardent_leur_comportement():
    pont._nettoyer(_avec(lambda p: p["condition"].update(jmax=float("inf"), jmin=float("-inf"))))  # pas un cas de plafond
    pont._nettoyer(_avec(lambda p: p["condition"].update(jmax=None)))
    pont._nettoyer(_avec(lambda p: p["condition"].update(jmax="")))
    r = _sortie(pont.calculer, _texte(_avec(lambda p: p["condition"].update(jmax=None))))
    assert "erreur" not in r
    r = _sortie(pont.calculer, _texte(_avec(lambda p: p["condition"].update(jmax=float("inf")))))  # refus existant du calcul
    assert "10¹⁸" not in r["erreur"]


def test_texte_non_numerique_laisse_au_calcul():
    r = _sortie(pont.calculer, _texte(_avec(lambda p: p["maillons"][0].update(cote="abc"))))
    assert "doit être un nombre" in r["erreur"] and "10¹⁸" not in r["erreur"]


def test_empreinte_ne_refuse_pas():
    assert pont.empreinteProbleme(_texte(_avec(lambda p: p["maillons"][0].update(cote=1e30))))


def test_fichier_refuse_a_l_ouverture():
    contenu = pont.sauver(_texte(PROBLEME))
    assert "erreur" not in json.loads(contenu)
    fichier = json.loads(contenu)["contenu"]
    assert "erreur" not in _sortie(pont.ouvrir, fichier)
    d = json.loads(fichier)
    d["probleme"]["maillons"][0]["es"] = 5e20
    r = _sortie(pont.ouvrir, json.dumps(d))
    assert "10¹⁸" in r["erreur"] and "l'écart supérieur" in r["erreur"]
    d["probleme"]["maillons"][0]["es"] = 0.05
    d["revisions"] = [{"indice": "A", "date": "", "auteur": "", "objet": "", "probleme": _avec(lambda p: p["maillons"][1].update(cote=1e19))}]
    r = _sortie(pont.ouvrir, json.dumps(d))
    assert "Révision 1" in r["erreur"] and "10¹⁸" in r["erreur"]


def test_mecanisme_import_refuse_et_calcul_par_chaine():
    bonne, mauvaise = copy.deepcopy(PROBLEME), _avec(lambda p: p["maillons"][0].update(cote=1e30))
    mauvaise["condition"]["nom"] = "Chaîne trop grande"
    mec = json.dumps({"format": "mecanisme", "version": 1, "nom": "m", "chaines": [bonne, mauvaise]})
    r = _sortie(pont.mecaImporter, mec)
    assert "Chaîne 2" in r["erreur"] and "10¹⁸" in r["erreur"]
    # au calcul, la chaîne refusée est en erreur sans empêcher l'autre
    r = _sortie(pont.mecaCalculer, mec, 2000)
    assert [x["nom"] for x in r["enErreur"]] == ["Chaîne trop grande"]
    assert "10¹⁸" in r["enErreur"][0]["message"]


def test_comparerN_colonne_refusee_sans_bloquer_les_autres():
    mauvaise = _avec(lambda p: p["maillons"][0].update(cote=1e30))
    d = {"colonnes": [{"nom": "A", "probleme": PROBLEME}, {"nom": "B", "probleme": mauvaise}], "n": 2000}
    r = _sortie(pont.comparerN, json.dumps(d))
    assert [c["erreur"] is None for c in r["colonnes"]] == [True, False]
    assert "10¹⁸" in r["colonnes"][1]["erreur"] and "Maillon 1" in r["colonnes"][1]["erreur"]


def test_comparer_refuse_la_variante():
    r = _sortie(pont.comparer, _texte(PROBLEME), _texte(_avec(lambda p: p["maillons"][0].update(cote=1e30))), "B")
    assert "10¹⁸" in r["erreur"]


def test_repartir_refuse():
    r = _sortie(pont.repartir, _texte(_avec(lambda p: p["maillons"][0].update(cote=1e30))), "proportionnelle", "pire_cas")
    assert "10¹⁸" in r["erreur"]


def test_assistant_refuse_cote_et_limites():
    cotes = [{"piece": "Carter", "de": "A", "vers": "B", "cote": 1e30}, {"piece": "Arbre", "de": "A", "vers": "C", "cote": 50}]
    r = _sortie(pont.assistant, json.dumps(cotes), "[]")
    assert "10¹⁸" in r["erreur"] and "Carter" in r["erreur"] and "surfaces" in r
    cotes[0]["cote"] = 80
    r = _sortie(pont.assistant, json.dumps(cotes), "[]", "", "", "Jeu J", 0.0, 1e30)
    assert "10¹⁸" in r.get("erreur", "") and "Jmax" in r["erreur"]


def test_dilatation_refuse_temperature_demesuree():
    r = _sortie(pont.dilatation, json.loads(pont.materiaux())[0], 20.0, 1e30)
    assert "10¹⁸" in r["erreur"]


def test_tous_les_exemples_sans_erreur():
    for e in json.loads(pont.exemples()):
        p = pont.charger(e["id"])
        assert _sortie(pont.apercu, p)["erreur"] is None, e["id"]
        assert "erreur" not in _sortie(pont.calculer, p), e["id"]
        assert "erreur" not in _sortie(pont.sauver, p), e["id"]


# ---------------------------------------------------------------- erreurs arithmétiques


@pytest.mark.parametrize(
    "erreur",
    [
        ZeroDivisionError("float division by zero"),
        OverflowError("int too large to convert to float"),
        FloatingPointError("overflow encountered"),
        ArithmeticError("x"),
        ValueError("math domain error"),
        OverflowError("cannot convert float infinity to integer"),
        ValueError("cannot convert float infinity to integer"),
        ValueError("Out of range float values are not JSON compliant"),
    ],
)
def test_phrase_arithmetique(erreur):
    phrase = pont._phraseArithmetique(erreur)
    assert phrase and phrase.startswith("Le calcul sort du domaine des nombres")
    assert "division by zero" not in phrase and "vérifiez" in phrase


@pytest.mark.parametrize("erreur", [ValueError("loi inconnue"), KeyError("cote"), TypeError("x"), RuntimeError("bug"), IndexError("i")])
def test_phrase_arithmetique_ne_masque_pas_les_autres_erreurs(erreur):
    assert pont._phraseArithmetique(erreur) is None


def _lever(erreur):
    def f(*args, **kwargs):
        raise erreur

    return f


FONCTIONS_CALCUL = [
    ("calculer", lambda: pont.calculer(_texte(PROBLEME)), "calculerChaine"),
    ("apercu", lambda: pont.apercu(_texte(PROBLEME)), "apercuChaine"),
    ("comparer", lambda: pont.comparer(_texte(PROBLEME), _texte(PROBLEME)), "calculerChaine"),
    ("dossier", lambda: pont.dossier(_texte(PROBLEME)), "calculerChaine"),
    ("texteEtude", lambda: pont.texteEtude(_texte(PROBLEME)), "calculerChaine"),
    ("texteIA", lambda: pont.texteIA(_texte(PROBLEME)), "calculerChaine"),
    ("repartir", lambda: pont.repartir(_texte(PROBLEME), "proportionnelle", "pire_cas"), "apercuChaine"),
]


@pytest.mark.parametrize("erreur", [ZeroDivisionError("float division by zero"), OverflowError("math range error"), FloatingPointError("x")])
@pytest.mark.parametrize(("nom", "appel", "cible"), FONCTIONS_CALCUL, ids=[f[0] for f in FONCTIONS_CALCUL])
def test_erreur_arithmetique_devient_une_phrase(monkeypatch, nom, appel, cible, erreur):
    monkeypatch.setitem(pont._dernier, "cle", None)
    monkeypatch.setitem(pont._dernier, "bundle", None)
    monkeypatch.setattr(pont, cible, _lever(erreur))
    r = json.loads(appel())
    assert r["erreur"] == pont.PHRASE_ARITHMETIQUE, nom
    assert "division by zero" not in json.dumps(r)


def test_erreur_arithmetique_mecanisme_et_comparaison(monkeypatch):
    monkeypatch.setattr(pont.meca, "calculerMecanisme", _lever(ZeroDivisionError("float division by zero")))
    mec = json.dumps({"format": "mecanisme", "version": 1, "nom": "m", "chaines": [PROBLEME]})
    assert _sortie(pont.mecaCalculer, mec)["erreur"] == pont.PHRASE_ARITHMETIQUE
    monkeypatch.setattr(pont.comparatif, "comparerColonnes", _lever(ZeroDivisionError("float division by zero")))
    d = json.dumps({"colonnes": [{"nom": "A", "probleme": PROBLEME}]})
    assert _sortie(pont.comparerN, d)["erreur"] == pont.PHRASE_ARITHMETIQUE


def test_erreur_arithmetique_mecaChaine_et_sauver(monkeypatch):
    monkeypatch.setattr(pont.projet_io, "exporterProbleme", _lever(OverflowError("x")))
    assert _sortie(pont.mecaChaine, _texte(PROBLEME))["erreur"] == pont.PHRASE_ARITHMETIQUE
    monkeypatch.setattr(pont.projet_io, "exporterProjet", _lever(ZeroDivisionError("x")))
    assert _sortie(pont.sauver, _texte(PROBLEME))["erreur"] == pont.PHRASE_ARITHMETIQUE


def test_erreur_arithmetique_exporterExcel(monkeypatch):
    pytest.importorskip("openpyxl")
    monkeypatch.setattr(pont, "calculerChaine", _lever(ZeroDivisionError("float division by zero")))
    assert _sortie(pont.exporterExcel, _texte(PROBLEME))["erreur"] == pont.PHRASE_ARITHMETIQUE


def test_erreur_arithmetique_assistant_garde_les_surfaces(monkeypatch):
    monkeypatch.setattr(pont, "construireChaines", _lever(ZeroDivisionError("float division by zero")))
    cotes = [{"piece": "Carter", "de": "A", "vers": "B", "cote": 80}, {"piece": "Arbre", "de": "A", "vers": "C", "cote": 50}]
    r = _sortie(pont.assistant, json.dumps(cotes), "[]")
    assert r["erreur"] == pont.PHRASE_ARITHMETIQUE and r["surfaces"]


def test_nan_ou_infini_produit_devient_une_phrase(monkeypatch):
    """Un résultat nan ou infini fait échouer json.dumps(allow_nan=False) : la page reçoit la phrase, pas l'erreur Python."""
    vrai = pont.calculerChaine

    def avec_nan(*args, **kwargs):
        b = vrai(*args, **kwargs)
        b["res"]["jeu_nominal"] = float("nan")
        return b

    monkeypatch.setattr(pont, "_resultats", lambda bundle: {"x": float("nan")})
    monkeypatch.setattr(pont, "calculerChaine", avec_nan)
    r = _sortie(pont.calculer, _texte(PROBLEME))
    assert r["erreur"] == pont.PHRASE_ARITHMETIQUE


def test_les_messages_specifiques_ne_changent_pas():
    r = _sortie(pont.calculer, json.dumps({"condition": {}, "reglages": {}, "maillons": [{"sens": "+", "cote": ""}]}))
    assert "doit être un nombre" in r["erreur"] and "domaine des nombres" not in r["erreur"]
    r = _sortie(pont.calculer, _texte(_avec(lambda p: p["reglages"].update(kSigma=0))))
    assert r["erreur"] == "Le procédé garanti k doit être strictement positif."


def test_un_vrai_bug_n_est_pas_masque(monkeypatch):
    monkeypatch.setattr(pont, "calculerChaine", _lever(RuntimeError("bug")))
    with pytest.raises(RuntimeError):
        pont.calculer(_texte(PROBLEME))
    monkeypatch.setattr(pont, "calculerChaine", _lever(KeyError("cote")))
    assert "Saisie incomplète" in _sortie(pont.calculer, _texte(PROBLEME))["erreur"]


# ---------------------------------------------------------------- recentrer le jeu


def _jeu_decentre() -> dict:
    """A = 30 (+), B = 29 (−), ± 0,1, limites 0,5 à 1,1 : jeu moyen 1,0, Cpk 0,71."""
    return {
        "condition": {"nom": "J", "jmin": 0.5, "jmax": 1.1},
        "reglages": {"kSigma": 3, "tref": 20, "modeT": "uniforme", "tservice": 20},
        "maillons": [
            {"nom": "A", "sens": "+", "cote": 30.0, "es": 0.1, "ei": -0.1},
            {"nom": "B", "sens": "-", "cote": 29.0, "es": 0.1, "ei": -0.1},
        ],
    }


def test_apercu_donne_le_verdict_statistique_et_les_parts_de_variance():
    p = _jeu_decentre()
    p["condition"].update(jmin=0.85, jmax=1.15)
    # Pire des cas 0,8 à 1,2 : hors limites ; σ = 0,1·√2/3, ± 3σ = 0,1414 autour de 1,0 : le statistique tient
    r = _sortie(pont.apercu, _texte(p))
    assert r["pireCas"]["niveau"] == "erreur"
    assert r["statistique"]["niveau"] == "succes" and "statistique ± 3 σ : conforme" in r["statistique"]["texte"].lower()
    assert r["partsVariance"] == pytest.approx([50.0, 50.0]) and len(r["partsVariance"]) == 2


def test_apercu_parts_de_variance_somment_a_cent_et_suivent_les_maillons():
    p = _jeu_decentre()
    p["maillons"][1].update(es=0.3, ei=-0.3)  # B plus large : 9 fois la variance de A
    r = _sortie(pont.apercu, _texte(p))
    assert r["partsVariance"] == pytest.approx([10.0, 90.0]) and sum(r["partsVariance"]) == pytest.approx(100.0)


def test_apercu_statistique_non_conforme_et_sans_limite():
    p = _jeu_decentre()
    p["condition"].update(jmin=0.95, jmax=1.05)
    assert _sortie(pont.apercu, _texte(p))["statistique"]["niveau"] == "erreur"
    p["condition"].update(jmin="", jmax="")
    assert _sortie(pont.apercu, _texte(p))["statistique"]["niveau"] == "info"


def test_apercu_refuse_sans_statistique_ni_parts():
    r = _sortie(pont.apercu, _texte(_avec(lambda p: p["maillons"][0].update(cote=1e30))))
    assert r["statistique"] is None and r["partsVariance"] is None


def test_recentrer_propose_le_decalage_de_b():
    r = _sortie(pont.recentrer, _texte(_jeu_decentre()))
    b = next(x for x in r["propositions"] if x["nom"] == "B")
    assert b["nouvelleCote"] == pytest.approx(29.2) and b["indice"] == 1
    assert "« B » de +0,2 mm" in b["texte"] and "0,71 → 2,12" in b["texte"]


def test_recentrer_rien_avec_une_seule_limite_ou_un_jeu_centre():
    sans_max = _jeu_decentre()
    sans_max["condition"]["jmax"] = ""
    assert _sortie(pont.recentrer, _texte(sans_max)) == {"propositions": []}
    centre = _jeu_decentre()
    centre["condition"].update(jmin=0.5, jmax=1.5)
    assert _sortie(pont.recentrer, _texte(centre)) == {"propositions": []}


def test_recentrer_rien_si_le_verdict_est_bon_et_le_cpk_a_la_cible():
    large = _jeu_decentre()
    large["condition"].update(jmin=-5.0, jmax=7.0)  # pire des cas tenu, Cpk très haut, jeu non centré
    assert _sortie(pont.recentrer, _texte(large)) == {"propositions": []}


def test_recentrer_signale_la_deuxieme_condition_et_refuse_une_cote_demesuree():
    deux = _jeu_decentre()
    deux["condition"] = {"nom": "J2", "jmin": 0.6, "jmax": 1.4}
    r = _sortie(pont.recentrer, _texte(_jeu_decentre()), _texte(deux), "[0, 1]")
    b = next(x for x in r["propositions"] if x["nom"] == "B")
    assert b["degrade"] and "« J2 »" in b["texte"]
    trop = _jeu_decentre()
    trop["maillons"][0]["cote"] = 1e30
    assert "10¹⁸" in _sortie(pont.recentrer, _texte(trop))["erreur"]


# ---------------------------------------------------------------- champ « Tolérance » du tableau


def test_tolerance_lire_par_le_pont():
    assert _sortie(pont.toleranceLire, "H7", 40) == {"genre": "iso", "iso": "H7"}
    assert _sortie(pont.toleranceLire, "+0,1/-0,02", "") == {"genre": "ecarts", "es": 0.1, "ei": -0.02}
    assert _sortie(pont.toleranceLire, "", 40) == {"genre": "vide"}
    assert "n'est pas une tolérance" in _sortie(pont.toleranceLire, "abc", 40)["erreur"]
    assert "doit être au moins égal" in _sortie(pont.toleranceLire, "-0,1/0,1", 40)["erreur"]
    assert "hors des tables" in _sortie(pont.toleranceLire, "H77", 40)["erreur"]


# valeurs sûres ISO 286 (cote, saisie du champ, ES, EI en mm) : la page lit le texte, puis demande les écarts de la désignation à la cote du maillon.
# 30 mm est dans la plage 18-30 (IT8 = 33 µm) ; +0,039 est la valeur de la plage suivante (> 30 à 50).
ECARTS_SURS = [
    (20, "H8", 0.033, 0.0),
    (30, "H8", 0.033, 0.0),
    (31, "H8", 0.039, 0.0),
    (50, "H7", 0.025, 0.0),
    (50, "g6", -0.009, -0.025),
    (20, "js6", 0.0065, -0.0065),
]


@pytest.mark.parametrize("cote,saisie,es,ei", ECARTS_SURS)
@pytest.mark.parametrize("decor", ["{}", "{} ", " {}", "  {}  ", "{} mm"])
def test_tolerance_ecarts_exacts_avec_espaces(cote, saisie, es, ei, decor):
    texte = decor.format(saisie)
    lu = _sortie(pont.toleranceLire, texte, cote)
    assert lu == {"genre": "iso", "iso": saisie}  # l'espace en trop ne change rien à la désignation
    e = _sortie(pont.isoEcarts, lu["iso"], cote)
    assert e == {"es": pytest.approx(es, abs=1e-12), "ei": pytest.approx(ei, abs=1e-12)}  # aucun arrondi à 0,1 mm


def test_tolerance_espace_dans_la_designation():
    assert _sortie(pont.toleranceLire, "h 8", 30) == {"genre": "iso", "iso": "h8"}
    assert _sortie(pont.toleranceLire, "H 8", 30) == {"genre": "iso", "iso": "H8"}
    e = _sortie(pont.isoEcarts, "h8", 30)  # arbre h8 : 0 / −33 µm
    assert (e["es"], e["ei"]) == (0.0, -0.033)


def test_tolerance_saisie_incomplete_refusee_sans_ecraser():
    # « H » seul : refus clair (la page ne l'affiche pas pendant la frappe et garde ES et EI)
    assert "n'est pas une tolérance" in _sortie(pont.toleranceLire, "H", 30)["erreur"]
    assert "n'est pas une tolérance" in _sortie(pont.toleranceLire, "H ", 30)["erreur"]


def test_ecarts_rotulage_et_arbre_alesage_gardent_la_precision():
    assert pont._ecartMm(0.0065) == ("+0,0065", "+0,0065")
    assert pont._ecartMm(-0.025) == ("−0,025", "-0,025")
    assert pont._ecartMm(0.033) == ("+0,033", "+0,033")
    assert pont._ecartMm(0.0) == ("0", "0")


# ---------------------------------------------------------------- bloc « pieces » du fichier d'étude

PIECES = {
    "cotes": [{"piece": "Carter", "de": "a", "vers": "b", "cote": "100,0", "es": "0,05", "ei": "-0,05", "loi": "normale", "nom": "Carter", "lien": 0}],
    "contacts": [],
    "depart": "Carter.a",
    "arrivee": "Carter.b",
    "choix": 0,
}


def test_sauver_ecrit_les_pieces_et_ouvrir_les_rend():
    avec = _avec(lambda p: p.update(pieces=PIECES, couleur="rouge"))
    fichier = _sortie(pont.sauver, _texte(avec))["contenu"]
    d = json.loads(fichier)
    assert d["probleme"]["pieces"] == PIECES and "couleur" not in d["probleme"]  # clés inconnues toujours retirées
    assert _sortie(pont.ouvrir, fichier)["probleme"]["pieces"] == PIECES


def test_sauver_sans_pieces_ou_avec_bloc_vide_ne_change_pas_le_fichier():
    sans = _sortie(pont.sauver, _texte(PROBLEME))["contenu"]
    assert "pieces" not in json.loads(sans)["probleme"]
    assert _sortie(pont.sauver, _texte(_avec(lambda p: p.update(pieces=None))))["contenu"] == sans
    assert _sortie(pont.sauver, _texte(_avec(lambda p: p.update(pieces={}))))["contenu"] == sans
    assert _sortie(pont.ouvrir, sans)["probleme"] == _sortie(pont.ouvrir, sans)["probleme"] and "pieces" not in _sortie(pont.ouvrir, sans)["probleme"]


def test_sauver_refuse_des_pieces_invalides_avec_un_message_clair():
    r = _sortie(pont.sauver, _texte(_avec(lambda p: p.update(pieces={**PIECES, "cotes": [{"piece": "x" * 201}]}))))
    assert "trop long" in r["erreur"] and "pieces" in r["erreur"]
    r = _sortie(pont.sauver, _texte(_avec(lambda p: p.update(pieces={**PIECES, "cotes": [{"loi": "normale"}] * 201}))))
    assert "200 au plus" in r["erreur"]


def test_pieces_jamais_dans_le_calcul_ni_les_autres_fonctions():
    """_nettoyer ne garde les pièces que pour le fichier d'étude : calcul, aperçu, mécanisme et export les ignorent."""
    t = _texte(_avec(lambda p: p.update(pieces=PIECES)))
    assert "pieces" not in pont._nettoyer(json.loads(t))
    assert "pieces" not in pont._nettoyer(json.loads(t), garderCartouche=True)
    assert pont._nettoyer(json.loads(t), garderPieces=True)["pieces"] == PIECES
    t0 = _texte(PROBLEME)
    assert pont.calculer(t) == pont.calculer(t0) and pont.apercu(t) == pont.apercu(t0)  # mêmes résultats, avec ou sans pièces
    assert "pieces" not in _sortie(pont.mecaChaine, t)["probleme"]


# ---------------------------------------------------------------- page « Rotulage d'une liaison »


def _liaison(designation: str, d: float = 50) -> dict:
    return _sortie(pont.rotulageLiaison, json.dumps({"mode": "iso", "designation": designation, "diametre": d, "longueur": 25, "dessin": "maxi"}))


def test_rotulageEcartsIso():
    r = _liaison("H7/g6")
    assert r["erreur"] is None and r["correction"] == "" and r["choix"] == [["H", 7], ["g", 6]]
    al, ar = r["ecarts"]
    assert (al["es"]["texte"], al["ei"]["texte"], al["es"]["nom"]) == ("+0,025", "0", "ES")
    assert (ar["es"]["texte"], ar["ei"]["texte"], ar["es"]["copie"], ar["es"]["nom"]) == ("−0,009", "−0,025", "-0,009", "es")
    assert al["diametre"] == "à Ø 50 mm"


def test_rotulageAjustementInexistantCorrige():
    r = _liaison("H7/j16")
    assert r["erreur"] is None
    assert r["correction"] == "j16 n'existe pas : j est défini pour les qualités 5 à 8. Remplacé par j7."
    assert r["choix"] == [["H", 7], ["j", 7]]
    assert _liaison("J16/g6")["choix"][0] == ["J", 8]


def test_rotulageCoteHorsTablesNonCorrigee():
    assert "hors des tables" in _liaison("H7/g6", 1e6)["erreur"]


def test_angle_de_cote_hors_limites_refuse():
    """Page web : un angle de cote de 90° ou plus (cos θ ≤ 0, sens inversé) est refusé avec un message clair ; 89,9° passe."""
    for angle in (90, -90, 120, "95"):
        p = json.loads(_texte(PROBLEME))
        p["maillons"][0]["angle"] = angle
        r = _sortie(pont.apercu, json.dumps(p))
        assert "entre −90° et +90°" in r["erreur"] and "Maillon 1" in r["erreur"], angle
        assert "entre −90° et +90°" in _sortie(pont.calculer, json.dumps(p))["erreur"], angle
    p = json.loads(_texte(PROBLEME))
    p["maillons"][0].update(angle=89.9, facteur=2)
    assert _sortie(pont.apercu, json.dumps(p))["erreur"] in (None, "")
    p["maillons"][0].update(angle=-60, facteur="")
    assert not _sortie(pont.calculer, json.dumps(p)).get("erreur")


# ---------------------------------------------------------------- défaut géométrique (éditeur de chaîne)


def test_maillon_geometrique_texte_et_aller_retour():
    """Le pont donne le maillon, le facteur de core/geometrie et une phrase ; levier et L survivent à enregistrer puis rouvrir."""
    r = _sortie(pont.maillonGeometriqueTexte, "parallelisme", 0.1, 40, 60, "+", "uniforme", "[]")
    m = r["maillon"]
    assert r["facteur"] == pytest.approx(3.0) and m["facteur"] == pytest.approx(3.0) and "facteur" in r["phrase"]
    assert (m["levier"], m["longueurRef"], m["geometrie"]) == (60.0, 40.0, "parallelisme")
    p = _avec(lambda p: p["maillons"].append(m))
    contenu = _sortie(pont.sauver, _texte(p))["contenu"]
    relu = _sortie(pont.ouvrir, contenu)["probleme"]["maillons"][-1]
    assert (relu["levier"], relu["longueurRef"], relu["geometrie"]) == (60.0, 40.0, "parallelisme")
    assert relu["facteur"] == pytest.approx(3.0)
    # le nom est numéroté s'il existe déjà ; battement radial : jamais de levier ; L sans d : refus lisible
    deux = _sortie(pont.maillonGeometriqueTexte, "parallelisme", 0.1, 40, 60, "-", "normale", json.dumps([m["nom"]]))
    assert deux["maillon"]["nom"] != m["nom"] and deux["maillon"]["sens"] == "-" and deux["maillon"]["loi"] == "normale"
    radial = _sortie(pont.maillonGeometriqueTexte, "battement_radial", 0.05, 40, 60, "+", "uniforme", "[]")["maillon"]
    assert "facteur" not in radial and "levier" not in radial
    assert "levier" in _sortie(pont.maillonGeometriqueTexte, "parallelisme", 0.1, 40, "", "+", "uniforme", "[]")["erreur"]
    assert "erreur" in _sortie(pont.maillonGeometriqueTexte, "parallelisme", "", 40, 60, "+", "uniforme", "[]")
    assert "erreur" in _sortie(pont.maillonGeometriqueTexte, "planeite", 0.1, 40, 60, "+", "uniforme", "[]")


def test_maillon_geometrique_nomme_d_apres_la_piece():
    """Avec une pièce, le défaut se nomme « <pièce> : <défaut en minuscules> », numéroté s'il existe déjà ; cote 0, levier inchangé."""
    r = _sortie(pont.maillonGeometriqueTexte, "parallelisme", 0.1, 40, 60, "-", "uniforme", "[]", "Pièce A")
    m = r["maillon"]
    assert (m["nom"], m["sens"], m["cote"], m["facteur"]) == ("Pièce A : parallélisme", "-", 0.0, pytest.approx(3.0))
    deux = _sortie(pont.maillonGeometriqueTexte, "parallelisme", 0.1, 40, 60, "-", "uniforme", json.dumps([m["nom"]]), "Pièce A")
    assert deux["maillon"]["nom"] == "Pièce A : parallélisme (2)"
    radial = _sortie(pont.maillonGeometriqueTexte, "battement_radial", 0.05, "", "", "+", "uniforme", "[]", "Arbre")["maillon"]
    assert radial["nom"] == "Arbre : battement radial"


def test_defaut_de_forme_sans_L_ni_d_est_une_ligne_pm_t_sur_2():
    """Formulaire simplifié : planéité sans L ni d = ± t/2, IT = t, facteur 1, loi uniforme ; la phrase donne l'IT effectif."""
    r = _sortie(pont.maillonGeometriqueTexte, "planeite", 0.05, "", "", "+", "uniforme", "[]", "Pièce A", 0.1)
    m = r["maillon"]
    assert (m["es"], m["ei"], m["cote"], m["loi"], m["geometrie"]) == (0.025, -0.025, 0.0, "uniforme", "planeite")
    assert "facteur" not in m and "levier" not in m and r["facteur"] == 1.0 and m["nom"] == "Pièce A : planéité"
    assert "IT de la pièce 0,10 + t 0,05 = IT effectif 0,15 mm au pire des cas ; en statistique √(σ² + t²/12)." in r["phrase"]
    sans = _sortie(pont.maillonGeometriqueTexte, "planeite", 0.05, "", "", "+", "uniforme", "[]", "Pièce A")["phrase"]
    assert "IT effectif" in sans and "0,15" not in sans  # IT de la pièce inconnu : phrase sans la somme
    assert "aide" in r and "Ⓔ" in r["aide"]


@pytest.mark.parametrize("type_", ["rectitude", "planeite", "circularite", "cylindricite", "profil_ligne", "profil_surface", "parallelisme",
                                   "perpendicularite", "inclinaison", "localisation", "coaxialite", "symetrie", "battement_axial", "battement_radial"])
def test_tous_les_types_du_formulaire_donnent_une_ligne_pm_t_sur_2(type_):
    r = _sortie(pont.maillonGeometriqueTexte, type_, 0.04, "", "", "-", "uniforme", "[]", "Pièce", "0,1")
    assert "erreur" not in r and r["maillon"]["es"] == pytest.approx(0.02) and r["maillon"]["sens"] == "-" and r["facteur"] == 1.0
    assert r["aide"]


def test_defaut_de_position_remplace_l_it_de_la_cote_encadree():
    r = _sortie(pont.maillonGeometriqueTexte, "localisation", 0.1, "", "", "+", "uniforme", "[]", "Trou", 0.2)
    assert "remplace son IT" in r["phrase"] and "IT effectif" not in r["phrase"]


def test_defaut_de_forme_s_ajoute_a_l_it_de_la_piece():
    """Pièce IT 0,1 (normale) + planéité 0,05 (uniforme) : pire cas élargi de 0,05 (total 0,15), σ = √(0,1²/36 + 0,05²/12)."""
    def probleme(avec):
        p = {"condition": {"nom": "J"}, "reglages": {"kSigma": 3, "tref": 20, "modeT": "uniforme", "tservice": 20},
             "maillons": [{"nom": "Pièce", "sens": "+", "cote": 50.0, "es": 0.05, "ei": -0.05, "loi": "normale"},
                          {"nom": "Cale", "sens": "-", "cote": 50.0, "es": 0.0, "ei": 0.0}]}
        if avec:
            p["maillons"].insert(1, _sortie(pont.maillonGeometriqueTexte, "planeite", 0.05, "", "", "+", "uniforme", "[]", "Pièce", 0.1)["maillon"])
        return p
    from chainecotes.core.chaine import solveurChaine
    base, plus = solveurChaine(probleme(False)), solveurChaine(probleme(True))
    assert base["CF_max"] - base["CF_min"] == pytest.approx(0.1)
    assert plus["CF_max"] - plus["CF_min"] == pytest.approx(0.15)  # Σ|a|·IT
    assert base["CF_sigma"] == pytest.approx(0.1 / 6)
    assert plus["CF_sigma"] == pytest.approx((0.1**2 / 36 + 0.05**2 / 12) ** 0.5)


# ---------------------------------------------------------------- comparaison de révisions et import CSV (site)


def test_revisions_comparer():
    a = PROBLEME
    b = _avec(lambda p: p["maillons"][1].update(es=0.03, ei=-0.03))
    r = _sortie(pont.revisionsComparer, _texte(a), _texte(b), "A : B1", "B : B2")
    assert any("Arbre" in x for x in r["saisie"]) and r["grandeurs"]["lignes"] and r["fig"] and not r["identiques"]
    meme = _sortie(pont.revisionsComparer, _texte(a), _texte(a))
    assert meme["saisie"] == [] and meme["identiques"]
    refus = _sortie(pont.revisionsComparer, _texte(a), _texte(_avec(lambda p: p["maillons"][1].update(cote=1e30))))
    assert "erreur" in refus


def test_maillons_importer_csv():
    modele = pont.maillonsModeleCsv()
    r = _sortie(pont.maillonsImporter, modele, "modele.csv", json.dumps(["Alésage du carter"]))
    assert r["erreurs"] == [] and len(r["maillons"]) == 3 and len(r["apercu"]["lignes"]) == 3
    assert r["maillons"][0]["nom"] == "Alésage du carter (2)"  # nom déjà pris : numéroté
    # un classeur est refusé avec le conseil « CSV », sans openpyxl
    for nom, texte in (("etude.xlsx", "x"), ("etude.csv", "PK\x03\x04...")):
        assert "CSV" in _sortie(pont.maillonsImporter, texte, nom)["erreur"]
    # une ligne fausse : lisible, avec son numéro, et le CSV n'est pas pris à moitié
    faux = _sortie(pont.maillonsImporter, "Maillon;Sens;Cote\nA;+;abc\n", "a.csv")
    assert any("Ligne 2" in e for e in faux["erreurs"])
    assert "titres" in _sortie(pont.maillonsImporter, "rien du tout", "a.csv")["erreur"]


def test_repartir_serrage_affiche_un_verdict_orange():
    """Jeu nominal de −4,5 mm : « conforme » seulement avec un gros décalage, donc bandeau d'avertissement, pas de succès."""
    def serrage(p):
        p["condition"].update(jmin=0.2, jmax=1.0)
        p["maillons"] = [dict(p["maillons"][0], nom="Pièce A", sens="+", cote=20.0, iso=None, es=0.0, ei=0.0),
                         dict(p["maillons"][0], nom="Pièce B", sens="+", cote=15.0, iso=None, es=0.0, ei=0.0),
                         dict(p["maillons"][0], nom="Carter F", sens="-", cote=39.5, iso=None, es=0.0, ei=0.0)]

    r = _sortie(pont.repartir, _texte(_avec(serrage)), "egale", "pire_cas", "[]", 0)
    assert r["tenue"] and r["niveau"] == "avertissement" and r["decalageImportant"]
    assert "Conforme seulement avec un décalage de « Pièce A » de +5,10 mm" in r["message"]
    assert "−4,50" in r["avertissement"]


def test_repartir_plusieurs_reglages_et_un_modifiable():
    """Deux réglages + une pièce modifiable : une ligne de valeur par absorbeur, cote nominale dans « ecarts »."""
    def serrage(p):
        p["condition"].update(jmin=0.2, jmax=1.0)
        p["maillons"] = [dict(p["maillons"][0], nom="Pièce A", sens="+", cote=20.0, iso=None, es=0.0, ei=0.0),
                         dict(p["maillons"][0], nom="Pièce B", sens="+", cote=15.0, iso=None, es=0.0, ei=0.0),
                         dict(p["maillons"][0], nom="Carter F", sens="-", cote=39.5, iso=None, es=0.0, ei=0.0)]

    texte = _texte(_avec(serrage))
    r = _sortie(pont.repartir, texte, "egale", "pire_cas", "[]", "[0, 1]", "[]", "{}", False, "[2]")
    assert r["tenue"] and r["niveau"] == "avertissement"
    noms = [v[0] for v in r["valeurs"]]
    assert "Décalage de « Pièce A »" in noms and "Décalage de « Pièce B »" in noms and "Cote de « Carter F »" in noms
    assert r["ecarts"][0]["cote"] == 20.0 and r["ecarts"][1]["cote"] == 15.0 and r["ecarts"][2]["cote"] < 39.5
    assert "Cote après (mm)" in r["tableau"]["entetes"]
    ancien = _sortie(pont.repartir, texte, "egale", "pire_cas", "[]", 0)  # ancien appel : un seul entier
    assert ancien["ecarts"][0]["cote"] == 20.0 and ancien["tenue"]
