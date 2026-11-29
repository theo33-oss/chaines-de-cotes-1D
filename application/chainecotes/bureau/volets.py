"""Saisie et résultat de l'étude sur une fenêtre large : côte à côte ou empilés, au choix (comme sur le site).

Fenêtre étroite : le partage habituel, sans bouton. Fenêtre large : saisie à gauche et résultat à droite (55 % / 45 %,
séparateur à glisser, double-clic pour moitié-moitié) ou une seule colonne ; le choix et la part sont gardés dans
state.v et repris au lancement suivant (main.py).
"""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSplitter, QSplitterHandle, QVBoxLayout, QWidget

from chainecotes.bureau import state
from chainecotes.bureau.widgets import defilable, differer, facteur, px, repeindre

CLE_DISPOSITION = "etude.disposition"  # « cote » ou « empile »
CLE_PART = "etude.part"  # part de la saisie, en %
DISPOSITIONS = ("cote", "empile")
PART_DEFAUT, PART_MINI, PART_MAXI, PAS_CLAVIER = 55.0, 25.0, 75.0, 2.0  # mêmes bornes que le site
# largeur de fenêtre à partir de laquelle la disposition se choisit, en taille normale (le site : 100 rem) ; elle suit
# la taille d'affichage : 1800 en « Grande », 2000 en « Très grande »
SEUIL_LARGE = 1600


def borner(part: object) -> float:
    """Part de la saisie ramenée entre PART_MINI et PART_MAXI ; PART_DEFAUT si la valeur n'est pas un nombre."""
    try:
        x = float(part)
    except (TypeError, ValueError):
        return PART_DEFAUT
    return min(max(x, PART_MINI), PART_MAXI) if x == x else PART_DEFAUT  # x != x : « nan »


class _Poignee(QSplitterHandle):
    """Séparateur : double-clic (ou touche Début) pour moitié-moitié, flèches gauche et droite pour ajuster."""

    def mouseDoubleClickEvent(self, evenement) -> None:  # noqa: N802 : nom imposé par Qt
        self.splitter().partDemandee.emit(50)

    def keyPressEvent(self, evenement) -> None:  # noqa: N802 : nom imposé par Qt
        pas = {Qt.Key.Key_Left: -PAS_CLAVIER, Qt.Key.Key_Right: PAS_CLAVIER}.get(evenement.key())
        if pas is not None:
            self.splitter().partDemandee.emit(borner(state.v.get(CLE_PART)) + pas)
        elif evenement.key() == Qt.Key.Key_Home:
            self.splitter().partDemandee.emit(50)
        else:
            super().keyPressEvent(evenement)


class _Separateur(QSplitter):
    """Partage horizontal qui signale ses changements de largeur et les parts demandées par sa poignée."""

    redimensionne = Signal()
    partDemandee = Signal(float)

    def __init__(self) -> None:
        super().__init__(Qt.Orientation.Horizontal)

    def createHandle(self) -> QSplitterHandle:  # noqa: N802 : nom imposé par Qt
        return _Poignee(self.orientation(), self)

    def resizeEvent(self, evenement) -> None:  # noqa: N802 : nom imposé par Qt
        super().resizeEvent(evenement)
        self.redimensionne.emit()


