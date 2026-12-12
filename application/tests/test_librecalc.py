"""Mode « Libre » : calcul pur du dessin de maillons (services/librecalc.py), appelé directement (sans Node).

Traduction des assertions de test_libre_js.py, qui teste la copie JavaScript du site.
"""

import math

import pytest

from chainecotes.services import librecalc as l

RAD = math.pi / 180


def maillon(p1, p2, s=1, axe="h", jeu=None):
    """Maillon d'une flèche (px image, y vers le bas) sur l'axe donné ; jeu = (p1Jeu, p2Jeu) pour orienter l'axe."""
    a, b = jeu if jeu else (None, None)
    u = l.orienterAxe(axe, a, b, s)
    return l.maillonDeFleche(p1, p2, s, u)


def polaire(deg, r=100):
    rad = deg * RAD
    return [r * math.cos(rad), -r * math.sin(rad)]


# ---------- sens et angle (y vers le bas à l'écran) ----------

def test_fleche_vers_la_droite_sur_axe_h():
    m = maillon([10, 50], [110, 50])
    assert m["sens"] == "+" and m["angle"] == 0 and m["cote"] == 100 and m["compte"] is True and m["avertissement"] == ""


def test_fleche_vers_la_gauche_sur_axe_h():
    m = maillon([110, 50], [10, 50])
    assert m["sens"] == "-" and m["angle"] == 0 and m["cote"] == 100


def test_fleche_a_135_degres_donne_moins_45():
    m = maillon([100, 100], [50, 150])
    assert m["sens"] == "-" and m["angle"] == -45 and m["compte"] is True
    assert m["cote"] == pytest.approx(70.7)
    assert maillon([100, 100], [50, 50])["angle"] == 45


def test_fleche_vers_le_haut_a_l_ecran_sur_axe_v():
    m = maillon([50, 150], [50, 50], axe="v")
    assert m["sens"] == "+" and m["angle"] == 0 and m["cote"] == 100
    assert maillon([50, 50], [50, 150], axe="v")["sens"] == "-"


def test_perpendiculaire_ne_compte_pas():
    m = maillon([50, 150], [50, 50], axe="h")
    assert m["compte"] is False and m["angle"] == 0 and "perpendiculaire à l'axe" in m["avertissement"]
    assert m["avertissement"].startswith("ne compte pas")


def test_perpendiculaire_pile_ne_renvoie_jamais_90():
    for p1, p2, axe in (([50, 150], [50, 50], "h"), ([50, 50], [50, 150], "h"), ([10, 80], [110, 80], "v"), ([110, 80], [10, 80], "v")):
        m = maillon(p1, p2, axe=axe)
        assert m["compte"] is False and m["angle"] == 0 and abs(m["longueurMm"] - 100) < 1e-9


def test_angle_jamais_hors_de_moins_90_a_90():
    mauvais = []
    for i in range(3600):
        deg = i / 10
        for u in ([1, 0], [0, 1], [-1, 0], [0, -1]):
            m = l.maillonDeFleche([0, 0], polaire(deg), 1, u)
            if (not abs(m["angle"]) < 89.5) if m["compte"] else m["angle"] != 0:
                mauvais.append((deg, u, m["angle"], m["compte"]))
    assert mauvais == []
    m = l.maillonDeFleche([0, 0], polaire(89.96), 1, [1, 0])
    assert m["compte"] is False and m["angle"] == 0
    m = l.maillonDeFleche([0, 0], polaire(89.4), 1, [1, 0])
    assert m["compte"] is True and abs(m["angle"]) == 89.4


def test_presque_perpendiculaire_avertit():
    m = l.maillonDeFleche([0, 0], polaire(85), 1, [1, 0])
    assert m["compte"] is True and abs(m["angle"]) == 85 and "presque perpendiculaire" in m["avertissement"]
    assert l.maillonDeFleche([0, 0], polaire(89.6), 1, [1, 0])["compte"] is False
    m3 = l.maillonDeFleche([0, 0], polaire(79), 1, [1, 0])
    assert m3["compte"] is True and m3["avertissement"] == ""


def test_petit_angle_arrondi_a_zero():
    m = l.maillonDeFleche([0, 0], [1000, -4], 1, [1, 0])
    assert m["angle"] == 0 and m["sens"] == "+"
    assert l.maillonDeFleche([0, 0], [1000, -10], 1, [1, 0])["angle"] == -0.6


