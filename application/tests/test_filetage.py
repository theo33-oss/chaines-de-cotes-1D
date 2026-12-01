"""Filetages M, MF et G : valeurs de data/filetages.json contrôlées contre des tables publiées."""

import pytest

from chainecotes.core.donnees import chargerJson
from chainecotes.core.errors import ErreurChaine
from chainecotes.core.filetage import calculFiletage, classes, diametres, pasDisponibles, standards

# Écrou 6H : standard, d, pas, D2 min, D2 max, D1 min, D1 max (tables AmesWeb et Fasteners.eu).
ECROUS = [
    ("M", 1.6, 0.35, 1.373, 1.458, 1.221, 1.321),
    ("M", 1.8, 0.35, 1.573, 1.658, 1.421, 1.521),
    ("M", 2, 0.4, 1.740, 1.830, 1.567, 1.679),
    ("M", 2.5, 0.45, 2.208, 2.303, 2.013, 2.138),
    ("M", 3, 0.5, 2.675, 2.775, 2.459, 2.599),
    ("M", 3.5, 0.6, 3.110, 3.222, 2.850, 3.010),
    ("M", 4, 0.7, 3.545, 3.663, 3.242, 3.422),
    ("M", 5, 0.8, 4.480, 4.605, 4.134, 4.334),
    ("M", 6, 1, 5.350, 5.500, 4.917, 5.153),
    ("M", 7, 1, 6.350, 6.500, 5.917, 6.153),
    ("M", 8, 1.25, 7.188, 7.348, 6.647, 6.912),
    ("M", 10, 1.5, 9.026, 9.206, 8.376, 8.676),
    ("M", 12, 1.75, 10.863, 11.063, 10.106, 10.441),
    ("M", 14, 2, 12.701, 12.913, 11.835, 12.210),
    ("M", 16, 2, 14.701, 14.913, 13.835, 14.210),
    ("M", 18, 2.5, 16.376, 16.600, 15.294, 15.744),
    ("M", 20, 2.5, 18.376, 18.600, 17.294, 17.744),
    ("M", 22, 2.5, 20.376, 20.600, 19.294, 19.744),
    ("M", 24, 3, 22.051, 22.316, 20.752, 21.252),
    ("M", 27, 3, 25.051, 25.316, 23.752, 24.252),
    ("M", 30, 3.5, 27.727, 28.007, 26.211, 26.771),
    ("M", 33, 3.5, 30.727, 31.007, 29.211, 29.771),
    ("M", 36, 4, 33.402, 33.702, 31.670, 32.270),
    ("M", 39, 4, 36.402, 36.702, 34.670, 35.270),
    ("M", 42, 4.5, 39.077, 39.392, 37.129, 37.799),
    ("M", 45, 4.5, 42.077, 42.392, 40.129, 40.799),
    ("M", 48, 5, 44.752, 45.087, 42.587, 43.297),
    ("M", 52, 5, 48.752, 49.087, 46.587, 47.297),
    ("M", 56, 5.5, 52.428, 52.783, 50.046, 50.796),
    ("M", 60, 5.5, 56.428, 56.783, 54.046, 54.796),
    ("M", 64, 6, 60.103, 60.478, 57.505, 58.305),
    ("MF", 8, 1, 7.350, 7.500, 6.917, 7.153),
    ("MF", 10, 0.75, 9.513, 9.645, 9.188, 9.378),
    ("MF", 10, 1.25, 9.188, 9.348, 8.647, 8.912),
    ("MF", 12, 1, 11.350, 11.510, 10.917, 11.153),
    ("MF", 12, 1.5, 11.026, 11.216, 10.376, 10.676),
    ("MF", 18, 2, 16.701, 16.913, 15.835, 16.210),
    ("MF", 20, 1, 19.350, 19.510, 18.917, 19.153),
    ("MF", 24, 2, 22.701, 22.925, 21.835, 22.210),
    ("MF", 30, 1.5, 29.026, 29.226, 28.376, 28.676),
    ("MF", 45, 3, 43.051, 43.316, 41.752, 42.252),
    ("MF", 48, 3, 46.051, 46.331, 44.752, 45.252),
    ("MF", 52, 4, 49.402, 49.717, 47.670, 48.270),
    ("MF", 64, 4, 61.402, 61.717, 59.670, 60.270),
]

