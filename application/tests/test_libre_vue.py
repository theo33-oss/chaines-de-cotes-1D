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
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QGraphicsLineItem, QLabel, QPushButton  # noqa: E402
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


# ---------- phase 4 : dessin à la souris ----------

from unittest import mock  # noqa: E402

from chainecotes.bureau import vueplan  # noqa: E402

G = Qt.MouseButton.LeftButton


def _vierge(qtbot, echelle=None, **plan):
    p = copy.deepcopy(BASE)
    p["maillons"] = []
    if echelle:
        p["plan"] = {"axe": "h", "echelle": echelle, "points": [], "fleches": [], **plan}
    vue = VuePlan(ModeleLibre(p))
    qtbot.addWidget(vue)
    vue.resize(900, 650)
    vue.show()
    qtbot.waitExposed(vue)
    vue.ajuster()
    return vue


def _pos(vue, x, y):
    return vue.mapFromScene(QPointF(x, y))


def _bouger(vue, x, y):
    """Mouvement de souris envoyé à la vue : QTest.mouseMove ne le livre pas toujours hors du mode sans écran."""
    p = QPointF(_pos(vue, x, y))
    ici = QPointF(vue.viewport().mapToGlobal(p.toPoint()))
    aucun = Qt.MouseButton.NoButton
    e = QMouseEvent(QEvent.Type.MouseMove, p, ici, aucun, aucun, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(vue.viewport(), e)


def _clic(vue, x, y, mods=Qt.KeyboardModifier.NoModifier, bouton=G):
    QTest.mouseClick(vue.viewport(), bouton, mods, _pos(vue, x, y))


def _dclic(vue, x, y):
    """Double-clic réel : appui, relâchement, puis l'évènement de double-clic (QTest.mouseDClick seul n'envoie que ce dernier)."""
    _clic(vue, x, y)
    QTest.mouseDClick(vue.viewport(), G, Qt.KeyboardModifier.NoModifier, _pos(vue, x, y))


def _glisser(vue, a, b):
    vp = vue.viewport()
    QTest.mousePress(vp, G, Qt.KeyboardModifier.NoModifier, _pos(vue, *a))
    for t in (0.3, 0.6, 1.0):
        QTest.mouseMove(vp, _pos(vue, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    QTest.mouseRelease(vp, G, Qt.KeyboardModifier.NoModifier, _pos(vue, *b))


def _relu(vue):
    vue.modele.controler()  # le fichier relit le plan sans erreur


def test_clic_clic_cree_un_maillon_et_chaine(qtbot):
    vue = _vierge(qtbot)
    vue.setOutil("maillon")
    _clic(vue, 100, 300)
    assert vue.chaine and len(vue.modele.points) == 1 and not vue.modele.fleches
    _clic(vue, 400, 300)
    m = vue.modele
    assert len(m.points) == 2 and len(m.fleches) == 1 and len(m.maillons) == 1
    assert m.fleches[0]["lien"] == 0 and vue.chaine == m.points[1]["id"]  # l'arrivée devient le départ
    assert vue.proposeEtalon  # plan non étalonné : bannière
    _clic(vue, 700, 300)
    assert len(m.points) == 3 and len(m.fleches) == 2 and len(m.maillons) == 2
    _relu(vue)


def test_echap_clic_droit_et_double_clic_terminent_sans_doublon(qtbot):
    vue = _vierge(qtbot)
    _clic(vue, 100, 300)
    _clic(vue, 400, 300)
    QTest.keyClick(vue, Qt.Key.Key_Escape)
    assert vue.chaine is None and len(vue.modele.fleches) == 1
    _clic(vue, 400, 300)  # reprise sur le point existant
    assert vue.chaine
    _clic(vue, 0, 0, bouton=Qt.MouseButton.RightButton)
    assert vue.chaine is None
    _clic(vue, 400, 300)
    _dclic(vue, 700, 300)
    m = vue.modele
    assert vue.chaine is None and len(m.fleches) == 2 and len(m.points) == 3 and len(m.maillons) == 2  # un seul maillon pour le double-clic
    _dclic(vue, 700, 300)  # sur un point existant : aucune flèche nulle
    assert len(m.fleches) == 2
    _relu(vue)


def test_maj_contraint_a_l_axe(qtbot):
    vue = _vierge(qtbot)
    _clic(vue, 100, 300)
    _clic(vue, 400, 340, Qt.KeyboardModifier.ShiftModifier)
    p0, p1 = vue.modele.points
    assert p1["y"] == p0["y"] and p1["x"] > p0["x"]
    _relu(vue)


def test_glisser_point_a_point_cree_le_maillon(qtbot):
    vue = _vierge(qtbot)
    _clic(vue, 100, 300)
    QTest.keyClick(vue, Qt.Key.Key_Escape)
    _clic(vue, 500, 300)
    QTest.keyClick(vue, Qt.Key.Key_Escape)
    a, b = vue.modele.points
    _glisser(vue, (a["x"], a["y"]), (b["x"], b["y"]))
    assert len(vue.modele.fleches) == 1 and vue.modele.fleches[0]["de"] == a["id"] and vue.modele.fleches[0]["vers"] == b["id"]
    assert vue.outil == "etalonner"  # plan non étalonné : on propose l'étalonnage tout de suite
    _relu(vue)


def test_raccourcis_des_outils(qtbot):
    vue = _vierge(qtbot)
    for touche, nom in ((Qt.Key.Key_J, "jeu"), (Qt.Key.Key_E, "etalonner"), (Qt.Key.Key_V, "selection"), (Qt.Key.Key_D, "maillon")):
        QTest.keyClick(vue, touche)
        assert vue.outil == nom


def test_jeu_en_clic_clic(qtbot):
    vue = _vierge(qtbot)
    vue.setOutil("jeu")
    _clic(vue, 100, 500)
    _clic(vue, 300, 500)
    assert vue.modele.jeu and vue.chaine is None and not vue.modele.fleches
    vue.modele.maillons.append({"sens": "+", "cote": 1.0})  # une étude a au moins un maillon
    _relu(vue)


def test_deplacer_puis_supprimer(qtbot):
    vue = _vierge(qtbot, echelle=0.25)
    _clic(vue, 100, 300)
    _clic(vue, 400, 300)
    QTest.keyClick(vue, Qt.Key.Key_Escape)
    m = vue.modele
    assert m.maillons[0]["cote"] == pytest.approx(75.0)
    vue.setOutil("selection")
    b = m.points[1]
    _glisser(vue, (b["x"], b["y"]), (600, 300))
    assert m.points[1]["x"] == pytest.approx(600, abs=1) and m.maillons[0]["cote"] == pytest.approx(125.0, abs=0.5)
    _relu(vue)
    _clic(vue, 350, 300)  # clic sur la flèche : sélectionnée
    assert vue.selection and vue.selection[0] == "fleche"
    QTest.keyClick(vue, Qt.Key.Key_Delete)
    assert not m.fleches and len(m.points) == 2
    assert len(m.maillons) == 1 and not any(f.get("lien") is not None for f in m.fleches)  # le dernier maillon reste, sans flèche
    _clic(vue, 100, 300)
    assert vue.selection == ("point", m.points[0]["id"])
    QTest.keyClick(vue, Qt.Key.Key_Delete)
    assert len(m.points) == 1
    _relu(vue)


def test_etalonnage_a_deux_clics(qtbot):
    vue = _vierge(qtbot)
    vue.setOutil("etalonner")
    with mock.patch.object(vueplan.QInputDialog, "getText", return_value=("50", True)) as demande:
        _clic(vue, 100, 100)
        assert demande.call_count == 0
        _clic(vue, 300, 100)
        assert demande.call_count == 1
    assert vue.modele.echelle == pytest.approx(0.25, rel=1e-2)  # les clics tombent sur des pixels entiers de l'écran
    assert vue.modele.plan["etalon"][4] == 50.0 and vue.modele.plan["etalon"][0] == pytest.approx(100, abs=2)
    assert not vue.proposeEtalon and vue.outil == "maillon"
    vue.modele.maillons.append({"sens": "+", "cote": 1.0})
    _relu(vue)


def test_etalonnage_annule(qtbot):
    vue = _vierge(qtbot)
    vue.setOutil("etalonner")
    with mock.patch.object(vueplan.QInputDialog, "getText", return_value=("", False)):
        _clic(vue, 100, 100)
        _clic(vue, 300, 100)
    assert not vue.modele.echelle


def test_etalonnage_deux_points_trop_proches(qtbot):
    vue = _vierge(qtbot)
    vue.setOutil("etalonner")
    with mock.patch.object(vueplan.QInputDialog, "getText", return_value=("50", True)):
        _clic(vue, 100, 100)
        _clic(vue, 102, 100)
    assert not vue.modele.echelle


# ---------- phase 5 : cotes et angles pilotants ----------

def _plan_etalonne(qtbot, parallele=True):
    vue = _vierge(qtbot, echelle=0.25)
    _clic(vue, 100, 300)
    _clic(vue, 400, 300 if parallele else 360)
    QTest.keyClick(vue, Qt.Key.Key_Escape)
    if not parallele:
        vue.modele.definirParallele(False)
        vue.recharger()
    vue.setOutil("selection")
    return vue


def _zone(vue, genre):
    return next(i for i, g, f in vue._zones if g == genre)


def _taper(vue, texte):
    """Saisie sur place : le champ ouvert reçoit le texte puis Entrée."""
    vue.champCote.setText(texte)
    QTest.keyClick(vue.champCote, Qt.Key.Key_Return)


def test_double_clic_sur_la_cote_la_pilote(qtbot):
    vue = _plan_etalonne(qtbot)
    m = vue.modele
    item = _zone(vue, "cote")
    _dclic(vue, item.pos().x(), item.pos().y())
    _taper(vue, "30")
    assert m.maillons[0]["cote"] == 30.0
    assert m.pointPar(m.fleches[0]["vers"])["x"] == pytest.approx(220.0, abs=1)  # 30 mm / 0,25 = 120 px
    _relu(vue)
    # Entrée sur la flèche choisie : même chose
    vue.selection = ("fleche", m.fleches[0])
    QTest.keyClick(vue, Qt.Key.Key_Return)
    _taper(vue, "40")
    assert m.maillons[0]["cote"] == 40.0 and m.pointPar(m.fleches[0]["vers"])["x"] == pytest.approx(260.0, abs=1)
    _relu(vue)


def test_cote_retapee_dans_le_tableau_n_est_plus_ecrasee(qtbot):
    vue = _plan_etalonne(qtbot)
    m = vue.modele
    m.maillons[0]["cote"] = 33.0  # saisie à la main dans le tableau
    m.recalculerTout()
    f = m.fleches[0]
    assert m.maillons[0]["cote"] == 33.0 and f["coteEcrite"] is None
    _glisser_point = m.points[0]
    m.deplacerPoint(_glisser_point["id"], 120, 300)  # le dessin bouge : la cote retapée reste
    assert m.maillons[0]["cote"] == 33.0
    _relu(vue)


def test_double_clic_sur_l_angle(qtbot):
    vue = _plan_etalonne(qtbot, parallele=False)
    m = vue.modele
    item = _zone(vue, "angle")
    _dclic(vue, item.pos().x(), item.pos().y())
    _taper(vue, "95")  # refusé : le champ reste ouvert
    assert vue.champCote is not None
    QTest.keyClick(vue.champCote, Qt.Key.Key_Escape)
    assert m.pointPar(m.fleches[0]["vers"])["y"] == pytest.approx(360, abs=1)
    item = _zone(vue, "angle")
    _dclic(vue, item.pos().x(), item.pos().y())
    _taper(vue, "20")
    assert m.maillons[0].get("angle") == pytest.approx(20.0, abs=0.2)
    _relu(vue)


def test_page_tableau_mis_a_jour_et_annulation(fenetre):
    state.definirProbleme(_probleme(PLAN))
    fenetre.aller("libre")
    page = fenetre.pages["libre"][1]
    page.vue.resize(900, 650)
    n = len(state.probleme()["maillons"])
    page.vue.setOutil("maillon")
    page.vue.ajuster()
    _clic(page.vue, 100, 300)
    _clic(page.vue, 300, 400)
    assert len(state.probleme()["maillons"]) == n + 1
    assert page.vue.modele.probleme is state.probleme()
    assert page.boutons["maillon"].isChecked()
    fenetre._surveiller()
    assert fenetre.actionAnnuler.isEnabled()
    fenetre.annuler()
    assert len(state.probleme()["maillons"]) == n
    assert page.vue.modele.probleme is state.probleme()


def _trois_points(qtbot):
    vue = _vierge(qtbot, echelle=0.25)
    _clic(vue, 100, 300)
    _clic(vue, 400, 300)
    _clic(vue, 700, 300)
    QTest.keyClick(vue, Qt.Key.Key_Escape)
    vue.setOutil("selection")
    return vue


def test_ctrl_clic_selection_multiple_et_suppression_en_un_geste(qtbot):
    vue = _trois_points(qtbot)
    m = vue.modele
    ctrl = Qt.KeyboardModifier.ControlModifier
    _clic(vue, 100, 300)
    _clic(vue, 700, 300, ctrl)
    ids = [p["id"] for p in m.points]
    assert vue.elements == [("point", ids[0]), ("point", ids[2])] and vue.selection is None
    _clic(vue, 250, 300, ctrl)  # une flèche s'ajoute
    assert len(vue.elements) == 3
    _clic(vue, 700, 300, ctrl)  # retire le point
    assert vue.elements == [("point", ids[0]), ("fleche", m.fleches[0])]
    with mock.patch.object(m, "recalculerTout", wraps=m.recalculerTout) as calc:
        QTest.keyClick(vue, Qt.Key.Key_Delete)
    assert calc.call_count == 1
    assert [p["id"] for p in m.points] == [ids[1], ids[2]] and not any(f["de"] == ids[0] for f in m.fleches)
    assert not vue.elements
    _relu(vue)


def test_clic_fleche_selectionne_sa_ligne_mais_pas_en_multiple(qtbot):
    vue = _trois_points(qtbot)
    vus = []
    vue.flecheChoisie.connect(vus.append)
    ctrl = Qt.KeyboardModifier.ControlModifier
    _clic(vue, 250, 300)
    assert vus == [0]
    _clic(vue, 550, 300, ctrl)
    assert len(vue.elements) == 2 and vus == [0]  # plusieurs flèches : aucune ligne choisie
    _clic(vue, 250, 300, ctrl)
    assert len(vue.elements) == 1 and vus == [0, 1]


def test_bouton_supprimer_de_la_page_libre(fenetre):
    page = _page_libre(fenetre)
    b = page.boutonSupprimer
    assert b.toolTip() == "Supprimer la sélection (Suppr)" and not b.isEnabled()
    page.modele.creerPoint(100, 100)
    page.modele.creerPoint(300, 100)
    page.vue.recharger()
    page.vue.elements = [("point", "P1"), ("point", "P2")]
    page.vue.recharger()
    assert b.isEnabled()
    b.click()
    assert not page.modele.points and not b.isEnabled()
    page.modele.controler()


def _page_libre(fenetre):
    p = copy.deepcopy(BASE)
    p["plan"] = {"axe": "h", "points": [], "fleches": []}
    state.definirProbleme(p)
    fenetre.aller("libre")
    return fenetre.pages["libre"][1]


# ---------- lot 8 : accroches et avertissements ----------

def test_glisser_avec_maj_accroche_le_point_hors_axe(qtbot):
    vue = _vierge(qtbot, echelle=0.25)
    m = vue.modele
    a, b = m.creerPoint(100, 300), m.creerPoint(500, 340)
    vue.recharger()
    vp, maj = vue.viewport(), Qt.KeyboardModifier.ShiftModifier
    QTest.mousePress(vp, G, maj, _pos(vue, a["x"], a["y"]))
    g = vue._geste
    assert g is not None
    with mock.patch.object(vue, "_options", lambda mods, avecAxe=True: {"zoom": vue.zoom(), "desactive": True, "axe": [1, 0]}):
        for t in (0.5, 1.0):
            QTest.mouseMove(vp, _pos(vue, 100 + 400 * t, 300 + 40 * t))
    QTest.mouseRelease(vp, G, maj, _pos(vue, b["x"], b["y"]))
    assert len(m.points) == 2 and m.fleches[0]["vers"] == b["id"]
    _relu(vue)


def test_page_avertit_jeu_vertical_et_etalonnage_court(fenetre):
    page = _page_libre(fenetre)
    assert page.avertPlan.isHidden()
    m = page.modele
    a, b = m.creerPoint(100, 300), m.creerPoint(100, 100)
    m.poserJeu(a["id"], b["id"])
    m.etalonner([0, 0], [11, 0], 5.0)
    page._majOutils()
    assert not page.avertPlan.isHidden()
    assert "chaîne verticale ?" in page.avertPlan.text() and "9,1 %" in page.avertPlan.text()


# ---------- lot 9 ----------

def test_cote_mesuree_marquee_et_cote_oblique_le_long_de_l_axe(qtbot):
    vue = _vierge(qtbot, echelle=0.25)
    _clic(vue, 100, 300)
    _clic(vue, 400, 220)  # flèche oblique, cotes parallèles : la valeur est la projection (75 mm)
    QTest.keyClick(vue, Qt.Key.Key_Escape)
    m = vue.modele
    assert m.maillons[0]["cote"] == 75.0 and m.estMesuree(m.fleches[0])
    item = _zone(vue, "cote")
    assert item.texte == "≈ 75"
    assert item.pos().y() < 220  # ligne de cote horizontale, posée au-dessus du point le plus haut
    vue.setOutil("selection")
    item = _zone(vue, "cote")
    _dclic(vue, item.pos().x(), item.pos().y())
    _taper(vue, "80")
    assert m.maillons[0]["cote"] == 80.0 and _zone(vue, "cote").texte == "80"  # saisie : plus de « ≈ »
    _relu(vue)


def test_page_avertit_tableau_et_dessin_en_desaccord(fenetre):
    page = _page_libre(fenetre)
    m = page.modele
    a, b, c, d = m.creerPoint(100, 300), m.creerPoint(500, 300), m.creerPoint(504, 300), m.creerPoint(100, 100)
    m.etalonner([100, 600], [500, 600], 40.0)
    m.poserJeu(b["id"], c["id"])
    m.finirMaillon(a["id"], b["id"])
    m.finirMaillon(a["id"], c["id"])
    page._majOutils()  # le tableau de la page a déjà une ligne sans flèche : elle compte, le dessin non
    assert "le dessin 0,4 mm" in page.avertPlan.text() and "maillon sans flèche" in page.avertPlan.text()
    m.finirMaillon(a["id"], d["id"])  # A -> D, hors boucle mais au tableau
    m.deplacerPoint(d["id"], 250, 300)
    page._majOutils()
    assert "le dessin 0,4 mm" in page.avertPlan.text() and "1 flèche(s) hors boucle" in page.avertPlan.text()


# ---------- lot 10 : mode Libre fiable ----------

def _traits(vue, couleur):
    """Traits du plan de la couleur donnée."""
    return [i for i in vue.scene().items() if isinstance(i, QGraphicsLineItem) and i.pen().color() == QColor(couleur)]


def _textes(vue):
    return [i.texte for i in vue.scene().items() if hasattr(i, "texte")]


def _boucle_avec_hors(vue):
    m = vue.modele
    a, b, c = m.creerPoint(100, 300), m.creerPoint(400, 300), m.creerPoint(400, 100)
    d = m.creerPoint(100, 100)
    m.poserJeu(a["id"], b["id"])
    f = m.finirMaillon(b["id"], a["id"])  # parcourue à l'envers par la boucle : entre avec le signe inverse
    hors = m.finirMaillon(c["id"], d["id"])
    vue.recharger()
    return f, hors


def test_fleche_hors_boucle_orange_et_couleur_du_sens_du_tableau(qtbot):
    vue = _vierge(qtbot, echelle=0.25)
    f, _ = _boucle_avec_hors(vue)
    c = vueplan.couleurs()
    assert vue.modele.ligneDe(f)["sens"] == "+"  # projection négative, mais boucle à l'envers
    assert any(t.line().y1() == 300 for t in _traits(vue, c["plus"]))  # couleur du tableau, pas celle de la projection
    assert not _traits(vue, c["moins"])
    orange = _traits(vue, c["hors"])
    assert any(t.line().y1() == 100 == t.line().y2() for t in orange)  # la flèche C -> D et sa cote
    assert len(orange) >= 2


def test_cote_inconnue_marquee_d_un_point_d_interrogation(qtbot):
    vue = _vierge(qtbot)
    _clic(vue, 100, 300)
    _clic(vue, 400, 300)
    assert _zone(vue, "cote").texte == "?"


def test_apercu_donne_la_future_cote(qtbot):
    vue = _vierge(qtbot, echelle=0.25)
    vue.setOutil("maillon")
    _clic(vue, 100, 300)
    dep = vue.modele.points[0]
    vue._tracerApercu(dep, {"x": dep["x"] + 300, "y": dep["y"] - 400})  # oblique : 125 mm, projetée 75 mm
    assert "75 mm" in _textes(vue) and "125 mm" not in _textes(vue)
    vue._tracerApercu(dep, {"x": dep["x"], "y": dep["y"] - 100})
    assert "liaison" in _textes(vue)


def test_etalonnage_champ_vide_et_segment_dessine(qtbot):
    vue = _vierge(qtbot)
    vue.setOutil("etalonner")
    with mock.patch.object(vueplan.QInputDialog, "getText", return_value=("40,5", True)) as demande:
        _clic(vue, 100, 100)
        _clic(vue, 300, 100)
    assert demande.call_args.kwargs.get("text", "") == ""
    assert vue.modele.plan["etalon"][4] == 40.5
    assert "étalon : 40,5 mm" in _textes(vue)
    q = vue.modele.plan["etalon"]
    assert any(t.line().x1() == q[0] and t.line().x2() == q[2] for t in _traits(vue, vueplan.couleurs()["liaison"]))


def test_page_montre_boucle_et_cotes_a_saisir(fenetre):
    page = _page_libre(fenetre)
    m = page.modele
    a, b = m.creerPoint(100, 300), m.creerPoint(500, 300)
    m.poserJeu(a["id"], b["id"])
    m.finirMaillon(a["id"], b["id"])
    page._majOutils()
    assert not page.etatBoucle.isHidden() and "Boucle fermée" in page.etatBoucle.text()
    assert "à saisir" in page.avertPlan.text()


def _etude_en_attente():
    """Étude dont un maillon est dessiné sans étalonnage (cote en attente), les autres saisis."""
    p = copy.deepcopy(BASE)
    for x in p["maillons"]:
        x.update(es=0.1, ei=-0.1)
    m = ModeleLibre(p)
    a, b = m.creerPoint(100, 300), m.creerPoint(400, 300)
    m.finirMaillon(a["id"], b["id"])
    return p, p["maillons"][-1]


@pytest.mark.parametrize("nom", ["calcul", "parcours"])
def test_calcul_refuse_sans_cote_saisie(fenetre, nom):
    p, ligne = _etude_en_attente()
    state.definirProbleme(p)
    fenetre.aller(nom)
    page = fenetre.pages[nom][1]
    with mock.patch("chainecotes.bureau.tache.lancer") as lancer:
        page._calculer()
        assert not lancer.called
        textes = [w.text() for w in page.findChildren(QLabel)]
        assert any("Calcul impossible" in t and ligne["nom"] in t for t in textes)
        ligne.update(es=0.05, ei=-0.05)  # cote 0 ± t/2 voulue (défaut géométrique) : permise
        page._calculer()
        assert lancer.called


def test_longueur_au_clavier_pendant_le_trace(qtbot):
    vue = _vierge(qtbot, echelle=0.25)
    m = vue.modele
    vue.setOutil("maillon")
    _clic(vue, 100, 300)
    _bouger(vue, 400, 300)
    z = vue.zoom()
    vue.zoomer(1.5)
    QTest.keyClick(vue, Qt.Key.Key_4)
    champ = vue.champLongueur
    assert champ is not None and champ.text() == "4"
    QTest.keyClick(champ, Qt.Key.Key_0)  # « 0 » ne recadre pas la vue
    assert vue.zoom() == pytest.approx(1.5 * z)
    QTest.keyClicks(champ, ",5")
    _bouger(vue, 400, 300)
    QTest.keyClick(champ, Qt.Key.Key_Return)
    assert vue.champLongueur is None
    assert m.maillons[0]["cote"] == 40.5 and m.points[-1]["x"] == pytest.approx(262, abs=1)
    assert vue.chaine == m.points[-1]["id"]  # la chaîne continue
    QTest.keyClick(vue, Qt.Key.Key_7)
    QTest.keyClick(vue.champLongueur, Qt.Key.Key_Escape)
    assert vue.champLongueur is None and vue.chaine is not None and len(m.maillons) == 1


def test_longueur_refusee_sans_etalonnage(qtbot):
    vue = _vierge(qtbot)
    messages = []
    vue.statut.connect(messages.append)
    _clic(vue, 100, 300)
    QTest.keyClick(vue, Qt.Key.Key_5)
    assert vue.champLongueur is None and "étalonn" in messages[-1]


def test_selection_au_rectangle(qtbot):
    vue = _vierge(qtbot, echelle=0.25)
    m = vue.modele
    a, b, c = m.creerPoint(200, 300), m.creerPoint(400, 300), m.creerPoint(700, 300)
    f = m.finirMaillon(a["id"], b["id"])
    m.finirMaillon(b["id"], c["id"])
    vue.recharger()
    vue.setOutil("selection")
    vp, maj = vue.viewport(), Qt.KeyboardModifier.ShiftModifier
    QTest.mousePress(vp, G, maj, _pos(vue, 100, 200))
    QTest.mouseMove(vp, _pos(vue, 300, 300))
    QTest.mouseMove(vp, _pos(vue, 500, 400))
    QTest.mouseRelease(vp, G, maj, _pos(vue, 500, 400))
    assert vue.elements == [("point", a["id"]), ("point", b["id"]), ("fleche", f)]
    vue.supprimerSelection()
    assert len(m.points) == 1 and not m.fleches


def test_barre_axe_angle_arrondi_retirer_retourner(fenetre):
    from test_projet_plan import BASE, PLAN

    state.definirProbleme({**copy.deepcopy(BASE), "plan": copy.deepcopy(PLAN)})
    fenetre.aller("libre")
    page = fenetre.pages["libre"][1]
    assert not page.boutonTableau.isEnabled() and not page.boutonRetourner.isEnabled()
    page.choixAxe.setCurrentIndex(1)
    page.choixAxe.activated.emit(1)
    page.boutonAngle.click()
    page.choixArrondi.setCurrentIndex(2)
    page.choixArrondi.activated.emit(2)
    plan = state.probleme()["plan"]
    assert plan["axe"] == "v" and plan["parallele"] is False and plan["arrondi"] == 1.0 and page.boutonAngle.isChecked()
    page.choixAxe.setCurrentIndex(0)
    page.choixAxe.activated.emit(0)
    f = next(f for f in page.modele.fleches if page.modele.aLigne(f))
    page.vue._choisir(("fleche", f))
    bouts = (f["de"], f["vers"])
    page.boutonRetourner.click()
    assert (f["de"], f["vers"]) == bouts[::-1]
    n = len(state.probleme()["maillons"])
    page.boutonTableau.click()
    assert f.get("liaison") and len(state.probleme()["maillons"]) == n - 1 and page.boutonTableau.text() == "Rendre au tableau"
    page.boutonTableau.click()
    assert not f.get("liaison") and len(state.probleme()["maillons"]) == n
    page.modele.controler()


def test_editeur_sur_place_tab_et_echap(qtbot):
    vue = _plan_etalonne(qtbot)
    m = vue.modele
    f = m.fleches[0]
    cote = m.maillons[0]["cote"]
    assert vue.editer(f)
    vue.champCote.setText("12")
    QTest.keyClick(vue.champCote, Qt.Key.Key_Escape)
    assert vue.champCote is None and m.maillons[0]["cote"] == cote
    vue.editer(f)
    vue.champCote.setText("12,5")
    QTest.keyClick(vue.champCote, Qt.Key.Key_Tab)
    assert m.maillons[0]["cote"] == 12.5
    _relu(vue)


def test_raccourcis_p_f_fleches_et_cotation(qtbot):
    vue = _vierge(qtbot)
    m = vue.modele
    vue._curseur = QPointF(vue.mapFromScene(QPointF(200, 200)))
    QTest.keyClick(vue, Qt.Key.Key_P)
    vue._curseur = QPointF(vue.mapFromScene(QPointF(400, 200)))
    QTest.keyClick(vue, Qt.Key.Key_P)
    assert len(m.points) == 2
    a, b = (p["id"] for p in m.points)
    x = m.pointPar(b)["x"]
    QTest.keyClick(vue, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    assert m.pointPar(b)["x"] == pytest.approx(x + 10)
    m.etalonner([0, 0], [400, 0], 100)
    vue.elements = [("point", a), ("point", b)]
    QTest.keyClick(vue, Qt.Key.Key_F)
    assert len(m.fleches) == 1 and (m.fleches[0]["de"], m.fleches[0]["vers"]) == (a, b)
    QTest.keyClick(vue, Qt.Key.Key_C)
    assert vue.outil == "cotation"
    vue._coter(b, a)  # flèche déjà là : sa cote s'ouvre, rien n'est créé
    assert vue.champCote is not None and len(m.fleches) == 1
    _relu(vue)
