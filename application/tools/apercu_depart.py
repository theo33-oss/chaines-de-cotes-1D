"""Aperçu de l'étude de départ (docs/depart.json), affiché à la première visite avant que Python soit prêt.

Appelé par construire_web.py. Le calcul n'est refait que si ses entrées changent (chainecotes.zip, pont.py, plotly,
texte de l'étude) : sinon seul le numéro d'édition est reposé, sans numpy ni plotly (contrôle de la CI). Le refaire
demande numpy : cet interpréteur s'il l'a, sinon « py -3 ». plotly est celui que charge le site (docs/paquets).
La page (docs/js/chaine.js) ne montre cet aperçu que si l'édition, l'échelle et le texte sont exactement les siens.
"""

import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import types
import zipfile
from pathlib import Path

racine = Path(__file__).resolve().parents[2]
docs = racine / "docs"
DEPART = docs / "depart.json"
# réglages lus dans la page à l'ouverture, sur l'étude de départ (docs/index.html)
REGLAGES = {"kSigma": 3, "tref": 20, "tservice": 20, "modeT": "uniforme", "decentrage": 0, "tolGenerale": ""}


def texteDepart() -> str:
    """Texte que la page envoie au calcul pour CAS_DE_BASE (docs/js/chaine.js), comme JSON.stringify l'écrit."""
    script = (docs / "js" / "chaine.js").read_text(encoding="utf-8")
    brut = re.search(r"const CAS_DE_BASE = (\{.*?\n  \});", script, re.S).group(1)
    brut = re.sub(r"([{,]\s*)([A-Za-z_]\w*):", r'\1"\2":', brut)  # objet JavaScript → JSON
    cas = json.loads(re.sub(r",(\s*[\]}])", r"\1", brut))
    maillons = [
        {"nom": m["nom"], "sens": m["sens"], "loi": "normale", "iso": "", "cote": m["cote"], "es": m["es"], "ei": m["ei"],
         "image": "", "imageAngle": ""}
        for m in cas["maillons"]
    ]
    probleme = {"condition": cas["condition"], "reglages": REGLAGES, "maillons": maillons}
    return json.dumps(probleme, ensure_ascii=False, separators=(",", ":"))


def _plotly() -> Path:
    return next((docs / "paquets").glob("plotly-*.zip"))


def empreinteCalcul(texte: str) -> str:
    """Change dès qu'une entrée du calcul de l'aperçu change."""
    h = hashlib.sha1((docs / "chainecotes.zip").read_bytes())
    h.update((docs / "pont.py").read_bytes().replace(b"\r\n", b"\n"))
    h.update(_plotly().name.encode())
    h.update(texte.encode())
    return h.hexdigest()[:8]


def calculer(texte: str) -> str:
    """Réponse de pont.apercu (échelle respectée), calculée dans un Python à part. RuntimeError si impossible."""
    if importlib.util.find_spec("numpy"):
        interpreteur = [sys.executable]
    elif shutil.which("py"):
        interpreteur = ["py", "-3"]
    else:
        raise RuntimeError("No module named 'numpy'")
    r = subprocess.run([*interpreteur, str(Path(__file__).resolve())], input=texte.encode(), capture_output=True, timeout=180)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace")[-2000:])
    return r.stdout.decode()


def mettreAJour(edition: str) -> None:
    texte = texteDepart()
    calcul = empreinteCalcul(texte)
    try:
        ancien = json.loads(DEPART.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        ancien = {}
    reponse = ancien.get("reponse") if ancien.get("calcul") == calcul else None
    if reponse is None:
        try:
            reponse = calculer(texte)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as e:
            # l'ancien fichier garde son ancienne édition : la page l'ignore, et test_apercu_depart.py le signale
            print(f"docs/depart.json NON mis à jour (il faut numpy, ex. « py -3 construire_web.py ») : {e}")
            return
    contenu = json.dumps({"edition": edition, "calcul": calcul, "echelle": True, "texte": texte, "reponse": reponse},
                         ensure_ascii=False) + "\n"
    if not DEPART.exists() or DEPART.read_bytes().replace(b"\r\n", b"\n") != contenu.encode():
        DEPART.write_text(contenu, encoding="utf-8", newline="\n")
    print(f"docs/depart.json : {DEPART.stat().st_size / 1024:.0f} Ko")


def _sansNarwhals() -> None:
    """plotly importe narwhals, qui ne lui sert ici qu'à laisser passer les listes : ce remplaçant suffit s'il manque."""
    v1 = types.ModuleType("narwhals.stable.v1")
    v1.from_native = lambda v, *a, **k: v
    v1.Series = type("Series", (), {})
    v1.DataFrame = type("DataFrame", (), {})
    stable = types.ModuleType("narwhals.stable")
    stable.v1 = v1
    narwhals = types.ModuleType("narwhals")
    narwhals.stable = stable
    sys.modules.update({"narwhals": narwhals, "narwhals.stable": stable, "narwhals.stable.v1": v1})


if __name__ == "__main__":  # texte de l'étude sur l'entrée, réponse du calcul sur la sortie
    texte = sys.stdin.buffer.read().decode()
    with tempfile.TemporaryDirectory() as dossier:
        with zipfile.ZipFile(_plotly()) as z:
            z.extractall(dossier)
        sys.path[:0] = [dossier, str(racine / "application"), str(docs)]
        sys.modules["pandas"] = None  # comme sur le site au démarrage
        if importlib.util.find_spec("narwhals") is None:
            _sansNarwhals()
        import pont

        sys.stdout.buffer.write(pont.apercu(texte, True).encode())