def test_fleche_nulle_ne_compte_pas():
    assert maillon([5, 5], [5, 5])["compte"] is False


# ---------- échelle ----------

def test_etalonnage_puis_cote():
    assert l.etalonner([0, 0], [200, 0], 100) == pytest.approx(0.5)
    m = l.maillonDeFleche([0, 0], [100, 0], 0.5, [1, 0])
    assert m["cote"] == 50 and m["longueurMm"] == pytest.approx(50)
    assert l.maillonDeFleche([0, 0], [30, 40], 0.5, [1, 0])["cote"] == 25


def test_sans_echelle_cote_null_mais_sens_et_angle_calcules():
    m = l.maillonDeFleche([100, 0], [0, 0], None, [1, 0])
    assert m["cote"] is None and m["longueurMm"] is None and m["sens"] == "-" and m["angle"] == 0
    assert l.maillonDeFleche([0, 0], [100, 100], None, [1, 0])["angle"] == 45


def test_etalonnage_refuse():
    def erreur(*args):
        with pytest.raises(ValueError) as e:
            l.etalonner(*args)
        return str(e.value)
    assert "trop proches" in erreur([0, 0], [9, 0], 100)
    assert "positif" in erreur([0, 0], [100, 0], 0)
    assert "positif" in erreur([0, 0], [100, 0], -5)
    assert "positif" in erreur([0, 0], [100, 0], math.nan)
    assert "positif" in erreur([0, 0], [100, 0], math.inf)
    assert "invalides" in erreur(None, [100, 0], 5)
    assert l.etalonner([0, 0], [10, 0], 5) == pytest.approx(0.5)


# ---------- orientation par le jeu ----------

def test_orientation_par_le_jeu():
    assert l.orienterAxe("h", None, None, 1) == [1, 0]
    assert l.orienterAxe("v", None, None, 1) == [0, 1]
    assert l.orienterAxe("h", [10, 0], [90, 0], 0.5) == [1, 0]
    assert l.orienterAxe("h", [90, 0], [10, 0], 0.5) == [-1, 0]
    assert l.orienterAxe("v", [0, 10], [0, 90], 1) == [0, -1]
    assert l.orienterAxe("v", [0, 90], [0, 10], 1) == [0, 1]
    assert l.orienterAxe("h", [0, 0], [0, 50], 1) == [1, 0]


def test_jeu_a_gauche_inverse_le_sens_des_maillons():
    jeu = ([100, 0], [0, 0])
    assert maillon([0, 0], [100, 0], jeu=jeu)["sens"] == "-"
    assert maillon([100, 0], [0, 0], jeu=jeu)["sens"] == "+"


# ---------- aimantation ----------

PTS = [{"id": "P1", "x": 100, "y": 100}, {"id": "P2", "x": 300, "y": 100}]


def aimant(curseur, depart=None, options=None, points=PTS):
    return l.aimanter(curseur, depart, points, options or {})


def test_aimantation_sur_un_point():
    r = aimant([105, 104])
    assert (r["x"], r["y"]) == (100, 100) and r["cible"] == {"type": "point", "id": "P1"}
    assert aimant([300, 104])["cible"]["id"] == "P2"
    assert aimant([115, 130])["cible"] is None


def test_priorite_point_puis_alignement_puis_angle():
    assert aimant([103, 100], [50, 50])["cible"]["type"] == "point"
    r = aimant([200, 103], [200, 400])
    assert r["cible"] == {"type": "alignement", "axe": "y", "id": "P1"} and (r["x"], r["y"]) == (200, 100)
    r = aimant([302, 250])
    assert r["cible"]["type"] == "alignement" and r["cible"]["axe"] == "x" and r["cible"]["id"] == "P2" and (r["x"], r["y"]) == (300, 250)
    r = aimant([220, 52], [0, 50])
    assert r["cible"] == {"type": "angle", "angle": 0} and r["x"] == pytest.approx(220.0, abs=0.1) and r["y"] == 50


