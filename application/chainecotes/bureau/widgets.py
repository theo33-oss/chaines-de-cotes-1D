"""Briques d'interface : page, section reconstruite à la demande, zone d'affichage et champs liés à state.v.

Une Section redessine son contenu avec une fonction `rendu(zone)`. Les champs gardent leur valeur dans state.v sous
leur clé : une section reconstruite les retrouve, comme une page rouverte.
"""

from __future__ import annotations

import atexit
import json
import math
import os
import re
import shutil
import tempfile
import time
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QEventLoop, QLockFile, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QGuiApplication, QKeySequence, QPalette, QShortcut
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from chainecotes.bureau import state
from chainecotes.bureau.paresseux import pd
from chainecotes.bureau.plotlyjs import poserPlotlyBasic
from chainecotes.core.donnees import ecrireSansPerte
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.formules import texVersHtml
from chainecotes.core.lexique import aideTerme
from chainecotes.core.nombres import exposants, versTableur
from chainecotes.plots._common import FOND_FIGURE, TEXTE

PREFIXE_DOSSIER = "chaines_cotes_"
NOM_VERROU = "verrou"  # tenu tant que l'application est ouverte : son dossier n'est pas purgé par une autre
_FICHIER_A_NOUS = re.compile(r"[0-9a-f]{32}\.html|plotly\.min\.js|verrou")
AGE_SANS_VERROU = 2 * 86400  # secondes ; dossier d'une version sans verrou, peut-être encore ouverte

_DOSSIER_FIGURES = Path(tempfile.mkdtemp(prefix=PREFIXE_DOSSIER))
_VERROU = QLockFile(str(_DOSSIER_FIGURES / NOM_VERROU))
_VERROU.setStaleLockTime(0)  # jamais périmé avec l'âge : seulement si son processus n'existe plus
_VERROU.tryLock(0)


def _effacerDossierFigures() -> None:
    _VERROU.unlock()
    shutil.rmtree(_DOSSIER_FIGURES, ignore_errors=True)


atexit.register(_effacerDossierFigures)  # sinon ~5 Mo restent dans %TEMP% à chaque lancement


def purgerVieuxDossiers(racine: Path | None = None) -> None:
    """Supprime les dossiers de figures laissés dans %TEMP% par d'anciens lancements (arrêt brutal, fichiers tenus).

    Prudence : seuls les dossiers au nom exact, ne contenant que des fichiers écrits par l'application, et non
    verrouillés par une instance ouverte, sont supprimés. Entrée : racine (%TEMP% par défaut). Sortie : aucune.
    """
    for d in Path(racine or tempfile.gettempdir()).glob(PREFIXE_DOSSIER + "*"):
        try:
            if d == _DOSSIER_FIGURES or not re.fullmatch(PREFIXE_DOSSIER + "[a-z0-9_]{8}", d.name):
                continue
            if d.is_symlink() or os.path.isjunction(d) or not d.is_dir():
                continue
            if not all(f.is_file() and not f.is_symlink() and _FICHIER_A_NOUS.fullmatch(f.name) for f in d.iterdir()):
                continue
            if not (d / NOM_VERROU).exists() and time.time() - d.stat().st_mtime < AGE_SANS_VERROU:
                continue
            verrou = QLockFile(str(d / NOM_VERROU))
            verrou.setStaleLockTime(0)
            if not verrou.tryLock(0):  # instance encore ouverte
                continue
            verrou.unlock()
            shutil.rmtree(d, ignore_errors=True)
        except OSError:
            continue  # dossier disparu ou illisible : au prochain lancement
CLE_DOSSIER = "dossier"  # dernier dossier des boîtes de fichiers
HAUTEUR_TABLEAU_MAX = 420  # en taille d'affichage normale, comme les autres dimensions passées par px()
LARGEUR_PARAGRAPHE = 760  # au-delà, une ligne de texte se lit mal sur un grand écran
# taille d'affichage : (libellé, police de base du site) ; mêmes noms et mêmes rapports 16 / 18 / 20 que docs/app.js
TAILLES = {"normale": ("Normale", 16), "grande": ("Grande", 18), "tres-grande": ("Très grande", 20)}
# (fond, texte) des messages : thème clair, puis thème sombre ; les mêmes couleurs que le site (docs/style.css)
MESSAGES_CLAIR = {
    "info": ("#E7E3F4", "#2A1B4A"),
    "succes": ("#D3F2DC", "#0B3D1A"),
    "avertissement": ("#FFE8B8", "#5A3A00"),
    "erreur": ("#FFD3D3", "#6B0A12"),
}
MESSAGES_SOMBRE = {
    "info": ("#2A2342", "#E4DDF7"),
    "succes": ("#123522", "#BFEBCC"),
    "avertissement": ("#3E2F0B", "#FFE0A3"),
    "erreur": ("#431419", "#FFCBCF"),
}
COULEURS_MESSAGE = dict(MESSAGES_CLAIR)  # mis à jour sur place par appliquerTheme
# couleurs des figures (plots/_common.py) → version sombre ; les mêmes que COULEURS_SOMBRES de docs/app.js
FIGURE_SOMBRE = {"#FFFFFF": "#1A1626", "#3D246C": "#EDE6F7", "#E2DDF1": "#352E4D", "#5C4B99": "#9F91CC", "#17692F": "#4CC77A",
                 "#B3141F": "#FF6B73"}  # fmt: skip
MODES_ETUDE = (("calcul", "Étude"), ("inverse", "Optimiser les tolérances"), ("optimisation", "Comparer"), ("libre", "Libre"))
# vert, orange, rouge : réservés au statut ; le verdict reste écrit en toutes lettres (jamais la couleur seule)
_NIVEAU_VERDICT = {
    "Conforme": "succes",
    "conforme au pire des cas": "succes",
    "conforme en statistique seulement": "avertissement",
    "Non conforme": "erreur",
    "non conforme": "erreur",
    "Sans limite": "info",
    "erreur de calcul": "info",
    "indicatif": "info",
}
COULEURS_VERDICT: dict[str, tuple[str, str]] = {}  # rempli par _poserCouleurs


def _poserCouleurs(sombre: bool) -> None:
    """Couleurs des messages et des verdicts du thème, changées sur place : les pages gardent les mêmes dictionnaires."""
    COULEURS_MESSAGE.update(MESSAGES_SOMBRE if sombre else MESSAGES_CLAIR)
    neutre = ("#3A3550", "#EDE6F7") if sombre else ("#DDDDDD", "#222222")
    COULEURS_VERDICT.update({v: neutre if n == "info" else COULEURS_MESSAGE[n] for v, n in _NIVEAU_VERDICT.items()})


_poserCouleurs(False)


def fondFigure() -> str:
    """Fond des figures et des formules : blanc chaud en clair, carte sombre en sombre."""
    return FIGURE_SOMBRE[FOND_FIGURE] if state.v.get("sombre") else FOND_FIGURE


def facteur() -> float:
    """Agrandissement de la taille d'affichage (1 en taille normale) ; il s'ajoute à la mise à l'échelle de Windows."""
    return TAILLES.get(state.v.get("taille"), TAILLES["normale"])[1] / TAILLES["normale"][1]


def px(n: float) -> int:
    """Dimension en pixels à la taille d'affichage choisie ; n est la valeur en taille normale."""
    return round(n * facteur())


def differer(fonction: Callable[[], None]) -> None:
    """Exécute fonction après le signal en cours : elle peut alors détruire le champ qui l'a appelée."""
    QTimer.singleShot(0, fonction)


def vider(disposition: Any) -> None:
    """Retire et détruit tout le contenu d'une disposition."""
    while disposition.count():
        element = disposition.takeAt(0)
        if (w := element.widget()) is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif element.layout() is not None:
            vider(element.layout())


DUREE_RETOUR_MS = 2000  # le bouton garde son aspect « fait » ce temps, puis reprend son texte (comme sur le site)


def repeindre(w: QWidget) -> None:
    """Relit la feuille de style après un changement de propriété (niveau, retour)."""
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


