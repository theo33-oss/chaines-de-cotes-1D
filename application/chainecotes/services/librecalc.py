"""Mode « Libre » : calcul pur du dessin de maillons sur un plan (copie fidèle de docs/js/librecalc.js).

Points en PIXELS DE L'IMAGE, y vers le bas. En mm, y est retourné vers le haut : v = ((x2-x1)·s, -(y2-y1)·s).
Mêmes noms de fonctions et mêmes clés de sortie que le JavaScript ; le site fait foi
(tests de parité : tests/test_libre_parite.py).

Pièges repris du JS : Math.round -> floor(x + 0.5), « % » avec le signe du dividende (math.fmod),
pas de -0, pas de division par zéro.
"""

from __future__ import annotations

import math

RAD = math.pi / 180
ECHELLE_MIN_PX = 10  # distance minimale entre les deux points d'étalonnage
ECHELLE_SURE_PX = 200  # en dessous, l'étalonnage est accepté mais sa précision est annoncée

_ABSENT = object()  # « undefined » du JS (None = « null »)


def _arrondirJs(x):
    """Math.round : l'arrondi se fait vers +infini aux demi-valeurs ; NaN et infinis inchangés."""
    if not math.isfinite(x):
        return x
    return math.floor(x + 0.5)


def _modJs(a, b):
    """Opérateur % de JavaScript (signe du dividende)."""
    return math.fmod(a, b)


def _signe(x):
    return 1 if x > 0 else (-1 if x < 0 else 0)


def arrondi1(x):
    return _arrondirJs(x * 10) / 10


def propre(x):
    """Évite -0 et les poussières de calcul."""
    return 0 if abs(x) < 1e-9 else x


