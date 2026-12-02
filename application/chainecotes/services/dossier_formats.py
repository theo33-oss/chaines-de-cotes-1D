"""Dossier de validation en texte, Word, Excel et HTML : « résumé court » ou « dossier complet ».

Une seule structure neutre (titre, sections, paragraphes, listes, tableaux) est construite par structureDossier, puis
écrite dans chaque format : les quatre disent la même chose. Aucun calcul nouveau : les valeurs viennent de
calculerChaine, de dossierValidation, du cartouche et de la conclusion. python-docx et openpyxl ne sont importés qu'au
moment d'écrire le fichier (le site les charge à la première utilisation). Ce module n'importe ni streamlit ni plotly.
"""

import html
import io
import math
import re
import textwrap
from dataclasses import dataclass
from datetime import datetime

from chainecotes.core.chaine import TOL_COMPARAISON, capabilitesMaillons, estVide, libelleVerdict
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.inertiel import verdictBender
from chainecotes.core.nombres import fr, ppmLisible, ppmSimule
from chainecotes.core.sensibilite import gainSiResserre, indicesSensibilite
from chainecotes.services.cartouche import REVISIONS, lignesCartouche, revisions
from chainecotes.services.conclusion import conclusionEtude
from chainecotes.services.projet_io import _neutre
from chainecotes.services.validation import dossierValidation
from chainecotes.services.validation_html import HYPOTHESES, OK, SECTIONS, colonnesSaisie

CONTENUS = (("resume", "Résumé court"), ("complet", "Dossier complet"))
MISES = ("standard", "revue")
IDS_SECTIONS = (
    "cartouche",
    "saisie",
    "cote_condition",
    "maillons",
    "resultats",
    "sensibilite",
    "conclusion",
    "hypotheses",
    "controles",
    "bilan",
    "avertissements",
)
LOGO_TAILLE_MAX = 200 * 1024  # octets
_ENTETES_LOGO = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")  # PNG, JPEG
NIVEAUX = {"Conforme": "succes", "Non conforme": "erreur", "Sans limite": "info", OK: "succes", "ÉCART": "erreur"}
_INTERDITS = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")  # refusés par Word et Excel
_FORMATS_EXCEL = {
    ".1f": "0.0",
    ".2f": "0.00",
    ".4f": "0.0000",
    ".5f": "0.00000",
    "+.4f": "+0.0000;-0.0000;0.0000",
    ".3g": "0.000",
    ".2g": "0.0E+00",
}


@dataclass(frozen=True)
class Nombre:
    """Case numérique : écrite à la française dans les textes (format « fmt », ou « ppm »), en nombre dans Excel."""

    valeur: float
    fmt: str = ".4f"

    def __str__(self) -> str:
        return ppmLisible(self.valeur, unite=False) if self.fmt == "ppm" else fr(self.valeur, self.fmt)


# ---------------------------------------------------------------- structure neutre


def _texte(texte: str) -> dict:
    return {"type": "texte", "texte": texte}


def _verdict(texte: str, niveau: str) -> dict:
    return {"type": "verdict", "texte": texte, "niveau": niveau}


def _liste(elements, titre: str = "") -> dict:
    return {"type": "liste", "titre": titre, "elements": list(elements)}


def _tableau(entetes, lignes, titre: str = "") -> dict:
    return {"type": "tableau", "titre": titre, "entetes": list(entetes), "lignes": [list(x) for x in lignes]}


def _propre(x):
    """Retire de toute la structure les caractères de contrôle qu'un fichier Word ou Excel ne peut pas contenir."""
    if isinstance(x, str):
        return _INTERDITS.sub("", x)
    if isinstance(x, list):
        return [_propre(v) for v in x]
    if isinstance(x, dict):
        return {c: _propre(v) for c, v in x.items()}
    return x


def _saisi(v):
    """Valeur telle que saisie : nombre, texte, ou case vide."""
    if estVide(v):
        return ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return Nombre(float(v), ".10g")
    return str(v)


def _limite(v, fmt: str = ".4f"):
    return "aucune" if estVide(v) or not math.isfinite(float(v)) else Nombre(float(v), fmt)


def _sectionCartouche(probleme: dict) -> list[dict]:
    blocs = []
    lignes, historique = lignesCartouche(probleme), revisions(probleme)
    if lignes:
        blocs.append(_tableau(["Rubrique", "Valeur"], lignes))
    if historique:
        cases = [[r[c] for c, _ in REVISIONS] for r in historique]
        blocs.append(_tableau([t for _, t in REVISIONS], cases, "Historique des révisions"))
    return [{"id": "cartouche", "titre": "Cartouche", "blocs": blocs}] if blocs else []


