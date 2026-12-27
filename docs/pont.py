"""Pont entre la page web (JavaScript) et le calcul Python de l'application : entrées et sorties en JSON.

Le navigateur appelle ces fonctions par Pyodide ; elles servent aussi aux essais en Python ordinaire (essai_pont.py).
Rien n'est calculé en JavaScript : la page ne fait qu'afficher ce que ce module renvoie.
"""

import base64
import functools
import json
import math
import re
from datetime import datetime

from chainecotes.core import ajustement as ajust
from chainecotes.core import cout as cout_mod
from chainecotes.core import filetage as filet
from chainecotes.core import geometrie as geo
from chainecotes.core import rotulage as rot
from chainecotes.core.chaine import capabilitesMaillons, contributions, libelleVerdict
from chainecotes.core.donnees import chargerJson
from chainecotes.core.construction import construireChaines, exempleAssistant, lireSaisie, surfaces
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.formules import texVersHtml
from chainecotes.core.inertiel import analyseInertielle, verdictBender
from chainecotes.core.inverse import recentrerJeu
from chainecotes.core.iso2768 import tolGenerale
from chainecotes.core.iso286 import (
    COTES_USUELLES,
    LETTRES_ALESAGE,
    LETTRES_ARBRE,
    QUALITES,
    USAGE_QUALITE,
    libellesPlages,
    lireDesignation,
    plusProche,
)
from chainecotes.core.materiaux import (
    PERSONNALISE,
    alphaMateriau,
    courbesMateriaux,
    domaineEmploi,
    filtrerLignes,
    listeMateriaux,
    nomsMateriaux,
    sourcesMateriaux,
)
from chainecotes.core.nombres import fr, ppmLisible, ppmSimule
from chainecotes.core.sensibilite import gainSiResserre, indicesSensibilite
from chainecotes.plots import graphiques
from chainecotes.plots._common import intervalle
from chainecotes.plots.ajustement import figureZones
from chainecotes.plots.assistant import figureConstruction
from chainecotes.plots.materiaux import figureDilatation
from chainecotes.plots.optimisation import figureCoutsMaillons, figureITAvantApres, figureScenarios
from chainecotes.plots.rotulage import figureRotulage
from chainecotes.plots.schema import figureSchema
from chainecotes.plots.comparatif import figuresComparatif
from chainecotes.plots.mecanisme import figureCpkMecanisme
from chainecotes.services import comparatif
from chainecotes.services import import_maillons
from chainecotes.services import revisions as revisions_mod
from chainecotes.services import mecanisme as meca
from chainecotes.services import procedes_atelier, projet_io
from chainecotes.services.tolerance import lireTolerance
from chainecotes.services import repartition as rep
from chainecotes.services.cartouche import CHAMPS as CHAMPS_CARTOUCHE
from chainecotes.services.cartouche import STATUTS, empreinte
from chainecotes.services.scenarios import comparerScenarios
from chainecotes.services.calcul import apercuChaine, calculerChaine
from chainecotes.services.conclusion import CPK_CIBLE, conclusionEtude
from chainecotes.services.controles import controlerProbleme
from chainecotes.services.exemples import chargerExemple, lignesMaillons, listeExemples, texteCondition
from chainecotes.services.explications import explicationsCalcul

N_TIRAGES = 200_000  # comme le bureau : mêmes résultats
TOL = 1e-9  # mm, même tolérance de comparaison que le solveur
CLASSE = {"Conforme": "succes", "Non conforme": "erreur", "Sans limite": "info"}


# ---------- exemples, matériaux ----------


def exemples() -> str:
    """Liste des exemples (id, titre, description) en JSON."""
    return json.dumps([{k: e[k] for k in ("id", "titre", "description") if k in e} for e in listeExemples()])


def charger(identifiant: str) -> str:
    """Problème d'un exemple en JSON."""
    return json.dumps(chargerExemple(identifiant), allow_nan=False)


def materiaux() -> str:
    """Noms des matériaux connus (JSON) ; « Personnalisé » est exclu : la colonne α sert aux valeurs libres."""
    return json.dumps([n for n in nomsMateriaux() if n != PERSONNALISE])


# ---------- saisie de la page → problème ----------


def _vide(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


# ---------- limite de taille des nombres saisis ----------

PLAFOND = 1e18  # valeur absolue maximale d'un nombre saisi (ou lu dans un fichier, un lien) ; au-delà, l'unité est fausse
_ID_PLAFOND = "Chaine:Saisie:plafond"
_CHAMPS_CONDITION = {"jmin": "Jmin", "jmax": "Jmax"}  # mm ; l'infini (côté sans limite) reste permis
_CHAMPS_REGLAGES = {
    "kSigma": ("le procédé garanti k", ""),
    "tref": ("la température de référence", " °C"),
    "tservice": ("la température de service", " °C"),
    "decentrage": ("le décentrage", " σ_J"),
}
_CHAMPS_MAILLON = {
    "cote": ("la cote nominale", " mm"),
    "es": ("l'écart supérieur", " mm"),
    "ei": ("l'écart inférieur", " mm"),
    "alpha": ("le coefficient de dilatation", " µm/m/K"),
    "tservice": ("la température de service", " °C"),
    "derive": ("la dérive", " µm / 1000 pièces"),
    "facteur": ("le facteur", ""),
    "angle": ("l'angle", " °"),
    "sigma_reel": ("l'écart type mesuré", " mm"),
    "moyenne_reelle": ("la moyenne mesurée", " mm"),
    "imageAngle": ("l'inclinaison de l'image", " °"),
}


def _trop_grand(v) -> str | None:
    """Texte du nombre si c'est un nombre fini de valeur absolue > PLAFOND, sinon None (vide, texte, infini, nan : non concernés)."""
    if v is None or isinstance(v, bool):
        return None
    try:
        x = float(v)
    except OverflowError:  # entier de plusieurs centaines de chiffres
        return "un nombre démesuré"
    except (TypeError, ValueError):
        return None
    return fr(x, ".6g") if math.isfinite(x) and abs(x) > PLAFOND else None


def _refus(prefixe: str, sujet: str, quoi: str, valeur: str, unite: str) -> ErreurChaine:
    return ErreurChaine(_ID_PLAFOND, f"{prefixe}{sujet} : {quoi} vaut {valeur}, au-delà de 10¹⁸{unite} : vérifiez l'unité.")


def _controlerAngle(angle, sujet: str) -> None:
    """Refuse (ErreurChaine) un angle de cote hors de ]−90° ; 90°[ : au-delà, cos θ devient négatif et le sens de la cote
    s'inverse (règle du site : la page « Angle et levier » l'impose aussi). Vide, texte ou nan : non concernés ici."""
    if angle is None or isinstance(angle, bool):
        return
    try:
        x = float(angle)
    except (OverflowError, TypeError, ValueError):
        return
    if math.isfinite(x) and abs(x) >= 90:
        raise ErreurChaine(
            _ID_PLAFOND,
            f"{sujet} : l'angle ({fr(x, '.6g')} °) doit rester strictement entre −90° et +90° ; au-delà, cos θ devient négatif "
            "et le sens de la cote s'inverse. Pour inverser une cote, changez son sens (+ ou −).",
        )


def _controlerPlafond(p: dict, prefixe: str = "") -> None:
    """Refuse (ErreurChaine) tout nombre fini de valeur absolue > PLAFOND dans un problème (condition, réglages, maillons).

    Une valeur infinie ou nan n'est pas jugée ici (jmin et jmax infinis = côté sans limite ; le reste est refusé par le calcul).
    Le message dit où est la valeur, ce qu'elle vaut et dans quelle unité : le plus souvent une unité mal choisie.
    """
    condition, reglages = p.get("condition") or {}, p.get("reglages") or {}
    for cle, nom in _CHAMPS_CONDITION.items():
        if (v := _trop_grand(condition.get(cle))) is not None:
            raise _refus(prefixe, "Cote condition", nom, v, " mm")
    for cle, (quoi, unite) in _CHAMPS_REGLAGES.items():
        if (v := _trop_grand(reglages.get(cle))) is not None:
            raise _refus(prefixe, "Réglages", quoi, v, unite)
    for i, m in enumerate(p.get("maillons") or [], start=1):
        nom = m.get("nom")
        sujet = f"Maillon {i}" + (f" ({nom})" if isinstance(nom, str) and nom.strip() else "")
        for cle, (quoi, unite) in _CHAMPS_MAILLON.items():
            if (v := _trop_grand(m.get(cle))) is not None:
                raise _refus(prefixe, sujet, quoi, v, unite)
        _controlerAngle(m.get("angle"), prefixe + sujet)


class _ProblemeRefuse(dict):
    """Problème refusé par le plafond, que le calcul des services copie (deepcopy) avant de le calculer : la copie relève
    alors l'erreur, et la colonne ou la chaîne est signalée en erreur sans empêcher les autres de se calculer."""

    def __init__(self, probleme: dict, erreur: ErreurChaine):
        super().__init__(probleme)
        self._erreur = erreur

    def __deepcopy__(self, memo):
        raise self._erreur


def _nettoyer(p: dict, garderCartouche: bool = False, controler: bool = True, garderPieces: bool = False,
               garderPlan: bool = False) -> dict:
    """Cases vides de la page (texte vide) → None pour la condition et les réglages, champ absent pour un maillon.

    Refuse (ErreurChaine) un nombre dont la valeur absolue dépasse PLAFOND, sauf si controler est faux. Les clés inconnues
    sont retirées ; le cartouche et les pièces et le plan (fichier d'étude seulement) ne sont gardés que sur demande.
    """
    sortie = {
        "condition": {k: (None if _vide(v) else v) for k, v in p.get("condition", {}).items()},
        "reglages": {k: (None if _vide(v) else v) for k, v in p.get("reglages", {}).items()},
        "maillons": [{k: v for k, v in m.items() if not _vide(v)} for m in p.get("maillons", [])],
    }
    if garderCartouche and p.get("cartouche"):
        sortie["cartouche"] = p["cartouche"]
    if garderPieces and p.get("pieces"):
        sortie["pieces"] = p["pieces"]
    if garderPlan and p.get("plan"):
        sortie["plan"] = p["plan"]
    if controler:
        _controlerPlafond(sortie)
    return sortie


# ---------- erreurs arithmétiques inattendues ----------

PHRASE_ARITHMETIQUE = (
    "Le calcul sort du domaine des nombres (division par zéro ou valeur trop grande) : "
    "vérifiez les cotes, les tolérances et les limites saisies."
)
_MOTIFS_ARITHMETIQUES = ("math domain error", "cannot convert float", "out of range float values", "infs or nans")


def _phraseArithmetique(e: BaseException) -> str | None:
    """Phrase française pour une erreur arithmétique non prévue, ou None si l'erreur n'est pas de ce type.

    Concerne ZeroDivisionError, OverflowError, FloatingPointError (toutes des ArithmeticError) et les ValueError de
    nombres hors domaine (« math domain error », « cannot convert float infinity », nan ou inf à écrire en JSON).
    Les autres erreurs ne sont pas traduites : un vrai bug ne doit pas être masqué.
    """
    if isinstance(e, ArithmeticError):
        return PHRASE_ARITHMETIQUE
    if isinstance(e, ValueError) and any(m in str(e).lower() for m in _MOTIFS_ARITHMETIQUES):
        return PHRASE_ARITHMETIQUE
    return None


def _messageSaisie(e: BaseException, debut: str = "Saisie incomplète") -> str:
    """Message d'erreur d'une saisie : la phrase arithmétique si c'en est une, sinon « début : texte de l'erreur »."""
    return _phraseArithmetique(e) or f"{debut} : {e}"


def _traduireArithmetique(f):
    """Pour une fonction du pont qui renvoie du JSON : une erreur arithmétique non prévue devient {"erreur": phrase}."""

    @functools.wraps(f)
    def enveloppe(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except (ArithmeticError, ValueError) as e:
            phrase = _phraseArithmetique(e)
            if phrase is None:
                raise
            return json.dumps({"erreur": phrase})

    return enveloppe


# Parties du gabarit Plotly (mise en page) que les figures du site, faites de barres et de courbes, peuvent utiliser.
_GABARIT = ("annotationdefaults", "autotypenumbers", "colorway", "font", "hoverlabel", "hovermode", "paper_bgcolor",
            "plot_bgcolor", "shapedefaults", "title", "xaxis", "yaxis")


def _figJson(fig) -> dict:
    """Figure Plotly en dict pour la page, avec un gabarit réduit à ce qui sert (le complet pèse 7 Ko par figure).

    Gardés : les réglages de mise en page de _GABARIT et ceux des seuls types de tracés présents : même rendu.
    """
    f = json.loads(fig.to_json())
    gabarit = f["layout"].get("template")
    if gabarit:
        types = {t.get("type", "scatter") for t in f["data"]}
        f["layout"]["template"] = {
            "data": {k: v for k, v in gabarit.get("data", {}).items() if k in types},
            "layout": {k: v for k, v in gabarit.get("layout", {}).items() if k in _GABARIT},
        }
    return f


def _figure(ident: str, titre: str, fig, legende: str) -> dict:
    return {"id": ident, "titre": titre, "legende": legende, "fig": _figJson(fig)}


def _table(entetes: list[str], lignes: list[list], classes: list[str] | None = None) -> dict:
    """Tableau pour la page : en-têtes, lignes de textes, et si besoin une classe de couleur par ligne."""
    return {"entetes": entetes, "lignes": [[str(c) for c in ligne] for ligne in lignes], "classes": classes}


def apercu(texte: str, echelle: bool = True) -> str:
    """Aperçu pendant la saisie : schéma de la chaîne, pire des cas et contrôles de cohérence (sans Monte-Carlo).

    echelle : True, flèches du schéma proportionnelles aux cotes ; False, « schéma lisible » (longueurs compressées).

    Sortie JSON : fig, legende (schéma), erreur (texte ou null), pireCas et statistique (niveau, texte, ou null),
    partsVariance (% de la variance du jeu par maillon, dans l'ordre des maillons, ou null) et controles
    (liste de niveau, maillon, message).
    """
    probleme = _nettoyer(json.loads(texte), controler=False)
    try:
        _controlerPlafond(probleme)
    except ErreurChaine as e:
        return _apercuRefuse(e.message)
    try:
        return _apercu(probleme, bool(echelle))
    except (ArithmeticError, ValueError) as e:
        phrase = _phraseArithmetique(e)
        if phrase is None:
            raise
        return _apercuRefuse(phrase)


def _apercuRefuse(message: str) -> str:
    """Aperçu d'une saisie refusée (nombre trop grand, erreur arithmétique) : schéma vide et message, sans calcul."""
    fig, legende = figureSchema({"condition": {}, "reglages": {}, "maillons": []}, {"erreur": message})
    return json.dumps({"fig": _figJson(fig), "legende": legende, "erreur": message, "pireCas": None, "statistique": None, "partsVariance": None, "controles": []})


def _apercu(probleme: dict, echelle: bool = True) -> str:
    ap = apercuChaine(probleme)
    fig, legende = figureSchema(probleme, ap, echelle)
    pire = stat = parts = None
    if "erreur" not in ap:
        res, v = ap["res"], ap["verdicts"]
        c, p = res["condition"], v["pireCas"]
        verdict = libelleVerdict(p["ok"], c)
        pire = {
            "niveau": CLASSE[verdict],
            "texte": f"Pire des cas : {verdict.lower()}. Jeu de {fr(p['min'])} à {fr(p['max'])} mm, "
            f"limites exigées {intervalle(c['jmin'], c['jmax'])} mm.",
        }
        # Statistique : même règle que le calcul complet (± kσ autour du jeu moyen et de la moyenne du procédé), sans Monte-Carlo.
        r, rp = v["rssK"], v["rssProc"]
        verdictStat = libelleVerdict(r["ok"] and rp["ok"], c)
        stat = {
            "niveau": CLASSE[verdictStat],
            "texte": f"Statistique ± {fr(res['k_sigma'], 'g')} σ : {verdictStat.lower()}. Jeu de {fr(rp['min'])} à {fr(rp['max'])} mm."
            if res["decalage"] != 0
            else f"Statistique ± {fr(res['k_sigma'], 'g')} σ : {verdictStat.lower()}. Jeu de {fr(r['min'])} à {fr(r['max'])} mm.",
        }
        parts = [round(x["partVariance"], 4) for x in contributions(res)]  # % de la variance du jeu, dans l'ordre des maillons
    return json.dumps(
        {
            "fig": _figJson(fig),
            "legende": legende,
            "erreur": ap.get("erreur"),
            "pireCas": pire,
            "statistique": stat,
            "partsVariance": parts,
            "controles": [{k: x[k] for k in ("niveau", "maillon", "message")} for x in controlerProbleme(probleme)],
        },
        allow_nan=False,
    )


# ---------- calcul complet ----------


def _resultats(bundle: dict) -> dict:
    """Valeurs clés, verdicts par méthode et tableau des maillons (onglet « Résultats »)."""
    res, v, mc = bundle["res"], bundle["verdicts"], bundle["mc"]
    c, k = res["condition"], res["k_sigma"]
    exact = bundle.get("ppmExact")
    ppmMc = "—" if mc is None else ppmSimule(mc)
    valeurs = [
        ["Jeu nominal", f"{fr(res['CF_nom'])} mm"],
        ["Jeu moyen", f"{fr(res['CF_moy'])} mm"],
        ["Jeu mini", f"{fr(res['CF_min'])} mm"],
        ["Jeu maxi", f"{fr(res['CF_max'])} mm"],
        ["Écart-type σ", f"{fr(res['CF_sigma'], '.5f')} mm"],
        ["Cp", fr(v["cp"], ".3g")],
        ["Cpk", fr(v["cpk"], ".3g")],
        ["ppm (formule normale)" if exact is not None else "ppm (formule)", ppmLisible(v['ppm'])],
        *([["ppm (lois des maillons)", ppmLisible(exact)]] if exact is not None else []),
        ["ppm (Monte-Carlo)", ppmMc],
        *([["Décalage thermique", f"{fr(res['dJ_th'], '+.4f')} mm"]] if res["thermique_actif"] else []),
    ]
    plages = [
        ("Pire des cas", v["pireCas"]),
        (f"RSS ± {fr(k, 'g')} σ", v["rssK"]),
        ("RSS ± 6 σ", v["rss6"]),
        *([(f"RSS ± {fr(k, 'g')} σ (moyenne du procédé)", v["rssProc"])] if res["decalage"] != 0 else []),
        ("Statistique majorée (Bender, × 1,5)", verdictBender(res)),
    ]
    lignes = [[nom + (" (borné au pire des cas)" if p.get("bornee") else ""), fr(p["min"]), fr(p["max"]), libelleVerdict(p["ok"], c)] for nom, p in plages]
    if mc is not None:
        bas, haut = mc["quantiles"]["bas"], mc["quantiles"]["haut"]
        ok = bas >= c["jmin"] - TOL and haut <= c["jmax"] + TOL
        lignes.append(["Monte-Carlo 0,135–99,865 %", fr(bas), fr(haut), libelleVerdict(ok, c)])
    maillons = _table(
        ["Maillon", "ES (mm)", "EI (mm)", "IT (mm)", "C moy (mm)", "α (1e-6/K)", "Part pire cas (%)", "Part statistique (%)"],
        [
            [nom, fr(es), fr(ei), fr(it), fr(cm), fr(1e6 * float(a), ".2f"), fr(x["partPireCas"], ".1f"), fr(x["partVariance"], ".1f")]
            for nom, es, ei, it, cm, a, x in zip(
                res["Nom"], res["ES"], res["EI"], res["IT"], res["C_moy"], res["alpha"], bundle["contributions"], strict=True
            )
        ],
    )
    caps = capabilitesMaillons(res)
    capabilite = None
    if any(x["mesure"] for x in caps):
        capabilite = _table(
            ["Maillon", "Origine", "Moyenne (mm)", "σ (mm)", "Cp", "Cpk"],
            [
                [x["nom"], "Mesures de l'atelier" if x["mesure"] else "Modèle de la loi", fr(x["moyenne"]),
                 fr(x["sigma"], ".5f"), fr(x["cp"], ".2f"), fr(x["cpk"], ".2f")]
                for x in caps
            ],
        )
    return {
        "metriques": valeurs,
        "verdicts": _table(["Méthode", "Jeu mini (mm)", "Jeu maxi (mm)", "Verdict"], lignes, [CLASSE[x[3]] for x in lignes]),
        "limites": f"Limites exigées : {intervalle(c['jmin'], c['jmax'])} mm.",
        "maillons": maillons,
        "legendeMaillons": "Part pire cas : |aᵢ|·ITᵢ/2 rapporté à la somme. Part statistique : σᵢ² rapporté à la variance du jeu.",
        "capabilite": capabilite,
    }


def _statistiques(bundle: dict) -> dict:
    """Tirage Monte-Carlo (tableau) et tolérancement inertiel de Pillet."""
    res, v, mc = bundle["res"], bundle["verdicts"], bundle["mc"]
    sortie = {"monteCarlo": None, "inertiel": None}
    if mc is not None:
        q = mc["quantiles"]
        ppmMc = ppmSimule(mc)
        sortie["monteCarlo"] = {
            "texte": f"{mc['n']:,} tirages (graine {mc['graine']}).".replace(",", " "),
            "table": _table(
                ["Grandeur", "Monte-Carlo", "Formule"],
                [
                    ["Moyenne (mm)", fr(mc["moyenne"], ".5f"), fr(res["CF_moy"], ".5f")],
                    ["Écart-type (mm)", fr(mc["ecartType"], ".5f"), fr(res["CF_sigma"], ".5f")],
                    ["Quantile 0,135 % (mm)", fr(q["bas"], ".5f"), ""],
                    ["Médiane (mm)", fr(q["mediane"], ".5f"), ""],
                    ["Quantile 99,865 % (mm)", fr(q["haut"], ".5f"), ""],
                    ["Tirages hors limites", f"{mc['nHors']} sur {mc['n']}", ""],
                    ["ppm", ppmMc, ppmLisible(v['ppm'])],
                    ["Cp", fr(mc["cp"], ".3g"), fr(v["cp"], ".3g")],
                    ["Cpk", fr(mc["cpk"], ".3g"), fr(v["cpk"], ".3g")],
                ],
            ),
        }
    r = analyseInertielle(res)
    inertiel = {
        "metriques": [
            ["Inertie du jeu", f"{fr(r['inertieJeu'], '.5f')} mm"],
            ["Cible du jeu", f"{fr(r['cible'], '.4f')} mm"],
            ["Inertie maxi", f"{fr(r['inertieMax'], '.5f')} mm"],
            ["Cpi", fr(r["cpi"], ".3g")],
        ],
        "table": None,
        "info": None,
    }
    if math.isfinite(r["inertieMax"]):
        inertiel["table"] = _table(
            ["Maillon", "σ (mm)", "Écart à la cote moyenne (mm)", "Inertie (mm)", "IT inertiel possible (mm)",
             "IT à contribution égale au pire des cas (mm)"],
            [[x["nom"], fr(x["sigma"]), fr(x["ecart"]), fr(x["inertie"]), fr(x["itInertiel"]), fr(x["itPireCas"])]
             for x in r["liens"]],
        )
    else:
        inertiel["info"] = "Le tolérancement inertiel demande les deux limites Jmin et Jmax de la cote condition."
    sortie["inertiel"] = inertiel
    return sortie


def _sensibilite(bundle: dict) -> dict:
    """Indices de Sobol (tableau) et gain si un seul maillon est resserré à 50 % de son IT ; figure : voir figures()."""
    res = bundle["res"]
    sortie = {"table": None}
    if res["CF_sigma"] > 0:
        indices, gains = indicesSensibilite(res), gainSiResserre(res, 0.5)
        sortie["table"] = _table(
            ["Maillon", "Rang", "Indice de Sobol (%)", "Part pire cas (%)", "σ du jeu si resserré (mm)",
             "Gain sur σ (%)", "Cpk si resserré", "ppm si resserré"],
            [
                [x["nom"], x["rang"], fr(100 * x["indice"], ".1f"), fr(100 * x["partPireCas"], ".1f"),
                 fr(g["sigma"], ".5f"), fr(g["gainSigmaPct"], ".1f"), fr(g["cpk"], ".3f"), ppmLisible(g["ppm"], False)]
                for x, g in zip(indices, gains, strict=True)
            ],
        )
    return sortie


_dernier: dict = {"cle": None, "bundle": None}  # dernier calcul : le texte de l'étude le reprend au lieu de tout refaire


def _bundle(texte: str, garderCartouche: bool = False) -> dict:
    """Résultat du calcul de l'étude (JSON) : celui du dernier « Calculer » s'il porte sur la même saisie, sinon recalculé."""
    if _dernier["cle"] == texte and _dernier["bundle"] is not None:
        return _dernier["bundle"]
    bundle = calculerChaine(_nettoyer(json.loads(texte), garderCartouche=garderCartouche), n=N_TIRAGES)
    _dernier.update(cle=texte, bundle=bundle)
    return bundle


def _valeurJauge(v: float) -> str:
    """Valeur écrite sur la jauge : 4 décimales comme ailleurs ; 4 chiffres significatifs quand elles ne diraient plus rien."""
    return fr(v) if v == 0 or 1e-3 <= abs(v) < 1e6 else fr(v, ".4g")


def _jauge(bundle: dict) -> dict | None:
    """Jauge sous le verdict : limites (None si absente), plages du jeu et jeu moyen, en nombres et en texte.

    Chaque plage dit si elle passe sous Jmin (« sous ») ou au-dessus de Jmax (« dessus »). None si un nombre n'est pas fini.
    """
    res, v = bundle["res"], bundle["verdicts"]
    c, k = res["condition"], fr(res["k_sigma"], "g")
    plages = [("pire", "Pire des cas", v["pireCas"]), ("stat", f"Statistique ± {k} σ", v["rssK"])]
    if res["decalage"] != 0:
        plages.append(("proc", f"± {k} σ, moyenne du procédé", v["rssProc"]))
    moyen = float(res["CF_moy"])
    if not all(math.isfinite(x) for x in [moyen, *(p[cote] for _, _, p in plages for cote in ("min", "max"))]):
        return None
    limites = {cle: float(c[cle]) if math.isfinite(c[cle]) else None for cle in ("jmin", "jmax")}
    return {
        "nom": c["nom"],
        **limites,
        **{f"{cle}Texte": None if x is None else _valeurJauge(x) for cle, x in limites.items()},
        "plages": [
            {
                "cle": cle, "nom": nom, "min": float(p["min"]), "max": float(p["max"]),
                "texte": f"{_valeurJauge(p['min'])} à {_valeurJauge(p['max'])} mm",
                "sous": bool(p["min"] < c["jmin"] - TOL), "dessus": bool(p["max"] > c["jmax"] + TOL),
            }
            for cle, nom, p in plages
        ],
        "moyen": moyen,
        "moyenTexte": f"{_valeurJauge(moyen)} mm",
    }


def _decision(bundle: dict, conclusion: dict) -> dict:
    """Chiffres clés sous le verdict, jauge et cotes qui pèsent le plus (bloc « Décision » de la page).

    « repetes » : les grandeurs de l'onglet « Résultats » déjà montrées par ces chiffres, que la page n'écrit pas deux fois.
    """
    v = bundle["verdicts"]
    exact = bundle.get("ppmExact") is not None
    chiffres = [["Jeu mini (pire cas)", f"{fr(v['pireCas']['min'])} mm"], ["Jeu maxi (pire cas)", f"{fr(v['pireCas']['max'])} mm"]]
    repetes = ["Jeu mini", "Jeu maxi"]
    if math.isfinite(v["cpk"]):
        chiffres.append(["Cpk", fr(v["cpk"], ".3g")])
        repetes.append("Cpk")
    chiffres.append(["Hors tolérance (loi normale)" if exact else "Hors tolérance", ppmLisible(v["ppm"])])
    repetes.append("ppm (formule normale)" if exact else "ppm (formule)")
    return {"chiffres": chiffres, "repetes": repetes, "jauge": _jauge(bundle), "principaux": conclusion["principaux"]}


@_traduireArithmetique
def calculer(texte: str) -> str:
    """Calcul complet d'un problème (JSON) : verdict, conseil, tableaux, explications. Les figures : voir figures().

    Sortie JSON : {"erreur": message} si la saisie est invalide, sinon niveau, titre, conseil, details,
    avertissements, resultats, statistiques, sensibilite, explications.
    """
    try:
        probleme = _nettoyer(json.loads(texte))
        ap = apercuChaine(probleme)
        if "erreur" in ap:
            return json.dumps({"erreur": ap["erreur"]})
        bundle = calculerChaine(probleme, n=N_TIRAGES)
        _dernier.update(cle=texte, bundle=bundle)
        conclusion = conclusionEtude(bundle)
        return json.dumps(
            {
                "niveau": conclusion["niveau"],
                "titre": conclusion["titre"],
                "conseil": conclusion["conseils"][0] if conclusion["conseils"] else "",
                "conseils": conclusion["conseils"],
                "details": conclusion["details"],
                "avertissements": bundle["avertissements"],
                "decision": _decision(bundle, conclusion),
                "resultats": _resultats(bundle),
                "statistiques": _statistiques(bundle),
                "sensibilite": _sensibilite(bundle),
                "explications": [
                    {"titre": s["titre"], "texte": s["texte"], "formules": [texVersHtml(f) for f in s["formules"]]}
                    for s in explicationsCalcul(bundle)
                ],
            },
            allow_nan=False,
        )
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})