def fini(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def point(p):
    return isinstance(p, (list, tuple)) and len(p) >= 2 and fini(p[0]) and fini(p[1])


def _liste(x):
    return isinstance(x, (list, tuple))


def _dico(x):
    return x if isinstance(x, dict) else {}


# ---------- échelle et axe ----------

def etalonner(p1, p2, mm):
    """Échelle en mm par pixel d'après deux points du plan et la longueur réelle qui les sépare."""
    if not point(p1) or not point(p2):
        raise ValueError("Étalonnage impossible : points invalides.")
    if not fini(mm) or mm <= 0:
        raise ValueError("Étalonnage impossible : la longueur réelle doit être un nombre positif (mm).")
    d = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if d < ECHELLE_MIN_PX:
        raise ValueError("Étalonnage impossible : les deux points sont trop proches (moins de 10 px).")
    return mm / d


def avertissementEtalonnage(p1, p2):
    """Avertissement d'un étalonnage trop court ('' à partir de 200 px) : erreur sur les cotes pour 1 px d'erreur."""
    if not point(p1) or not point(p2):
        return ""
    d = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if d < ECHELLE_MIN_PX or d >= ECHELLE_SURE_PX:
        return ""
    pct = arrondi1(100 / d)
    erreur = str(int(pct)) if pct == int(pct) else str(pct).replace(".", ",")
    return (f"Étalonnage sur {math.floor(d)} px seulement : 1 px d'erreur = {erreur} % sur les cotes. "
            "Prenez deux points plus éloignés (200 px ou plus).")


def avertissementJeu(axe, p1, p2):
    """Avertissement d'un jeu (p1 -> p2) vertical ou oblique par rapport à l'axe choisi ('' à moins de 5°)."""
    if not point(p1) or not point(p2):
        return ""
    vx = abs(p2[0] - p1[0])
    vy = abs(p2[1] - p1[1])
    if math.hypot(vx, vy) < 1e-9:
        return ""
    v = axe == "v"
    ecart = int(_arrondirJs(math.atan2(vx if v else vy, vy if v else vx) / RAD))
    if ecart < 5:
        return ""
    nom = "vertical" if v else "horizontal"
    autre = "horizontale" if v else "verticale"
    if ecart >= 80:
        return f"Le jeu est {'horizontal' if v else 'vertical'} alors que l'axe est {nom} : chaîne {autre} ?"
    if ecart > 45:
        return f"Le jeu est oblique ({ecart}° de l'axe {nom}) : chaîne {autre} ?"
    return f"Le jeu est oblique ({ecart}° de l'axe {nom}) : les cotes sont calculées sur l'axe, pas dans la direction du jeu."


def orienterAxe(axe, p1Jeu, p2Jeu, s):
    """Sens de la chaîne (vecteur unitaire, y vers le haut) : « h » (1,0), « v » (0,1) ; inversé si le jeu pointe à contre-sens."""
    u = [0, 1] if axe == "v" else [1, 0]
    if not point(p1Jeu) or not point(p2Jeu):
        return u
    k = s if fini(s) and s > 0 else 1
    vx = (p2Jeu[0] - p1Jeu[0]) * k
    vy = -(p2Jeu[1] - p1Jeu[1]) * k
    return [propre(-u[0]), propre(-u[1])] if vx * u[0] + vy * u[1] < 0 else u


# ---------- flèche -> maillon ----------

def arrondirCote(x, pas=_ABSENT):
    """Arrondi d'une cote en mm au pas donné (0,1 par défaut). Pas None, nul ou négatif : aucun arrondi."""
    if not fini(x):
        return x
    if pas is _ABSENT:
        pas = 0.1
    if not fini(pas) or pas <= 0:
        return propre(_arrondirJs(x * 1e6) / 1e6)
    return propre(_arrondirJs(_arrondirJs(x / pas) * pas * 1e6) / 1e6)


def maillonDeFleche(p1, p2, s, u, options=None):
    """Un maillon d'après sa flèche (p1 -> p2 en pixels), l'échelle s (mm/px, ou None) et le sens u de l'axe.

    options : {"arrondi"} pas d'arrondi (0,1 par défaut ; None : aucun) ; {"parallele"} vrai : la cote est la
    projection de la flèche sur l'axe et l'angle vaut 0.
    """
    o = _dico(options)
    pas = o["arrondi"] if "arrondi" in o else 0.1
    sansEchelle = not (fini(s) and s > 0)
    k = 1 if sansEchelle else s
    axe = u if _liste(u) and len(u) >= 2 and fini(u[0]) and fini(u[1]) else [1, 0]
    vx = (p2[0] - p1[0]) * k
    vy = -(p2[1] - p1[1]) * k
    longueur = math.hypot(vx, vy)
    base = {"longueurMm": None if sansEchelle else longueur, "cote": None if sansEchelle else arrondirCote(longueur, pas)}
    if longueur == 0:
        return {**base, "sens": "+", "angle": 0, "compte": False, "avertissement": "ne compte pas : flèche de longueur nulle"}

    delta = math.atan2(vx * axe[1] - vy * axe[0], vx * axe[0] + vy * axe[1]) / RAD
    projection = longueur * math.cos(delta * RAD)
    sens = "+" if projection > 0 else "-"
    if abs(delta) > 90:
        delta -= 180 * _signe(delta)  # angle ramené dans [-90 ; 90]
    angle = arrondi1(delta)
    if abs(angle) < 0.5:
        angle = 0
    angle = propre(angle)

    # Perpendiculaire : la flèche ne compte pas et devient une « liaison » ; l'angle renvoyé est 0, jamais ±90.
    if abs(angle) >= 89.5:
        return {**base, "sens": sens, "angle": 0, "compte": False, "avertissement": "ne compte pas : perpendiculaire à l'axe (liaison)"}
    avertissement = "presque perpendiculaire : peu d'influence" if abs(angle) >= 80 else ""
    if o.get("parallele"):  # cote parallèle à l'axe : la projection devient la cote, aucun angle n'est écrit
        proj = abs(projection)
        return {**base, "longueurMm": None if sansEchelle else proj, "cote": None if sansEchelle else arrondirCote(proj, pas),
                "sens": sens, "angle": 0, "angleDessin": angle, "compte": True, "avertissement": avertissement}
    return {**base, "sens": sens, "angle": angle, "compte": True, "avertissement": avertissement}


def maillonDeFlecheParallele(p1, p2, s, u, options=None):
    """Même calcul, avec une cote parallèle à l'axe (projection de la flèche) et un angle nul."""
    return maillonDeFleche(p1, p2, s, u, {**_dico(options), "parallele": True})


def sensEffectif(sens, indice, resultatBoucle):
    """Sens à écrire dans le tableau : signe de la projection de la flèche, inversé si la boucle la parcourt à l'envers."""
    plus = sens != "-"
    envers = bool(resultatBoucle and _liste(resultatBoucle.get("alEnvers")) and indice in resultatBoucle["alEnvers"])
    return "+" if plus != envers else "-"


# ---------- cote pilotante (édition d'une cote sur le plan) ----------

def pointPourCote(depart, arrivee, s, u, valeurMm, parallele=False):
    """Nouveau point d'arrivée (pixels image) pour que la flèche depart -> arrivee mesure valeurMm (mm), même direction.

    None : échelle absente, valeur <= 0 ou non finie, points invalides.
    """
    if not point(depart) or not point(arrivee):
        return None
    if not (fini(s) and s > 0):
        return None
    if not fini(valeurMm) or valeurMm <= 0:
        return None
    axe = u if _liste(u) and len(u) >= 2 and fini(u[0]) and fini(u[1]) else [1, 0]
    vx = (arrivee[0] - depart[0]) * s
    vy = -(arrivee[1] - depart[1]) * s
    if parallele:
        proj = vx * axe[0] + vy * axe[1]
        signe = -1 if proj < 0 else 1
        nx = vx - proj * axe[0] + signe * valeurMm * axe[0]
        ny = vy - proj * axe[1] + signe * valeurMm * axe[1]
    else:
        longueur = math.hypot(vx, vy)
        d = [vx / longueur, vy / longueur] if longueur > 0 else axe
        nx = d[0] * valeurMm
        ny = d[1] * valeurMm
    return [propre(depart[0] + nx / s), propre(depart[1] - ny / s)]


def pointALongueur(depart, visee, s, u, longueurMm, parallele=False):
    """Arrivée (pixels image) d'une flèche partie de `depart`, vers `visee`, dont la cote vaut longueurMm (mm).

    parallele : la cote est la projection sur l'axe u (la flèche est plus longue) ; perpendiculaire, longueurMm reste sa longueur.
    None : échelle absente, longueur <= 0 ou non finie, points invalides, visée sur le départ.
    """
    if not point(depart) or not point(visee):
        return None
    if not (fini(s) and s > 0) or not fini(longueurMm) or longueurMm <= 0:
        return None
    dx, dy = visee[0] - depart[0], visee[1] - depart[1]
    n = math.hypot(dx, dy)
    if not n > 1e-9:
        return None
    d = longueurMm / s
    if parallele:
        axe = u if _liste(u) and len(u) >= 2 and fini(u[0]) and fini(u[1]) else [1, 0]
        cos = abs(dx * axe[0] - dy * axe[1]) / n
        if cos >= 0.01:  # en dessous (plus de 89,4°) : liaison, pas de projection à viser
            d /= cos
    return [propre(depart[0] + (dx / n) * d), propre(depart[1] + (dy / n) * d)]


def elementsDansRectangle(points, fleches, jeu, a, b):
    """Ce qui est entièrement dans le rectangle de coins a et b : ids des points, rangs des flèches, jeu (booléen)."""
    if not point(a) or not point(b):
        return {"points": [], "fleches": [], "jeu": False}
    x1, x2 = sorted((a[0], b[0]))
    y1, y2 = sorted((a[1], b[1]))
    ids = [p["id"] for p in (points if _liste(points) else []) if p and x1 <= p["x"] <= x2 and y1 <= p["y"] <= y2]
    dedans = set(ids)

    def tient(f):
        return bool(f) and f["de"] in dedans and f["vers"] in dedans
    return {"points": ids, "fleches": [i for i, f in enumerate(fleches if _liste(fleches) else []) if tient(f)], "jeu": tient(jeu)}


def geometrieCote(p1, p2, decalage, options=None):
    """Dessin d'une cote de dessin technique pour la flèche p1 -> p2 (pixels image, y vers le bas).

    options : {"ecart", "depassement", "boite": [largeur, hauteur], "espace"}. None si points confondus ou invalides.
    """
    if not point(p1) or not point(p2):
        return None
    o = _dico(options)
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    longueur = math.hypot(dx, dy)
    if longueur < 1e-9:
        return None
    ux = dx / longueur
    uy = dy / longueur
    nx, ny = -uy, ux  # normale ; orientée vers le haut de l'écran (à gauche si la flèche est verticale)
    if ny > 1e-9 or (abs(ny) <= 1e-9 and nx > 0):
        nx, ny = -nx, -ny
    nx = propre(nx)
    ny = propre(ny)
    d = decalage if fini(decalage) else 0
    sg = -1 if d < 0 else 1
    ecart = o["ecart"] if fini(o.get("ecart")) else 0
    depassement = o["depassement"] if fini(o.get("depassement")) else 0

    def au(p, t):
        return [p[0] + nx * t, p[1] + ny * t]

    a = au(p1, d)
    b = au(p2, d)
    m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]

    def rappel(p):
        de = au(p, sg * ecart)
        vers = au(p, d + sg * depassement)
        return [de[0], de[1], vers[0], vers[1]]

    texte = None
    boite = o.get("boite")
    if _liste(boite) and len(boite) >= 2 and fini(boite[0]) and fini(boite[1]):
        espace = o["espace"] if fini(o.get("espace")) else 2
        decal = abs(nx) * boite[0] / 2 + abs(ny) * boite[1] / 2 + espace
        texte = [m[0] + nx * decal, m[1] + ny * decal]
    return {"longueur": longueur, "u": [ux, uy], "n": [nx, ny], "ligne": [a[0], a[1], b[0], b[1]],
            "rappels": [rappel(p1), rappel(p2)], "milieu": m, "texte": texte}


