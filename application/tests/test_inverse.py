"""Problème inverse : repartirTolerances tient la cote condition, à l'égalité du critère pour les méthodes continues."""

import math

import numpy as np
import pytest

from chainecotes.core import iso286
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.chaine import solveurChaine
from chainecotes.core.inverse import CRITERES, recentrerJeu, repartirTolerances
from chainecotes.services import repartition as rep
from chainecotes.services.exemples import chargerExemple

EXEMPLE = "ajustements_h7_h6_n7"
REL = 1e-9


def _probleme() -> dict:
    return chargerExemple(EXEMPLE)


def _critere(res: dict, critere: str) -> float:
    """Largeur consommée : Σ |a_i|·IT_i au pire des cas, 2·k·σ_J en statistique (mm)."""
    if critere == "pire_cas":
        return float(np.sum(np.abs(res["coef"]) * res["IT"]))
    return 2 * res["k_sigma"] * res["CF_sigma"]


@pytest.mark.parametrize("critere", CRITERES)
@pytest.mark.parametrize("methode", ["egale", "proportionnelle"])
def test_methodes_continues_a_l_egalite(methode, critere):
    r = repartirTolerances(_probleme(), methode, critere)
    assert r["tenue"]
    assert _critere(r["verification"], critere) == pytest.approx(r["budget"], rel=REL)
    c = r["verification"]["condition"]
    assert r["verification"]["CF_moy"] == pytest.approx((c["jmin"] + c["jmax"]) / 2, rel=REL)
    if methode == "egale":
        its = [m["IT"] for m in r["maillons"]]
        assert its == pytest.approx([its[0]] * len(its), rel=REL)


@pytest.mark.parametrize("critere", CRITERES)
def test_iso_qualite_la_plus_grossiere(critere):
    """La qualité choisie tient ; la qualité juste au-dessus (plus grossière) ne tient pas."""
    p = _probleme()
    r = repartirTolerances(p, "iso", critere)
    assert r["tenue"]
    q = r["qualite"]
    assert _critere(r["verification"], critere) <= r["budget"] + 1e-12
    if q < max(iso286.QUALITES):
        res = r["verification"]
        it = np.array([iso286.toleranceIT(m["cote"], q + 1) / 1000 for m in r["maillons"]])
        a = np.abs(res["coef"])
        k = res["k_sigma"]
        large = (
            float(np.sum(a * it))
            if critere == "pire_cas"
            else 2 * k * math.sqrt(float(np.sum((a * it / (2 * k)) ** 2)))
        )
        assert large > r["budget"]


@pytest.mark.parametrize("critere", CRITERES)
@pytest.mark.parametrize("methode", ["egale", "proportionnelle", "iso"])
def test_maillon_fige_conserve(methode, critere):
    p = _probleme()
    p["condition"]["jmax"] = 1.2  # budget assez large pour garder l'arbre h6 figé
    r = repartirTolerances(p, methode, critere, figes=[1])
    arbre = iso286.lireDesignation("h6", 50.0)
    assert r["maillons"][1]["fige"]
    assert r["maillons"][1]["es"] == pytest.approx(arbre["es"], abs=1e-12)
    assert r["maillons"][1]["ei"] == pytest.approx(arbre["ei"], abs=1e-12)
    assert r["tenue"]


def test_erreur_tout_fige():
    with pytest.raises(ErreurChaine) as e:
        repartirTolerances(_probleme(), "egale", "pire_cas", figes=[0, 1, 2])
    assert e.value.identifiant == "Chaine:Inverse:figes"


def test_erreur_limite_manquante():
    p = _probleme()
    p["condition"]["jmax"] = None
    with pytest.raises(ErreurChaine) as e:
        repartirTolerances(p, "egale", "pire_cas")
    assert e.value.identifiant == "Chaine:Inverse:limites"


def test_erreur_budget_consomme():
    """L'alésage H7 (IT 0,035 mm) figé dépasse déjà le budget 1,06 − 1,03 = 0,03 mm."""
    with pytest.raises(ErreurChaine) as e:
        repartirTolerances(_probleme(), "egale", "pire_cas", figes=[0])
    assert e.value.identifiant == "Chaine:Inverse:budget"


# ---------------------------------------------------------------- recentrer le jeu (décalage d'un nominal)


