"use strict";
// Service worker : le site reste utilisable sans Internet après une première visite.
// Fichiers du site à adresse versionnée (?v=empreinte du contenu) : copie gardée d'abord, une nouvelle version a une autre adresse.
// Les autres (la page elle-même…) : réseau d'abord (toujours la dernière version), copie gardée pour le hors ligne.
// Bibliothèques (CDN : Pyodide, Plotly, html-to-image, paquets PyPI ; dossier paquets/ : plotly allégé) : copie gardée
// d'abord, d'une version du site à l'autre.
// Le numéro change avec construire_web.py (même empreinte que le build : zip, scripts, style.css, pont.py, plotly) : les anciennes
// copies sont effacées.
// Première visite : ce qui est chargé avant l'installation ne passe pas par ici ; la page envoie ensuite la liste des adresses.
// Le moteur de calcul (moteur.js, fil à part) passe aussi par ce service worker : ses demandes suivent les mêmes règles.

const VERSION = "chainecotes-1.1.0-02a780bb";
const CDN_CACHE = "chainecotes-cdn"; // adresses à version figée : gardées d'une version du site à l'autre
const CDN = ["https://cdn.jsdelivr.net/", "https://cdnjs.cloudflare.com/", "https://files.pythonhosted.org/", "https://pypi.org/"];

const estCdn = (url) => CDN.some((c) => url.startsWith(c));

async function precacher(adresses, page, build) {
  const portee = self.registration.scope;
  for (const url of new Set(adresses)) {
    const externe = estCdn(url);
    if (!externe && !url.startsWith(portee)) continue;
    try {
      const cache = await caches.open(externe || url.startsWith(portee + "paquets/") ? CDN_CACHE : VERSION);
      if (await cache.match(url)) continue;
      // déjà dans le cache HTTP du navigateur (force-cache) : rien n'est retéléchargé, et c'est le contenu que la page a reçu
      const rep = await fetch(url, url === page ? { cache: "no-cache" } : { mode: "cors", credentials: "omit", cache: "force-cache" });
      if (!rep.ok) continue;
      // page plus récente que les scripts gardés (mise en ligne entre-temps) : elle serait cassée hors ligne
      if (url === page && !(await rep.clone().text()).includes(`name="build" content="${build}"`)) continue;
      await cache.put(url, rep);
    } catch (e) { /* hors ligne ou stockage plein : les autres adresses sont tentées */ }
  }
  // les plotly allégés d'anciennes versions ne servent plus
  const cdn = await caches.open(CDN_CACHE);
  for (const req of await cdn.keys()) if (req.url.startsWith(portee + "paquets/") && !adresses.includes(req.url)) await cdn.delete(req);
}

self.addEventListener("message", (e) => {
  const d = e.data;
  if (d && d.type === "precache") e.waitUntil(precacher(d.adresses, d.page, d.build));
});

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    // l'adresse github.io est partagée avec d'autres projets (MecaStruct…) : seules les copies de ce site sont effacées
    for (const nom of await caches.keys()) if (nom.startsWith("chainecotes-") && nom !== VERSION && nom !== CDN_CACHE && nom !== "chainecotes-pyc") await caches.delete(nom);
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = req.url;
  if (estCdn(url) || url.startsWith(self.registration.scope + "paquets/")) {
    e.respondWith((async () => {
      const cache = await caches.open(CDN_CACHE);
      const garde = await cache.match(req);
      if (garde) return garde;
      const rep = await fetch(req);
      if (rep.ok) cache.put(req, rep.clone());
      return rep;
    })());
  } else if (url.startsWith(self.registration.scope)) {
    e.respondWith((async () => {
      const cache = await caches.open(VERSION);
      if (/[?&]v=[0-9a-f]{8}$/.test(url)) {
        const garde = await cache.match(req);
        if (garde) return garde;
      }
      try {
        const rep = await fetch(req);
        // ?verif= et ?maj= sont à usage unique (horodatage) : les garder ferait grossir le cache à chaque visite
        if (rep.ok && !/[?&](verif|maj)=/.test(url)) cache.put(req, rep.clone());
        return rep;
      } catch (err) {
        // hors ligne : la copie gardée, sans tenir compte de la requête (?maj=, ?verif=, ?v=) ; sauf le zip, qui doit être le bon
        const garde = await cache.match(req, { ignoreSearch: !url.includes("chainecotes.zip") });
        if (garde) return garde;
        throw err;
      }
    })());
  }
});
