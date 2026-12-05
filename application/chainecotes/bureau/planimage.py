"""Image du plan (mode « Libre ») : lecture avec garde-fous, empreinte SHA-256, cache local et recherche à l'ouverture.

Le fichier d'étude ne garde que {nom, largeur, hauteur, empreinte} (empreinte = SHA-256 hexadécimal des octets du fichier,
identique à celle du site). Les octets sont gardés dans `AppLocalDataLocation/plans/<empreinte>.<ext>` : les 5 plus récents
et ceux de l'étude ouverte.
"""

import hashlib
import os
import shutil
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtGui import QImage, QImageReader

from chainecotes.services import librecalc

MAX_COTE = 20000  # pixels par côté
MAX_GARDEES = 5
EXTENSIONS = ("png", "jpg", "jpeg", "bmp", "webp")


class ErreurPlan(ValueError):
    """Image refusée ou illisible : le message est destiné à l'utilisateur."""


def filtreFichiers() -> str:
    """Filtre de QFileDialog : formats demandés que Qt sait lire (webp seulement si le module est présent)."""
    connus = {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()}
    ext = [e for e in EXTENSIONS if e in connus] or ["png", "jpg"]
    return "Images (" + " ".join(f"*.{e}" for e in ext) + ")"


def dossierCache() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    return Path(base) / "plans"


def empreinteDe(chemin) -> str:
    """SHA-256 (hexadécimal) des octets du fichier."""
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def lireImage(chemin) -> tuple[QImage, dict]:
    """Charge l'image. Sortie : (image, {nom, largeur, hauteur, empreinte}). ErreurPlan si illisible ou trop grande."""
    chemin = str(chemin)
    if not os.path.isfile(chemin):
        raise ErreurPlan("Plan illisible : fichier introuvable.")
    lecteur = QImageReader(chemin)
    lecteur.setAutoTransform(True)
    taille = lecteur.size()
    if taille.isValid() and (taille.width() > MAX_COTE or taille.height() > MAX_COTE):
        raise ErreurPlan(f"Plan refusé : {taille.width()} × {taille.height()} px, {MAX_COTE} px au plus par côté.")
    image = lecteur.read()
    if image.isNull():
        raise ErreurPlan("Plan illisible : " + (lecteur.errorString() or "format non reconnu") + ".")
    if image.width() > MAX_COTE or image.height() > MAX_COTE:
        raise ErreurPlan(f"Plan refusé : {image.width()} × {image.height()} px, {MAX_COTE} px au plus par côté.")
    nom = Path(chemin).name[:80] or "plan"
    return image, {"nom": nom, "largeur": image.width(), "hauteur": image.height(), "empreinte": empreinteDe(chemin)}


def _chemin_cache(empreinte: str):
    d = dossierCache()
    return next((p for p in sorted(d.glob(empreinte + ".*"))), None) if d.is_dir() else None


def garder(chemin, empreinte: str, protegees=()) -> Path | None:
    """Copie le fichier dans le cache (sans effet s'il y est déjà, mais le rend « récent »), puis purge. None si impossible."""
    try:
        d = dossierCache()
        d.mkdir(parents=True, exist_ok=True)
        cible = _chemin_cache(empreinte)
        if cible is None:
            ext = Path(str(chemin)).suffix.lower().lstrip(".") or "img"
            cible = d / f"{empreinte}.{ext}"
            shutil.copyfile(chemin, cible)
        else:
            os.utime(cible)
        purger([empreinte, *protegees])
        return cible
    except OSError:
        return None


def purger(protegees=()) -> list[str]:
    """Supprime du cache tout sauf les 5 plus récents et les empreintes protégées. Sortie : empreintes supprimées."""
    d = dossierCache()
    if not d.is_dir():
        return []
    fichiers = {}
    for p in d.iterdir():
        if p.is_file():
            fichiers.setdefault(p.stem, []).append(p)
    entrees = [{"cle": k, "date": max(p.stat().st_mtime for p in ps)} for k, ps in fichiers.items()]
    out = librecalc.clesAPurger(entrees, list(protegees), MAX_GARDEES)
    for cle in out:
        for p in fichiers[cle]:
            try:
                p.unlink()
            except OSError:
                pass
    return out


def _image_si_empreinte(chemin, empreinte: str) -> QImage | None:
    try:
        if empreinteDe(chemin) != empreinte:
            return None
        image = QImageReader(str(chemin))
        image.setAutoTransform(True)
        im = image.read()
    except OSError:
        return None
    return None if im.isNull() else im


def retrouver(meta: dict, cheminEtude=None) -> QImage | None:
    """Image d'un plan lu : le cache, puis le fichier `nom` à côté du .json (empreinte vérifiée, alors mis en cache)."""
    if not isinstance(meta, dict) or not meta.get("empreinte"):
        return None
    emp = meta["empreinte"]
    c = _chemin_cache(emp)
    if c is not None:
        im = _image_si_empreinte(c, emp)
        if im is not None:
            os.utime(c)
            return im
    if cheminEtude and meta.get("nom"):
        voisin = Path(cheminEtude).parent / Path(str(meta["nom"])).name
        if voisin.is_file():
            im = _image_si_empreinte(voisin, emp)
            if im is not None:
                garder(voisin, emp)
                return im
    return None


def depuisFichier(chemin, meta: dict) -> QImage:
    """Fichier choisi à la main pour « Retrouver l'image » : ErreurPlan s'il n'a pas l'empreinte attendue."""
    im = _image_si_empreinte(chemin, meta["empreinte"]) if os.path.isfile(str(chemin)) else None
    if im is None:
        raise ErreurPlan("Ce fichier n'est pas l'image de ce plan (empreinte différente) ou il est illisible.")
    garder(chemin, meta["empreinte"])
    return im