def test_aimantation_angle_conserve_la_longueur():
    r = aimant([160, 53], [0, 50], points=[])
    assert r["cible"] == {"type": "angle", "angle": 0}
    assert r["x"] == pytest.approx(160, abs=0.1) and r["y"] == 50
    r = aimant([253, 80], [250, 0], points=[])
    assert r["cible"] == {"type": "angle", "angle": 270} and r["x"] == pytest.approx(250) and r["y"] == pytest.approx(80.06, abs=0.01)
    r = aimant([-3, 20], [0, 100], points=[])
    assert r["cible"]["angle"] == 90 and r["x"] == pytest.approx(0)
    r = aimant([40, 101], [100, 100], points=[])
    assert r["cible"]["angle"] == 180 and r["y"] == pytest.approx(100) and r["x"] == pytest.approx(40, abs=0.1)
    assert aimant([150, 140], [50, 100], points=[])["cible"] is None


def test_pas_de_15_degres():
    curseur = [100 + 100 * 0.8660254, 100 - 100 * 0.5 - 2]
    assert aimant(curseur, [100, 100], {}, [])["cible"] is None
    r = aimant(curseur, [100, 100], {"pas15": True}, [])
    assert r["cible"] == {"type": "angle", "angle": 30}
    assert ((r["x"] - 100) ** 2 + (r["y"] - 100) ** 2) ** 0.5 == pytest.approx(((0.8660254 * 100) ** 2 + 52 ** 2) ** 0.5)


def test_desactive_et_sans_depart():
    assert aimant([150, 130], [0, 0], {"desactive": True}) == {"x": 150, "y": 130, "cible": None}
    assert aimant([220, 52], None, points=[]) == {"x": 220, "y": 52, "cible": None}


def test_maj_contraint_a_l_axe_horizontal():
    r = aimant([220, 130], [100, 100], {"desactive": True, "axe": [1, 0]})
    assert (r["x"], r["y"]) == (220, 100) and r["cible"] == {"type": "angle", "angle": 0}
    r = aimant([303, 160], [100, 100], {"axe": [1, 0]})
    assert (r["x"], r["y"]) == (300, 100) and r["cible"] == {"type": "point", "id": "P2"}


def test_maj_contraint_a_l_axe_vertical_et_oblique():
    r = aimant([140, 30], [100, 100], {"axe": [0, 1]}, [])
    assert (r["x"], r["y"]) == (100, 30) and r["cible"]["angle"] == 90
    r = aimant([10, 120], [100, 100], {"axe": [0, 1]}, [])
    assert (r["x"], r["y"]) == (100, 120) and r["cible"]["angle"] == 270
    r = aimant([200, 100], [100, 100], {"axe": [1, 1]}, [])
    assert (r["x"], r["y"]) == (pytest.approx(150), pytest.approx(150)) and r["cible"]["angle"] == pytest.approx(315)


def test_maj_axe_sans_depart_ou_sur_le_depart():
    assert aimant([150, 130], None, {"desactive": True, "axe": [1, 0]}) == {"x": 150, "y": 130, "cible": None}
    r = aimant([100, 140], [100, 100], {"axe": [1, 0]}, [])
    assert (r["x"], r["y"], r["cible"]) == (100, 100, None)
    assert aimant([150, 140], [50, 100], {"axe": [0, 0]}, [])["cible"] is None


def test_zoom_divise_les_seuils():
    assert aimant([108, 100], options={"zoom": 1})["cible"]["type"] == "point"
    assert aimant([108, 100], options={"zoom": 2})["cible"]["type"] == "alignement"
    assert aimant([112, 112], options={"zoom": 0.5})["cible"]["type"] == "point"
    assert aimant([200, 105], options={"zoom": 1})["cible"]["type"] == "alignement"
    assert aimant([200, 105], options={"zoom": 2})["cible"] is None


# ---------- boucle ----------

P = [{"id": "P1", "x": 0, "y": 0}, {"id": "P2", "x": 10, "y": 0}, {"id": "P3", "x": 20, "y": 0},
     {"id": "P4", "x": 30, "y": 0}, {"id": "P5", "x": 0, "y": 50}, {"id": "P6", "x": 10, "y": 50}]


def f(de, vers):
    return {"de": de, "vers": vers}


def boucle(fleches, jeu=None):
    return l.boucle(P, fleches, jeu if jeu is not None else {"de": "P1", "vers": "P4"})


def test_boucle_fermee():
    assert boucle([f("P1", "P2"), f("P2", "P3"), f("P3", "P4")]) == {"ferme": True, "ouvertAu": None, "horsBoucle": [], "alEnvers": []}