def messageFlottant(fenetre: QWidget, texte: str, niveau: str = "succes") -> None:
    """Message flottant en bas de la fenêtre (un seul, réutilisé), comme le message du site : il disparaît tout seul.

    Entrées : fenetre (fenêtre principale), texte, niveau (« succes » ou « erreur » : plus longtemps à l'écran).
    """
    t = getattr(fenetre, "_messageFlottant", None)
    if t is None:
        t = QLabel(fenetre)
        t.setObjectName("messageFlottant")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        t.setAccessibleName("Message")
        t.minuterie = QTimer(t)
        t.minuterie.setSingleShot(True)
        t.minuterie.timeout.connect(t.hide)
        fenetre._messageFlottant = t
    t.setProperty("niveau", niveau)
    repeindre(t)
    t.setText(texte)
    t.setMaximumWidth(max(200, int(fenetre.width() * 0.8)))
    t.adjustSize()
    t.move((fenetre.width() - t.width()) // 2, fenetre.height() - t.height() - 56)
    t.show()
    t.raise_()
    t.minuterie.start(3500 if niveau == "erreur" else 2200)


def retour(bouton: QPushButton, ok: bool, texteOk: str, texteKo: str = "Impossible") -> None:
    """Le bouton passe au vert avec une coche (au rouge avec une croix si ko) un instant, puis reprend son texte."""
    if bouton.property("libelle") is None:
        bouton.setProperty("libelle", bouton.text())
        bouton.setProperty("largeurMini", bouton.minimumWidth())  # rendue à la fin
        bouton.setMinimumWidth(bouton.width())  # la largeur ne saute pas quand le texte change
    bouton.setText(("✓ " + texteOk) if ok else ("✗ " + texteKo))
    bouton.setProperty("retour", "ok" if ok else "ko")
    repeindre(bouton)
    m = getattr(bouton, "minuterieRetour", None)
    if m is None:
        m = QTimer(bouton)
        m.setSingleShot(True)
        m.timeout.connect(lambda: _finRetour(bouton))
        bouton.minuterieRetour = m
    m.start(DUREE_RETOUR_MS)


def _finRetour(bouton: QPushButton) -> None:
    bouton.setText(str(bouton.property("libelle")))
    bouton.setProperty("libelle", None)
    bouton.setProperty("retour", None)
    bouton.setMinimumWidth(int(bouton.property("largeurMini") or 0))
    bouton.setProperty("largeurMini", None)
    repeindre(bouton)


def confirmer(fenetre: QWidget, bouton: QPushButton | None, ok: bool, texteOk: str, texteKo: str = "Impossible",
              message: str | None = None) -> None:  # fmt: skip
    """Retour complet d'une action : le bouton (facultatif) et un message flottant."""
    if bouton is not None:
        retour(bouton, ok, texteOk, texteKo)
    messageFlottant(fenetre, (message or texteOk) if ok else (message or texteKo), "succes" if ok else "erreur")


def _imageTableau(table: QTableWidget) -> Any:
    """Image du tableau entier, même s'il défile sur place : il est un instant agrandi à sa taille complète."""
    avant = (table.size(), table.minimumSize(), table.maximumSize())
    en = table.horizontalHeader()
    largeur = sum(table.columnWidth(j) for j in range(table.columnCount())) + table.verticalHeader().width() + 2 * table.frameWidth() + 2
    hauteur = en.height() + sum(table.rowHeight(i) for i in range(table.rowCount())) + 2 * table.frameWidth() + 2
    table.setFixedSize(max(largeur, table.width()), max(hauteur, table.height()))
    try:
        return table.grab()
    finally:
        table.setMinimumSize(avant[1])
        table.setMaximumSize(avant[2])
        table.resize(avant[0])


def copierImage(w: QWidget, fenetre: QWidget, bouton: QPushButton | None = None) -> bool:
    """Met une image du bloc dans le presse-papiers (à coller dans Word, un mail, un compte rendu).

    Entrées : w (figure ou tableau), fenetre (pour le message flottant), bouton (facultatif : il passe au vert).
    Sortie : True si l'image est copiée.
    """
    image = _imageTableau(w) if isinstance(w, QTableWidget) else w.grab()
    ok = not image.isNull()
    if ok:
        QApplication.clipboard().setPixmap(image)
    confirmer(fenetre, bouton, ok, "Image copiée", "Copie impossible",
              "Image copiée dans le presse-papiers : à coller dans Word, un mail…" if ok else "Copie impossible.")  # fmt: skip
    return ok


def barreImage(w: QWidget, fenetre: QWidget) -> QWidget:
    """Petite barre « Copier l'image » à placer juste au-dessus d'une figure ou d'un tableau, à droite."""
    barre = QWidget()
    ligne = QHBoxLayout(barre)
    ligne.setContentsMargins(0, 0, 0, 0)
    ligne.addStretch(1)
    b = QPushButton("Copier l'image")
    b.setObjectName("petit")
    b.setToolTip("Met une image de ce bloc dans le presse-papiers : à coller dans Word, un mail, un compte rendu.")
    b.setAccessibleName("Copier l'image")
    b.clicked.connect(lambda: differer(lambda: copierImage(w, fenetre, b)))
    ligne.addWidget(b)
    return barre


def systemeSombre() -> bool:
    """Vrai si Windows (ou le système) est réglé sur le thème sombre : réglage de départ de l'application."""
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def contrasteEleve() -> bool:
    """Vrai si « Contraste élevé » est choisi pour les graphiques."""
    return bool(state.v.get("contraste"))


def _renforce(fig: Any) -> None:
    """Contraste élevé : traits épaissis, aires colorées plus opaques, quadrillage et textes plus marqués."""
    for t in fig.data:
        ligne = getattr(t, "line", None)
        if ligne is not None and getattr(ligne, "width", None):  # largeur 0 (bord d'une aire) : inchangée
            ligne.width = max(2.5, ligne.width * 1.8)
        fond = getattr(t, "fillcolor", None)
        if isinstance(fond, str) and fond.startswith("rgba("):
            *rvb, alpha = fond[5:-1].split(",")
            t.fillcolor = f"rgba({','.join(rvb)},{min(1.0, 2 * float(alpha)):g})"
    fig.update_layout(font_size=15)
    for a in fig.layout.annotations:
        if a.font.size is not None and a.font.size < 12:
            a.font.size = 12
    fig.update_xaxes(gridcolor="#8E86AA", linecolor=TEXTE, zerolinecolor=TEXTE, tickfont_size=14)
    fig.update_yaxes(gridcolor="#8E86AA", linecolor=TEXTE, zerolinecolor=TEXTE, tickfont_size=14)


_CONFIG_FIGURE = {"displaylogo": False, "scrollZoom": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]}


def _versSombre(texte: str) -> str:
    """Couleurs d'une figure (page ou JSON) passées à la palette sombre, comme sur le site."""
    texte = re.sub(r"#[0-9A-Fa-f]{6}", lambda m: FIGURE_SOMBRE.get(m[0].upper(), m[0]), texte)
    return texte.replace("rgba(255,255,255,0.8)", "rgba(26,22,38,0.8)")


class VueFigure(QWebEngineView):
    """Figure Plotly interactive, sans Internet : plotly.min.js est écrit une fois dans le dossier temporaire.

    Avec une clé (ex. « schema »), la vue est gardée quand sa section est redessinée : la figure suivante y est
    dessinée par Plotly.react, sans recharger la page, donc sans disparaître le temps du chargement.
    """

    def __init__(self, fig: Any, cle: str | None = None) -> None:
        super().__init__()
        self.setAcceptDrops(False)  # un fichier déposé sur une figure va à la fenêtre, qui l'ouvre
        self.cle, self.signature, self.prete = cle, None, False
        self.loadFinished.connect(self._chargee)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.montrer(fig)

    def _chargee(self, ok: bool) -> None:
        self.prete = ok

    def montrer(self, fig: Any) -> None:
        """Dessine fig : par Plotly.react si la page est chargée avec le même thème, sinon en rechargeant la page."""
        fig.update_layout(paper_bgcolor=FOND_FIGURE, plot_bgcolor=FOND_FIGURE)
        if contrasteEleve():
            _renforce(fig)
        sombre = bool(state.v.get("sombre"))
        if sombre:
            fig.update_layout(hoverlabel={"bgcolor": "#241F36", "font": {"color": "#EDE6F7"}})
        hauteur = int(fig.layout.height or 450)
        self.setFixedHeight(px(hauteur + 2))
        signature = (sombre, contrasteEleve(), facteur())  # thème, contraste ou taille changés : page rechargée
        if self.prete and signature == self.signature:
            donnees = fig.to_json()
            if sombre:
                donnees = _versSombre(donnees)
            self.page().runJavaScript(
                "(function(){var g=document.querySelector('.plotly-graph-div');if(!g||!window.Plotly)return;"
                f"var f={donnees};g.style.height='{hauteur}px';"
                f"Plotly.react(g,f.data,f.layout,{json.dumps(_CONFIG_FIGURE)});}})();"
            )
            return
        self.signature, self.prete = signature, False
        chemin = _DOSSIER_FIGURES / f"{uuid.uuid4().hex}.html"
        from plotly.offline import get_plotlyjs_version  # plotly déjà chargé : fig en vient

        poserPlotlyBasic(_DOSSIER_FIGURES, get_plotlyjs_version())  # sinon plotly écrit la version complète
        fig.write_html(chemin, include_plotlyjs="directory", full_html=True, default_width="100%",
                       default_height=f"{hauteur}px", config=_CONFIG_FIGURE)  # fmt: skip
        html = chemin.read_text(encoding="utf-8").replace("<body>", '<body style="margin:0;overflow:hidden">', 1)
        if sombre:  # la page ne contient que la figure : ses couleurs passent à la palette sombre, comme sur le site
            html = _versSombre(html).replace("<body style=\"", "<body style=\"background:#1A1626;", 1)
        chemin.write_text(html, encoding="utf-8")
        self.page().setBackgroundColor(QColor("#1A1626" if sombre else FOND_FIGURE))  # pas de flash blanc avant le dessin
        self.setZoomFactor(facteur())  # taille d'affichage : la figure entière (textes, traits, marges) est zoomée
        self.load(QUrl.fromLocalFile(str(chemin)))