def _deux_maillons(**plus) -> dict:
    """A = 30 (+, ± 0,1), B = 29 (−, ± 0,1), limites 0,5 à 1,1, k = 3 : jeu moyen 1,0, cible 0,8."""
    p = {
        "condition": {"nom": "J", "jmin": 0.5, "jmax": 1.1},
        "reglages": {"kSigma": 3, "tref": 20, "modeT": "uniforme", "tservice": 20},
        "maillons": [
            {"nom": "A", "sens": "+", "cote": 30.0, "es": 0.1, "ei": -0.1},
            {"nom": "B", "sens": "-", "cote": 29.0, "es": 0.1, "ei": -0.1},
        ],
    }
    p.update(plus)
    return p


def test_recentrer_cas_calcule_a_la_main():
    r = recentrerJeu(_deux_maillons())
    assert r["cible"] == pytest.approx(0.8)
    assert r["moyenne"] == pytest.approx(1.0)
    b = next(p for p in r["propositions"] if p["nom"] == "B")
    assert b["delta"] == pytest.approx(0.2)
    assert b["nouvelleCote"] == pytest.approx(29.2)
    assert b["avant"]["cpk"] == pytest.approx(0.1 / (3 * math.sqrt(2) * 0.1 / 3), rel=1e-9)  # 0,707
    assert b["avant"]["cpk"] == pytest.approx(0.7071, abs=1e-4)
    assert b["apres"]["cpk"] == pytest.approx(2.1213, abs=1e-4)
    assert b["apres"]["jeuMoyen"] == pytest.approx(0.8)
    assert "« B » de +0,2 mm" in b["texte"] and "0,71 → 2,12" in b["texte"]
    a = next(p for p in r["propositions"] if p["nom"] == "A")
    assert a["delta"] == pytest.approx(-0.2)  # A est compté en +


def test_recentrer_sans_deux_limites_leve_une_erreur():
    p = _deux_maillons()
    p["condition"]["jmax"] = None
    with pytest.raises(ErreurChaine):
        recentrerJeu(p)


def test_recentrer_rien_si_le_jeu_est_deja_centre():
    p = _deux_maillons()
    p["condition"].update(jmin=0.5, jmax=1.5)  # milieu = jeu moyen
    r = recentrerJeu(p)
    assert r["propositions"] == [] and r["message"]


def test_recentrer_seuil_de_un_dixieme_de_sigma():
    sigma = 0.1 * math.sqrt(2) / 3
    p = _deux_maillons()
    p["condition"].update(jmin=1.0 - 0.09 * sigma - 0.5, jmax=1.0 - 0.09 * sigma + 0.5)  # écart 0,09 σ : rien
    assert recentrerJeu(p)["propositions"] == []
    p["condition"].update(jmin=1.0 - 0.2 * sigma - 0.5, jmax=1.0 - 0.2 * sigma + 0.5)  # écart 0,2 σ : proposé
    assert recentrerJeu(p)["propositions"]


def test_recentrer_ecarte_iso_et_tolerance_generale_par_defaut():
    p = _deux_maillons()
    p["maillons"][1].update(iso="h7", cote=29.0)
    r = recentrerJeu(p)
    assert [x["nom"] for x in r["propositions"]] == ["A"]
    assert r["ecartes"][0]["motif"] == "désignation ISO"
    p["maillons"][1]["iso"] = "29 h7"  # désignation qui écrit la cote : jamais proposée, même sur demande
    assert [x["nom"] for x in recentrerJeu(p, inclure_normalises=True)["propositions"]] == ["A"]


def test_recentrer_iso_sans_cote_recalcule_le_palier():
    """Avec la désignation « H7 », le décalage change l'IT si la cote passe un palier ISO : le solveur le recalcule."""
    p = _deux_maillons()
    p["maillons"][0].update(cote=29.9, iso="H7", es=None, ei=None)
    p["maillons"][1].update(cote=29.0, iso="h6", es=None, ei=None)
    p["condition"].update(jmin=1.0, jmax=1.4)
    r = recentrerJeu(p, inclure_normalises=True)
    a = next(x for x in r["propositions"] if x["nom"] == "A")
    assert a["nouvelleCote"] > 30.0  # A passe du palier 18-30 au palier 30-50
    reel = solveurChaine({**p, "maillons": [{**p["maillons"][0], "cote": a["nouvelleCote"]}, p["maillons"][1]]})
    assert reel["IT"][0] == pytest.approx(iso286.toleranceIT(a["nouvelleCote"], 7) / 1000)
    assert a["apres"]["jeuMoyen"] == pytest.approx(reel["CF_moy"])
    assert a["apres"]["jeuMoyen"] != pytest.approx(r["cible"], abs=1e-4)  # le palier a déplacé le jeu moyen