def geometrieCoteAxe(p1, p2, axe, decalage, options=None):
    """Cote parallèle à l'axe de la chaîne (axe : y vers le haut) pour une flèche p1 -> p2 qui peut être oblique.

    Traits de rappel perpendiculaires à l'axe, ligne de cote parallèle à l'axe posée au-delà du plus avancé des deux points :
    elle porte la projection, comme la valeur écrite. Même sortie que geometrieCote (longueur : projection en pixels).
    None si la projection est nulle ou les points invalides.
    """
    if not point(p1) or not point(p2):
        return None
    o = _dico(options)
    u = axe if _liste(axe) and len(axe) >= 2 and fini(axe[0]) and fini(axe[1]) and math.hypot(axe[0], axe[1]) > 0 else [1, 0]
    k = math.hypot(u[0], u[1])
    ex = u[0] / k
    ey = -u[1] / k  # direction de l'axe, repère image
    t = (p2[0] - p1[0]) * ex + (p2[1] - p1[1]) * ey
    if abs(t) < 1e-9:
        return None
    if t < 0:  # ligne orientée de p1 vers p2
        ex, ey = -ex, -ey
    nx, ny = -ey, ex  # normale ; orientée vers le haut de l'écran (à gauche si l'axe est vertical)
    if ny > 1e-9 or (abs(ny) <= 1e-9 and nx > 0):
        nx, ny = -nx, -ny
    nx = propre(nx)
    ny = propre(ny)
    d = decalage if fini(decalage) else 0
    sg = -1 if d < 0 else 1
    ecart = o["ecart"] if fini(o.get("ecart")) else 0
    depassement = o["depassement"] if fini(o.get("depassement")) else 0
    s1 = p1[0] * nx + p1[1] * ny
    s2 = p2[0] * nx + p2[1] * ny
    base = max(s1, s2) if sg > 0 else min(s1, s2)
    h1 = base - s1 + d  # distance de chaque point à la ligne de cote, le long de la normale
    h2 = base - s2 + d

    def au(p, h):
        return [p[0] + nx * h, p[1] + ny * h]

    a = au(p1, h1)
    b = au(p2, h2)
    m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]

    def rappel(p, h):
        de = au(p, sg * ecart)
        vers = au(p, h + sg * depassement)
        return [de[0], de[1], vers[0], vers[1]]

    texte = None
    boite = o.get("boite")
    if _liste(boite) and len(boite) >= 2 and fini(boite[0]) and fini(boite[1]):
        espace = o["espace"] if fini(o.get("espace")) else 2
        decal = abs(nx) * boite[0] / 2 + abs(ny) * boite[1] / 2 + espace
        texte = [m[0] + nx * decal, m[1] + ny * decal]
    return {"longueur": abs(t), "u": [propre(ex), propre(ey)], "n": [nx, ny], "ligne": [a[0], a[1], b[0], b[1]],
            "rappels": [rappel(p1, h1), rappel(p2, h2)], "milieu": m, "texte": texte}