def _ecrit(v: Any, fmt: str | None) -> str:
    """Case de tableau en texte : nombres à la française, vide pour une valeur absente."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    if isinstance(v, bool):
        return "oui" if v else "non"
    if fmt and isinstance(v, int | float):
        return exposants(fmt % v).replace(".", ",")
    if isinstance(v, float):
        return exposants(f"{v:g}").replace(".", ",")
    return str(v)


def ajusterHauteur(table: QTableWidget) -> None:
    """Hauteur du tableau selon ses lignes (bornée : un long tableau défile sur place)."""
    h = table.horizontalHeader().height() + 2 * table.frameWidth() + 18
    h += sum(table.rowHeight(i) for i in range(table.rowCount()))
    table.setFixedHeight(min(h, px(HAUTEUR_TABLEAU_MAX)))
    # le tableau défile sur place : sa largeur ne doit pas élargir le panneau
    table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
    table.setMinimumWidth(px(120))


def texteTableau(table: QTableWidget, selection: bool = False) -> str:
    """Contenu d'un tableau en texte à tabulations, à coller dans Excel (titres compris, sauf pour une sélection).

    Entrées : table, selection (True : seules les cases sélectionnées, si la sélection n'est pas vide).
    """
    lignes, colonnes, avecTitres = range(table.rowCount()), range(table.columnCount()), True
    if selection and table.selectedRanges():
        zone = table.selectedRanges()[0]
        lignes, colonnes, avecTitres = range(zone.topRow(), zone.bottomRow() + 1), range(zone.leftColumn(), zone.rightColumn() + 1), False
    cases = [[(table.item(i, j).text() if table.item(i, j) else "") for j in colonnes] for i in lignes]
    if avecTitres:
        cases.insert(0, [(table.horizontalHeaderItem(j).text() if table.horizontalHeaderItem(j) else "") for j in colonnes])
    return versTableur("\n".join("\t".join(ligne) for ligne in cases))  # pour Excel : « 1,2e5 », pas « 1,2·10⁵ » (du texte)


def _installerCopie(table: QTableWidget) -> None:
    """Ctrl+C copie la sélection, et le clic droit « Copier le tableau » copie tout, pour Excel."""
    action = QAction("Copier le tableau", table)
    def copier() -> None:
        QApplication.clipboard().setText(texteTableau(table))
        messageFlottant(table.window(), "Tableau copié : collez-le dans Excel.")

    action.triggered.connect(copier)
    table.addAction(action)
    table.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
    copie = QShortcut(QKeySequence.StandardKey.Copy, table)
    copie.setContext(Qt.ShortcutContext.WidgetShortcut)
    copie.activated.connect(lambda: QApplication.clipboard().setText(texteTableau(table, selection=True)))


class TableauDonnees(QTableWidget):
    """DataFrame en lecture seule. formats : {colonne: « %.4f »} ; couleurs : {colonne: valeur → (fond, texte)}."""

    def __init__(self, df: pd.DataFrame, formats: dict | None = None, couleurs: dict | None = None,
                 index: bool = False) -> None:  # fmt: skip
        super().__init__(len(df), len(df.columns))
        formats, couleurs = formats or {}, couleurs or {}
        self.setHorizontalHeaderLabels([str(c) for c in df.columns])
        for j, col in enumerate(df.columns):  # bulles du lexique (Cp, Cpk, ppm, IT, ES, EI…), les mêmes que sur le site
            if aide := aideTerme(str(col)):
                self.horizontalHeaderItem(j).setToolTip(aide)
        if index:
            self.setVerticalHeaderLabels([str(i) for i in df.index])
        else:
            self.verticalHeader().hide()
        for j, col in enumerate(df.columns):
            for i, v in enumerate(df[col].tolist()):
                item = QTableWidgetItem(_ecrit(v, formats.get(col)))
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if j == 0 and isinstance(v, str) and (aide := aideTerme(v)):
                    item.setToolTip(aide)
                if isinstance(v, int | float) and not isinstance(v, bool):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if col in couleurs and (c := couleurs[col](v)):
                    item.setBackground(QColor(c[0]))
                    item.setForeground(QColor(c[1]))
                self.setItem(i, j, item)
        self.setWordWrap(False)
        self.resizeColumnsToContents()
        for j in range(self.columnCount()):
            self.setColumnWidth(j, min(self.columnWidth(j), px(340)))
        self.horizontalHeader().setStretchLastSection(True)
        ajusterHauteur(self)
        _installerCopie(self)


class Colonne:
    """Colonne d'un TableauEditable : cle, titre, genre (« texte », « nombre », « liste »), options, fmt, aide."""

    def __init__(self, cle: str, titre: str, genre: str = "texte", options: Sequence[str] = (), fmt: str = "%g",
                 aide: str = "", libre: bool = False, mini: float | None = None) -> None:  # fmt: skip
        self.cle, self.titre, self.genre, self.options = cle, titre, genre, list(options)
        self.fmt, self.aide, self.libre, self.mini = fmt, aide, libre, mini


class _DelegueListe(QStyledItemDelegate):
    """Éditeur des colonnes à liste : QComboBox ; `libre` laisse taper une autre valeur (désignation ISO)."""

    def __init__(self, table: "TableauEditable") -> None:
        super().__init__(table)
        self.table = table

    def createEditor(self, parent: QWidget, option: Any, index: Any) -> QWidget:  # noqa: N802 : nom imposé par Qt
        col = self.table.colonnes[index.column()]
        if col.genre != "liste":
            return super().createEditor(parent, option, index)
        boite = QComboBox(parent)
        boite.setEditable(col.libre)
        boite.addItems(["", *col.options])
        boite.activated.connect(lambda: self.commitData.emit(boite))
        return boite

    def setEditorData(self, editeur: QWidget, index: Any) -> None:  # noqa: N802 : nom imposé par Qt
        if isinstance(editeur, QComboBox):
            editeur.setCurrentText(index.data() or "")
        else:
            super().setEditorData(editeur, index)

    def setModelData(self, editeur: QWidget, modele: Any, index: Any) -> None:  # noqa: N802 : nom imposé par Qt
        if isinstance(editeur, QComboBox):
            modele.setData(index, editeur.currentText())
        else:
            super().setModelData(editeur, modele, index)


_PLUS_MOINS = re.compile(r"^(?:±|\+/-|\+-)\s*(\d*[.,]?\d+)$")


def lireNombre(texte: str) -> float | None:
    """Nombre tapé avec un point ou une virgule ; None si le texte est vide ; ValueError s'il est illisible."""
    t = texte.strip().replace(",", ".").replace(" ", "").replace("\xa0", "").replace(" ", "").replace("−", "-")
    return None if not t else float(t)


def positionsDefilement(racine: QWidget) -> list[int]:
    """Position verticale des zones défilantes, à relever avant de redessiner une page (voir rendreDefilement)."""
    return [a.verticalScrollBar().value() for a in racine.findChildren(QScrollArea)]


def rendreDefilement(racine: QWidget, positions: list[int]) -> None:
    """Rend les positions relevées : le dessin est d'abord mis en place, sinon Qt les borne à une page encore vide."""
    for _ in range(10):  # les dispositions imbriquées se mettent en place en plusieurs passes
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        barres = [aire.verticalScrollBar() for aire in racine.findChildren(QScrollArea)]
        for barre, valeur in zip(barres, positions, strict=False):
            barre.setValue(valeur)
        if all(barre.value() == valeur for barre, valeur in zip(barres, positions, strict=False)):
            return


def dossierDepart(nom: str = "") -> str:
    """Point de départ d'une boîte de fichiers : le dernier dossier utilisé, suivi du nom proposé."""
    dossier = state.v.get(CLE_DOSSIER) or ""
    if not dossier or not Path(dossier).is_dir():
        return nom
    return str(Path(dossier) / nom) if nom else str(Path(dossier))


def retenirDossier(chemin: str) -> None:
    state.v[CLE_DOSSIER] = str(Path(chemin).parent)


class TableauEditable(QTableWidget):
    """Tableau de saisie. surChange(ligne, clé, valeur) reçoit chaque case validée (nombre, texte ou None).

    surBloc(liste de (ligne, clé, valeur)), facultatif, reçoit d'un coup un collage ou un effacement ; sans lui, surChange
    est appelé case par case.
    """

    def __init__(self, colonnes: list[Colonne], surChange: Callable[[int, str, Any], None],
                 surSelection: Callable[[int], None] | None = None,
                 surBloc: Callable[[list[tuple[int, str, Any]]], None] | None = None) -> None:  # fmt: skip
        super().__init__(0, len(colonnes))
        self.colonnes, self.surChange, self.surSelection = colonnes, surChange, surSelection
        self.surBloc = surBloc
        self.setAccessibleName("Tableau de saisie des maillons")
        self.lignes: list[dict] = []
        self.setHorizontalHeaderLabels([c.titre for c in colonnes])
        for j, c in enumerate(colonnes):
            self.horizontalHeaderItem(j).setToolTip(c.aide)
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.setItemDelegate(_DelegueListe(self))
        self.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
            | QAbstractItemView.EditTrigger.AnyKeyPressed
            | QAbstractItemView.EditTrigger.SelectedClicked
        )
        self.itemChanged.connect(self._change)
        self.currentCellChanged.connect(self._selection)
        _installerCopie(self)

    def _texte(self, c: Colonne, v: Any) -> str:
        if v is None or v == "" or (isinstance(v, float) and math.isnan(v)):
            return ""
        return _ecrit(float(v), c.fmt) if c.genre == "nombre" else str(v)

    def charger(self, lignes: list[dict]) -> None:
        """Affiche des lignes (dict par colonne) sans déclencher surChange ; la cellule courante reste en place."""
        self.blockSignals(True)
        self.lignes = lignes
        self.setRowCount(len(lignes))
        for i, ligne in enumerate(lignes):
            for j, c in enumerate(self.colonnes):
                item = self.item(i, j) or QTableWidgetItem()
                item.setText(self._texte(c, ligne.get(c.cle)))
                if c.genre == "nombre":
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(i, j, item)
        self.blockSignals(False)
        self.resizeColumnsToContents()
        self._etaler()
        ajusterHauteur(self)

    def _etaler(self) -> None:
        """Fenêtre large : la place libre est répartie entre les colonnes ; aucune ne devient plus étroite que son contenu."""
        titres = self.horizontalHeader()
        largeurs = [max(self.sizeHintForColumn(j), titres.sectionSizeHint(j)) for j in range(self.columnCount())]
        total = sum(largeurs)
        libre = max(0, self.viewport().width() - total)
        reste = libre
        for j, largeur in enumerate(largeurs):
            plus = reste if j == len(largeurs) - 1 else libre * largeur // total
            reste -= plus
            self.setColumnWidth(j, largeur + plus)

    def resizeEvent(self, evenement: Any) -> None:  # noqa: N802 : nom imposé par Qt
        super().resizeEvent(evenement)
        self._etaler()

    @staticmethod
    def _lire(c: Colonne, texte: str) -> list[tuple[str, Any]]:
        """Texte d'une case → liste de (clé, valeur) ; ValueError (avec le message à montrer) s'il est refusé."""
        texte = texte.strip()
        if c.cle == "es" and (pm := _PLUS_MOINS.match(texte)):  # « ±0,1 » : ES = 0,1 et EI = −0,1
            x = float(pm[1].replace(",", "."))
            return [("es", x), ("ei", -x)]
        if c.genre == "nombre":
            try:
                valeur = lireNombre(texte)
                if valeur is not None and not math.isfinite(valeur):
                    raise ValueError
            except ValueError:
                raise ValueError(f"{c.titre} : « {texte} » n'est pas un nombre.") from None
            if valeur is not None and c.mini is not None and valeur < c.mini:
                raise ValueError(f"{c.titre} : « {texte} » refusé, minimum {c.mini:g}.")
            return [(c.cle, valeur)]
        if c.genre == "liste" and not c.libre and texte:
            connus = {o.lower(): o for o in c.options} | ({"-": "−"} if "−" in c.options else {})
            if texte.lower() not in connus:
                raise ValueError(f"{c.titre} : « {texte} » n'est pas dans la liste.")
            texte = connus[texte.lower()]
        return [(c.cle, texte or None)]

    def _change(self, item: QTableWidgetItem) -> None:
        i, c = item.row(), self.colonnes[item.column()]
        try:
            changements = self._lire(c, item.text())
        except ValueError as e:  # saisie refusée : la case reprend sa valeur, et un message le dit
            self.blockSignals(True)
            item.setText(self._texte(c, self.lignes[i].get(c.cle)))
            self.blockSignals(False)
            messageFlottant(self.window(), f"{e} La valeur précédente est gardée.", "erreur")
            return
        differer(lambda: [self.surChange(i, cle, v) for cle, v in changements])

    def _ecrireBloc(self, cases: list[tuple[int, int, str]], ignorees: int = 0) -> None:
        """Valide les cases (ligne, colonne, texte) puis les envoie d'un seul geste (une seule étape d'annulation)."""
        changements, refus = [], []
        for i, j, texte in cases:
            try:
                changements += [(i, cle, v) for cle, v in self._lire(self.colonnes[j], texte)]
            except ValueError as e:
                refus.append(str(e))
        messages = [f"{len(refus)} case(s) refusée(s), dont : {refus[0]}"] if refus else []
        if ignorees:
            messages.append(f"{ignorees} ligne(s) en trop ignorée(s) : ajoutez d'abord des lignes au tableau.")
        if messages:
            messageFlottant(self.window(), " ".join(messages), "erreur")
        if not changements:
            return
        if self.surBloc is not None:
            differer(lambda: self.surBloc(changements))
        else:
            differer(lambda: [self.surChange(*c) for c in changements])

    def _coller(self) -> None:
        """Ctrl+V : bloc à tabulations (Excel) posé à partir de la case courante."""
        texte = QApplication.clipboard().text().replace("\r\n", "\n").rstrip("\n")
        if not texte or self.currentRow() < 0:
            return
        lignes = [ligne.split("\t") for ligne in texte.split("\n")]
        i0, j0 = self.currentRow(), max(self.currentColumn(), 0)
        cases = [(i0 + k, j0 + n, x) for k, ligne in enumerate(lignes) if i0 + k < self.rowCount()
                 for n, x in enumerate(ligne) if j0 + n < self.columnCount()]  # fmt: skip
        self._ecrireBloc(cases, max(0, i0 + len(lignes) - self.rowCount()))

    def keyPressEvent(self, evenement: Any) -> None:  # noqa: N802 : nom imposé par Qt
        if evenement.matches(QKeySequence.StandardKey.Paste):
            self._coller()
        elif self.state() == QAbstractItemView.State.EditingState:
            super().keyPressEvent(evenement)
        elif evenement.key() == Qt.Key.Key_Delete:
            self._ecrireBloc([(x.row(), x.column(), "") for x in self.selectedIndexes()])
        elif evenement.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._descendre()
        else:
            super().keyPressEvent(evenement)

    def _descendre(self) -> None:
        if 0 <= self.currentRow() < self.rowCount() - 1:
            self.setCurrentCell(self.currentRow() + 1, self.currentColumn())

    def closeEditor(self, editeur: QWidget, indice: Any) -> None:  # noqa: N802 : nom imposé par Qt
        super().closeEditor(editeur, indice)
        if indice == QAbstractItemDelegate.EndEditHint.SubmitModelCache:  # Entrée (pas Tab ni perte du focus)
            self._descendre()

    def _selection(self, ligne: int, _colonne: int, avant: int, _colonneAvant: int) -> None:
        if self.surSelection and ligne >= 0 and ligne != avant:
            differer(lambda: self.surSelection(ligne))


