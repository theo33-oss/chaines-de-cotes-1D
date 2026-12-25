"""plotly.js basic du bureau : posé dans le dossier des figures seulement s'il convient (sans Qt ni plotly)."""

import pytest

from chainecotes.bureau.plotlyjs import poserPlotlyBasic


def test_pose_plotly_basic(tmp_path):
    source = tmp_path / "plotly-basic.min.js"
    dossier = tmp_path / "figures"
    dossier.mkdir()
    cible = dossier / "plotly.min.js"
    assert not poserPlotlyBasic(dossier, "4.1.1", source) and not cible.exists()  # fichier absent
    source.write_bytes(b"/**\n* plotly.js (basic - minified) v4.1.1\n*/\n")
    assert not poserPlotlyBasic(dossier, "3.0.1", source) and not cible.exists()  # autre version
    assert poserPlotlyBasic(dossier, "4.1.1", source) and cible.read_bytes() == source.read_bytes()
    assert not poserPlotlyBasic(dossier, "4.1.1", source)  # déjà là


def test_fichier_livre(tmp_path):
    """Le fichier du dépôt suit le plotly installé (requirements.lock) : sinon le gain serait perdu sans rien dire."""
    offline = pytest.importorskip("plotly.offline")
    assert poserPlotlyBasic(tmp_path, offline.get_plotlyjs_version())