def test_boucle_ouverte():
    r = boucle([f("P1", "P2"), f("P2", "P3")])
    assert r["ferme"] is False and r["ouvertAu"] == "P3" and r["horsBoucle"] == [] and r["alEnvers"] == []
    r = boucle([])
    assert r["ferme"] is False and r["ouvertAu"] == "P1" and r["horsBoucle"] == []
    r = boucle([f("P1", "P2"), f("P3", "P4")])
    assert r["ferme"] is False and r["ouvertAu"] == "P2" and r["horsBoucle"] == [1]


def test_fleche_a_l_envers():
    r = boucle([f("P1", "P2"), f("P3", "P2"), f("P3", "P4")])
    assert r["ferme"] is True and r["alEnvers"] == [1] and r["horsBoucle"] == []
    r = boucle([f("P2", "P1"), f("P3", "P2"), f("P4", "P3")])
    assert r["ferme"] is True and r["alEnvers"] == [0, 1, 2]


def test_fleches_hors_boucle():
    r = boucle([f("P1", "P2"), f("P5", "P6"), f("P2", "P3"), f("P3", "P4"), f("P2", "P6")])
    assert r["ferme"] is True and r["horsBoucle"] == [1, 4] and r["alEnvers"] == []


def test_sens_effectif_fleche_parcourue_a_l_envers():
    pts = [{"id": "P1", "x": 0, "y": 0}, {"id": "P2", "x": 10, "y": 0}, {"id": "P3", "x": 4, "y": 0}, {"id": "P4", "x": 12, "y": 0}]
    fl = [("P1", "P2"), ("P3", "P2"), ("P3", "P4")]
    jeu = {"de": "P1", "vers": "P4"}

    def xy(ident):
        return next(p for p in pts if p["id"] == ident)

    bc = l.boucle(pts, [f(de, vers) for de, vers in fl], jeu)
    u = l.orienterAxe("h", [0, 0], [12, 0], 1)
    sens = []
    for i, (de, vers) in enumerate(fl):
        m = l.maillonDeFleche([xy(de)["x"], xy(de)["y"]], [xy(vers)["x"], xy(vers)["y"]], 1, u)
        sens.append({"naif": m["sens"], "sens": l.sensEffectif(m["sens"], i, bc), "cote": m["cote"]})
    assert bc["ferme"] is True and bc["alEnvers"] == [1]
    assert [x["naif"] for x in sens] == ["+", "+", "+"]
    assert [x["sens"] for x in sens] == ["+", "-", "+"]
    assert sum((1 if x["sens"] == "+" else -1) * x["cote"] for x in sens) == 12


def test_sens_effectif_cas_simples():
    assert [l.sensEffectif("+", 0, {"alEnvers": []}), l.sensEffectif("-", 0, {"alEnvers": []}),
            l.sensEffectif("+", 2, None), l.sensEffectif("-", 1, None)] == ["+", "-", "+", "-"]
    assert [l.sensEffectif("+", 1, {"alEnvers": [1]}), l.sensEffectif("-", 1, {"alEnvers": [1]}),
            l.sensEffectif("-", 0, {"alEnvers": [1]})] == ["-", "+", "-"]


def test_jeu_absent_ou_inconnu():
    assert l.boucle(P, [f("P1", "P2")], None) == {"ferme": False, "ouvertAu": None, "horsBoucle": [0], "alEnvers": []}
    r = boucle([f("P1", "P2")], {"de": "P1", "vers": "ZZ"})
    assert r["ferme"] is False and r["ouvertAu"] == "P2"


# ---------- noms et identifiants ----------

def lettres(n):
    return [{"nom": chr(65 + i)} for i in range(n)]


def test_nom_suivant():
    assert l.nomSuivant([]) == "A"
    assert l.nomSuivant([{"nom": "A"}, {"nom": "B"}]) == "C"
    assert l.nomSuivant([{"nom": "A"}, {"nom": "C"}]) == "B"
    assert l.nomSuivant(lettres(26)) == "AA"
    assert l.nomSuivant(lettres(26) + [{"nom": "AA"}]) == "AB"
    noms = [chr(65 + i) for i in range(26)] + [chr(65 + i) + chr(65 + j) for i in range(26) for j in range(26)]
    assert l.nomSuivant([{"nom": n} for n in noms]) == "AAA"


def test_id_suivant():
    assert l.idSuivant([]) == "P1"
    assert l.idSuivant([{"id": "P1"}, {"id": "P2"}]) == "P3"
    assert l.idSuivant([{"id": "P1"}, {"id": "P3"}]) == "P2"
    assert l.idSuivant([{"id": "P2"}]) == "P1"