class ChampTexte(QLineEdit):
    """Champ d'une ligne : une fois la saisie validée, Ctrl+Z et Ctrl+Y reviennent à l'étude (menu Édition)."""

    def event(self, evenement: Any) -> bool:
        if (
            evenement.type() == QEvent.Type.ShortcutOverride
            and not self.isModified()  # rien de tapé depuis la validation : le champ n'a rien à annuler lui-même
            and (evenement.matches(QKeySequence.StandardKey.Undo) or evenement.matches(QKeySequence.StandardKey.Redo))
        ):
            evenement.ignore()
            return True
        return super().event(evenement)


class ChampNombre(ChampTexte):
    """Nombre tapé au clavier (point ou virgule) ; peut rester vide si `vide` ; borné par mini et maxi."""

    def __init__(self, valeur: float | None, decimales: int, mini: float | None, maxi: float | None, vide: bool,
                 surValide: Callable[[float | None], None]) -> None:  # fmt: skip
        super().__init__()
        self.decimales, self.mini, self.maxi, self.vide, self.surValide = decimales, mini, maxi, vide, surValide
        self.valeur = valeur
        self._ecrire()
        self.editingFinished.connect(self._valider)

    def _ecrire(self) -> None:
        if self.valeur is None:
            self.setText("")
        elif self.decimales == 0:
            self.setText(f"{self.valeur:.0f}")
        else:
            self.setText(f"{self.valeur:.{self.decimales}f}".replace(".", ","))

    def _valider(self) -> None:
        try:
            v = lireNombre(self.text())
            if v is None and not self.vide:
                raise ValueError
            if v is not None and not math.isfinite(v):
                raise ValueError
        except ValueError:
            tape = self.text().strip()
            self._ecrire()
            motif = f"« {tape} » n'est pas un nombre." if tape else "Ce champ ne peut pas rester vide."
            messageFlottant(self.window(), f"{motif} La valeur précédente est gardée.", "erreur")
            return
        borne = ""
        if v is not None:
            if self.mini is not None and v < self.mini:
                v, borne = self.mini, "minimum"
            if self.maxi is not None and v > self.maxi:
                v, borne = self.maxi, "maximum"
            v = int(round(v)) if self.decimales == 0 else v
        change = v != self.valeur
        self.valeur = v
        self._ecrire()
        if borne:
            messageFlottant(self.window(), f"Valeur ramenée au {borne} : {self.text()}.", "erreur")
        if change:
            self.surValide(v)


