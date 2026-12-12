"""Problème inverse : répartir les tolérances des maillons pour tenir la cote condition [Jmin ; Jmax].

Absent de l'application MATLAB : ajout du site, construit sur les mêmes conventions que le solveur (sensibilités
a_i = coef du solveur, σ_i = |a_i|·IT_i/(2k) en loi normale, |a_i|·IT_i/√12 en loi uniforme).

Critères :
- « pire_cas »    : Σ |a_i|·IT_i = Jmax − Jmin (garanti à 100 %) ;
- « statistique » : 2·k·σ_J = Jmax − Jmin, avec σ_J = √Σ σ_i² (même k que le procédé garanti).
Méthodes de répartition entre les maillons non figés :
- « egale »           : même IT pour tous ;
- « proportionnelle » : IT proportionnel à l'unité de tolérance ISO i = 0,45·∛D + 0,001·D (µm, D = cote en mm),
  c'est-à-dire une même qualité « continue » pour tous les maillons ;
- « iso »             : même qualité normalisée ISO 286 pour tous, la plus grossière qui tient le critère ;
- « cout_minimal »    : minimise Σ c_i·(IT_i/IT_ref)^(-n_i) (voir cout.py) sous le même critère, avec les bornes
  de qualité de chaque procédé ; sortie supplémentaire « cout » (coût relatif, gains, qualités équivalentes).
En statistique, un maillon à écart type mesuré compte pour |a_i|·σ mesuré, comme dans le solveur (son IT ne change
pas le jeu). « Tenue » reprend les verdicts du calcul : pire des cas avec les cotes moyennes et les moyennes mesurées,
ou ± k σ autour du jeu moyen et de la moyenne du procédé (décentrage compris).
Les maillons figés gardent leurs écarts saisis ; une zone géométrique est toujours figée (pas de cote nominale). Les
écarts des autres maillons sont centrés (± IT/2), puis un ou
plusieurs « absorbeurs » se partagent à parts égales (en effet sur le jeu) le décalage qui amène le jeu moyen au milieu
de [Jmin ; Jmax] : un maillon de réglage décale ses écarts (la cote nominale reste), un maillon modifiable décale sa
cote nominale (ses écarts restent ± IT/2).
"""

import math
import re

import numpy as np

from chainecotes.core import cout as cout_mod
from chainecotes.core import iso286
from chainecotes.core.chaine import coefficientSigma, solveurChaine, verdicts
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.nombres import fr

METHODES = ("egale", "proportionnelle", "iso", "cout_minimal")
CRITERES = ("pire_cas", "statistique")
_ID = "Chaine:Inverse:"

# Seuils de l'avertissement « décalage important » : le maillon de réglage est décalé pour amener le jeu moyen au milieu
# de [Jmin ; Jmax]. Un petit décalage est un simple centrage ; un grand décalage cache souvent une erreur de saisie (sens
# +/− inversé, cote nominale fausse) et rend le verdict « conforme » trompeur. L'avertissement est levé dès que l'un
# des trois critères est vrai :
#   1. |décalage| dépasse l'IT alloué au maillon de réglage ;
#   2. |décalage| dépasse cette fraction de sa cote nominale ;
#   3. le jeu nominal (avant décalage) est hors de [Jmin ; Jmax] de plus que le budget (Jmax − Jmin).
DECALAGE_FRACTION_COTE = 0.05
DECALAGE_SORTIE_BUDGET = 1.0  # critère 3 : écart tolérable hors de l'intervalle, en multiples du budget


def uniteTolerance(d: float) -> float:
    """Unité de tolérance ISO i = 0,45·∛D + 0,001·D.

    Entrée : D (mm, > 0). Sortie : i (µm).
    """
    return 0.45 * d ** (1 / 3) + 0.001 * d