# Vis 6g : standard, d, pas, d max, d min, d2 max, d2 min, d3 min (None : non publié dans les tables consultées).
VIS = [
    ("M", 1.6, 0.35, 1.581, 1.496, 1.354, 1.291, 1.075),
    ("M", 2, 0.4, 1.981, 1.886, 1.721, 1.654, 1.408),
    ("M", 2.5, 0.45, 2.480, 2.380, 2.188, 2.117, 1.840),
    ("M", 3, 0.5, 2.980, 2.874, 2.655, 2.580, 2.272),
    ("M", 3.5, 0.6, 3.479, 3.354, 3.089, 3.004, 2.634),
    ("M", 4, 0.7, 3.978, 3.838, 3.523, 3.433, 3.002),
    ("M", 5, 0.8, 4.976, 4.826, 4.456, 4.361, 3.868),
    ("M", 6, 1, 5.974, 5.794, 5.324, 5.212, 4.596),
    ("M", 8, 1.25, 7.972, 7.760, 7.160, 7.042, 6.272),
    ("M", 10, 1.5, 9.968, 9.732, 8.994, 8.862, 7.938),
    ("M", 12, 1.75, 11.966, 11.701, 10.829, 10.679, 9.601),
    ("M", 16, 2, 15.962, 15.682, 14.663, 14.503, 13.271),
    ("M", 18, 2.5, 17.958, 17.623, 16.334, 16.164, None),
    ("M", 20, 2.5, 19.958, 19.623, 18.334, 18.164, 16.624),
    ("M", 24, 3, 23.952, 23.577, 22.003, 21.803, 19.955),
    ("M", 30, 3.5, 29.947, 29.522, 27.674, 27.462, 25.306),
    ("M", 36, 4, 35.940, 35.465, 33.342, 33.118, 30.654),
    ("M", 42, 4.5, 41.937, 41.437, 39.014, 38.778, 36.006),
    ("M", 48, 5, 47.929, 47.399, 44.681, 44.431, 41.351),
    ("M", 56, 5.5, 55.925, 55.365, 52.353, 52.088, 48.700),
    ("M", 64, 6, 63.920, 63.320, 60.023, 59.743, None),
    ("MF", 10, 0.75, 9.978, 9.838, 9.491, 9.391, 8.929),
    ("MF", 12, 1.25, 11.972, 11.760, 11.160, 11.028, 10.258),
    ("MF", 18, 2, None, None, 16.663, 16.503, None),
    ("MF", 20, 1, 19.974, 19.794, 19.324, 19.206, 18.590),
    ("MF", 30, 1.5, 29.968, 29.732, 28.994, 28.844, 27.920),
    ("MF", 45, 3, None, None, 43.003, 42.803, None),
    ("MF", 48, 3, 47.952, 47.577, 46.003, 45.791, None),
    ("MF", 52, 4, 51.940, 51.465, 49.342, 49.106, None),
    ("MF", 64, 4, 63.940, 63.465, 61.342, 61.106, None),
]


def _tous():
    for s in ("M", "MF", "G"):
        for d in diametres(s):
            for p in pasDisponibles(s, d):
                yield s, d, p


@pytest.mark.parametrize("s, d, p, d2min, d2max, d1min, d1max", ECROUS)
def test_ecrou_6H(s, d, p, d2min, d2max, d1min, d1max):
    r = calculFiletage(s, d, p, "ecrou")
    assert r["flancs"] == {"min": d2min, "max": d2max}
    assert r["interieur"] == {"min": d1min, "max": d1max}
    assert r["exterieur"] == {"min": d, "max": None}


@pytest.mark.parametrize("s, d, p, dmax, dmin, d2max, d2min, d3min", VIS)
def test_vis_6g(s, d, p, dmax, dmin, d2max, d2min, d3min):
    r = calculFiletage(s, d, p, "vis")
    assert r["flancs"] == {"min": d2min, "max": d2max}
    if dmax is not None:
        assert r["exterieur"] == {"min": dmin, "max": dmax}
    if d3min is not None:
        assert r["interieur"]["min"] == d3min


def test_profil_M6():
    ecrou, vis = calculFiletage("M", 6), calculFiletage("M", 6, element="vis")
    assert (ecrou["designation"], ecrou["classe"], ecrou["percage"]) == ("M6 - 6H", "6H", 5.0)
    assert (ecrou["profondeurFilet"], ecrou["rayonFond"], ecrou["rayonFondMin"]) == (0.541, None, None)
    assert (vis["profondeurFilet"], vis["rayonFond"], vis["rayonFondMin"]) == (0.613, 0.144, 0.125)
    assert vis["base"]["interieur"] == 4.773
    assert vis["interieur"]["max"] == 4.891
    assert vis["percage"] is None
    assert ecrou["angleHelice"] == vis["angleHelice"] == pytest.approx(3.405, abs=0.001)


@pytest.mark.parametrize("d, p, attendu", [(8, 1, 7.0), (10, 1.25, 8.8), (12, 1.25, 10.8), (24, 2, 22.0),
                                           (56, 4, None), (20, 1, None)])
def test_percage_pas_fin(d, p, attendu):
    r = calculFiletage("MF", d, p)
    assert r["percage"] == attendu
    assert any("perçage" in x for x in r["remarques"]) == (attendu is None)


