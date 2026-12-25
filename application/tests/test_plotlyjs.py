"""plotly.js basic du bureau : posé dans le dossier des figures seulement s'il convient (sans Qt ni plotly)."""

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
    """Le fichier du dépôt est accepté pour la version de plotly.js de plotly 7.1.0 (requirements.txt)."""
    assert poserPlotlyBasic(tmp_path, "4.1.1")