def pointsEntraines(fleches, indice):
    """Points qui suivent l'arrivée de la flèche n° indice quand sa cote ou son angle change.

    Ceux qu'on atteint depuis cette arrivée par les autres flèches (liaisons comprises ; le jeu n'en est pas une), dans l'ordre
    du parcours. boucle vrai : le départ est atteint aussi (une autre suite de flèches relie les deux bouts) ; seule l'arrivée
    bouge alors, et une flèche voisine absorbe le changement.
    """
    liste = list(fleches) if _liste(fleches) else []
    f = liste[indice] if isinstance(indice, int) and 0 <= indice < len(liste) else None
    if not f or f.get("de") == f.get("vers"):
        return {"ids": [], "boucle": False}
    voisins = {}
    for i, g in enumerate(liste):
        if i != indice and g and g.get("de") != g.get("vers"):
            voisins.setdefault(g.get("de"), []).append(g.get("vers"))
            voisins.setdefault(g.get("vers"), []).append(g.get("de"))
    vus = {f["vers"]}
    file = [f["vers"]]
    t = 0
    while t < len(file):
        for v in voisins.get(file[t], []):
            if v not in vus:
                vus.add(v)
                file.append(v)
        t += 1
    return {"ids": [f["vers"]], "boucle": True} if f["de"] in vus else {"ids": file, "boucle": False}


