// Moteur de calcul du site (fil « module » : Pyodide refuse les fils classiques) : Pyodide et pont.py, dans un fil à part (Web Worker). La page ne se fige jamais pendant
// le chargement ou un calcul : elle envoie une demande (fonction du pont et ses arguments) et reçoit la réponse.
// Messages reçus : { id, type, ... } ; réponse : { id, valeur } ou { id, erreur: { nom, message } }.
// Messages envoyés sans id : { etat: pas } (avancement du chargement).

let pyodide = null;
let pont = null;
let signalerPret, signalerEchec;
const pret = new Promise((ok, ko) => { signalerPret = ok; signalerEchec = ko; });
pret.catch(() => {}); // l'échec est envoyé à la page par « demarrer », et chaque demande en attente le reçoit

// pyodide.js est lu avec son empreinte « integrity » (importScripts ne la vérifie pas), puis exécuté.
async function chargerPyodideJs(adresse, integrity) {
  let texte;
  try {
    const r = await fetch(adresse, { integrity, mode: "cors", credentials: "omit" });
    if (!r.ok) throw new Error(`réponse ${r.status}`);
    texte = await r.text();
  } catch (e) { // même message qu'avant le passage au fil à part
    throw new Error("pyodide n'a pas pu être chargé (connexion ou bloqueur de contenu)");
  }
  (0, eval)(texte + "\n//# sourceURL=" + adresse); // portée globale : définit loadPyodide
}

const lire = (r, quoi) => { if (!r.ok) throw new Error(`${quoi} : réponse ${r.status}`); return r; }; // une page d'erreur n'est pas un zip

// Python compilé (.pyc) gardé par ce navigateur : Pyodide n'en écrit pas, et recompiler plotly et le calcul coûte environ 1,5 s
// à chaque visite. La clé change avec Pyodide, le calcul, pont.py ou plotly. Facultatif : sans cache, Python compile comme avant.
const CACHE_PYC = "chainecotes-pyc";
const COMPILER = `
import asyncio, io, py_compile, sys, zipfile
async def compiler():
    tampon = io.BytesIO()
    fichiers = sorted({f for m in list(sys.modules.values()) if (f := getattr(m, "__file__", None)) and f.endswith(".py") and (f.startswith("/app/") or "site-packages" in f)})
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for i, f in enumerate(fichiers):
            c = py_compile.compile(f, doraise=True, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
            z.write(c, c.lstrip("/"))
            if i % 10 == 9:
                await asyncio.sleep(0)  # un calcul demandé entre-temps passe sans attendre la fin
    return tampon.getvalue()
await compiler()
`;

async function garderPyc(cle) {
  const cache = await caches.open(CACHE_PYC);
  const globales = pyodide.toPy({});
  const resultat = await pyodide.runPythonAsync(COMPILER, { globals: globales });
  const octets = resultat.toJs();
  resultat.destroy();
  globales.destroy();
  for (const ancien of await cache.keys()) await cache.delete(ancien);
  await cache.put(cle, new Response(octets));
}

async function demarrer({ pyodideJs, indexURL, paquets, zip, textePont, plotly }) {
  const mesures = {};
  const chrono = async (nom, travail) => { const t = performance.now(); try { return await travail(); } finally { mesures[nom] = Math.round(performance.now() - t); } };
  // les téléchargements partent tout de suite, en parallèle du moteur Python ; ils sont lus plus tard, déjà arrivés
  const archiveZip = fetch(zip).then((r) => lire(r, "chainecotes.zip").arrayBuffer());
  const textePy = fetch(textePont).then((r) => lire(r, "pont.py").text());
  const archivePlotly = fetch(plotly).then((r) => lire(r, "plotly").arrayBuffer());
  for (const p of [archiveZip, textePy, archivePlotly]) p.catch(() => {}); // l'erreur est traitée à l'attente, plus bas
  const clePyc = new URL("pyc?" + encodeURIComponent([pyodideJs.adresse, zip, textePont, plotly].join(" ")), self.location.href).href;
  const pyc = (async () => (await (await caches.open(CACHE_PYC)).match(clePyc))?.arrayBuffer())().catch(() => undefined);
  let compile = false;
  try {
    pyodide = await chrono("python", async () => {
      await chargerPyodideJs(pyodideJs.adresse, pyodideJs.integrity);
      return loadPyodide({ indexURL, packages: paquets });
    });
    postMessage({ etat: 2 });
    await chrono("plotly", async () => {
      const dossier = pyodide.runPython("import site; site.getsitepackages()[0]");
      pyodide.unpackArchive(await archivePlotly, "zip", { extractDir: dossier });
      pyodide.runPython("import importlib; importlib.invalidate_caches()");
    });
    postMessage({ etat: 3 });
    await chrono("chainecotes", async () => {
      pyodide.unpackArchive(await archiveZip, "zip", { extractDir: "/app" });
      pyodide.FS.writeFile("/app/pont.py", await textePy);
      pyodide.runPython("import sys; sys.path.insert(0, '/app')");
      const gardes = await pyc;
      if (gardes) pyodide.unpackArchive(gardes, "zip", { extractDir: "/" });
      compile = !gardes;
      pont = pyodide.pyimport("pont");
    });
  } catch (e) {
    try { await caches.delete(CACHE_PYC); } catch (x) { /* pas de cache */ } // « Réessayer » repart sans .pyc gardés
    signalerEchec(e);
    throw e;
  }
  signalerPret();
  // première visite : compilé après le premier aperçu, sans retarder l'affichage
  if (compile) setTimeout(() => garderPyc(clePyc).catch((e) => console.warn("Python compilé non gardé :", e)), 4000);
  // ce que le fil a téléchargé (Pyodide, ses paquets, le calcul) : la page le fait garder pour le hors ligne
  return { mesures, adresses: performance.getEntriesByType("resource").map((r) => r.name) };
}

// Valeur Python → valeur transmissible (les fonctions du pont rendent du texte ; un objet Python est converti puis libéré).
function versJs(v) {
  if (v && typeof v.toJs === "function") {
    const j = v.toJs({ dict_converter: Object.fromEntries });
    v.destroy();
    return j;
  }
  return v;
}

const installes = new Map();

async function traiter(d) {
  switch (d.type) {
    case "demarrer": return demarrer(d);
    case "appel": { // fonction du pont : exécutée d'un bloc, donc les demandes passent dans l'ordre d'arrivée
      await pret;
      const f = pont[d.nom];
      if (typeof f !== "function") throw new Error(`pont.${d.nom} n'existe pas`);
      return versJs(f(...d.args));
    }
    case "paquets": await pret; await pyodide.loadPackage(d.noms); return true;
    case "pip": // paquet Python pur pris sur PyPI à la première utilisation (micropip n'est pas chargé au démarrage)
      await pret;
      if (!installes.has(d.nom)) {
        installes.set(d.nom, (async () => { await pyodide.loadPackage(["micropip"]); await pyodide.pyimport("micropip").install(d.nom); })());
        installes.get(d.nom).catch(() => installes.delete(d.nom)); // un échec (hors ligne) pourra être retenté
      }
      await installes.get(d.nom);
      return true;
    case "python": await pret; return versJs(await pyodide.runPythonAsync(d.code)); // essais et console : App.python("…")
    default: throw new Error("demande inconnue : " + d.type);
  }
}

self.onmessage = async (e) => {
  const d = e.data;
  try {
    postMessage({ id: d.id, valeur: await traiter(d) });
  } catch (err) {
    postMessage({ id: d.id, erreur: { nom: (err && err.name) || "Error", message: String((err && err.message) || err), fatal: Boolean(err && err.pyodide_fatal_error) } });
  }
};