# ---------- cotes parallèles à l'axe (projection, angle nul) ----------

def parallele(p1, p2, s=1, axe="h", options=None):
    u = l.orienterAxe(axe, None, None, s)
    return l.maillonDeFleche(p1, p2, s, u, {"parallele": True, **(options or {})})


def test_parallele_cote_est_la_projection_et_angle_nul():
    m = parallele([0, 100], [100 * 0.8660254, 50])
    assert m["cote"] == 86.6 and m["angle"] == 0 and m["sens"] == "+" and m["compte"] is True
    assert m["longueurMm"] == pytest.approx(86.60254, abs=1e-4)
    v = maillon([0, 100], [100 * 0.8660254, 50])
    assert v["cote"] == 100 and abs(v["angle"]) == 30


def test_parallele_fonction_dediee_et_sens():
    u = l.orienterAxe("h", None, None, 1)
    m = l.maillonDeFlecheParallele([100, 50], [0, 100], 1, u)
    assert m["sens"] == "-" and m["angle"] == 0 and m["cote"] == 100 and m["compte"] is True


def test_parallele_axe_vertical():
    m = parallele([50, 100], [10, 0], axe="v")
    assert m["cote"] == 100 and m["sens"] == "+" and m["angle"] == 0


def test_parallele_perpendiculaire_reste_une_liaison():
    m = parallele([0, 0], [0, 80])
    assert m["compte"] is False and m["angle"] == 0
    assert parallele([5, 5], [5, 5])["compte"] is False


def test_parallele_sans_echelle():
    m = parallele([0, 0], [100, 0], s=None)
    assert m["cote"] is None and m["angle"] == 0 and m["compte"] is True


# ---------- cote pilotante : nouveau point d'arrivée ----------

def point_pour_cote(dep, arr, s, valeur, parallele=True, axe="h"):
    return l.pointPourCote(dep, arr, s, l.orienterAxe(axe, None, None, 1), valeur, parallele)


def aller_retour(dep, arr, s, valeur, parallele=True, axe="h"):
    q = point_pour_cote(dep, arr, s, valeur, parallele, axe)
    m = l.maillonDeFleche(dep, q, s, l.orienterAxe(axe, None, None, 1), {"parallele": parallele, "arrondi": None})
    return q, m


def test_point_pour_cote_horizontale():
    assert point_pour_cote([100, 200], [200, 200], 0.5, 80) == pytest.approx([260, 200])


def test_point_pour_cote_parallele_garde_la_composante_perpendiculaire():
    q, m = aller_retour([100, 200], [200, 160], 0.5, 120)
    assert q == pytest.approx([100 + 240, 160])
    assert m["cote"] == pytest.approx(120) and m["sens"] == "+" and m["angle"] == 0


def test_point_pour_cote_longueur_sans_parallele():
    q, m = aller_retour([100, 200], [200, 160], 0.5, 100, parallele=False)
    assert m["cote"] == pytest.approx(100)
    assert (q[0] - 100) / (q[1] - 200) == pytest.approx(100 / -40)
    assert ((q[0] - 100) ** 2 + (q[1] - 200) ** 2) ** 0.5 * 0.5 == pytest.approx(100)


def test_point_pour_cote_fleche_vers_la_gauche():
    q, m = aller_retour([300, 100], [200, 100], 1, 150)
    assert q == pytest.approx([150, 100]) and m["sens"] == "-" and m["cote"] == pytest.approx(150)
    q2, m2 = aller_retour([300, 120], [220, 90], 1, 40)
    assert q2[0] < 300 and m2["sens"] == "-" and m2["cote"] == pytest.approx(40)


def test_point_pour_cote_axe_vertical():
    q, m = aller_retour([50, 300], [70, 200], 2, 300, axe="v")
    assert q == pytest.approx([70, 150]) and m["cote"] == pytest.approx(300) and m["sens"] == "+"


def test_point_pour_cote_aller_retour_plusieurs_valeurs():
    for valeur in (3.7, 12.5, 99.99, 1234.5):
        for arr in ([200, 150], [40, 260], [120, 70]):
            for par in (True, False):
                q, m = aller_retour([100, 100], arr, 0.25, valeur, parallele=par)
                assert m["compte"] is True
                assert m["cote"] == pytest.approx(valeur, abs=1e-5)