def _blocsCondition(bundle: dict) -> list[dict]:
    res = bundle["res"]
    c, k = res["condition"], res["k_sigma"]
    blocs = [
        _tableau(
            ["Cote condition", "J min (mm)", "J max (mm)", "Statistique"],
            [[c["nom"], _limite(c["jmin"]), _limite(c["jmax"]), f"± {fr(k, 'g')} σ"]],
        )
    ]
    notes = []
    if res["thermique_actif"]:
        notes.append(f"Dilatation thermique prise en compte (température de référence {fr(res['Tref'], 'g')} °C).")
    if res["decentrage"] > 0:
        notes.append(f"Décentrage du procédé : {fr(res['decentrage'], 'g')} σ_J.")
    if any(x["mesure"] for x in capabilitesMaillons(res)):
        notes.append("Mesures de l'atelier prises en compte.")
    return blocs + [_texte(x) for x in notes]


def _blocMaillons(bundle: dict) -> dict:
    """Maillons du résumé : écarts retenus par le calcul (désignation ISO 286 déjà convertie)."""
    res = bundle["res"]
    libre = any(m["facteur"] != 1 or m["angle"] != 0 for m in res["maillons"])
    lignes = []
    for i, m in enumerate(res["maillons"]):
        ligne = [
            res["Nom"][i],
            "−" if str(m["sens"]) in ("-", "−") else str(m["sens"]),
            Nombre(float(res["Cote"][i])),
            m["iso"] or "—",
            Nombre(float(res["ES"][i])),
            Nombre(float(res["EI"][i])),
            Nombre(float(res["IT"][i])),
            res["loi"][i],
        ]
        if libre:
            ligne += [Nombre(float(m["facteur"]), "g"), Nombre(float(m["angle"]), "g")]
        lignes.append(ligne)
    entetes = ["Maillon", "Sens", "Cote (mm)", "ISO 286", "ES (mm)", "EI (mm)", "IT (mm)", "Loi"]
    return _tableau(entetes + (["Facteur", "Angle (°)"] if libre else []), lignes)


def _blocsResultats(bundle: dict, complet: bool) -> list[dict]:
    res, v, mc = bundle["res"], bundle["verdicts"], bundle["mc"]
    c, k = res["condition"], res["k_sigma"]
    limites = math.isfinite(c["jmin"]) or math.isfinite(c["jmax"])
    plages = [("Pire des cas", v["pireCas"]), (f"Statistique ± {fr(k, 'g')} σ", v["rssK"])]
    if res["decalage"] != 0:
        plages.append((f"Statistique ± {fr(k, 'g')} σ (moyenne du procédé)", v["rssProc"]))
    if complet:
        plages += [("Statistique ± 6 σ", v["rss6"]), ("Statistique majorée (Bender, × 1,5)", verdictBender(res))]
    if mc is not None:
        bas, haut = mc["quantiles"]["bas"], mc["quantiles"]["haut"]
        ok = bas >= c["jmin"] - TOL_COMPARAISON and haut <= c["jmax"] + TOL_COMPARAISON
        plages.append(("Monte-Carlo 0,135 – 99,865 %", {"min": bas, "max": haut, "ok": ok}))
    methodes = _tableau(
        ["Méthode", "Jeu mini (mm)", "Jeu maxi (mm)", "Verdict"],
        [[nom, Nombre(float(p["min"])), Nombre(float(p["max"])), libelleVerdict(p["ok"], c)] for nom, p in plages],
    )
    g = [["Jeu nominal", Nombre(float(res["CF_nom"])), "mm"], ["Jeu moyen", Nombre(float(res["CF_moy"])), "mm"]]
    g.append(["Écart-type σ", Nombre(float(res["CF_sigma"]), ".5f"), "mm"])
    if res["thermique_actif"]:
        g.append(["Décalage thermique", Nombre(float(res["dJ_th"]), "+.4f"), "mm"])
    for nom, cle in (("Cp", "cp"), ("Cpk", "cpk")):
        if math.isfinite(v[cle]):
            g.append([nom, Nombre(float(v[cle]), ".3g"), ""])
    exact = bundle.get("ppmExact")
    if limites and math.isfinite(v["ppm"]):
        g.append(["Hors tolérance (formule normale)", Nombre(float(v["ppm"]), "ppm"), "ppm"])
    if limites and exact is not None and math.isfinite(exact):
        g.append(["Hors tolérance (lois des maillons)", Nombre(float(exact), "ppm"), "ppm"])
    if mc is not None:
        g.append(["Monte-Carlo : tirages", Nombre(float(mc["n"]), ".10g"), f"graine {mc['graine']}"])
        g.append(["Monte-Carlo : moyenne", Nombre(float(mc["moyenne"]), ".5f"), "mm"])
        g.append(["Monte-Carlo : écart-type", Nombre(float(mc["ecartType"]), ".5f"), "mm"])
        if limites:
            if mc["nHors"] == 0:  # la borne s'écrit en toutes lettres, unité comprise
                g.append(["Monte-Carlo : hors tolérance", ppmSimule(mc), ""])
            else:
                g.append(["Monte-Carlo : hors tolérance", Nombre(float(mc["ppm"]), "ppm"), "ppm"])
    return [methodes, _tableau(["Grandeur", "Valeur", "Unité"], g)]