def _figuresOnglet(bundle: dict, onglet: str) -> list:
    """Figures d'un onglet des résultats : (identifiant, titre, fonction qui la dessine)."""
    if onglet == "statistiques":
        return [
            ("montecarlo", "Monte-Carlo", graphiques.figureMonteCarlo),
            ("distribution", "Distribution", graphiques.figureDistribution),
            ("risque", "Risque selon le Cp", graphiques.figureRisqueCp),
        ]
    if onglet == "sensibilite":
        return [("sensibilite", "Sensibilité", graphiques.figureSensibilite)]
    voulues = [
        ("comparaison", "Comparaison des méthodes", graphiques.figureComparaison),
        ("pareto", "Pareto", graphiques.figurePareto),
    ]
    if bundle["res"]["thermique_actif"]:
        voulues.append(("thermique", "Effet thermique", graphiques.figureEffetThermique))
    if bundle["jeuT"] is not None:
        voulues.append(("temperature", "Jeu selon la température", graphiques.figureJeuTemperature))
    return voulues


@_traduireArithmetique
def figures(texte: str, onglet: str) -> str:
    """Figures d'un onglet (« statistiques », « graphiques » ou « sensibilite »), demandées à sa première ouverture.

    Entrée : texte, celui passé à calculer() (son résultat est repris sans refaire le calcul).
    Sortie JSON : {"figures": [{id, titre, legende, fig}]} ou {"erreur"}.
    """
    try:
        bundle = _bundle(texte)
        return json.dumps({"figures": [_figure(i, t, *f(bundle)) for i, t, f in _figuresOnglet(bundle, onglet)]}, allow_nan=False)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})


@_traduireArithmetique
def recentrer(texte: str, autre: str = "", correspondance: str = "[]") -> str:
    """Propositions de décalage du nominal pour centrer le jeu (JSON), quand le verdict n'est pas bon ou le Cpk sous la cible.

    Entrées : texte (problème de la cote condition affichée), autre (problème de la 2e condition, ou vide) et
    correspondance (pour chaque maillon du premier problème, son indice dans le second ou null).
    Sortie JSON : {"propositions": [...]} (liste vide si rien à proposer : une seule limite, jeu centré, verdict bon et
    Cpk à la cible) avec, pour chacune, indice, nom, cote, nouvelleCote (mm), delta (mm), texte (dit aussi l'effet sur la
    2e condition) et degrade (la 2e condition se dégrade) ; ou {"erreur"} si la saisie est invalide.
    """
    try:
        probleme = _nettoyer(json.loads(texte))
        suite = {"probleme": _nettoyer(json.loads(autre)), "correspondance": json.loads(correspondance)} if autre else None
        limites = probleme["condition"]
        if limites.get("jmin") is None or limites.get("jmax") is None:
            return json.dumps({"propositions": []})
        ap = apercuChaine(probleme)  # verdict bon et Cpk à la cible : rien à proposer, sans chercher de décalage
        if "erreur" not in ap and ap["verdicts"]["pireCas"]["ok"] and ap["verdicts"]["cpk"] >= CPK_CIBLE:
            return json.dumps({"propositions": []})
        r = recentrerJeu(probleme, autre=suite)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError, IndexError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})
    cles = ("indice", "nom", "cote", "nouvelleCote", "delta", "texte")
    return json.dumps(
        {"propositions": [{**{k: p[k] for k in cles}, "degrade": bool(p["autre"] and p["autre"]["degrade"])} for p in r["propositions"]]},
        allow_nan=False,
    )


# ---------- bibliothèque d'exemples ----------


def _g(v) -> str:
    """Valeur d'un tableau d'exemple : nombre à la française, vide pour une case absente."""
    return "" if v is None else (fr(v, "g") if isinstance(v, (int, float)) else str(v))


def cartes() -> str:
    """Une carte par exemple : présentation, cote condition, maillons et pire des cas (sans Monte-Carlo), en JSON."""
    sortie = []
    for e in listeExemples():
        probleme = chargerExemple(e["id"])
        ap = apercuChaine(probleme)
        lignes = lignesMaillons(probleme, ap)
        carte = {
            "id": e["id"], "titre": e["titre"], "description": e["description"], "source": e.get("source", ""),
            "methodologie": e.get("methodologie", []), "condition": texteCondition(probleme["condition"]),
            "maillons": _table(list(lignes[0]), [[_g(v) for v in ligne.values()] for ligne in lignes]),
            "erreur": ap.get("erreur"), "pireCas": None,
        }
        if "erreur" not in ap:
            p = ap["verdicts"]["pireCas"]
            carte["pireCas"] = {"mini": f"{fr(p['min'])} mm", "maxi": f"{fr(p['max'])} mm", "ok": p["ok"]}
        sortie.append(carte)
    return json.dumps(sortie, allow_nan=False)


def schemaExemple(identifiant: str) -> str:
    """Schéma d'un exemple (construit à la demande : une figure par carte alourdirait la page)."""
    fig, legende = figureSchema(chargerExemple(identifiant))
    return json.dumps({"fig": _figJson(fig), "legende": legende})


# ---------- tables ISO 286 ----------


def _ecarts(r: dict, titre: str) -> dict:
    """Écarts d'une désignation lue, en texte : ES/EI (alésage) ou es/ei (arbre), IT et zone de cote."""
    sup, inf = ("ES", "EI") if r["type"] == "alésage" else ("es", "ei")
    return {
        "titre": titre,
        "valeurs": [[f"{sup} (mm)", fr(r["es"], "g")], [f"{inf} (mm)", fr(r["ei"], "g")], ["IT (µm)", fr(r["IT"], "g")]],
        "legende": f"{r['designation']} ({r['type']}) : cote de {fr(r['cote'] + r['ei'], 'g')} à "
        f"{fr(r['cote'] + r['es'], 'g')} mm ; plage de la table : {r['plage']}.",
    }


def iso286Donnees() -> str:
    """Tables ISO 286 et listes de la calculatrice (valeurs de data/iso286.json, rien n'est recopié), en JSON."""
    t = chargerJson("iso286.json")
    plages = libellesPlages(t["bornes"])

    def tableau(colonnes: dict) -> dict:
        return {"plages": plages, "colonnes": colonnes}

    return json.dumps(
        {
            "cotesUsuelles": list(COTES_USUELLES),
            "borneMax": t["bornes"][-1],
            "lettresArbre": list(LETTRES_ARBRE),
            "lettresAlesage": list(LETTRES_ALESAGE),
            "qualites": [{"q": q, "texte": f"IT{q}" + (f" · {USAGE_QUALITE[q]}" if q in USAGE_QUALITE else "")} for q in QUALITES],
            "it": tableau({f"IT{q}": t["it"][str(q)] for q in QUALITES}),
            "arbre": tableau(t["arbre"]),
            "alesage": tableau(t["alesage"]),
            "delta": tableau({f"Δ qualité {q}": v for q, v in t["delta"].items()}),
            "source": t["Source"],
        }
    )


def iso286Lire(texte: str) -> str:
    """Lit une désignation (« 50 H7 ») : valeur ISO 286-1:2010 et, si elle diffère (js, JS), valeur arrondie de 1988 (JSON)."""
    try:
        exacte, arrondie = lireDesignation(texte, arrondiJs=False), lireDesignation(texte, arrondiJs=True)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    if (exacte["es"], exacte["ei"]) == (arrondie["es"], arrondie["ei"]):
        titre = f"{exacte['designation']} : valeur ISO 286-1:2010"
        return json.dumps({"avertissement": "", "valeurs": [_ecarts(exacte, titre)]})
    return json.dumps(
        {
            "avertissement": exacte["avertissement"],
            "valeurs": [
                _ecarts(exacte, "Valeur ISO 286-1:2010, ± IT/2 (utilisée par le calcul de la chaîne)"),
                _ecarts(arrondie, "Valeur arrondie, permise par l'édition de 1988"),
            ],
        }
    )


# ---------- désignations ISO 286 du tableau des maillons ----------

ALESAGES_COURANTS = ("H6", "H7", "H8", "H9", "H10", "H11", "H12", "G6", "G7", "F7", "F8", "E8", "E9", "D9", "D10", "C11",
                     "JS6", "JS7", "JS9", "K6", "K7", "M7", "N7", "P7", "R7", "S7")
ARBRES_COURANTS = ("h4", "h5", "h6", "h7", "h8", "h9", "h10", "h11", "h12", "g5", "g6", "f6", "f7", "e7", "e8", "e9", "d8", "d9",
                   "d10", "c11", "js5", "js6", "js7", "js9", "k5", "k6", "m5", "m6", "n5", "n6", "p5", "p6", "r6", "s6", "u6")


def isoListe(cote: float) -> str:
    """Désignations ISO 286 courantes avec leurs écarts à cette cote : liste déroulante du tableau (JSON [[désignation, texte], …])."""
    sortie = []
    for d in ALESAGES_COURANTS + ARBRES_COURANTS:
        try:
            r = lireDesignation(d, float(cote))
        except ErreurChaine:
            continue  # position ou qualité non définie à cette cote
        sup, inf = ("ES", "EI") if r["type"] == "alésage" else ("es", "ei")
        sortie.append([d, f"{r['type']} : {sup} {fr(r['es'], '+g')} / {inf} {fr(r['ei'], '+g')} mm"])
    return json.dumps(sortie)


def isoEcarts(designation: str, cote: float) -> str:
    """Écarts ES et EI (mm) d'une désignation pour la cote de la ligne (JSON, ou {"erreur"}) : remplit les cases ES et EI."""
    try:
        r = lireDesignation(designation, float(cote))
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    if not math.isclose(r["cote"], float(cote), abs_tol=1e-9):  # même contrôle que le solveur
        return json.dumps({"erreur": f"La désignation {designation!r} donne la cote {fr(r['cote'], 'g')} mm, différente de la cote saisie {fr(cote, 'g')} mm."})
    return json.dumps({"es": round(r["es"], 9), "ei": round(r["ei"], 9)})


def toleranceLire(texte: str, cote=None) -> str:
    """Analyse le champ « Tolérance » d'un maillon (JSON {genre, iso | es, ei}, ou {"erreur"}) : remplit ISO, ES et EI."""
    try:
        return json.dumps(lireTolerance(texte, None if cote in (None, "") else float(cote)))
    except (ErreurChaine, ValueError) as e:
        return json.dumps({"erreur": e.message if isinstance(e, ErreurChaine) else "La cote nominale n'est pas un nombre."})


# ---------- assistant d'ajustement ----------


def ajustementFonctions() -> str:
    """Fonctions d'ajustement proposées (JSON {code: libellé}) et cotes usuelles."""
    return json.dumps({"fonctions": ajust.fonctionsDisponibles(), "cotes": list(COTES_USUELLES), "borneMax": chargerJson("iso286.json")["bornes"][-1]})


def ajustement(cote: float, fonction: str, systeme: str, choix: str = "") -> str:
    """Ajustements candidats classés, et détail (écarts, jeux, schéma) de celui qui est choisi (le premier par défaut)."""
    try:
        candidats = ajust.choisirAjustement(float(cote), fonction, systeme)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    if not candidats:
        return json.dumps({"erreur": None, "candidats": None, "choisi": None})
    noms = [c["designation"] for c in candidats]
    c = candidats[noms.index(choix)] if choix in noms else candidats[0]
    trou, arbre = ajust.pieces(c["designation"], float(cote))
    fig, legende = figureZones(c["designation"], float(cote))
    pieces = []
    for piece, titre in ((trou, "Alésage"), (arbre, "Arbre")):
        sup, inf = ("ES", "EI") if piece["type"] == "alésage" else ("es", "ei")
        pieces.append([[f"{titre} {sup} (mm)", fr(piece["es"], "g")], [f"{titre} {inf} (mm)", fr(piece["ei"], "g")],
                       [f"{titre} IT (µm)", fr(piece["IT"], "g")]])
    return json.dumps(
        {
            "erreur": None,
            "noms": noms,
            "candidats": _table(
                ["Rang", "Ajustement", "Jeu mini (mm)", "Jeu maxi (mm)", "Nature", "IT alésage (µm)", "IT arbre (µm)", "Usage"],
                [[x["rang"], x["designation"], fr(x["jeuMini"], ".4f"), fr(x["jeuMaxi"], ".4f"), x["nature"],
                  fr(x["ITAlesage"], "g"), fr(x["ITArbre"], "g"), x["usage"]] for x in candidats],
            ),
            "choisi": {
                "designation": c["designation"], "pieces": pieces, "description": c["description"],
                "usage": f"Usage : {c['usage']} Risque : {c['risque']}", "avertissement": c["avertissement"],
                "jeux": [["Jeu mini", f"{fr(c['jeuMini'], '.4f')} mm"], ["Jeu maxi", f"{fr(c['jeuMaxi'], '.4f')} mm"]],
                "nature": f"Nature à cette cote : {c['nature']}.",
            },
            "fig": _figJson(fig),
            "legende": legende,
        },
        allow_nan=False,
    )


def maillonsAjustement(designation: str, cote: float, nomsPris: str = "[]", tref: float = 20.0) -> str:
    """Alésage (sens +) et arbre (sens −) d'un ajustement, prêts à ajouter à la chaîne de la page « Analyser » (JSON)."""
    try:
        return json.dumps({"maillons": ajust.maillonsAjustement(designation, float(cote), json.loads(nomsPris), float(tref))})
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})


# types proposés par « Ajouter un défaut géométrique » : (identifiant de core/geometrie, avec effet de levier ?, libellé)
# Le formulaire ne demande plus L ni d : chaque défaut est une ligne ± t/2 (IT = t), facteur 1, loi uniforme. L et d restent
# acceptés ici (anciens appels, tests) pour les types « avec levier ».
_DEFAUTS_GEO = {
    "rectitude": ("rectitude", False, "Rectitude"),
    "planeite": ("planeite", False, "Planéité"),
    "circularite": ("circularite", False, "Circularité"),
    "cylindricite": ("cylindricite", False, "Cylindricité"),
    "profil_ligne": ("profil_ligne", False, "Profil d'une ligne"),
    "profil_surface": ("profil_surface", False, "Profil d'une surface"),
    "parallelisme": ("parallelisme", True, "Parallélisme"),
    "perpendicularite": ("perpendicularite", True, "Perpendicularité"),
    "inclinaison": ("inclinaison", True, "Inclinaison"),
    "localisation": ("localisation", False, "Localisation"),
    "coaxialite": ("coaxialite", False, "Coaxialité"),
    "symetrie": ("symetrie", False, "Symétrie"),
    "battement_axial": ("battement", True, "Battement axial"),
    "battement_radial": ("battement", False, "Battement radial"),
}  # fmt: skip

# phrase d'aide par type, avec « quand ne pas l'ajouter » (même texte que js/defautgeo.js)
_AIDE_FORME = (
    "La surface réelle tient entre deux plans écartés de t. Le point de contact peut bouger de ± t/2 : on ajoute t à l'IT de "
    "la pièce au pire des cas. À ne pas ajouter si la cote porte Ⓔ."
)
_AIDE_RAYON = (
    "t est un écart de rayons. La surface bouge de ± t/2 sur le rayon. Chaîne écrite en diamètres : mettez facteur 2. "
    "À ne pas ajouter si le diamètre porte Ⓔ."
)
_AIDE_GEO = {
    "rectitude": _AIDE_FORME,
    "planeite": _AIDE_FORME,
    "circularite": _AIDE_RAYON,
    "cylindricite": _AIDE_RAYON,
    "profil_ligne": "Sans référence : forme, ± t/2. Avec référence : la cote est encadrée (sans ±), et cette ligne remplace son IT.",
    "profil_surface": "Sans référence : forme, ± t/2. Avec référence : la cote est encadrée (sans ±), et cette ligne remplace son IT.",
    "parallelisme": "Surface inclinée au plus de t sur la longueur de la face ; si le contact est hors de la face (bras, collerette), mettez 2d/L dans la colonne Facteur. À ne pas ajouter si la cote porte Ⓔ.",
    "perpendicularite": "Surface inclinée au plus de t sur la longueur de la face ; si le contact est hors de la face (bras, collerette), mettez 2d/L dans la colonne Facteur. À ne pas ajouter si la cote porte Ⓔ.",
    "inclinaison": "Surface inclinée au plus de t sur la longueur de la face ; si le contact est hors de la face (bras, collerette), mettez 2d/L dans la colonne Facteur. À ne pas ajouter si la cote porte Ⓔ.",
    "localisation": "Cote encadrée : pas d'IT, la zone la remplace (ne pas additionner).",
    "coaxialite": "Cote encadrée : pas d'IT, la zone la remplace. t est un écart de rayons : chaîne écrite en diamètres, mettez facteur 2.",
    "symetrie": "Cote encadrée : pas d'IT, la zone la remplace (ne pas additionner).",
    "battement_axial": "Contrôlé à chaque rayon de la face : ± t/2 sans levier.",
    "battement_radial": "t est un écart de rayons (excentration ± t/2). Chaîne écrite en diamètres : mettez facteur 2.",
}  # fmt: skip


def _nombreGeo(v, nom: str) -> float | None:
    """Nombre saisi (texte déjà lu par la page) ; vide : None ; autre texte ou non fini : ErreurChaine."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    return _nombreSaisi(v, nom)


def _itPieceGeo(v) -> float | None:
    """IT de la pièce (mm) pour la phrase : nombre ou texte « 0,1 » ; vide, illisible ou négatif : None (la somme est omise)."""
    try:
        x = float(str(v).strip().replace(",", ".")) if v is not None and str(v).strip() else None
    except ValueError:
        return None
    return x if x is not None and math.isfinite(x) and x > 0 else None


@_traduireArithmetique
def maillonGeometriqueTexte(type: str, tolerance, longueurRef="", levier="", sens: str = "+", loi: str = "uniforme", nomsPris: str = "[]", piece: str = "", itPiece: str = "") -> str:
    """Maillon d'un défaut géométrique (zone de largeur t : ± t/2, IT = t, facteur 1) prêt à ajouter à la chaîne (JSON).

    type : l'une des clés de _DEFAUTS_GEO (forme, orientation, position, battement). Le formulaire n'envoie plus L ni d et
    la loi reste « uniforme ». longueurRef (L) et levier (d, depuis le MILIEU de la surface), si donnés ensemble, ajoutent
    l'effet de levier 2·d/L pour parallélisme, perpendicularité, inclinaison et battement axial ; le cœur les refuse pour les
    autres types (sauf battement radial, qui les ignore). Sortie : {"maillon", "facteur", "phrase", "note", "aide"} ou
    {"erreur"}. Le maillon vient de core/geometrie.maillonGeometrique ; levier et longueurRef sont gardés avec lui.
    piece : nom de la pièce que le défaut accompagne ; le maillon se nomme alors « <pièce> : <défaut en minuscules> »
    (« Pièce A : parallélisme », rendu unique comme les autres noms), au lieu de « Parallélisme ∥ 0,05 ».
    itPiece : IT de la pièce en mm (texte ou nombre, facultatif) ; la phrase donne alors l'IT effectif = IT + t au pire des cas
    (sauf pour une position, dont la zone remplace l'IT de la cote encadrée).
    """
    try:
        if type not in _DEFAUTS_GEO:
            raise ErreurChaine(_SAISIE, "Type de défaut géométrique inconnu : choisissez dans la liste.")
        if sens not in ("+", "-"):
            raise ErreurChaine(_SAISIE, "Sens : « + » ou « − ».")
        if loi not in ("uniforme", "normale", "triangulaire"):
            raise ErreurChaine(_SAISIE, "Loi : uniforme, normale ou triangulaire.")
        identifiant, avecLevier, libelle = _DEFAUTS_GEO[type]
        t = _nombreGeo(tolerance, "Tolérance t (mm)")
        if t is None:
            raise ErreurChaine(_SAISIE, "Tolérance t (mm) : saisir un nombre.")
        L, d = _nombreGeo(longueurRef, "Longueur de référence L (mm)"), _nombreGeo(levier, "Levier d (mm)")
        if type == "battement_radial":
            L = d = None  # battement radial : excentration ± t/2, pas de bascule
        piece = str(piece or "").strip()
        nom = f"{piece} : {libelle.lower()}" if piece else f"{libelle} {geo.TYPES[identifiant][1]} {fr(t, '.4g')}"
        nom = ajust._nomLibre(nom, set(json.loads(nomsPris)))
        m = geo.maillonGeometrique(identifiant, t, sens, nom=nom, loi=loi, levier=d, longueurRef=L)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    facteur = m.get("facteur")
    mm = lambda v: fr(v, ".4g") + " mm"  # noqa: E731
    note = ""
    if facteur is None:
        phrase = f"{libelle} de {mm(t)} : le maillon vaut ± {mm(t / 2)} (IT = t), facteur 1, loi uniforme."
    else:  # le facteur est celui de core/geometrie (jamais sous 1) : rien n'est recalculé ici
        brut = 2 * d / L
        phrase = (
            f"{libelle} de {mm(t)}, L = {mm(L)}, d = {mm(d)} : 2·d/L = {fr(brut, '.4g')}, facteur retenu {fr(facteur, '.4g')}. "
            f"Le maillon vaut ± {mm(t * facteur / 2)} (± t/2 × facteur), soit une tolérance de {mm(t * facteur)} dans la chaîne."
        )
        if brut < 1:
            note = "Point sur la surface (d < L/2) : le facteur reste 1, car la zone ± t/2 couvre déjà la bascule et la forme."
    it = _itPieceGeo(itPiece)
    if geo.TYPES[identifiant][2] == "position":  # zone placée : elle remplace l'IT de la cote encadrée
        phrase += " La cote est encadrée : cette ligne remplace son IT, ne l'ajoutez pas."
    elif it is not None:
        deux = lambda v: fr(v, ".2f") if abs(v * 100 - round(v * 100)) < 1e-9 else fr(v, ".4g")  # noqa: E731
        phrase += f" IT de la pièce {deux(it)} + t {deux(t)} = IT effectif {deux(it + t)} mm au pire des cas ; en statistique √(σ² + t²/12)."
    else:
        phrase += " L'IT effectif est l'IT de la pièce + t au pire des cas ; en statistique √(σ² + t²/12)."
    return json.dumps({"maillon": m, "facteur": facteur if facteur is not None else 1.0, "phrase": phrase, "note": note, "aide": _AIDE_GEO[type]}, allow_nan=False)


# ---------- import de maillons (CSV) ----------

_FORMATS_TABLEUR = (".xlsx", ".xlsm", ".xls", ".ods")  # lus par le bureau ; la page n'a pas openpyxl au démarrage


def maillonsModeleCsv() -> str:
    """Modèle de fichier CSV à remplir (texte en UTF-8, point-virgule), pour « Importer un CSV »."""
    return import_maillons.MODELE_CSV.decode("utf-8-sig")


@_traduireArithmetique
def maillonsImporter(texte: str, nom: str = "", nomsPris: str = "[]") -> str:
    """Maillons lus dans un texte CSV (ou collé depuis un tableur), avec leur aperçu (JSON).

    Appuyée sur services/import_maillons.lireMaillons, sans openpyxl : un classeur (.xlsx…) est refusé avec le conseil de
    l'enregistrer en CSV. Sortie : {"maillons", "erreurs" (messages avec numéro de ligne ; non vide : rien ne s'ajoute),
    "apercu" (tableau), "colonnes"} ou {"erreur"}. Les noms déjà pris (nomsPris) sont numérotés.
    """
    refus = (
        "Ce format de classeur n'est pas lu sur le site. Dans Excel : Fichier, Enregistrer sous, "
        "« CSV (séparateur : point-virgule) », puis choisissez ce fichier CSV. (L'application de bureau lit aussi les .xlsx.)"
    )
    if str(nom).lower().endswith(_FORMATS_TABLEUR) or str(texte)[:2] == "PK":
        return json.dumps({"erreur": refus})
    try:
        r = import_maillons.lireMaillons(str(texte))
        pris = set(json.loads(nomsPris))
        for m in r["maillons"]:
            m["nom"] = ajust._nomLibre(m["nom"], pris)
            pris.add(m["nom"])
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError) as e:
        return json.dumps({"erreur": _messageSaisie(e, "Import impossible")})

    def tolerance(m):
        if m.get("iso"):
            return m["iso"]
        return "—" if m.get("es") is None or m.get("ei") is None else f"{fr(m['es'], '+.4g')} / {fr(m['ei'], '+.4g')}"

    apercu = _table(
        ["Nom", "Sens", "Cote (mm)", "Tolérance", "Loi"],
        [[m["nom"], "−" if m["sens"] == "-" else "+", "—" if m["cote"] is None else fr(m["cote"], ".6g"), tolerance(m), m["loi"]] for m in r["maillons"]],
    )
    return json.dumps({"maillons": r["maillons"], "erreurs": r["erreurs"], "apercu": apercu, "colonnes": r["colonnes"]}, allow_nan=False)


# ---------- arbre / alésage ----------

_SAISIE = "Chaine:Pont:saisie"
# nature d'un ajustement (core/ajustement.py) → couleur du message et phrase
NATURES = {
    "avec jeu": ("succes", "Ajustement avec jeu : l'arbre ne serre jamais dans l'alésage."),
    "incertain": ("avertissement", "Ajustement incertain : jeu ou serrage selon les pièces."),
    "serré": ("info", "Ajustement serré : serrage garanti, quelles que soient les pièces."),
}


def _nombreSaisi(v, nom: str) -> float:
    """Nombre saisi dans la page (la page envoie le texte tel quel s'il n'est pas un nombre), sinon ErreurChaine."""
    if isinstance(v, (int, float)) and math.isfinite(v):
        return float(v)
    raise ErreurChaine(_SAISIE, f"{nom} : saisir un nombre.")


def _positifSaisi(v, nom: str) -> float:
    """Nombre saisi strictement positif, sinon ErreurChaine."""
    x = _nombreSaisi(v, nom)
    if x <= 0:
        raise ErreurChaine(_SAISIE, f"{nom} : saisir une valeur strictement positive.")
    return x


def _mm(v: float) -> str:
    """Longueur en mm à 4 décimales, 5 pour les demi-microns et les moyennes qui en ont besoin."""
    return fr(v, ".5f" if abs(v * 1e4 - round(v * 1e4)) > 1e-6 else ".4f")


def _jeu(nom: str, serrage: str, j: float) -> dict:
    """Un jeu en mm et en µm ; négatif : le serrage est nommé (« serrage maxi » pour le jeu mini, et inversement)."""
    um = round(j * 1000, 6)
    if um > 0:
        detail = f"jeu de {fr(um, '.10g')} µm"
    elif um < 0:
        detail = f"{serrage} de {fr(-um, '.10g')} µm"
    else:
        detail = "0 µm : ni jeu ni serrage"
    return {"nom": nom, "valeur": f"{_mm(j)} mm", "detail": detail, "serrage": um < 0}


def ajustementsCourants() -> str:
    """Raccourcis de la page « Arbre / alésage » : les ajustements recommandés en alésage normal (JSON [[désignation, famille], …])."""
    return json.dumps([[a["alesageNormal"], a["famille"]] for a in chargerJson("ajustements.json")["ajustements"]])


@_traduireArithmetique
def arbreAlesage(cote, designation: str) -> str:
    """Un ajustement « H7/g6 » à un diamètre : nature, jeux, diamètres limites, écarts, IT et schéma des zones (JSON)."""
    try:
        d = ajust.detailAjustement(designation, _nombreSaisi(cote, "Diamètre nominal (mm)"))
        fig, legende = figureZones(designation, d["cote"])
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    alesage, arbre = d["alesage"], d["arbre"]
    cotes = f"{fr(d['cote'], '.10g')} mm"
    niveau, nature = NATURES[d["nature"]]
    if d["nature"] == "avec jeu" and d["jeuMini"] == 0:
        nature = "Ajustement avec jeu : jamais de serrage, mais le jeu peut être nul."
    # titre sur deux lignes sur un écran étroit (App.tracer coupe sur « | ») ; repère de la cote nominale entre les deux zones
    fig.update_layout(title_text=f"Zones de tolérance | {designation} à {cotes}")
    fig.update_annotations(text="cote<br>nominale", x=0.5, xanchor="center", align="center")
    trou, tige = designation.split("/")
    lignes = [
        ["Écart supérieur ES / es (mm)", fr(alesage["es"], "+g"), fr(arbre["es"], "+g")],
        ["Écart inférieur EI / ei (mm)", fr(alesage["ei"], "+g"), fr(arbre["ei"], "+g")],
        ["IT (µm)", fr(alesage["IT"], "g"), fr(arbre["IT"], "g")],
        ["Diamètre maxi (mm)", _mm(d["Dmaxi"]), _mm(d["dmaxi"])],
        ["Diamètre mini (mm)", _mm(d["Dmini"]), _mm(d["dmini"])],
    ]
    return json.dumps(
        {
            "erreur": None,
            "designation": designation,
            "cote": d["cote"],
            "titre": f"{designation} à {cotes}",
            "nature": {"niveau": niveau, "texte": nature},
            "jeux": [
                _jeu("Jeu mini", "serrage maxi", d["jeuMini"]),
                _jeu("Jeu maxi", "serrage mini", d["jeuMaxi"]),
                _jeu("Jeu moyen", "serrage moyen", d["jeuMoyen"]),
            ],
            "ecarts": _table(["Grandeur", f"Alésage {trou}", f"Arbre {tige}"], lignes),
            "avertissement": d["avertissement"],
            "fig": _figJson(fig),
            "legende": legende,
        },
        allow_nan=False,
    )


# ---------- rotulage et angles ----------


def _lignesAngle(angles: list[dict]) -> list[list[str]]:
    """Un même angle par colonne (dicts de convertirAngle), écrit dans chaque unité, une par ligne."""

    def ecrire(x: float) -> str:  # 4 chiffres ; à partir de 10 000 (secondes), l'entier plutôt qu'une puissance de dix
        return fr(x, ".0f" if abs(x) >= 1e4 else ".4g")

    return [
        ["Degrés décimaux (°)", *(ecrire(a["deg"]) for a in angles)],
        ["Minutes d'angle (′)", *(ecrire(a["arcmin"]) for a in angles)],
        ["Secondes d'angle (″)", *(ecrire(a["deg"] * 3600) for a in angles)],
        ["Radians (rad)", *(ecrire(a["rad"]) for a in angles)],
        ["Milliradians (mrad)", *(ecrire(a["mrad"]) for a in angles)],
        ["Degrés, minutes, secondes", *(a["texteDMS"] for a in angles)],
    ]


def _ecartMm(v: float) -> tuple[str, str]:
    """Écart en mm avec son signe : (texte affiché « +0,025 » ou « −0,009 », texte copié « +0,025 » ou « -0,009 »)."""
    t = fr(abs(v), ".6g")
    signe = "" if abs(v) < 1e-12 else "+" if v > 0 else "−"
    return signe + t, signe.replace("−", "-") + t


def _ecartsPiece(piece: dict, nomEs: str, nomEi: str, cote: float) -> dict:
    """Écarts d'une pièce (alésage : ES, EI ; arbre : es, ei) en mm, déjà calculés par iso286 : valeurs affichées et copiées."""
    (es, esCopie), (ei, eiCopie) = _ecartMm(piece["es"]), _ecartMm(piece["ei"])
    return {
        "es": {"nom": nomEs, "texte": es, "copie": esCopie},
        "ei": {"nom": nomEi, "texte": ei, "copie": eiCopie},
        "diametre": f"à Ø {fr(cote, '.10g')} mm",
    }


