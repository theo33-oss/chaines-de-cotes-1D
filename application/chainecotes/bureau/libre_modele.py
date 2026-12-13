"""Mode « Libre » du bureau : modèle sans Qt qui garde le plan (points, flèches) et le tableau des maillons d'accord.

Travaille sur `probleme` (dict de l'étude) et son bloc facultatif `probleme["plan"]`, au format du fichier d'étude
(`lien` = rang du maillon à partir de 0). Port de la synchronisation plan <-> tableau de docs/js/libre.js ; tout le calcul
vient de services/librecalc.py. Les champs internes du site (liaisonAuto, memoire, cote vue) restent dans la classe, jamais
dans le plan : projet_io refuse les clés inconnues.

Repère : pixels de l'image, y vers le bas (comme la scène Qt). Toute insertion ou suppression de maillon passe par
state.recalerPlan. Le dernier maillon du tableau n'est jamais supprimé (une chaîne en garde au moins un) : il reste alors
sans flèche.
"""

from __future__ import annotations

import math

from chainecotes.bureau import state
from chainecotes.services import librecalc as C
from chainecotes.services import projet_io

MAX_ELEMENTS = 200  # points, flèches (limite du fichier d'étude)
LARGEUR_DEFAUT, HAUTEUR_DEFAUT = 1000, 700  # grille sans image
ARRONDI_DEFAUT = 0.1


def libreDispo(probleme: dict | None = None) -> bool:
    """Le mode Libre ne gère qu'une cote condition (comme libreDispo du site) : indisponible avec une seconde cote condition."""
    return not (probleme if probleme is not None else state.probleme()).get("condition2")


def _r2(x: float) -> float:
    """Math.round(x * 100) / 100 du JS."""
    return math.floor(x * 100 + 0.5) / 100


def _bornes(x: float, a: float, b: float) -> float:
    return min(max(x, a), b)


def _vide(x) -> bool:
    """Cote « vide » du tableau : absente ou nulle (le fichier exige un nombre, le bureau écrit 0)."""
    return x is None or x == 0


