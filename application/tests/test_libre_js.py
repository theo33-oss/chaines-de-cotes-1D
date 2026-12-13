"""Mode « Libre » du site : logique pure du dessin de maillons (docs/js/librecalc.js), exécutée sous Node sans navigateur."""

import atexit
import functools
import json
import shutil
import subprocess
from pathlib import Path

import pytest

RACINE = Path(__file__).resolve().parents[2]
SCRIPT = RACINE / "docs" / "js" / "librecalc.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node absent")


# Un seul Node pour tout le fichier : un lancement par appel coûtait l'essentiel du temps. Il lit un code par ligne et
# répond par une ligne.
SERVEUR = """
const vm = require('vm');
globalThis.l = require(SCRIPT);
globalThis.require = require;
require('readline').createInterface({ input: process.stdin }).on('line', (ligne) => {
  let reponse;
  try {
    const sortie = vm.runInThisContext('(() => {' + JSON.parse(ligne) + '})()', { timeout: 60000 });
    reponse = { sortie: sortie === undefined ? null : sortie };
  } catch (e) {
    reponse = { erreur: String((e && e.stack) || e) };
  }
  process.stdout.write(JSON.stringify(reponse) + '\\n');
});
"""


@functools.cache
def _serveur() -> subprocess.Popen:
    p = subprocess.Popen(
        ["node", "-e", SERVEUR.replace("SCRIPT", json.dumps(str(SCRIPT)))],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
    )
    atexit.register(p.communicate, timeout=60)  # entrée fermée : Node s'arrête de lui-même
    return p


def node(code: str):
    p = _serveur()
    p.stdin.write(json.dumps(code) + "\n")
    p.stdin.flush()
    reponse = json.loads(p.stdout.readline())
    assert "erreur" not in reponse, reponse["erreur"]
    return reponse["sortie"]


def maillon(p1, p2, s=1, axe="h", jeu=None):
    """Maillon d'une flèche (px image, y vers le bas) sur l'axe donné ; jeu = (p1Jeu, p2Jeu) pour orienter l'axe."""
    j = json.dumps(jeu) if jeu else "[null, null]"
    return node(f"const [a, b] = {j}; const u = l.orienterAxe({json.dumps(axe)}, a, b, {json.dumps(s)}); return l.maillonDeFleche({json.dumps(p1)}, {json.dumps(p2)}, {json.dumps(s)}, u);")


# ---------- sens et angle (y vers le bas à l'écran) ----------

def test_fleche_vers_la_droite_sur_axe_h():
    m = maillon([10, 50], [110, 50])
    assert m["sens"] == "+" and m["angle"] == 0 and m["cote"] == 100 and m["compte"] is True and m["avertissement"] == ""


def test_fleche_vers_la_gauche_sur_axe_h():
    m = maillon([110, 50], [10, 50])
    assert m["sens"] == "-" and m["angle"] == 0 and m["cote"] == 100


def test_fleche_a_135_degres_donne_moins_45():
    # angle de l'image mesuré avec y vers le bas : 135° = vers le bas et la gauche ; δ = 135° ramené à −45°
    m = maillon([100, 100], [50, 150])
    assert m["sens"] == "-" and m["angle"] == -45 and m["compte"] is True
    assert m["cote"] == pytest.approx(70.7)
    # le symétrique (vers le haut et la gauche) donne +45°
    assert maillon([100, 100], [50, 50])["angle"] == 45


def test_fleche_vers_le_haut_a_l_ecran_sur_axe_v():
    m = maillon([50, 150], [50, 50], axe="v")
    assert m["sens"] == "+" and m["angle"] == 0 and m["cote"] == 100
    assert maillon([50, 50], [50, 150], axe="v")["sens"] == "-"  # vers le bas : sens −


def test_perpendiculaire_ne_compte_pas():
    m = maillon([50, 150], [50, 50], axe="h")
    assert m["compte"] is False and m["angle"] == 0 and "perpendiculaire à l'axe" in m["avertissement"]
    assert m["avertissement"].startswith("ne compte pas")


def test_perpendiculaire_pile_ne_renvoie_jamais_90():
    # flèche verticale exacte sur un axe horizontal (aimantation à 90°), vers le haut puis vers le bas, et l'inverse sur l'axe v
    for p1, p2, axe in (([50, 150], [50, 50], "h"), ([50, 50], [50, 150], "h"), ([10, 80], [110, 80], "v"), ([110, 80], [10, 80], "v")):
        m = maillon(p1, p2, axe=axe)
        assert m["compte"] is False and m["angle"] == 0 and abs(m["longueurMm"] - 100) < 1e-9


def test_angle_jamais_hors_de_moins_90_a_90():
    # balayage de toutes les directions : un maillon qui compte a |angle| < 89,5 ; sinon angle 0 et compte faux (jamais ±90 écrit)
    r = node("""
      const mauvais = [];
      for (let deg = 0; deg < 360; deg += 0.1) {
        for (const u of [[1, 0], [0, 1], [-1, 0], [0, -1]]) {
          const rad = deg * Math.PI / 180;
          const m = l.maillonDeFleche([0, 0], [100 * Math.cos(rad), -100 * Math.sin(rad)], 1, u);
          if (m.compte ? !(Math.abs(m.angle) < 89.5) : m.angle !== 0) mauvais.push([deg, u, m.angle, m.compte]);
        }
      }
      return mauvais;
    """)
    assert r == []
    # 89,96° s'arrondit à 90,0 : liaison ; 89,4° compte encore
    m = node("return l.maillonDeFleche([0, 0], [100 * Math.cos(89.96 * Math.PI / 180), -100 * Math.sin(89.96 * Math.PI / 180)], 1, [1, 0]);")
    assert m["compte"] is False and m["angle"] == 0
    m = node("return l.maillonDeFleche([0, 0], [100 * Math.cos(89.4 * Math.PI / 180), -100 * Math.sin(89.4 * Math.PI / 180)], 1, [1, 0]);")
    assert m["compte"] is True and abs(m["angle"]) == 89.4


def test_presque_perpendiculaire_avertit():
    # 85° au-dessus de l'axe h : le maillon compte mais avec un avertissement
    m = node("return l.maillonDeFleche([0, 0], [100 * Math.cos(85 * Math.PI / 180), -100 * Math.sin(85 * Math.PI / 180)], 1, [1, 0]);")
    assert m["compte"] is True and abs(m["angle"]) == 85 and "presque perpendiculaire" in m["avertissement"]
    # 89,5° ou plus : ne compte plus ; sous 80° : aucun avertissement
    m2 = node("return l.maillonDeFleche([0, 0], [100 * Math.cos(89.6 * Math.PI / 180), -100 * Math.sin(89.6 * Math.PI / 180)], 1, [1, 0]);")
    assert m2["compte"] is False
    m3 = node("return l.maillonDeFleche([0, 0], [100 * Math.cos(79 * Math.PI / 180), -100 * Math.sin(79 * Math.PI / 180)], 1, [1, 0]);")
    assert m3["compte"] is True and m3["avertissement"] == ""