def _blocsParts(bundle: dict) -> list[dict]:
    """Dossier complet : écarts et parts de chaque maillon, puis sa capabilité si des mesures existent."""
    res = bundle["res"]
    lignes = [
        [
            res["Nom"][i],
            *(Nombre(float(res[cle][i])) for cle in ("ES", "EI", "IT", "C_moy")),
            Nombre(1e6 * float(res["alpha"][i]), ".2f"),
            Nombre(float(x["partPireCas"]), ".1f"),
            Nombre(float(x["partVariance"]), ".1f"),
        ]
        for i, x in enumerate(bundle["contributions"])
    ]
    entetes = ["Maillon", "ES (mm)", "EI (mm)", "IT (mm)", "C moy (mm)", "α (1e-6/K)"]
    entetes += ["Part pire cas (%)", "Part statistique (%)"]
    blocs = [_tableau(entetes, lignes, "Maillons : écarts retenus et parts")]
    capacites = capabilitesMaillons(res)
    if any(x["mesure"] for x in capacites):
        blocs.append(
            _tableau(
                ["Maillon", "Origine", "Moyenne (mm)", "σ (mm)", "Cp", "Cpk"],
                [
                    [
                        x["nom"],
                        "Mesures de l'atelier" if x["mesure"] else "Modèle de la loi",
                        Nombre(float(x["moyenne"])),
                        Nombre(float(x["sigma"]), ".5f"),
                        Nombre(float(x["cp"]), ".2f"),
                        Nombre(float(x["cpk"]), ".2f"),
                    ]
                    for x in capacites
                ],
                "Capabilité des maillons",
            )
        )
    return blocs


def _blocsSaisie(probleme: dict) -> list[dict]:
    """Saisie telle quelle : les mêmes rubriques que la section « Saisie du problème » du dossier HTML."""
    c, r = probleme.get("condition") or {}, probleme.get("reglages") or {}
    reglages = [
        ["Procédé garanti à ± k σ", _saisi(r.get("kSigma", 3))],
        ["Température de référence (°C)", _saisi(r.get("tref", 20))],
        ["Mode de température", str(r.get("modeT") or "uniforme")],
        ["Température de service, mode uniforme (°C)", _saisi(r.get("tservice", r.get("tref", 20)))],
        ["Décentrage du procédé (σ_J)", _saisi(r.get("decentrage") or 0)],
        ["Tolérance générale", f"ISO 2768-{r['tolGenerale']}" if r.get("tolGenerale") else "aucune"],
    ]
    maillons = probleme.get("maillons") or []
    colonnes = colonnesSaisie(maillons)
    return [
        _tableau(
            ["Rubrique", "Valeur"],
            [
                ["Nom", str(c.get("nom") or "Jeu J")],
                ["J min (mm)", _limite(c.get("jmin"), ".10g")],
                ["J max (mm)", _limite(c.get("jmax"), ".10g")],
            ],
            "Cote condition",
        ),
        _tableau(["Réglage", "Valeur"], reglages, "Réglages"),
        _tableau([t for _, t in colonnes], [[_saisi(m.get(k)) for k, _ in colonnes] for m in maillons], "Maillons"),
    ]


def _phraseBilan(d: dict) -> dict:
    if d["nTotal"] == 0:
        return _verdict("Aucun contrôle de calcul n'a pu être fait.", "erreur")
    ecarts = d["nTotal"] - d["nOk"]
    suite = f" ; {ecarts} écart(s) à examiner" if ecarts else ""
    return _verdict(f"{d['bilan']}{suite}.", "erreur" if ecarts else "succes")


def _tableauEcarts(d: dict) -> list[dict]:
    ecarts = [c for c in d["controles"] if c["statut"] != OK]
    if not ecarts:
        return []
    return [
        _tableau(
            ["Contrôle", "Méthode", "Attendu", "Obtenu (solveur)", "Statut"],
            [
                [c["nom"], c["methode"], Nombre(c["attendu"], ".10g"), Nombre(c["obtenu"], ".10g"), c["statut"]]
                for c in ecarts
            ],
            "Écarts",
        )
    ]