def test_point_pour_cote_valeur_minuscule_devant_le_perpendiculaire_devient_une_liaison():
    q, m = aller_retour([100, 100], [140, 300], 0.25, 0.1)
    assert m["compte"] is False


def test_point_pour_cote_cas_refuses():
    assert point_pour_cote([0, 0], [100, 0], None, 10) is None
    assert point_pour_cote([0, 0], [100, 0], 0, 10) is None
    for v in (0, -5, None):
        assert point_pour_cote([0, 0], [100, 0], 1, v) is None
    assert l.pointPourCote([0, 0], [100, 0], 1, [1, 0], math.nan, True) is None
    assert l.pointPourCote([0, 0], [100, 0], 1, [1, 0], math.inf, True) is None
    assert l.pointPourCote([0, 0], None, 1, [1, 0], 10, True) is None


# ---------- dessin d'une cote de dessin technique ----------

def test_geometrie_cote_horizontale_decalee_vers_le_haut():
    g = l.geometrieCote([100, 200], [300, 200], 24, {"ecart": 3, "depassement": 5})
    assert g["longueur"] == 200 and g["n"] == [0, -1]
    assert g["ligne"] == [100, 176, 300, 176] and g["milieu"] == [200, 176]
    assert g["rappels"][0] == [100, 197, 100, 171] and g["rappels"][1] == [300, 197, 300, 171]
    assert g["texte"] is None


def test_geometrie_cote_sens_inverse_donne_le_meme_cote():
    a = l.geometrieCote([100, 200], [300, 200], 24)
    b = l.geometrieCote([300, 200], [100, 200], 24)
    assert a["n"] == b["n"] == [0, -1] and a["milieu"] == b["milieu"]


def test_geometrie_cote_verticale_a_gauche():
    for p1, p2 in (([50, 50], [50, 250]), ([50, 250], [50, 50])):
        g = l.geometrieCote(p1, p2, 20)
        assert g["n"] == [-1, 0] and g["ligne"][0] == 30 and g["ligne"][2] == 30


def test_geometrie_cote_oblique_rappels_perpendiculaires():
    g = l.geometrieCote([0, 100], [100, 0], 10, {"ecart": 2, "depassement": 4})
    ux, uy = g["u"]
    assert (ux, uy) == pytest.approx((2 ** -0.5, -(2 ** -0.5)))
    for r in g["rappels"]:
        assert (r[2] - r[0]) * ux + (r[3] - r[1]) * uy == pytest.approx(0, abs=1e-9)
        assert ((r[2] - r[0]) ** 2 + (r[3] - r[1]) ** 2) ** 0.5 == pytest.approx(10 + 4 - 2)
    assert g["ligne"][1] < 100 and g["ligne"][3] < 0
    assert ((g["ligne"][2] - g["ligne"][0]) ** 2 + (g["ligne"][3] - g["ligne"][1]) ** 2) ** 0.5 == pytest.approx(g["longueur"])


def test_geometrie_cote_zone_de_valeur_au_dessus_de_la_ligne():
    g = l.geometrieCote([100, 200], [300, 200], 24, {"boite": [40, 18], "espace": 2})
    assert g["texte"] == pytest.approx([200, 176 - (9 + 2)])
    v = l.geometrieCote([50, 50], [50, 250], 20, {"boite": [40, 18], "espace": 2})
    assert v["texte"] == pytest.approx([30 - (20 + 2), 150])


def test_geometrie_cote_cas_degeneres():
    assert l.geometrieCote([5, 5], [5, 5], 10) is None
    assert l.geometrieCote([0, 0], [math.inf, 0], 10) is None
    assert l.geometrieCote(None, [1, 1], 10) is None
    assert l.geometrieCote([0, 0], [100, 0], None)["ligne"] == [0, 0, 100, 0]


# ---------- arrondi des cotes ----------

@pytest.mark.parametrize("x, pas, attendu", [
    (12.34, 0.1, 12.3), (12.36, 0.1, 12.4), (12.26, 0.5, 12.5), (12.2, 0.5, 12), (12.5, 1, 13), (12.4, 1, 12),
    (12.3456, None, 12.3456), (33.33333333333, None, 33.333333), (0.1 + 0.2, None, 0.3),
])
def test_arrondir_cote(x, pas, attendu):
    assert l.arrondirCote(x, pas) == pytest.approx(attendu, abs=1e-9)