def test_petit_angle_arrondi_a_zero():
    m = node("return l.maillonDeFleche([0, 0], [1000, -4], 1, [1, 0]);")  # 0,23° : < 0,5°
    assert m["angle"] == 0 and m["sens"] == "+"
    m = node("return l.maillonDeFleche([0, 0], [1000, -10], 1, [1, 0]);")  # 0,57°
    assert m["angle"] == -0.6


def test_fleche_nulle_ne_compte_pas():
    assert maillon([5, 5], [5, 5])["compte"] is False


# ---------- échelle ----------

def test_etalonnage_puis_cote():
    s = node("return l.etalonner([0, 0], [200, 0], 100);")
    assert s == pytest.approx(0.5)
    m = node("return l.maillonDeFleche([0, 0], [100, 0], 0.5, [1, 0]);")
    assert m["cote"] == 50 and m["longueurMm"] == pytest.approx(50)
    # diagonale 3-4-5 : 50 px × 0,5 = 25 mm
    assert node("return l.maillonDeFleche([0, 0], [30, 40], 0.5, [1, 0]);")["cote"] == 25


def test_sans_echelle_cote_null_mais_sens_et_angle_calcules():
    m = node("return l.maillonDeFleche([100, 0], [0, 0], null, [1, 0]);")
    assert m["cote"] is None and m["longueurMm"] is None and m["sens"] == "-" and m["angle"] == 0
    assert node("return l.maillonDeFleche([0, 0], [100, 100], null, [1, 0]);")["angle"] == 45


def test_etalonnage_refuse():
    def erreur(code):
        return node(f"try {{ {code}; return null; }} catch (e) {{ return e.message; }}")
    assert "trop proches" in erreur("l.etalonner([0, 0], [9, 0], 100)")
    assert "positif" in erreur("l.etalonner([0, 0], [100, 0], 0)")
    assert "positif" in erreur("l.etalonner([0, 0], [100, 0], -5)")
    assert "positif" in erreur("l.etalonner([0, 0], [100, 0], NaN)")
    assert "positif" in erreur("l.etalonner([0, 0], [100, 0], Infinity)")
    assert node("return l.etalonner([0, 0], [10, 0], 5);") == pytest.approx(0.5)  # 10 px pile : accepté


# ---------- orientation par le jeu ----------

def test_orientation_par_le_jeu():
    assert node("return l.orienterAxe('h', null, null, 1);") == [1, 0]
    assert node("return l.orienterAxe('v', null, null, 1);") == [0, 1]
    assert node("return l.orienterAxe('h', [10, 0], [90, 0], 0.5);") == [1, 0]
    assert node("return l.orienterAxe('h', [90, 0], [10, 0], 0.5);") == [-1, 0]  # jeu vers la gauche : u inversé
    assert node("return l.orienterAxe('v', [0, 10], [0, 90], 1);") == [0, -1]  # vers le bas à l'écran = vers le bas en mm
    assert node("return l.orienterAxe('v', [0, 90], [0, 10], 1);") == [0, 1]
    # jeu perpendiculaire : produit scalaire nul, u de base
    assert node("return l.orienterAxe('h', [0, 0], [0, 50], 1);") == [1, 0]


def test_jeu_a_gauche_inverse_le_sens_des_maillons():
    jeu = [[100, 0], [0, 0]]
    assert maillon([0, 0], [100, 0], jeu=jeu)["sens"] == "-"
    assert maillon([100, 0], [0, 0], jeu=jeu)["sens"] == "+"


# ---------- aimantation ----------

PTS = "[{id:'P1',x:100,y:100},{id:'P2',x:300,y:100}]"


def aimant(curseur, depart="null", options="{}", points=PTS):
    return node(f"return l.aimanter({json.dumps(curseur)}, {depart}, {points}, {options});")


def test_aimantation_sur_un_point():
    r = aimant([105, 104])
    assert (r["x"], r["y"]) == (100, 100) and r["cible"] == {"type": "point", "id": "P1"}
    assert aimant([300, 104])["cible"]["id"] == "P2"
    # hors seuil (10 px) : libre
    assert aimant([115, 130])["cible"] is None


def test_priorite_point_puis_alignement_puis_angle():
    # près de P1 ET aligné avec P2 en y : le point gagne
    assert aimant([103, 100], "[50, 50]")["cible"]["type"] == "point"
    # alignement en y avec P1 (et en dehors du seuil de point) : l'alignement gagne sur l'angle
    r = aimant([200, 103], "[200, 400]")
    assert r["cible"] == {"type": "alignement", "axe": "y", "id": "P1"} and (r["x"], r["y"]) == (200, 100)
    # alignement en x
    r = aimant([302, 250])
    assert r["cible"]["type"] == "alignement" and r["cible"]["axe"] == "x" and r["cible"]["id"] == "P2" and (r["x"], r["y"]) == (300, 250)
    # ni point ni alignement : l'angle depuis le départ
    r = aimant([220, 52], "[0, 50]")
    assert r["cible"] == {"type": "angle", "angle": 0} and r["x"] == pytest.approx(220.0, abs=0.1) and r["y"] == 50


def test_aimantation_angle_conserve_la_longueur():
    r = aimant([160, 53], "[0, 50]", points="[]")  # ≈ 1° au-dessus de l'horizontale : 0°
    assert r["cible"] == {"type": "angle", "angle": 0}
    assert r["x"] == pytest.approx(160, abs=0.1) and r["y"] == 50
    r = aimant([253, 80], "[250, 0]", points="[]")  # presque vers le bas à l'écran = 270° (y vers le haut)
    assert r["cible"] == {"type": "angle", "angle": 270} and r["x"] == pytest.approx(250) and r["y"] == pytest.approx(80.06, abs=0.01)
    r = aimant([-3, 20], "[0, 100]", points="[]")  # vers le haut = 90°
    assert r["cible"]["angle"] == 90 and r["x"] == pytest.approx(0)
    r = aimant([40, 101], "[100, 100]", points="[]")  # vers la gauche = 180°
    assert r["cible"]["angle"] == 180 and r["y"] == pytest.approx(100) and r["x"] == pytest.approx(40, abs=0.1)
    # trop loin d'un angle droit : libre
    assert aimant([150, 140], "[50, 100]", points="[]")["cible"] is None