def _sectionsResume(probleme: dict, bundle: dict, d: dict) -> list[dict]:
    conclusion = conclusionEtude(bundle)
    controles = [_phraseBilan(d), *_tableauEcarts(d)]
    n = len(bundle.get("avertissements") or [])
    if n:
        controles.append(_texte(f"{n} avertissement(s) du calcul : voir le dossier complet."))
    return [
        *_sectionCartouche(probleme),
        {"id": "cote_condition", "titre": "Cote condition", "blocs": _blocsCondition(bundle)},
        {"id": "maillons", "titre": "Maillons", "blocs": [_blocMaillons(bundle)]},
        {"id": "resultats", "titre": "Résultats", "blocs": _blocsResultats(bundle, complet=False)},
        {"id": "conclusion", "titre": "Conclusion", "blocs": [_verdict(conclusion["titre"], conclusion["niveau"])]},
        {"id": "controles", "titre": "Contrôles", "blocs": controles},
    ]


def _sectionsComplet(probleme: dict, bundle: dict, d: dict) -> list[dict]:
    avertissements = bundle.get("avertissements") or []
    conclusion = conclusionEtude(bundle)
    blocsConclusion = [_verdict(conclusion["titre"], conclusion["niveau"])]
    if conclusion["details"]:
        blocsConclusion.append(_liste(conclusion["details"], "Chiffres"))
    conseils = [x for x in conclusion["conseils"] if x not in avertissements]  # les avertissements ont leur section
    if conseils:
        blocsConclusion.append(_liste(conseils, "Conseils"))

    hypotheses = [_liste(HYPOTHESES)]
    hors = [m["nom"] for m in bundle["res"]["maillons"] if m.get("horsDomaine")]
    if hors:
        hypotheses.append(
            _verdict(
                f"Matériau(x) employé(s) hors du domaine de leur courbe de dilatation : {', '.join(hors)} "
                "(voir les avertissements).",
                "avertissement",
            )
        )

    titres = {i: t.split(". ", 1)[1] for i, t in SECTIONS}
    controles = []
    for section in ("main", "montecarlo", "matlab"):
        lignes = [
            [
                c["nom"],
                Nombre(c["attendu"], ".10g"),
                Nombre(c["obtenu"], ".10g"),
                c["unite"],
                Nombre(c["ecart"], ".2g"),
                Nombre(c["tolerance"], ".2g"),
                c["statut"],
            ]
            for c in d["controles"]
            if c["section"] == section
        ]
        if lignes:
            entetes = ["Contrôle", "Attendu", "Obtenu (solveur)", "Unité", "Écart", "Tolérance", "Statut"]
            controles.append(_tableau(entetes, lignes, titres[section]))
        else:
            controles.append(_liste(["Aucun contrôle de ce type pour ce calcul."], titres[section]))

    bilan = [
        _phraseBilan(d),
        *_tableauEcarts(d),
        _texte(
            "Les contrôles sont refaits depuis la saisie, sans le solveur. Tolérance des contrôles déterministes : "
            "10⁻⁹ en relatif plus 10⁻¹² en absolu ; Monte-Carlo : tolérances statistiques. Un contrôle impossible "
            "n'est jamais compté comme concordant."
        ),
    ]
    return [
        *_sectionCartouche(probleme),
        {"id": "saisie", "titre": "Saisie", "blocs": _blocsSaisie(probleme)},
        {
            "id": "resultats",
            "titre": "Résultats",
            "blocs": [*_blocsCondition(bundle), *_blocsResultats(bundle, complet=True), *_blocsParts(bundle)],
        },
        {"id": "conclusion", "titre": "Conclusion", "blocs": blocsConclusion},
        {"id": "hypotheses", "titre": "Hypothèses", "blocs": hypotheses},
        {"id": "controles", "titre": "Contrôles", "blocs": controles},
        {"id": "bilan", "titre": "Bilan", "blocs": bilan},
        {
            "id": "avertissements",
            "titre": "Avertissements",
            "blocs": [_liste(avertissements) if avertissements else _texte("Aucun avertissement pour ce calcul.")],
        },
    ]


def _sectionSensibilite(bundle: dict) -> list[dict]:
    """Section « Sensibilité » : classement des maillons (rang) et effet d'une tolérance divisée par deux."""
    res = bundle["res"]
    try:
        indices, gains = indicesSensibilite(res), gainSiResserre(res, 0.5)
    except (KeyError, TypeError, ValueError, ErreurChaine):
        texte = _texte("Sensibilité non disponible pour ce calcul.")
        return [{"id": "sensibilite", "titre": "Sensibilité", "blocs": [texte]}]
    lignes = [
        [
            str(i["rang"]),
            i["nom"],
            Nombre(100 * i["indice"], ".1f"),
            Nombre(100 * i["partPireCas"], ".1f"),
            Nombre(g["gainSigmaPct"], ".1f"),
            Nombre(g["cpk"], ".2f"),
            Nombre(g["gainCpk"], "+.4f"),
        ]
        for i, g in sorted(zip(indices, gains, strict=True), key=lambda c: c[0]["rang"])
    ]
    entetes = [
        "Rang",
        "Maillon",
        "Part de variance (%)",
        "Part du pire cas (%)",
        "Gain sur σ si IT/2 (%)",
        "Cpk si IT/2",
        "Gain de Cpk",
    ]
    blocs = [
        _texte(
            "Rang 1 = maillon qui contribue le plus à la dispersion. Les dernières colonnes donnent l'effet d'une seule "
            "tolérance divisée par deux, les autres restant inchangées."
        ),
        _tableau(entetes, lignes),
    ]
    return [{"id": "sensibilite", "titre": "Sensibilité", "blocs": blocs}]


