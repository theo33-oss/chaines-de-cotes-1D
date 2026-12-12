"""Site : build en ligne (version.txt), usage hors ligne (docs/sw.js sous Node) et plotly allégé (docs/paquets/)."""

import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[2] / "docs"
PAGE = (DOCS / "index.html").read_text(encoding="utf-8")


def meta(nom: str) -> str:
    return re.search(rf'<meta name="{nom}" content="([^"]*)"', PAGE).group(1)


def test_version_txt_et_nom_du_cache_suivent_le_build():
    assert (DOCS / "version.txt").read_text(encoding="utf-8").strip() == meta("build")
    assert re.search(r'const VERSION = "chainecotes-[^"]*-' + meta("build") + '";', (DOCS / "sw.js").read_text(encoding="utf-8"))


# faux navigateur : caches en mémoire, réseau qu'on peut couper
FAUX = r"""
const gestionnaires = {}, stockage = new Map(), demandes = [];
const clef = (r) => (typeof r === "string" ? r : r.url);
const sansRequete = (u) => u.split("?")[0];
class Cache {
  constructor() { this.m = new Map(); }
  async match(r, o) {
    const u = clef(r);
    const k = o && o.ignoreSearch ? [...this.m.keys()].find((x) => sansRequete(x) === sansRequete(u)) : u;
    return this.m.has(k) ? this.m.get(k).clone() : undefined;
  }
  async put(r, rep) { this.m.set(clef(r), rep); }
  async keys() { return [...this.m.keys()].map((url) => ({ url })); }
  async delete(r) { return this.m.delete(clef(r)); }
}
globalThis.caches = {
  async open(n) { if (!stockage.has(n)) stockage.set(n, new Cache()); return stockage.get(n); },
  async keys() { return [...stockage.keys()]; },
  async delete(n) { return stockage.delete(n); },
};
globalThis.self = { addEventListener: (n, f) => { gestionnaires[n] = f; }, registration: { scope: "https://x.test/site/" }, skipWaiting() {}, clients: { async claim() {} } };
let horsLigne = false, page = '<meta name="build" content="aaaaaaaa">';
globalThis.fetch = async (r) => {
  if (horsLigne) throw new TypeError("hors ligne");
  demandes.push(clef(r));
  return new Response(clef(r) === "https://x.test/site/" ? page : "contenu de " + clef(r));
};
async function emettre(nom, evenement) {
  let attente;
  gestionnaires[nom]({ ...evenement, waitUntil: (p) => { attente = p; }, respondWith: (p) => { attente = p; } });
  return attente;
}
const lire = async (url) => (await emettre("fetch", { request: { method: "GET", url } })).text();
const precache = (adresses, build) => emettre("message", { data: { type: "precache", page: "https://x.test/site/", build, adresses } });
"""


def node(scenario: str) -> dict:
    sw = (DOCS / "sw.js").read_text(encoding="utf-8")
    code = FAUX + sw + "\n(async () => {" + scenario + "})().catch((e) => { console.error(e); process.exit(1); });"
    r = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node absent")
def test_service_worker_precache_et_hors_ligne():
    r = node("""
      const base = "https://x.test/site/";
      const liste = [base, base + "app.js?v=11111111", base + "chainecotes.zip?v=22222222", base + "paquets/plotly-neuf.zip",
        "https://cdn.jsdelivr.net/pyodide/pyodide.asm.wasm", "https://ailleurs.test/x.js"];
      await (await caches.open("chainecotes-cdn")).put(base + "paquets/plotly-vieux.zip", new Response("v"));
      await (await caches.open("chainecotes-vieux")).put(base, new Response("v"));
      await (await caches.open("autre-projet")).put(base, new Response("v"));
      await (await caches.open("chainecotes-pyc")).put(base + "pyc?1", new Response("v"));
      await emettre("activate", {});
      await precache(liste, "aaaaaaaa");
      const premiers = demandes.length;
      await precache(liste, "aaaaaaaa");
      horsLigne = true;
      const lus = [];
      for (const u of liste.slice(0, 5)) lus.push(await lire(u));
      lus.push(await lire(base + "?maj=123"));
      console.log(JSON.stringify({ premiers, redemandes: demandes.length - premiers, lus: lus.length,
        noms: (await caches.keys()).sort(), cdn: (await (await caches.open("chainecotes-cdn")).keys()).map((q) => q.url).sort(),
        ailleurs: demandes.includes("https://ailleurs.test/x.js") }));
    """)
    assert r["premiers"] == 5 and r["redemandes"] == 0 and r["lus"] == 6 and not r["ailleurs"]
    assert "chainecotes-vieux" not in r["noms"] and {"autre-projet", "chainecotes-pyc"} <= set(r["noms"])
    assert r["cdn"] == ["https://cdn.jsdelivr.net/pyodide/pyodide.asm.wasm", "https://x.test/site/paquets/plotly-neuf.zip"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node absent")
def test_service_worker_ne_garde_pas_une_page_plus_recente_que_ses_scripts():
    r = node("""
      page = '<meta name="build" content="bbbbbbbb">';
      await precache(["https://x.test/site/"], "aaaaaaaa");
      horsLigne = true;
      let erreur = false;
      try { await lire("https://x.test/site/"); } catch (e) { erreur = true; }
      console.log(JSON.stringify({ erreur }));
    """)
    assert r["erreur"]


def test_plotly_allege_trace_les_figures(tmp_path):
    with zipfile.ZipFile(DOCS / meta("plotly")) as z:
        noms = z.namelist()
        assert not [n for n in noms if n.startswith(("plotly/express/", "plotly/figure_factory/", "plotly/matplotlylib/"))]
        z.extractall(tmp_path)
    code = f"""
import sys; sys.path[:0] = [{str(tmp_path)!r}, {str(DOCS.parent / "application")!r}]
import plotly, plotly.graph_objects as go
from plotly.subplots import make_subplots
assert plotly.__file__.startswith({str(tmp_path)!r})
f = make_subplots(rows=1, cols=2)
f.add_trace(go.Scatter(x=[1], y=[2], marker=dict(color="red"), error_x=dict(array=[1])), row=1, col=1)
f.add_trace(go.Bar(x=[1], y=[2]), row=1, col=2)
f.add_vline(x=1); f.add_annotation(text="a", x=1, y=1)
assert "sha256-" in f.to_html(full_html=False, include_plotlyjs="cdn")
f.to_json()
"""
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr
