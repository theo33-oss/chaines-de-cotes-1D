"""Page « Libre » du bureau : vue du plan en lecture (VuePlan), zoom, mode désactivé avec deux cotes condition."""

import copy
import os
import sys
from pathlib import Path

import pytest
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: F401 : à importer avant QApplication

os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import main as application  # noqa: E402
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QPushButton  # noqa: E402
from chainecotes.bureau import state, widgets  # noqa: E402
from chainecotes.bureau.libre_modele import ModeleLibre, libreDispo  # noqa: E402
from chainecotes.bureau.vueplan import VuePlan  # noqa: E402
from test_projet_plan import BASE, PLAN  # noqa: E402


@pytest.fixture
def fenetre(qtbot):
    state.v.clear()
    state.init()
    f = application.Fenetre()
    qtbot.addWidget(f)
    f.resize(1400, 850)
    f.show()
    return f


def _probleme(plan=PLAN):
    p = copy.deepcopy(BASE)
    p["plan"] = copy.deepcopy(plan)
    return p


def _rendu(vue: VuePlan) -> QImage:
    image = QImage(640, 480, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    peintre = QPainter(image)
    vue.scene().render(peintre)
    peintre.end()
    return image


def _non_vide(image: QImage) -> bool:
    blanc = QColor("white").rgb()
    return any(image.pixel(x, y) != blanc for x in range(0, image.width(), 3) for y in range(0, image.height(), 3))


def test_scene_du_plan_de_test(qtbot):
    vue = VuePlan(ModeleLibre(_probleme()))
    qtbot.addWidget(vue)
    n = len(vue.scene().items())
    # 2 points (pastille + nom), 1 flèche de maillon (ligne, pointe, nom), 1 flèche sans maillon (ligne, pointe), le jeu, les cotes
    assert n >= 2 * 2 + 3 + 2 + 3
    vue.modele.probleme["plan"]["points"].append({"id": "c", "nom": "C", "x": 100, "y": 100})
    vue.recharger()
    assert len(vue.scene().items()) == n + 2
    assert _non_vide(_rendu(vue))


def test_sans_plan_grille_vide(qtbot):
    vue = VuePlan(ModeleLibre(copy.deepcopy(BASE)))
    qtbot.addWidget(vue)
    assert vue.scene().items() == []
    assert vue.dimensions() == (1000, 700)


def test_zoom_molette_sous_le_pointeur_et_ajuster(qtbot):
    vue = VuePlan(ModeleLibre(_probleme()))
    qtbot.addWidget(vue)
    vue.resize(700, 500)
    vue.show()
    qtbot.waitExposed(vue)
    z0 = vue.zoom()
    centre = QPointF(vue.viewport().width() / 2, vue.viewport().height() / 2)
    avant = vue.mapToScene(centre.toPoint())
    vue.zoomer(2.0)
    assert vue.zoom() == pytest.approx(2 * z0)
    apres = vue.mapToScene(centre.toPoint())
    assert (apres - avant).manhattanLength() < 2  # le point sous le pointeur ne bouge pas
    vue.zoomer(1e9)
    assert vue.zoom() <= 60.0
    QTest.keyClick(vue, Qt.Key.Key_0)
    assert vue.zoom() == pytest.approx(z0, rel=1e-3)


def test_les_pastilles_gardent_leur_taille_au_zoom(qtbot):
    vue = VuePlan(ModeleLibre(_probleme()))
    qtbot.addWidget(vue)
    vue.show()
    qtbot.waitExposed(vue)
    pastille = next(i for i in vue.scene().items() if i.flags() & i.GraphicsItemFlag.ItemIgnoresTransformations)
    avant = pastille.deviceTransform(vue.viewportTransform()).mapRect(pastille.boundingRect()).width()
    vue.zoomer(3.0)
    apres = pastille.deviceTransform(vue.viewportTransform()).mapRect(pastille.boundingRect()).width()
    assert abs(avant - apres) <= 1


def test_page_libre_zoom_conserve_apres_maj(fenetre):
    state.definirProbleme(_probleme())
    fenetre.aller("libre")
    page = fenetre.pages["libre"][1]
    assert page.vue.modele.probleme is state.probleme()
    page.vue.zoomer(2.5)
    z = page.vue.zoom()
    page.maj()
    page.afficher()
    assert page.vue.zoom() == pytest.approx(z)
    assert page.vue.modele.probleme is state.probleme()
    assert _non_vide(_rendu(page.vue))
    # la vue est le même objet : ni détruite ni recréée par le rafraîchissement des sections
    vue = page.vue
    page.droite.rafraichir()
    assert page.vue is vue and vue.parent() is not None


def test_nouvelle_etude_nouveau_modele(fenetre):
    state.definirProbleme(_probleme())
    fenetre.aller("libre")
    page = fenetre.pages["libre"][1]
    ancien = page.modele
    page.vue.zoomer(4.0)
    state.definirProbleme(_probleme())
    page.afficher()
    assert page.modele is not ancien and page.vue.modele is page.modele


def _bouton_mode(page, libelle):
    return next(b for b in page.sections[0].findChildren(QPushButton) if b.text() == libelle)


def test_mode_libre_dans_la_barre_des_modes(fenetre):
    assert ("libre", "Libre") in widgets.MODES_ETUDE
    fenetre.aller("calcul")
    page = fenetre.pages["calcul"][1]
    b = _bouton_mode(page, "Libre")
    assert b.isEnabled()
    b.click()
    QTest.qWait(50)
    assert fenetre.pile.currentWidget() is fenetre.pages["libre"][1]


def test_mode_libre_desactive_avec_deux_cotes_condition(fenetre):
    p = _probleme()
    p["condition2"] = {"nom": "Jeu 2", "jmin": 0.0, "jmax": 1.0}
    state.definirProbleme(p)
    assert not libreDispo()
    fenetre.aller("calcul")
    b = _bouton_mode(fenetre.pages["calcul"][1], "Libre")
    assert not b.isEnabled()
    assert "une cote condition" in b.toolTip()
    state.definirProbleme(_probleme())
    assert libreDispo()
