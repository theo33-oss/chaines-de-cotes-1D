"""Fabrique docs/chainecotes.zip : le calcul de l'application (sans Qt) que la page web charge dans le navigateur.

À relancer après toute modification de application/chainecotes/core, plots ou services, ou de application/data, ou de
la page (docs/*.js, style.css, pont.py). Il versionne aussi les adresses des scripts dans docs/index.html (?v=empreinte) :
GitHub Pages fait garder chaque fichier 10 minutes par le navigateur, et sans cela un visiteur récent recevrait de
nouveaux scripts avec d'anciens. Il pose enfin le numéro de build (affiché dans le pied de page, comparé à celui en
ligne) et le nom du cache du service worker (docs/sw.js, usage hors ligne).
Usage : python construire_web.py
"""

import base64
import hashlib
import io
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

racine = Path(__file__).resolve().parent
appli = racine / "application"
docs = racine / "docs"
sortie = docs / "chainecotes.zip"
EXCLUS = {"bureau", "__pycache__", "polices"}  # l'interface Qt, les caches et les polices du PDF
EXTENSIONS = {".py", ".json", ".j2"}  # .j2 : gabarit du dossier de validation
# le dossier de validation relit les valeurs MATLAB de référence des exemples (chemin relatif à application/)
SUPPLEMENTS = ("tests/golden/golden_exemples.json",)
DATE_FIXE = (2026, 1, 1, 0, 0, 0)  # même contenu → même zip, octet pour octet (pas de faux changement dans git)


# plotly allégé : la roue officielle (9,9 Mo) sans le JavaScript destiné à Jupyter, sa copie de plotly.js, express,
# figure_factory, matplotlylib, les jeux de données ni le détail des graphiques jamais tracés ; le site la déballe
# directement. Pour changer de version : les trois constantes, puis relancer ce script (il télécharge la roue).
PLOTLY = "6.9.0"
ROUE_PLOTLY = "https://files.pythonhosted.org/packages/24/18/d8544811ab076f876c4892b3714f5b0dad335e1dc33aef826df431b8325d/plotly-6.9.0-py3-none-any.whl"
SHA256_PLOTLY = "36bebe2f1bb13884774fe61689c329071446f6ce4a8927fb1f0d6fb24f581236"
# types de graphiques absents du modèle « plotly » (chargé par toute figure) et que plots/ ne trace pas (bar, scatter)
SANS_USAGE = (
    "box candlestick choroplethmap choroplethmapbox cone densitymap densitymapbox funnel funnelarea icicle image indicator "
    "isosurface ohlc parcats sankey scattersmith splom streamtube sunburst treemap violin volume waterfall"
).split()
RETIRES = (
    f"plotly-{PLOTLY}.data/", "plotly/labextension/", "plotly/package_data/widgetbundle.js", "plotly/package_data/plotly.min.js",
    "plotly/express/", "plotly/figure_factory/", "plotly/matplotlylib/", "plotly/package_data/datasets/",
    *(f"plotly/graph_objs/{t}/" for t in SANS_USAGE),
)
# dossier de validation : plotly relit plotly.min.js pour l'empreinte « integrity » du script du CDN ; calculée ici, une fois
HTML_AVANT = "        plotlyjs_content = get_plotlyjs()\n        sri_hash = _generate_sri_hash(plotlyjs_content)\n"
HTML_APRES = '        sri_hash = "{}"  # posée par construire_web.py : plotly.min.js est retiré du paquet\n'


def paquet_plotly() -> str:
    """Chemin (depuis docs/) du plotly allégé. Fabriqué seulement s'il manque : sinon rien n'est téléchargé."""
    recette = hashlib.sha1("|".join((SHA256_PLOTLY, *RETIRES, HTML_AVANT, HTML_APRES)).encode()).hexdigest()[:8]
    cible = docs / "paquets" / f"plotly-{PLOTLY}-{recette}.zip"  # un contenu différent a toujours un autre nom
    if not cible.exists():
        print(f"téléchargement de plotly {PLOTLY}…")
        with urllib.request.urlopen(ROUE_PLOTLY, timeout=120) as reponse:  # noqa: S310 : adresse fixe, https
            roue = reponse.read()
        if hashlib.sha256(roue).hexdigest() != SHA256_PLOTLY:
            raise SystemExit("plotly : le fichier téléchargé n'a pas l'empreinte attendue, rien n'est écrit")
        tampon = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(roue)) as source, zipfile.ZipFile(tampon, "w") as z:
            sri = "sha256-" + base64.b64encode(hashlib.sha256(source.read("plotly/package_data/plotly.min.js")).digest()).decode()
            for nom in sorted(source.namelist()):
                if nom.startswith(RETIRES):
                    continue
                contenu = source.read(nom)
                if nom == "plotly/io/_html.py":
                    texte = contenu.decode("utf-8")
                    if texte.count(HTML_AVANT) != 1:
                        raise SystemExit("plotly : plotly/io/_html.py a changé, adapter HTML_AVANT")
                    contenu = texte.replace(HTML_AVANT, HTML_APRES.format(sri)).encode("utf-8")
                z.writestr(zipfile.ZipInfo(nom, DATE_FIXE), contenu, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        cible.parent.mkdir(exist_ok=True)
        cible.write_bytes(tampon.getvalue())
    for ancien in cible.parent.glob("plotly-*.zip"):
        if ancien != cible:
            ancien.unlink()
    print(f"{cible.relative_to(racine)} : {cible.stat().st_size / 1024:.0f} Ko")
    return cible.relative_to(docs).as_posix()


def fichiers():
    for dossier in ("chainecotes", "data"):
        for f in sorted((appli / dossier).rglob("*")):
            if f.is_file() and not EXCLUS & set(f.relative_to(appli).parts) and f.suffix in EXTENSIONS:
                yield f
    for chemin in SUPPLEMENTS:
        yield appli / chemin


def contenu_actuel() -> list[tuple[str, bytes]] | None:
    """(nom, octets décompressés) du zip déjà là, ou None s'il manque ou est abîmé."""
    try:
        with zipfile.ZipFile(sortie) as z:
            return [(i.filename, z.read(i)) for i in z.infolist()]
    except (OSError, zipfile.BadZipFile):
        return None


entrees = [(f.relative_to(appli).as_posix(), f.read_bytes().replace(b"\r\n", b"\n")) for f in fichiers()]
# même contenu → on garde le zip tel quel : une autre version de zlib (Python 3.14+ sous Windows, autre image Linux
# de la CI) compresse autrement et changerait les octets, donc les empreintes, sans que rien n'ait changé
if contenu_actuel() != entrees:
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for nom, octets in entrees:
            info = zipfile.ZipInfo(nom, DATE_FIXE)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, octets)