def test_pas_de_15_degres():
    # 30° (y vers le haut) : hors seuil des angles droits ; sans Maj libre, avec pas15 il se cale
    libre = aimant([100 + 100 * 0.8660254, 100 - 100 * 0.5 - 2], "[100, 100]", "{}", "[]")
    assert libre["cible"] is None
    r = aimant([100 + 100 * 0.8660254, 100 - 100 * 0.5 - 2], "[100, 100]", "{pas15: true}", "[]")
    assert r["cible"] == {"type": "angle", "angle": 30}
    assert ((r["x"] - 100) ** 2 + (r["y"] - 100) ** 2) ** 0.5 == pytest.approx(((0.8660254 * 100) ** 2 + 52 ** 2) ** 0.5)


def test_desactive_et_sans_depart():
    r = aimant([150, 130], "[0, 0]", "{desactive: true}")
    assert r == {"x": 150, "y": 130, "cible": None}
    assert aimant([220, 52], "null", points="[]") == {"x": 220, "y": 52, "cible": None}  # sans départ : pas d'angle


def test_maj_contraint_a_l_axe_horizontal():
    # curseur au-dessus de la droite : projeté sur l'horizontale du départ, longueur = projection ; ni point ni alignement ne l'emportent
    r = aimant([220, 130], "[100, 100]", "{desactive: true, axe: [1, 0]}")
    assert (r["x"], r["y"]) == (220, 100) and r["cible"] == {"type": "angle", "angle": 0}
    # la projection tombe à 3 px de P2 : on s'y accroche, pas de point doublon
    r = aimant([303, 160], "[100, 100]", "{axe: [1, 0]}")
    assert (r["x"], r["y"]) == (300, 100) and r["cible"] == {"type": "point", "id": "P2"}


def test_maj_contraint_a_l_axe_vertical_et_oblique():
    r = aimant([140, 30], "[100, 100]", "{axe: [0, 1]}", "[]")  # vers le haut de l'écran : 90 degrés (y vers le haut)
    assert (r["x"], r["y"]) == (100, 30) and r["cible"]["angle"] == 90
    r = aimant([10, 120], "[100, 100]", "{axe: [0, 1]}", "[]")
    assert (r["x"], r["y"]) == (100, 120) and r["cible"]["angle"] == 270
    r = aimant([200, 100], "[100, 100]", "{axe: [1, 1]}", "[]")  # diagonale : projection de (100, 0) sur (1,1)/racine 2
    assert (r["x"], r["y"]) == (pytest.approx(150), pytest.approx(150)) and r["cible"]["angle"] == pytest.approx(315)


def test_maj_axe_sans_depart_ou_sur_le_depart():
    assert aimant([150, 130], "null", "{desactive: true, axe: [1, 0]}") == {"x": 150, "y": 130, "cible": None}  # sans départ : libre
    r = aimant([100, 140], "[100, 100]", "{axe: [1, 0]}", "[]")  # curseur à la verticale du départ : longueur nulle
    assert (r["x"], r["y"], r["cible"]) == (100, 100, None)
    assert aimant([150, 140], "[50, 100]", "{axe: [0, 0]}", "[]")["cible"] is None  # axe nul ignoré


def test_zoom_divise_les_seuils():
    # 8 px image d'écart : accroché à zoom 1 (seuil 10), pas à zoom 2 (seuil 5 px image)
    assert aimant([108, 100], options="{zoom: 1}")["cible"]["type"] == "point"
    assert aimant([108, 100], options="{zoom: 2}")["cible"]["type"] == "alignement"  # plus un point, mais toujours aligné en y
    # zoom 0,5 : seuil de 20 px image
    assert aimant([112, 112], options="{zoom: 0.5}")["cible"]["type"] == "point"
    # alignement : seuil 6 px écran
    assert aimant([200, 105], options="{zoom: 1}")["cible"]["type"] == "alignement"
    assert aimant([200, 105], options="{zoom: 2}")["cible"] is None


# ---------- boucle ----------

P = "[{id:'P1',x:0,y:0},{id:'P2',x:10,y:0},{id:'P3',x:20,y:0},{id:'P4',x:30,y:0},{id:'P5',x:0,y:50},{id:'P6',x:10,y:50}]"


def boucle(fleches, jeu="{de:'P1',vers:'P4'}"):
    return node(f"return l.boucle({P}, {fleches}, {jeu});")


def f(de, vers):
    return "{de:'%s',vers:'%s'}" % (de, vers)


def test_boucle_fermee():
    r = boucle(f"[{f('P1','P2')},{f('P2','P3')},{f('P3','P4')}]")
    assert r == {"ferme": True, "ouvertAu": None, "horsBoucle": [], "alEnvers": []}


def test_boucle_ouverte():
    r = boucle(f"[{f('P1','P2')},{f('P2','P3')}]")
    assert r["ferme"] is False and r["ouvertAu"] == "P3" and r["horsBoucle"] == [] and r["alEnvers"] == []
    # aucune flèche : ouverte au début du jeu
    r = boucle("[]")
    assert r["ferme"] is False and r["ouvertAu"] == "P1" and r["horsBoucle"] == []
    # chaîne coupée en deux : ouverte au dernier point atteignable, l'autre morceau est hors boucle
    r = boucle(f"[{f('P1','P2')},{f('P3','P4')}]")
    assert r["ferme"] is False and r["ouvertAu"] == "P2" and r["horsBoucle"] == [1]


def test_fleche_a_l_envers():
    r = boucle(f"[{f('P1','P2')},{f('P3','P2')},{f('P3','P4')}]")
    assert r["ferme"] is True and r["alEnvers"] == [1] and r["horsBoucle"] == []
    # tout à l'envers (chemin P1 → P4 parcouru contre les flèches)
    r = boucle(f"[{f('P2','P1')},{f('P3','P2')},{f('P4','P3')}]")
    assert r["ferme"] is True and r["alEnvers"] == [0, 1, 2]


def test_fleches_hors_boucle():
    r = boucle(f"[{f('P1','P2')},{f('P5','P6')},{f('P2','P3')},{f('P3','P4')},{f('P2','P6')}]")
    assert r["ferme"] is True and r["horsBoucle"] == [1, 4] and r["alEnvers"] == []


