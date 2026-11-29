"""Pont entre la page web (JavaScript) et le calcul Python de l'application : entrées et sorties en JSON.

Le navigateur appelle ces fonctions par Pyodide ; elles servent aussi aux essais en Python ordinaire (essai_pont.py).
Rien n'est calculé en JavaScript : la page ne fait qu'afficher ce que ce module renvoie.
"""

import functools
import json
import math
import re
from datetime import datetime

from chainecotes.core import ajustement as ajust
from chainecotes.core import cout as cout_mod
from chainecotes.core.chaine import capabilitesMaillons, libelleVerdict
from chainecotes.core.donnees import chargerJson
from chainecotes.core.construction import construireChaines, exempleAssistant, lireSaisie, surfaces
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.formules import texVersHtml
from chainecotes.core.inertiel import analyseInertielle, verdictBender
from chainecotes.core.iso286 import (
    COTES_USUELLES,
    LETTRES_ALESAGE,
    LETTRES_ARBRE,
    QUALITES,
    USAGE_QUALITE,
    libellesPlages,
    lireDesignation,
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
from chainecotes.core.nombres import fr, ppmLisible
from chainecotes.core.sensibilite import gainSiResserre, indicesSensibilite
from chainecotes.plots import graphiques
from chainecotes.plots._common import intervalle
from chainecotes.plots.ajustement import figureZones
from chainecotes.plots.assistant import figureConstruction
from chainecotes.plots.materiaux import figureDilatation
from chainecotes.plots.optimisation import figureCoutsMaillons, figureITAvantApres, figureScenarios
from chainecotes.plots.schema import figureSchema
from chainecotes.plots.comparatif import figuresComparatif
from chainecotes.plots.mecanisme import figureCpkMecanisme
from chainecotes.services import comparatif
from chainecotes.services import mecanisme as meca
from chainecotes.services import procedes_atelier, projet_io
from chainecotes.services import repartition as rep
from chainecotes.services.cartouche import CHAMPS as CHAMPS_CARTOUCHE
from chainecotes.services.cartouche import STATUTS, empreinte
from chainecotes.services.scenarios import comparerScenarios
from chainecotes.services.calcul import apercuChaine, calculerChaine
from chainecotes.services.conclusion import conclusionEtude
from chainecotes.services.controles import controlerProbleme
from chainecotes.services.exemples import chargerExemple, lignesMaillons, listeExemples, texteCondition
from chainecotes.services.explications import explicationsCalcul

N_TIRAGES = 100_000  # plus léger que le bureau (200 000) : la page tourne sur le processeur du visiteur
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


class _ProblemeRefuse(dict):
    """Problème refusé par le plafond, que le calcul des services copie (deepcopy) avant de le calculer : la copie relève
    alors l'erreur, et la colonne ou la chaîne est signalée en erreur sans empêcher les autres de se calculer."""

    def __init__(self, probleme: dict, erreur: ErreurChaine):
        super().__init__(probleme)
        self._erreur = erreur

    def __deepcopy__(self, memo):
        raise self._erreur


def _nettoyer(p: dict, garderCartouche: bool = False, controler: bool = True) -> dict:
    """Cases vides de la page (texte vide) → None pour la condition et les réglages, champ absent pour un maillon.

    Refuse (ErreurChaine) un nombre dont la valeur absolue dépasse PLAFOND, sauf si controler est faux.
    """
    sortie = {
        "condition": {k: (None if _vide(v) else v) for k, v in p.get("condition", {}).items()},
        "reglages": {k: (None if _vide(v) else v) for k, v in p.get("reglages", {}).items()},
        "maillons": [{k: v for k, v in m.items() if not _vide(v)} for m in p.get("maillons", [])],
    }
    if garderCartouche and p.get("cartouche"):
        sortie["cartouche"] = p["cartouche"]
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


def _figure(ident: str, titre: str, fig, legende: str) -> dict:
    return {"id": ident, "titre": titre, "legende": legende, "fig": json.loads(fig.to_json())}


def _table(entetes: list[str], lignes: list[list], classes: list[str] | None = None) -> dict:
    """Tableau pour la page : en-têtes, lignes de textes, et si besoin une classe de couleur par ligne."""
    return {"entetes": entetes, "lignes": [[str(c) for c in ligne] for ligne in lignes], "classes": classes}


def apercu(texte: str) -> str:
    """Aperçu pendant la saisie : schéma de la chaîne, pire des cas et contrôles de cohérence (sans Monte-Carlo).

    Sortie JSON : fig, legende (schéma), erreur (texte ou null), pireCas (niveau, texte, ou null) et controles
    (liste de niveau, maillon, message).
    """
    probleme = _nettoyer(json.loads(texte), controler=False)
    try:
        _controlerPlafond(probleme)
    except ErreurChaine as e:
        return _apercuRefuse(e.message)
    try:
        return _apercu(probleme)
    except (ArithmeticError, ValueError) as e:
        phrase = _phraseArithmetique(e)
        if phrase is None:
            raise
        return _apercuRefuse(phrase)


def _apercuRefuse(message: str) -> str:
    """Aperçu d'une saisie refusée (nombre trop grand, erreur arithmétique) : schéma vide et message, sans calcul."""
    fig, legende = figureSchema({"condition": {}, "reglages": {}, "maillons": []}, {"erreur": message})
    return json.dumps({"fig": json.loads(fig.to_json()), "legende": legende, "erreur": message, "pireCas": None, "controles": []})


def _apercu(probleme: dict) -> str:
    ap = apercuChaine(probleme)
    fig, legende = figureSchema(probleme, ap)
    pire = None
    if "erreur" not in ap:
        c, p = ap["res"]["condition"], ap["verdicts"]["pireCas"]
        verdict = libelleVerdict(p["ok"], c)
        pire = {
            "niveau": CLASSE[verdict],
            "texte": f"Pire des cas : {verdict.lower()}. Jeu de {fr(p['min'])} à {fr(p['max'])} mm, "
            f"limites exigées {intervalle(c['jmin'], c['jmax'])} mm.",
        }
    return json.dumps(
        {
            "fig": json.loads(fig.to_json()),
            "legende": legende,
            "erreur": ap.get("erreur"),
            "pireCas": pire,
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
    if mc is None:
        ppmMc = "—"
    else:
        ppmMc = f"< {fr(mc['resolutionPpm'], '.3g')} ppm" if mc["nHors"] == 0 else ppmLisible(mc['ppm'])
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
    lignes = [[nom, fr(p["min"]), fr(p["max"]), libelleVerdict(p["ok"], c)] for nom, p in plages]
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
        ppmMc = f"< {fr(mc['resolutionPpm'], '.3g')} ppm" if mc["nHors"] == 0 else ppmLisible(mc['ppm'])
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
             "IT égal au pire des cas (mm)"],
            [[x["nom"], fr(x["sigma"]), fr(x["ecart"]), fr(x["inertie"]), fr(x["itInertiel"]), fr(x["itPireCas"])]
             for x in r["liens"]],
        )
    else:
        inertiel["info"] = "Le tolérancement inertiel demande les deux limites Jmin et Jmax de la cote condition."
    sortie["inertiel"] = inertiel
    return sortie


def _sensibilite(bundle: dict) -> dict:
    """Indices de Sobol (figure et tableau) et gain si un seul maillon est resserré à 50 % de son IT."""
    res = bundle["res"]
    fig, legende = graphiques.figureSensibilite(bundle)
    sortie = {"figure": _figure("sensibilite", "Sensibilité", fig, legende), "table": None}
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
    """Calcul complet d'un problème (JSON) : verdict, conseil, tableaux, figures Plotly (JSON), explications.

    Sortie JSON : {"erreur": message} si la saisie est invalide, sinon niveau, titre, conseil, details,
    avertissements, resultats, statistiques, figuresStatistiques, figuresGraphiques, sensibilite, explications.
    """
    try:
        probleme = _nettoyer(json.loads(texte))
        ap = apercuChaine(probleme)
        if "erreur" in ap:
            return json.dumps({"erreur": ap["erreur"]})
        bundle = calculerChaine(probleme, n=N_TIRAGES)
        _dernier.update(cle=texte, bundle=bundle)
        conclusion = conclusionEtude(bundle)
        graphiquesVoulus = [
            ("comparaison", "Comparaison des méthodes", graphiques.figureComparaison),
            ("pareto", "Pareto", graphiques.figurePareto),
        ]
        if bundle["res"]["thermique_actif"]:
            graphiquesVoulus.append(("thermique", "Effet thermique", graphiques.figureEffetThermique))
        if bundle["jeuT"] is not None:
            graphiquesVoulus.append(("temperature", "Jeu selon la température", graphiques.figureJeuTemperature))
        statistiquesVoulues = [
            ("montecarlo", "Monte-Carlo", graphiques.figureMonteCarlo),
            ("distribution", "Distribution", graphiques.figureDistribution),
            ("risque", "Risque selon le Cp", graphiques.figureRisqueCp),
        ]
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
                "figuresStatistiques": [_figure(i, t, *f(bundle)) for i, t, f in statistiquesVoulues],
                "figuresGraphiques": [_figure(i, t, *f(bundle)) for i, t, f in graphiquesVoulus],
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
    return json.dumps({"fig": json.loads(fig.to_json()), "legende": legende})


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
    """Lit une désignation (« 50 H7 ») : valeur de l'application MATLAB et valeur normalisée ISO 286-1 (JSON)."""
    try:
        matlab, norme = lireDesignation(texte, arrondiJs=False), lireDesignation(texte, arrondiJs=True)
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    if (matlab["es"], matlab["ei"]) == (norme["es"], norme["ei"]):
        titre = f"{matlab['designation']} : valeur normalisée, identique à l'application MATLAB"
        return json.dumps({"avertissement": "", "valeurs": [_ecarts(matlab, titre)]})
    return json.dumps(
        {
            "avertissement": matlab["avertissement"],
            "valeurs": [
                _ecarts(matlab, "Valeur de l'application MATLAB (utilisée par le calcul de la chaîne)"),
                _ecarts(norme, "Valeur normalisée ISO 286-1"),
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
            "fig": json.loads(fig.to_json()),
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
            "fig": json.loads(fig.to_json()),
            "legende": legende,
        },
        allow_nan=False,
    )


# ---------- répartition des tolérances ----------


def procedes() -> str:
    """Procédés de fabrication et leurs valeurs indicatives (c, n, qualités IT), en JSON ; avis de fiabilité."""
    return json.dumps({"procedes": cout_mod.listeProcedes(), "fiabilite": cout_mod.fiabiliteProcedes()})


@_traduireArithmetique
def repartir(texte: str, methode: str, critere: str, figes: str = "[]", reglage: int = 0, procedesMaillons: str = "[]",
             atelier: str = "{}", arrondi: bool = False) -> str:
    """Répartit les tolérances de la chaîne pour tenir [Jmin ; Jmax] (JSON, voir services/repartition.py).

    Entrées : texte (problème), methode, critere, figes (indices des maillons gardés), reglage (indice du maillon de
    réglage), procedesMaillons (procédé de chaque maillon, « cout_minimal »), atelier (valeurs de l'atelier), arrondi.
    Sortie JSON : {"erreur"} ou message, tenue, schéma après répartition, valeurs clés, tableau, figures, explication,
    procédés utilisés, et ecarts (ES / EI à écrire dans l'étude pour « Appliquer »).
    """
    try:
        probleme = _nettoyer(json.loads(texte))
        garde = rep.repartir(probleme, methode, critere, json.loads(figes), int(reglage), json.loads(procedesMaillons),
                             json.loads(atelier), bool(arrondi))
        sortie, itAvant = garde["sortie"], garde["itAvant"]
        apres = rep.problemeRepartition(garde)
        schema, legendeSchema = figureSchema(apres, apercuChaine(apres))
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError, IndexError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})
    lignes, info = sortie["maillons"], sortie.get("cout")
    nomReglage = lignes[sortie["reglage"]]["nom"]
    valeurs = [["Budget Jmax − Jmin", f"{fr(sortie['budget'])} mm"]]
    if sortie["qualite"] is not None:
        valeurs.append(["Qualité ISO retenue", f"IT{sortie['qualite']}"])
    valeurs.append([f"Décalage de « {nomReglage} »", f"{fr(sortie['decalage'] * 1000, '+.1f')} µm"])
    colonnes = rep.colonnesRepartition(garde)
    formats = {"Cote (mm)": ".3f", "IT avant (mm)": ".4f", "IT après (mm)": ".4f", "ES (mm)": "+.4f", "EI (mm)": "+.4f",
               "Coût avant": ".3f", "Coût après": ".3f"}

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
    pr = rep.tableProcedes(garde["specs"]) if info else None
    return json.dumps(
        {
            "tenue": bool(sortie["tenue"]), "message": sortie["message"],
            "schema": {"fig": json.loads(schema.to_json()), "legende": legendeSchema},
            "valeurs": valeurs, "metriquesCout": metriquesCout, "tableau": tableau, "figures": figures,
            "explication": [{"texte": b["texte"], "formules": [texVersHtml(f) for f in b["formules"]]} for b in rep.explicationRepartition(sortie)],
            "procedes": None if pr is None else {
                "legende": pr["legende"], "avertissement": pr["avertissement"],
                "tableau": _table(list(pr["lignes"][0]), [[fr(v, "g") if isinstance(v, float) else v for v in x.values()] for x in pr["lignes"]]),
            },
            "ecarts": [{"es": m["es"], "ei": m["ei"]} for m in lignes],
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

    def f(v):
        return "—" if v is None else fr(v, ".4f")

    libelles = {"jeuMini": "Jeu mini (mm)", "jeuMaxi": "Jeu maxi (mm)", "cpk": "Cpk", "ppm": "ppm"}
    fig, legende = figureScenarios(cmp["maillons"], "A (étude en cours)", nomB)
    return json.dumps(
        {
            "phrases": cmp["phrases"], "identiques": cmp["identiques"],
            "grandeurs": _table(["Grandeur", "A", "B", "Écart B − A"], [[lib, f(cmp[k]["a"]), f(cmp[k]["b"]), f(cmp[k]["delta"])] for k, lib in libelles.items()]),
            "maillons": _table(["Maillon", "Statut", "IT A (mm)", "IT B (mm)", "Écart (mm)"],
                               [[m["nom"], m["statut"], f(m["itA"]), f(m["itB"]), f(m["delta"])] for m in cmp["maillons"]]),
            "fig": json.loads(fig.to_json()), "legende": legende,
        },
        allow_nan=False,
    )


# ---------- mécanisme (plusieurs chaînes) ----------

CLASSE_VERDICT = {"conforme au pire des cas": "succes", "conforme en statistique seulement": "avertissement",
                  "non conforme": "erreur", "erreur de calcul": "info"}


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
            "fig": json.loads(fig.to_json()), "legende": legende, "csv": csv,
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
        r["figures"] = [{**f, "fig": json.loads(f["fig"].to_json())} for f in figuresComparatif(r)]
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


@_traduireArithmetique
def dossier(texte: str) -> str:
    """Dossier de validation : contrôles refaits sans le solveur et bilan (JSON, voir validation.py).

    « contenus » donne pour « resume » et « complet » (services/dossier_formats.py) l'aperçu (fragment HTML), la page
    HTML à télécharger et le texte. La page HTML complète est celle de validation.py, avec ses graphiques interactifs
    (Plotly) : le navigateur n'a pas de moteur d'images pour les PNG du bureau.
    """
    from chainecotes.services import dossier_formats as formats
    from chainecotes.services.graphiques_dossier import graphiquesDossier  # kaleido n'est pas demandé (avecImages=False)
    from chainecotes.services.validation import dossierValidation

    try:
        probleme = _nettoyer(json.loads(texte), garderCartouche=True)
        bundle = calculerChaine(probleme)
        d = dossierValidation(probleme, bundle, graphiquesDossier(bundle, avecImages=False))
        date = datetime.now().strftime("%d/%m/%Y %H:%M")
        structures = {c: formats.structureDossier(probleme, bundle, c, d, date) for c, _ in formats.CONTENUS}
        contenus = {
            c: {"apercu": formats.enHtml(s), "texte": formats.enTexte(s), "html": d["html"] if c == "complet" else formats.pageHtml(s)}
            for c, s in structures.items()
        }
    except ErreurChaine as e:
        return json.dumps({"erreur": e.message})
    except (ValueError, TypeError, KeyError) as e:
        return json.dumps({"erreur": _messageSaisie(e)})
    _dossierGarde.update(cle=texte, structures=structures)
    ecarts = [{"nom": c["nom"], "attendu": fr(c["attendu"], ".6g"), "obtenu": fr(c["obtenu"], ".6g")} for c in d["controles"] if c["statut"] != "OK"]
    return json.dumps({"contenus": contenus, "nOk": d["nOk"], "nTotal": d["nTotal"], "bilan": d["bilan"], "ecarts": ecarts}, allow_nan=False)


@_traduireArithmetique
def dossierFichier(texte: str, contenu: str, genre: str) -> str:
    """Dossier Word (genre « docx ») ou Excel (« xlsx ») en JSON {"base64"} ou {"erreur"}.

    texte : le problème donné à dossier() ; son résultat est repris s'il est encore là, sinon refait. La page charge
    python-docx ou openpyxl avant le premier appel.
    """
    import base64

    from chainecotes.services import dossier_formats as formats

    if _dossierGarde["cle"] != texte:
        refait = json.loads(dossier(texte))
        if "erreur" in refait:
            return json.dumps(refait)
    ecrire = {"docx": formats.enWord, "xlsx": formats.enExcel}[genre]
    octets = ecrire(_dossierGarde["structures"][contenu])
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
    à envoyer vers la page Analyser, manquants (tolérances absentes).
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
            "fig": json.loads(fig.to_json()), "legende": legende,
            "maillons": chaine["maillons"], "condition": {"nom": nom or "Jeu J", "jmin": jmin, "jmax": jmax},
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
    """Texte du fichier d'étude (même format que le bureau) ; JSON {"contenu"} ou {"erreur"} si la saisie est invalide."""
    try:
        probleme = _nettoyer(json.loads(texteProbleme), garderCartouche=True)
        contenu = projet_io.exporterProjet(probleme, json.loads(texteRevisions))
        projet_io.importerProjet(contenu)  # le fichier doit se rouvrir : mêmes contrôles qu'à l'ouverture
        return json.dumps({"contenu": contenu})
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