def _ajustementCorrige(designation: str, cote: float) -> tuple[str, str]:
    """Désignation « H7/g6 » corrigée si une pièce n'existe pas (j16 → j8) : (désignation à calculer, message ou « »).

    La valeur valide la plus proche vient de iso286.plusProche. Une désignation illisible ou une cote hors tables n'est
    pas corrigée : l'erreur d'origine est relevée par le calcul qui suit.
    """
    pieces = designation.split("/")
    if len(pieces) != 2:
        return designation, ""
    sortie, messages = [], []
    for texte in pieces:
        try:
            lireDesignation(texte, cote)
            sortie.append(texte)
            continue
        except ErreurChaine as e:
            m = re.fullmatch(r"([A-Za-z]{1,2})(\d{1,2})", texte.strip())
            proche = plusProche(m.group(1), int(m.group(2)), cote) if m else None
            if not proche:
                return designation, ""
            sortie.append(f"{proche[0]}{proche[1]}")
            messages.append(f"{e.message} Remplacé par {proche[0]}{proche[1]}.")
    return "/".join(sortie), " ".join(messages)


@_traduireArithmetique
def rotulageLiaison(texte: str) -> str:
    """Rotulage aux jeux mini et maxi d'une liaison arbre / alésage, avec schéma et liaison équivalente (JSON).

    Entrée JSON : mode (« iso » : designation « H7/g6 » ; « main » : jeuMini et jeuMaxi en mm), diametre, longueur (mm),
    dessin (« mini » ou « maxi » : le jeu du schéma). Sortie : {"erreur": message} ou les textes, tableaux et la figure.
    """
    s = json.loads(texte)
    try:
        diametre = _positifSaisi(s.get("diametre"), "Diamètre D (mm)")
        longueur = _positifSaisi(s.get("longueur"), "Longueur L (mm)")
        correction = ""
        if s.get("mode") == "iso":
            s["designation"], correction = _ajustementCorrige(s["designation"], diametre)
            r = rot.rotulageAjustement(s["designation"], diametre, longueur)
            jeu = f"{s['designation']} à {fr(diametre, '.10g')} mm ({r['nature']}) : jeu de {_mm(r['jeuMini'])} à {_mm(r['jeuMaxi'])} mm."
        else:
            r = rot.rotulageJeux(
                _nombreSaisi(s.get("jeuMini"), "Jeu mini (mm)"), _nombreSaisi(s.get("jeuMaxi"), "Jeu maxi (mm)"), longueur, diametre
            )
            jeu = f"Jeu saisi : de {_mm(r['mini']['jeu'])} à {_mm(r['maxi']['jeu'])} mm."
        cote = "mini" if s.get("dessin") == "mini" else "maxi"
        fig, legende = figureRotulage(r[cote]["jeu"], longueur, diametre, f"jeu {cote}", r["maxi"]["jeu"])
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    # les valeurs que la figure écrit au-dessus du dessin sont déjà dans la page : retirées, elles ne peuvent pas chevaucher
    # le titre quand l'écran est bas ou étroit (le message « pas de rotulage », centré, reste)
    fig.layout.annotations = [a for a in fig.layout.annotations if not (a.yref == "paper" and a.yanchor == "bottom")]
    if fig.data:
        fig.update_layout(title_text=f"Rotulage au jeu {cote}", height=450, margin={"t": 50, "b": 150})
    deux = (r["mini"], r["maxi"])
    entetes = ["Au jeu mini", "Au jeu maxi"]
    jeux = [["Jeu J (mm)", *(_mm(x["jeu"]) + ("" if x["rotulage"] else " (serrage)" if x["jeu"] < 0 else " (nul)") for x in deux)]]

    def exact(x: dict, cle: str) -> str:
        return "arbre non arrêté" if x[cle] is None else fr(1000 * x[cle], ".6g")

    def minutes(x: float) -> str:
        return f"{fr(60 * math.degrees(x), '.4g')}′"

    def survol(valeurs: list, signe: str = "±") -> list[str]:  # une bulle par colonne : mini puis maxi
        return ["" if v is None else f"Soit {signe}{minutes(v)} (minutes d'angle)" for v in valeurs]

    critere = r["critere"]
    return json.dumps(
        {
            "erreur": None,
            "correction": correction,
            "choix": None if s.get("mode") != "iso" else [[p["lettre"], p["qualite"]] for p in (r["alesage"], r["arbre"])],
            "ecarts": None if s.get("mode") != "iso" else [_ecartsPiece(r["alesage"], "ES", "EI", r["cote"]), _ecartsPiece(r["arbre"], "es", "ei", r["cote"])],
            "message": r["message"],
            "survol": {
                "message": f"En minutes d'angle : ±{minutes(r['mini']['angle'])} au jeu mini, "
                f"±{minutes(r['maxi']['angle'])} au jeu maxi (1′ = 1/60 de degré).",
                "angles": survol([x["angle"] for x in deux]),
                "debattement": survol([x["debattement"] for x in deux], ""),
                "exacts": [survol([x[cle] for x in deux]) for cle in ("angle", "angleExact", "angleExactArbreCourt")],
            },
            "jeu": jeu,
            "avertissement": r.get("avertissement", ""),
            "angles": _table(["Angle depuis l'axe (±θ)", *entetes], jeux + _lignesAngle([x["unites"] for x in deux])),
            "debattement": _table(
                ["Débattement total (2θ)", *entetes], _lignesAngle([rot.convertirAngle(x["debattement"], "rad") for x in deux])
            ),
            "exacts": _table(
                ["Valeur de ±θ (mrad)", *entetes],
                [
                    ["Retenue : θ = J / L", *(fr(1000 * x["angle"], ".6g") for x in deux)],
                    ["Exacte, alésage de longueur L", *(exact(x, "angleExact") for x in deux)],
                    ["Exacte, arbre de longueur L", *(exact(x, "angleExactArbreCourt") for x in deux)],
                ],
            ),
            "critere": {
                "valeurs": [["Rapport L/D", fr(critere["rapport"], ".4g")], ["Liaison équivalente", critere["liaison"]]],
                "explication": critere["explication"],
                "tranche": critere["type"] != "intermediaire",
                "source": f"Source du critère : {critere['source']}.",
            },
            "fig": _figJson(fig),
            "legende": legende,
        },
        allow_nan=False,
    )


def _champAngle(x: float) -> str:
    """Valeur remise dans un champ du convertisseur : 10 chiffres, virgule, jamais de puissance de dix (resaisissable)."""
    if abs(x) < 1e-12:
        return "0"
    t = format(x, ".10g")
    if "e" in t:
        t = format(x, f".{max(0, 9 - math.floor(math.log10(abs(x))))}f")
        if "." in t:
            t = t.rstrip("0").rstrip(".")
    return t.replace(".", ",")


@_traduireArithmetique
def convertisseurAngle(unite: str, valeurs: str) -> str:
    """Un angle saisi dans une unité (« deg », « arcmin », « arcsec », « rad », « mrad », « dms ») rendu dans les autres.

    Entrées : unite, valeurs (JSON : un nombre, ou pour « dms » la liste degrés, minutes, secondes ; "" : zéro).
    Sortie (JSON) : {"erreur"} ou deg, arcmin, arcsec, rad, mrad, d, m, s (textes prêts pour les champs), texte (résumé)
    et table (une ligne par unité).
    """
    v = json.loads(valeurs)
    noms = ("Degrés", "Minutes", "Secondes")
    try:
        if unite == "dms":
            v = [_nombreSaisi(0 if x == "" else x, n) for x, n in zip(v, noms)]
        else:
            v = _nombreSaisi(v, "Angle")
        if any(abs(x) > 1e12 for x in (v if isinstance(v, list) else [v])):
            raise ErreurChaine(_SAISIE, "Angle trop grand : vérifiez la saisie.")
        # secondes d'angle seules : la forme degrés-minutes-secondes avec zéro degré et zéro minute
        a = rot.convertirAngle((0, 0, v), "dms") if unite == "arcsec" else rot.convertirAngle(v, unite)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    dms = a["dms"]
    parts = [dms["degres"], dms["minutes"], dms["secondes"]]
    textes = [_champAngle(x) for x in parts]
    if dms["negatif"]:  # le signe se met sur la première valeur non nulle (-0° 30′ s'écrit 0, -30, 0)
        i = next(i for i, x in enumerate(parts) if x)
        textes[i] = "-" + textes[i]
    deg, arcmin, rad, mrad = (_champAngle(a[k]) for k in ("deg", "arcmin", "rad", "mrad"))
    arcsec = _champAngle(a["deg"] * 3600)
    lignes = [
        ["Degrés décimaux (°)", deg], ["Minutes d'angle (′)", arcmin], ["Secondes d'angle (″)", arcsec],
        ["Radians (rad)", rad], ["Milliradians (mrad)", mrad], ["Degrés, minutes, secondes", a["texteDMS"]],
    ]  # fmt: skip
    return json.dumps(
        {
            "erreur": None, "deg": deg, "arcmin": arcmin, "arcsec": arcsec, "rad": rad, "mrad": mrad,
            "d": textes[0], "m": textes[1], "s": textes[2], "table": _table(["Unité", "Valeur"], lignes),
            "texte": f"{deg}° = {a['texteDMS']} = {arcmin}′ = {arcsec}″ = {rad} rad = {mrad} mrad",
        }
    )  # fmt: skip


# ---------- filetage ----------


def filetageDonnees() -> str:
    """Listes de la page « Filetage » : standards, diamètres, pas et classes (core/filetage.py), en JSON."""
    liste = []
    for s in filet.standards():
        code = s["code"]
        diametres = [
            {
                "valeur": str(d),
                "texte": f"G {d}" if code == "G" else f"M{fr(d, 'g')}",
                "pas": [[str(p), fr(p, "g")] for p in filet.pasDisponibles(code, d)],
            }
            for d in filet.diametres(code)
        ]
        liste.append({**s, "diametres": diametres, "classes": {e: filet.classes(code, e) for e in filet.ELEMENTS}})
    return json.dumps({"standards": liste, "defauts": {"M": "10", "MF": "10", "G": "1/2"}})  # diamètre proposé à l'ouverture


