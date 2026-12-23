"""Chaque nom global lu par le code est défini ou importé : un import oublié n'apparaît sinon qu'à l'exécution."""

import builtins
import symtable
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
IMPLICITES = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__spec__", "__package__", "__path__"}


def _tables(table):
    yield table
    for enfant in table.get_children():
        yield from _tables(enfant)


def _noms_inconnus(fichier: Path) -> set[str]:
    haut = symtable.symtable(fichier.read_text(encoding="utf-8"), str(fichier), "exec")
    definis = {s.get_name() for s in haut.get_symbols() if s.is_assigned() or s.is_imported() or s.is_namespace()}
    # les « global x » affectés dans une fonction définissent aussi le nom
    definis |= {s.get_name() for t in _tables(haut) for s in t.get_symbols() if s.is_declared_global() and s.is_assigned()}
    lus = {s.get_name() for t in _tables(haut) for s in t.get_symbols() if s.is_referenced() and (s.is_global() or t is haut)}
    return lus - definis - IMPLICITES


def test_aucun_nom_oublie():
    fichiers = [RACINE / "main.py", *sorted((RACINE / "chainecotes").rglob("*.py"))]
    oublis = {str(f.relative_to(RACINE)): sorted(n) for f in fichiers if (n := _noms_inconnus(f))}
    assert not oublis, oublis