def avertissementDecalage(
    nom: str, cote: float, it: float, decalage: float, jeuNominal: float, jmin: float, jmax: float, partage: int = 1
) -> tuple[bool, str | None]:
    """Dit si le décalage du maillon de réglage est suspect et, si oui, l'écrit en français.

    Entrées : nom, cote (mm, nominale) et it (mm, alloué) du maillon de réglage (celui au plus grand décalage s'il y en
    a plusieurs), decalage (mm), jeuNominal (mm, jeu moyen avant décalage), jmin et jmax (mm), partage (nombre de maillons
    qui se partagent le décalage du jeu, 1 par défaut). Règle : voir DECALAGE_FRACTION_COTE en tête de module.
    Sortie : (important, texte) ; texte vaut None quand le décalage est faible.
    """
    budget = jmax - jmin
    ecart = max(jmin - jeuNominal, jeuNominal - jmax, 0.0)  # distance du jeu nominal à l'intervalle
    important = (
        abs(decalage) > it + 1e-9
        or (abs(cote) > 0 and abs(decalage) > DECALAGE_FRACTION_COTE * abs(cote) + 1e-9)
        or ecart > DECALAGE_SORTIE_BUDGET * budget + 1e-9
    )
    if not important:
        return False, None

    def moins(v: float, fmt: str) -> str:  # vrai signe moins dans le texte
        return fr(v, fmt).replace("-", "−")

    intervalle = f"[{fr(jmin, '.2f')} ; {fr(jmax, '.2f')}]"
    situation = f"hors de {intervalle}" if ecart > 0 else f"loin du milieu de {intervalle}"
    but = "rentrer" if ecart > 0 else "centrer le jeu"
    suite = f" ; {partage} maillons se partagent le décalage du jeu" if partage > 1 else ""
    return True, (
        f"Le jeu nominal est de {moins(jeuNominal, '.2f')} mm, {situation}. Pour {but}, le maillon « {nom} » doit être "
        f"décalé de {moins(decalage, '+.2f')} mm (cote réelle ≈ {moins(cote + decalage, '.2f')} mm{suite}) : vérifiez "
        "les sens (+/−) et les cotes nominales avant d'accepter cette répartition."
    )


def _indices(valeur) -> list[int]:
    """Liste d'indices à partir de None, d'un entier ou d'une suite d'entiers."""
    if valeur is None:
        return []
    if isinstance(valeur, (int, np.integer)):
        return [int(valeur)]
    return [int(i) for i in valeur]


