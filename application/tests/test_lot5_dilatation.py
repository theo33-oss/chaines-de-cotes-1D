"""Lot 5 : α saisi sur la courbe jeu = f(T), matériaux à courbe froide, note « courbe générique »."""

import pytest

from chainecotes.core.chaine import jeuSelonTemperature, solveurChaine
from chainecotes.core.materiaux import alphaMateriau
from chainecotes.services.calcul import calculerChaine


def _probleme(materiau, tservice=100.0, **maillon):
    m = {"nom": "A", "sens": "+", "cote": 100.0, "es": 0.05, "ei": -0.05, "materiau": materiau, **maillon}
    return {
        "condition": {"jmin": 59.0, "jmax": 61.0},
        "reglages": {"tref": 20.0, "modeT": "uniforme", "tservice": tservice},
        "maillons": [m, {**m, "nom": "B", "sens": "-", "cote": 40.0}],
    }


def test_courbe_jeu_temperature_suit_alpha_saisi():
    res = solveurChaine(_probleme("Acier C45", alpha=11.5))
    jeu = jeuSelonTemperature(res, [100.0, 200.0])
    assert jeu["nom"] == pytest.approx([60 * (1 + 11.5e-6 * 80), 60 * (1 + 11.5e-6 * 180)], abs=1e-9)


def test_courbe_jeu_temperature_suit_la_courbe_sans_alpha_saisi():
    res = solveurChaine(_probleme("Acier C45"))
    jeu = jeuSelonTemperature(res, [200.0])
    a = alphaMateriau("Acier C45", 200.0)["alpha"]
    assert jeu["nom"][0] == pytest.approx(60 * (1 + a * 180), abs=1e-9)


COURBES_FROIDES = [
    "PTFE", "Polyamide PA6", "PMMA", "PVC rigide", "Acier 9 % Ni", "Molybdène",
    "G-10CR (sens normal)", "G-10CR (sens chaîne)", "Cuivre-béryllium",
]  # fmt: skip


@pytest.mark.parametrize("nom", COURBES_FROIDES)
def test_courbe_froide_signalee_au_dessus_de_20(nom):
    r = alphaMateriau(nom, 300.0)
    assert r["horsDomaine"]
    assert "au-dessus de 20 °C" in r["motif"]
    assert not alphaMateriau(nom, 10.0)["horsDomaine"]


@pytest.mark.parametrize(
    "nom",
    ["PE-UHMW", "Polypropylène PP", "POM-C (acétal)", "PVDF", "Polyamide PA6", "PMMA", "PVC rigide", "PET-C",
     "Polycarbonate PC"],
)  # fmt: skip
def test_tmax_des_polymeres(nom):
    r = alphaMateriau(nom, 200.0)
    assert r["horsDomaine"]
    assert "T max d'emploi" in r["motif"]
    assert "T max d'emploi" not in alphaMateriau(nom, 50.0)["motif"]


def _notes(probleme):
    return [t for t in calculerChaine(probleme, monteCarlo=False)["avertissements"] if "courbe générique" in t]


def test_note_courbe_generique():
    notes = _notes(_probleme("Acier C45"))
    assert len(notes) == 1
    assert "12,47" in notes[0] and "11,00" in notes[0]


@pytest.mark.parametrize(
    "probleme",
    [
        _probleme("Acier C45", alpha=11.0),  # α saisi : la courbe ne sert pas
        _probleme("Acier C45", tservice=20.0),  # pas de dilatation
        _probleme("Aluminium 1050A"),  # courbe recalée
        _probleme("Acier S235 / S355"),  # écart de 4 %
    ],
)
def test_pas_de_note_courbe_generique(probleme):
    assert not _notes(probleme)


def test_alpha_en_cache_rend_une_copie():
    r = alphaMateriau("Acier C45", 300.0)
    attendu = dict(r)
    r["motif"], r["alpha"] = "modifié", 0.0
    assert alphaMateriau("Acier C45", 300) == attendu