def _sectionRevue() -> dict:
    cases = [["Relecteur", ""], ["Date de revue", ""], ["Visa", ""]]
    return {"id": "revue", "titre": "Revue", "blocs": [_tableau(["Rubrique", "Valeur"], cases)]}


def logoValide(logo) -> bytes | None:
    """Logo utilisable (PNG ou JPEG de 200 ko au plus, vérifié sur les octets d'en-tête), sinon None."""
    if not isinstance(logo, (bytes, bytearray)) or not 0 < len(logo) <= LOGO_TAILLE_MAX:
        return None
    octets = bytes(logo)
    return octets if octets.startswith(_ENTETES_LOGO) else None


def structureDossier(
    probleme: dict,
    bundle: dict,
    contenu: str = "resume",
    validation: dict | None = None,
    date: str | None = None,
    options: dict | None = None,
) -> dict:
    """Structure neutre d'un dossier, que enTexte, enHtml, enWord et enExcel mettent en forme.

    Entrées : probleme (dict condition, reglages, maillons, cartouche facultatif), bundle (sortie de calculerChaine),
    contenu (« resume » ou « complet »), validation (sortie de dossierValidation ; calculée si None), date (texte).
    Sortie : dict titre, sousTitre, date, sections (liste de dict titre, blocs). Un bloc a un type : « texte » (texte),
    « verdict » (texte, niveau), « liste » (titre, elements) ou « tableau » (titre, entetes, lignes ; cases en texte
    ou Nombre).
    options (facultatif) : {"sections": liste d'id ou None = toutes, "logo": bytes ou None, "mise": "standard" ou
    "revue"}. Chaque section porte un « id » stable (cartouche, saisie, cote_condition, maillons, resultats,
    sensibilite, conclusion, hypotheses, controles, bilan, avertissements ; « revue » en mise « revue »). La section
    « sensibilite » n'est ajoutée que si elle est demandée dans options["sections"] (après « resultats »). La mise
    « revue » ajoute en tête les champs relecteur, date et visa, sans toucher aux chiffres. Un logo valide (voir
    logoValide) est gardé sous la clé « logo » de la structure, pour enWord ; il n'entre jamais dans le .json d'étude.
    Erreur : ValueError si le contenu, la mise ou un id de section est inconnu.
    """
    libelles = dict(CONTENUS)
    if contenu not in libelles:
        raise ValueError(f"contenu de dossier inconnu : {contenu!r}")
    options = options or {}
    mise = options.get("mise") or "standard"
    if mise not in MISES:
        raise ValueError(f"mise de dossier inconnue : {mise!r}")
    choix = options.get("sections")
    if choix is not None:
        inconnus = [x for x in choix if x not in IDS_SECTIONS]
        if inconnus:
            raise ValueError(f"section de dossier inconnue : {inconnus[0]!r}")
    d = validation if validation is not None else dossierValidation(probleme, bundle)
    sections = (_sectionsResume if contenu == "resume" else _sectionsComplet)(probleme, bundle, d)
    if choix is not None:
        if "sensibilite" in choix:
            place = next((k + 1 for k, x in enumerate(sections) if x["id"] == "resultats"), len(sections))
            sections[place:place] = _sectionSensibilite(bundle)
        sections = [x for x in sections if x["id"] in choix]
    if mise == "revue":
        sections = [_sectionRevue(), *sections]
    structure = {
        "titre": f"Dossier de validation — {bundle['res']['condition']['nom']}",
        "sousTitre": libelles[contenu],
        "date": date or datetime.now().strftime("%d/%m/%Y %H:%M"),
        "sections": sections,
    }
    if mise != "standard":
        structure["mise"] = mise
    structure = _propre(structure)
    logo = logoValide(options.get("logo"))
    if logo is not None:
        structure["logo"] = logo
    return structure


# ---------------------------------------------------------------- texte


def _uneLigne(x) -> str:
    return " ".join(str(x).split())