def repartirTolerances(
    probleme: dict,
    methode: str = "egale",
    critere: str = "pire_cas",
    figes: list[int] | None = None,
    reglages: list[int] | int | None = None,
    couts: list[dict | None] | None = None,
    arrondi: bool = False,
    modifiables: list[int] | None = None,
    reglage: int | None = None,
) -> dict:
    """Calcule les tolérances des maillons qui tiennent exactement la cote condition.

    Entrées : probleme (dict condition, reglages, maillons, comme solveurChaine ; Jmin et Jmax obligatoires),
    methode (« egale », « proportionnelle », « iso »), critere (« pire_cas », « statistique »),
    figes (indices 0..n-1 des maillons dont les écarts sont gardés), reglages (indices des maillons de réglage : leurs
    écarts sont décalés, leur cote nominale reste ; un entier est accepté), modifiables (indices des maillons dont la
    cote nominale change, écarts centrés ; « modifiable » l'emporte sur « réglage »), reglage (ancien nom, déprécié :
    un seul indice, comme reglages). Les absorbeurs sont l'union des deux listes privée des maillons figés ou hors
    plage ou sans effet sur le jeu ; à défaut, le premier maillon non figé qui agit sur le jeu. Le décalage D = milieu de [Jmin ; Jmax] − jeu nominal est réparti à
    parts égales en effet sur le jeu entre les absorbeurs de coefficient non nul (decalage_i = D / m / coef_i). couts (« cout_minimal » seulement : une entrée par
    maillon, None ou dict procede / c / n / itmin / itmax, voir cout.modeleMaillon ; défaut : procédé générique),
    arrondi (« cout_minimal » : arrondit chaque IT à une qualité ISO en gardant le critère tenu).
    Sortie : dict methode, critere, budget (mm, Jmax − Jmin), facteur (IT d'un poids unité, mm ; qualité ISO
    pour « iso »), qualite (int ou None), maillons (liste de dict nom, cote, fige, poids, IT, es, ei (mm),
    designation, coteAvant, cote (nouvelle cote nominale), decalage (mm, 0 hors absorbeurs) ; pour « cout_minimal », « cout » : dict total (relatif), egale, proportionnelle (coûts de ces
    répartitions soumises aux mêmes bornes de procédé que l'optimum, donc gains ≥ 0), continu (coût de l'optimum avant
    arrondi), gainEgale, gainProportionnelle (fractions, > 0 = économie, calculées avant arrondi), surcoutArrondi
    (fraction, total / continu − 1, 0 sans arrondi), procedes, arrondi),
    decalage (mm, décalage du premier absorbeur), reglage (indice du premier absorbeur), reglages (indices des
    absorbeurs de type réglage), modifiables (indices des absorbeurs de type modifiable), absorbeurs (tous, triés),
    jeuNominal (mm, jeu moyen avant ce décalage), decalageImportant (bool) et avertissement (texte français ou None, voir avertissementDecalage),
    verification (sortie de solveurChaine sur la chaîne obtenue), tenue (bool), message (texte).
    Erreur : ErreurChaine si la condition n'a pas deux limites, si tout est figé, ou si les maillons figés
    consomment déjà tout le budget, si un maillon modifiable obtiendrait une cote ≤ 0 ; pour « cout_minimal », si un
    coût est invalide, si une cote est ≤ 0 ou s'il n'existe aucune solution dans les bornes des procédés.
    """
    if methode not in METHODES:
        raise ErreurChaine(
            _ID + "methode", f"Méthode inconnue : {methode!r} (egale, proportionnelle, iso, cout_minimal)."
        )
    if critere not in CRITERES:
        raise ErreurChaine(_ID + "critere", f"Critère inconnu : {critere!r} (pire_cas, statistique).")
    res = solveurChaine(probleme)
    c, k = res["condition"], res["k_sigma"]
    if not (math.isfinite(c["jmin"]) and math.isfinite(c["jmax"])):
        raise ErreurChaine(_ID + "limites", "Le problème inverse demande Jmin et Jmax (deux limites finies).")
    budget = c["jmax"] - c["jmin"]
    if budget <= 0:
        raise ErreurChaine(_ID + "limites", "Jmax doit être strictement supérieur à Jmin.")
    n = len(res["Nom"])
    # une zone de tolérance géométrique n'a pas de cote nominale : elle garde toujours sa tolérance (figée)
    geometriques = {i for i, m in enumerate(res["maillons"]) if m.get("geometrie")}
    figes = sorted({int(i) for i in (figes or []) if 0 <= int(i) < n} | geometriques)
    libres = [i for i in range(n) if i not in figes]
    if not libres:
        raise ErreurChaine(
            _ID + "figes",
            "Tous les maillons sont figés (une zone géométrique garde toujours sa tolérance) : il ne reste aucune "
            "tolérance à répartir.",
        )
    a = np.abs(res["coef"])
    utiles = [i for i in libres if a[i] > 1e-9]  # cote à 90° : coef ≈ 6e-17, pas 0 exact
    if not utiles:
        raise ErreurChaine(_ID + "figes", "Les maillons non figés n'ont aucune influence sur le jeu.")
    cs = np.array([coefficientSigma(loi, k) for loi in res["loi"]])
    it_fige = np.asarray(res["IT"])
    mesure_sigma = np.asarray(res["sigma_reel"], dtype=float)
    mesure = ~np.isnan(mesure_sigma)  # écart type mesuré : il remplace celui de la loi, quel que soit l'IT

    def sigmas(it):
        """σ de chaque maillon dans le jeu, comme le solveur : |a|·IT·c_σ, ou |a|·σ mesuré quand il est saisi."""
        return np.where(mesure, a * np.nan_to_num(mesure_sigma), a * it * cs)

    def tient(it):
        """Écart au critère (≤ 0 : tenu) pour un vecteur complet d'IT."""
        if critere == "pire_cas":
            return float(np.sum(a * it)) - budget
        return 2 * k * float(np.sqrt(np.sum(sigmas(it) ** 2))) - budget

    it = it_fige.copy()
    it[libres] = 0.0
    fixe_pc = float(np.sum(a * it))  # part du pire des cas que les maillons libres ne changent pas
    fixe_var = float(np.sum(sigmas(it) ** 2))  # variance que les maillons libres ne changent pas (figés, σ mesurés)
    # en statistique, l'IT d'un maillon à σ mesuré ne change pas le jeu : il ne reçoit pas de part du budget
    variables = [i for i in utiles if critere == "pire_cas" or not mesure[i]]
    if not variables:
        raise ErreurChaine(
            _ID + "figes",
            "Les maillons non figés ont tous un écart type mesuré : en statistique, leur IT ne change pas le jeu.",
        )
    reste = -tient(it)
    if reste <= 0:
        raise ErreurChaine(
            _ID + "budget",
            "Les maillons figés consomment déjà toute la tolérance de la cote condition : libérez un maillon "
            "ou élargissez [Jmin ; Jmax].",
        )

    qualite = None
    cout_info = None
    cotes = np.asarray(res["Cote"])
    w = np.ones(n) if methode != "proportionnelle" else np.array([uniteTolerance(max(d, 1e-9)) for d in cotes])
    if methode in ("egale", "proportionnelle"):
        if critere == "pire_cas":
            facteur = (budget - fixe_pc) / float(np.sum(a[libres] * w[libres]))
        else:
            facteur = math.sqrt((budget / (2 * k)) ** 2 - fixe_var) / float(
                np.sqrt(np.sum((a[variables] * w[variables] * cs[variables]) ** 2))
            )
        it[libres] = w[libres] * facteur
    elif methode == "cout_minimal":
        if couts is not None and len(couts) != n:
            raise ErreurChaine(_ID + "couts", f"couts doit avoir une entrée par maillon ({n}).")
        mod = [cout_mod.modeleMaillon(couts[i] if couts else None) for i in range(n)]
        for i in libres:
            if not cotes[i] > 0:
                raise ErreurChaine(_ID + "cout", f"{res['Nom'][i]} : le modèle de coût demande une cote > 0.")
        cc, nn = (np.array([m[k] for m in mod], dtype=float) for k in ("c", "n"))
        lo, hi = (
            np.array([iso286.toleranceIT(cotes[i], mod[i][k]) / 1000 for i in libres]) for k in ("itmin", "itmax")
        )
        # IT sans effet sur le critère (sensibilité nulle, ou σ mesuré en statistique) : le plus lâche du procédé
        actifs = [j for j, i in enumerate(libres) if i in variables]
        p = 1 if critere == "pire_cas" else 2
        hh = a[libres] if p == 1 else (a[libres] * cs[libres]) ** 2
        hh = np.where([i in variables for i in libres], hh, 0.0)
        cible = budget - fixe_pc if p == 1 else (budget / (2 * k)) ** 2 - fixe_var
        x = hi.copy()
        x[actifs] = cout_mod.allouerCout(
            hh[actifs], p, cc[libres][actifs], nn[libres][actifs], lo[actifs], hi[actifs], cible
        )
        # les gains se comparent sur l'optimum continu ; l'arrondi ISO a son propre surcoût (sinon gain parfois < 0)
        continu = cout_mod.coutTotal(x, cc[libres], nn[libres])
        qs = None
        if arrondi:
            x, qs = cout_mod.arrondirIso(
                x, cotes[libres], [mod[i]["itmin"] for i in libres], [mod[i]["itmax"] for i in libres],
                hh, p, cc[libres], nn[libres], cible,
            )  # fmt: skip
        it[libres] = x
        facteur = None
        # références « égale » et « proportionnelle » soumises aux mêmes bornes de procédé que l'optimum,
        # pour que les gains soient comparables (un gain négatif n'aurait pas de sens métier)
        ref = {}
        for m, poids in (
            ("egale", np.ones(n)),
            ("proportionnelle", np.array([uniteTolerance(max(d, 1e-9)) for d in cotes])),
        ):
            xr = hi.copy()
            xr[actifs] = cout_mod.repartirBorne(hh[actifs], p, poids[libres][actifs], lo[actifs], hi[actifs], cible)
            ref[m] = cout_mod.coutTotal(xr, cc[libres], nn[libres])
        total = cout_mod.coutTotal(x, cc[libres], nn[libres])
        cout_info = {
            "total": total,
            "continu": continu,
            "egale": ref["egale"],
            "proportionnelle": ref["proportionnelle"],
            "gainEgale": 1 - continu / ref["egale"],
            "gainProportionnelle": 1 - continu / ref["proportionnelle"],
            "surcoutArrondi": total / continu - 1 if arrondi else 0.0,
            "procedes": [mod[i]["procede"] for i in libres],
            "arrondi": bool(arrondi),
        }
    else:
        for i in libres:
            if not cotes[i] > 0:
                raise ErreurChaine(_ID + "iso", f"{res['Nom'][i]} : une qualité ISO demande une cote > 0.")
        facteur = None
        for q in reversed(iso286.QUALITES):
            essai = it.copy()
            essai[libres] = [iso286.toleranceIT(cotes[i], q) / 1000 for i in libres]
            if tient(essai) <= 1e-12:
                qualite, facteur, it = q, float(q), essai
                break
        if qualite is None:
            raise ErreurChaine(_ID + "iso", "Même la qualité IT1 ne tient pas la cote condition avec ces maillons.")

    # écarts centrés, puis décalage des absorbeurs (réglage : écarts ; modifiable : cote nominale) pour centrer le jeu moyen
    es = np.asarray(res["ES"], dtype=float).copy()
    ei = np.asarray(res["EI"], dtype=float).copy()
    es[libres], ei[libres] = it[libres] / 2, -it[libres] / 2
    demande_reglages = _indices(reglages) + _indices(reglage)
    # un absorbeur doit agir sur le jeu (coefficient non nul) ; les zones géométriques, figées, n'en sont jamais
    modif = sorted({i for i in _indices(modifiables) if i in utiles})
    absorbeurs = sorted({i for i in demande_reglages if i in utiles} | set(modif))
    if not absorbeurs:
        absorbeurs = [utiles[0]]
    regl = [i for i in absorbeurs if i not in modif]
    jmoy = float(np.sum((cotes + (es + ei) / 2) * res["coef"]))
    cible = (c["jmin"] + c["jmax"]) / 2
    actifs_abs = absorbeurs
    decalages = np.zeros(n)
    for i in actifs_abs:
        decalages[i] = (cible - jmoy) / len(actifs_abs) / float(res["coef"][i])
    nouvelles = cotes.copy()
    for i in modif:
        nouvelles[i] = cotes[i] + decalages[i]
        if decalages[i] != 0 and not nouvelles[i] > 0:
            raise ErreurChaine(
                _ID + "cote",
                f"{res['Nom'][i]} : sa cote nominale deviendrait {fr(float(nouvelles[i]), '.3f')} mm (≤ 0) pour centrer le "
                "jeu. Choisissez un autre maillon modifiable, ou un maillon de réglage.",
            )
    for i in regl:
        es[i] += decalages[i]
        ei[i] += decalages[i]

    maillons = []
    for i in range(n):
        brut = dict(probleme["maillons"][i])
        brut.update({"iso": None, "es": float(es[i]), "ei": float(ei[i])})
        if i in modif:
            brut["cote"] = float(nouvelles[i])
        maillons.append(brut)
    verif = solveurChaine({**probleme, "maillons": maillons})
    # mêmes verdicts que la page de calcul (plages statistiques bornées par le pire des cas) : « conforme » partout
    v = verdicts(verif)
    if critere == "pire_cas":
        tenue = v["pireCas"]["ok"] and v["pireCasDecale"]["ok"]  # cotes moyennes, puis moyennes mesurées
    else:
        tenue = v["rssK"]["ok"] and v["rssProc"]["ok"]  # jeu moyen, puis moyenne du procédé (décentrage, mesures)
    lignes = []
    for i, m in enumerate(res["maillons"]):
        lignes.append(
            {
                "nom": m["nom"],
                "cote": float(nouvelles[i]),
                "coteAvant": float(cotes[i]),
                "decalage": float(decalages[i]),
                "fige": i in figes,
                "poids": None if methode in ("iso", "cout_minimal") else float(w[i]),
                "IT": float(es[i] - ei[i]),
                "es": float(es[i]),
                "ei": float(ei[i]),
                "designation": f"IT{qualite}" if (methode == "iso" and i in libres) else "",
            }
        )
        if methode == "cout_minimal" and i in libres:
            q = qs[libres.index(i)] if qs else cout_mod.qualiteEquivalente(cotes[i], float(es[i] - ei[i]))
            lignes[-1]["designation"] = "" if q is None else (f"IT{q}" if qs else f"≈ IT{q}")
            lignes[-1]["qualiteEquivalente"] = q
    premier = absorbeurs[0]
    pire = max(absorbeurs, key=lambda i: abs(decalages[i]))  # l'absorbeur au plus grand décalage porte l'avertissement
    important, avertissement = avertissementDecalage(
        res["Nom"][pire], float(cotes[pire]), float(es[pire] - ei[pire]), float(decalages[pire]), jmoy,
        c["jmin"], c["jmax"], len(actifs_abs),
    )  # fmt: skip
    nom_critere = "au pire des cas" if critere == "pire_cas" else f"en statistique (± {fr(k, 'g')} σ)"
    message = (
        f"Tolérances réparties {nom_critere} sur {len(libres)} maillon(s) ; "
        f"{'le jeu est conforme' if tenue else 'le jeu est non conforme'}."
    )
    if critere == "statistique" and v["rssK"]["ok"] and not v["rssProc"]["ok"]:
        message += (
            f" Avec la moyenne du procédé (décentrage ou moyennes mesurées), la plage ± {fr(k, 'g')} σ sort de "
            f"[Jmin ; Jmax] : Cpk {fr(v['cpk'], '.2f')}. Recentrez le procédé ou resserrez les tolérances."
        )
    elif critere == "pire_cas" and v["pireCas"]["ok"] and not v["pireCasDecale"]["ok"]:
        message += " Avec les moyennes mesurées, la plage du pire des cas sort de [Jmin ; Jmax]."
    elif critere == "statistique" and verif["decentrage"] > 0:
        message += (
            f" Le critère suppose le procédé centré : avec le décentrage de {fr(verif['decentrage'], 'g')} σ saisi, "
            "la moyenne réelle du jeu s'écarte du milieu de [Jmin ; Jmax] (voir ppm et Cpk de la vérification)."
        )
    return {
        "methode": methode,
        "critere": critere,
        "budget": budget,
        "facteur": facteur,
        "qualite": qualite,
        "maillons": lignes,
        "decalage": float(decalages[premier]),
        "reglage": premier,
        "reglages": regl,
        "modifiables": modif,
        "absorbeurs": absorbeurs,
        "jeuNominal": jmoy,
        "decalageImportant": important,
        "avertissement": avertissement,
        "verification": verif,
        "tenue": bool(tenue),
        "message": message,
        **({"cout": cout_info} if cout_info else {}),
    }


