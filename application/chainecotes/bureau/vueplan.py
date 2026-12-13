"""Vue du plan du mode « Libre » : image ou grille, points, flèches, liaisons, jeu, cotes et arcs d'angle, et le dessin (outils).

Coordonnées de scène = pixels de l'image (y vers le bas), sans conversion. Les rayons, épaisseurs et polices restent constants
à l'écran quel que soit le zoom : les plumes sont « cosmétiques », les pastilles, pointes et textes ignorent la transformation
de la vue, et les cotes (décalage, rayon d'arc) sont recalculées quand le zoom change. La vue n'est jamais placée dans une
Section : Section.rafraichir() détruit ses widgets.

Outils : « maillon » (D) et « jeu » (J) en clic-clic avec aperçu élastique, « cotation » (C : coter deux points), « etalonner » (E),
« selection » (V : glisser un point, flèches du clavier, Suppr, clic sur une flèche). La cote ou l'angle se saisit sur place.
Touches P (poser un point) et F (flèche entre deux points choisis). Chaque changement passe par le modèle, puis la vue émet `modifie` (la page remet le tableau à jour).
"""

from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsView,
    QInputDialog,
    QLineEdit,
    QPushButton,
)

from chainecotes.bureau import state
from chainecotes.bureau.libre_modele import ModeleLibre
from chainecotes.services import librecalc as C

ZOOM_MIN, ZOOM_MAX = 0.02, 60.0
PAS_GRILLE = 50  # pixels image entre deux traits de la grille sans image
MARGE_SCENE = 1.0  # la scène déborde de l'image de cette fraction de sa taille de chaque côté (le plan se déplace librement)
RAYON_POINT = 4.5
SEUIL_GLISSE = 4  # pixels écran : en dessous, l'appui est un clic
PRISE_POINT, PRISE_FLECHE = 10, 6  # rayons de prise de la souris en pixels écran
OUTILS = {"maillon": "Maillon", "jeu": "Jeu", "cotation": "Cotation", "etalonner": "Étalonner", "selection": "Sélection"}
TOUCHES_OUTILS = {Qt.Key.Key_D: "maillon", Qt.Key.Key_J: "jeu", Qt.Key.Key_C: "cotation", Qt.Key.Key_E: "etalonner",
                  Qt.Key.Key_V: "selection"}
FLECHES_CLAVIER = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
AIDE_OUTILS = {
    "maillon": "Maillon : cliquez le départ puis l'arrivée de chaque flèche (l'arrivée devient le départ suivant). "
               "Plan étalonné : taper la longueur puis Entrée. Maj : suivre l'axe. P : poser un point. Échap, clic droit ou double-clic : terminer la chaîne.",
    "jeu": "Jeu : cliquez le départ puis l'arrivée de la flèche du jeu (ou glissez d'un point à l'autre). Échap : annuler.",
    "cotation": "Cotation : cliquez une cote pour la modifier, ou deux points pour les coter (la flèche est créée si elle manque).",
    "etalonner": "Étalonner : cliquez deux points dont vous connaissez la distance réelle. Échap : annuler.",
    "selection": "Sélection : cliquez un point ou une flèche ; glissez un point pour le déplacer ; Ctrl + clic : en ajouter ou en retirer ; "
                 "Maj ou Ctrl + glisser sur le fond : rectangle ; flèches du clavier : déplacer le point "
                 "(Maj : 10 px) ; deux points puis F : les relier ; Suppr : supprimer la sélection ; "
                 "double-clic sur une cote ou un angle : le modifier.",
}
CLAIR = {"page": "#F6F4FA", "feuille": "#FFFFFF", "grille": "#E2DDF1", "encre": "#2A1B4A", "point": "#3D246C", "plus": "#17692F",
         "moins": "#B3141F", "liaison": "#8E86AA", "jeu": "#B85C00", "hors": "#D9730D", "cote": "#5C4B99", "etiquette": (255, 255, 255, 215)}
SOMBRE = {"page": "#0F0C18", "feuille": "#1A1626", "grille": "#352E4D", "encre": "#EDE6F7", "point": "#EDE6F7", "plus": "#4CC77A",
          "moins": "#FF6B73", "liaison": "#B7ABD8", "jeu": "#FFB84D", "hors": "#FF8C1A", "cote": "#9F91CC", "etiquette": (26, 22, 38, 215)}


def couleurs() -> dict:
    """Palette du thème courant (les mêmes teintes que le thème du bureau : widgets.appliquerTheme)."""
    return SOMBRE if state.v.get("sombre") else CLAIR


def _r2(x: float) -> float:
    return math.floor(x * 100 + 0.5) / 100


def _nombre(x) -> str:
    return f"{x:g}".replace(".", ",")


def _entraines(r: dict) -> str:
    """Compte rendu des points emportés avec l'arrivée d'une flèche (cote ou angle piloté)."""
    if r.get("entraines"):
        return f" avec {r['entraines']} point(s) qui en dépendent"
    return " (une boucle de flèches relie ses deux bouts : la flèche voisine absorbe le changement)" if r.get("boucle") else ""


class _Etiquette(QGraphicsItem):
    """Texte de taille constante à l'écran, centré sur (position de scène + décalage en pixels écran), sur un fond léger."""

    def __init__(self, texte: str, police: QFont, encre: QColor, fond: QColor, decalage=(0.0, 0.0)):
        super().__init__()
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.texte, self.police, self.encre, self.fond = texte, police, encre, fond
        m = QFontMetricsF(police)
        self.l, self.h = m.horizontalAdvance(texte) + 6, m.height() + 2
        self._rect = QRectF(decalage[0] - self.l / 2, decalage[1] - self.h / 2, self.l, self.h)

    def boundingRect(self) -> QRectF:
        return self._rect

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.fillRect(self._rect, self.fond)
        painter.setFont(self.police)
        painter.setPen(self.encre)
        painter.drawText(self._rect, Qt.AlignmentFlag.AlignCenter, self.texte)


class _ChampLongueur(QLineEdit):
    """Longueur tapée pendant le tracé clic-clic. Aucune touche ne remonte à la vue : « 0 », « D » ou Suppr restent dans le champ."""

    valide = Signal(object)  # modificateurs au moment d'Entrée
    annule = Signal()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.valide.emit(event.modifiers())
        elif event.key() == Qt.Key.Key_Escape:
            self.annule.emit()
        else:
            super().keyPressEvent(event)
        event.accept()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        if event.reason() not in (Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason):
            self.annule.emit()