def test_sens_effectif_fleche_parcourue_a_l_envers():
    # P1=0, P2=10, P3=4, P4=12 sur l'axe h ; flèches P1→P2, P3→P2, P3→P4 ; jeu P1→P4 : 10 − 6 + 8 = 12 (et non 10 + 6 + 8 = 24)
    r = node("""
      const pts = [{id:'P1',x:0,y:0},{id:'P2',x:10,y:0},{id:'P3',x:4,y:0},{id:'P4',x:12,y:0}];
      const fl = [['P1','P2'],['P3','P2'],['P3','P4']];
      const jeu = {de:'P1',vers:'P4'};
      const xy = (id) => pts.find((p) => p.id === id);
      const bc = l.boucle(pts, fl.map(([de, vers]) => ({de, vers})), jeu);
      const u = l.orienterAxe('h', [0, 0], [12, 0], 1);
      const sens = fl.map(([de, vers], i) => {
        const m = l.maillonDeFleche([xy(de).x, xy(de).y], [xy(vers).x, xy(vers).y], 1, u);
        return { naif: m.sens, sens: l.sensEffectif(m.sens, i, bc), cote: m.cote };
      });
      return { bc, sens };
    """)
    assert r["bc"]["ferme"] is True and r["bc"]["alEnvers"] == [1]
    assert [x["naif"] for x in r["sens"]] == ["+", "+", "+"]
    assert [x["sens"] for x in r["sens"]] == ["+", "-", "+"]
    assert sum((1 if x["sens"] == "+" else -1) * x["cote"] for x in r["sens"]) == 12


def test_sens_effectif_cas_simples():
    assert node("return [l.sensEffectif('+', 0, {alEnvers: []}), l.sensEffectif('-', 0, {alEnvers: []}), l.sensEffectif('+', 2, null), l.sensEffectif('-', 1, undefined)];") == ["+", "-", "+", "-"]
    # à l'envers : le signe s'inverse ; flèche pointant contre l'axe et parcourue à l'envers : elle compte « + »
    assert node("return [l.sensEffectif('+', 1, {alEnvers: [1]}), l.sensEffectif('-', 1, {alEnvers: [1]}), l.sensEffectif('-', 0, {alEnvers: [1]})];") == ["-", "+", "-"]


def test_jeu_absent_ou_inconnu():
    assert node(f"return l.boucle({P}, [{f('P1','P2')}], null);") == {"ferme": False, "ouvertAu": None, "horsBoucle": [0], "alEnvers": []}
    r = boucle(f"[{f('P1','P2')}]", "{de:'P1',vers:'ZZ'}")
    assert r["ferme"] is False and r["ouvertAu"] == "P2"


# ---------- noms et identifiants ----------

def test_nom_suivant():
    assert node("return l.nomSuivant([]);") == "A"
    assert node("return l.nomSuivant([{nom:'A'},{nom:'B'}]);") == "C"
    assert node("return l.nomSuivant([{nom:'A'},{nom:'C'}]);") == "B"  # premier nom libre
    assert node("return l.nomSuivant(Array.from({length: 26}, (_, i) => ({nom: String.fromCharCode(65 + i)})));") == "AA"
    assert node("return l.nomSuivant([...Array.from({length: 26}, (_, i) => ({nom: String.fromCharCode(65 + i)})), {nom:'AA'}]);") == "AB"
    # 26 lettres + 26 × 26 doubles lettres → « AAA »
    assert node("""
      const noms = [];
      for (let i = 0; i < 26; i++) noms.push(String.fromCharCode(65 + i));
      for (let i = 0; i < 26; i++) for (let j = 0; j < 26; j++) noms.push(String.fromCharCode(65 + i) + String.fromCharCode(65 + j));
      return l.nomSuivant(noms.map((nom) => ({ nom })));
    """) == "AAA"


def test_id_suivant():
    assert node("return l.idSuivant([]);") == "P1"
    assert node("return l.idSuivant([{id:'P1'},{id:'P2'}]);") == "P3"
    assert node("return l.idSuivant([{id:'P1'},{id:'P3'}]);") == "P2"
    assert node("return l.idSuivant([{id:'P2'}]);") == "P1"


# ---------- cotes parallèles à l'axe (projection, angle nul) ----------

def parallele(p1, p2, s=1, axe="h", options=None):
    o = json.dumps({"parallele": True, **(options or {})})
    return node(f"const u = l.orienterAxe({json.dumps(axe)}, null, null, {json.dumps(s)}); return l.maillonDeFleche({json.dumps(p1)}, {json.dumps(p2)}, {json.dumps(s)}, u, {o});")


def test_parallele_cote_est_la_projection_et_angle_nul():
    # flèche à 30° de longueur 100 : projection 86,6 (et non 100) ; angle écrit : 0
    m = parallele([0, 100], [100 * 0.8660254, 50])
    assert m["cote"] == 86.6 and m["angle"] == 0 and m["sens"] == "+" and m["compte"] is True
    assert m["longueurMm"] == pytest.approx(86.60254, abs=1e-4)
    # sans l'option : comportement d'avant (vraie longueur, angle)
    v = maillon([0, 100], [100 * 0.8660254, 50])
    assert v["cote"] == 100 and abs(v["angle"]) == 30


def test_parallele_fonction_dediee_et_sens():
    m = node("const u = l.orienterAxe('h', null, null, 1); return l.maillonDeFlecheParallele([100, 50], [0, 100], 1, u);")
    assert m["sens"] == "-" and m["angle"] == 0 and m["cote"] == 100 and m["compte"] is True


def test_parallele_axe_vertical():
    m = parallele([50, 100], [10, 0], axe="v")  # 100 vers le haut, 40 de côté : projection 100 sur l'axe vertical
    assert m["cote"] == 100 and m["sens"] == "+" and m["angle"] == 0


def test_parallele_perpendiculaire_reste_une_liaison():
    m = parallele([0, 0], [0, 80])
    assert m["compte"] is False and m["angle"] == 0
    z = parallele([5, 5], [5, 5])
    assert z["compte"] is False


def test_parallele_sans_echelle():
    m = parallele([0, 0], [100, 0], s=None)
    assert m["cote"] is None and m["angle"] == 0 and m["compte"] is True


# ---------- cote pilotante : nouveau point d'arrivée ----------

def point_pour_cote(dep, arr, s, valeur, parallele=True, axe="h", jeu=None):
    j = json.dumps(jeu) if jeu else "[null, null]"
    return node(f"const [a, b] = {j}; const u = l.orienterAxe({json.dumps(axe)}, a, b, 1); return l.pointPourCote({json.dumps(dep)}, {json.dumps(arr)}, {json.dumps(s)}, u, {json.dumps(valeur)}, {json.dumps(parallele)});")