def _etatJeu(probleme: dict) -> tuple[dict, dict]:
    """Résout une chaîne et rend (res, chiffres) : Cpk, ppm, jeu moyen et pire des cas tenu ou non."""
    res = solveurChaine(probleme)
    v = verdicts(res)
    return res, {"cpk": float(v["cpk"]), "ppm": float(v["ppm"]), "jeuMoyen": float(res["CF_moy"]), "pireCasOk": bool(v["pireCas"]["ok"])}


def _avecCote(probleme: dict, indice: int, cote: float) -> dict:
    """Copie du problème où la cote nominale du maillon `indice` vaut `cote` (le reste, désignation comprise, est gardé)."""
    copie = {**probleme, "maillons": [dict(m) for m in probleme["maillons"]]}
    copie["maillons"][indice]["cote"] = cote
    return copie


def _effetAutreCondition(autre: dict, i: int, cote: float) -> dict | None:
    """Effet du même décalage sur la 2e cote condition, recalculé avec le solveur ; None si le maillon n'y figure pas."""
    j = autre["correspondance"][i] if i < len(autre["correspondance"]) else None
    if j is None:
        return None
    try:
        _, avant = _etatJeu(autre["probleme"])
        _, apres = _etatJeu(_avecCote(autre["probleme"], j, cote))
    except ErreurChaine:
        return None
    nom = (autre["probleme"].get("condition") or {}).get("nom") or "la 2e condition"
    pire = avant["pireCasOk"] and not apres["pireCasOk"]
    baisse = not (math.isnan(avant["cpk"]) or math.isnan(apres["cpk"])) and apres["cpk"] < avant["cpk"] - 1e-9
    return {"nom": nom, "avant": avant, "apres": apres, "degrade": bool(pire or baisse)}


