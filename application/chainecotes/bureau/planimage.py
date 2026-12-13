"""Image du plan (mode « Libre ») : lecture avec garde-fous, empreinte SHA-256, cache local et recherche à l'ouverture.

Le fichier d'étude ne garde que {nom, largeur, hauteur, empreinte} (empreinte = SHA-256 hexadécimal des octets gardés).
Comme le site, une image de plus de 2000 px ou de 2 Mo est réduite et réencodée avant d'être gardée : mêmes dimensions que
sur le site, donc mêmes coordonnées. Une image dans les limites garde ses octets d'origine, donc la même empreinte que sur
le site ; réencodée, son empreinte diffère (les encodeurs de Qt et du navigateur ne sont pas les mêmes). Les octets sont gardés dans `AppLocalDataLocation/plans/<empreinte>.<ext>` : les 5 plus récents
et ceux de l'étude ouverte.
"""

import hashlib
import math
import os
import shutil
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QStandardPaths, Qt
from PySide6.QtGui import QImage, QImageReader, QPainter

from chainecotes.services import librecalc

MAX_COTE = 20000  # pixels par côté (fichier importé)
MAX_COTE_PX = 2000  # image gardée : grand côté au plus, comme docs/js/libre.js
MAX_OCTETS = 2 * 1024 * 1024  # image gardée : 2 Mo au plus, comme le site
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


def _encoder(image: QImage, format: str, qualite: int = -1) -> bytes:
    tableau = QByteArray()
    tampon = QBuffer(tableau)
    tampon.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(tampon, format, qualite):
        raise ErreurPlan("Plan illisible : réduction impossible.")
    return bytes(tableau.data())


def _reduire(image: QImage, source: str, poids: int) -> tuple[QImage, bytes, str] | None:
    """Règle du site. None : l'image est gardée telle quelle. Sinon (image réduite, octets réencodés, extension)."""
    maxi = max(image.width(), image.height())
    if maxi <= MAX_COTE_PX and poids <= MAX_OCTETS:
        return None
    f = min(1.0, MAX_COTE_PX / maxi)
    largeur, hauteur = (max(1, math.floor(c * f + 0.5)) for c in (image.width(), image.height()))  # Math.round du JS
    petite = image.scaled(largeur, hauteur, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    jpeg = source == "jpeg"
    octets = _encoder(petite, "JPEG", 90) if jpeg else _encoder(petite, "PNG")
    if len(octets) > MAX_OCTETS and not jpeg:  # PNG encore trop lourd : JPEG sur fond blanc
        fond = QImage(petite.size(), QImage.Format.Format_RGB32)
        fond.fill(Qt.GlobalColor.white)
        peintre = QPainter(fond)
        peintre.drawImage(0, 0, petite)
        peintre.end()
        petite, jpeg = fond, True
        octets = _encoder(petite, "JPEG", 85)
    if len(octets) > MAX_OCTETS:
        raise ErreurPlan("Plan refusé : encore plus de 2 Mo après réduction à 2000 px.")
    finale = QImage.fromData(octets)  # ce qui sera relu du cache
    return finale, octets, "jpg" if jpeg else "png"


def _charger(chemin: str) -> tuple[QImage, str]:
    """Image du fichier (orientation EXIF appliquée) et son format. ErreurPlan si illisible ou trop grande."""
    if not os.path.isfile(chemin):
        raise ErreurPlan("Plan illisible : fichier introuvable.")
    lecteur = QImageReader(chemin)
    lecteur.setAutoTransform(True)
    taille = lecteur.size()
    if taille.isValid() and (taille.width() > MAX_COTE or taille.height() > MAX_COTE):
        raise ErreurPlan(f"Plan refusé : {taille.width()} × {taille.height()} px, {MAX_COTE} px au plus par côté.")
    source = bytes(lecteur.format()).decode()
    image = lecteur.read()
    if image.isNull():
        raise ErreurPlan("Plan illisible : " + (lecteur.errorString() or "format non reconnu") + ".")
    if image.width() > MAX_COTE or image.height() > MAX_COTE:
        raise ErreurPlan(f"Plan refusé : {image.width()} × {image.height()} px, {MAX_COTE} px au plus par côté.")
    return image, source


def lireImage(chemin) -> tuple[QImage, dict]:
    """Charge l'image, réduite comme sur le site. Sortie : (image, {nom, largeur, hauteur, empreinte}) ; ErreurPlan si refusée."""
    chemin = str(chemin)
    image, source = _charger(chemin)
    reduite = _reduire(image, source, os.path.getsize(chemin))
    if reduite:
        image, octets = reduite[0], reduite[1]
        empreinte = hashlib.sha256(octets).hexdigest()
    else:
        empreinte = empreinteDe(chemin)
    nom = Path(chemin).name[:80] or "plan"
    return image, {"nom": nom, "largeur": image.width(), "hauteur": image.height(), "empreinte": empreinte}


def _correspond(chemin, empreinte: str) -> tuple[QImage, bytes | None, str] | None:
    """Le fichier est-il cette image : octets identiques (octets None), ou original dont la réduction les redonne ?"""
    try:
        identique = empreinteDe(chemin) == empreinte
        image, source = _charger(str(chemin))
        if identique:
            return image, None, Path(str(chemin)).suffix.lower().lstrip(".") or "img"
        reduite = _reduire(image, source, os.path.getsize(chemin))
    except (OSError, ErreurPlan):
        return None
    return reduite if reduite and hashlib.sha256(reduite[1]).hexdigest() == empreinte else None


def _chemin_cache(empreinte: str):
    d = dossierCache()
    return next((p for p in sorted(d.glob(empreinte + ".*"))), None) if d.is_dir() else None


def garder(chemin, empreinte: str, protegees=()) -> Path | None:
    """Met dans le cache le fichier, ou sa réduction si c'est elle qui porte cette empreinte (sans effet s'il y est déjà, mais le rend « récent »), puis purge. None si impossible."""
    try:
        d = dossierCache()
        d.mkdir(parents=True, exist_ok=True)
        cible = _chemin_cache(empreinte)
        if cible is None:
            trouve = _correspond(chemin, empreinte)
            if trouve is None:
                return None
            _, octets, ext = trouve
            cible = d / f"{empreinte}.{ext}"
            if octets is None:
                shutil.copyfile(chemin, cible)
            else:
                cible.write_bytes(octets)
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
    trouve = _correspond(chemin, empreinte)
    return trouve[0] if trouve else None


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
