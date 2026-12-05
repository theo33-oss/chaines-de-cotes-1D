"""Vue du plan du mode « Libre » (en lecture) : image ou grille, points, flèches, liaisons, jeu, cotes et arcs d'angle.

Coordonnées de scène = pixels de l'image (y vers le bas), sans conversion. Les rayons, épaisseurs et polices restent constants
à l'écran quel que soit le zoom : les plumes sont « cosmétiques », les pastilles, pointes et textes ignorent la transformation
de la vue, et les cotes (décalage, rayon d'arc) sont recalculées quand le zoom change. La vue n'est jamais placée dans une
Section : Section.rafraichir() détruit ses widgets.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsPolygonItem,
    QGraphicsScene,
    QGraphicsView,
    QPushButton,
)

from chainecotes.bureau import state
from chainecotes.bureau.libre_modele import ModeleLibre
from chainecotes.services import librecalc as C

ZOOM_MIN, ZOOM_MAX = 0.02, 60.0
PAS_GRILLE = 50  # pixels image entre deux traits de la grille sans image
MARGE_SCENE = 1.0  # la scène déborde de l'image de cette fraction de sa taille de chaque côté (le plan se déplace librement)
RAYON_POINT = 4.5
CLAIR = {"page": "#F6F4FA", "feuille": "#FFFFFF", "grille": "#E2DDF1", "encre": "#2A1B4A", "point": "#3D246C", "plus": "#17692F",
         "moins": "#B3141F", "liaison": "#8E86AA", "jeu": "#B85C00", "cote": "#5C4B99", "etiquette": (255, 255, 255, 215)}
SOMBRE = {"page": "#0F0C18", "feuille": "#1A1626", "grille": "#352E4D", "encre": "#EDE6F7", "point": "#EDE6F7", "plus": "#4CC77A",
          "moins": "#FF6B73", "liaison": "#B7ABD8", "jeu": "#FFB84D", "cote": "#9F91CC", "etiquette": (26, 22, 38, 215)}


def couleurs() -> dict:
    """Palette du thème courant (les mêmes teintes que le thème du bureau : widgets.appliquerTheme)."""
    return SOMBRE if state.v.get("sombre") else CLAIR


def _nombre(x) -> str:
    return f"{x:g}".replace(".", ",")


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


class VuePlan(QGraphicsView):
    """Plan du mode Libre : `modele` (ModeleLibre) donne les points et flèches ; `recharger()` relit le modèle."""

    def __init__(self, modele: ModeleLibre | None = None, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.modele = modele
        self.image: QImage | None = None
        self.panGauche = True  # clic gauche sur le fond = déplacer la vue (la phase de dessin pourra le couper)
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
        self._definirScene()
        self.recharger()

    # ----- modèle, image, scène -----

    def definirModele(self, modele: ModeleLibre | None) -> None:
        """Nouveau modèle (autre étude) : la vue est ajustée au plan."""
        self.modele = modele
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
        self._cotes = []
        self._zoomCotes = 0.0
        self._definirScene()
        m = self.modele
        if m is not None:
            self._dessinerLiaisonsEtFleches(m)
            self._dessinerJeu(m)
            self._dessinerPoints(m)
        self._dessinerCotes()
        self.viewport().update()

    def _dessinerPoints(self, m: ModeleLibre) -> None:
        c = couleurs()
        for p in m.points:
            pastille = QGraphicsEllipseItem(-RAYON_POINT, -RAYON_POINT, 2 * RAYON_POINT, 2 * RAYON_POINT)
            pastille.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)
            pastille.setBrush(QBrush(QColor(c["feuille"])))
            pastille.setPen(QPen(QColor(c["point"]), 2))
            pastille.setPos(p["x"], p["y"])
            self._ajouter(pastille, 30)
            self._etiquette(p.get("nom") or p["id"], (p["x"], p["y"]), c["point"], 31, (11, -13))

    def _extremites(self, m: ModeleLibre, f: dict):
        a, b = m.pointPar(f["de"]), m.pointPar(f["vers"])
        return ([a["x"], a["y"]], [b["x"], b["y"]]) if a and b else (None, None)

    def _dessinerLiaisonsEtFleches(self, m: ModeleLibre) -> None:
        c = couleurs()
        for f in m.fleches:
            a, b = self._extremites(m, f)
            if a is None or a == b:
                continue
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
            if f.get("liaison"):
                self._ligne(a, b, self._plume(c["liaison"], 1.6, Qt.PenStyle.DashLine), 10)
                continue
            r = m.calculer(f)
            couleur = c["plus"] if r.get("sens") == "+" else c["moins"]
            if not r.get("compte", True):
                couleur = c["liaison"]
            self._ligne(a, b, self._plume(couleur, 2.4), 12)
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
        self._ligne(p, q, self._plume(c["jeu"], 3.0, Qt.PenStyle.DotLine), 11)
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
        m = self.modele
        if m is None:
            return
        z = self._zoomCotes
        c = couleurs()
        police = QFontMetricsF(self._police())
        axe = m.axeU()
        for f in m.fleches:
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
            texte = _nombre(valeur) if C.fini(valeur) else None
            boite = None
            if texte:
                boite = [(police.horizontalAdvance(texte) + 6) / z, (police.height() + 2) / z]
            g = C.geometrieCote(a, b, 26 / z, {"ecart": 3 / z, "depassement": 5 / z, "boite": boite, "espace": 3 / z})
            if g is None:
                continue
            plume = self._plume(c["cote"], 1.2)
            self._ligne(g["ligne"][:2], g["ligne"][2:], plume, 20, True)
            for rappel in g["rappels"]:
                self._ligne(rappel[:2], rappel[2:], plume, 20, True)
            ang = math.degrees(math.atan2(g["u"][1], g["u"][0]))
            self._pointe(g["ligne"][2:], ang, c["cote"], 21, True)
            self._pointe(g["ligne"][:2], ang + 180, c["cote"], 21, True)
            if texte and g["texte"]:
                self._etiquette(texte, g["texte"], c["cote"], 22, cotes=True)
            if not m.parallele:
                self._dessinerAngle(m, a, b, axe, z, c, police)

    def _dessinerAngle(self, m: ModeleLibre, a, b, axe, z: float, c: dict, police: QFontMetricsF) -> None:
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
        self._etiquette(f"{_nombre(round(g['angle'], 1))}°", g["texte"], c["cote"], 22, cotes=True)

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

    def mousePressEvent(self, event) -> None:
        b = event.button()
        if b == Qt.MouseButton.MiddleButton or (b == Qt.MouseButton.LeftButton and self.panGauche):
            self._pan = event.position()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._pan is not None:
            d = event.position() - self._pan
            self._pan = event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - round(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - round(d.y()))
            self._ajuste = False
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._pan is not None and event.button() in (Qt.MouseButton.MiddleButton, Qt.MouseButton.LeftButton):
            self._pan = None
            self.viewport().unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_0 and not event.modifiers():
            self.ajuster()
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.boutonAjuster.adjustSize()
        self.boutonAjuster.move(self.width() - self.boutonAjuster.width() - 8, 8)
        if self._ajuste:
            self.ajuster()