def recentrerJeu(probleme: dict, inclure_normalises: bool = False, autre: dict | None = None) -> dict:
    """Propose de décaler le nominal d'un maillon pour amener le jeu moyen au milieu de [Jmin ; Jmax], sans toucher aux IT.

    Entrées : probleme (comme solveurChaine ; Jmin et Jmax obligatoires), inclure_normalises (False : les maillons à
    désignation ISO ou à tolérance générale sont écartés ; True : ceux dont la désignation n'écrit pas la cote, comme
    « H7 », sont proposés, et le solveur recalcule leur palier ISO), autre (None ou dict probleme, correspondance :
    la 2e cote condition et, pour chaque maillon de `probleme`, son indice dans `autre["probleme"]` ou None).
    La moyenne à recentrer est celle du jeu en service (thermique compris) avec les moyennes mesurées des maillons ;
    le décentrage saisi n'y compte pas : il suit toujours la limite la plus proche et est recalculé à chaque calcul.
    Rien n'est proposé si l'écart à la cible est inférieur à 0,1 σ du jeu, ni si le Cpk ne monte pas.
    Sortie : dict cible, moyenne, sigma (mm), avant (cpk, ppm, jeuMoyen, pireCasOk), propositions (liste de dict indice,
    nom, cote, nouvelleCote, delta (mm, nominal arrondi au µm), avant, apres (recalculés avec le solveur), autre (effet sur
    la 2e condition ou None), texte), ecartes (liste de dict indice, nom, motif), message (texte si rien à proposer).
    Erreur : ErreurChaine si la condition n'a pas deux limites finies ou si la saisie est invalide.
    """
    res, avant = _etatJeu(probleme)
    c, n = res["condition"], len(res["Nom"])
    if not (math.isfinite(c["jmin"]) and math.isfinite(c["jmax"])):
        raise ErreurChaine(_ID + "limites", "Recentrer le jeu demande Jmin et Jmax (deux limites finies).")
    cible = (c["jmin"] + c["jmax"]) / 2
    moyenne = float(res["CF_moy"] + res["decalage_reel"])
    sigma = float(res["CF_sigma"])
    sortie = {"cible": cible, "moyenne": moyenne, "sigma": sigma, "avant": avant, "propositions": [], "ecartes": [], "message": ""}
    if not sigma > 0:
        sortie["message"] = "Les tolérances sont nulles : le jeu n'a pas de dispersion à centrer."
        return sortie
    if abs(cible - moyenne) < 0.1 * sigma:
        sortie["message"] = "Le jeu est déjà centré entre les deux limites."
        return sortie
    for i, m in enumerate(res["maillons"]):
        motif = ""
        if m["moyenne_reelle"] is not None:
            motif = "moyenne mesurée : sa cote nominale n'agit pas sur le jeu réel"
        elif m.get("geometrie"):
            motif = "tolérance géométrique : pas de cote nominale"
        elif abs(res["coef"][i]) <= 1e-9:
            motif = "sans effet sur le jeu"
        elif m["iso"] and (not inclure_normalises or re.match(r"\s*\d", m["iso"])):
            motif = "désignation ISO"
        elif m["origine"] and not inclure_normalises:
            motif = "tolérance générale"
        if motif:
            sortie["ecartes"].append({"indice": i, "nom": m["nom"], "motif": motif})
            continue
        delta = round((cible - moyenne) / float(res["coef"][i]), 3)
        nouvelle = round(float(res["Cote"][i]) + delta, 6)
        if delta == 0 or nouvelle < 0:
            sortie["ecartes"].append({"indice": i, "nom": m["nom"], "motif": "cote nulle ou négative après décalage" if nouvelle < 0 else "décalage nul"})
            continue
        try:
            _, apres = _etatJeu(_avecCote(probleme, i, nouvelle))
        except ErreurChaine as e:
            sortie["ecartes"].append({"indice": i, "nom": m["nom"], "motif": e.message})
            continue
        if not apres["cpk"] > avant["cpk"] + 1e-9:
            sortie["ecartes"].append({"indice": i, "nom": m["nom"], "motif": "le Cpk n'augmente pas"})
            continue
        texte = (
            f"Décaler le nominal de « {m['nom']} » de {fr(delta, '+.3f').rstrip('0').rstrip(',').replace('-', '−')} mm centre le jeu : "
            f"Cpk {fr(avant['cpk'], '.2f')} → {fr(apres['cpk'], '.2f')}, sans resserrer de tolérance."
        )
        effet = _effetAutreCondition(autre, i, nouvelle) if autre else None
        if effet:
            texte += (
                f" Sur « {effet['nom']} » : Cpk {fr(effet['avant']['cpk'], '.2f')} → {fr(effet['apres']['cpk'], '.2f')}"
                f"{' (jeu plus mauvais)' if effet['degrade'] else ''}."
            )
        sortie["propositions"].append(
            {"indice": i, "nom": m["nom"], "cote": float(res["Cote"][i]), "nouvelleCote": nouvelle, "delta": delta,
             "avant": avant, "apres": apres, "autre": effet, "texte": texte}
        )  # fmt: skip
    if not sortie["propositions"]:
        sortie["message"] = "Aucun maillon ne permet de recentrer le jeu sans toucher à sa désignation ou à sa tolérance."
    return sortie