# G : taille, D2, TD2, D1, TD1, Td, Td2 classe A (tables Engineers Edge et RoyMech).
GAZ = [
    ("1/16", 7.142, 0.107, 6.561, 0.282, 0.214, 0.107),
    ("1/8", 9.147, 0.107, 8.566, 0.282, 0.214, 0.107),
    ("1/4", 12.301, 0.125, 11.445, 0.445, 0.250, 0.125),
    ("1/2", 19.793, 0.142, 18.631, 0.541, 0.284, 0.142),
    ("7/8", 29.039, 0.142, 27.877, 0.541, 0.284, 0.142),
    ("1", 31.770, 0.180, 30.291, 0.640, 0.360, 0.180),
    ("2", 58.135, 0.180, 56.656, 0.640, 0.360, 0.180),
    ("2 1/4", 64.231, 0.217, 62.752, 0.640, 0.434, 0.217),
    ("6", 162.351, 0.217, 160.872, 0.640, 0.434, 0.217),
]


@pytest.mark.parametrize("taille, d2, td2e, d1, td1, td, td2a", GAZ)
def test_gaz(taille, d2, td2e, d1, td1, td, td2a):
    ecrou = calculFiletage("G", taille)
    assert ecrou["flancs"] == {"min": d2, "max": round(d2 + td2e, 3)}
    assert ecrou["interieur"] == {"min": d1, "max": round(d1 + td1, 3)}
    d = ecrou["diametre"]
    for classe, t in (("A", td2a), ("B", 2 * td2a)):
        vis = calculFiletage("G", taille, element="vis", classe=classe)
        assert vis["flancs"] == {"min": round(d2 - t, 3), "max": d2}
        assert vis["exterieur"] == {"min": round(d - td, 3), "max": d}
        assert vis["interieur"] == {"min": None, "max": d1}


def test_gaz_G_demi():
    r = calculFiletage("G", "G 1/2", 1.814, "vis")
    assert (r["designation"], r["classe"], r["filetsParPouce"]) == ("G 1/2 A", "A", 14)
    assert (r["diametre"], r["profondeurFilet"], r["rayonFond"]) == (20.955, 1.162, 0.249)
    assert r["flancs"]["min"] == 19.651
    ecrou = calculFiletage("G", "1/2")
    assert (ecrou["designation"], ecrou["classe"], ecrou["percage"]) == ("G 1/2", None, 19.0)


@pytest.mark.parametrize("s, d, p", list(_tous()))
def test_toute_la_table_est_coherente(s, d, p):
    for element in ("ecrou", "vis"):
        for classe in classes(s, element) or [None]:
            r = calculFiletage(s, d, p, element, classe)
            for cle in ("exterieur", "flancs", "interieur"):
                mini, maxi = r[cle]["min"], r[cle]["max"]
                assert mini is None or maxi is None or mini < maxi
            assert r["interieur"]["max"] < r["flancs"]["max"] < r["exterieur"]["min"] + r["pas"]
            assert 0 < r["angleHelice"] < 6
            if r["percage"] is not None:  # un foret recoupé tombe dans la tolérance du diamètre intérieur
                assert r["interieur"]["min"] <= r["percage"] <= r["interieur"]["max"]


def test_diametres_de_base_gaz():
    k = chargerJson("filetages.json")["gaz"]["coefficients"]
    for d in diametres("G"):
        r = calculFiletage("G", d)
        h = k["h"] * 25.4 / r["filetsParPouce"]
        assert r["base"]["flancs"] == pytest.approx(r["diametre"] - h, abs=0.0016)
        assert r["base"]["interieur"] == pytest.approx(r["diametre"] - 2 * h, abs=0.0016)


def test_listes_deroulantes():
    assert [s["code"] for s in standards()] == ["M", "MF", "G"]
    assert diametres("M")[0] == 1.6 and diametres("M")[-1] == 64
    assert diametres("M") == sorted(diametres("M")) and diametres("MF") == sorted(set(diametres("MF")))
    assert pasDisponibles("MF", 10) == [0.75, 1, 1.25]
    assert pasDisponibles("G", "1") == [2.309]
    assert (classes("M", "ecrou"), classes("MF", "vis")) == (["6H"], ["6g"])
    assert (classes("G", "ecrou"), classes("G", "vis")) == ([], ["A", "B"])


@pytest.mark.parametrize("arguments", [
    ("X", 6), ("M", 6.5), ("M", "six"), ("M", 6, 0.75), ("MF", 10), ("MF", 10, "un"), ("G", "1 3/8"),
    ("G", "1/2", 2.309), ("M", 6, 1, "boulon"), ("M", 6, 1, "vis", "6H"), ("G", "1/2", None, "ecrou", "A"),
    ("G", "1/2", None, "vis", "C"),
])  # fmt: skip
def test_saisie_refusee(arguments):
    with pytest.raises(ErreurChaine):
        calculFiletage(*arguments)


def test_sources_datees():
    sources = chargerJson("filetages.json")["sources"]
    assert sources
    for s in sources:
        assert set(s) == {"titre", "editeur", "url", "consulte", "sert_a"}
        assert s["consulte"] in ("2026-11-30", "2026-12-01")
        assert s["url"] == "" or s["url"].startswith("http")