@_traduireArithmetique
def filetageCalculer(standard: str, diametre: str, pas: str, element: str, classe: str = "") -> str:
    """Un filetage, côté écrou ou vis : repères, tableau des diamètres, profil, perçage et remarques (JSON ou {"erreur"}).

    Entrées : valeurs des listes de filetageDonnees (classe : "" pour l'écrou G, qui n'en a pas).
    """
    try:
        r = filet.calculFiletage(standard, diametre, pas, element, classe or None)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    ecrou = r["element"] == "ecrou"
    percage = fr(r["percage"], "g")  # « — » s'il n'y en a pas
    reperes = [["Désignation", r["designation"]], ["Pas", f"{fr(r['pas'], 'g')} mm"]]
    if r["filetsParPouce"]:
        reperes.append(["Filets par pouce", fr(r["filetsParPouce"], "g")])
    if ecrou:
        reperes.append(["Perçage avant taraudage", percage if r["percage"] is None else f"{percage} mm"])
    diametres = [
        [nom, fr(r["base"][cle], ".3f"), fr(r[cle]["min"], ".3f"), fr(r[cle]["max"], ".3f")]
        for nom, cle in (("Ø extérieur", "exterieur"), ("Ø sur flancs", "flancs"), ("Ø intérieur", "interieur"))
    ]
    profil = [
        ["Profondeur du filet (mm)", fr(r["profondeurFilet"], ".3f")],
        ["Rayon à fond de filet (mm)", fr(r["rayonFond"], ".3f")],
    ]
    if r["rayonFondMin"] is not None:
        profil.append(["Rayon minimal à fond de filet (mm)", fr(r["rayonFondMin"], ".3f")])
    profil += [
        ["Angle d'hélice (°)", fr(r["angleHelice"], ".3f")],
        ["Perçage avant taraudage (mm)", percage if ecrou else "sans objet (vis)"],
    ]
    absent = any("—" in ligne for ligne in diametres + profil)
    # dessin à l'échelle : trou de perçage de l'écrou, ou fond de filet de la vis (None : valeur absente, non dessinée)
    interieur = r["percage"] if ecrou else r["base"]["interieur"]
    nomInterieur = "Ø perçage" if ecrou else "Ø fond de filet"
    dessin = {
        "designation": r["designation"], "ecrou": ecrou, "diametre": r["diametre"], "interieur": interieur,
        "textes": [
            f"Ø nominal {fr(r['diametre'], 'g')} mm",
            f"{nomInterieur} : non disponible" if interieur is None else f"{nomInterieur} {fr(interieur, 'g')} mm",
            f"Pas {fr(r['pas'], 'g')} mm",
        ],
    }  # fmt: skip
    return json.dumps(
        {
            "erreur": None,
            "titre": f"{r['designation']} : {'écrou (taraudage)' if ecrou else 'vis'}",
            "reperes": reperes,
            "diametres": _table(["Diamètre", "Nominal (mm)", "Min (mm)", "Max (mm)"], diametres),
            "profil": _table(["Grandeur", "Valeur"], profil),
            "absence": "« — » : valeur non normalisée, ou non recoupée sur deux sources concordantes ; elle n'est pas "
            "extrapolée. Les remarques précisent le cas." if absent else "",
            "remarques": r["remarques"],
            "dessin": dessin,
        },
        allow_nan=False,
    )


# ---------- tolérances générales ISO 2768 ----------

# caractéristique de la calculette → (libellé, libellé de la dimension, valeur proposée, titre du tableau)
_GENERALES = {
    "lineaires": ("Dimension linéaire", "Cote nominale (mm)", "50", "Dimensions linéaires : écart ± (mm)"),
    "aretes_abattues": ("Arête abattue (rayon, chanfrein)", "Rayon ou chanfrein (mm)", "2", "Arêtes abattues : écart ± (mm)"),
    "angles": ("Dimension angulaire", "Plus court côté de l'angle (mm)", "50", "Dimensions angulaires : écart ±"),
    "rectitude_planeite": ("Rectitude ou planéité", "Longueur concernée (mm)", "100", "Rectitude et planéité : t (mm)"),
    "perpendicularite": ("Perpendicularité", "Plus court côté de l'angle droit (mm)", "100", "Perpendicularité : t (mm)"),
    "symetrie": ("Symétrie", "Longueur du plus long élément (mm)", "100", "Symétrie : t (mm)"),
    "battement_circulaire": ("Battement circulaire", "", "", "Battement circulaire : t (mm)"),
}


def _references() -> dict:
    return chargerJson("references_tolerances.json")


def _tableGenerale(nature: str) -> dict:
    """Table d'une caractéristique ISO 2768 : inferieure, bornes, ecarts (par classe) et choix_plage s'il y en a un."""
    t = _references()["generales"]
    if nature == "lineaires":  # jusqu'à 1000 mm : iso2768.json, au-delà : le complément des références
        base, suite = chargerJson("iso2768.json"), t["lineaires_complement"]
        return {
            "inferieure": base["inferieure"],
            "bornes": base["bornes"] + suite["bornes"],
            "ecarts": {c: base["ecarts"][c] + suite["ecarts"][c] for c in base["ecarts"]},
        }
    return t[nature] if nature in t else t["geometriques_2768_2"][nature]


def _plages(inferieure: float, bornes: list) -> list[str]:
    """Libellés des plages d'une table (borne haute incluse ; None : sans limite haute)."""
    sortie = []
    for bas, haut in zip([inferieure, *bornes[:-1]], bornes):
        if haut is None:
            sortie.append(f"plus de {fr(bas, 'g')}")
        elif sortie:
            sortie.append(f"plus de {fr(bas, 'g')} à {fr(haut, 'g')}")
        else:
            sortie.append(f"{fr(bas, 'g')} à {fr(haut, 'g')}" if bas else f"jusqu'à {fr(haut, 'g')}")
    return sortie


def _ecartGeneral(nature: str, v: float | None) -> str:
    """Valeur d'une table ISO 2768, écrite comme sur un plan (angles : minutes d'angle → degrés et minutes)."""
    if v is None:
        return "—"
    if nature == "angles":
        degres, minutes = divmod(int(v), 60)
        return "± " + " ".join(([f"{degres}°"] if degres else []) + ([f"{minutes}′"] if minutes else []))
    return f"± {fr(v, 'g')}" if nature in ("lineaires", "aretes_abattues") else fr(v, "g")


def generalesDonnees() -> str:
    """Page « Générales » : avertissement d'édition, listes de la calculette, tableaux, règles et statut des normes (JSON)."""
    t = _references()["generales"]
    geo = t["geometriques_2768_2"]
    noms = chargerJson("iso2768.json")["classes"]
    natures, tableaux = [], []
    for ident, (nom, libelle, defaut, titre) in _GENERALES.items():
        table = _tableGenerale(ident)
        if ident == "battement_circulaire":
            classes = list(table["valeurs"])
            aide = table["choix_plage"]
            corps = _table(["Classe", "t (mm)"], [[c, _ecartGeneral(ident, v)] for c, v in table["valeurs"].items()])
        else:
            classes = list(table["ecarts"])
            plages = _plages(table["inferieure"], table["bornes"])
            aide = table.get("choix_plage") or f"Cote nominale de {fr(table['inferieure'], 'g')} à {fr(table['bornes'][-1], 'g')} mm."
            entetes = ["Plage (mm)", *(f"{c} ({noms[c]})" if c in noms else c for c in classes)]
            corps = _table(entetes, [[p, *(_ecartGeneral(ident, table["ecarts"][c][i]) for c in classes)] for i, p in enumerate(plages)])
        natures.append(
            {
                "id": ident, "nom": nom, "libelle": libelle, "defaut": defaut, "aide": aide,
                "classes": [[c, f"{c} ({noms[c]})" if c in noms else c] for c in classes],
                "classeDefaut": "m" if "m" in classes else "K",
            }
        )  # fmt: skip
        vide = any("—" in ligne for ligne in corps["lignes"])
        legende = f"{aide} « — » : pas de valeur pour cette classe dans cette plage." if vide else aide
        tableaux.append({"titre": titre, "legende": legende, "table": corps})
    statut = {x["norme"]: x for x in t["statut"]}
    partie1, partie2 = statut["ISO 2768-1:1989"]["remplacee_par"], statut["ISO 2768-2:1989"]["remplacee_par"]
    caracteristiques = {s["id"]: s["nom"] for s in _references()["geometriques"]["symboles"]}
    return json.dumps(
        {
            "titre": t["titre"],
            "avertissement": f"{t['avertissement']} Pour la partie 1, la fiche ISO annonce {partie1} en remplacement "
            f": {statut[partie1]['etat']}. Pour la partie 2, c'est l'{partie2} qui est citée.",
            "designation": t["designation"],
            "classesGeometriques": geo["classes"],
            "natures": natures,
            "tableaux": tableaux,
            "regles": _table(
                ["Caractéristique", "Règle (édition 1989)"],
                [[caracteristiques[r["caracteristique"]], r["regle"]] for r in geo["regles"]],
            ),
            "statut": _table(
                ["Norme", "Objet", "État", "Remplacée par"],
                [[x["norme"], x["objet"], x["etat"], x["remplacee_par"] or "—"] for x in t["statut"]],
            ),
            "changements": t["changements_2026"],
        }
    )


@_traduireArithmetique
def generalesCalculer(nature: str, classe: str, dimension) -> str:
    """Tolérance générale ISO 2768 d'une caractéristique pour une classe et une dimension (JSON ou {"erreur"})."""
    try:
        if nature not in _GENERALES:
            raise ErreurChaine(_SAISIE, f"Caractéristique ISO 2768 inconnue : {nature!r}.")
        table = _tableGenerale(nature)
        valeurs = table["valeurs"] if nature == "battement_circulaire" else table["ecarts"]
        if classe not in valeurs:
            raise ErreurChaine(_SAISIE, f"Classe {classe!r} inconnue (attendu : {', '.join(valeurs)}).")
        if nature == "battement_circulaire":
            v = valeurs[classe]
            return json.dumps({"erreur": None, "valeurs": [["Largeur de zone t", f"{_ecartGeneral(nature, v)} mm"], ["Dimension", "toutes"]]})
        libelle = _GENERALES[nature][1]
        x = _nombreSaisi(dimension, libelle)
        bas, bornes = table["inferieure"], table["bornes"]
        if x <= 0 or x < bas or (bornes[-1] is not None and x > bornes[-1]):
            domaine = f"de {fr(bas, 'g')} à {fr(bornes[-1], 'g')} mm" if bornes[-1] is not None else (
                f"à partir de {fr(bas, 'g')} mm" if bas else "pour une longueur positive")
            raise ErreurChaine(_SAISIE, f"{libelle} : la table est définie {domaine}. Hors de ce domaine, indiquez la tolérance sur le plan.")
        i = next(k for k, b in enumerate(bornes) if b is None or x <= b)
        plage = f"{_plages(bas, bornes)[i]} mm"
        if nature == "lineaires" and x <= chargerJson("iso2768.json")["bornes"][-1]:
            v = tolGenerale(x, classe)  # même valeur et mêmes refus que le calcul de la chaîne
        else:
            v = valeurs[classe][i]
        if v is None:
            raise ErreurChaine(_SAISIE, f"La classe {classe} n'a pas de valeur pour la plage « {plage} ».")
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    ecrit = _ecartGeneral(nature, v)
    if nature == "angles":
        lignes = [["Écart", ecrit]]
    elif nature in ("lineaires", "aretes_abattues"):
        mini, maxi = (fr(round(c, 6), ".10g") for c in (x - v, x + v))
        lignes = [["Écart", f"{ecrit} mm"], ["Cote admise", f"{mini} à {maxi} mm"]]
    else:
        lignes = [["Largeur de zone t", f"{ecrit} mm"]]
    return json.dumps({"erreur": None, "valeurs": [*lignes, ["Plage de la table", plage]]})


# ---------- tolérances géométriques et rugosité ----------


def geometriquesDonnees() -> str:
    """Page « Géométriques » : symboles ISO 1101 rangés par famille, chacun avec son exemple de cours s'il y en a un, puis
    symboles complémentaires (JSON)."""
    g = _references()["geometriques"]
    cours = chargerJson("exemples_geometriques.json")
    exemples = {e["id"]: e for e in cours["exemples"]}
    noms = {f["id"]: f["nom"].lower() for f in g["familles"]}
    references = {"oui": "Référence nécessaire", "non": "Sans référence", "selon le cas": "Référence selon le cas"}
    familles = [
        {
            **f,
            "symboles": [
                {**s, "referenceTexte": references[s["reference"]], "aussi": ", ".join(noms[a] for a in s.get("autres_familles", [])),
                 "cours": exemples.get(s["id"])}
                for s in g["symboles"]
                if s["famille"] == f["id"]
            ],
        }
        for f in g["familles"]
    ]
    return json.dumps(
        {
            "norme": g["norme"], "cadre": g["cadre"], "affichage": g["note_affichage"], "familles": familles,
            "modificateurs": g["modificateurs"], "demarche": cours["demarche"],
        }
    )  # fmt: skip


def rugositeDonnees() -> str:
    """Page « Rugosité » : paramètres, série de Ra, classes N, usages, procédés et normes (JSON)."""
    r = _references()["rugosite"]

    def g(v: float) -> str:
        return fr(v, "g")

    procedes = [
        [p["nom"], p["famille"].capitalize(), g(p["ra_min"]), g(p["ra_max"]), "faible" if p.get("faible") else "indicative"]
        for p in r["procedes"]
    ]
    return json.dumps(
        {
            "parametres": r["parametres"],
            "serie": [{"texte": g(v), "courant": v in r["ra_courants"]} for v in r["ra_serie_preferee"]],
            "serieNote": r["ra_serie_note"],
            "classes": _table(
                ["Classe", "Ra (µm)", "Rz indicatif (µm)"],
                [[c["classe"], g(c["ra"]), " à ".join(g(v) for v in c["rz_indicatif"])] for c in r["classes"]],
            ),
            "classesNote": r["classes_note"],
            "correspondance": r["correspondance_ra_rz"]["avertissement"],
            "usages": _table(["Ra (µm)", "Usage courant"], [[g(u["ra"]), u["usage"]] for u in r["usages"]]),
            "procedesNote": r["procedes_note"],
            "procedes": _table(
                ["Procédé", "Famille", "Ra mini (µm)", "Ra maxi (µm)", "Fiabilité"],
                procedes,
                ["avertissement" if ligne[-1] == "faible" else "info" for ligne in procedes],
            ),
            "normes": _table(
                ["Norme", "Objet", "État", "Remplacée par"],
                [[n["norme"], n["objet"], n["etat"], n["remplacee_par"] or "—"] for n in r["normes"]],
            ),
            "notes": [n["texte"] for n in r["notes_normes"]],
        }
    )


# ---------- sources (bibliographie) ----------

_COURS = "Un cours de théorie des mécanismes"


def _appuis() -> dict[str, list[str]]:
    """Pour chaque source de references_tolerances.json : les parties qui la citent (identifiant → libellés)."""
    t = _references()
    sortie: dict[str, dict[str, None]] = {}  # dict : sans doublon, dans l'ordre

    def noter(identifiants, quoi: str):
        for i in identifiants:
            sortie.setdefault(i, {})[quoi] = None

    gen, geo, rug = t["generales"], t["geometriques"], t["rugosite"]
    noms = {s["id"]: s["nom"].lower() for s in geo["symboles"]}
    for x in gen["statut"]:
        noter(x["sources"], f"statut de l'{x['norme']}")
    noter(gen["changements_2026"]["sources"], "changements annoncés pour 2026")
    noter(gen["lineaires_complement"]["sources"], "dimensions linéaires au-delà de 1000 mm")
    noter(gen["aretes_abattues"]["sources"], "arêtes abattues")
    noter(gen["angles"]["sources"], "dimensions angulaires")
    partie2 = gen["geometriques_2768_2"]
    for cle, quoi in (("rectitude_planeite", "rectitude et planéité"), ("perpendicularite", "perpendicularité"),
                      ("symetrie", "symétrie"), ("battement_circulaire", "battement circulaire")):
        noter(partie2[cle]["sources"], f"{quoi} (partie 2)")
    for r in partie2["regles"]:
        noter(r["sources"], f"règle de {noms[r['caracteristique']]} (partie 2)")
    noter(geo["sources"], "symboles, zones de tolérance et cadre de tolérance")
    noter(geo["modificateurs"]["sources"], "dessin des symboles (tableau 2) et symboles complémentaires (tableaux 3 et 4)")
    noter(geo["regles"]["sources"], "règles utiles à la chaîne de cotes (textes et dessins refaits)")
    for p in rug["parametres"]:
        noter(p["sources"], f"définition de {p['id']}")
    noter(rug["classes_sources"], "classes N")
    noter(rug["correspondance_ra_rz"]["sources"], "correspondance indicative entre Ra et Rz")
    for u in rug["usages"]:
        noter(u["sources"], "usages de Ra")
    for p in rug["procedes"]:
        noter(p["releves"], "plages de Ra par procédé")
    for n in rug["normes"]:
        noter(n["sources"], f"statut de l'{n['norme']}")
    for n in rug["notes_normes"]:
        noter(n["sources"], "notes sur les normes de rugosité")
    return {i: list(v) for i, v in sortie.items()}


# Logiciels chargés par le site : (nom et version, adresse chargée, rôle, licence). Versions : celles de app.js,
# js/dossier.js et de la distribution Pyodide ; licences lues dans le dépôt (LICENSE, paquets/plotly-*.zip) ou dans les
# fichiers chargés (en-tête, package.json, métadonnées des paquets). À reprendre quand une version change.
_LOGICIELS = (
    ("Chaînes de cotes 1D (ce projet), Théo Brun", "https://github.com/theo33-oss/chaines-de-cotes-1D/blob/main/LICENSE",
     "Calcul et pages du site", "PolyForm Noncommercial 1.0.0"),
    ("Pyodide 314.0.8", "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.js",
     "Python dans le navigateur, chargé au démarrage", "MPL-2.0"),
    ("Python 3.14.2", "", "Interpréteur fourni par Pyodide", "PSF-2.0"),
    ("NumPy 2.4.6", "", "Calcul numérique, chargé au démarrage", "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0"),
    ("plotly pour Python 6.9.0", "", "Construction des graphiques (paquet allégé, copié avec le site)", "MIT"),
    ("narwhals 2.18.1", "", "Demandé par plotly, chargé au démarrage", "MIT"),
    ("packaging 26.1", "", "Demandé par plotly, chargé au démarrage", "Apache-2.0 OR BSD-2-Clause"),
    ("plotly.js (version basic) 3.0.1", "https://cdn.jsdelivr.net/npm/plotly.js-basic-dist-min@3.0.1/plotly-basic.min.js",
     "Dessin des graphiques", "MIT"),
    ("html-to-image 1.11.11", "https://cdn.jsdelivr.net/npm/html-to-image@1.11.11/dist/html-to-image.js",
     "Copie d'un bloc en image, chargé à la première utilisation", "MIT"),
    ("Jinja2 3.1.6", "", "Dossier de validation, chargé à la première utilisation", "BSD"),
    ("MarkupSafe 3.0.3", "", "Demandé par Jinja2", "BSD-3-Clause"),
    ("micropip 0.11.1", "", "Installation des paquets pris sur PyPI à la première utilisation", "MPL-2.0"),
    ("openpyxl 3.1.5", "", "Fichiers Excel, pris sur PyPI à la première utilisation (3.1 ou suivante ; version relevée)", "MIT"),
    ("et_xmlfile 2.0.0", "", "Demandé par openpyxl (version relevée)", "MIT"),
    ("python-docx 1.2.0", "", "Fichiers Word, pris sur PyPI à la première utilisation (1.1 ou suivante ; version relevée)", "MIT"),
    ("lxml 6.1.3", "", "Demandé par python-docx", "BSD-3-Clause"),
    ("typing_extensions 4.15.0", "", "Demandé par python-docx (version relevée)", "PSF-2.0"),
)


