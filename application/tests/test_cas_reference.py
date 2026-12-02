"""Cas de référence (data/cas_reference.json) : le solveur retrouve les valeurs calculées à la main."""

from chainecotes.services.cas_reference import listeCas, verifierCas

CHAMPS = {"id", "titre", "probleme", "attendu", "tolerance", "source", "calcul"}


def test_structure_des_cas():
    cas = listeCas()
    assert 12 <= len(cas) <= 14
    identifiants = [c["id"] for c in cas]
    assert len(set(identifiants)) == len(identifiants)
    for c in cas:
        assert CHAMPS <= set(c), c["id"]
        assert c["attendu"] and c["calcul"].strip() and c["source"].strip(), c["id"]
        assert not any("matlab" in str(c[k]).lower() or "golden" in str(c[k]).lower() for k in ("source", "calcul"))


def test_cas_reference_concordent():
    resultats = verifierCas()
    assert len(resultats) == len(listeCas())
    for r in resultats:
        assert r["ok"], (r["id"], r.get("erreur"), [k for k in r["cles"] if not k["ok"]])


def test_un_ecart_est_detecte(monkeypatch):
    """Une valeur attendue fausse fait échouer la vérification (la tolérance n'est pas trop large)."""
    from chainecotes.services import cas_reference

    vrais = cas_reference.listeCas()
    faux = [dict(c, attendu={**c["attendu"], "CF_nom": 99.0}) if "CF_nom" in c["attendu"] else c for c in vrais]
    monkeypatch.setattr(cas_reference, "listeCas", lambda: faux)
    resultats = cas_reference.verifierCas()
    assert any(not r["ok"] for r in resultats)
    assert all(r["ok"] for r, c in zip(resultats, vrais) if "CF_nom" not in c["attendu"])