def test_recentrer_maillon_a_moyenne_mesuree_ecarte():
    p = _deux_maillons()
    p["maillons"][1]["moyenne_reelle"] = 29.05
    r = recentrerJeu(p)
    assert [x["nom"] for x in r["propositions"]] == ["A"]
    assert "moyenne mesurée" in r["ecartes"][0]["motif"]


def test_recentrer_thermique_recalcule_avec_le_coefficient_en_service():
    p = _deux_maillons()
    p["reglages"].update(tservice=120)
    p["maillons"][0].update(alpha=23.0)  # l'aluminium dilate : le coefficient de A vaut 1 + α·ΔT
    r = recentrerJeu(p)
    a = next(x for x in r["propositions"] if x["nom"] == "A")
    reel = solveurChaine({**p, "maillons": [{**p["maillons"][0], "cote": a["nouvelleCote"]}, p["maillons"][1]]})
    assert reel["CF_moy"] == pytest.approx(r["cible"], abs=1e-3)
    assert a["apres"]["jeuMoyen"] == pytest.approx(reel["CF_moy"])


def test_recentrer_effet_sur_la_deuxieme_condition():
    p = _deux_maillons()
    autre = _deux_maillons()
    autre["condition"] = {"nom": "J2", "jmin": 0.6, "jmax": 1.4}  # jeu moyen 1,0 : B plus long l'écarte du milieu
    r = recentrerJeu(p, autre={"probleme": autre, "correspondance": [0, 1]})
    b = next(x for x in r["propositions"] if x["nom"] == "B")
    assert b["autre"]["nom"] == "J2"
    assert b["autre"]["apres"]["jeuMoyen"] == pytest.approx(0.8)
    assert b["autre"]["degrade"]
    assert "« J2 » : Cpk" in b["texte"] and "jeu plus mauvais" in b["texte"]
    seul = recentrerJeu(p, autre={"probleme": autre, "correspondance": [0, None]})
    assert next(x for x in seul["propositions"] if x["nom"] == "B")["autre"] is None


def test_recentrage_ecarte_les_maillons_geometriques():
    """Une zone de tolérance géométrique n'a pas de cote nominale à décaler."""
    from chainecotes.core.geometrie import maillonGeometrique

    p = _deux_maillons(condition={"nom": "J", "jmin": 0.8, "jmax": 1.4})
    p["maillons"].append(maillonGeometrique("planeite", 0.05, "+", nom="Planéité"))
    r = recentrerJeu(p)
    assert all(x["nom"] != "Planéité" for x in r["propositions"])
    assert any(x["nom"] == "Planéité" and "géométrique" in x["motif"] for x in r["ecartes"])


# ---------- décalage du maillon de réglage : le verdict « conforme » ne doit pas cacher un gros décalage ----------


def _cas_serrage(angle: float = 0.0) -> dict:
    """A 20 (+), B 15 (+), Carter F 39,5 (−), [0,2 ; 1,0] : jeu nominal de −4,5 mm (serrage) quand l'angle vaut 0."""

    def m(nom, sens, cote, ang=0.0):
        return {"nom": nom, "sens": sens, "cote": cote, "angle": ang, "iso": None, "es": 0.0, "ei": 0.0, "loi": "normale"}

    return {
        "condition": {"nom": "Jeu", "jmin": 0.2, "jmax": 1.0},
        "reglages": {"kSigma": 3, "tref": 20.0, "modeT": "uniforme", "tservice": 20.0},
        "maillons": [m("Pièce A", "+", 20.0, angle), m("Pièce B", "+", 15.0, angle), m("Carter F", "-", 39.5)],
    }


def test_decalage_important_jeu_de_serrage_avertit():
    r = repartirTolerances(_cas_serrage(), "egale", "pire_cas", [], 0)
    assert r["jeuNominal"] == pytest.approx(-4.5)
    assert r["decalage"] == pytest.approx(5.1)
    assert r["tenue"] and r["decalageImportant"]
    assert "−4,50" in r["avertissement"] and "Pièce A" in r["avertissement"] and "+5,10" in r["avertissement"]
    assert "hors de [0,20 ; 1,00]" in r["avertissement"] and "25,10" in r["avertissement"]


