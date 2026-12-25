"""plotly.js « basic » pour les figures du bureau : courbes, barres et secteurs, environ un quart du poids."""

import re
import shutil
from pathlib import Path

from chainecotes.core.donnees import DOSSIER_DONNEES

# paquet npm plotly.js-basic-dist-min, fichier plotly-basic.min.js, à la version du plotly.js de plotly (Python)
FICHIER_BASIC = DOSSIER_DONNEES / "plotly-basic.min.js"
_ENTETE = re.compile(rb"plotly\.js \(basic - minified\) v([0-9.]+)\s")


def poserPlotlyBasic(dossier: Path, version: str, source: Path = FICHIER_BASIC) -> bool:
    """Copie la version basic en plotly.min.js dans dossier, avant que plotly n'y écrive la version complète.

    Entrées : dossier des figures, version de plotly.js attendue, fichier source. Sortie : True si la copie est faite.
    Source absente, illisible ou d'une autre version, ou plotly.min.js déjà là : rien n'est changé.
    """
    cible = Path(dossier) / "plotly.min.js"
    try:
        if cible.exists():
            return False
        with open(source, "rb") as f:
            entete = _ENTETE.search(f.read(200))
        if entete is None or entete[1].decode() != version:
            return False
        shutil.copyfile(source, cible)
    except OSError:
        cible.unlink(missing_ok=True)  # copie incomplète : plotly écrira la sienne
        return False
    return True