print(f"{sortie.relative_to(racine)} : {sortie.stat().st_size / 1024:.0f} Ko")

shutil.copyfile(appli / "data" / "icone.svg", docs / "icone.svg")  # l'icône vient de l'application de bureau : une seule source
plotly = paquet_plotly()


def octets(chemin: str) -> bytes:
    """Contenu d'un fichier de docs/, fins de ligne normalisées (Windows : CRLF, git et CI Linux : LF) pour des empreintes identiques."""
    brut = (docs / chemin).read_bytes()
    return brut if chemin.endswith(".zip") else brut.replace(b"\r\n", b"\n")


def empreinte(chemin: str) -> str:
    return hashlib.sha1(octets(chemin)).hexdigest()[:8]


def ecrire_si_change(chemin: Path, ancien: str, nouveau: str) -> None:
    if nouveau != ancien:
        chemin.write_text(nouveau, encoding="utf-8", newline="")


# numéro de version : une seule source, chainecotes/__init__.py, recopiée dans le pied de page
version = re.search(r'__version__ = "([^"]+)"', (appli / "chainecotes" / "__init__.py").read_text(encoding="utf-8")).group(1)
print(f"version {version}")

# service worker : un nom de cache par version du site, les anciennes copies sont effacées
sw = docs / "sw.js"
texte_sw = open(sw, encoding="utf-8", newline="").read()
# numéro de build : change dès qu'un fichier du site change (le site affiche le sien et le compare à celui en ligne)
build = hashlib.sha1(
    b"".join(octets(f) for f in sorted(["chainecotes.zip", "app.js", "moteur.js", "style.css", "pont.py", *[f"js/{p.name}" for p in (docs / "js").glob("*.js")]]))
    + plotly.encode()  # son nom change avec son contenu
).hexdigest()[:8]
# le cache suit la même liste que le build ; version.txt : le site y lit le build en ligne sans retélécharger la page
ecrire_si_change(sw, texte_sw, re.sub(r'const VERSION = "[^"]*";', f'const VERSION = "chainecotes-{version}-{build}";', texte_sw))
numero = docs / "version.txt"
ecrire_si_change(numero, numero.read_text(encoding="utf-8") if numero.exists() else "", build + "\n")

index = docs / "index.html"
page = open(index, encoding="utf-8", newline="").read()


def versionner(m: re.Match) -> str:
    return f'{m.group(1)}="{m.group(2)}?v={empreinte(m.group(2))}"'


nouvelle = re.sub(r'(src|href)="((?:app\.js|style\.css|js/[a-z0-9]+\.js))(?:\?v=[0-9a-f]+)?"', versionner, page)
# le zip est lu par app.js : son empreinte est posée dans une balise <meta> que le script relit
nouvelle = re.sub(r'(<meta name="zip" content=")[^"]*(")', rf"\g<1>{empreinte('chainecotes.zip')}\g<2>", nouvelle)
nouvelle = re.sub(r'(<meta name="pont" content=")[^"]*(")', rf"\g<1>{empreinte('pont.py')}\g<2>", nouvelle)
# le moteur de calcul (moteur.js, lancé par app.js dans un fil à part) : même principe
nouvelle = re.sub(r'(<meta name="moteur" content=")[^"]*(")', rf"\g<1>{empreinte('moteur.js')}\g<2>", nouvelle)
nouvelle = re.sub(r'(<meta name="plotly" content=")[^"]*(")', rf"\g<1>{plotly}\g<2>", nouvelle)
nouvelle = re.sub(r'(<meta name="build" content=")[^"]*(")', rf"\g<1>{build}\g<2>", nouvelle)
nouvelle = re.sub(r'(<span id="version">)[^<]*(</span>)', rf"\g<1>{version}\g<2>", nouvelle)
ecrire_si_change(index, page, nouvelle)
# aperçu de l'étude de départ (première visite) ; hors du build : il en porte le numéro
sys.path.insert(0, str(appli / "tools"))
import apercu_depart  # noqa: E402

apercu_depart.mettreAJour(build)
print(f"index.html : {len(re.findall(r'[?]v=[0-9a-f]+', nouvelle))} adresses versionnées, build {build}")