def test_arrondir_cote_pas_absent_vaut_0_1():
    assert l.arrondirCote(12.34) == 12.3
    assert l.arrondirCote(12.34, 0) == 12.34


def test_arrondir_cote_demi_pas_comme_math_round():
    # Math.round arrondit les demi-valeurs vers +infini (round() de Python : vers le pair)
    assert l.arrondirCote(2.5, 1) == 3
    assert l.arrondirCote(-2.5, 1) == -2
    assert l.arrondirCote(0.5, 1) == 1
    assert l.arrondirCote(1.5, 1) == 2


def test_arrondi_dans_maillon_de_fleche():
    def cote(options=None):
        return l.maillonDeFleche([0, 0], [12.34, 0], 1, [1, 0], options)["cote"]
    assert cote({}) == 12.3
    assert cote({"arrondi": 0.5}) == 12.5
    assert cote({"arrondi": 1}) == 12
    assert cote({"arrondi": None}) == 12.34
    assert cote() == 12.3


# ---------- purge des images gardées ----------

def test_cles_a_purger_garde_les_5_plus_recentes():
    entrees = [{"cle": f"k{i}", "date": i} for i in range(1, 9)]
    assert sorted(l.clesAPurger(entrees, [], 5)) == ["k1", "k2", "k3"]


def test_cles_a_purger_protege_et_anciens_enregistrements():
    entrees = [{"cle": "vieux", "date": 0}, {"cle": "a", "date": 5}, {"cle": "b", "date": 4}, {"cle": "c", "date": 3}]
    assert sorted(l.clesAPurger(entrees, [], 2)) == ["c", "vieux"]
    assert l.clesAPurger(entrees, ["vieux", None], 2) == ["c"]
    assert l.clesAPurger([], [], 5) == []
    assert l.clesAPurger(None, None, 5) == []
    assert l.clesAPurger(entrees, [], 10) == []


# ---------- cote d'angle : pivot de la flèche et géométrie de l'arc ----------

def test_point_apres_angle_garde_la_longueur_et_donne_l_angle():
    for angle in (-60, -30, 0, 15, 45, 80):
        q = l.pointApresAngle([100, 100], [300, 100], angle, [1, 0])
        m = l.maillonDeFleche([100, 100], q, 1, [1, 0])
        assert m["longueurMm"] == pytest.approx(200)
        assert m["angle"] == pytest.approx(angle, abs=0.05) and m["sens"] == "+"


def test_point_apres_angle_fleche_inversee_garde_son_sens():
    q = l.pointApresAngle([300, 100], [100, 100], 30, [1, 0])
    m = l.maillonDeFleche([300, 100], q, 1, [1, 0])
    assert m["sens"] == "-" and m["angle"] == pytest.approx(30, abs=0.05) and m["longueurMm"] == pytest.approx(200)
    assert q[0] < 300


def test_point_apres_angle_axe_vertical():
    q = l.pointApresAngle([100, 300], [100, 100], -25, [0, 1])
    m = l.maillonDeFleche([100, 300], q, 1, [0, 1])
    assert m["angle"] == pytest.approx(-25, abs=0.05) and m["sens"] == "+" and m["longueurMm"] == pytest.approx(200)


def test_point_apres_angle_refuse_les_cas_invalides():
    assert l.pointApresAngle([0, 0], [100, 0], 90, [1, 0]) is None
    assert l.pointApresAngle([0, 0], [100, 0], -90, [1, 0]) is None
    assert l.pointApresAngle([0, 0], [100, 0], math.nan, [1, 0]) is None
    assert l.pointApresAngle([0, 0], [0, 0], 30, [1, 0]) is None
    assert l.pointApresAngle(None, [10, 0], 30, [1, 0]) is None


def test_geometrie_angle_arc_et_demi_droite():
    g = l.geometrieAngle([100, 100], [200, 100 - 100 * math.tan(30 * RAD)], [1, 0], 40, {"ecartTexte": 15, "prolongement": 6})
    assert g["angle"] == pytest.approx(-30)
    assert g["debut"] == pytest.approx([140, 100])
    assert g["fin"][0] == pytest.approx(100 + 40 * 0.8660254) and g["fin"][1] == pytest.approx(100 - 20)
    assert g["demiDroite"] == pytest.approx([100, 100, 146, 100])
    assert g["sweep"] == 0
    assert g["texte"][0] == pytest.approx(100 + 55 * 0.9659258) and g["texte"][1] == pytest.approx(100 - 55 * 0.258819)


