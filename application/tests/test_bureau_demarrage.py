"""Démarrage : « import main » ne charge pas les bibliothèques des exports ni pandas."""

import subprocess
import sys
from pathlib import Path

LOURDS = ("pandas", "fpdf", "docx", "openpyxl", "jinja2")


def test_import_main_reste_leger():
    code = f"import sys, main; print(*[m for m in {LOURDS!r} if m in sys.modules])"
    r = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1],
                       capture_output=True, text=True, timeout=120)  # fmt: skip
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == ""


def test_pandas_charge_au_premier_usage():
    from chainecotes.bureau.paresseux import pd

    assert pd.DataFrame({"a": [1]}).shape == (1, 1)