class _ChampCote(QLineEdit):
    """Cote ou angle saisi sur place. Tab passe à la cote suivante au lieu de changer de widget."""

    valide = Signal()
    annule = Signal()
    suivant = Signal(int)
    quitte = Signal()

    def event(self, event) -> bool:
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.suivant.emit(-1 if event.key() == Qt.Key.Key_Backtab else 1)
            return True
        return super().event(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.valide.emit()
        elif event.key() == Qt.Key.Key_Escape:
            self.annule.emit()
        else:
            super().keyPressEvent(event)
        event.accept()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        if event.reason() not in (Qt.FocusReason.PopupFocusReason, Qt.FocusReason.ActiveWindowFocusReason):
            self.quitte.emit()


class VuePlan(QGraphicsView):
    """Plan du mode Libre : `modele` (ModeleLibre) donne les points et flèches ; `recharger()` relit le modèle."""

    modifie = Signal()  # le plan ou le tableau a changé (la page remet les éditeurs à jour)
    statut = Signal(str)  # texte d'aide ou de compte rendu
    changement = Signal()  # outil ou bannière d'étalonnage changés
    selectionChangee = Signal()  # la sélection (ou le plan dessiné) a changé : le bouton « Supprimer » se met à jour
    flecheChoisie = Signal(int)  # rang du maillon de la flèche choisie (ligne du tableau)

    def __init__(self, modele: ModeleLibre | None = None, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.modele = modele
        self.image: QImage | None = None
        self.outil = "maillon"
        self.chaine: str | None = None  # id du point de départ de la flèche en cours (clic-clic)
        self.elements: list[tuple] = []  # sélection : ("point", id) | ("fleche", flèche) | ("jeu", None), un ou plusieurs
        self.proposeEtalon = False  # plan non étalonné après un maillon tracé : la page montre la bannière « Étalonner »
        self._etalon1: list | None = None
        self._geste: dict | None = None
        self.champLongueur: _ChampLongueur | None = None  # longueur en cours de saisie pendant le tracé
        self.champCote: _ChampCote | None = None  # cote ou angle en cours de saisie sur place
        self._edition: tuple | None = None  # (flèche, angle ?) du champ ci-dessus
        self.pas15 = False  # case « Aimanter à 15° » de la page
        self._curseur: QPointF | None = None
        self._apercu: list[QGraphicsItem] = []
        self._zones: list[tuple] = []
        self._ajuste = True  # tant que l'utilisateur n'a ni zoomé ni déplacé, la vue suit la taille du widget
        self._pan: QPointF | None = None
        self._zoomCotes = 0.0
        self._cotes: list[QGraphicsItem] = []
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing
                            | QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFrameShape(QGraphicsView.Shape.NoFrame)
        self.setMinimumSize(240, 200)
        self.boutonAjuster = QPushButton("Ajuster (0)", self)
        self.boutonAjuster.setObjectName("bouton")
        self.boutonAjuster.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.boutonAjuster.setToolTip("Montre tout le plan dans la vue (touche 0).")
        self.boutonAjuster.clicked.connect(self.ajuster)
        self.viewport().setMouseTracking(True)
        self._definirScene()
        self.recharger()

    @property
    def selection(self) -> tuple | None:
        """L'élément sélectionné quand il n'y en a qu'un (None sans sélection ou avec une sélection multiple)."""
        return self.elements[0] if len(self.elements) == 1 else None

    @selection.setter
    def selection(self, valeur: tuple | None) -> None:
        self.elements = [valeur] if valeur else []

    # ----- modèle, image, scène -----

    def definirModele(self, modele: ModeleLibre | None) -> None:
        """Nouveau modèle (autre étude) : la vue est ajustée au plan."""
        self._fermerLongueur()
        self._fermerCote()
        self.modele = modele
        self.chaine = self.selection = self._etalon1 = self._geste = None
        self.proposeEtalon = False
        self._definirScene()
        self.recharger()
        self.ajuster()

    def definirImage(self, image: QImage | None) -> None:
        self.image = image
        self.viewport().update()

    def dimensions(self) -> tuple[int, int]:
        return self.modele.dimensions() if self.modele else (1000, 700)

    def _definirScene(self) -> None:
        w, h = self.dimensions()
        self.scene().setSceneRect(QRectF(-w * MARGE_SCENE, -h * MARGE_SCENE, w * (1 + 2 * MARGE_SCENE), h * (1 + 2 * MARGE_SCENE)))

    def zoom(self) -> float:
        return max(self.transform().m11(), 1e-6)

    # ----- dessin du fond -----

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        c = couleurs()
        painter.fillRect(rect, QColor(c["page"]))
        w, h = self.dimensions()
        feuille = QRectF(0, 0, w, h)
        painter.fillRect(feuille, QColor(c["feuille"]))
        if self.image is not None and not self.image.isNull():
            painter.drawImage(feuille, self.image)
        else:
            plume = QPen(QColor(c["grille"]))
            plume.setCosmetic(True)
            painter.setPen(plume)
            for x in range(0, w + 1, PAS_GRILLE):
                painter.drawLine(QPointF(x, 0), QPointF(x, h))
            for y in range(0, h + 1, PAS_GRILLE):
                painter.drawLine(QPointF(0, y), QPointF(w, y))
        bord = QPen(QColor(c["liaison"]))
        bord.setCosmetic(True)
        painter.setPen(bord)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(feuille)

    # ----- éléments -----

    def _plume(self, couleur: str, largeur: float = 2.0, style=Qt.PenStyle.SolidLine) -> QPen:
        p = QPen(QColor(couleur), largeur, style)
        p.setCosmetic(True)
        return p

    def _police(self) -> QFont:
        f = QFont(self.font())
        f.setPixelSize(13)
        return f

    def _ajouter(self, item: QGraphicsItem, z: float, cotes: bool = False) -> QGraphicsItem:
        item.setZValue(z)
        self.scene().addItem(item)
        if cotes:
            self._cotes.append(item)
        return item

    def _ligne(self, a, b, plume: QPen, z: float, cotes: bool = False) -> None:
        item = QGraphicsLineItem(a[0], a[1], b[0], b[1])
        item.setPen(plume)
        self._ajouter(item, z, cotes)

    def _pointe(self, bout, angleDeg: float, couleur: str, z: float, cotes: bool = False) -> None:
        """Pointe de flèche de taille constante à l'écran, au point `bout`, tournée de angleDeg (repère image, y vers le bas)."""
        item = QGraphicsPolygonItem(QPolygonF([QPointF(0, 0), QPointF(-11, -4.5), QPointF(-11, 4.5)]))
        item.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        item.setBrush(QBrush(QColor(couleur)))
        item.setPen(QPen(Qt.PenStyle.NoPen))
        item.setPos(bout[0], bout[1])
        item.setRotation(angleDeg)
        self._ajouter(item, z, cotes)

    def _etiquette(self, texte: str, centre, couleur: str, z: float, decalage=(0.0, 0.0), cotes: bool = False) -> _Etiquette:
        c = couleurs()
        e = _Etiquette(texte, self._police(), QColor(couleur), QColor(*c["etiquette"]), decalage)
        e.setPos(centre[0], centre[1])
        self._ajouter(e, z, cotes)
        return e

    def recharger(self) -> None:
        """Relit le modèle et redessine tous les éléments (le zoom et la position de la vue ne changent pas)."""
        sc = self.scene()
        sc.clear()
        self._cotes, self._apercu, self._zones = [], [], []
        self._zoomCotes = 0.0
        self._definirScene()
        m = self.modele
        if self.champLongueur is not None and (m is None or not self.chaine or m.pointPar(self.chaine) is None):
            self._fermerLongueur()
        if self.elements:
            self.elements = [e for e in self.elements if m is not None and self._elementValide(m, e)]
        if m is not None:
            self._dessinerEtalon(m)
            self._dessinerLiaisonsEtFleches(m)
            self._dessinerJeu(m)
            self._dessinerPoints(m)
        self._dessinerCotes()
        self._majApercu()
        self._placerCote()
        self.viewport().update()
        self.selectionChangee.emit()

    @staticmethod
    def _elementValide(m: ModeleLibre, e: tuple) -> bool:
        t, x = e
        if t == "point":
            return m.pointPar(x) is not None
        if t == "fleche":
            return any(g is x for g in m.fleches)
        return bool(m.jeu)

    def _estSel(self, f: dict) -> bool:
        return any(t == "fleche" and x is f for t, x in self.elements)

    def _dessinerPoints(self, m: ModeleLibre) -> None:
        c = couleurs()
        for p in m.points:
            pastille = QGraphicsEllipseItem(-RAYON_POINT, -RAYON_POINT, 2 * RAYON_POINT, 2 * RAYON_POINT)
            pastille.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
            choisi = ("point", p["id"]) in self.elements or p["id"] == self.chaine
            pastille.setBrush(QBrush(QColor(c["jeu"] if choisi else c["feuille"])))
            pastille.setPen(QPen(QColor(c["point"]), 3.5 if choisi else 2))
            pastille.setPos(p["x"], p["y"])
            self._ajouter(pastille, 30)
            self._etiquette(p.get("nom") or p["id"], (p["x"], p["y"]), c["point"], 31, (11, -13))

    def _dessinerEtalon(self, m: ModeleLibre) -> None:
        """Segment d'étalonnage et sa longueur réelle (l'échelle en vient) ; pendant la saisie, le premier point posé."""
        c = couleurs()
        q = m.plan.get("etalon") if m.echelle else None
        bouts = [(q[0], q[1]), (q[2], q[3])] if q else []
        if q:
            self._ligne(bouts[0], bouts[1], self._plume(c["liaison"], 1.4, Qt.PenStyle.DashDotLine), 5)
            self._etiquette(f"étalon : {_nombre(q[4])} mm", ((q[0] + q[2]) / 2, (q[1] + q[3]) / 2), c["liaison"], 6, (0, 13))
        for p in bouts + ([tuple(self._etalon1)] if self._etalon1 else []):
            bague = QGraphicsEllipseItem(-3.5, -3.5, 7, 7)
            bague.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
            bague.setPen(QPen(QColor(c["liaison"]), 1.5))
            bague.setPos(p[0], p[1])
            self._ajouter(bague, 5)

    def _extremites(self, m: ModeleLibre, f: dict):
        a, b = m.pointPar(f["de"]), m.pointPar(f["vers"])
        return ([a["x"], a["y"]], [b["x"], b["y"]]) if a and b else (None, None)

    def _dessinerLiaisonsEtFleches(self, m: ModeleLibre) -> None:
        c = couleurs()
        bc = m.boucleCourante()
        for i, f in enumerate(m.fleches):
            a, b = self._extremites(m, f)
            if a is None or a == b:
                continue
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
            if f.get("liaison"):
                self._ligne(a, b, self._plume(c["liaison"], 1.6, Qt.PenStyle.DashLine), 10)
                continue
            r = m.calculer(f)
            couleur = c["plus"] if C.sensEffectif(r.get("sens"), i, bc) == "+" else c["moins"]  # le sens écrit au tableau
            if bc and i in bc["horsBoucle"]:
                couleur = c["hors"]
            if not r.get("compte", True):
                couleur = c["liaison"]
            envers = bool(bc and i in bc["alEnvers"])
            style = Qt.PenStyle.DashLine if envers else Qt.PenStyle.SolidLine
            self._ligne(a, b, self._plume(couleur, 4.5 if self._estSel(f) else 2.4, style), 12)
            self._pointe(b, ang, couleur, 13)
            ligne = m.ligneDe(f)
            if ligne is not None:
                nom = ligne.get("nom") or f"M{f['lien'] + 1}"
                mil = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                dx, dy = b[0] - a[0], b[1] - a[1]
                n = math.hypot(dx, dy) or 1
                nx, ny = -dy / n, dx / n
                if ny > 1e-9 or (abs(ny) <= 1e-9 and nx > 0):  # même côté que la normale des cotes : on pose le nom de l'autre
                    nx, ny = -nx, -ny
                self._etiquette(nom, mil, couleur, 14, (-nx * 15, -ny * 15))

    def _dessinerJeu(self, m: ModeleLibre) -> None:
        j = m.jeu
        if not j:
            return
        a, b = m.pointPar(j["de"]), m.pointPar(j["vers"])
        if not a or not b or (a["x"], a["y"]) == (b["x"], b["y"]):
            return
        c = couleurs()
        p, q = [a["x"], a["y"]], [b["x"], b["y"]]
        epais = 4.5 if any(t == "jeu" for t, _ in self.elements) else 3.0
        self._ligne(p, q, self._plume(c["jeu"], epais, Qt.PenStyle.DotLine), 11)
        self._pointe(q, math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])), c["jeu"], 13)
        nom = (m.probleme.get("condition") or {}).get("nom") or "Jeu"
        self._etiquette(nom, ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), c["jeu"], 14, (0, 15))

    # ----- cotes et arcs d'angle : dimensions en pixels écran, donc recalculées quand le zoom change -----

    def _dessinerCotes(self) -> None:
        for item in self._cotes:
            if item.scene() is not None:
                self.scene().removeItem(item)
        self._cotes = []
        self._zoomCotes = self.zoom()
        self._zones = []
        m = self.modele
        if m is None:
            return
        z = self._zoomCotes
        c = couleurs()
        police = QFontMetricsF(self._police())
        axe = m.axeU()
        bc = m.boucleCourante(axe)
        for i, f in enumerate(m.fleches):
            if f.get("liaison"):
                continue
            a, b = self._extremites(m, f)
            if a is None:
                continue
            r = m.calculer(f, axe)
            if not r.get("compte", True):
                continue
            ligne = m.ligneDe(f)
            valeur = ligne.get("cote") if ligne is not None and not (ligne.get("cote") in (None, 0)) else r.get("cote")
            texte = _nombre(valeur) if C.fini(valeur) and valeur != 0 else None
            if texte is None and ligne is not None:
                texte = "?" if m.enAttente(f) else "0"
            if texte and m.estMesuree(f):
                texte = "≈ " + texte  # cote mesurée sur le dessin, pas saisie
            boite = None
            if texte:
                boite = [(police.horizontalAdvance(texte) + 6) / z, (police.height() + 2) / z]
            options = {"ecart": 3 / z, "depassement": 5 / z, "boite": boite, "espace": 3 / z}
            # cotes parallèles : la ligne de cote suit l'axe et porte la projection ; sinon elle suit la flèche et porte sa longueur
            g = C.geometrieCoteAxe(a, b, axe, 26 / z, options) if m.parallele else C.geometrieCote(a, b, 26 / z, options)
            if g is None:
                continue
            teinte = c["hors"] if bc and i in bc["horsBoucle"] else c["cote"]
            plume = self._plume(teinte, 1.2)
            self._ligne(g["ligne"][:2], g["ligne"][2:], plume, 20, True)
            for rappel in g["rappels"]:
                self._ligne(rappel[:2], rappel[2:], plume, 20, True)
            ang = math.degrees(math.atan2(g["u"][1], g["u"][0]))
            self._pointe(g["ligne"][2:], ang, teinte, 21, True)
            self._pointe(g["ligne"][:2], ang + 180, teinte, 21, True)
            if texte and g["texte"]:
                self._zones.append((self._etiquette(texte, g["texte"], teinte, 22, cotes=True), "cote", f))
            if not m.parallele:
                self._dessinerAngle(m, f, a, b, axe, z, c, police)

    def _dessinerAngle(self, m: ModeleLibre, f: dict, a, b, axe, z: float, c: dict, police: QFontMetricsF) -> None:
        g = C.geometrieAngle(a, b, axe, 46 / z, {"ecartTexte": 14 / z, "prolongement": 6 / z})
        if g is None:
            return
        plume = self._plume(c["cote"], 1.2)
        self._ligne(g["demiDroite"][:2], g["demiDroite"][2:], self._plume(c["cote"], 1.0, Qt.PenStyle.DotLine), 20, True)
        a0 = math.atan2(g["debut"][1] - a[1], g["debut"][0] - a[0])
        a1 = math.atan2(g["fin"][1] - a[1], g["fin"][0] - a[0])
        delta = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi  # le petit arc (|angle| < 90°)
        chemin = QPainterPath()
        n = 24
        for i in range(n + 1):
            t = a0 + delta * i / n
            pt = QPointF(a[0] + g["rayon"] * math.cos(t), a[1] + g["rayon"] * math.sin(t))
            chemin.moveTo(pt) if i == 0 else chemin.lineTo(pt)
        arc = QGraphicsPathItem(chemin)
        arc.setPen(plume)
        self._ajouter(arc, 20, True)
        self._zones.append((self._etiquette(f"{_nombre(round(g['angle'], 1))}°", g["texte"], c["cote"], 22, cotes=True), "angle", f))

    # ----- zoom, déplacement, ajustement -----

    def ajuster(self) -> None:
        """Montre tout le plan (l'image, ou la grille) dans la vue."""
        w, h = self.dimensions()
        marge = 0.04
        self.fitInView(QRectF(-w * marge, -h * marge, w * (1 + 2 * marge), h * (1 + 2 * marge)), Qt.AspectRatioMode.KeepAspectRatio)
        self._ajuste = True
        self._apresZoom()

    def _apresZoom(self) -> None:
        if abs(self.zoom() - self._zoomCotes) > 1e-9:
            self._dessinerCotes()
        self._placerCote()

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802 : nom imposé par Qt
        super().scrollContentsBy(dx, dy)
        if getattr(self, "champCote", None) is not None:
            self._placerCote()

    def zoomer(self, facteur: float) -> None:
        """Zoom de `facteur` autour du pointeur (ou du centre) ; l'échelle reste entre ZOOM_MIN et ZOOM_MAX."""
        cible = min(max(self.zoom() * facteur, ZOOM_MIN), ZOOM_MAX)
        facteur = cible / self.zoom()
        if abs(facteur - 1) < 1e-12:
            return
        self.scale(facteur, facteur)
        self._ajuste = False
        self._apresZoom()

    def wheelEvent(self, event) -> None:
        pas = event.angleDelta().y()
        if pas:
            self.zoomer(1.2 ** (pas / 120))
        event.accept()

    # ----- outils et état -----

    def setOutil(self, nom: str) -> None:
        if nom not in OUTILS:
            return
        if nom != self.outil:
            self._etalon1 = None
        self.outil = nom
        self.chaine = None
        self._geste = None
        self._fermerLongueur()
        self._fermerCote()
        self._effacerApercu()
        self.changement.emit()
        self.statut.emit(AIDE_OUTILS[nom])
        self.recharger()

    def _choisir(self, sel: tuple | None) -> None:
        self.selection = sel
        self.recharger()
        if sel and sel[0] == "fleche":
            f = sel[1]
            if self.modele.aLigne(f):
                self.flecheChoisie.emit(f["lien"])

    def _modifie(self, message: str = "") -> None:
        self.recharger()
        self.modifie.emit()
        if message:
            self.statut.emit(message)

    def nom(self, identifiant) -> str:
        return self.modele.nomPoint(identifiant) if self.modele else str(identifiant)

    def _options(self, mods, avecAxe: bool = True) -> dict:
        maj = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        return {"zoom": self.zoom(), "desactive": maj, "axe": self.modele.axeU() if maj and avecAxe else None, "pas15": self.pas15}

    def _scene(self, position: QPointF) -> list:
        q = self.mapToScene(position.toPoint())
        return [q.x(), q.y()]

    # ----- cibles sous la souris -----

    def cibleA(self, p) -> tuple | None:
        """Ce qui se trouve sous le point p (pixels image) : ("point", id), ("cote"|"angle", flèche), ("fleche", flèche), ("jeu", None)."""
        m = self.modele
        if m is None:
            return None
        z = self.zoom()
        meilleur, dMin = None, PRISE_POINT / z
        for q in m.points:
            d = math.hypot(q["x"] - p[0], q["y"] - p[1])
            if d <= dMin:
                meilleur, dMin = q, d
        if meilleur is not None:
            return ("point", meilleur["id"])
        for item, genre, f in self._zones:
            dx, dy = (item.pos().x() - p[0]) * z, (item.pos().y() - p[1]) * z
            if abs(dx) <= item.l / 2 + 2 and abs(dy) <= item.h / 2 + 2:
                return (genre, f)
        for f in reversed(m.fleches):
            a, b = self._extremites(m, f)
            if a is not None and self._distSegment(p, a, b) <= PRISE_FLECHE / z:
                return ("fleche", f)
        j = m.jeu
        if j:
            a, b = m.pointPar(j["de"]), m.pointPar(j["vers"])
            if a and b and self._distSegment(p, [a["x"], a["y"]], [b["x"], b["y"]]) <= PRISE_FLECHE / z:
                return ("jeu", None)
        return None

    @staticmethod
    def _distSegment(p, a, b) -> float:
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = dx * dx + dy * dy
        t = 0.0 if n == 0 else min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n, 0.0), 1.0)
        return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))

    # ----- aperçu élastique -----

    def _effacerApercu(self) -> None:
        for item in self._apercu:
            if item.scene() is not None:
                self.scene().removeItem(item)
        self._apercu = []

    def _tracerApercu(self, dep, v: dict) -> None:
        """Flèche élastique de dep au point visé v (sortie d'aimanter), avec sa longueur."""
        self._effacerApercu()
        c = couleurs()
        a, b = [dep["x"], dep["y"]], [v["x"], v["y"]]
        sc = self.scene()
        n0 = set(sc.items())
        couleur = c["jeu"] if self.outil == "jeu" else c["point"]
        self._ligne(a, b, self._plume(couleur, 2.0, Qt.PenStyle.DashLine), 40)
        longueur = math.hypot(b[0] - a[0], b[1] - a[1])
        if longueur > 1e-9:
            self._pointe(b, math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])), couleur, 41)
            echelle = self.modele.echelle
            texte = f"{_nombre(round(longueur * echelle, 1))} mm" if echelle else f"{round(longueur)} px"
            if self.outil != "etalonner":  # la future cote (projetée sur l'axe, arrondie), pas la longueur oblique
                r = self.modele.apercu(a, b)
                if not r["compte"]:
                    texte = "liaison" if self.outil == "maillon" else texte
                elif echelle:
                    texte = f"{_nombre(r['cote'])} mm"
            self._etiquette(texte, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), couleur, 42, (0, -14))
        cible = v.get("cible")
        r = 11 if cible and cible.get("type") == "point" else 3.5
        bague = QGraphicsEllipseItem(-r, -r, 2 * r, 2 * r)
        bague.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
        bague.setPen(QPen(QColor(couleur), 2))
        bague.setPos(b[0], b[1])
        self._ajouter(bague, 41)
        self._apercu = [i for i in sc.items() if i not in n0]

    def _majApercu(self, mods=None) -> None:
        """Remet l'aperçu de la chaîne (ou de l'étalonnage) sous le pointeur ; sans effet s'il n'y a rien à montrer."""
        self._effacerApercu()
        m = self.modele
        if m is None or self._curseur is None:
            return
        if mods is None:
            mods = Qt.KeyboardModifier.NoModifier
        p = self._scene(self._curseur)
        if self.chaine and self.outil in ("maillon", "jeu", "cotation"):
            dep = m.pointPar(self.chaine)
            if dep is None:
                self.chaine = None
                return
            autres = [q for q in m.points if q["id"] != dep["id"]]
            self._tracerApercu(dep, C.aimanter(p, [dep["x"], dep["y"]], autres, self._options(mods)))
        elif self.outil == "etalonner" and self._etalon1:
            v = C.aimanter(p, None, m.points, self._options(mods, False))
            self._tracerApercu({"x": self._etalon1[0], "y": self._etalon1[1]}, v)

    # ----- longueur au clavier pendant le tracé -----

    def _ouvrirLongueur(self, premier: str) -> None:
        if not self.modele.echelle:
            self.statut.emit("Plan non étalonné : étalonnez-le (E) avant de saisir une longueur au clavier.")
            return
        champ = _ChampLongueur(self.viewport())
        champ.setFixedWidth(104)
        champ.setText(premier)
        champ.setAccessibleName("Longueur du maillon, en mm")
        champ.valide.connect(self._validerLongueur)
        champ.annule.connect(self._annulerLongueur)
        self.champLongueur = champ
        self._placerLongueur()
        champ.show()
        champ.setFocus()
        self.statut.emit("Longueur en mm (virgule acceptée) : visez la direction puis Entrée ; Échap : annuler.")

    def _placerLongueur(self) -> None:
        """Le champ suit le pointeur (ou le point de départ), sans passer dessous ni sortir de la vue."""
        champ = self.champLongueur
        if champ is None:
            return
        if self._curseur is not None:
            p = self._curseur.toPoint()
        else:
            dep = self.modele.pointPar(self.chaine)
            p = self.mapFromScene(QPointF(dep["x"], dep["y"]))
        v = self.viewport()
        champ.move(max(0, min(p.x() + 14, v.width() - champ.width())), max(0, min(p.y() + 14, v.height() - champ.height())))

    def _fermerLongueur(self) -> None:
        champ, self.champLongueur = self.champLongueur, None
        if champ is not None:
            champ.hide()
            champ.deleteLater()

    def _annulerLongueur(self) -> None:
        if self.champLongueur is None:
            return
        self._fermerLongueur()
        self.setFocus()
        self.statut.emit("Saisie de la longueur annulée.")

    def _validerLongueur(self, mods) -> None:
        champ, m = self.champLongueur, self.modele
        dep = m.pointPar(self.chaine) if champ is not None and self.chaine else None
        if dep is None:
            self._fermerLongueur()
            return
        try:
            longueur = float(champ.text().strip().replace(",", "."))
        except ValueError:
            self.statut.emit("Longueur invalide : saisissez un nombre positif en mm.")
            return
        if self._curseur is None:
            self.statut.emit("Aucune direction visée : placez le pointeur sur le plan.")
            return
        autres = [q for q in m.points if q["id"] != dep["id"]]
        v = C.aimanter(self._scene(self._curseur), [dep["x"], dep["y"]], autres, self._options(mods))
        try:
            versId = m.arriveeALongueur(dep["id"], (v["x"], v["y"]), longueur)
        except ValueError as e:
            self.statut.emit(str(e))
            return
        self._fermerLongueur()
        self.setFocus()
        self._finirMaillon(dep["id"], versId, True, longueur)

    # ----- clavier -----

    def keyPressEvent(self, event) -> None:
        cle, mods = event.key(), event.modifiers()
        if cle == Qt.Key.Key_Shift:
            self._majApercu(mods)
            return
        if mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            super().keyPressEvent(event)
            return
        if self.chaine and self.outil == "maillon" and event.text() and event.text() in "0123456789.,":
            self._ouvrirLongueur(event.text())  # avant « 0 : ajuster »
        elif cle == Qt.Key.Key_Escape:
            self._echap()
        elif cle in TOUCHES_OUTILS:
            self.setOutil(TOUCHES_OUTILS[cle])
        elif cle in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.supprimerSelection()
        elif cle == Qt.Key.Key_P:
            self.poserPoint()
        elif cle == Qt.Key.Key_F:
            self.relierPointsChoisis()
        elif cle in FLECHES_CLAVIER and self.selection and self.selection[0] == "point":
            self._pousserPoint(*FLECHES_CLAVIER[cle], 10 if mods & Qt.KeyboardModifier.ShiftModifier else 1)
        elif cle in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.selection and self.selection[0] == "fleche" and not self.chaine:
                self.editer(self.selection[1])
        elif cle == Qt.Key.Key_0 and not mods:
            self.ajuster()
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def keyReleaseEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Shift:
            self._majApercu(event.modifiers())
        super().keyReleaseEvent(event)

    def poserPoint(self) -> None:
        """Touche P : point sous le pointeur (au centre de la vue s'il est ailleurs), ou sélection du point déjà là."""
        m = self.modele
        if m is None:
            return
        v = self.viewport()
        dedans = self._curseur is not None and v.rect().contains(self._curseur.toPoint())
        p = self._scene(self._curseur if dedans else QPointF(v.rect().center()))
        c = self.cibleA(p)
        if c and c[0] == "point":
            self._choisir(("point", c[1]))
            return
        L, H = self.dimensions()
        if not (0 <= p[0] <= L and 0 <= p[1] <= H):
            self.statut.emit("Visez l'intérieur du plan pour poser un point.")
            return
        q = m.creerPoint(_r2(p[0]), _r2(p[1]))
        if q is None:
            self.statut.emit("Limite de points atteinte.")
            return
        self.selection = ("point", q["id"])
        self._modifie(f"Point {self.nom(q['id'])} posé.")

    def relierPointsChoisis(self) -> None:
        """Touche F : flèche (maillon) du premier vers le second des deux points choisis."""
        if len(self.elements) != 2 or any(g != "point" for g, _ in self.elements):
            self.statut.emit("Touche F : choisissez d'abord deux points (outil Sélection, Ctrl + clic) ; la flèche ira du premier au second.")
            return
        self._finirMaillon(self.elements[0][1], self.elements[1][1], False)

    def _pousserPoint(self, dx: int, dy: int, pas: int) -> None:
        ident = self.selection[1]
        p = self.modele.pointPar(ident)
        L, H = self.dimensions()
        x, y = min(max(p["x"] + dx * pas, 0), L), min(max(p["y"] + dy * pas, 0), H)
        if self.modele.deplacerPoint(ident, _r2(x), _r2(y), True) is not None:
            self._modifie(f"Point {self.nom(ident)} déplacé.")

    def _echap(self) -> None:
        if self.chaine:
            self.terminerChaine()
        elif self._geste is not None or self._etalon1:
            self._geste = self._etalon1 = None
            self.recharger()
            self.viewport().unsetCursor()
            self.statut.emit("Annulé.")
        elif self.elements:
            self._choisir(None)

    def terminerChaine(self) -> None:
        self._fermerLongueur()
        if not self.chaine:
            return
        self.chaine = None
        self.recharger()
        self.statut.emit("Chaîne terminée.")

    def supprimerSelection(self) -> None:
        """Supprime tout ce qui est sélectionné en un seul geste (un seul recalcul)."""
        if not self.elements or self.modele is None:
            return
        elements = list(self.elements)
        if len(elements) == 1:
            genre, x = elements[0]
            if genre == "point":
                nom = f"Point {self.nom(x)} supprimé, avec ses flèches."
            elif genre == "fleche":
                nom = f"Flèche {self.nom(x['de'])} vers {self.nom(x['vers'])} supprimée."
            else:
                nom = "Jeu supprimé."
        else:
            nom = f"{len(elements)} éléments supprimés."
        if any(g == "point" and x == self.chaine for g, x in elements):
            self.chaine = None
        self.modele.supprimerSelection(elements)
        self.elements = []
        self._modifie(nom)

    def _basculer(self, element: tuple) -> None:
        """Ctrl (Cmd, Maj) + clic : ajoute l'élément à la sélection, ou l'en retire."""
        def meme(a, b):
            return a[0] == b[0] and (a[1] is b[1] if a[0] == "fleche" else a[1] == b[1])
        reste = [e for e in self.elements if not meme(e, element)]
        self.elements = reste if len(reste) < len(self.elements) else self.elements + [element]
        self.recharger()
        n = len(self.elements)
        if n > 1:
            self.statut.emit(f"{n} éléments sélectionnés (Suppr : les supprimer).")
        elif n == 1 and self.elements[0][0] == "fleche" and self.modele.aLigne(self.elements[0][1]):
            self.flecheChoisie.emit(self.elements[0][1]["lien"])

    # ----- souris -----

    def mousePressEvent(self, event) -> None:
        b = event.button()
        self._terminerCote()
        self._fermerLongueur()
        self.setFocus()
        if b == Qt.MouseButton.RightButton:
            event.accept()
            if self.chaine:
                self.terminerChaine()
            return
        if b not in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton) or self._geste is not None or self.modele is None:
            event.accept()
            return
        p = self._scene(event.position())
        self._geste = {"bouton": b, "pos0": event.position(), "dernier": event.position(), "p0": p, "bouge": False,
                       "cible": self.cibleA(p) if b == Qt.MouseButton.LeftButton else None,
                       "type": "vue" if b == Qt.MouseButton.MiddleButton else None, "viseur": None,
                       "multiple": bool(event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier
                                                             | Qt.KeyboardModifier.ShiftModifier))}
        if b == Qt.MouseButton.MiddleButton:
            self._geste["bouge"] = True
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        event.accept()

    def _demarrerGeste(self, g: dict) -> None:
        c = g["cible"]
        if c and c[0] == "point" and self.outil in ("maillon", "jeu", "cotation"):
            g["type"] = "tirage"
        elif c and c[0] == "point" and self.outil == "selection":
            g["type"], g["id"] = "deplace", c[1]
            self.selection = ("point", c[1])
        elif c is None and self.outil == "selection" and g["multiple"]:
            g["type"] = "rectangle"
        else:
            g["type"] = "vue"
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:
        self._curseur = event.position()
        self._placerLongueur()
        g = self._geste
        if g is None:
            if self.modele is not None and (self.chaine or self._etalon1):
                self._majApercu(event.modifiers())
            super().mouseMoveEvent(event)
            return
        if not g["bouge"]:
            d = event.position() - g["pos0"]
            if math.hypot(d.x(), d.y()) <= SEUIL_GLISSE:
                return
            g["bouge"] = True
            self._demarrerGeste(g)
        m = self.modele
        if g["type"] == "tirage":
            dep = m.pointPar(g["cible"][1])
            if dep is None:
                self._geste = None
                return
            autres = [q for q in m.points if q["id"] != dep["id"]]
            g["viseur"] = C.aimanter(self._scene(event.position()), [dep["x"], dep["y"]], autres, self._options(event.modifiers()))
            self._tracerApercu(dep, g["viseur"])
        elif g["type"] == "deplace":
            autres = [q for q in m.points if q["id"] != g["id"]]
            v = C.aimanter(self._scene(event.position()), None, autres, self._options(event.modifiers(), False))
            if m.deplacerPoint(g["id"], v["x"], v["y"], False) is None:
                self._geste = None
                return
            self.recharger()
        elif g["type"] == "rectangle":
            self._tracerRectangle(g["p0"], self._scene(event.position()))
        elif g["type"] == "vue":
            d = event.position() - g["dernier"]
            g["dernier"] = event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - round(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - round(d.y()))
            self._ajuste = False
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        g = self._geste
        if g is None or event.button() != g["bouton"]:
            event.accept()
            return
        self._geste = None
        self.viewport().unsetCursor()
        event.accept()
        if not g["bouge"]:
            self._clic(g, event.modifiers())
        elif g["type"] == "tirage":
            self._finirTirage(g, event.modifiers())
        elif g["type"] == "rectangle":
            self._selectionnerRectangle(g["p0"], self._scene(event.position()))
        elif g["type"] == "deplace":
            p = self.modele.pointPar(g["id"])
            if p is not None:
                self.modele.deplacerPoint(g["id"], p["x"], p["y"], True)
                self._modifie(f"Point {self.nom(g['id'])} déplacé.")

    def _tracerRectangle(self, a, b) -> None:
        self._effacerApercu()
        item = QGraphicsRectItem(QRectF(QPointF(*a), QPointF(*b)).normalized())
        teinte = couleurs()["point"]
        item.setPen(self._plume(teinte, 1.5, Qt.PenStyle.DashLine))
        fond = QColor(teinte)
        fond.setAlpha(30)
        item.setBrush(QBrush(fond))
        self._ajouter(item, 40)
        self._apercu = [item]

    def _selectionnerRectangle(self, a, b) -> None:
        """Ajoute à la sélection les points, flèches et jeu entièrement dans le rectangle."""
        m = self.modele
        self._effacerApercu()
        r = C.elementsDansRectangle(m.points, m.fleches, m.jeu, a, b)
        dedans = [("point", i) for i in r["points"]] + [("fleche", m.fleches[i]) for i in r["fleches"]]
        dedans += [("jeu", None)] if r["jeu"] else []
        if not dedans:
            self.statut.emit("Rien n'est entièrement dans le rectangle.")
            return
        for e in dedans:
            if not any(e[0] == g and (e[1] is x if g == "fleche" else e[1] == x) for g, x in self.elements):
                self.elements = self.elements + [e]
        self.recharger()
        self.statut.emit(f"{len(self.elements)} élément(s) sélectionné(s) (Suppr : les supprimer).")

    def mouseDoubleClickEvent(self, event) -> None:
        event.accept()
        if event.button() != Qt.MouseButton.LeftButton or self.modele is None:
            return
        c = self.cibleA(self._scene(event.position()))
        if c and c[0] in ("cote", "angle"):
            self.chaine = None
            self.editer(c[1], c[0] == "angle")
        elif self.outil in ("maillon", "jeu", "cotation"):
            self.terminerChaine()  # le premier clic du double-clic a déjà tout fait : rien n'est créé en plus
        elif self.outil == "selection" and c is None:
            self.ajuster()

    def _clic(self, g: dict, mods) -> None:
        c, p = g["cible"], g["p0"]
        multiple = bool(mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier | Qt.KeyboardModifier.ShiftModifier))
        if self.outil == "selection" and multiple:
            if c:
                self._basculer(("point", c[1]) if c[0] == "point" else ("jeu", None) if c[0] == "jeu" else ("fleche", c[1]))
            return
        if self.outil == "etalonner":
            self._clicEtalonnage(p, mods)
        elif self.outil == "cotation" and c and c[0] in ("cote", "angle", "fleche"):
            self.chaine = None
            self.editer(c[1], c[0] == "angle")
        elif c and c[0] in ("cote", "angle"):
            self._choisir(("fleche", c[1]))
        elif self.outil in ("maillon", "jeu", "cotation"):
            self._clicLigne(p, mods, c)
        elif c and c[0] == "point":
            self._choisir(("point", c[1]))
            self.statut.emit(f"Point {self.nom(c[1])} sélectionné (Suppr : le supprimer).")
        elif c and c[0] == "fleche":
            self._choisir(("fleche", c[1]))
        elif c and c[0] == "jeu":
            self._choisir(("jeu", None))
        else:
            self._choisir(None)

    # ----- clic-clic : outils Maillon et Jeu -----

    def _clicLigne(self, p, mods, c) -> None:
        m = self.modele
        dep = m.pointPar(self.chaine) if self.chaine else None
        if c and c[0] == "point":
            ident = c[1]
        else:
            v = C.aimanter(p, [dep["x"], dep["y"]] if dep else None, m.points, self._options(mods))
            if v.get("cible") and v["cible"].get("type") == "point":
                ident = v["cible"]["id"]
            else:
                q = m.creerPoint(v["x"], v["y"])
                if q is None:
                    self.statut.emit("Limite de points atteinte.")
                    return
                ident = q["id"]
                if not dep:
                    self.modifie.emit()
        if dep is None:
            self.chaine = ident
            self.selection = ("point", ident)
            self.recharger()
            self.statut.emit(f"Point {self.nom(ident)} : cliquez l'arrivée de la flèche (Échap : terminer).")
            return
        if ident == dep["id"]:
            self.statut.emit(f"Choisissez un autre point que {self.nom(ident)}.")
            self._majApercu(mods)
            return
        if self.outil == "jeu":
            self.chaine = None
            self._finirJeu(dep["id"], ident)
            return
        if self.outil == "cotation":
            self.chaine = None
            self._coter(dep["id"], ident)
            return
        self._finirMaillon(dep["id"], ident, True)

    def _coter(self, deId: str, versId: str) -> None:
        """Outil Cotation entre deux points : la cote de leur flèche s'ouvre ; sans flèche, elle est d'abord créée."""
        f = next((g for g in self.modele.fleches if {g["de"], g["vers"]} == {deId, versId}), None)
        if f is None:
            self._finirMaillon(deId, versId, False)
            f = self.selection[1] if self.selection and self.selection[0] == "fleche" else None
        if f is not None and self.outil == "cotation":  # plan non étalonné : l'outil Étalonner a pris la main
            self.editer(f)

    def _finirJeu(self, deId: str, versId: str) -> None:
        self.modele.poserJeu(deId, versId)
        self.selection = ("jeu", None)
        self._modifie(f"Jeu tracé de {self.nom(deId)} vers {self.nom(versId)}. {self.modele.avertissementJeu()}".rstrip())

    def _finirMaillon(self, deId: str, versId: str, enChaine: bool, saisie: float | None = None) -> None:
        f = self.modele.finirMaillon(deId, versId, saisie)
        if f is None:
            self.recharger()
            self.modifie.emit()
            self.statut.emit("Flèche refusée (limite atteinte).")
            return
        self.selection = ("fleche", f)
        if enChaine:
            self.chaine = versId  # l'arrivée devient le départ de la flèche suivante
        texte = f"Maillon tracé de {self.nom(deId)} vers {self.nom(versId)}."
        if f.get("liaison"):
            texte = f"Liaison tracée de {self.nom(deId)} vers {self.nom(versId)} : perpendiculaire à l'axe, elle n'a pas de ligne dans le tableau."
        if not self.modele.echelle:
            if enChaine:
                self.proposeEtalon = True
                texte += " Plan non étalonné : terminez la chaîne puis cliquez « Étalonner »."
            else:
                self.setOutil("etalonner")
                texte += " Plan non étalonné : cliquez deux points dont vous connaissez la distance réelle."
        self.changement.emit()
        self._modifie(texte)
        if self.selection and self.selection[0] == "fleche" and self.modele.aLigne(f):
            self.flecheChoisie.emit(f["lien"])

    def _finirTirage(self, g: dict, mods) -> None:
        m = self.modele
        dep, v = m.pointPar(g["cible"][1]), g["viseur"]
        self._effacerApercu()
        if dep is None or v is None:
            return
        if math.hypot(v["x"] - dep["x"], v["y"] - dep["y"]) < 1:
            self.statut.emit("Flèche trop courte : rien n'a été créé.")
            return
        if v.get("cible") and v["cible"].get("type") == "point":
            versId = v["cible"]["id"]
        else:
            q = m.creerPoint(v["x"], v["y"])
            if q is None:
                return
            versId = q["id"]
        if versId == dep["id"]:
            return
        self.chaine = None
        if self.outil == "jeu":
            self._finirJeu(dep["id"], versId)
        elif self.outil == "cotation":
            self._coter(dep["id"], versId)
        else:
            self._finirMaillon(dep["id"], versId, False)

    # ----- étalonnage -----

    def _clicEtalonnage(self, p, mods) -> None:
        v = C.aimanter(p, None, self.modele.points, self._options(mods, False))
        q = [_r2(v["x"]), _r2(v["y"])]
        if self._etalon1 is None:
            self._etalon1 = q
            self.recharger()
            self.statut.emit("Premier point posé. Cliquez le second point de la longueur connue.")
            return
        p1, self._etalon1 = self._etalon1, None
        self._effacerApercu()
        saisie, ok = QInputDialog.getText(self, "Étalonner le plan", "Distance réelle entre les deux points (mm) :")  # champ vide
        if not ok or not saisie.strip():
            self.recharger()
            self.statut.emit("Étalonnage annulé.")
            return
        try:
            mm = float(saisie.strip().replace(",", "."))
        except ValueError:
            self.recharger()
            self.statut.emit(f"Étalonnage impossible : « {saisie.strip()} » n'est pas un nombre.")
            return
        try:
            echelle = self.modele.etalonner(p1, q, mm)
        except ValueError as e:
            self.statut.emit(str(e))
            return
        self.proposeEtalon = False
        self.outil = "maillon"
        self.changement.emit()
        court = self.modele.avertissementEtalonnage()
        self._modifie(f"Plan étalonné : 1 px = {_nombre(float(f'{echelle:.4g}'))} mm. {court}".rstrip())

    # ----- cotes et angles pilotants -----

    def editer(self, f: dict, angle: bool = False) -> bool:
        """Ouvre sur le plan la saisie de la cote (mm) ou de l'angle (°) de la flèche f. Sortie : vrai si le champ est ouvert."""
        m = self.modele
        self._fermerCote()
        ligne = m.ligneDe(f) if m else None
        if ligne is None or f.get("liaison"):
            self.statut.emit("Cette flèche n'a pas de ligne dans le tableau : rien à modifier.")
            return False
        if angle and m.parallele:
            self.statut.emit("Les cotes sont parallèles à l'axe : pas d'angle à modifier.")
            return False
        nom = ligne.get("nom") or f"M{f['lien'] + 1}"
        calc = m.calculer(f)
        self._choisir(("fleche", f))
        if angle:
            valeur = calc["angle"] or 0
        else:
            valeur = ligne.get("cote") if C.fini(ligne.get("cote")) else calc["cote"]
        champ = _ChampCote(self.viewport())
        champ.initial = _nombre(round(float(valeur), 4)) if C.fini(valeur) and (angle or valeur) else ""
        champ.setText(champ.initial)
        champ.setFixedWidth(104)
        champ.setAccessibleName(f"Angle de {nom}, en degrés" if angle else f"Cote {nom}, en mm")
        champ.valide.connect(self._validerCote)
        champ.annule.connect(self._annulerCote)
        champ.suivant.connect(self._coteSuivante)
        champ.quitte.connect(lambda c=champ: QTimer.singleShot(0, self, lambda: c is self.champCote and self._terminerCote()))
        self.champCote, self._edition = champ, (f, angle)
        self._placerCote()
        champ.show()
        champ.setFocus()
        champ.selectAll()
        self.statut.emit(f"Angle « {nom} » en degrés (entre -90 et 90 exclus). Entrée : valider ; Échap : annuler." if angle else
                         f"Cote « {nom} » en mm. Entrée : valider ; Échap : annuler ; Tab : cote suivante.")
        return True

    def _placerCote(self) -> None:
        """Le champ est posé sur la valeur affichée (au milieu de la flèche à défaut), sans sortir de la vue."""
        champ = self.champCote
        if champ is None:
            return
        f, angle = self._edition
        item = next((i for i, g, x in self._zones if x is f and g == ("angle" if angle else "cote")), None)
        if item is not None:
            p = self.mapFromScene(item.pos())
        else:
            a, b = self._extremites(self.modele, f)
            if a is None:
                self._fermerCote()
                return
            p = self.mapFromScene(QPointF((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
        v = self.viewport()
        champ.move(max(0, min(p.x() - champ.width() // 2, v.width() - champ.width())),
                   max(0, min(p.y() - champ.height() // 2, v.height() - champ.height())))

    def _fermerCote(self) -> None:
        champ, self.champCote = self.champCote, None
        if champ is not None:
            champ.hide()
            champ.deleteLater()

    def _annulerCote(self) -> None:
        if self.champCote is None:
            return
        self._fermerCote()
        self.setFocus()
        self.statut.emit("Modification annulée.")

    def _terminerCote(self) -> None:
        """Clic ailleurs : la valeur est validée ; refusée, la saisie se ferme sans rien modifier."""
        if self.champCote is not None and not self._validerCote():
            self._fermerCote()

    def _coteSuivante(self, pas: int) -> None:
        if self.champCote is None:
            return
        f, angle = self._edition
        liste = sorted((g for g in self.modele.fleches if self.modele.aLigne(g)), key=lambda g: g["lien"])
        rang = next((k for k, g in enumerate(liste) if g is f), 0) + pas
        if not self._validerCote() or angle:
            return
        if 0 <= rang < len(liste) and any(g is liste[rang] for g in self.modele.fleches):
            self.editer(liste[rang])
        else:
            self.statut.emit("Dernière cote du tableau." if pas > 0 else "Première cote du tableau.")

    def _validerCote(self) -> bool:
        """Applique la saisie (le dessin suit). Faux si elle est illisible ou hors bornes : le champ reste ouvert."""
        champ = self.champCote
        if champ is None:
            return False
        f, angle = self._edition
        if champ.text() != champ.initial:
            try:
                n = float(champ.text().strip().replace(",", ".").replace("\u2212", "-"))
            except ValueError:
                self.statut.emit("Valeur illisible : saisissez un nombre.")
                return False
            if angle and not -90 < n < 90:
                self.statut.emit("Angle refusé : il doit rester strictement entre -90° et 90°.")
                return False
            if not angle and not 0 < n <= 1e7:
                self.statut.emit("Cote refusée : saisissez un nombre positif en mm.")
                return False
        else:
            n = None
        self._fermerCote()
        self.setFocus()
        if n is None:
            self.statut.emit("Valeur inchangée.")
        else:
            self._appliquerAngle(f, n) if angle else self._appliquerCote(f, n)
        return True

    def _appliquerAngle(self, f: dict, n: float) -> None:
        m = self.modele
        nom = m.ligneDe(f).get("nom") or f"M{f['lien'] + 1}"
        r = m.appliquerAngle(f, n)
        if r is None:
            self.statut.emit(f"Angle « {nom} » non modifié (inchangé, flèche nulle ou point hors du plan).")
            return
        self._modifie(f"Angle « {nom} » : {_nombre(n)}°, point {self.nom(f['vers'])} déplacé{_entraines(r)}."
                      + (f" {r['autres']} autre(s) maillon(s) modifié(s)." if r["autres"] else ""))

    def _appliquerCote(self, f: dict, n: float) -> None:
        m = self.modele
        nom = m.ligneDe(f).get("nom") or f"M{f['lien'] + 1}"
        r = m.appliquerCote(f, n)
        if r is None:
            self.statut.emit("Cote non modifiée.")
        elif r["raison"] == "inchangée":
            self.statut.emit(f"Cote « {nom} » : {_nombre(n)} mm, inchangée.")
        else:
            suite = f", point {self.nom(f['vers'])} déplacé{_entraines(r)}" if r["deplace"] else (f" : {r['raison']}" if r["raison"] else "")
            self._modifie(f"Cote « {nom} » : {_nombre(n)} mm{suite}." + (f" {r['autres']} autre(s) maillon(s) modifié(s)." if r["autres"] else ""))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.boutonAjuster.adjustSize()
        self.boutonAjuster.move(self.width() - self.boutonAjuster.width() - 8, 8)
        if self._ajuste:
            self.ajuster()