def aller_retour(dep, arr, s, valeur, parallele=True, axe="h"):
    """Cote de maillonDeFleche (sans arrondi) pour la flèche dep → point trouvé : doit valoir la valeur demandée."""
    q = point_pour_cote(dep, arr, s, valeur, parallele, axe)
    o = json.dumps({"parallele": parallele, "arrondi": None})
    m = node(f"const u = l.orienterAxe({json.dumps(axe)}, null, null, 1); return l.maillonDeFleche({json.dumps(dep)}, {json.dumps(q)}, {json.dumps(s)}, u, {o});")
    return q, m


def test_point_pour_cote_horizontale():
    q = point_pour_cote([100, 200], [200, 200], 0.5, 80)  # 100 px à 0,5 mm/px = 50 mm → 80 mm = 160 px
    assert q == pytest.approx([260, 200])


def test_point_pour_cote_parallele_garde_la_composante_perpendiculaire():
    # flèche inclinée : 100 px à droite, 40 px vers le haut ; projection 50 mm, composante perpendiculaire 20 mm (à 0,5 mm/px)
    q, m = aller_retour([100, 200], [200, 160], 0.5, 120)
    assert q == pytest.approx([100 + 240, 160])  # la hauteur ne change pas, la projection devient 120 mm
    assert m["cote"] == pytest.approx(120) and m["sens"] == "+" and m["angle"] == 0


def test_point_pour_cote_longueur_sans_parallele():
    # même flèche, cote en vraie longueur : la direction est conservée et la longueur devient 100 mm
    q, m = aller_retour([100, 200], [200, 160], 0.5, 100, parallele=False)
    assert m["cote"] == pytest.approx(100) and m["angle"] == pytest.approx(m["angle"])
    direction = [100, -40]
    n = (direction[0] ** 2 + direction[1] ** 2) ** 0.5
    assert (q[0] - 100) / (q[1] - 200) == pytest.approx(direction[0] / direction[1])
    assert ((q[0] - 100) ** 2 + (q[1] - 200) ** 2) ** 0.5 * 0.5 == pytest.approx(100)
    assert n > 0


def test_point_pour_cote_fleche_vers_la_gauche():
    q, m = aller_retour([300, 100], [200, 100], 1, 150)  # sens − : la flèche reste dirigée vers la gauche
    assert q == pytest.approx([150, 100]) and m["sens"] == "-" and m["cote"] == pytest.approx(150)
    q2, m2 = aller_retour([300, 120], [220, 90], 1, 40)
    assert q2[0] < 300 and m2["sens"] == "-" and m2["cote"] == pytest.approx(40)


def test_point_pour_cote_axe_vertical():
    q, m = aller_retour([50, 300], [70, 200], 2, 300, axe="v")  # vers le haut : 100 px = 200 mm de projection ; 20 px de côté conservés
    assert q == pytest.approx([70, 150]) and m["cote"] == pytest.approx(300) and m["sens"] == "+"


def test_point_pour_cote_aller_retour_plusieurs_valeurs():
    for valeur in (3.7, 12.5, 99.99, 1234.5):
        for arr in ([200, 150], [40, 260], [120, 70]):
            for parallele in (True, False):
                q, m = aller_retour([100, 100], arr, 0.25, valeur, parallele=parallele)
                assert m["compte"] is True
                assert m["cote"] == pytest.approx(valeur, abs=1e-5)


def test_point_pour_cote_valeur_minuscule_devant_le_perpendiculaire_devient_une_liaison():
    # la page refuse alors de déplacer le point : la flèche cesserait de compter
    q, m = aller_retour([100, 100], [140, 300], 0.25, 0.1)
    assert m["compte"] is False


def test_point_pour_cote_cas_refuses():
    assert point_pour_cote([0, 0], [100, 0], None, 10) is None  # plan non étalonné
    assert point_pour_cote([0, 0], [100, 0], 0, 10) is None
    for v in (0, -5, None):
        assert point_pour_cote([0, 0], [100, 0], 1, v) is None
    assert node("return l.pointPourCote([0, 0], [100, 0], 1, [1, 0], NaN, true);") is None
    assert node("return l.pointPourCote([0, 0], [100, 0], 1, [1, 0], Infinity, true);") is None
    assert node("return l.pointPourCote([0, 0], null, 1, [1, 0], 10, true);") is None


# ---------- dessin d'une cote de dessin technique ----------

def geometrie(p1, p2, decalage, options=None):
    return node(f"return l.geometrieCote({json.dumps(p1)}, {json.dumps(p2)}, {json.dumps(decalage)}, {json.dumps(options)});")


def test_geometrie_cote_horizontale_decalee_vers_le_haut():
    g = geometrie([100, 200], [300, 200], 24, {"ecart": 3, "depassement": 5})
    assert g["longueur"] == 200 and g["n"] == [0, -1]
    assert g["ligne"] == [100, 176, 300, 176] and g["milieu"] == [200, 176]
    assert g["rappels"][0] == [100, 197, 100, 171] and g["rappels"][1] == [300, 197, 300, 171]  # perpendiculaires, de l'écart au dépassement
    assert g["texte"] is None


def test_geometrie_cote_sens_inverse_donne_le_meme_cote():
    a = geometrie([100, 200], [300, 200], 24)
    b = geometrie([300, 200], [100, 200], 24)
    assert a["n"] == b["n"] == [0, -1] and a["milieu"] == b["milieu"]


def test_geometrie_cote_verticale_a_gauche():
    for p1, p2 in (([50, 50], [50, 250]), ([50, 250], [50, 50])):
        g = geometrie(p1, p2, 20)
        assert g["n"] == [-1, 0] and g["ligne"][0] == 30 and g["ligne"][2] == 30


def test_geometrie_cote_oblique_rappels_perpendiculaires():
    g = geometrie([0, 100], [100, 0], 10, {"ecart": 2, "depassement": 4})
    ux, uy = g["u"]
    assert (ux, uy) == pytest.approx((2 ** -0.5, -(2 ** -0.5)))
    for r in g["rappels"]:
        assert (r[2] - r[0]) * ux + (r[3] - r[1]) * uy == pytest.approx(0, abs=1e-9)  # perpendiculaire à la flèche
        assert ((r[2] - r[0]) ** 2 + (r[3] - r[1]) ** 2) ** 0.5 == pytest.approx(10 + 4 - 2)
    assert g["ligne"][1] < 100 and g["ligne"][3] < 0  # décalée vers le haut de l'écran
    assert ((g["ligne"][2] - g["ligne"][0]) ** 2 + (g["ligne"][3] - g["ligne"][1]) ** 2) ** 0.5 == pytest.approx(g["longueur"])


