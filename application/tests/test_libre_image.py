"""Mode Libre : import de l'image du plan, empreinte, cache, purge, remplacement, retrouver, aller-retour du fichier d'étude."""

import copy
import hashlib
import json
import os
import sys
from pathlib import Path
from unittest import mock

import pytest
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: F401 : à importer avant QApplication

os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import main as application  # noqa: E402
from PySide6.QtCore import QStandardPaths  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from chainecotes.bureau import planimage, state  # noqa: E402
from chainecotes.services import projet_io  # noqa: E402
from test_projet_plan import BASE, PLAN  # noqa: E402


@pytest.fixture(autouse=True)
def cache_de_test(tmp_path, monkeypatch):
    QStandardPaths.setTestModeEnabled(True)
    monkeypatch.setattr(planimage, "dossierCache", lambda: tmp_path / "cache" / "plans")
    yield
    QStandardPaths.setTestModeEnabled(False)


@pytest.fixture
def fenetre(qtbot):
    state.v.clear()
    state.init()
    f = application.Fenetre()
    qtbot.addWidget(f)
    f.resize(1400, 850)
    f.show()
    return f


def _image(chemin: Path, l=40, h=30, couleur="red") -> Path:
    im = QImage(l, h, QImage.Format.Format_RGB32)
    im.fill(QColor(couleur))
    assert im.save(str(chemin))
    return chemin


def _page(fenetre, plan=PLAN):
    p = copy.deepcopy(BASE)
    p["plan"] = copy.deepcopy(plan)
    state.definirProbleme(p)
    fenetre.aller("libre")
    return fenetre.pages["libre"][1]


def test_import_empreinte_et_cache(fenetre, tmp_path):
    page = _page(fenetre, {**PLAN, "image": None})
    f = _image(tmp_path / "a.png")
    assert page.importerFichier(f, choix="garder")
    meta = state.probleme()["plan"]["image"]
    assert meta == {"nom": "a.png", "largeur": 40, "hauteur": 30,
                    "empreinte": hashlib.sha256(f.read_bytes()).hexdigest()}
    assert (planimage.dossierCache() / (meta["empreinte"] + ".png")).is_file()
    assert page.vue.image is not None and page.vue.dimensions() == (40, 30)
    page.modele.controler()  # le fichier relu sans erreur


def test_refus_illisible_et_trop_grand(fenetre, tmp_path):
    page = _page(fenetre, {**PLAN, "image": None})
    faux = tmp_path / "faux.png"
    faux.write_bytes(b"pas une image")
    assert not page.importerFichier(faux)
    assert "illisible" in page.messageImage.text()
    assert not page.importerFichier(tmp_path / "absent.png")
    assert state.probleme()["plan"]["image"] is None
    grand = _image(tmp_path / "grand.bmp", 20001, 2)
    with pytest.raises(planimage.ErreurPlan):
        planimage.lireImage(grand)


def test_purge_a_5_et_protege_l_etude(tmp_path):
    d = planimage.dossierCache()
    d.mkdir(parents=True)
    for i in range(8):
        f = d / f"cle{i}.png"
        f.write_bytes(b"x")
        os.utime(f, (1000 + i, 1000 + i))
    out = planimage.purger(["cle0"])
    assert sorted(out) == ["cle1", "cle2"]
    assert sorted(p.stem for p in d.iterdir()) == ["cle0", "cle3", "cle4", "cle5", "cle6", "cle7"]


def test_remplacement_par_une_autre_image_efface_l_echelle(fenetre, tmp_path):
    page = _page(fenetre, {**PLAN, "image": None})
    assert state.probleme()["plan"]["echelle"]
    page.importerFichier(_image(tmp_path / "a.png", 40, 30), choix="garder")
    assert state.probleme()["plan"]["echelle"] is None  # première image : l'échelle (de la grille) ne vaut plus
    page.modele.etalonner([0, 0], [10, 0], 5)
    page.importerFichier(_image(tmp_path / "a.png", 40, 30), choix="garder")  # même image : l'échelle reste
    assert state.probleme()["plan"]["echelle"]
    page.importerFichier(_image(tmp_path / "b.png", 40, 30, "blue"), choix="garder")
    plan = state.probleme()["plan"]
    assert plan["echelle"] is None and plan["etalon"] is None
    assert "réétalonnez" in page.messageImage.text()
    page.retirerImage()
    assert state.probleme()["plan"]["image"] is None and page.vue.image is None


def test_retrouver_a_cote_du_json_et_a_la_main(fenetre, tmp_path):
    dossier = tmp_path / "etude"
    dossier.mkdir()
    img = _image(dossier / "plan.png")
    emp = hashlib.sha256(img.read_bytes()).hexdigest()
    meta = {"nom": "plan.png", "largeur": 40, "hauteur": 30, "empreinte": emp}
    assert planimage.retrouver(meta, None) is None  # ni cache ni voisin
    assert planimage.retrouver(meta, dossier / "etude.json") is not None
    assert (planimage.dossierCache() / (emp + ".png")).is_file()  # mis en cache au passage
    # image absente : message et bouton, rien ne casse
    for f in planimage.dossierCache().iterdir():
        f.unlink()
    img.rename(tmp_path / "ailleurs.png")
    state.definirProbleme({**copy.deepcopy(BASE), "plan": {**copy.deepcopy(PLAN), "image": meta}})
    state.nouvelleEtude(str(dossier / "etude.json"))
    fenetre.aller("libre")
    page = fenetre.pages["libre"][1]
    assert page.vue.image is None and not page.boutonRetrouver.isHidden() and "absente" in page.messageImage.text()
    assert not page.retrouverFichier(_image(tmp_path / "autre.png", 40, 30, "green"))
    assert page.retrouverFichier(tmp_path / "ailleurs.png")
    assert page.vue.image is not None and page.boutonRetrouver.isHidden()