CLE_ECHELLE = "schema.echelle"  # True : schéma à l'échelle (défaut), False : schéma lisible


class Zone:
    """Emplacement où écrire : mêmes gestes partout (titre, texte, tableau, figure, champs, boutons)."""

    def __init__(self, page: "Page", disposition: Any, section: "Section | None" = None) -> None:
        self.page, self.d, self.section_ = page, disposition, section

    def _ajouter(self, w: QWidget) -> QWidget:
        self.d.addWidget(w)
        return w

    def _libelle(self, texte: str, nom: str, md: bool = False) -> QLabel:
        lab = QLabel(texte)
        lab.setObjectName(nom)
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lab.setTextFormat(Qt.TextFormat.MarkdownText if md else Qt.TextFormat.PlainText)
        if nom not in ("texte", "legende"):
            return self._ajouter(lab)
        ligne = QWidget()  # paragraphe : calé à gauche et borné en largeur, la zone gardant toute la sienne
        h = QHBoxLayout(ligne)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        lab.setMaximumWidth(px(LARGEUR_PARAGRAPHE))
        h.addWidget(lab, 1000)
        h.addStretch(1)
        self._ajouter(ligne)
        return lab

    def titre(self, texte: str) -> None:
        self._libelle(texte, "titre")

    def sousTitre(self, texte: str) -> None:
        self._libelle(texte, "sousTitre")

    def texte(self, md: str) -> None:
        """Texte en Markdown (gras, listes)."""
        self._libelle(md, "texte", md=True)

    def legende(self, texte: str) -> None:
        self._libelle(texte, "legende")

    def attente(self, texte: str) -> None:
        """Emplacement réservé : dit ce qui s'affichera là, tant qu'il n'y a rien à montrer."""
        self._libelle(texte, "attente").setAlignment(Qt.AlignmentFlag.AlignCenter)

    def message(self, niveau: str, texte: str) -> None:
        """Bandeau coloré : niveau « info », « succes », « avertissement » ou « erreur »."""
        lab = self._libelle(texte, "message", md=True)
        fond, encre = COULEURS_MESSAGE[niveau]
        lab.setStyleSheet(f"background:{fond};color:{encre};padding:{px(8)}px;border-radius:{px(5)}px;")

    def info(self, texte: str) -> None:
        self.message("info", texte)

    def succes(self, texte: str) -> None:
        self.message("succes", texte)

    def avertissement(self, texte: str) -> None:
        self.message("avertissement", texte)

    def erreur(self, texte: str) -> None:
        self.message("erreur", texte)

    def messageGarde(self, cle: str) -> None:
        """Affiche puis oublie le message (niveau, texte) gardé sous cle."""
        m = state.v.pop(cle, None)
        if m:
            self.message(m[0], m[1])

    def metrique(self, libelle: str, valeur: str, aide: str | None = None) -> None:
        cadre = QFrame()
        cadre.setObjectName("metrique")
        cadre.setToolTip(aide or aideTerme(libelle))
        col = QVBoxLayout(cadre)
        col.setContentsMargins(px(8), px(4), px(8), px(4))
        col.setSpacing(0)
        haut, bas = QLabel(libelle), QLabel(valeur)
        haut.setObjectName("metriqueLibelle")
        haut.setWordWrap(True)
        bas.setObjectName("metriqueValeur")
        bas.setWordWrap(True)
        bas.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        col.addWidget(haut)
        col.addWidget(bas)
        if valeur in COULEURS_VERDICT:  # une valeur qui est un verdict porte sa couleur de statut
            fond, encre = COULEURS_VERDICT[valeur]
            cadre.setStyleSheet(f"#metrique {{ background:{fond}; }} #metrique QLabel {{ color:{encre}; }}")
        self._ajouter(cadre)

    def metriques(self, valeurs: Sequence[tuple], parLigne: int = 4) -> None:
        """Ligne(s) de valeurs clés : tuples (libellé, valeur) ou (libellé, valeur, aide)."""
        for debut in range(0, len(valeurs), parLigne):
            cols = self.colonnes(parLigne)
            for col, v in zip(cols, valeurs[debut : debut + parLigne], strict=False):
                col.metrique(*v)

    def tableau(self, df: pd.DataFrame, formats: dict | None = None, couleurs: dict | None = None,
                index: bool = False) -> None:  # fmt: skip
        t = TableauDonnees(df, formats, couleurs, index)
        self._ajouter(barreImage(t, self.page.fenetre))
        self._ajouter(t)

    def figure(self, fig: Any, legende: str | None = None, cle: str | None = None) -> None:
        """Figure Plotly. Avec cle, la vue de même clé gardée par la section redessinée est reprise (voir VueFigure)."""
        gardees = getattr(self.page, "vuesGardees", {}).get(cle) if cle else None
        if gardees:
            vue = gardees.pop(0)
            vue.montrer(fig)
        else:
            vue = VueFigure(fig, cle)
        self._ajouter(barreImage(vue, self.page.fenetre))
        self._ajouter(vue)
        if legende:
            self.legende(legende)

    def schema(self, probleme: dict, apercu: dict | None = None) -> "Section":
        """Schéma de la chaîne avec le bouton « à l'échelle / pas à l'échelle » (choix gardé pour tous les schémas).

        La vue du schéma est gardée d'un dessin à l'autre : le schéma ne disparaît pas pendant la saisie.
        """
        from chainecotes.plots.schema import figureSchema

        def rendu(s: "Zone") -> None:
            echelle = bool(state.v.get(CLE_ECHELLE, True))
            s.bouton("Schéma : à l'échelle" if echelle else "Schéma : pas à l'échelle", bascule,
                     aide="À l'échelle : flèches proportionnelles aux cotes. Pas à l'échelle : « schéma lisible », "
                     "longueurs en racine carrée de la cote quand les cotes sont très différentes.")  # fmt: skip
            s.figure(*figureSchema(probleme, apercu, echelle), cle="schema")

        def bascule() -> None:
            state.v[CLE_ECHELLE] = not state.v.get(CLE_ECHELLE, True)
            section.rafraichir()

        section = self.section(rendu)
        return section

    def formule(self, tex: str) -> None:
        """Formule en vrais caractères (indices, exposants, fractions en petit tableau) : texte, sans image."""
        lab = QLabel(texVersHtml(tex))
        lab.setTextFormat(Qt.TextFormat.RichText)
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lab.setStyleSheet(f"background:{fondFigure()};padding:{px(6)}px;")
        self._ajouter(lab)

    def colonnes(self, poids: int | Sequence[int]) -> list["Zone"]:
        """Colonnes côte à côte (nombre, ou poids relatifs)."""
        poids = [1] * poids if isinstance(poids, int) else list(poids)
        ligne = QWidget()
        h = QHBoxLayout(ligne)
        h.setContentsMargins(0, 0, 0, 0)
        zones = []
        for p in poids:
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            v.setAlignment(Qt.AlignmentFlag.AlignTop)
            h.addWidget(w, p)
            zones.append(Zone(self.page, v, self.section_))
        self._ajouter(ligne)
        return zones

    def cadre(self) -> "Zone":
        """Encadré : contenu groupé d'une carte."""
        w = QFrame()
        w.setObjectName("cadre")
        v = QVBoxLayout(w)
        self._ajouter(w)
        return Zone(self.page, v, self.section_)

    def repliable(self, titre: str, ouvert: bool = False, rendu: Callable[["Zone"], None] | None = None) -> "Zone":
        """Bloc repliable ; son état survit aux reconstructions. Avec `rendu`, le contenu n'est bâti qu'à l'ouverture."""
        cle = f"repli.{titre}"
        ouvert = bool(state.v.get(cle, ouvert))
        tete = QToolButton()
        tete.setObjectName("repli")
        tete.setText(titre)
        tete.setCheckable(True)
        tete.setChecked(ouvert)
        tete.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        tete.setArrowType(Qt.ArrowType.DownArrow if ouvert else Qt.ArrowType.RightArrow)
        tete.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        corps = QWidget()
        v = QVBoxLayout(corps)
        v.setContentsMargins(12, 2, 0, 6)
        zone = Zone(self.page, v, self.section_)
        corps.setVisible(ouvert)
        bati = {"fait": rendu is None}

        def basculer(actif: bool) -> None:
            state.v[cle] = actif
            tete.setArrowType(Qt.ArrowType.DownArrow if actif else Qt.ArrowType.RightArrow)
            if actif and not bati["fait"]:
                bati["fait"] = True
                rendu(zone)
            corps.setVisible(actif)

        tete.toggled.connect(basculer)
        self._ajouter(tete)
        self._ajouter(corps)
        if ouvert and not bati["fait"]:
            bati["fait"] = True
            rendu(zone)
        return zone

    def onglets(self, rendus: dict[str, Callable[["Zone"], None]], cle: str | None = None) -> None:
        """Onglets : le contenu d'un onglet n'est bâti qu'à sa première ouverture (figures coûteuses)."""
        tabs = QTabWidget()
        zones: list[Zone] = []
        for nom in rendus:
            w = QWidget()
            v = QVBoxLayout(w)
            v.setAlignment(Qt.AlignmentFlag.AlignTop)
            aire = defilable(w)
            _garderDefilement(aire)
            tabs.addTab(aire, nom)
            zones.append(Zone(self.page, v, self.section_))
        noms, faits = list(rendus), set()

        def ouvrir(i: int) -> None:
            if cle:
                state.v[cle] = noms[i]
            if i not in faits:
                faits.add(i)
                rendus[noms[i]](zones[i])

        tabs.setMinimumHeight(px(620))
        depart = noms.index(state.v[cle]) if cle and state.v.get(cle) in noms else 0
        tabs.setCurrentIndex(depart)
        ouvrir(depart)
        tabs.currentChanged.connect(ouvrir)
        self._ajouter(tabs)

    def section(self, rendu: Callable[["Zone"], None]) -> "Section":
        s = Section(self.page, rendu)
        self._ajouter(s)
        s.rafraichir()
        return s

    def bouton(self, texte: str, action: Callable[[], None], primaire: bool = False, actif: bool = True,
               aide: str | None = None) -> QPushButton:  # fmt: skip
        b = QPushButton(texte)
        b.setObjectName("primaire" if primaire else "bouton")
        b.setEnabled(actif)
        b.setToolTip(aide or "")
        b.clicked.connect(lambda: differer(action))
        self._ajouter(b)
        return b

    def modes(self, actuel: str) -> None:
        """Barre des modes de l'étude en cours ; le mode affiché est mis en avant."""
        from chainecotes.bureau.libre_modele import libreDispo

        for col, (ident, libelle) in zip(self.colonnes(len(MODES_ETUDE)), MODES_ETUDE, strict=True):
            if ident == "libre" and not libreDispo():
                col.bouton(libelle, lambda: None, actif=False,
                           aide="Le mode Libre ne gère qu'une cote condition : retirez la seconde cote condition pour l'utiliser.")  # fmt: skip
                continue
            col.bouton(libelle, lambda i=ident: self.page.aller(i), primaire=ident == actuel)

    def lien(self, page: str, texte: str) -> None:
        """Lien vers une autre page de l'application."""
        b = QPushButton(texte)
        b.setObjectName("lien")
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: differer(lambda: self.page.aller(page)))
        self._ajouter(b)

    def telecharger(self, libelle: str, donnees: bytes | str | Callable[[], bytes | str], nomFichier: str) -> None:
        """Bouton d'enregistrement : demande où écrire le fichier ; donnees peut être une fonction (bâti au clic)."""

        def ecrire() -> None:
            chemin, _ = QFileDialog.getSaveFileName(self.page, "Enregistrer", dossierDepart(nomFichier))
            if not chemin:
                return
            retenirDossier(chemin)
            try:
                contenu = donnees() if callable(donnees) else donnees
            except ErreurChaine as e:  # saisie invalide : message à l'écran plutôt qu'une erreur de l'application
                QMessageBox.warning(self.page, "Enregistrement impossible", e.message)
                confirmer(self.page.fenetre, b, False, "", "Enregistrement impossible", "Enregistrement impossible.")
                return
            try:
                ecrireSansPerte(chemin, contenu)
            except OSError as e:
                QMessageBox.warning(self.page, "Enregistrement impossible", str(e))
                confirmer(self.page.fenetre, b, False, "", "Enregistrement impossible", "Enregistrement impossible.")
            else:
                confirmer(self.page.fenetre, b, True, "Enregistré", message=f"Fichier enregistré : {Path(chemin).name}")

        b = self.bouton(libelle, ecrire)

    def ouvrirFichier(self, libelle: str, filtre: str, action: Callable[[list[tuple[str, bytes]]], None],
                      multiple: bool = False, aide: str | None = None) -> None:  # fmt: skip
        """Bouton d'ouverture : action reçoit la liste des (nom, octets) des fichiers choisis."""

        def ouvrir() -> None:
            if multiple:
                chemins, _ = QFileDialog.getOpenFileNames(self.page, libelle, dossierDepart(), filtre)
            else:
                chemin, _ = QFileDialog.getOpenFileName(self.page, libelle, dossierDepart(), filtre)
                chemins = [chemin] if chemin else []
            if chemins:
                retenirDossier(chemins[0])
                state.v["fichier.chemin"] = chemins[0]  # lu par les pages qui ouvrent une étude (Ctrl+S y réécrit)
                action([(Path(c).name, Path(c).read_bytes()) for c in chemins])

        self.bouton(libelle, ouvrir, aide=aide)

    def _etiquette(self, libelle: str, w: QWidget, aide: str | None) -> QWidget:
        w.setToolTip(aide or "")
        if libelle:
            lab = QLabel(libelle)
            lab.setObjectName("etiquette")
            lab.setWordWrap(True)
            lab.setToolTip(aide or "")
            lab.setBuddy(w)  # lecteur d'écran : le champ porte le nom de son étiquette
            w.setAccessibleName(libelle)
            self._ajouter(lab)
        return self._ajouter(w)

    def _rappel(self, cle: str, valeur: Any, apres: Callable[[], None] | None) -> None:
        state.v[cle] = valeur
        if apres:
            differer(apres)

    def liste(self, libelle: str, options: Sequence, cle: str, format: Callable[[Any], str] = str, defaut: Any = None,
              apres: Callable[[], None] | None = None, aide: str | None = None, actif: bool = True) -> Any:  # fmt: skip
        """Liste déroulante ; renvoie la valeur choisie (celle gardée, sinon `defaut`, sinon la première)."""
        options = list(options)
        v = state.v.get(cle, defaut)
        v = v if v in options else (defaut if defaut in options else options[0] if options else None)
        state.v[cle] = v
        boite = QComboBox()
        # un libellé long ne doit pas élargir le panneau : la liste se replie, le menu déroulant garde le texte entier
        boite.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        boite.setMinimumContentsLength(8)
        boite.addItems([format(o) for o in options])
        boite.setEnabled(actif)
        if v in options:
            boite.setCurrentIndex(options.index(v))
        boite.activated.connect(lambda i: self._rappel(cle, options[i], apres))
        boite.wheelEvent = lambda e: e.ignore()  # la molette fait défiler la page, pas la liste
        self._etiquette(libelle, boite, aide)
        return v

    def radio(self, libelle: str, options: Sequence, cle: str, format: Callable[[Any], str] = str, defaut: Any = None,
              apres: Callable[[], None] | None = None, aide: str | None = None, vertical: bool = False) -> Any:  # fmt: skip
        """Boutons radio ; renvoie la valeur choisie."""
        options = list(options)
        v = state.v.get(cle, defaut)
        v = v if v in options else options[0]
        state.v[cle] = v
        groupe = QWidget()
        d = QVBoxLayout(groupe) if vertical else QHBoxLayout(groupe)
        d.setContentsMargins(0, 0, 0, 0)
        boutons = QButtonGroup(groupe)
        for i, o in enumerate(options):
            b = QRadioButton(format(o))
            b.setChecked(o == v)
            boutons.addButton(b, i)
            d.addWidget(b)
        if not vertical:
            d.addStretch(1)
        boutons.idClicked.connect(lambda i: self._rappel(cle, options[i], apres))
        self._etiquette(libelle, groupe, aide)
        return v

    def multi(self, libelle: str, options: Sequence, cle: str, format: Callable[[Any], str] = str,
              apres: Callable[[], None] | None = None, aide: str | None = None) -> list:  # fmt: skip
        """Choix multiple par cases à cocher ; renvoie la liste choisie, dans l'ordre des options."""
        options = list(options)
        choisis = [o for o in options if o in state.v.get(cle, [])]
        state.v[cle] = choisis
        boite = QListWidget()
        for o in options:
            it = QListWidgetItem(format(o))
            it.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if o in choisis else Qt.CheckState.Unchecked)
            boite.addItem(it)
        boite.setFixedHeight(px(min(150, 8 + 22 * len(options))))

        def change() -> None:
            coches = [o for i, o in enumerate(options) if boite.item(i).checkState() == Qt.CheckState.Checked]
            if coches != state.v.get(cle):
                self._rappel(cle, coches, apres)

        boite.itemChanged.connect(lambda _it: change())
        self._etiquette(libelle, boite, aide)
        return choisis

    def nombre(self, libelle: str, cle: str, defaut: float | None = 0.0, mini: float | None = None,
               maxi: float | None = None, decimales: int = 3, vide: bool = False,
               apres: Callable[[], None] | None = None, aide: str | None = None, actif: bool = True) -> Any:  # fmt: skip
        """Champ numérique ; decimales = 0 : entier ; vide = True : peut rester sans valeur (None)."""
        v = state.v.get(cle, defaut)
        state.v[cle] = v
        champ = ChampNombre(v, decimales, mini, maxi, vide, lambda x: self._rappel(cle, x, apres))
        champ.setEnabled(actif)
        self._etiquette(libelle, champ, aide)
        return v

    def saisie(self, libelle: str, cle: str, defaut: str = "", apres: Callable[[], None] | None = None,
               aide: str | None = None, indice: str = "", longueur: int | None = None) -> str:  # fmt: skip
        """Champ de texte ; le texte est pris en compte à la sortie du champ (ou Entrée)."""
        v = state.v.get(cle, defaut)
        state.v[cle] = v
        champ = ChampTexte(v)
        champ.setPlaceholderText(indice)
        if longueur:
            champ.setMaxLength(longueur)

        def valider() -> None:
            champ.setModified(False)
            if champ.text() != state.v.get(cle):
                self._rappel(cle, champ.text(), apres)

        champ.editingFinished.connect(valider)
        self._etiquette(libelle, champ, aide)
        return v

    def zoneTexte(self, libelle: str, cle: str) -> None:
        """Texte sur plusieurs lignes, lu dans state.v[cle] à chaque frappe."""
        champ = QPlainTextEdit(state.v.get(cle, ""))
        champ.setFixedHeight(px(110))
        champ.textChanged.connect(lambda: state.v.__setitem__(cle, champ.toPlainText()))
        self._etiquette(libelle, champ, None)

    def case(self, libelle: str, cle: str, defaut: bool = False, apres: Callable[[], None] | None = None,
             aide: str | None = None) -> bool:  # fmt: skip
        v = bool(state.v.get(cle, defaut))
        state.v[cle] = v
        c = QCheckBox(libelle)
        c.setChecked(v)
        c.setToolTip(aide or "")
        c.toggled.connect(lambda x: self._rappel(cle, x, apres))
        self._ajouter(c)
        return v

    def curseur(self, libelle: str, cle: str, defaut: float, mini: float, maxi: float, pas: float, fmt: str = "%g",
                continu: Callable[[], None] | None = None, apres: Callable[[], None] | None = None,
                aide: str | None = None) -> float:  # fmt: skip
        """Curseur ; `continu` est appelé pendant le glissement, `apres` au relâchement."""
        v = float(state.v.get(cle, defaut))
        state.v[cle] = v
        c = QSlider(Qt.Orientation.Horizontal)
        c.setRange(0, round((maxi - mini) / pas))
        c.setValue(round((v - mini) / pas))
        tete = QLabel(f"{libelle} : {(fmt % v).replace('.', ',')}")
        tete.setObjectName("etiquette")
        tete.setToolTip(aide or "")
        c.setToolTip(aide or "")
        c.wheelEvent = lambda e: e.ignore()

        def bouge(i: int) -> None:
            x = mini + i * pas
            state.v[cle] = x
            tete.setText(f"{libelle} : {(fmt % x).replace('.', ',')}")
            if continu:
                differer(continu)

        c.valueChanged.connect(bouge)
        if apres:
            c.sliderReleased.connect(lambda: differer(apres))
        self._ajouter(tete)
        self._ajouter(c)
        return v