def sourcesDonnees() -> str:
    """Bibliographie de toute l'application, rangée par partie du site (JSON). Chaque rubrique : sources (documents
    référencés), normes (nommées par le projet, sans exemplaire indiqué) et manques (sans source dans le projet)."""
    refs, appuis = _references(), _appuis()

    def source(titre: str, appuie: str, editeur: str = "", url: str = "", consulte: str = "") -> dict:
        date = datetime.fromisoformat(consulte).strftime("%d/%m/%Y") if consulte else ""
        return {"titre": titre, "editeur": editeur, "url": url, "consulte": date, "appuie": appuie}

    def rubrique(ident: str, titre: str, sources=(), normes=(), manques=(), note: str = "") -> dict:
        return {"id": ident, "titre": titre, "note": note, "sources": list(sources), "normes": list(normes),
                "manques": list(manques)}

    def referencees(cle: str) -> list[dict]:
        sortie = []
        for s in refs["sources"]:
            if cle in s["sert_a"]:
                texte = " ; ".join(appuis.get(s["id"], [])) or refs[cle]["titre"]
                sortie.append(source(s["titre"], texte[0].upper() + texte[1:] + ".", s["editeur"], s["url"], s["consulte"]))
        return sortie

    def methodes(cle: str) -> list[dict]:
        return [source(s["titre"], s["appuie"] + ".", s["editeur"], s["url"], s["consulte"])
                for s in chargerJson("references_methodes.json")["sources"] if s["rubrique"] == cle]

    ajustements = source(
        chargerJson("iso286.json")["Source"],
        "Intervalles IT, écarts fondamentaux et correction Δ : pages Arbre / alésage, Choisir selon la fonction et "
        "Tables ISO 286, désignations des maillons et rotulage d'un ajustement.",
    )
    generales = referencees("generales")
    base = chargerJson("iso2768.json")
    if "Source : " in base["commentaire"]:  # la source est écrite dans le commentaire du fichier
        titre = base["commentaire"].split("Source : ", 1)[1].split(". ", 1)[0]
        appuie = f"Dimensions linéaires de {fr(base['inferieure'], 'g')} à {fr(base['bornes'][-1], 'g')} mm."
        generales.insert(0, source(titre[0].upper() + titre[1:], appuie))
    filetages = [source(s["titre"], s["sert_a"] + ".", s["editeur"], s["url"], s["consulte"]) for s in chargerJson("filetages.json")["sources"]]
    cours = source(
        _COURS,
        "Rotulage et critère L/D. Le cours ne donne pas la formule θ = ± J/L : elle est établie géométriquement.",
    )

    cours_geometrique = source(
        "Un cours de spécification géométrique",
        "Exemples des cartes de la page Géométriques : élément tolérancé, référence, élément nominal, zone de tolérance "
        "et condition de conformité (textes reformulés, dessins refaits pour le site).",
    )

    emplois: dict[str, list[str]] = {}  # clé de source → matériaux qui la citent
    for m in listeMateriaux():
        for cle in m["sources"].split(","):
            emplois.setdefault(cle.strip(), []).append(m["nom"])
    materiaux = []
    for s in sourcesMateriaux():
        noms = emplois.get(s["cle"])
        appuie = f"Matériaux : {' ; '.join(noms)}." if noms else "Aucun matériau du tableau ne cite cette clé directement."
        web = s["lien"].startswith(("http://", "https://"))
        if not web:  # adresse incomplète ou simple mention : recopiée telle quelle, sans lien
            appuie += f" Indication du fichier : {s['lien']}."
        materiaux.append(source(f"{s['cle']} : {s['source']}", appuie, url=s["lien"] if web else ""))

    logiciels = [source(nom, f"{role}. Licence : {licence or 'non vérifiée'}.", url=url)
                 for nom, url, role, licence in _LOGICIELS]
    origine = len(chargerJson("exemples.json")["exemples"])
    atelier = len(chargerJson("exemples_atelier.json")["exemples"])

    rubriques = [
        rubrique(
            "etude", "Étude : méthodes de calcul",
            normes=(
                "ISO 286 : désignations des maillons (voir Ajustements ISO 286).",
                "ISO 2768-1 : tolérance générale des maillons sans écarts (voir Tolérances générales).",
                "ISO 1101 : tolérance géométrique ajoutée comme maillon de ± t/2 (voir Tolérances géométriques).",
            ),
            sources=methodes("etude"),
            manques=("Seuils des contrôles de saisie (plage de k, écarts d'unité) : choix du projet.",),
        ),
        rubrique(
            "optimiser", "Optimiser, Comparer et Mécanisme", methodes("optimiser"),
            normes=("ISO 286 : unité de tolérance i = 0,45·∛D + 0,001·D de la répartition proportionnelle, et qualités IT.",),
            manques=(
                "Coût et qualités atteignables des procédés : ordres de grandeur indicatifs écrits par l'auteur du site, "
                "sans source publiée ; à remplacer par les valeurs de votre atelier.",
            ),
            note="Comparer et Mécanisme reprennent le calcul de l'Étude : pas de référence propre.",
        ),
        rubrique(
            "dossier", "Dossier de validation et exports",
            normes=(
                "ISO 129-1 : cotation par écarts (note de la feuille de chaîne Excel).",
                "ISO 8015 : principe d'indépendance (même note).",
            ),
            manques=("Contenu et contrôles du dossier de validation : construits par le projet, avec les formules de "
                     "l'Étude.",),
        ),
        rubrique(
            "ajustements", "Ajustements ISO 286", [ajustements, *methodes("ajustements")],
            normes=(
                "ISO 286-1:2010 : js et JS à ± IT/2 sans arrondi.",
                "ISO 286-1:1988, annulée : arrondi de js et JS signalé en remarque.",
                "ISO 286-1 : exception de M6 au-delà de 250 jusqu'à 315 mm (ES = −9 µm).",
            ),
            manques=("Liste des ajustements recommandés et leurs usages (page Choisir selon la fonction) : indications "
                     "d'ordre général, à confirmer par le calcul et l'essai.",),
        ),
        rubrique("generales", refs["generales"]["titre"], generales),
        rubrique("geometriques", refs["geometriques"]["titre"], [*referencees("geometriques"), cours_geometrique]),
        rubrique(
            "filetage", "Filetage", filetages,
            normes=(
                "ISO 68-1 et ISO 724 : formules du profil métrique.",
                "ISO 965-1 : tolérances des classes 6H et 6g.",
                "ISO 228-1 : filetage gaz cylindrique G.",
            ),
        ),
        rubrique(
            "rugosite", refs["rugosite"]["titre"], referencees("rugosite"),
            manques=("Valeurs de Ra mises en avant comme courantes : choix du site (la série elle-même est celle "
                     "des classes N).",),
        ),
        rubrique("rotulage", "Rotulage et angles", [cours]),
        rubrique(
            "materiaux", "Matériaux et dilatation", materiaux,
            manques=("Domaines d'emploi (températures, zone sensible, motif) et rattachement des matériaux aux courbes "
                     "de dilatation.",),
        ),
        rubrique(
            "exemples", "Assistant de chaîne et exemples", methodes("exemples"),
            manques=(
                "Exemple de l'assistant de chaîne : valeurs d'illustration.",
                f"{origine} exemples repris de l'application d'origine.",
                f"{atelier} exemples pédagogiques du site : valeurs d'illustration.",
            ),
        ),
        rubrique("logiciels", "Logiciels, bibliothèques et licences", logiciels),
    ]
    return json.dumps({"rubriques": rubriques})


# ---------- validation et formules (cas de référence) ----------

_GRANDEURS_CAS = {
    "CF_nom": "Jeu nominal (mm)", "CF_moy": "Jeu moyen (mm)", "CF_min": "Jeu minimal, pire cas (mm)",
    "CF_max": "Jeu maximal, pire cas (mm)", "CF_sigma": "Écart type du jeu (mm)", "CF_nom_ref": "Jeu nominal à Tref (mm)",
    "dJ_th": "Variation thermique du jeu (mm)", "coef": "Coefficients aᵢ de la chaîne", "cp": "Cp", "cpk": "Cpk",
    "ppm": "Hors tolérance (ppm)", "mc_moyenne": "Moyenne simulée (mm)", "mc_ecartType": "Écart type simulé (mm)",
    "mc_ppm": "Hors tolérance simulé (ppm)",
}  # fmt: skip


def _nombresCas(v) -> str:
    return " ; ".join(fr(x, ".6g") for x in v) if isinstance(v, list) else fr(v, ".6g")


def casReferenceVerifier() -> str:
    """Page « Validation et formules » : chaque cas de référence recalculé par le solveur et comparé à sa valeur calculée
    à la main (services/cas_reference.py). JSON {"cas": [{id, titre, famille, calcul, source, ok, erreur, lignes}], "nOk",
    "nTotal"} ; une ligne : grandeur, attendu, obtenu, écart (texte à la française) et ok."""
    from chainecotes.services.cas_reference import listeCas, verifierCas

    textes = {c["id"]: c for c in listeCas()}
    cas = []
    for r in verifierCas():
        t = textes[r["id"]]
        lignes = [
            {"grandeur": _GRANDEURS_CAS.get(k["cle"], k["cle"]), "attendu": _nombresCas(k["attendu"]),
             "obtenu": _nombresCas(k["obtenu"]), "ecart": fr(k["ecart"], ".2g"), "ok": bool(k["ok"])}
            for k in r["cles"]
        ]  # fmt: skip
        cas.append(
            {"id": r["id"], "titre": r["titre"], "famille": t.get("famille", ""), "calcul": t["calcul"], "source": t["source"],
             "ok": bool(r["ok"]), "erreur": r.get("erreur", ""), "lignes": lignes}
        )  # fmt: skip
    return json.dumps({"cas": cas, "nOk": sum(c["ok"] for c in cas), "nTotal": len(cas)}, allow_nan=False)


# ---------- matériaux et dilatation ----------


def _lignesMateriaux() -> list[dict]:
    return [
        {
            "Matériau": m["nom"], "Famille": m["famille"], "α (10⁻⁶/K)": m["alpha"] * 1e6, "Plage de α (°C)": m["plage"],
            "Fiabilité": m["fiabilite"], "Sources": m["sources"],
            "Courbe": m["courbeNom"] + (" (recalée)" if m["recale"] else ""), "Domaine d'emploi": domaineEmploi(m),
        }
        for m in listeMateriaux()
        if m["nom"] != PERSONNALISE
    ]


def materiauxTableau(texte: str = "", familles: str = "[]") -> str:
    """Tableau des matériaux filtré par mots et par familles (JSON) ; liste de toutes les familles."""
    toutes = _lignesMateriaux()
    lignes = filtrerLignes(toutes, texte, json.loads(familles))
    return json.dumps(
        {
            "familles": sorted({x["Famille"] for x in toutes}),
            "total": len(toutes),
            "tableau": _table(list(toutes[0]), [[fr(v, ".2f") if isinstance(v, float) else v for v in x.values()] for x in lignes]),
        }
    )


def materiauxSources() -> str:
    """Sources citées et courbes de dilatation du classeur (JSON)."""
    courbes = [c for c in courbesMateriaux() if c["points"]]
    return json.dumps(
        {
            "sources": _table(["Clé", "Source", "Lien"], [[s["cle"], s["source"], s["lien"]] for s in sourcesMateriaux()]),
            "courbes": _table(
                ["Courbe", "Description", "Points", "Températures (°C)"],
                [[c["cle"], c["description"], len(c["points"]),
                  f"{fr(min(p['T'] for p in c['points']), 'g')} à {fr(max(p['T'] for p in c['points']), 'g')}"] for c in courbes],
            ),
        }
    )


@_traduireArithmetique
def dilatation(nom: str, tref: float, temperature: float) -> str:
    """α moyen et allongement d'un matériau entre Tref et T, avis sur le domaine d'emploi et courbe de dilatation."""
    m = next((x for x in listeMateriaux() if x["nom"] == nom and x["nom"] != PERSONNALISE), None)
    if m is None:
        return json.dumps({"erreur": f"Matériau inconnu : {nom!r}."})
    for quoi, v in (("La température de référence", tref), ("La température", temperature)):
        if (texteV := _trop_grand(v)) is not None:
            return json.dumps({"erreur": f"{quoi} vaut {texteV}, au-delà de 10¹⁸ °C : vérifiez l'unité."})
    tref, temperature = float(tref), float(temperature)
    if temperature < -273.15 or tref < -273.15:
        return json.dumps({"erreur": "Une température ne peut pas être sous le zéro absolu (−273,15 °C)."})
    r = alphaMateriau(nom, temperature, tref)
    messages = []
    a100 = alphaMateriau(nom, 100.0, 20.0)["alpha"]
    if m["courbeNom"] and not m["recale"] and abs(a100 / m["alpha"] - 1) > 0.05:
        messages.append({"niveau": "avertissement", "texte": f"Le calcul suit la courbe générique {m['courbeNom']} : α moyen 20-100 °C = "
                         f"{fr(a100 * 1e6, '.2f')} × 10⁻⁶/K (tableau : {fr(m['alpha'] * 1e6, '.2f')})."})
    if r["horsDomaine"]:
        messages.append({"niveau": "avertissement", "texte": f"Hors domaine à {fr(temperature, 'g')} °C : {r['motif']}."})
    elif math.isnan(m["tmin"]) and math.isnan(m["tmax"]):
        messages.append({"niveau": "avertissement", "texte": "Domaine d'emploi non renseigné pour ce matériau : vérifiez qu'il tient à cette température."})
    else:
        messages.append({"niveau": "succes", "texte": f"{fr(temperature, 'g')} °C est dans le domaine d'emploi connu de ce matériau."})
    fig, legende = figureDilatation(m, tref)
    return json.dumps(
        {
            "metriques": [
                ["α moyen entre Tref et T", f"{fr(r['alpha'] * 1e6, '.3f')} × 10⁻⁶/K"],
                ["Allongement relatif ΔL/L", f"{fr(r['alpha'] * (temperature - tref) * 1e6, '.1f')} µm/m"],
            ],
            "messages": messages,
            "fig": _figJson(fig),
            "legende": legende,
        },
        allow_nan=False,
    )


# ---------- répartition des tolérances ----------


def procedes() -> str:
    """Procédés de fabrication et leurs valeurs indicatives (c, n, qualités IT), en JSON ; avis de fiabilité."""
    return json.dumps({"procedes": cout_mod.listeProcedes(), "fiabilite": cout_mod.fiabiliteProcedes()})


def _listeIndices(valeur) -> list[int]:
    """Indices de maillons reçus en JSON (« [0, 2] »), ou d'un seul entier (ancien appel avec un maillon de réglage)."""
    if isinstance(valeur, str):
        valeur = json.loads(valeur)
    if valeur is None:
        return []
    return [int(valeur)] if isinstance(valeur, (int, float)) else [int(i) for i in valeur]