def test_aller_retour_fichier_du_site(fenetre, tmp_path):
    """Un fichier écrit par le site (image dont l'empreinte est inconnue ici) s'ouvre et se réenregistre sans perdre le plan."""
    p = copy.deepcopy(BASE)
    p["plan"] = copy.deepcopy(PLAN)
    texte = projet_io.exporterProjet(p)
    lu = projet_io.importerProjet(texte)["probleme"]
    state.definirProbleme(lu)
    state.nouvelleEtude(str(tmp_path / "site.json"))
    fenetre.aller("libre")
    page = fenetre.pages["libre"][1]
    assert page.vue.image is None and not page.boutonRetrouver.isHidden()  # image absente : rien ne casse
    relu = projet_io.importerProjet(projet_io.exporterProjet(state.probleme()))["probleme"]
    assert relu["plan"] == PLAN
    # après import d'une image, le fichier réenregistré se relit
    page.importerFichier(_image(tmp_path / "a.png"), choix="garder")
    relu = projet_io.importerProjet(projet_io.exporterProjet(state.probleme()))["probleme"]
    assert relu["plan"]["image"]["nom"] == "a.png" and len(relu["plan"]["points"]) == len(PLAN["points"])
    json.loads(projet_io.exporterProjet(state.probleme()))


def _page_dessinee(fenetre):
    page = _page(fenetre, {**PLAN, "image": None})
    assert page.modele.points and page.modele.fleches
    return page


def test_import_sans_maillon_dessine_ne_demande_rien(fenetre, tmp_path):
    page = _page(fenetre, {"axe": "h", "points": [], "fleches": []})
    with mock.patch.object(page, "demanderChoixImage", side_effect=AssertionError) as q:
        assert page.importerFichier(_image(tmp_path / "a.png"))
    assert q.call_count == 0


def test_import_choix_garder(fenetre, tmp_path):
    page = _page_dessinee(fenetre)
    n = (len(page.modele.points), len(page.modele.fleches))
    assert page.importerFichier(_image(tmp_path / "a.png"), choix="garder")
    plan = state.probleme()["plan"]
    assert (len(plan["points"]), len(plan["fleches"])) == n and plan["image"] and plan["echelle"] is None
    page.modele.controler()


def test_import_choix_supprimer(fenetre, tmp_path):
    page = _page_dessinee(fenetre)
    lignes = len(state.probleme()["maillons"])
    with mock.patch.object(page, "demanderChoixImage", return_value="supprimer") as q:
        assert page.importerFichier(_image(tmp_path / "a.png"))
    assert q.call_count == 1
    plan = state.probleme()["plan"]
    assert not plan["points"] and not plan["fleches"] and not plan.get("jeu") and not plan["echelle"] and plan["image"]
    assert len(state.probleme()["maillons"]) == lignes
    page.modele.controler()


def test_import_choix_annuler(fenetre, tmp_path):
    page = _page_dessinee(fenetre)
    avant = copy.deepcopy(state.probleme())
    with mock.patch.object(page, "demanderChoixImage", return_value="annuler"):
        assert page.importerFichier(_image(tmp_path / "a.png")) is False
    assert state.probleme() == avant and page.vue.image is None


@pytest.mark.parametrize("ext", ["png", "jpg"])
def test_grande_image_reduite_comme_le_site(fenetre, tmp_path, ext):
    page = _page(fenetre, {**PLAN, "image": None})
    f = _image(tmp_path / f"grand.{ext}", 4001, 1001)
    assert page.importerFichier(f, choix="garder")
    meta = state.probleme()["plan"]["image"]
    assert (meta["largeur"], meta["hauteur"]) == (2000, 500)  # Math.round(1001 * 2000 / 4001)
    garde = next(planimage.dossierCache().glob(meta["empreinte"] + ".*"))
    assert garde.suffix == "." + ext and hashlib.sha256(garde.read_bytes()).hexdigest() == meta["empreinte"]
    # l'image réduite, dans les limites, n'est pas réencodée : même empreinte si on la redonne (au bureau comme au site)
    assert planimage.lireImage(garde)[1]["empreinte"] == meta["empreinte"]
    garde.unlink()
    assert planimage.depuisFichier(f, meta).width() == 2000  # l'original redonné est reconnu
    assert next(planimage.dossierCache().glob(meta["empreinte"] + ".*")).read_bytes()


def test_ancienne_grande_image_en_cache_toujours_lue(tmp_path):
    """Étude faite avant la réduction : l'empreinte est celle de l'original, en grand."""
    f = _image(tmp_path / "vieux.png", 2500, 100)
    emp = hashlib.sha256(f.read_bytes()).hexdigest()
    meta = {"nom": "vieux.png", "largeur": 2500, "hauteur": 100, "empreinte": emp}
    assert planimage.depuisFichier(f, meta).width() == 2500
    assert planimage.retrouver(meta).width() == 2500