class Section(QWidget):
    """Partie de page redessinée d'un bloc par sa fonction de rendu."""

    def __init__(self, page: "Page", rendu: Callable[[Zone], None]) -> None:
        super().__init__()
        self.page, self.rendu = page, rendu
        self.disposition = QVBoxLayout(self)
        self.disposition.setContentsMargins(0, 0, 0, 0)
        self.disposition.setAlignment(Qt.AlignmentFlag.AlignTop)

    def rafraichir(self) -> None:
        self.setUpdatesEnabled(False)
        # les figures à clé sont mises de côté (rattachées à la page, cachées) pour être reprises par le rendu
        gardees = getattr(self.page, "vuesGardees", None)
        miseDeCote: list[VueFigure] = []
        if gardees is not None:
            for vue in self.findChildren(VueFigure):
                if vue.cle:
                    vue.setParent(self.page)
                    vue.hide()
                    gardees.setdefault(vue.cle, []).append(vue)
                    miseDeCote.append(vue)
        vider(self.disposition)
        try:
            self.rendu(Zone(self.page, self.disposition, self))
        finally:
            for vue in miseDeCote:  # non reprise : détruite comme avant
                reste = gardees.get(vue.cle, [])
                if vue in reste:
                    reste.remove(vue)
                    vue.deleteLater()
            self.setUpdatesEnabled(True)