def _texteMm(x):
    v = propre(_arrondirJs(x * 1000) / 1000)
    return (str(int(v)) if v == int(v) else repr(v)).replace(".", ",")


def avertissementSomme(termes, jeuMm, tol, hors):
    """Le tableau et le dessin donnent-ils le même jeu ?

    termes : lignes du tableau {sens, cote (mm), angle (°)} ; les cotes vides ne comptent pas. jeuMm : jeu dessiné, projeté sur
    l'axe ; tol : écart toléré par cote (arrondi) ; hors : flèches hors boucle qui ont une ligne. '' s'ils sont d'accord ou si
    le jeu dessiné est inconnu (plan non étalonné).
    """
    if not fini(jeuMm) or not _liste(termes):
        return ""
    t0 = tol if fini(tol) and tol > 0 else 0
    somme = 0
    marge = t0
    n = 0
    for t in termes:
        if not isinstance(t, dict) or not fini(t.get("cote")) or t["cote"] <= 0:
            continue
        a = t["angle"] * RAD if fini(t.get("angle")) else 0
        somme += (-1 if t.get("sens") == "-" else 1) * t["cote"] * math.cos(a)
        marge += t0 + abs(t["cote"] * math.sin(a)) * 0.05 * RAD  # angle écrit au dixième de degré
        n += 1
    if not n or abs(somme - jeuMm) <= marge:
        return ""
    h = math.floor(hors) if fini(hors) and hors > 0 else 0
    return (f"Le tableau donne un jeu de {_texteMm(somme)} mm, le dessin {_texteMm(jeuMm)} mm : "
            + (f"{h} flèche(s) hors boucle comptent dans le tableau ; supprimez-les, ou retirez-les du tableau, "
               "si elles ne font pas partie de la chaîne." if h else
               "une cote ou une ligne du tableau ne correspond pas au dessin (cote retapée, maillon sans flèche ?)."))


# ---------- cote d'angle (arc entre l'axe de la chaîne et la flèche) ----------

def directionAngle(dep, fin, axe):
    """Direction de la flèche dep -> fin par rapport à l'axe : longueur en pixels, sens (+1 / -1), angle dans ]-90 ; 90[."""
    if not point(dep) or not point(fin):
        return None
    u = axe if _liste(axe) and len(axe) >= 2 and fini(axe[0]) and fini(axe[1]) and math.hypot(axe[0], axe[1]) > 0 else [1, 0]
    n = math.hypot(u[0], u[1])
    ux = u[0] / n
    uy = u[1] / n
    vx = fin[0] - dep[0]
    vy = -(fin[1] - dep[1])
    longueur = math.hypot(vx, vy)
    if longueur < 1e-9:
        return None
    delta = math.atan2(vx * uy - vy * ux, vx * ux + vy * uy) / RAD
    sens = -1 if vx * ux + vy * uy < 0 else 1
    return {"ux": ux, "uy": uy, "vx": vx, "vy": vy, "longueur": longueur, "sens": sens,
            "angle": delta - (180 * _signe(delta) if abs(delta) > 90 else 0)}