@_traduireArithmetique
def repartir(texte: str, methode: str, critere: str, figes: str = "[]", reglages: str = "[0]", procedesMaillons: str = "[]",
             atelier: str = "{}", arrondi: bool = False, modifiables: str = "[]") -> str:
    """Répartit les tolérances de la chaîne pour tenir [Jmin ; Jmax] (JSON, voir services/repartition.py).

    Entrées : texte (problème), methode, critere, figes (indices des maillons gardés), reglages (indices des maillons de
    réglage, JSON ; un entier est toléré), procedesMaillons (procédé de chaque maillon, « cout_minimal »), atelier (valeurs
    de l'atelier), arrondi, modifiables (indices des maillons dont la cote nominale peut changer, JSON).
    Sortie JSON : {"erreur"} ou message, tenue, schéma après répartition, valeurs clés, tableau, figures, explication,
    procédés utilisés, et ecarts (ES, EI et cote nominale de chaque maillon, à écrire dans l'étude pour « Appliquer »).
    """
    try:
        probleme = _nettoyer(json.loads(texte))
        garde = rep.repartir(probleme, methode, critere, json.loads(figes), _listeIndices(reglages),
                             json.loads(procedesMaillons), json.loads(atelier), bool(arrondi), _listeIndices(modifiables))
        sortie, itAvant = garde["sortie"], garde["itAvant"]
        apres = rep.problemeRepartition(garde)
        schema, legendeSchema = figureSchema(apres, apercuChaine(apres))
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError, IndexError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})
    lignes, info = sortie["maillons"], sortie.get("cout")
    valeurs = [["Budget Jmax − Jmin", f"{fr(sortie['budget'])} mm"]]
    if sortie["qualite"] is not None:
        valeurs.append(["Qualité ISO retenue", f"IT{sortie['qualite']}"])
    valeurs.append(["Jeu nominal (avant réglage)",f"{fr(sortie['jeuNominal'], '.3f')} mm"])
    for i in sortie["absorbeurs"]:  # une ligne par maillon qui absorbe le décalage du jeu
        ligne = lignes[i]
        if i in sortie["modifiables"]:
            avant, apresCote = rep.coteLisible(ligne["coteAvant"]), rep.coteLisible(ligne["cote"])
            valeurs.append([f"Cote de « {ligne['nom']} »",
                            f"{avant} mm (inchangée)" if avant == apresCote else f"{avant} → {apresCote} mm"])
        else:
            valeurs.append([f"Décalage de « {ligne['nom']} »", f"{fr(ligne['decalage'] * 1000, '+.1f')} µm"])
    verdict = rep.verdictRepartition(sortie)
    colonnes = rep.colonnesRepartition(garde)
    formats = {"Cote (mm)": ".3f", "IT avant (mm)": ".4f", "IT après (mm)": ".4f", "ES (mm)": "+.4f", "EI (mm)": "+.4f",
               "Cote après (mm)": ".4f", "Décalage (mm)": "+.4f", "Coût avant": ".3f", "Coût après": ".3f"}

    def texte_case(titre, v):
        if v is None:
            return "—"
        if isinstance(v, bool):
            return "oui" if v else "non"
        return fr(v, formats[titre]) if titre in formats else str(v)

    tableau = _table(list(colonnes), [[texte_case(t, colonnes[t][i]) for t in colonnes] for i in range(len(lignes))])
    figures = [_figure("it", "IT avant et après", *figureITAvantApres(sortie, itAvant))]
    metriquesCout = None
    if info:
        avant, apresCout = rep.coutsAvantApres(garde)
        figures.append(_figure("couts", "Coût par maillon", *figureCoutsMaillons([m["nom"] for m in lignes], avant, apresCout)))
        metriquesCout = [
            ["Coût relatif optimisé", fr(info["total"], ".2f")],
            ["Gain vs répartition égale", fr(info["gainEgale"] * 100, "+.1f") + " %"],
            ["Gain vs proportionnelle", fr(info["gainProportionnelle"] * 100, "+.1f") + " %"],
        ]
        if info["arrondi"]:  # gains comparés avant arrondi ; l'arrondi ISO a son surcoût à part
            metriquesCout.append(["Surcoût de l'arrondi ISO", fr(info["surcoutArrondi"] * 100, "+.1f") + " %"])
    pr = rep.tableProcedes(garde["specs"]) if info else None
    return json.dumps(
        {
            "tenue": bool(sortie["tenue"]), "message": verdict["message"], "niveau": verdict["niveau"],
            "avertissement": verdict["avertissement"], "decalageImportant": bool(sortie["decalageImportant"]),
            "schema": {"fig": _figJson(schema), "legende": legendeSchema},
            "valeurs": valeurs, "metriquesCout": metriquesCout, "tableau": tableau, "figures": figures,
            "explication": [{"texte": b["texte"], "formules": [texVersHtml(f) for f in b["formules"]]} for b in rep.explicationRepartition(sortie)],
            "procedes": None if pr is None else {
                "legende": pr["legende"], "avertissement": pr["avertissement"],
                "tableau": _table(list(pr["lignes"][0]), [[fr(v, "g") if isinstance(v, float) else v for v in x.values()] for x in pr["lignes"]]),
            },
            # None : maillon figé, « Appliquer » le laisse tel quel (désignation ISO comprise)
            "ecarts": [None if m["fige"] else {"es": m["es"], "ei": m["ei"], "cote": m["cote"]} for m in lignes],
            "apres": apres,
        },
        allow_nan=False,
    )


def atelierExporter(valeurs: str) -> str:
    """Fichier des valeurs d'atelier (même format que le bureau) ; JSON {"contenu"} ou {"erreur"}."""
    try:
        return json.dumps({"contenu": procedes_atelier.exporterProcedes(json.loads(valeurs))})
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})


def atelierImporter(texte: str) -> str:
    """Valeurs d'atelier relues d'un fichier (JSON {"valeurs"} ou {"erreur"})."""
    try:
        return json.dumps({"valeurs": procedes_atelier.importerProcedes(texte)})
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})


# ---------- comparaison de deux scénarios ----------


@_traduireArithmetique
def comparer(texteA: str, texteB: str, nomB: str = "B") -> str:
    """Compare deux problèmes (A = étude en cours, B = variante) : phrases, écarts, tolérances et barres jumelées."""
    try:
        a, b = _nettoyer(json.loads(texteA)), _nettoyer(json.loads(texteB))
        cmp = comparerScenarios(calculerChaine(a, False), calculerChaine(b, False))
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})
    return json.dumps(_tablesComparaison(cmp, "A (étude en cours)", nomB), allow_nan=False)


def _tablesComparaison(cmp: dict, nomA: str, nomB: str) -> dict:
    """Résultat de comparerScenarios mis en tableaux et en figure pour la page (phrases, grandeurs, maillons, fig, legende)."""

    def f(v):
        return "—" if v is None else fr(v, ".4f")

    libelles = {"jeuMini": "Jeu mini (mm)", "jeuMaxi": "Jeu maxi (mm)", "cpk": "Cpk", "ppm": "ppm hors tolérance", "ppmNormal": "ppm (loi normale)"}
    fig, legende = figureScenarios(cmp["maillons"], nomA, nomB)
    return {
        "phrases": cmp["phrases"], "identiques": cmp["identiques"],
        "grandeurs": _table(["Grandeur", "A", "B", "Écart B − A"], [[lib, f(cmp[k]["a"]), f(cmp[k]["b"]), f(cmp[k]["delta"])] for k, lib in libelles.items()]),
        "maillons": _table(["Maillon", "Statut", "IT A (mm)", "IT B (mm)", "Écart (mm)"],
                           [[m["nom"], m["statut"], f(m["itA"]), f(m["itB"]), f(m["delta"])] for m in cmp["maillons"]]),
        "fig": _figJson(fig), "legende": legende,
    }  # fmt: skip


@_traduireArithmetique
def revisionsComparer(texteA: str, texteB: str, nomA: str = "A", nomB: str = "B") -> str:
    """Compare deux révisions (ou une révision et l'étude en cours) : changements de saisie puis effet sur les résultats (JSON).

    Appuyée sur services/revisions.comparerRevisions (sans Monte-Carlo). Sortie : celle de comparer() plus « saisie »
    (liste de phrases : ce qui a changé entre A et B), ou {"erreur"}.
    """
    try:
        r = revisions_mod.comparerRevisions(_nettoyer(json.loads(texteA)), _nettoyer(json.loads(texteB)))
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})
    return json.dumps({**_tablesComparaison(r["resultats"], str(nomA)[:60], str(nomB)[:60]), "saisie": r["saisie"]}, allow_nan=False)


# ---------- mécanisme (plusieurs chaînes) ----------

CLASSE_VERDICT = {"conforme au pire des cas": "succes", "conforme en statistique seulement": "avertissement",
                  "non conforme": "erreur", "erreur de calcul": "info", "indicatif": "info"}


@_traduireArithmetique
def mecaChaine(texte: str) -> str:
    """Chaîne de la page « Analyser » prête à entrer dans un mécanisme : nettoyée et validée (JSON {"probleme"} ou {"erreur"})."""
    try:
        p = _nettoyer(json.loads(texte), garderCartouche=True)
        return json.dumps({"probleme": projet_io.importerProbleme(projet_io.exporterProbleme(p))}, allow_nan=False)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})


def cfFusionner(texte: str) -> str:
    """Deux chaînes d'un même assemblage (fichier de mécanisme) → une étude à deux cotes condition (JSON {"commun"} ou {"erreur"}).

    Entrée : JSON {"chaines": [chaîne 1, chaîne 2]}. Les maillons identiques (tout sauf le sens) sont réunis sur une ligne :
    « sens » est son sens dans la CF1, « sens2 » dans la CF2 (texte vide = hors de cette chaîne). Les réglages de la CF1 sont gardés.
    """
    try:
        chaines = json.loads(texte).get("chaines", [])
        if len(chaines) != 2:
            return json.dumps({"erreur": f"Ce fichier contient {len(chaines)} chaînes : la page Étude en accepte 2 (utilisez la page Mécanisme)."})
        p1, p2 = chaines
        maillons = [{**m, "sens2": ""} for m in p1["maillons"]]
        for m in p2["maillons"]:
            cle = {k: v for k, v in m.items() if k != "sens"}
            for x in maillons:
                if x["sens2"] == "" and {k: v for k, v in x.items() if k not in ("sens", "sens2")} == cle:
                    x["sens2"] = m["sens"]
                    break
            else:
                maillons.append({**m, "sens": "", "sens2": m["sens"]})
        commun = {"condition": p1["condition"], "condition2": p2["condition"], "reglages": p1["reglages"], "maillons": maillons}
        if p1.get("cartouche"):
            commun["cartouche"] = p1["cartouche"]
        avert = "" if p1["reglages"] == p2["reglages"] else "Les deux chaînes avaient des réglages différents : ceux de la CF1 sont gardés."
        return json.dumps({"commun": commun, "avertissement": avert}, allow_nan=False)
    except (KeyError, TypeError, AttributeError, ValueError):
        return json.dumps({"erreur": "Fichier de mécanisme non exploitable."})


@_traduireArithmetique
def mecaImporter(texte: str) -> str:
    """Relit un mécanisme, ou un fichier d'étude simple promu en mécanisme d'une chaîne (JSON nom + chaines, ou erreur)."""
    try:
        mecanisme = meca.importerMecanisme(texte)
        for i, chaine in enumerate(mecanisme["chaines"], start=1):
            _controlerPlafond(chaine, f"Chaîne {i} : ")
        return json.dumps(mecanisme, allow_nan=False)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})


def mecaExporter(texte: str) -> str:
    """Fichier d'un mécanisme (même format que le bureau) : JSON {"contenu"} ou {"erreur"}."""
    try:
        return json.dumps({"contenu": meca.exporterMecanisme(json.loads(texte))})
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})


@_traduireArithmetique
def mecaCalculer(texte: str, n: int = 50_000, graine: int = 1, seuil: float = 1.33) -> str:
    """Calcule toutes les chaînes d'un mécanisme ; une chaîne en erreur n'empêche pas les autres (JSON)."""
    try:
        d = json.loads(texte)
        chaines = d.get("chaines") if isinstance(d, dict) else None
        for i, p in enumerate(chaines if isinstance(chaines, list) else []):
            if isinstance(p, dict):
                try:
                    _controlerPlafond(p)
                except ErreurChaine as e:
                    chaines[i] = _ProblemeRefuse(p, e)  # cette chaîne sera en erreur, les autres se calculent
        r = meca.calculerMecanisme(d, int(n), int(graine), float(seuil))
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    niveau, phrase = meca.verdictGlobal(r)
    g, cols = r["global"], meca.colonnesTableauDeBord(r["lignes"], float(seuil))
    lignes = [[cols[t][i] for t in cols] for i in range(len(r["lignes"]))]
    fig, legende = figureCpkMecanisme(r["lignes"], float(seuil))
    pire = g["pireCpk"]
    csv = "\r\n".join(";".join(projet_io._neutre(c) for c in ligne) for ligne in [list(cols), *lignes])  # ; et virgule décimale : Excel en français
    return json.dumps(
        {
            "niveau": niveau, "phrase": phrase,
            "reduit": f"Monte-Carlo réduit à {r['nTirages']} tirages par chaîne pour tenir le temps de calcul." if r["nTirages"] < int(n) else "",
            "metriques": [["Pire Cpk", fr(pire, ".3g") if pire is not None else "—"], ["Chaînes hors tolérance", f"{len(g['horsTolerance'])} sur {g['nChaines']}"]],
            "pireChaine": g["chainePireCpk"] or "",
            "enErreur": [{"nom": x["nom"], "message": x["erreur"]} for x in r["lignes"] if x["erreur"]],
            "tableau": {**_table(list(cols), lignes), "colonneClasse": 1,
                        "classes": [CLASSE_VERDICT.get(x["verdict"], "info") for x in r["lignes"]]},
            "fig": _figJson(fig), "legende": legende, "csv": csv,
        },
        allow_nan=False,
    )


@_traduireArithmetique
def comparerN(texte: str) -> str:
    """Compare plusieurs chaînes de cotes côte à côte (JSON {colonnes: [{nom, probleme}], reference, n}).

    Une colonne est un problème à une seule cote condition. Sortie JSON : colonnes (nom, verdict, erreur), lignes (tableau
    grandeurs x colonnes avec meilleure valeur et écart à la référence), phrase et niveau, figures (plages de jeu, Cpk,
    distributions), csv (« ; », virgule décimale) et texte (tabulations, pour Excel) ; ou {"erreur": message}.
    """
    try:
        d = json.loads(texte)
        colonnes = []
        for c in d["colonnes"]:
            try:
                probleme = _nettoyer(c["probleme"])
            except ErreurChaine as e:  # nombre au-delà du plafond : la colonne sera signalée en erreur
                probleme = _ProblemeRefuse(c["probleme"], e)
            except (ValueError, TypeError, KeyError):
                probleme = c["probleme"]  # la colonne sera signalée en erreur par le calcul, sans bloquer les autres
            colonnes.append({"nom": c.get("nom", ""), "probleme": probleme})
        r = comparatif.comparerColonnes(colonnes, int(d.get("reference", 0)), int(d.get("n", N_TIRAGES)))
        r["figures"] = [{**f, "fig": _figJson(f["fig"])} for f in figuresComparatif(r)]
        r.pop("_bundles", None)
        v = [c["verdict"] for c in r["colonnes"]]
        n = len(v)
        ok, ko, err = v.count("conforme"), v.count("non conforme"), v.count("erreur")
        stat = sum(1 for c in r["colonnes"] if c["verdict"] == "conforme" and c["niveau"] == "avertissement")  # tient en statistique seulement
        morceaux = [f"{n} chaîne{'s' if n > 1 else ''} comparée{'s' if n > 1 else ''}"]
        if ok:
            morceaux.append(f"{ok} conforme{'s' if ok > 1 else ''}" + (f", dont {stat} en statistique seulement" if stat else ""))
        if ko:
            morceaux.append(f"{ko} non conforme{'s' if ko > 1 else ''}")
        if err:
            morceaux.append(f"{err} en erreur")
        r["phrase"] = ", ".join(morceaux) + "."
        r["niveau"] = "erreur" if ko or err else "succes" if ok == n else "info"
        return json.dumps(r, allow_nan=False)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError) as e:
        return json.dumps({"erreur": _messageSaisie(e, "Comparaison impossible")})


# ---------- dossier de validation ----------


def cartouche() -> str:
    """Champs du cartouche d'un dossier (clé, libellé) et statuts possibles, en JSON."""
    return json.dumps({"champs": [{"cle": c, "libelle": lib} for c, lib in CHAMPS_CARTOUCHE], "statuts": list(STATUTS)})


def empreinteProbleme(texte: str) -> str:
    """Empreinte du problème (posée au statut « Validé ») : la même que celle que le bureau recalcule à l'ouverture."""
    return empreinte(_nettoyer(json.loads(texte), controler=False))


_dossierGarde: dict = {"cle": None, "structures": None}  # dernier dossier : Word et Excel le reprennent, même date

_TITRES_SECTIONS_DOSSIER = {
    "cartouche": "Cartouche", "saisie": "Saisie", "cote_condition": "Cote condition", "maillons": "Maillons",
    "resultats": "Résultats", "sensibilite": "Sensibilité", "conclusion": "Conclusion", "hypotheses": "Hypothèses",
    "controles": "Contrôles", "bilan": "Bilan", "avertissements": "Avertissements",
}  # fmt: skip
_TITRES_MISES_DOSSIER = {"standard": "Standard", "revue": "Revue (relecteur, date et visa en tête)"}


_AIDES_SECTIONS_DOSSIER = {
    "sensibilite": "ajoute le classement des contributeurs",
    "cote_condition": "propre au résumé court",
    "maillons": "propre au résumé court",
}  # fmt: skip
_DEFAUT_DOSSIER = ("cartouche", "saisie", "resultats", "conclusion", "hypotheses", "controles", "bilan", "avertissements")


def dossierOptionsDonnees() -> str:
    """Options du dossier pour la page : sections (id, titre, aide), cases cochées au départ, mises et taille maximale du logo.

    « defaut » : les sections du dossier complet de départ (sans la sensibilité, disponible mais non cochée) ; la page
    n'envoie pas de liste de sections tant que la sélection est celle-là.

    Les listes sont écrites ici (pas lues dans dossier_formats : ce module charge jinja2, que la page ne charge qu'à la
    première génération) ; un test les compare à IDS_SECTIONS, MISES et LOGO_TAILLE_MAX.
    """
    return json.dumps(
        {
            "sections": [{"id": i, "titre": t, "aide": _AIDES_SECTIONS_DOSSIER.get(i, "")} for i, t in _TITRES_SECTIONS_DOSSIER.items()],
            "defaut": list(_DEFAUT_DOSSIER),
            "mises": [{"id": i, "titre": t} for i, t in _TITRES_MISES_DOSSIER.items()],
            "logoMax": 200 * 1024,
        }
    )


def _optionsDossier(options: str) -> dict | None:
    """Options reçues de la page (JSON {"sections": [id] ou null, "mise": id}) → options de structureDossier ; vide : aucune.

    Le logo n'y passe jamais : il va seulement à enWord (dossierFichier), en octets, et n'entre dans aucun JSON.
    """
    if not options:
        return None
    o = json.loads(options)
    sections = o.get("sections") if isinstance(o, dict) else None
    if not isinstance(o, dict) or not (sections is None or (isinstance(sections, list) and all(isinstance(x, str) for x in sections))):
        raise ValueError("options de dossier illisibles")
    return {"sections": sections, "mise": o.get("mise") or "standard"}


def _logoDossier(logo: str) -> bytes | None:
    """Logo envoyé par la page en base64 (texte) → octets ; illisible ou trop gros : None, le dossier sort sans logo."""
    import base64
    import binascii

    from chainecotes.services import dossier_formats as formats

    if not logo or len(logo) > formats.LOGO_TAILLE_MAX * 4 // 3 + 8:
        return None
    try:
        return formats.logoValide(base64.b64decode(logo, validate=True))
    except (binascii.Error, ValueError):
        return None