def test_geometrie_angle_sens_de_balayage_et_fleche_inversee():
    bas = l.geometrieAngle([0, 0], [100, 50], [1, 0], 20)
    assert bas["sweep"] == 1 and bas["angle"] == pytest.approx(26.565, abs=1e-3)
    assert l.geometrieAngle([100, 100], [0, 100], [1, 0], 20) is None
    inv = l.geometrieAngle([100, 100], [0, 50], [1, 0], 20)
    assert inv["debut"] == pytest.approx([80, 100])


def test_geometrie_angle_sans_angle_ou_invalide():
    assert l.geometrieAngle([0, 0], [200, -1], [1, 0], 20) is None
    assert l.geometrieAngle([0, 0], [0, 0], [1, 0], 20) is None
    assert l.geometrieAngle([0, 0], [100, 50], [1, 0], 0) is None


# ---------- côté de l'étiquette du jeu ----------

def test_etiquette_du_jeu_va_du_cote_oppose_aux_cotes_voisines():
    assert l.coteEtiquette([0, 0], [0, -1], [[0, -20]]) == -1
    assert l.coteEtiquette([0, 0], [0, -1], [[0, 20]]) == 1
    assert l.coteEtiquette([0, 0], [0, -1], []) == 1


def test_pas_de_moins_zero_dans_les_sorties():
    # -0.0 donnerait « -0 » à l'affichage ou dans un JSON
    def zeros_negatifs(v):
        if isinstance(v, float):
            return v == 0 and math.copysign(1, v) < 0
        if isinstance(v, (list, tuple)):
            return any(zeros_negatifs(x) for x in v)
        if isinstance(v, dict):
            return any(zeros_negatifs(x) for x in v.values())
        return False
    assert not zeros_negatifs(l.orienterAxe("h", [90, 0], [10, 0], 1))
    assert not zeros_negatifs(l.pointApresAngle([0, 0], [100, 0], 0, [1, 0]))
    assert not zeros_negatifs(l.pointPourCote([0, 0], [100, 0], 1, [1, 0], 10, True))
    assert not zeros_negatifs(l.arrondirCote(-0.04))
    assert not zeros_negatifs(l.maillonDeFleche([0, 0], [1000, -4], 1, [1, 0]))
    assert not zeros_negatifs(l.geometrieCote([100, 200], [300, 200], 24))


# ---------- lot 8 : accroches et avertissements ----------

def test_alignement_ne_rend_pas_la_fleche_oblique():
    r = aimant([200, 103], [0, 100], {}, [{"id": "P9", "x": 400, "y": 104}])
    assert (r["x"], r["y"]) == (pytest.approx(200, abs=0.1), 100) and r["cible"] == {"type": "angle", "angle": 0}


def test_accroche_a_l_intersection_angle_et_alignement():
    r = aimant([200, 103], [0, 100], {}, [{"id": "P9", "x": 203, "y": 40}])
    assert (r["x"], r["y"]) == (203, 100) and r["cible"] == {"type": "alignement", "axe": "x", "id": "P9"}


def test_maj_accroche_les_points():
    p = [{"id": "P1", "x": 100, "y": 100}, {"id": "P2", "x": 300, "y": 108}]
    for options in ({"desactive": True, "axe": [1, 0]}, {"desactive": True}):
        r = aimant([301, 107], [100, 100], options, p)
        assert r["cible"] == {"type": "point", "id": "P2"} and (r["x"], r["y"]) == (300, 108)


def test_avertissement_jeu_vertical_ou_oblique():
    def av(axe, p2):
        return l.avertissementJeu(axe, [0, 0], p2)
    assert av("h", [100, 0]) == "" and av("h", [-100, 3]) == "" and av("v", [0, -100]) == ""
    assert "chaîne verticale ?" in av("h", [0, -100])
    assert "chaîne horizontale ?" in av("v", [100, 0])
    assert "oblique (30°" in av("h", [86.6, -50]) and "?" not in av("h", [86.6, -50])
    assert "chaîne verticale ?" in av("h", [50, -86.6])


def test_avertissement_etalonnage_court():
    def av(d):
        return l.avertissementEtalonnage([0, 0], [d, 0])
    assert av(200) == "" and av(500) == ""
    assert "11 px" in av(11) and "9,1 %" in av(11)
    assert "199 px" in av(199.7)