def _tableauTexte(b: dict) -> list[str]:
    cases = [[_uneLigne(x) for x in ligne] for ligne in [b["entetes"], *b["lignes"]]]
    largeurs = [max(len(ligne[j]) for ligne in cases) for j in range(len(b["entetes"]))]
    droite = [any(isinstance(ligne[j], Nombre) for ligne in b["lignes"]) for j in range(len(b["entetes"]))]

    def ecrire(ligne):
        colonnes = zip(ligne, largeurs, droite, strict=True)
        return "  ".join(x.rjust(n) if d else x.ljust(n) for x, n, d in colonnes).rstrip()

    return [ecrire(cases[0]), "  ".join("-" * n for n in largeurs), *(ecrire(x) for x in cases[1:])]


def enTexte(structure: dict) -> str:
    """Dossier en texte simple (bloc-notes) : tableaux alignés par des espaces, lignes séparées par « \\n »."""
    titre = _uneLigne(structure["titre"])
    lignes = [titre, "=" * len(titre), structure["sousTitre"], f"Date : {structure['date']}"]
    for section in structure["sections"]:
        nom = section["titre"].upper()
        lignes += ["", "", nom, "-" * len(nom)]
        for i, b in enumerate(section["blocs"]):
            if i:
                lignes.append("")
            if b.get("titre"):
                lignes.append(f"{b['titre']} :")
            if b["type"] == "tableau":
                lignes += _tableauTexte(b)
            elif b["type"] == "liste":
                for x in b["elements"]:
                    lignes += textwrap.wrap(_uneLigne(x), 100, initial_indent="- ", subsequent_indent="  ")
            else:
                lignes += textwrap.wrap(_uneLigne(b["texte"]), 100)
    return "\n".join(lignes) + "\n"


# ---------------------------------------------------------------- HTML

_STYLE_PAGE = (
    "body{font:14px/1.45 'Segoe UI',system-ui,sans-serif;color:#1c1330;background:#fff;max-width:60rem;margin:0 auto;"
    "padding:1.5rem 1rem}h1{color:#3d246c;font-size:1.5rem;margin:0}h2{color:#3d246c;font-size:1.1rem;"
    "border-bottom:2px solid #c9c1e0;margin:1.25rem 0 .5rem}h3{font-size:.95rem;margin:.75rem 0 .25rem}"
    ".defile{overflow-x:auto}table{border-collapse:collapse;width:100%;margin:.25rem 0 .75rem;font-size:.9rem}"
    "th,td{border:1px solid #888;padding:.2rem .45rem;text-align:left;vertical-align:top}"
    "th{background:#3d246c;color:#fff}"
    "td.num{text-align:right;white-space:nowrap}.succes{background:#d3f2dc;color:#0b3d1a}"
    ".erreur{background:#ffd3d3;color:#6b0a12}.avertissement{background:#ffe8b8;color:#5a3a00}"
    ".info{background:#e7e3f4;color:#2a1b4a}p.dos-verdict{padding:.5rem .75rem;border-radius:4px;font-weight:600}"
    "@media print{body{padding:0;max-width:none;font-size:11px}.defile{overflow:visible}"
    "tr,p.dos-verdict{break-inside:avoid}h2,h3{break-after:avoid}th,.succes,.erreur,.avertissement,.info"
    "{-webkit-print-color-adjust:exact;print-color-adjust:exact}@page{margin:12mm}}"
)


def _esc(x) -> str:
    return html.escape(str(x), quote=True)


def _tableauHtml(b: dict) -> str:
    colores = {j for j, e in enumerate(b["entetes"]) if e in ("Verdict", "Statut")}
    h = "<table><thead><tr>" + "".join(f"<th>{_esc(e)}</th>" for e in b["entetes"]) + "</tr></thead><tbody>"
    for ligne in b["lignes"]:
        h += "<tr>"
        for j, x in enumerate(ligne):
            if isinstance(x, Nombre) or str(x).startswith("< "):  # « < 5 » : une borne, rangée avec les nombres
                classe = ' class="num"'
            elif j in colores and x in NIVEAUX:
                classe = f' class="verdict {NIVEAUX[x]}"'
            else:
                classe = ""
            h += f"<td{classe}>{_esc(x)}</td>"
        h += "</tr>"
    return f'<div class="dos-tableau">{h}</tbody></table></div>'