def test_geometrie_cote_zone_de_valeur_au_dessus_de_la_ligne():
    g = geometrie([100, 200], [300, 200], 24, {"boite": [40, 18], "espace": 2})
    assert g["texte"] == pytest.approx([200, 176 - (9 + 2)])
    v = geometrie([50, 50], [50, 250], 20, {"boite": [40, 18], "espace": 2})
    assert v["texte"] == pytest.approx([30 - (20 + 2), 150])  # à gauche : la largeur de la boîte compte


def test_geometrie_cote_cas_degeneres():
    assert geometrie([5, 5], [5, 5], 10) is None
    assert node("return l.geometrieCote([0, 0], [Infinity, 0], 10);") is None
    assert node("return l.geometrieCote(null, [1, 1], 10);") is None
    g = geometrie([0, 0], [100, 0], None)  # décalage absent : la ligne de cote reste sur la flèche
    assert g["ligne"] == [0, 0, 100, 0]


# ---------- arrondi des cotes ----------

@pytest.mark.parametrize("x, pas, attendu", [
    (12.34, 0.1, 12.3), (12.36, 0.1, 12.4), (12.26, 0.5, 12.5), (12.2, 0.5, 12), (12.5, 1, 13), (12.4, 1, 12),
    (12.3456, None, 12.3456), (33.33333333333, None, 33.333333), (0.1 + 0.2, None, 0.3),
])
def test_arrondir_cote(x, pas, attendu):
    assert node(f"return l.arrondirCote({x}, {json.dumps(pas)});") == pytest.approx(attendu, abs=1e-9)


def test_arrondir_cote_pas_absent_vaut_0_1():
    assert node("return l.arrondirCote(12.34);") == 12.3
    assert node("return l.arrondirCote(12.34, 0);") == 12.34


def test_arrondi_dans_maillon_de_fleche():
    # 12,34 mm : arrondi par défaut 0,1 ; 0,5 ; 1 ; aucun
    base = "const u = [1, 0]; return l.maillonDeFleche([0, 0], [12.34, 0], 1, u, %s).cote;"
    assert node(base % "{}") == 12.3
    assert node(base % "{arrondi: 0.5}") == 12.5
    assert node(base % "{arrondi: 1}") == 12
    assert node(base % "{arrondi: null}") == 12.34
    assert node("return l.maillonDeFleche([0, 0], [12.34, 0], 1, [1, 0]).cote;") == 12.3  # sans options : comme avant


# ---------- purge des images gardées ----------

def test_cles_a_purger_garde_les_5_plus_recentes():
    entrees = [{"cle": f"k{i}", "date": i} for i in range(1, 9)]  # k8 la plus récente
    r = node(f"return l.clesAPurger({json.dumps(entrees)}, [], 5);")
    assert sorted(r) == ["k1", "k2", "k3"]


def test_cles_a_purger_protege_et_anciens_enregistrements():
    entrees = [{"cle": "vieux", "date": 0}, {"cle": "a", "date": 5}, {"cle": "b", "date": 4}, {"cle": "c", "date": 3}]
    assert sorted(node(f"return l.clesAPurger({json.dumps(entrees)}, [], 2);")) == ["c", "vieux"]
    assert node(f"return l.clesAPurger({json.dumps(entrees)}, ['vieux', null, undefined], 2);") == ["c"]
    assert node("return l.clesAPurger([], [], 5);") == []
    assert node("return l.clesAPurger(null, null, 5);") == []
    assert node(f"return l.clesAPurger({json.dumps(entrees)}, [], 10);") == []


# ---------- modèles de plans (docs/js/libremodeles.js) ----------

MODELES = RACINE / "docs" / "js" / "libremodeles.js"


def modeles():
    sortie = subprocess.run(
        ["node", "-e", f"console.log(JSON.stringify(require({json.dumps(str(MODELES))})));"],
        capture_output=True, text=True, encoding="utf-8", timeout=60,
    )
    assert sortie.returncode == 0, sortie.stderr
    return json.loads(sortie.stdout)


def test_modeles_ids_et_noms():
    ms = modeles()
    assert [m["id"] for m in ms] == ["empilage3", "arbre2roulements"]
    assert all("valeurs d'exemple" in m["nom"] for m in ms)
    assert [sum(1 for f in m["plan"]["fleches"] if f["lien"] is not None) for m in ms] == [3, 4]  # 3 et 4 maillons dessinés
    assert all(m["plan"]["image"] is None and m["plan"]["echelle"] > 0 for m in ms)


@pytest.mark.parametrize("indice", [0, 1])
def test_modeles_coherents_avec_le_calcul(indice):
    m = modeles()[indice]
    plan = json.dumps(m["plan"])
    r = node(f"""
      const p = {plan}, P = Object.fromEntries(p.points.map((q) => [q.id, q]));
      const a = P[p.jeu.de], b = P[p.jeu.vers];
      const u = l.orienterAxe(p.axe, [a.x, a.y], [b.x, b.y], p.echelle);
      const bc = l.boucle(p.points, p.fleches.map((f) => ({{ de: f.de, vers: f.vers }})), p.jeu);
      const maillons = p.fleches.map((f, i) => {{
        const r = l.maillonDeFleche([P[f.de].x, P[f.de].y], [P[f.vers].x, P[f.vers].y], p.echelle, u, {{ parallele: true }});
        return {{ lien: f.lien, liaison: !!f.liaison, compte: r.compte, cote: r.cote, sens: l.sensEffectif(r.sens, i, bc) }};
      }});
      const jeu = Math.hypot(b.x - a.x, b.y - a.y) * p.echelle;
      return {{ ferme: bc.ferme, hors: bc.horsBoucle, maillons, jeu }};
    """)
    assert r["ferme"] is True and r["hors"] == []
    somme = 0.0
    for fl in r["maillons"]:
        if fl["lien"] is None:
            assert fl["liaison"] and fl["compte"] is False  # liaisons perpendiculaires : hors calcul
            continue
        ligne = m["maillons"][fl["lien"]]
        assert fl["compte"] is True and fl["cote"] == float(ligne["cote"]) and fl["sens"] == ligne["sens"]
        somme += float(ligne["cote"]) * (1 if ligne["sens"] == "+" else -1)
    assert somme == pytest.approx(1.0) and r["jeu"] == pytest.approx(1.0)  # jeu nominal de 1 mm, comme dessiné
    assert m["condition"]["jmin"] < somme < m["condition"]["jmax"]


# ---------- cote d'angle : pivot de la flèche et géométrie de l'arc ----------