def pointApresAngle(dep, fin, angleDeg, axe):
    """Nouveau point d'arrivée pour que la flèche dep -> fin fasse angleDeg avec l'axe (pivot autour de dep).

    La longueur en pixels et le sens sont conservés. None si angle hors ]-90 ; 90[, flèche nulle ou points invalides.
    """
    if not fini(angleDeg) or abs(angleDeg) >= 90:
        return None
    d = directionAngle(dep, fin, axe)
    if not d:
        return None
    t = -angleDeg * RAD
    c = math.cos(t)
    s = math.sin(t)
    dx = d["sens"] * (d["ux"] * c - d["uy"] * s)
    dy = d["sens"] * (d["ux"] * s + d["uy"] * c)
    return [propre(dep[0] + dx * d["longueur"]), propre(dep[1] - dy * d["longueur"])]


def geometrieAngle(dep, fin, axe, rayon, options=None):
    """Dessin de la cote d'angle (pixels image, y vers le bas) : demi-droite parallèle à l'axe et arc de rayon `rayon`.

    options : {"ecartTexte", "prolongement"}. None si l'angle arrondi est nul (< 0,5°), flèche nulle ou rayon invalide.
    """
    o = _dico(options)
    d = directionAngle(dep, fin, axe)
    if not d or not fini(rayon) or rayon <= 0 or abs(d["angle"]) < 0.5:
        return None
    ax = d["sens"] * d["ux"]
    ay = -d["sens"] * d["uy"]  # direction de la demi-droite, en repère image
    bx = d["vx"] / d["longueur"]
    by = -d["vy"] / d["longueur"]  # direction de la flèche, en repère image

    def au(x, y, t):
        return [dep[0] + x * t, dep[1] + y * t]

    bn = math.hypot(ax + bx, ay + by) or 1
    mx = (ax + bx) / bn
    my = (ay + by) / bn
    prol = o["prolongement"] if fini(o.get("prolongement")) else rayon * 0.15
    ecart = o["ecartTexte"] if fini(o.get("ecartTexte")) else rayon * 0.4
    fin2 = au(ax, ay, rayon + prol)
    return {
        "angle": d["angle"], "rayon": rayon, "sweep": 1 if ax * by - ay * bx > 0 else 0,
        "debut": au(ax, ay, rayon), "fin": au(bx, by, rayon),
        "demiDroite": [dep[0], dep[1], fin2[0], fin2[1]], "texte": au(mx, my, rayon + ecart),
    }


# ---------- aimantation ----------