def test_decalage_important_cas_de_l_utilisateur_avec_angle():
    """Pièces A et B inclinées de 20° : le coefficient vaut cos 20° et le décalage de A atteint +7,67 mm."""
    r = repartirTolerances(_cas_serrage(20.0), "egale", "pire_cas", [], 0)
    assert r["decalage"] == pytest.approx(7.6735, abs=1e-3)
    assert r["maillons"][0]["es"] == pytest.approx(7.8124, abs=1e-3)
    assert r["jeuNominal"] == pytest.approx(-6.611, abs=1e-3)
    assert r["decalageImportant"] and "+7,67" in r["avertissement"] and "27,67" in r["avertissement"]


def test_decalage_faible_pas_d_avertissement():
    p = _cas_serrage()
    p["maillons"][2]["cote"] = 34.4  # jeu nominal 0,6 : déjà au milieu de [0,2 ; 1,0]
    r = repartirTolerances(p, "egale", "pire_cas", [], 0)
    assert r["jeuNominal"] == pytest.approx(0.6)
    assert r["decalage"] == pytest.approx(0.0, abs=1e-9)
    assert not r["decalageImportant"] and r["avertissement"] is None
    assert rep.verdictRepartition(r) == {"niveau": "succes", "message": r["message"], "avertissement": None}


def test_verdict_et_explication_citent_le_jeu_nominal():
    r = repartirTolerances(_cas_serrage(), "egale", "pire_cas", [], 0)
    v = rep.verdictRepartition(r)
    assert v["niveau"] == "avertissement" and v["avertissement"] == r["avertissement"]
    assert "le jeu est conforme" not in v["message"]
    assert "Conforme seulement avec un décalage de « Pièce A » de +5,10 mm" in v["message"]
    centrage = rep.explicationRepartition(r)[-1]["texte"]
    assert "−4,50 mm" in centrage and "Ce décalage est important" in centrage
    normal = repartirTolerances(_probleme(), "egale", "pire_cas")
    assert "jeu nominal" in rep.explicationRepartition(normal)[-1]["texte"]


# ---------- plusieurs maillons de réglage, maillons à cote nominale modifiable ----------


def _milieu(r: dict) -> float:
    c = r["verification"]["condition"]
    return (c["jmin"] + c["jmax"]) / 2


def test_deux_reglages_se_partagent_le_decalage_en_effet_sur_le_jeu():
    """A et B décalent leurs écarts : Σ coef·décalage = D, jeu moyen au milieu, cotes nominales inchangées."""
    r = repartirTolerances(_cas_serrage(), "egale", "pire_cas", [], [0, 1])
    coef = r["verification"]["coef"]
    d = _milieu(r) - r["jeuNominal"]
    lignes = r["maillons"]
    assert sum(coef[i] * lignes[i]["decalage"] for i in range(3)) == pytest.approx(d)
    assert coef[0] * lignes[0]["decalage"] == pytest.approx(d / 2) and coef[1] * lignes[1]["decalage"] == pytest.approx(d / 2)
    assert lignes[2]["decalage"] == 0.0
    assert r["verification"]["CF_moy"] == pytest.approx(_milieu(r)) and r["tenue"]
    assert r["reglages"] == [0, 1] and r["modifiables"] == [] and r["reglage"] == 0
    assert r["decalage"] == pytest.approx(lignes[0]["decalage"])
    assert all(m["cote"] == m["coteAvant"] for m in lignes)
    assert lignes[0]["es"] == pytest.approx(lignes[0]["IT"] / 2 + lignes[0]["decalage"])


def test_un_modifiable_change_la_cote_nominale_et_garde_les_ecarts_centres():
    r = repartirTolerances(_cas_serrage(), "egale", "pire_cas", [], None, modifiables=[2])
    ligne = r["maillons"][2]
    d = _milieu(r) - r["jeuNominal"]
    assert ligne["coteAvant"] == 39.5
    assert ligne["decalage"] == pytest.approx(d / r["verification"]["coef"][2])  # coef −1 : le carter diminue de D
    assert ligne["cote"] == pytest.approx(39.5 + ligne["decalage"])
    assert ligne["es"] == pytest.approx(-ligne["ei"]) and ligne["es"] == pytest.approx(ligne["IT"] / 2)
    assert r["reglages"] == [] and r["modifiables"] == [2] and r["reglage"] == 2
    assert r["verification"]["Cote"][2] == pytest.approx(ligne["cote"])
    assert r["verification"]["CF_moy"] == pytest.approx(_milieu(r)) and r["tenue"]
    apres = rep.problemeRepartition({"probleme": _cas_serrage(), "sortie": r})
    assert apres["maillons"][2]["cote"] == pytest.approx(ligne["cote"]) and apres["maillons"][0]["cote"] == 20.0


