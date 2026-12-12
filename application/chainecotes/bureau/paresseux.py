"""Imports différés : la bibliothèque n'est chargée qu'au premier usage, pour que la fenêtre s'ouvre plus vite."""


class _Pandas:
    """Se lit comme « import pandas as pd » : pandas est chargé au premier tableau construit."""

    def __getattr__(self, nom: str):
        import pandas  # un import écrit en clair : PyInstaller le voit et embarque pandas

        return getattr(pandas, nom)


pd = _Pandas()
