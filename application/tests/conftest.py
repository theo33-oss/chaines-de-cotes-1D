"""Réglages communs : aucune boîte de dialogue ne doit bloquer un test."""

import pytest
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: F401 : à importer avant QApplication

import main as application


@pytest.fixture(autouse=True)
def _sansConfirmation(monkeypatch):
    """Étude modifiée remplacée ou fenêtre fermée : on répond « Ne pas enregistrer » à la place de l'utilisateur."""
    monkeypatch.setattr(application, "_demander", lambda parent: "abandonner")
    monkeypatch.setattr(application, "_demanderDeverrouiller", lambda parent: True)


def pytest_sessionfinish(session):
    """Détruit les fenêtres restantes tant que la boucle Qt existe : sinon, sans écran, Python plante en quittant."""
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    qt = QApplication.instance()
    if qt is None:
        return
    for fenetre in QApplication.topLevelWidgets():
        fenetre.hide()
        fenetre.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    qt.processEvents()