def test_un_reglage_et_un_modifiable():
    r = repartirTolerances(_cas_serrage(), "egale", "pire_cas", [], [0], modifiables=[1])
    coef = r["verification"]["coef"]
    d = _milieu(r) - r["jeuNominal"]
    a, b = r["maillons"][0], r["maillons"][1]
    assert r["reglages"] == [0] and r["modifiables"] == [1] and r["absorbeurs"] == [0, 1]
    assert a["cote"] == a["coteAvant"] and a["es"] == pytest.approx(a["IT"] / 2 + a["decalage"])
    assert b["cote"] == pytest.approx(b["coteAvant"] + b["decalage"]) and b["es"] == pytest.approx(b["IT"] / 2)
    assert coef[0] * a["decalage"] == pytest.approx(d / 2) and coef[1] * b["decalage"] == pytest.approx(d / 2)
    assert r["verification"]["CF_moy"] == pytest.approx(_milieu(r)) and r["tenue"]
    v = rep.verdictRepartition(r)
    assert v["niveau"] == "avertissement" and "« Pièce A » de" in v["message"] and "« Pièce B » passe de 15 à" in v["message"]
    assert "partagent" in r["avertissement"]
    centrage = rep.explicationRepartition(r)[-1]["texte"]
    assert "« Pièce B » passe de 15 à" in centrage and "« Pièce A » de" in centrage
    colonnes = rep.colonnesRepartition({"sortie": r, "itAvant": [0.0, 0.0, 0.0]})
    assert colonnes["Cote après (mm)"][1] == pytest.approx(b["cote"]) and colonnes["Décalage (mm)"][2] == 0.0


def test_ancien_appel_reglage_entier_et_nom_reglage():
    p = _cas_serrage()
    neuf = repartirTolerances(p, "egale", "pire_cas", [], [0])
    entier = repartirTolerances(p, "egale", "pire_cas", [], 0)
    ancien = repartirTolerances(p, "egale", "pire_cas", reglage=0)
    for r in (entier, ancien):
        assert r["decalage"] == pytest.approx(neuf["decalage"]) and r["decalage"] == pytest.approx(5.1)
        assert r["reglage"] == 0 and r["reglages"] == [0] and r["tenue"]
    par_defaut = repartirTolerances(p, "egale", "pire_cas")
    assert par_defaut["reglage"] == 0 and par_defaut["decalage"] == pytest.approx(5.1)


def test_un_maillon_fige_ne_peut_pas_absorber():
    p = _cas_serrage()
    p["condition"].update(jmin=0.2, jmax=1.0)
    p["maillons"][0].update(iso=None, es=0.01, ei=-0.01)
    r = repartirTolerances(p, "egale", "pire_cas", [0], [0, 1], modifiables=[0])
    assert r["absorbeurs"] == [1] and r["reglages"] == [1] and r["modifiables"] == []
    assert r["maillons"][0]["decalage"] == 0.0 and r["maillons"][0]["es"] == pytest.approx(0.01)
    vide = repartirTolerances(p, "egale", "pire_cas", [0], [0], modifiables=[0, 9])  # figé et hors plage : premier libre
    assert vide["absorbeurs"] == [1]


def test_modifiable_a_cote_negative_est_refuse():
    p = _cas_serrage()
    p["condition"].update(jmin=39.0, jmax=39.2)  # milieu 39,1 : A (20) devrait passer à 20 + 43,6 + … ; Carter à < 0
    with pytest.raises(ErreurChaine) as e:
        repartirTolerances(p, "egale", "pire_cas", [], None, modifiables=[2])
    assert e.value.identifiant == "Chaine:Inverse:cote" and "Carter F" in e.value.message


def test_cote_a_90_degres_est_ignoree_comme_absorbeur():
    p = _cas_serrage()
    p["maillons"][1]["angle"] = 89.99999999999  # coef nul : B n'agit plus sur le jeu
    r = repartirTolerances(p, "egale", "pire_cas", [], [0, 1], modifiables=[1])
    d = _milieu(r) - r["jeuNominal"]
    assert r["maillons"][1]["decalage"] == 0.0 and r["maillons"][1]["cote"] == r["maillons"][1]["coteAvant"]
    assert r["verification"]["coef"][0] * r["maillons"][0]["decalage"] == pytest.approx(d)  # A porte tout le décalage
    assert r["verification"]["CF_moy"] == pytest.approx(_milieu(r)) and r["tenue"]