def enHtml(structure: dict, niveau: int = 2) -> str:
    """Fragment HTML du dossier (tout texte échappé) : aperçu de la page web. « niveau » : rang du titre principal."""
    t, s, b3 = f"h{niveau}", f"h{niveau + 1}", f"h{niveau + 2}"
    morceaux = [
        f"<{t}>{_esc(structure['titre'])}</{t}>",
        f"<p>{_esc(structure['sousTitre'])}. Date : {_esc(structure['date'])}</p>",
    ]
    for section in structure["sections"]:
        morceaux.append(f"<{s}>{_esc(section['titre'])}</{s}>")
        for b in section["blocs"]:
            if b.get("titre"):
                morceaux.append(f"<{b3}>{_esc(b['titre'])}</{b3}>")
            if b["type"] == "tableau":
                morceaux.append(_tableauHtml(b))
            elif b["type"] == "liste":
                morceaux.append("<ul>" + "".join(f"<li>{_esc(x)}</li>" for x in b["elements"]) + "</ul>")
            elif b["type"] == "verdict":
                morceaux.append(f'<p class="dos-verdict {_esc(b["niveau"])}">{_esc(b["texte"])}</p>')
            else:
                morceaux.append(f"<p>{_esc(b['texte'])}</p>")
    return "".join(morceaux)


def pageHtml(structure: dict) -> str:
    """Page HTML autonome du dossier (sans script ni fichier distant), à ouvrir ou à imprimer en PDF."""
    corps = enHtml(structure, niveau=1).replace('<div class="dos-tableau">', '<div class="defile">')
    return (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{_esc(structure['titre'])}</title><style>{_STYLE_PAGE}</style></head><body>{corps}</body></html>"
    )


# ---------------------------------------------------------------- Word


def _logoEnTete(document, logo: bytes) -> None:
    """Place le logo en en-tête (hauteur 1,2 cm, largeur 6 cm au plus) ; un logo illisible est ignoré."""
    from docx.shared import Cm

    paragraphe = document.sections[0].header.paragraphs[0]
    try:
        image = paragraphe.add_run().add_picture(io.BytesIO(logo), height=Cm(1.2))
        if image.width > Cm(6):
            image.height = int(image.height * Cm(6) / image.width)
            image.width = Cm(6)
    except Exception:  # noqa: BLE001  image que python-docx ne sait pas lire : le dossier sort sans logo
        for r in list(paragraphe.runs):
            r._r.getparent().remove(r._r)


def enWord(structure: dict, logo: bytes | None = None) -> bytes:
    """Dossier Word (.docx), A4, avec python-docx.

    logo (facultatif) : PNG ou JPEG de 200 ko au plus, placé en en-tête ; à défaut, celui de la structure.
    Un logo invalide est ignoré, sans erreur.
    """
    from docx import Document
    from docx.shared import Cm, Pt, RGBColor

    from chainecotes.services.dossier_word import VIOLET
    from chainecotes.services.dossier_word import _tableau as tableauWord

    couleurs = {
        "succes": RGBColor(0x0B, 0x5D, 0x2A),
        "erreur": RGBColor(0x9B, 0x0F, 0x1A),
        "avertissement": RGBColor(0x7A, 0x4E, 0x00),
        "info": VIOLET,
    }
    document = Document()
    page = document.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Cm(1.5)
    largeur = 18.0  # cm utiles
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Arial", Pt(9)
    normal.paragraph_format.space_after = Pt(2)
    for nom, taille, avant in (("Title", 16, 0), ("Heading 1", 12, 8), ("Heading 2", 10, 4)):
        style = document.styles[nom]
        style.font.size, style.font.color.rgb = Pt(taille), VIOLET
        style.paragraph_format.space_before, style.paragraph_format.space_after = Pt(avant), Pt(2)

    logo = logoValide(logo) or logoValide(structure.get("logo"))
    if logo is not None:
        _logoEnTete(document, logo)
    document.add_heading(structure["titre"], level=0)
    document.add_paragraph(f"{structure['sousTitre']}. Date : {structure['date']}")
    for section in structure["sections"]:
        document.add_heading(section["titre"], level=1)
        precedent = None
        for b in section["blocs"]:
            if b.get("titre"):
                document.add_heading(b["titre"], level=2)
            elif precedent == "tableau" and b["type"] == "tableau":
                # sans paragraphe entre eux, Word colle deux tableaux qui se suivent
                document.add_paragraph().paragraph_format.space_after = Pt(0)
            precedent = b["type"]
            if b["type"] == "tableau":
                lignes = [[str(x) for x in ligne] for ligne in b["lignes"]]
                tableauWord(document, b["entetes"], lignes)
                table = document.tables[-1]
                table.autofit = False
                # largeurs selon le contenu, bornées : un long texte passe à la ligne
                # (4 caractères de plus pour les marges : une colonne étroite ne coupe pas son titre)
                colonnes = zip(b["entetes"], *lignes, strict=True)
                poids = [min(max(len(x) for x in colonne), 32) + 4 for colonne in colonnes]
                largeurs = [Cm(largeur * p / sum(poids)) for p in poids]
                for colonne, w in zip(table.columns, largeurs, strict=True):
                    colonne.width = w
                taille = Pt(7 if len(poids) > 8 else 8)
                for ligne in table.rows:
                    for cellule, w in zip(ligne.cells, largeurs, strict=True):
                        cellule.width = w
                        for p in cellule.paragraphs:
                            p.paragraph_format.space_after = Pt(0)
                            for run in p.runs:
                                run.font.size = taille
            elif b["type"] == "liste":
                for x in b["elements"]:
                    document.add_paragraph(x, style="List Bullet")
            else:
                run = document.add_paragraph().add_run(b["texte"])
                if b["type"] == "verdict":
                    run.bold, run.font.color.rgb = True, couleurs.get(b["niveau"], VIOLET)
    tampon = io.BytesIO()
    document.save(tampon)
    return tampon.getvalue()