def test_point_apres_angle_garde_la_longueur_et_donne_l_angle():
    for angle in (-60, -30, 0, 15, 45, 80):
        r = node(f"const q = l.pointApresAngle([100, 100], [300, 100], {angle}, [1, 0]); return {{ q, m: l.maillonDeFleche([100, 100], q, 1, [1, 0]) }};")
        assert r["m"]["longueurMm"] == pytest.approx(200)
        assert r["m"]["angle"] == pytest.approx(angle, abs=0.05) and r["m"]["sens"] == "+"


def test_point_apres_angle_flèche_inversée_garde_son_sens():
    r = node("const q = l.pointApresAngle([300, 100], [100, 100], 30, [1, 0]); return { q, m: l.maillonDeFleche([300, 100], q, 1, [1, 0]) };")
    assert r["m"]["sens"] == "-" and r["m"]["angle"] == pytest.approx(30, abs=0.05) and r["m"]["longueurMm"] == pytest.approx(200)
    assert r["q"][0] < 300


def test_point_apres_angle_axe_vertical():
    r = node("const q = l.pointApresAngle([100, 300], [100, 100], -25, [0, 1]); return l.maillonDeFleche([100, 300], q, 1, [0, 1]);")
    assert r["angle"] == pytest.approx(-25, abs=0.05) and r["sens"] == "+" and r["longueurMm"] == pytest.approx(200)


def test_point_apres_angle_refuse_les_cas_invalides():
    assert node("return l.pointApresAngle([0, 0], [100, 0], 90, [1, 0]);") is None
    assert node("return l.pointApresAngle([0, 0], [100, 0], -90, [1, 0]);") is None
    assert node("return l.pointApresAngle([0, 0], [100, 0], NaN, [1, 0]);") is None
    assert node("return l.pointApresAngle([0, 0], [0, 0], 30, [1, 0]);") is None
    assert node("return l.pointApresAngle(null, [10, 0], 30, [1, 0]);") is None


def test_geometrie_angle_arc_et_demi_droite():
    g = node("return l.geometrieAngle([100, 100], [200, 100 - 100 * Math.tan(30 * Math.PI / 180)], [1, 0], 40, { ecartTexte: 15, prolongement: 6 });")
    assert g["angle"] == pytest.approx(-30)
    assert g["debut"] == pytest.approx([140, 100])  # sur la demi-droite parallèle à l'axe
    assert g["fin"][0] == pytest.approx(100 + 40 * 0.8660254) and g["fin"][1] == pytest.approx(100 - 20)
    assert g["demiDroite"] == pytest.approx([100, 100, 146, 100])
    assert g["sweep"] == 0  # la flèche monte à l'écran : sens trigonométrique
    assert g["texte"][0] == pytest.approx(100 + 55 * 0.9659258) and g["texte"][1] == pytest.approx(100 - 55 * 0.258819)  # bissectrice à 15°


def test_geometrie_angle_sens_de_balayage_et_flèche_inversée():
    bas = node("return l.geometrieAngle([0, 0], [100, 50], [1, 0], 20);")
    assert bas["sweep"] == 1 and bas["angle"] == pytest.approx(26.565, abs=1e-3)
    inv = node("return l.geometrieAngle([100, 100], [0, 100], [1, 0], 20);")
    assert inv is None  # alignée sur l'axe : pas d'angle
    inv = node("return l.geometrieAngle([100, 100], [0, 50], [1, 0], 20);")
    assert inv["debut"] == pytest.approx([80, 100])  # la demi-droite part du côté de la flèche


def test_geometrie_angle_sans_angle_ou_invalide():
    assert node("return l.geometrieAngle([0, 0], [200, -1], [1, 0], 20);") is None  # moins de 0,5°
    assert node("return l.geometrieAngle([0, 0], [0, 0], [1, 0], 20);") is None
    assert node("return l.geometrieAngle([0, 0], [100, 50], [1, 0], 0);") is None


# ---------- côté de l'étiquette du jeu ----------

def test_etiquette_du_jeu_va_du_cote_oppose_aux_cotes_voisines():
    # normale vers le haut (y vers le bas : n = [0, -1]) ; une cote voisine au-dessus pousse l'étiquette en dessous
    assert node("return l.coteEtiquette([0, 0], [0, -1], [[0, -20]]);") == -1
    assert node("return l.coteEtiquette([0, 0], [0, -1], [[0, 20]]);") == 1
    assert node("return l.coteEtiquette([0, 0], [0, -1], []);") == 1


# ---------- suppression groupée ----------

def retirer(choix, jeu="{de: 'P1', vers: 'P4'}"):
    return node(
        "const pts = ['P1','P2','P3','P4'].map((id) => ({id})); "
        "const fl = [{de:'P1',vers:'P2'},{de:'P2',vers:'P3'},{de:'P3',vers:'P4'}]; "
        f"const r = l.retirerElements(pts, fl, {jeu}, {json.dumps(choix)}); "
        "return {pts: r.points.map((p) => p.id), jeu: r.jeu, retirees: r.retirees};"
    )


def test_retirer_fleches_choisies_seulement():
    r = retirer({"points": [], "fleches": [0, 2], "jeu": False})
    assert r["retirees"] == [0, 2] and len(r["pts"]) == 4 and r["jeu"] is not None


def test_retirer_un_point_emporte_ses_fleches_et_le_jeu():
    r = retirer({"points": ["P2"], "fleches": [], "jeu": False})
    assert r["pts"] == ["P1", "P3", "P4"] and r["retirees"] == [0, 1] and r["jeu"] is not None
    r = retirer({"points": ["P4"], "fleches": [], "jeu": False})
    assert r["retirees"] == [2] and r["jeu"] is None


def test_retirer_selection_mixte_et_jeu():
    r = retirer({"points": ["P3"], "fleches": [0], "jeu": True})
    assert r["pts"] == ["P1", "P2", "P4"] and r["retirees"] == [0, 1, 2] and r["jeu"] is None


def test_retirer_sans_jeu_ni_choix():
    r = retirer({}, jeu="null")
    assert r["retirees"] == [] and len(r["pts"]) == 4 and r["jeu"] is None


# ---------- lot 8 : accroches et avertissements ----------

def test_alignement_ne_rend_pas_la_fleche_oblique():
    # départ (0, 100), point voisin à y = 104 : la flèche quasi horizontale reste horizontale
    r = aimant([200, 103], "[0, 100]", "{}", "[{id: 'P9', x: 400, y: 104}]")
    assert (r["x"], r["y"]) == (pytest.approx(200, abs=0.1), 100) and r["cible"] == {"type": "angle", "angle": 0}