class ModeleLibre:
    """Plan et tableau synchronisés pour un problème donné (dict condition, reglages, maillons et, facultatif, plan)."""

    def __init__(self, probleme: dict):
        self.probleme = probleme
        self._vierge = {"axe": "h", "points": [], "fleches": []}  # plan non encore écrit dans l'étude
        self._interne: dict[int, tuple[dict, dict]] = {}  # id(flèche) -> (flèche, {"liaisonAuto", "memoire"})
        self._vu: dict[int, float | None] = {}  # id(flèche) -> cote du tableau à la dernière mise d'aplomb
        self._vuSA: dict[int, tuple] = {}  # id(flèche) -> (sens, angle) du tableau à la dernière mise d'aplomb
        self.remarque = ""  # compte rendu de la dernière synchronisation du tableau (sens ou angle remis d'aplomb)
        self.ligneADessiner: int | None = None  # rang de la ligne à laquelle la prochaine flèche sera rattachée

    # ----- accès au plan et au tableau -----

    @property
    def plan(self) -> dict:
        """Bloc « plan » de l'étude (un plan vide, pas encore écrit dans l'étude, s'il n'y en a pas)."""
        return self.probleme.get("plan") or self._vierge

    def _ecrire(self) -> dict:
        """Le plan, attaché à l'étude (le bloc « plan » n'apparaît dans le fichier qu'à la première modification)."""
        if not self.probleme.get("plan"):
            self.probleme["plan"] = self._vierge
        return self.probleme["plan"]

    @property
    def points(self) -> list[dict]:
        return self.plan["points"]

    @property
    def fleches(self) -> list[dict]:
        return self.plan["fleches"]

    @property
    def maillons(self) -> list[dict]:
        return self.probleme["maillons"]

    @property
    def echelle(self):
        return self.plan.get("echelle")

    @property
    def jeu(self):
        return self.plan.get("jeu")

    @property
    def parallele(self) -> bool:
        return self.plan.get("parallele") is not False

    @property
    def arrondi(self):
        """Pas d'arrondi des cotes en mm (0,1 si absent du plan ; None : aucun arrondi)."""
        p = self.plan
        return p["arrondi"] if "arrondi" in p else ARRONDI_DEFAUT

    def dimensions(self) -> tuple[int, int]:
        im = self.plan.get("image")
        return (im["largeur"], im["hauteur"]) if im else (LARGEUR_DEFAUT, HAUTEUR_DEFAUT)

    def pointPar(self, identifiant) -> dict | None:
        return next((p for p in self.points if p["id"] == identifiant), None)

    def nomPoint(self, identifiant) -> str:
        p = self.pointPar(identifiant)
        return (p.get("nom") or p["id"]) if p else "?"

    def ligneDe(self, f: dict) -> dict | None:
        """Maillon du tableau relié à la flèche (None sans lien)."""
        lien = f.get("lien")
        return self.maillons[lien] if isinstance(lien, int) and 0 <= lien < len(self.maillons) else None

    def aLigne(self, f: dict) -> bool:
        return not f.get("liaison") and self.ligneDe(f) is not None

    def _i(self, f: dict) -> dict:
        """Champs internes d'une flèche (hors plan)."""
        e = self._interne.get(id(f))
        if e is None or e[0] is not f:
            e = self._interne[id(f)] = (f, {})
        return e[1]

    def controler(self) -> dict:
        """Relit l'étude comme un fichier (export puis import par projet_io) : ErreurChaine si le plan est refusé."""
        return projet_io.importerProjet(projet_io.exporterProjet(self.probleme))

    # ----- calcul d'une flèche -----

    def axeU(self) -> list:
        a = self.pointPar(self.jeu["de"]) if self.jeu else None
        b = self.pointPar(self.jeu["vers"]) if self.jeu else None
        return C.orienterAxe(self.plan["axe"], [a["x"], a["y"]] if a else None, [b["x"], b["y"]] if b else None, self.echelle)

    def _options(self) -> dict:
        return {"parallele": self.parallele, "arrondi": self.arrondi}

    def calculer(self, f: dict, u=None) -> dict:
        a, b = self.pointPar(f["de"]), self.pointPar(f["vers"])
        return C.maillonDeFleche([a["x"], a["y"]], [b["x"], b["y"]], self.echelle, u or self.axeU(), self._options())

    def tolCote(self) -> float:
        """Écart toléré entre une cote écrite et la mesure du dessin : demi-pas d'arrondi, plus l'arrondi des coordonnées."""
        pas = self.arrondi
        e = self.echelle
        return (pas / 2 if C.fini(pas) and pas > 0 else 0) + 0.005 + 0.01 * (e if C.fini(e) else 0)

    def _complet(self, f: dict) -> bool:
        return self.pointPar(f["de"]) is not None and self.pointPar(f["vers"]) is not None

    def boucleCourante(self, u=None):
        """Boucle de cotes du plan (None sans jeu). Une liaison qui compte sur l'axe ne sert pas de chemin."""
        j = self.jeu
        if not (j and self.pointPar(j["de"]) and self.pointPar(j["vers"])):
            return None
        axe = u or self.axeU()
        liste = [
            {"de": f["de"], "vers": f["de"]} if f.get("liaison") and self._complet(f) and self.calculer(f, axe)["compte"]
            else {"de": f["de"], "vers": f["vers"]}
            for f in self.fleches
        ]
        return C.boucle(self.points, liste, j)

    def etatBoucle(self) -> tuple[str, str]:
        """Niveau (« info », « succes », « avertissement ») et phrase d'état de la boucle ; ("", "") sans aucun point."""
        if not self.points:
            return "", ""
        j = self.jeu
        if not (j and self.pointPar(j["de"]) and self.pointPar(j["vers"])):
            return "info", "Pas de jeu : avec l'outil Jeu (J), tirez la flèche de la cote condition entre deux points."
        bc = self.boucleCourante()
        hors = sum(1 for i in bc["horsBoucle"] if not self.fleches[i].get("liaison"))  # les liaisons ne comptent pas
        fin = f" {hors} flèche(s) hors boucle : comptées dans le calcul (en orange)." if hors else ""
        if not bc["ferme"]:
            return "avertissement", f"Boucle ouverte au point {self.nomPoint(bc['ouvertAu'])}.{fin}"
        if bc["alEnvers"]:
            fin += f" {len(bc['alEnvers'])} parcourue(s) à l'envers (en tirets)."
        return "succes", "Boucle fermée : les maillons relient les deux bouts du jeu." + fin

    def enAttente(self, f: dict) -> bool:
        """Maillon dessiné qui attend sa cote (« ? » sur le plan). Une cote 0 avec une tolérance (défaut géométrique,
        0 ± t/2) est voulue : elle n'attend rien."""
        if not self.aLigne(f):
            return False
        ligne = self.ligneDe(f)
        return _vide(ligne.get("cote")) and all(_vide(ligne.get(c)) for c in ("es", "ei")) and not ligne.get("iso")

    def cotesASaisir(self) -> list[str]:
        """Noms des maillons en attente de cote : le calcul est refusé tant qu'il y en a."""
        return [self.ligneDe(f).get("nom") or f"M{f['lien'] + 1}" for f in self.fleches if self.enAttente(f)]

    def refusCalcul(self) -> str:
        """Message qui refuse le calcul et nomme les maillons sans cote ('' si aucun)."""
        noms = self.cotesASaisir()
        return (f"cote(s) à saisir (« ? » sur le plan) : {', '.join(noms)}. "
                "Saisissez-les au tableau ou étalonnez le plan.") if noms else ""

    def apercu(self, a, b) -> dict:
        """Ce que donnerait une flèche a -> b (pixels image) : mêmes axe, arrondi et projection que la future cote."""
        return C.maillonDeFleche(a, b, self.echelle, self.axeU(), self._options())

    # ----- tableau : lignes -----

    def _recaler(self, nouveauRang) -> None:
        """state.recalerPlan, appliqué à CE problème (celui de state ou un autre)."""
        courant = state.probleme()
        if courant is self.probleme:
            state.recalerPlan(nouveauRang)
            return
        state.v["probleme"] = self.probleme
        try:
            state.recalerPlan(nouveauRang)
        finally:
            state.v["probleme"] = courant

    def nomMaillonDefaut(self) -> str:
        pris = {m.get("nom") for m in self.maillons}
        n = len(self.maillons) + 1
        while f"Maillon {n}" in pris:
            n += 1
        return f"Maillon {n}"

    def _ligneNeuve(self, nom: str, sens: str, cote, angle) -> dict:
        tref = self.probleme.get("reglages", {}).get("tref", 20.0)
        ligne = {"nom": nom, "sens": sens, "cote": float(cote) if cote is not None else 0.0, "iso": None,
                 "es": 0.0, "ei": 0.0, "loi": "normale", "materiau": None, "alpha": None, "tservice": tref}
        if angle:
            ligne["angle"] = angle
        return ligne

    def insererMaillon(self, rang: int, ligne: dict | None = None) -> int:
        """Insère un maillon au rang donné (ajouté à la fin si rang est trop grand) ; les liens suivent. Sortie : son rang."""
        rang = _bornes(rang, 0, len(self.maillons))
        self._recaler(lambda k: k + 1 if k >= rang else k)
        self.maillons.insert(rang, ligne if ligne is not None else self._ligneNeuve(self.nomMaillonDefaut(), "+", 0.0, 0))
        return rang

    def retirerMaillons(self, rangs) -> None:
        """Supprime des maillons du tableau ; les flèches reliées perdent leur lien, les autres liens suivent.

        Le dernier maillon restant n'est pas supprimé (la chaîne en garde au moins un) : il perd seulement sa flèche."""
        rangs = sorted({r for r in rangs if 0 <= r < len(self.maillons)})
        if not rangs:
            return
        garde = rangs[0] if len(rangs) >= len(self.maillons) else None
        a_retirer = [r for r in rangs if r != garde]
        for r in reversed(a_retirer):
            del self.maillons[r]

        def nouveau(k):
            if k == garde or k in a_retirer:
                return None
            return k - sum(1 for r in a_retirer if r < k)

        self._recaler(nouveau)

    def echangerMaillons(self, i: int, j: int) -> None:
        """Échange deux maillons du tableau (monter, descendre) ; les liens suivent."""
        n = len(self.maillons)
        if i == j or not (0 <= i < n and 0 <= j < n):
            return
        self.maillons[i], self.maillons[j] = self.maillons[j], self.maillons[i]
        self._recaler(lambda k: j if k == i else (i if k == j else k))

    # ----- remise d'aplomb -----

    def ecrireGeometrie(self, f: dict, u, bc, indice: int):
        """Sens et angle toujours remis d'aplomb ; la cote seulement tant qu'elle est vide ou égale à celle que le dessin écrivait."""
        if f.get("liaison"):
            return None
        ligne = self.ligneDe(f)
        if ligne is None or not self._complet(f):
            return None
        m = self.calculer(f, u)
        sens = C.sensEffectif(m["sens"], indice, bc)
        if ligne.get("sens") != sens:
            ligne["sens"] = sens
        if (ligne.get("angle") or 0) != m["angle"]:
            if m["angle"]:
                ligne["angle"] = m["angle"]
            else:
                ligne.pop("angle", None)
        if m["cote"] is not None:
            vide = _vide(ligne.get("cote"))
            ecrite = f.get("coteEcrite")
            libre = vide or (ecrite is not None and ligne.get("cote") == ecrite)
            # cote saisie sur le plan (non arrondie) : tant que le dessin la donne au pas d'arrondi près, elle reste telle quelle
            tient = libre and not vide and m["longueurMm"] is not None and abs(m["longueurMm"] - ecrite) <= self.tolCote()
            if libre and not tient:
                if ligne.get("cote") != m["cote"]:
                    ligne["cote"] = float(m["cote"])
                f["coteEcrite"] = m["cote"]
                f["mesuree"] = True  # cote mesurée sur le dessin
            elif not libre:
                f["coteEcrite"] = None  # cote retapée à la main : le dessin ne l'écrase plus
                f.pop("mesuree", None)
        return m

    def majLiaisons(self, u=None) -> bool:
        """Une flèche qui ne compte pas devient une liaison (sans ligne) ; elle retrouve sa ligne dès qu'elle compte. Vrai : tableau changé."""
        change = False
        for f in list(self.fleches):
            if not self._complet(f):
                continue
            m = self.calculer(f, u)
            i = self._i(f)
            if f.get("liaison") and "liaisonAuto" not in i:
                i["liaisonAuto"] = not m["compte"]  # flèche lue d'un fichier
            if not m["compte"] and not f.get("liaison"):
                self.devenirLiaison(f, True)
                change = True
            elif m["compte"] and f.get("liaison") and i.get("liaisonAuto"):
                self.cesserLiaison(f, m)
                change = True
        return change

    def devenirLiaison(self, f: dict, auto: bool) -> None:
        ligne = self.ligneDe(f)
        i = self._i(f)
        if ligne is not None and not f.get("liaison"):
            i["memoire"] = {"nom": ligne.get("nom"), "cote": ligne.get("cote"), "coteEcrite": f.get("coteEcrite"),
                            "loi": ligne.get("loi"), "es": ligne.get("es"), "ei": ligne.get("ei"), "iso": ligne.get("iso")}
        if self.aLigne(f):
            self.retirerMaillons([f["lien"]])
        f["lien"] = None
        f["liaison"] = True
        f["coteEcrite"] = None
        f.pop("mesuree", None)
        i["liaisonAuto"] = auto

    def cesserLiaison(self, f: dict, m: dict) -> bool:
        i = self._i(f)
        mem = i.get("memoire") or {}
        gardee = not _vide(mem.get("cote")) and mem.get("cote") != mem.get("coteEcrite")  # cote retapée à la main
        cote = mem["cote"] if gardee else (m["cote"] if m["cote"] is not None else 0.0)
        ligne = self._ligneNeuve(mem.get("nom") or self.nomMaillonDefaut(), m["sens"], cote, m["angle"])
        for cle in ("loi", "es", "ei", "iso"):
            if mem.get(cle) not in (None, ""):
                ligne[cle] = mem[cle]
        self.maillons.append(ligne)
        f["lien"] = len(self.maillons) - 1
        f["coteEcrite"] = None if gardee or m["cote"] is None else m["cote"]
        self._marquerMesuree(f, f["coteEcrite"] is not None)
        f["liaison"] = False
        i["liaisonAuto"] = None
        i["memoire"] = None
        return True

    def recalculerTout(self, transitions: bool = True) -> None:
        """Remet d'aplomb sens, angle et cote de toutes les flèches.

        transitions faux (pendant un glissement de point) : aucune ligne n'est créée ni supprimée."""
        u = self.axeU()
        if transitions:
            self.majLiaisons(u)
        bc = self.boucleCourante(u)
        for i, f in enumerate(self.fleches):
            self.ecrireGeometrie(f, u, bc, i)
        self._noterCotes()

    def _noterCotes(self) -> None:
        self._vu = {id(f): (self.ligneDe(f) or {}).get("cote") if self.aLigne(f) else None for f in self.fleches}
        self._vuSA = {id(f): (self.ligneDe(f).get("sens"), self.ligneDe(f).get("angle") or 0) for f in self.fleches if self.aLigne(f)}

    @staticmethod
    def _marquerMesuree(f: dict, oui: bool) -> None:
        """Drapeau « mesuree » du fichier : la cote de la ligne a été mesurée sur le dessin (absent : saisie)."""
        if oui:
            f["mesuree"] = True
        else:
            f.pop("mesuree", None)

    def estMesuree(self, f: dict) -> bool:
        """La cote affichée vient de la mesure du dessin (et non d'une saisie) : on l'écrit « ≈ »."""
        ligne = self.ligneDe(f) if self.aLigne(f) else None
        return bool(ligne and f.get("mesuree") and f.get("coteEcrite") is not None and ligne.get("cote") == f["coteEcrite"])

    def synchroniserTableau(self) -> list[dict]:
        """Une cote retapée dans le tableau (plan étalonné) redessine la flèche. Sortie : flèches modifiées.

        Un sens ou un angle retapé sur une ligne dessinée ne pilote pas le dessin : il sera remis d'aplomb, ce que dit `remarque`."""
        modifiees = []
        remis = []
        for f in self.fleches:
            if self.aLigne(f) and id(f) in self._vuSA:
                ligne = self.ligneDe(f)
                sens0, angle0 = self._vuSA[id(f)]
                angle = ligne.get("angle") or 0
                if ligne.get("sens") != sens0 or (angle != angle0 and angle != 0):
                    remis.append(ligne.get("nom") or f"M{f['lien'] + 1}")
                    self._vuSA[id(f)] = (ligne.get("sens"), angle)
        self.remarque = (f"Le sens et l'angle d'un maillon dessiné suivent sa flèche : {', '.join(f'« {n} »' for n in remis)} remis "
                         "d'aplomb. Pour les changer, déplacez les points sur le plan (l'angle : double-clic sur sa cote d'angle).") if remis else ""
        if not self.echelle:
            return modifiees
        for f in list(self.fleches):
            if not self.aLigne(f) or not self._complet(f) or id(f) not in self._vu:
                continue
            v = self.ligneDe(f).get("cote")
            if self._vu[id(f)] == v:
                continue
            self._vu[id(f)] = v
            if not C.fini(v) or v <= 0:
                continue
            m = self.calculer(f)
            if not m["compte"] or m["longueurMm"] is None or abs(m["longueurMm"] - v) <= self.tolCote():
                continue
            self.appliquerCote(f, v, True)
            modifiees.append(f)
        return modifiees

    # ----- création et suppression -----

    def creerPoint(self, x: float, y: float) -> dict | None:
        if len(self.points) >= MAX_ELEMENTS:
            return None
        L, H = self.dimensions()
        plan = self._ecrire()
        p = {"id": C.idSuivant(plan["points"]), "nom": C.nomSuivant(plan["points"]), "x": _r2(_bornes(x, 0, L)), "y": _r2(_bornes(y, 0, H))}
        plan["points"].append(p)
        return p

    def deplacerPoint(self, identifiant: str, x: float, y: float, transitions: bool = True) -> dict | None:
        """Déplace un point (bornes de l'image) et remet les flèches d'aplomb ; transitions faux : pendant un glissement."""
        p = self.pointPar(identifiant)
        if p is None:
            return None
        L, H = self.dimensions()
        self._ecrire()
        p["x"], p["y"] = _r2(_bornes(x, 0, L)), _r2(_bornes(y, 0, H))
        self.recalculerTout(transitions)
        return p

    def creerMaillon(self, deId: str, versId: str, saisie: float | None = None):
        """Crée la flèche et sa ligne (ou la rattache à `ligneADessiner`). Sortie : (flèche, maillon calculé) ou None.

        saisie : cote (mm) tapée au clavier, écrite telle quelle (le dessin ne l'arrondit pas).
        Flèche qui ne compte pas (perpendiculaire à l'axe) : liaison, sans ligne. L'appelant lance ensuite recalculerTout()."""
        if len(self.fleches) >= MAX_ELEMENTS or deId == versId or not self.pointPar(deId) or not self.pointPar(versId):
            return None
        plan = self._ecrire()
        f = {"de": deId, "vers": versId, "lien": None, "coteEcrite": None}
        m = self.calculer(f)
        if not m["compte"]:
            f["liaison"] = True
            self._i(f)["liaisonAuto"] = True
            plan["fleches"].append(f)
            return f, m
        rang = self.ligneADessiner
        if rang is not None and 0 <= rang < len(self.maillons):
            f["lien"] = rang
            self.ligneADessiner = None
            if saisie is not None:
                self.maillons[rang]["cote"] = float(saisie)
                f["coteEcrite"] = saisie
        else:
            cote = m["cote"] if saisie is None else float(saisie)
            self.maillons.append(self._ligneNeuve(self.nomMaillonDefaut(), m["sens"], cote, m["angle"]))
            f["lien"] = len(self.maillons) - 1
            f["coteEcrite"] = cote
            self._marquerMesuree(f, saisie is None and cote is not None)
        plan["fleches"].append(f)
        return f, m

    def arriveeALongueur(self, deId: str, visee, longueur: float) -> str:
        """Point d'arrivée d'une cote de `longueur` mm partie de deId vers `visee` (pixels image) : point existant à un pixel, sinon créé.

        ValueError (message à montrer) : plan non étalonné, longueur ou direction inutilisable, point hors du plan."""
        dep = self.pointPar(deId)
        if not C.fini(self.echelle) or self.echelle <= 0:
            raise ValueError("Plan non étalonné : étalonnez-le (E) avant de saisir une longueur au clavier.")
        if not C.fini(longueur) or longueur <= 0:
            raise ValueError("Longueur invalide : saisissez un nombre positif en mm.")
        q = C.pointALongueur([dep["x"], dep["y"]], list(visee), self.echelle, self.axeU(), longueur, self.parallele) if dep else None
        if q is None:
            raise ValueError("Aucune direction visée : écartez le pointeur du point de départ.")
        L, H = self.dimensions()
        x, y = _r2(q[0]), _r2(q[1])
        if not (0 <= x <= L and 0 <= y <= H):
            raise ValueError("Le point sortirait du plan.")
        for p in self.points:
            if p["id"] != deId and math.hypot(p["x"] - x, p["y"] - y) * self.echelle <= self.tolCote():
                return p["id"]
        p = self.creerPoint(x, y)
        if p is None:
            raise ValueError("Limite de points atteinte.")
        return p["id"]

    def finirMaillon(self, deId: str, versId: str, saisie: float | None = None) -> dict | None:
        """Crée le maillon de deId vers versId et met le tableau d'aplomb. Sortie : la flèche (None si refusée)."""
        cree = self.creerMaillon(deId, versId, saisie)
        if not cree:
            return None
        self.recalculerTout()
        return cree[0]

    def _retirerFleches(self, liste: list[dict]) -> None:
        rangs = [f["lien"] for f in liste if self.aLigne(f)]
        plan = self._ecrire()
        plan["fleches"] = [x for x in plan["fleches"] if not any(x is f for f in liste)]
        for f in liste:
            self._interne.pop(id(f), None)
            self._vu.pop(id(f), None)
            self._vuSA.pop(id(f), None)
        if rangs:
            self.retirerMaillons(rangs)

    def supprimerFleche(self, f: dict) -> None:
        self._retirerFleches([f])
        self.recalculerTout()

    def supprimerPoint(self, identifiant: str) -> None:
        touchees = [f for f in self.fleches if identifiant in (f["de"], f["vers"])]
        plan = self._ecrire()
        j = plan.get("jeu")
        if j and identifiant in (j["de"], j["vers"]):
            plan.pop("jeu")
        plan["points"] = [p for p in plan["points"] if p["id"] != identifiant]
        self._retirerFleches(touchees)
        self.recalculerTout()

    def supprimerJeu(self) -> None:
        self._ecrire().pop("jeu", None)
        self.recalculerTout()

    def supprimerSelection(self, elements) -> None:
        """Supprime d'un coup des éléments ("point", id) | ("fleche", flèche) | ("jeu", None) : un seul recalcul.
        Un point supprimé emporte ses flèches (et le jeu qui s'y attache)."""
        elements = list(elements)
        ids = {x for g, x in elements if g == "point"}
        choisies = [x for g, x in elements if g == "fleche"]
        plan = self._ecrire()
        touchees = [f for f in self.fleches if any(f is x for x in choisies) or f["de"] in ids or f["vers"] in ids]
        j = plan.get("jeu")
        if j and (any(g == "jeu" for g, _ in elements) or j["de"] in ids or j["vers"] in ids):
            plan.pop("jeu")
        plan["points"] = [p for p in plan["points"] if p["id"] not in ids]
        self._retirerFleches(touchees)
        self.recalculerTout()

    def effacerPlan(self) -> None:
        """Efface points, flèches, jeu et échelle (les lignes du tableau restent, sans flèche)."""
        plan = self._ecrire()
        plan["points"] = []
        plan["fleches"] = []
        plan.pop("jeu", None)
        plan["echelle"] = None
        plan["etalon"] = None
        self._interne.clear()
        self._vu.clear()
        self._vuSA.clear()
        self.recalculerTout()

    def poserJeu(self, deId: str, versId: str) -> None:
        """Pose le jeu (de -> vers) : le sens des flèches et les liaisons sont recalculés."""
        if deId == versId or not self.pointPar(deId) or not self.pointPar(versId):
            raise ValueError("Jeu impossible : deux points différents du plan sont nécessaires.")
        self._ecrire()["jeu"] = {"de": deId, "vers": versId}
        self.recalculerTout()

    def retirerDuTableau(self, f: dict) -> None:
        """Flèche hors boucle : « Retirer du tableau » en fait une liaison (sa ligne est supprimée)."""
        if f.get("liaison"):
            return
        self.devenirLiaison(f, False)
        self.recalculerTout(False)

    def rendreAuTableau(self, f: dict) -> bool:
        """Redonne une ligne à une liaison. Faux si la flèche est perpendiculaire à l'axe (elle ne peut pas être un maillon)."""
        if not f.get("liaison") or not self._complet(f):
            return False
        m = self.calculer(f)
        if not m["compte"]:
            return False
        self.cesserLiaison(f, m)
        self.recalculerTout()
        return True

    def retourner(self, f: dict | None) -> None:
        """Inverse la flèche f (None : le jeu). Le sens des autres flèches peut changer avec le chemin de la boucle."""
        cible = f if f is not None else self.jeu
        if not cible:
            return
        self._ecrire()
        cible["de"], cible["vers"] = cible["vers"], cible["de"]
        self.recalculerTout()

    # ----- réglages du plan -----

    def definirAxe(self, axe: str) -> None:
        if axe not in ("h", "v"):
            raise ValueError("Axe : « h » ou « v ».")
        self._ecrire()["axe"] = axe
        self.recalculerTout()

    def definirParallele(self, oui: bool) -> None:
        plan = self._ecrire()
        if oui:
            plan.pop("parallele", None)
        else:
            plan["parallele"] = False
        self.recalculerTout()

    def definirArrondi(self, pas) -> None:
        """Pas d'arrondi des cotes en mm ; None : aucun arrondi."""
        plan = self._ecrire()
        if pas == ARRONDI_DEFAUT:
            plan.pop("arrondi", None)
        else:
            plan["arrondi"] = pas
        self.recalculerTout()

    # ----- image du plan -----

    def definirImage(self, meta: dict) -> str:
        """Image du plan {nom, largeur, hauteur, empreinte}. Une AUTRE image que l'ancienne (ou une autre taille) efface l'échelle
        et l'étalonnage : sortie = avertissement à montrer ('' si rien n'a été effacé)."""
        plan = self._ecrire()
        ancien = plan.get("image")
        memeImage = bool(ancien) and ancien.get("empreinte") == meta["empreinte"]
        plan["image"] = {k: meta[k] for k in ("nom", "largeur", "hauteur", "empreinte")}
        if plan.get("echelle") and not memeImage:
            plan["echelle"] = None
            plan["etalon"] = None
            return "L'échelle n'a pas été recalculée : réétalonnez ce plan."
        return ""

    def retirerImage(self) -> None:
        """Le plan revient à la grille ; l'échelle (en mm par pixel) reste."""
        if self.plan.get("image"):
            self._ecrire()["image"] = None

    # ----- avertissements -----

    def avertissementJeu(self) -> str:
        """Jeu vertical ou oblique par rapport à l'axe du plan ('' sinon)."""
        j = self.jeu
        a = self.pointPar(j["de"]) if j else None
        b = self.pointPar(j["vers"]) if j else None
        return C.avertissementJeu(self.plan["axe"], [a["x"], a["y"]], [b["x"], b["y"]]) if a and b else ""

    def jeuDessine(self, u=None):
        """Jeu dessiné en mm, projeté sur l'axe (None : plan non étalonné, jeu absent ou perpendiculaire à l'axe)."""
        j = self.jeu
        a = self.pointPar(j["de"]) if j else None
        b = self.pointPar(j["vers"]) if j else None
        if not (a and b and self.echelle):
            return None
        m = C.maillonDeFleche([a["x"], a["y"]], [b["x"], b["y"]], self.echelle, u or self.axeU(), {"parallele": True, "arrondi": None})
        return (1 if m["sens"] == "+" else -1) * m["longueurMm"] if m["compte"] else None

    def avertissementSomme(self) -> str:
        """Boucle fermée dont le tableau ne donne pas le jeu dessiné (flèches hors boucle, cote retapée...) ; '' sinon."""
        u = self.axeU()
        bc = self.boucleCourante(u)
        if not (bc and bc["ferme"]):
            return ""
        hors = sum(1 for i in bc["horsBoucle"] if i < len(self.fleches) and not self.fleches[i].get("liaison"))
        termes = [{"sens": x.get("sens"), "cote": x.get("cote"), "angle": x.get("angle") or 0} for x in self.maillons]
        return C.avertissementSomme(termes, self.jeuDessine(u), self.tolCote(), hors)

    def avertissementEtalonnage(self) -> str:
        """Étalonnage fait sur moins de 200 px ('' sinon)."""
        q = self.plan.get("etalon")
        return C.avertissementEtalonnage(q[0:2], q[2:4]) if self.echelle and q else ""

    # ----- étalonnage -----

    def etalonner(self, p1, p2, mm: float) -> float:
        """Étalonne le plan : deux points de l'image et la distance réelle (mm). ValueError si impossible. Sortie : mm par pixel."""
        echelle = C.etalonner(p1, p2, mm)
        plan = self._ecrire()
        plan["echelle"] = echelle
        plan["etalon"] = [p1[0], p1[1], p2[0], p2[1], mm]
        self.recalculerTout()
        return echelle

    # ----- cotes pilotantes et angles -----

    def viserCote(self, f: dict, n: float) -> dict:
        """Nouveau point d'arrivée pour que la flèche mesure n mm : {"nouveau": [x, y]} ou {"raison": ...}."""
        if not self.echelle:
            return {"raison": "plan non étalonné : le dessin n'est pas déplacé"}
        a, b, u = self.pointPar(f["de"]), self.pointPar(f["vers"]), self.axeU()
        q = C.pointPourCote([a["x"], a["y"]], [b["x"], b["y"]], self.echelle, u, n, self.parallele)
        if not q:
            return {"raison": "flèche de longueur nulle : le dessin n'est pas déplacé"}
        L, H = self.dimensions()
        nouveau = [_r2(q[0]), _r2(q[1])]
        if nouveau[0] < 0 or nouveau[0] > L or nouveau[1] < 0 or nouveau[1] > H:
            return {"raison": "le point sortirait du plan : le dessin n'est pas déplacé"}
        m = C.maillonDeFleche([a["x"], a["y"]], nouveau, self.echelle, u, {**self._options(), "arrondi": None})
        if not m["compte"]:
            return {"raison": "la flèche deviendrait perpendiculaire à l'axe (liaison) : le dessin n'est pas déplacé"}
        return {"nouveau": nouveau}

    def _entrainer(self, f: dict, nouveau) -> dict:
        """L'arrivée de f va en `nouveau` et emporte, de la même translation, les points qui en dépendent (pointsEntraines).

        Sortie : {"positions": {id: [x, y]}, "boucle"} ou {"raison"} si un point entraîné sortirait du plan."""
        b = self.pointPar(f["vers"])
        dx, dy = nouveau[0] - b["x"], nouveau[1] - b["y"]
        i = next(k for k, g in enumerate(self.fleches) if g is f)
        e = C.pointsEntraines(self.fleches, i)
        L, H = self.dimensions()
        positions = {}
        for ident in e["ids"]:
            p = self.pointPar(ident)
            if p is None:
                continue
            q = list(nouveau) if ident == f["vers"] else [_r2(p["x"] + dx), _r2(p["y"] + dy)]
            if q[0] < 0 or q[0] > L or q[1] < 0 or q[1] > H:
                return {"raison": f"le point {self.nomPoint(ident)}, entraîné, sortirait du plan : le dessin n'est pas déplacé"}
            positions[ident] = q
        return {"positions": positions, "boucle": e["boucle"]}

    def _poser(self, positions: dict) -> None:
        for ident, q in positions.items():
            p = self.pointPar(ident)
            p["x"], p["y"] = q

    def _empreinte(self, g: dict):
        ligne = self.ligneDe(g) if not g.get("liaison") else None
        return (g.get("liaison"), ligne.get("cote"), ligne.get("sens"), ligne.get("angle") or 0) if ligne else ("liaison", bool(g.get("liaison")))

    def appliquerCote(self, f: dict, n: float, depuisTableau: bool = False) -> dict | None:
        """Cote pilotante : la ligne reçoit n (mm) et le point d'arrivée est déplacé pour que la flèche mesure n, même direction.

        depuisTableau : la ligne porte déjà n. Sortie : {"deplace", "autres", "raison"} ou None si impossible."""
        ligne, a, b = self.ligneDe(f), self.pointPar(f["de"]), self.pointPar(f["vers"])
        if ligne is None or f.get("liaison") or not a or not b:
            return None
        m0 = self.calculer(f) if self.echelle else None
        dejaBon = bool(m0 and m0["longueurMm"] is not None and abs(m0["longueurMm"] - n) <= self.tolCote())
        if not depuisTableau and dejaBon and ligne.get("cote") == n:
            return {"deplace": False, "autres": 0, "raison": "inchangée"}
        viser = {} if dejaBon else self.viserCote(f, n)
        if viser.get("nouveau"):
            viser = self._entrainer(f, viser["nouveau"])  # les points qui dépendent de l'arrivée suivent : le jeu bouge
        deplace = bool(viser.get("positions"))
        avant = [(g, self._empreinte(g)) for g in self.fleches]
        self._ecrire()
        if not depuisTableau:
            ligne["cote"] = float(n)
        if deplace:
            self._poser(viser["positions"])
        f["coteEcrite"] = n if (deplace or dejaBon) else None  # si le dessin ne suit pas, la cote reste « tapée à la main »
        f.pop("mesuree", None)  # cote saisie
        self.recalculerTout()
        autres = sum(1 for g, cle in avant if g is not f and self._empreinte(g) != cle)
        return {"deplace": deplace, "autres": autres, "raison": viser.get("raison", ""),
                "entraines": len(viser["positions"]) - 1 if deplace else 0, "boucle": bool(viser.get("boucle"))}

    def appliquerAngle(self, f: dict, n: float) -> dict | None:
        """Angle saisi : la flèche pivote autour de son départ en gardant sa longueur. None si rien n'est modifié."""
        a, b = self.pointPar(f["de"]), self.pointPar(f["vers"])
        if not a or not b or f.get("liaison") or not self.aLigne(f) or self.parallele:
            return None  # cotes parallèles à l'axe : pas d'angle à modifier
        if abs(n - self.calculer(f)["angle"]) < 0.05:
            return None
        q = C.pointApresAngle([a["x"], a["y"]], [b["x"], b["y"]], n, self.axeU())
        if not q:
            return None
        L, H = self.dimensions()
        nouveau = [_r2(q[0]), _r2(q[1])]
        if nouveau[0] < 0 or nouveau[0] > L or nouveau[1] < 0 or nouveau[1] > H:
            return None
        ent = self._entrainer(f, nouveau)
        if "raison" in ent:
            return None
        avant = [(g, self._empreinte(g)) for g in self.fleches]
        self._ecrire()
        self._poser(ent["positions"])
        self.recalculerTout()
        return {"autres": sum(1 for g, cle in avant if g is not f and self._empreinte(g) != cle),
                "entraines": len(ent["positions"]) - 1, "boucle": ent["boucle"]}