# ---------------------------------------------------------------- Excel


def _case(ws, ligne: int, colonne: int, x):
    """Écrit une case : un nombre fini reste un nombre ; un texte ne devient jamais une formule."""
    cellule = ws.cell(ligne, colonne)
    if isinstance(x, Nombre):
        if math.isfinite(x.valeur):
            cellule.value = 0.0 if abs(x.valeur) < 1e-12 else x.valeur
            cellule.number_format = _FORMATS_EXCEL.get(x.fmt, "General")
            return cellule
        x = "—" if math.isnan(x.valeur) else ("∞" if x.valeur > 0 else "−∞")
    if x != "":
        cellule.value = _neutre(str(x))
        cellule.data_type = "s"
    return cellule


def enExcel(structure: dict) -> bytes:
    """Classeur Excel (.xlsx) du dossier, avec openpyxl : une feuille par grande section."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    maxi = 45  # largeur de colonne au-delà de laquelle le texte passe à la ligne
    trait = Side(style="thin", color="999999")
    bordure = Border(left=trait, right=trait, top=trait, bottom=trait)
    fonds = {"succes": "D3F2DC", "erreur": "FFD3D3", "avertissement": "FFE8B8", "info": "E7E3F4"}
    classeur = Workbook()
    classeur.remove(classeur.active)
    for rang, section in enumerate(structure["sections"]):
        ws = classeur.create_sheet(section["titre"][:31])
        largeurs: dict[int, int] = {}
        for b in section["blocs"]:
            if b["type"] == "tableau":
                for ligne in [b["entetes"], *b["lignes"]]:
                    for j, x in enumerate(ligne, start=1):
                        largeurs[j] = min(max(largeurs.get(j, 10), len(str(x)) + 3), maxi)
        # un texte occupe, fusionnées, assez de colonnes pour une ligne d'environ 90 caractères
        if not largeurs:
            largeurs[1] = 100
        n, total = 1, largeurs.get(1, 12)
        while total < 90 or n < len(largeurs):
            n += 1
            total += largeurs.setdefault(n, 12)
        for j, w in largeurs.items():
            ws.column_dimensions[get_column_letter(j)].width = w

        def paragraphe(i, x, ws=ws, n=n, total=total):
            cellule = _case(ws, i, 1, x)
            cellule.alignment = Alignment(wrap_text=True, vertical="top")
            if n > 1:
                ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=n)
            ws.row_dimensions[i].height = 15 * max(1, math.ceil(len(str(x)) * 1.1 / total))
            return cellule

        i = 1
        if rang == 0:
            _case(ws, 1, 1, structure["titre"]).font = Font(bold=True, size=14, color="3D246C")
            _case(ws, 2, 1, f"{structure['sousTitre']}. Date : {structure['date']}")
            i = 4
        for b in section["blocs"]:
            if b.get("titre"):
                _case(ws, i, 1, b["titre"]).font = Font(bold=True, size=12, color="3D246C")
                i += 1
            if b["type"] == "tableau":
                for j, e in enumerate(b["entetes"], start=1):
                    c = _case(ws, i, j, e)
                    c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="3D246C")
                    c.alignment, c.border = Alignment(wrap_text=True, vertical="top"), bordure
                for ligne in b["lignes"]:
                    i += 1
                    for j, x in enumerate(ligne, start=1):
                        c = _case(ws, i, j, x)
                        c.alignment, c.border = Alignment(wrap_text=not isinstance(x, Nombre), vertical="top"), bordure
                        if b["entetes"][j - 1] in ("Verdict", "Statut") and x in NIVEAUX:
                            c.fill = PatternFill("solid", fgColor=fonds[NIVEAUX[x]])
                i += 1
            elif b["type"] == "liste":
                for x in b["elements"]:
                    paragraphe(i, f"• {x}")
                    i += 1
            else:
                c = paragraphe(i, b["texte"])
                if b["type"] == "verdict":
                    c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor=fonds.get(b["niveau"], "E7E3F4"))
                i += 1
            i += 1
        ws.page_setup.paperSize, ws.page_setup.orientation = ws.PAPERSIZE_A4, "landscape"
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    tampon = io.BytesIO()
    classeur.save(tampon)
    return tampon.getvalue()