def test_accroche_a_l_intersection_angle_et_alignement():
    r = aimant([200, 103], "[0, 100]", "{}", "[{id: 'P9', x: 203, y: 40}]")
    assert (r["x"], r["y"]) == (203, 100) and r["cible"] == {"type": "alignement", "axe": "x", "id": "P9"}


def test_maj_accroche_les_points():
    p = "[{id: 'P1', x: 100, y: 100}, {id: 'P2', x: 300, y: 108}]"
    for options in ("{desactive: true, axe: [1, 0]}", "{desactive: true}"):
        r = aimant([301, 107], "[100, 100]", options, p)
        assert r["cible"] == {"type": "point", "id": "P2"} and (r["x"], r["y"]) == (300, 108)


def test_avertissement_jeu_vertical_ou_oblique():
    def av(axe, p2):
        return node(f"return l.avertissementJeu({json.dumps(axe)}, [0, 0], {json.dumps(p2)});")
    assert av("h", [100, 0]) == "" and av("h", [-100, 3]) == "" and av("v", [0, -100]) == ""
    assert "chaîne verticale ?" in av("h", [0, -100])
    assert "chaîne horizontale ?" in av("v", [100, 0])
    assert "oblique (30°" in av("h", [86.6, -50]) and "?" not in av("h", [86.6, -50])
    assert "chaîne verticale ?" in av("h", [50, -86.6])


def test_avertissement_etalonnage_court():
    def av(d):
        return node(f"return l.avertissementEtalonnage([0, 0], [{d}, 0]);")
    assert av(200) == "" and av(500) == ""
    assert "11 px" in av(11) and "9,1 %" in av(11)
    assert "199 px" in av(199.7)


# ---------- lot 9 : cote parallèle à l'axe, points entraînés, jeu du tableau contre jeu dessiné ----------

def test_cote_oblique_parallele_a_l_axe():
    """Flèche oblique, cotes parallèles : ligne de cote horizontale (elle porte la projection), rappels verticaux depuis chaque point."""
    g = node("return l.geometrieCoteAxe([100, 200], [300, 120], [1, 0], 24, {ecart: 3, depassement: 5});")
    assert g["longueur"] == 200 and g["u"] == [1, 0] and g["n"] == [0, -1]
    x1, y1, x2, y2 = g["ligne"]
    assert y1 == y2 == 96 and (x1, x2) == (100, 300)  # 24 px au-dessus du point le plus haut (y = 120)
    (a, b, c, d), (e, f, h, k) = g["rappels"]
    assert a == c == 100 and e == h == 300 and (b, d) == (197, 91) and (f, k) == (117, 91)
    # axe vertical : ligne de cote verticale à gauche des deux points ; projection nulle : pas de cote
    g = node("return l.geometrieCoteAxe([50, 250], [90, 50], [0, 1], 20);")
    assert g["ligne"][0] == g["ligne"][2] == 30 and g["longueur"] == 200
    assert node("return l.geometrieCoteAxe([5, 5], [5, 80], [1, 0], 10);") is None
    # flèche parallèle à l'axe : même dessin que geometrieCote
    assert node("return [l.geometrieCoteAxe([100, 200], [300, 200], [1, 0], 24, {boite: [40, 18]}), l.geometrieCote([100, 200], [300, 200], 24, {boite: [40, 18]})];") \
        == node("const g = l.geometrieCote([100, 200], [300, 200], 24, {boite: [40, 18]}); return [g, g];")


def test_points_entraines_par_une_cote():
    fl = "[{de: 'P1', vers: 'P2'}, {de: 'P2', vers: 'P3'}, {de: 'P4', vers: 'P3'}, {de: 'P4', vers: 'P5'}]"
    assert node(f"return l.pointsEntraines({fl}, 1);") == {"ids": ["P3", "P4", "P5"], "boucle": False}
    assert node(f"return l.pointsEntraines({fl}, 3);") == {"ids": ["P5"], "boucle": False}
    # une autre suite de flèches relie les deux bouts : seule l'arrivée bouge
    assert node(f"const f = {fl}; f.push({{de: 'P5', vers: 'P2'}}); return l.pointsEntraines(f, 1);") == {"ids": ["P3"], "boucle": True}


def test_avertissement_jeu_du_tableau_et_jeu_dessine():
    t = "[{sens: '+', cote: 40}, {sens: '-', cote: 25}, {sens: '-', cote: 14}]"
    assert node(f"return l.avertissementSomme({t}, 1, 0.06, 0);") == ""
    r = node(f"return l.avertissementSomme([...{t}, {{sens: '+', cote: 15}}], 1, 0.06, 1);")
    assert r.startswith("Le tableau donne un jeu de 16 mm, le dessin 1 mm") and "1 flèche(s) hors boucle" in r
    assert "ne correspond pas au dessin" in node(f"return l.avertissementSomme({t}, 1.5, 0.06, 0);")
    assert node(f"return l.avertissementSomme({t}, null, 0.06, 0);") == ""  # plan non étalonné : pas de jeu dessiné
    # cote non parallèle : seule sa projection compte (40 mm à 60° = 20 mm)
    assert node("return l.avertissementSomme([{sens: '+', cote: 40, angle: 60}, {sens: '-', cote: 19}], 1, 0.06, 0);") == ""


# ---------- longueur au clavier et sélection au rectangle ----------

def test_point_a_longueur():
    r = node("""return [l.pointALongueur([100, 100], [130, 60], 0.5, [1, 0], 25, false),
        l.pointALongueur([100, 100], [130, 60], 0.5, [1, 0], 30, true), l.pointALongueur([100, 100], [100, 100], 1, [1, 0], 10, false),
        l.pointALongueur([100, 100], [130, 60], null, [1, 0], 10, false)];""")
    assert r[0] == pytest.approx([130, 60])  # 25 mm à 0,5 mm/px : 50 px dans la direction visée
    assert r[1] == pytest.approx([160, 20])  # cote parallèle à l'axe : la projection vaut 30 mm (60 px)
    assert r[2] is None and r[3] is None


def test_elements_dans_rectangle():
    r = node("""const p = [{id: "P1", x: 10, y: 10}, {id: "P2", x: 90, y: 10}, {id: "P3", x: 200, y: 10}];
        const f = [{de: "P1", vers: "P2"}, {de: "P2", vers: "P3"}];
        return l.elementsDansRectangle(p, f, {de: "P1", vers: "P3"}, [100, 50], [0, 0]);""")
    assert r == {"points": ["P1", "P2"], "fleches": [0], "jeu": False}