def _noteSectionsDossier(choix: dict | None, departs: list[str], nomContenu: str) -> str:
    """Message pour un contenu dont certaines sections cochées n'existent pas (ignorées), ou dont aucune n'est gardée."""
    if choix is None or choix["sections"] is None:
        return ""
    possibles = {*departs, "sensibilite", "cartouche"}  # le cartouche n'existe que s'il est rempli : jamais signalé
    absentes = [_TITRES_SECTIONS_DOSSIER[x] for x in _TITRES_SECTIONS_DOSSIER if x in choix["sections"] and x not in possibles]
    if not any(x in possibles for x in choix["sections"]):
        return f"Aucune des sections cochées n'existe dans « {nomContenu} » : le dossier est vide. Cochez-en d'autres, ou choisissez l'autre contenu."
    if absentes:
        return f"Sections cochées absentes de « {nomContenu} », ignorées : {', '.join(absentes)}."
    return ""


@_traduireArithmetique
def dossier(texte: str, options: str = "") -> str:
    """Dossier de validation : contrôles refaits sans le solveur et bilan (JSON, voir validation.py).

    « contenus » donne pour « resume » et « complet » (services/dossier_formats.py) l'aperçu (fragment HTML), la page
    HTML à télécharger et le texte. La page HTML complète est celle de validation.py, avec ses graphiques interactifs
    (Plotly) : le navigateur n'a pas de moteur d'images pour les PNG du bureau.
    options (facultatif) : JSON {"sections": [id] ou null, "mise": "standard" ou "revue"}, voir dossierOptionsDonnees. Sans
    options, les sections de départ de chaque contenu.
    """
    from chainecotes.services import dossier_formats as formats
    from chainecotes.services.graphiques_dossier import graphiquesDossier  # kaleido n'est pas demandé (avecImages=False)
    from chainecotes.services.validation import dossierValidation

    try:
        choix = _optionsDossier(options)
        probleme = _nettoyer(json.loads(texte), garderCartouche=True)
        bundle = calculerChaine(probleme)
        d = dossierValidation(probleme, bundle, graphiquesDossier(bundle, avecImages=False))
        date = datetime.now().strftime("%d/%m/%Y %H:%M")
        structures = {c: formats.structureDossier(probleme, bundle, c, d, date, choix) for c, _ in formats.CONTENUS}
        # la page HTML complète de validation.py (graphiques interactifs) n'a pas de sections à choisir : elle sert seulement
        # quand le dossier complet obtenu a exactement les sections de départ et la mise standard
        departs = {c: [x["id"] for x in formats.structureDossier(probleme, bundle, c, d, date)["sections"]] for c, _ in formats.CONTENUS}
        pageComplete = choix is None or (choix["mise"] == "standard" and [x["id"] for x in structures["complet"]["sections"]] == departs["complet"])
        contenus = {
            c: {"apercu": formats.enHtml(s), "texte": formats.enTexte(s),
                "html": d["html"] if c == "complet" and pageComplete else formats.pageHtml(s),
                "note": _noteSectionsDossier(choix, departs[c], dict(formats.CONTENUS)[c])}
            for c, s in structures.items()
        }  # fmt: skip
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})
    _dossierGarde.update(cle=(texte, options), structures=structures)
    ecarts = [{"nom": c["nom"], "attendu": fr(c["attendu"], ".6g"), "obtenu": fr(c["obtenu"], ".6g")} for c in d["controles"] if c["statut"] != "OK"]
    return json.dumps({"contenus": contenus, "nOk": d["nOk"], "nTotal": d["nTotal"], "bilan": d["bilan"], "ecarts": ecarts}, allow_nan=False)


@_traduireArithmetique
def dossierFichier(texte: str, contenu: str, genre: str, options: str = "", logo: str = "") -> str:
    """Dossier Word (genre « docx ») ou Excel (« xlsx ») en JSON {"base64"} ou {"erreur"}.

    texte, options : ceux donnés à dossier() ; son résultat est repris s'il est encore là, sinon refait. La page charge
    python-docx ou openpyxl avant le premier appel. logo (Word seulement) : PNG ou JPEG en base64, 200 ko au plus ; un logo
    illisible est ignoré.
    """
    import base64

    from chainecotes.services import dossier_formats as formats

    if _dossierGarde["cle"] != (texte, options):
        refait = json.loads(dossier(texte, options))
        if "erreur" in refait:
            return json.dumps(refait)
    structure = _dossierGarde["structures"][contenu]
    octets = formats.enWord(structure, logo=_logoDossier(logo)) if genre == "docx" else formats.enExcel(structure)
    return json.dumps({"base64": base64.b64encode(octets).decode("ascii")})


@_traduireArithmetique
def _texteEtude(texte: str, ia: bool) -> str:
    """Texte de l'étude (JSON {"texte"} ou {"erreur"}) : bloc-notes si ia est faux, consigne + étude sinon."""
    from chainecotes.services.export_texte import texteEtude, texteIA

    try:
        return json.dumps({"texte": (texteIA if ia else texteEtude)(_bundle(texte))}, allow_nan=False)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})


def texteEtude(texte: str) -> str:
    """Étude complète en texte simple pour le bloc-notes (JSON {"texte"} ou {"erreur"})."""
    return _texteEtude(texte, False)


def texteIA(texte: str) -> str:
    """Consigne pour une IA suivie de l'étude complète (JSON {"texte"} ou {"erreur"})."""
    return _texteEtude(texte, True)


# ---------- assistant de chaîne ----------


def assistantExemple() -> str:
    """Exemple de l'assistant (arbre dans un carter fermé par un couvercle), en JSON."""
    return json.dumps(exempleAssistant(), allow_nan=False)


def assistant(cotes: str, contacts: str, depart: str = "", arrivee: str = "", nom: str = "Jeu J", jmin: float = 0.0,
              jmax: float = 1.0, choix: int = 0) -> str:
    """Chaînes minimales entre deux surfaces, à partir des cotes des pièces et de leurs contacts (JSON).

    Entrées : cotes (liste de dict piece, de, vers, cote, iso, es, ei, loi, nom), contacts (liste de dict a, b),
    depart et arrivee (« Pièce.surface » ; une surface inconnue est remplacée par une surface connue), nom, jmin, jmax
    (cote condition), choix (indice de la chaîne si plusieurs ont la même longueur).
    Sortie JSON : surfaces ; puis info, ou erreur, ou la chaîne choisie : tableau, plan, avertissements, maillons et condition
    à envoyer vers la page Analyser, cotes (rang, dans la saisie, de la cote de chaque maillon), manquants (tolérances absentes).
    """
    try:
        cotes, contacts = json.loads(cotes), json.loads(contacts)
        noeuds = surfaces(cotes)
        sortie = {"surfaces": noeuds}
        for i, c in enumerate(cotes, start=1):
            for cle in ("cote", "es", "ei"):
                if isinstance(c, dict) and (v := _trop_grand(c.get(cle))) is not None:
                    raise _refus("", f"Cote {i} ({c.get('piece') or '?'})", _CHAMPS_MAILLON[cle][0], v, " mm")
        if len(noeuds) < 2:
            return json.dumps({**sortie, "info": "Décrivez au moins une cote (pièce, deux surfaces, valeur) pour choisir les surfaces du jeu."})
        depart = depart if depart in noeuds else noeuds[0]  # surface renommée ou supprimée : on repart d'une surface connue
        arrivee = arrivee if arrivee in noeuds else noeuds[1]
        sortie |= {"depart": depart, "arrivee": arrivee}
        chaines = construireChaines(cotes, contacts, depart, arrivee)
        lues, liens = lireSaisie(cotes, contacts)
    except ErreurChaine as e:
        return json.dumps({**locals().get("sortie", {"surfaces": []}), "erreur": e.message})
    except (ValueError, TypeError, KeyError, ArithmeticError) as e:
        return json.dumps({**locals().get("sortie", {"surfaces": []}), "erreur": _messageSaisie(e)})
    for quoi, v in (("Jmin", jmin), ("Jmax", jmax)):
        if (texteV := _trop_grand(v)) is not None:
            return json.dumps({**sortie, "erreur": _refus("", "Cote condition", quoi, texteV, " mm").message})
    i = min(max(int(choix), 0), len(chaines) - 1)
    chaine = chaines[i]
    jmin, jmax, nominal = float(jmin), float(jmax), chaine["nominal"]
    avertissements = list(chaine["avertissements"])
    if not jmin <= nominal <= jmax:
        avertissements.append(
            f"Le jeu nominal de cette chaîne ({fr(nominal, 'g')} mm) est hors de [{fr(jmin, 'g')} ; {fr(jmax, 'g')}] mm : "
            "ce peut être normal si les tolérances sont dissymétriques, sinon un sens ou une cote est faux."
        )
    manquants = [m["nom"] for m in chaine["maillons"] if not m["iso"] and (m["es"] is None or m["ei"] is None)]
    if manquants:
        avertissements.append("Tolérance manquante (désignation ISO, ou ES et EI) : " + ", ".join(manquants) + ".")
    fig, legende = figureConstruction(lues, liens, depart, arrivee, chaine)
    return json.dumps(
        {
            **sortie,
            "plusieurs": [f"Chaîne {j + 1} : {len(c['maillons'])} cotes, jeu nominal {fr(c['nominal'], 'g')} mm" for j, c in enumerate(chaines)] if len(chaines) > 1 else [],
            "choisi": i,
            "avertissements": avertissements,
            "tableau": _table(["Maillon", "Sens", "Cote (mm)", "ISO 286", "ES (mm)", "EI (mm)"],
                              [[m["nom"], "−" if m["sens"] == "-" else "+", fr(m["cote"], "g"), m["iso"] or "", fr(m["es"], "g") if m["es"] is not None else "",
                                fr(m["ei"], "g") if m["ei"] is not None else ""] for m in chaine["maillons"]]),
            "fig": _figJson(fig), "legende": legende,
            "maillons": chaine["maillons"], "cotes": chaine["cotes"], "condition": {"nom": nom or "Jeu J", "jmin": jmin, "jmax": jmax},
            "utilisable": not manquants,
        },
        allow_nan=False,
    )


# ---------- fichiers d'étude (.json du bureau) ----------


@_traduireArithmetique
def ouvrir(texte: str) -> str:
    """Relit une étude enregistrée (par le bureau ou par cette page) et la contrôle ; JSON probleme + revisions."""
    try:
        projet = projet_io.importerProjet(texte)
        _controlerPlafond(projet["probleme"])
        for i, r in enumerate(projet["revisions"], start=1):
            _controlerPlafond(r["probleme"], f"Révision {i} : ")
        return json.dumps(projet, allow_nan=False)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})


@_traduireArithmetique
def sauver(texteProbleme: str, texteRevisions: str = "[]") -> str:
    """Texte du fichier d'étude (même format que le bureau) ; JSON {"contenu"} ou {"erreur"} si la saisie est invalide.

    Le bloc facultatif « pieces » (saisie par pièces) est écrit s'il est fourni ; sans lui, le fichier est celui d'avant.
    Le bloc facultatif « plan » (dessin libre : points, flèches, échelle ; jamais l'image) suit la même règle.
    """
    try:
        probleme = _nettoyer(json.loads(texteProbleme), garderCartouche=True, garderPieces=True, garderPlan=True)
        contenu = projet_io.exporterProjet(probleme, json.loads(texteRevisions))
        projet_io.importerProjet(contenu)  # le fichier doit se rouvrir : mêmes contrôles qu'à l'ouverture
        return json.dumps({"contenu": contenu})
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})


# ---------- révisions et exports ----------


@_traduireArithmetique
def revisionAjouter(texteProbleme: str, texteRevisions: str, date: str, indice: str = "", auteur: str = "", objet: str = "") -> str:
    """Étude courante ajoutée aux révisions, comme dans le bureau ; JSON {"revisions", "indice"} ou {"erreur"}."""
    try:
        probleme = _nettoyer(json.loads(texteProbleme), garderCartouche=True, garderPieces=True, garderPlan=True)
        anciennes = json.loads(texteRevisions)
        r = revisions_mod.nouvelleRevision(probleme, indice.strip() or revisions_mod.indiceSuivant(anciennes), date, auteur, objet)
        liste = revisions_mod.ajouterRevision(anciennes, r)
        projet_io.importerProjet(projet_io.exporterProjet(probleme, liste))  # mêmes contrôles qu'à l'ouverture du fichier
        return json.dumps({"revisions": liste, "indice": r["indice"]}, allow_nan=False)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})


@_traduireArithmetique
def exporterTableur(texte: str, genre: str) -> str:
    """Mêmes fichiers que le bureau : genre « resultats » (csv), « cotation-xlsx » ou « cotation-csv » ; JSON {"base64"} ou {"erreur"}.

    La page charge pandas (résultats) ou openpyxl (cotation) avant le premier appel.
    """
    try:
        probleme = _nettoyer(json.loads(texte))
        bundle = calculerChaine(probleme, n=N_TIRAGES)
        if genre == "resultats":
            octets = projet_io.exporterResultatsCsv(bundle)
        else:
            from chainecotes.services.cotation import exporterCotation  # openpyxl : pas au démarrage

            octets = exporterCotation(bundle["probleme"], bundle, genre.removeprefix("cotation-"))
        return json.dumps({"base64": base64.b64encode(octets).decode("ascii")})
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})


# ---------- export Excel ----------


def _valeurUnite(texte):
    """« 0,5000 mm » → (0.5, « mm ») pour qu'Excel puisse calculer dessus ; un texte qui n'est pas un nombre reste texte."""
    m = re.match(r"^([+\-\u2212]?\d[\d.,]*(?:e[+\-]?\d+)?)\s*(.*)$", str(texte).strip())
    if m:
        try:
            x = float(m.group(1).replace(",", ".").replace("\u2212", "-"))
            if math.isfinite(x):
                return x, m.group(2)
        except ValueError:
            pass
    return projet_io._neutre(str(texte)), ""  # _neutre : un texte qui commence par « = » ne devient pas une formule


def _feuille(ws, ligne: int, titre: str, entetes: list, lignes: list, unite: bool = False) -> int:
    """Écrit un tableau du site dans une feuille (nombres convertis) ; avec unite, la dernière colonne est l'unité. Renvoie la ligne libre suivante."""
    from openpyxl.styles import Font, PatternFill

    ws.cell(ligne, 1, titre).font = Font(bold=True, size=12)
    ligne += 1
    for j, e in enumerate(entetes + (["Unité"] if unite else []), start=1):
        c = ws.cell(ligne, j, projet_io._neutre(str(e)))
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="305496")
    for l in lignes:
        ligne += 1
        for j, v in enumerate(l, start=1):
            if unite and j == len(l):
                valeur, u = _valeurUnite(v)
                ws.cell(ligne, j, valeur)
                ws.cell(ligne, j + 1, u)
            else:
                ws.cell(ligne, j, _valeurUnite(v)[0] if j > 1 else projet_io._neutre(str(v)))
    return ligne + 2


@_traduireArithmetique
def exporterExcel(texte: str) -> str:
    """Classeur Excel de l'étude (JSON {"base64"} ou {"erreur"}) : la feuille « Chaîne » refait le calcul avec des formules
    et le compare au site ; les autres feuilles gardent toutes les valeurs calculées par le site (verdicts, parts,
    Monte-Carlo, inertiel, sensibilité). Demande openpyxl, chargé par la page au premier export."""
    import base64
    import io

    try:
        from openpyxl import load_workbook
        from openpyxl.styles import Font

        from chainecotes.services.feuille_chaine import exporterFeuilleChaine

        probleme = _nettoyer(json.loads(texte), garderCartouche=True)
        bundle = calculerChaine(probleme, n=N_TIRAGES)
        wb = load_workbook(io.BytesIO(exporterFeuilleChaine(probleme, bundle)))
        r, st, sens = _resultats(bundle), _statistiques(bundle), _sensibilite(bundle)

        ws = wb.create_sheet("Résultats du site", 1)
        ws["A1"] = "Valeurs calculées par le site (à comparer à la feuille « Chaîne »)"
        ws["A1"].font = Font(bold=True, size=14)
        ligne = _feuille(ws, 3, "Grandeurs", ["Grandeur", "Valeur"], r["metriques"], unite=True)
        ligne = _feuille(ws, ligne, "Verdict selon la méthode", r["verdicts"]["entetes"], r["verdicts"]["lignes"])
        ligne = _feuille(ws, ligne, "Maillons : écarts, tolérances et parts", r["maillons"]["entetes"], r["maillons"]["lignes"])
        if r["capabilite"]:
            ligne = _feuille(ws, ligne, "Capabilité des maillons", r["capabilite"]["entetes"], r["capabilite"]["lignes"])
        ws.cell(ligne, 1, r["limites"])
        ws.cell(ligne + 1, 1, r["legendeMaillons"])

        ws2 = wb.create_sheet("Statistiques du site", 2)
        ligne = 1
        if st["monteCarlo"]:
            mc = st["monteCarlo"]
            ws2.cell(ligne, 1, mc["texte"])
            ligne = _feuille(ws2, ligne + 1, "Monte-Carlo", mc["table"]["entetes"], mc["table"]["lignes"])
        ine = st["inertiel"]
        ligne = _feuille(ws2, ligne, "Tolérancement inertiel (Pillet)", ["Grandeur", "Valeur"], ine["metriques"], unite=True)
        if ine["table"]:
            ligne = _feuille(ws2, ligne, "Inertie par maillon", ine["table"]["entetes"], ine["table"]["lignes"])
        elif ine["info"]:
            ws2.cell(ligne, 1, ine["info"])
        if sens["table"]:
            _feuille(wb.create_sheet("Sensibilité du site", 3), 1, "Sensibilité : indices de Sobol et gain si un maillon est resserré",
                     sens["table"]["entetes"], sens["table"]["lignes"])
        for feuille in (ws, ws2):
            feuille.column_dimensions["A"].width = 44
            for col in "BCDEFGH":
                feuille.column_dimensions[col].width = 20
        tampon = io.BytesIO()
        wb.save(tampon)
        return json.dumps({"base64": base64.b64encode(tampon.getvalue()).decode("ascii")})
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})