def _garderDefilement(aire: QScrollArea) -> None:
    """Le défilement choisi survit à un changement de taille passager (partie voisine redessinée pendant la saisie).

    Qt ramène la valeur dans la nouvelle plage quand celle-ci rétrécit ; la position voulue est gardée à part et
    rendue dès que la plage le permet de nouveau.
    """
    barre = aire.verticalScrollBar()
    etat = {"voulu": barre.value(), "borne": False}

    def valeur(v: int) -> None:
        if etat["borne"]:  # valeur ramenée par Qt dans une plage passagèrement plus courte : le choix reste
            etat["borne"] = False
            return
        etat["voulu"] = v

    def plage(_mini: int, maxi: int) -> None:
        if barre.value() > maxi:
            etat["borne"] = True
        elif etat["voulu"] <= maxi and barre.value() != etat["voulu"]:
            barre.setValue(etat["voulu"])

    barre.valueChanged.connect(valeur)
    barre.rangeChanged.connect(plage)


def defilable(contenu: QWidget) -> QScrollArea:
    a = QScrollArea()
    a.setWidgetResizable(True)
    a.setFrameShape(QFrame.Shape.NoFrame)
    a.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)  # jamais de contenu coupé
    a.setWidget(contenu)
    return a


class Page(QWidget):
    """Page de la fenêtre. Une page simple redéfinit rendre(zone) ; une page à deux panneaux, construire()."""

    def __init__(self, fenetre: Any) -> None:
        super().__init__()
        self.fenetre = fenetre
        self.d = QVBoxLayout(self)
        self.d.setContentsMargins(16, 10, 8, 8)
        self.sections: list[Section] = []
        self.bati = False
        self.vuesGardees: dict[str, list[VueFigure]] = {}  # figures à clé, le temps qu'une section se redessine
        self._apparence: tuple | None = None

    # page qui ne dépend pas de l'étude (tables, matériaux, exemples) : rebâtie seulement si l'apparence change
    statique = False

    def aller(self, page: str) -> None:
        self.fenetre.aller(page)

    def afficher(self) -> None:
        """Appelée à chaque ouverture de la page : tout repart de l'état courant (page statique : apparence seule)."""
        apparence = (state.v.get("taille"), bool(state.v.get("sombre")), contrasteEleve())
        if not self.bati:
            self.bati = True
            self.construire()
        elif self.statique and apparence == self._apparence:
            return
        self._apparence = apparence
        for s in self.sections:
            s.rafraichir()

    def construire(self) -> None:
        s = Section(self, self.rendre)
        self.sections.append(s)
        self.d.addWidget(defilable(s))

    def rendre(self, z: Zone) -> None:
        raise NotImplementedError

    def deuxPanneaux(self, tete: Callable[[Zone], None], gauche: Callable[[Zone], None],
                     droite: Callable[[Zone], None],
                     assembler: Callable[[QWidget, QWidget], QWidget] | None = None) -> tuple[Section, Section]:  # fmt: skip
        """En-tête puis saisie à gauche et visualisation à droite, chacune défilant seule.

        `assembler` remplace le partage par défaut (page Étude : disposition au choix sur une fenêtre large).
        """
        haut = Section(self, tete)
        sg, sd = Section(self, gauche), Section(self, droite)
        self.sections += [haut, sg, sd]
        self.d.addWidget(haut)
        self.d.addWidget((assembler or partage)(sg, sd), 1)
        return sg, sd