def aimanter(curseur, depart, points, options=None):
    """Position du curseur après aimantation. Seuils en pixels ÉCRAN (divisés par le zoom pour passer en pixels image)."""
    o = _dico(options)
    cx = curseur[0]
    cy = curseur[1]
    zoom = o["zoom"] if fini(o.get("zoom")) and o["zoom"] > 0 else 1
    sPoint = (o["seuilPoint"] if fini(o.get("seuilPoint")) else 10) / zoom
    sAlign = (o["seuilAlignement"] if fini(o.get("seuilAlignement")) else 6) / zoom
    sAngle = o["seuilAngle"] if fini(o.get("seuilAngle")) else 5
    liste = [p for p in points if isinstance(p, dict) and fini(p.get("x")) and fini(p.get("y"))] if _liste(points) else []

    def surPoint(x, y):  # point existant le plus proche, dans le seuil
        meilleur = None
        dMin = math.inf
        for p in liste:
            d = math.hypot(p["x"] - x, p["y"] - y)
            if d <= sPoint and d < dMin:
                dMin = d
                meilleur = p
        if meilleur is None:
            return None
        return {"x": meilleur["x"], "y": meilleur["y"], "cible": {"type": "point", "id": meilleur.get("id")}}

    axeO = o.get("axe")
    # Contrainte à l'axe (Maj) : le curseur est projeté sur la droite de direction o.axe passant par le point de départ.
    # Les points existants restent accrocheurs (sous le curseur ou sous sa projection) : pas de point doublon.
    if _liste(axeO) and len(axeO) >= 2 and fini(axeO[0]) and fini(axeO[1]) and _liste(depart) and point(depart):
        n = math.hypot(axeO[0], axeO[1])
        if n > 0:
            ux = axeO[0] / n
            uy = axeO[1] / n
            t = (cx - depart[0]) * ux + (cy - depart[1]) * uy
            x = depart[0] + propre(t * ux)
            y = depart[1] + propre(t * uy)
            pris = surPoint(cx, cy) or surPoint(x, y)
            if pris:
                return pris
            angle = _modJs(_modJs(math.atan2(-(y - depart[1]), x - depart[0]) / RAD, 360) + 360, 360)
            return {"x": x, "y": y, "cible": None if t == 0 else {"type": "angle", "angle": propre(angle)}}

    # 1) point existant (même avec Maj)
    pris = surPoint(cx, cy)
    if pris:
        return pris
    if o.get("desactive"):
        return {"x": cx, "y": cy, "cible": None}

    # 2) angle par rapport au point de départ (longueur conservée) ; angle mesuré y vers le haut, de 0 à 360
    angle = None
    longueur = 0
    if _liste(depart) and point(depart):
        dx = cx - depart[0]
        dy = -(cy - depart[1])
        longueur = math.hypot(dx, dy)
        if longueur > 0:
            brut = _modJs(_modJs(math.atan2(dy, dx) / RAD, 360) + 360, 360)
            droit = _arrondirJs(brut / 90) * 90
            if abs(brut - droit) <= sAngle:
                angle = droit
            elif o.get("pas15"):
                angle = _arrondirJs(brut / 15) * 15
            if angle is not None:
                angle = _modJs(_modJs(angle, 360) + 360, 360)

    # 3) angle retenu : on va à l'intersection avec un alignement proche, sans jamais quitter la direction
    if angle is not None:
        c = math.cos(angle * RAD)
        s = math.sin(angle * RAD)
        t0 = (cx - depart[0]) * c - (cy - depart[1]) * s
        croise = None
        eMin = math.inf
        for p in liste:
            for axe in ("x", "y"):
                comp = c if axe == "x" else -s  # composante de la direction, repère image
                if abs(p[axe] - (cx if axe == "x" else cy)) > sAlign or abs(comp) < 1e-9:
                    continue
                t = (p[axe] - depart[0 if axe == "x" else 1]) / comp
                e = abs(t - t0)
                if t <= 0 or e > 2 * sAlign or e >= eMin:
                    continue
                eMin = e
                croise = {"x": p["x"] if axe == "x" else depart[0] + propre(t * c),
                          "y": p["y"] if axe == "y" else depart[1] - propre(t * s),
                          "cible": {"type": "alignement", "axe": axe, "id": p.get("id")}}
        return croise or {"x": depart[0] + propre(longueur * c), "y": depart[1] - propre(longueur * s),
                          "cible": {"type": "angle", "angle": angle}}

    # 4) sans angle : alignement horizontal ou vertical avec un point existant
    align = None
    dMin = math.inf
    for p in liste:
        dx = abs(p["x"] - cx)
        dy = abs(p["y"] - cy)
        if dx <= sAlign and dx < dMin:
            dMin = dx
            align = {"x": p["x"], "y": cy, "cible": {"type": "alignement", "axe": "x", "id": p.get("id")}}
        if dy <= sAlign and dy < dMin:
            dMin = dy
            align = {"x": cx, "y": p["y"], "cible": {"type": "alignement", "axe": "y", "id": p.get("id")}}
    return align or {"x": cx, "y": cy, "cible": None}


# ---------- boucle de cotes ----------