class VoletsEtude(QWidget):
    """Deux blocs (saisie, résultat) dont la disposition suit la largeur de la fenêtre et le choix de l'utilisateur.

    `disposition` vaut « etroit » (fenêtre étroite), « cote » ou « empile ».
    """

    def __init__(self, saisie: QWidget, resultat: QWidget) -> None:
        super().__init__()
        self.blocs = (saisie, resultat)
        self.disposition, self.agrandissement = "", 1.0
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.barre = QWidget()
        h = QHBoxLayout(self.barre)
        h.setContentsMargins(0, 0, 0, 0)
        h.addStretch(1)
        self.bouton = QPushButton()
        self.bouton.setObjectName("petit")
        self.bouton.clicked.connect(self.basculer)
        h.addWidget(self.bouton)
        v.addWidget(self.barre)
        self.separateur = _Separateur()
        self.zones = tuple(defilable(b) for b in self.blocs)
        for zone in self.zones:
            self.separateur.addWidget(zone)
        self.largeurPoignee = self.separateur.handleWidth()
        self.separateur.splitterMoved.connect(self._glisse)
        self.separateur.redimensionne.connect(self.appliquerPart)
        self.separateur.partDemandee.connect(self.regler)
        contenu = QWidget()
        self.colonne = QVBoxLayout(contenu)
        self.colonne.setContentsMargins(0, 0, 0, 0)
        self.colonne.addStretch(1)
        self.empile = defilable(contenu)
        v.addWidget(self.separateur, 1)
        v.addWidget(self.empile, 1)
        self.actualiser()

    def _voulue(self) -> str:
        if self.window().width() < px(SEUIL_LARGE):
            return "etroit"
        return "empile" if state.v.get(CLE_DISPOSITION) == "empile" else "cote"

    def actualiser(self) -> None:
        """Met la disposition en accord avec la largeur de la fenêtre, le choix gardé et la taille d'affichage."""
        voulue, avant = self._voulue(), self.agrandissement
        self.agrandissement = facteur()
        if voulue != self.disposition or (voulue == "etroit" and self.agrandissement != avant):
            self._disposer(voulue)
        self.separateur.setHandleWidth(px(10) if voulue == "cote" else self.largeurPoignee)
        self.appliquerPart()

    def _disposer(self, voulue: str) -> None:
        avant, self.disposition = self.disposition, voulue
        if voulue == "empile":
            for i, (zone, bloc) in enumerate(zip(self.zones, self.blocs, strict=True)):
                zone.takeWidget()
                self.colonne.insertWidget(i, bloc)
                bloc.show()
        elif avant == "empile":
            for zone, bloc in zip(self.zones, self.blocs, strict=True):
                self.colonne.removeWidget(bloc)
                zone.setWidget(bloc)
                bloc.show()
        cote = voulue == "cote"
        self.barre.setVisible(voulue != "etroit")
        self.bouton.setText("Empiler" if cote else "Côte à côte")
        self.bouton.setToolTip("Résultats sous la saisie, sur une seule colonne." if cote
                               else "Saisie à gauche, résultats à droite.")  # fmt: skip
        self.separateur.setVisible(voulue != "empile")
        self.empile.setVisible(voulue == "empile")
        self.separateur.setChildrenCollapsible(not cote)  # côte à côte : aucun des deux côtés ne disparaît
        self.separateur.setProperty("large", cote)  # séparateur bien visible (feuille de style)
        poignee = self.separateur.handle(1)
        repeindre(self.separateur)
        repeindre(poignee)
        poignee.setFocusPolicy(Qt.FocusPolicy.TabFocus if cote else Qt.FocusPolicy.NoFocus)
        poignee.setToolTip("Glisser pour régler le partage ; double-clic : moitié-moitié." if cote else "")
        poignee.setAccessibleName("Séparateur entre la saisie et les résultats")
        if voulue == "etroit":  # le partage habituel, 40 / 60 ; 45 / 55 en « Très grande », pour ne pas rogner la saisie
            self.separateur.setStretchFactor(0, 2)
            self.separateur.setStretchFactor(1, 3)
            saisie = round(1400 * (0.4 + 0.2 * (facteur() - 1)))
            self.separateur.setSizes([saisie, 1400 - saisie])

    def appliquerPart(self) -> None:
        """Côte à côte : donne à la saisie la part gardée."""
        if self.disposition != "cote":
            return
        total = self.separateur.width() - self.separateur.handleWidth()
        if total > 0:
            gauche = round(total * borner(state.v.get(CLE_PART)) / 100)
            self.separateur.setSizes([gauche, total - gauche])

    def regler(self, part: float) -> None:
        state.v[CLE_PART] = borner(part)
        self.appliquerPart()

    def _glisse(self, *_: object) -> None:
        """Séparateur tiré à la souris : la nouvelle part est gardée."""
        tailles = self.separateur.sizes()
        if self.disposition != "cote" or not sum(tailles):
            return
        part = 100 * tailles[0] / sum(tailles)
        state.v[CLE_PART] = borner(part)
        if state.v[CLE_PART] != part:  # tiré trop loin : retour à la borne
            self.appliquerPart()

    def basculer(self) -> None:
        """Bouton « Empiler » / « Côte à côte »."""
        state.v[CLE_DISPOSITION] = "empile" if self.disposition == "cote" else "cote"
        self.actualiser()

    def montrerResultat(self) -> None:
        """Colonne unique : fait défiler jusqu'aux résultats, qui sont sous la saisie."""
        if self.disposition == "empile":
            barre = self.empile.verticalScrollBar()
            QTimer.singleShot(250, self, lambda: barre.setValue(self.blocs[1].y()))  # une fois la page mise en place

    def showEvent(self, evenement) -> None:  # noqa: N802 : nom imposé par Qt
        super().showEvent(evenement)
        self.actualiser()

    def resizeEvent(self, evenement) -> None:  # noqa: N802 : nom imposé par Qt
        super().resizeEvent(evenement)
        if self._voulue() != self.disposition:
            differer(self.actualiser)  # hors du redimensionnement en cours