def partage(gauche: QWidget, droite: QWidget) -> QSplitter:
    """Deux panneaux défilants côte à côte, séparés par une barre déplaçable."""
    s = QSplitter(Qt.Orientation.Horizontal)
    s.addWidget(defilable(gauche))
    s.addWidget(defilable(droite))
    s.setStretchFactor(0, 2)
    s.setStretchFactor(1, 3)
    s.setSizes([560, 840])
    return s


def appliquerTheme(app: QApplication) -> None:
    """Thème clair ou sombre, aux couleurs du site (docs/style.css), qui sont celles de MecaStruct RdM Pro, à la
    taille d'affichage choisie.

    `bord` : contour discret des cartes ; `fort` : champs, boutons et onglets ; `bandeau` : en-têtes de tableau et menu.
    """
    _poserCouleurs(bool(state.v.get("sombre")))
    if state.v.get("sombre"):
        fond, carte, encre, discret, bord, fort = "#0F0C18", "#1A1626", "#EDE6F7", "#B7ABD8", "#3A3254", "#9F91CC"
        accent, bandeau, lien, menu, texteMenu = "#7A68C0", "#2C2348", "#C8BDF0", "#1A1626", "#EDE6F7"
    else:
        fond, carte, encre, discret, bord, fort = "#F6F4FA", FOND_FIGURE, "#2A1B4A", "#5E5577", "#C9C1E0", "#5C4B99"
        accent, bandeau, lien, menu, texteMenu = "#5C4B99", "#3D246C", "#4A3A8C", "#3D246C", "#FFFFFF"
    ok, ko = COULEURS_MESSAGE["succes"], COULEURS_MESSAGE["erreur"]

    def pt(n: float) -> str:
        return f"{n * facteur():g}pt"

    palette = app.palette()  # liens (« À propos », textes) à la couleur du thème : lisibles en clair comme en sombre
    palette.setColor(QPalette.ColorRole.Link, QColor(lien))
    palette.setColor(QPalette.ColorRole.LinkVisited, QColor(lien))
    app.setPalette(palette)
    app.setStyleSheet(f"""
    QWidget {{ background:{fond}; color:{encre}; font-size:{pt(10)}; }}
    QLabel {{ background:transparent; }}
    QToolTip {{ background:{carte}; color:{encre}; border:1px solid {fort}; }}
    #titre {{ font-size:{pt(19)}; font-weight:bold; }}
    #sousTitre {{ font-size:{pt(13)}; font-weight:bold; margin-top:{px(8)}px; border-bottom:2px solid {bord}; padding-bottom:{px(2)}px; }}
    #legende {{ font-size:{pt(9)}; color:{discret}; }}
    #etiquette {{ font-size:{pt(9)}; margin-top:{px(3)}px; }}
    #metrique, #cadre {{ background:{carte}; border:1px solid {bord}; border-radius:{px(5)}px; }}
    #metrique QLabel, #cadre QLabel, #cadre QWidget {{ background:transparent; }}
    #metriqueLibelle {{ font-size:{pt(8)}; }}
    #metriqueValeur {{ font-size:{pt(13)}; font-weight:bold; }}
    QRadioButton::indicator, QCheckBox::indicator, QListWidget::indicator {{ width:{px(13)}px; height:{px(13)}px; background:{carte};
        border:1px solid {fort}; }}
    QRadioButton::indicator {{ border-radius:{px(7)}px; }}
    QRadioButton::indicator:checked, QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background:{accent}; }}
    QLineEdit, QPlainTextEdit, QComboBox, QListWidget, QTableWidget {{
        background:{carte}; border:1px solid {fort}; border-radius:{px(3)}px; padding:{px(2)}px; }}
    QTableWidget {{ gridline-color:{bord}; }}
    QLineEdit:disabled, QComboBox:disabled {{ color:{discret}; }}
    QHeaderView::section {{ background:{bandeau}; color:#FFFFFF; padding:{px(3)}px; border:none; }}
    #bouton {{ background:{carte}; border:1px solid {fort}; border-radius:{px(4)}px; padding:{px(5)}px {px(10)}px; }}
    #bouton:hover, #petit:hover {{ border-color:{encre}; }}
    #petit {{ background:{carte}; border:1px solid {fort}; border-radius:{px(4)}px; padding:{px(2)}px {px(10)}px; font-size:{pt(9)}; }}
    #bouton:disabled, #primaire:disabled {{ color:{discret}; }}
    #primaire {{ background:{accent}; color:#FFFFFF; border:none; border-radius:{px(4)}px; padding:{px(7)}px {px(12)}px;
                 font-weight:bold; }}
    #lien {{ background:transparent; border:none; color:{lien}; text-decoration:underline; text-align:left;
             padding:{px(2)}px; }}
    #cadre #primaire {{ background:{accent}; }}
    #cadre #bouton {{ background:{carte}; }}
    #repli {{ background:{carte}; border:1px solid {bord}; border-radius:{px(4)}px; padding:{px(4)}px; font-weight:bold; }}
    #menu {{ background:{menu}; color:{texteMenu}; border:none; font-size:{pt(10)}; }}
    #menu::item {{ padding:{px(6)}px {px(8)}px; }}
    #menu::item:selected {{ background:{accent}; color:#FFFFFF; }}
    QMenuBar::item {{ padding:{px(4)}px {px(10)}px; }}
    QMenu {{ border:1px solid {fort}; }}
    QMenu::item {{ padding:{px(5)}px {px(24)}px; }}
    QMenuBar::item:selected, QMenu::item:selected {{ background:{accent}; color:#FFFFFF; }}
    QMenu::item:disabled {{ color:{discret}; }}
    QTabWidget::pane {{ border:1px solid {fort}; }}
    QTabBar::tab {{ background:{carte}; border:1px solid {fort}; padding:{px(5)}px {px(9)}px; }}
    QTabBar::tab:selected {{ background:{accent}; color:#FFFFFF; }}
    #bandeau {{ background:{fond}; }}
    #marque {{ font-size:{pt(16)}; font-weight:bold; }}
    #confiance {{ font-size:{pt(9)}; color:{discret}; }}
    #barreMenu {{ background:{fond}; border-bottom:2px solid {fort}; }}
    #famille, #sousmenu {{ background:transparent; color:{encre}; border:1px solid transparent; border-radius:{px(6)}px;
                           padding:{px(6)}px {px(14)}px; }}
    #famille {{ font-weight:bold; font-size:{pt(11)}; }}
    #sousmenu {{ font-size:{pt(10)}; padding:{px(4)}px {px(14)}px; }}
    #famille:hover, #sousmenu:hover {{ border-color:{fort}; }}
    #famille:checked, #sousmenu:checked {{ background:{accent}; color:#FFFFFF; }}
    #bouton[retour="ok"], #primaire[retour="ok"], #petit[retour="ok"] {{ background:{ok[0]}; color:{ok[1]}; border:1px solid {ok[1]}; }}
    #bouton[retour="ko"], #primaire[retour="ko"], #petit[retour="ko"] {{ background:{ko[0]}; color:{ko[1]}; border:1px solid {ko[1]}; }}
    #messageFlottant {{ border-radius:{px(8)}px; padding:{px(9)}px {px(18)}px; font-weight:bold; border:1px solid {fort}; }}
    #messageFlottant[niveau="succes"] {{ background:{ok[0]}; color:{ok[1]}; border-color:{ok[1]}; }}
    #messageFlottant[niveau="erreur"] {{ background:{ko[0]}; color:{ko[1]}; border-color:{ko[1]}; }}
    #attente {{ color:{discret}; border:2px dashed {bord}; border-radius:{px(8)}px; padding:{px(28)}px {px(20)}px;
                margin-top:{px(8)}px; }}
    QSplitter[large="true"]::handle:horizontal {{ background:{bord}; border-radius:{px(3)}px; }}
    QSplitter[large="true"]::handle:horizontal:hover, QSplitter[large="true"]::handle:horizontal:pressed {{
        background:{accent}; }}
    """)