def boucle(points, fleches, jeu):
    """Les flèches (de -> vers, ids de points) forment-elles un chemin du début du jeu à sa fin ?

    Chemin le plus court en largeur sur le graphe non orienté. Si la boucle est ouverte, « ouvertAu » est le point
    atteignable le plus éloigné du début du jeu.
    """
    liste = list(fleches) if _liste(fleches) else []
    tous = list(range(len(liste)))
    if not jeu or jeu.get("de") is None:
        return {"ferme": False, "ouvertAu": None, "horsBoucle": list(tous), "alEnvers": []}

    jeuDe = jeu["de"]
    jeuVers = jeu.get("vers")
    adjacence = {}

    def ajouter(a, b, i):
        adjacence.setdefault(a, []).append((b, i))

    for i, f in enumerate(liste):
        if not f or f.get("de") == f.get("vers"):
            continue
        ajouter(f.get("de"), f.get("vers"), i)
        ajouter(f.get("vers"), f.get("de"), i)

    # largeur d'abord depuis jeu.de
    parent = {jeuDe: None}  # id -> (point précédent, flèche empruntée)
    distance = {jeuDe: 0}
    file = [jeuDe]
    t = 0
    while t < len(file):
        a = file[t]
        t += 1
        for voisin, i in adjacence.get(a, []):
            if voisin in distance:
                continue
            distance[voisin] = distance[a] + 1
            parent[voisin] = (a, i)
            file.append(voisin)

    ferme = jeuVers != jeuDe and jeuVers in distance
    bout = jeuDe
    if ferme:
        bout = jeuVers
    else:
        pos = {p.get("id"): p for p in (points if _liste(points) else []) if isinstance(p, dict) and fini(p.get("x")) and fini(p.get("y"))}
        cible = pos.get(jeuVers)

        def proche(ident):
            p = pos.get(ident)
            return math.hypot(p["x"] - cible["x"], p["y"] - cible["y"]) if cible and p else 0

        dMax = -1
        for ident, d in distance.items():
            if d > dMax or (d == dMax and proche(ident) < proche(bout)):
                dMax = d
                bout = ident

    surChemin = set()
    alEnvers = []
    ident = bout
    while parent.get(ident) is not None:
        avant, i = parent[ident]
        surChemin.add(i)
        f = liste[i]  # parcours avant -> id : à l'envers si la flèche part de id et arrive à avant
        if f.get("de") == ident and f.get("vers") == avant:
            alEnvers.append(i)
        ident = avant
    alEnvers.sort()
    horsBoucle = [i for i in tous if i not in surChemin]
    return {"ferme": ferme, "ouvertAu": None if ferme else bout, "horsBoucle": horsBoucle, "alEnvers": alEnvers}


# ---------- images gardées ----------

def clesAPurger(entrees, protegees, maxi):
    """Clés des images à supprimer : on garde les `maxi` plus récentes (sans date = la plus ancienne) et les `protegees`."""
    liste = [e for e in (entrees if _liste(entrees) else []) if isinstance(e, dict) and e.get("cle") is not None]
    gardees = {c for c in (protegees if _liste(protegees) else []) if c is not None}
    recentes = [{"cle": e["cle"], "date": e["date"] if fini(e.get("date")) else 0, "i": i} for i, e in enumerate(liste)]
    recentes.sort(key=lambda e: (-e["date"], e["i"]))
    nb = 0 if not (isinstance(maxi, (int, float)) and not isinstance(maxi, bool)) or maxi != maxi else (
        len(recentes) if maxi == math.inf else max(0, int(maxi)))
    for e in recentes[:nb]:
        gardees.add(e["cle"])
    return [e["cle"] for e in recentes if e["cle"] not in gardees]


# ---------- noms et identifiants ----------

def nomSuivant(points):
    """« A » ... « Z », « AA », « AB »... : premier nom non utilisé."""
    pris = {(p.get("nom") if isinstance(p, dict) else p) for p in (points if _liste(points) else [])}
    n = 0
    while True:
        nom = ""
        k = n
        while True:
            nom = chr(65 + (k % 26)) + nom
            k = k // 26 - 1
            if k < 0:
                break
        if nom not in pris:
            return nom
        n += 1


def idSuivant(points):
    """« P1 », « P2 »... : premier identifiant libre."""
    pris = {(p.get("id") if isinstance(p, dict) else p) for p in (points if _liste(points) else [])}
    n = 1
    while ("P" + str(n)) in pris:
        n += 1
    return "P" + str(n)


def coteEtiquette(m, n, voisins):
    """Côté (+1 ou -1 le long de la normale n) où poser une étiquette au point m, à l'opposé des centres voisins."""
    somme = 0
    for c in (voisins if _liste(voisins) else []):
        dx = c[0] - m[0]
        dy = c[1] - m[1]
        d = math.hypot(dx, dy)
        if d > 0:
            somme += (dx * n[0] + dy * n[1]) / (d * d)
    return -1 if somme > 1e-12 else 1
