"use strict";
// Socle de la page « Chaînes de cotes 1D » : démarrage de Pyodide et outils communs à toutes les pages.
// Le calcul est le Python de l'application de bureau (pont.py), exécuté dans le navigateur ; ici, seulement l'affichage.
// Chaque page (js/<outil>.js) s'enregistre avec App.enregistrerPage({ id, titre, apres(pont) }).
// Python tourne dans un fil à part (moteur.js) : chaque fonction du pont rend une promesse, la page ne se fige jamais.

const App = (() => {
  const $ = (id) => document.getElementById(id);
  const pages = [];
  let actif = false; // menu et pages utilisables (avant même que Python soit prêt : seuls les calculs attendent)
  let calculPret = false; // Python et le calcul chargés dans le moteur

  // ---------- moteur de calcul (docs/moteur.js) ----------

  let moteur = null, numero = 0, panneMoteur = null;
  const attentes = new Map(); // demande en cours → { ok, ko }

  function demande(type, donnees = {}) {
    if (panneMoteur) return Promise.reject(panneMoteur);
    return new Promise((ok, ko) => {
      const id = ++numero;
      attentes.set(id, { ok, ko });
      moteur.postMessage({ id, type, ...donnees });
    });
  }

  // pont.calculer(texte) rend la promesse du texte JSON que pont.py renvoie ; une erreur Python la rejette (même message qu'avant).
  // Les demandes sont traitées dans l'ordre ; envoyées avant que Python soit prêt, elles attendent.
  const pont = new Proxy({}, { get: (_, nom) => (typeof nom === "string" && nom !== "then" ? (...args) => demande("appel", { nom, args }) : undefined) });

  function creerMoteur(adresse) {
    moteur = new Worker(adresse, { type: "module" }); // Pyodide n'accepte que les fils « module »
    moteur.onmessage = (e) => {
      const d = e.data;
      if (d.etat) return avancement(d.etat);
      const a = attentes.get(d.id);
      if (!a) return;
      attentes.delete(d.id);
      if (d.erreur && d.erreur.fatal) panne("le moteur de calcul s'est arrêté (" + d.erreur.message + ")");
      if (d.erreur) a.ko(Object.assign(new Error(d.erreur.message), { name: d.erreur.nom }));
      else a.ok(d.valeur);
    };
    moteur.onerror = (e) => { // script introuvable ou moteur arrêté : toute demande, en cours ou à venir, reçoit l'erreur
      e.preventDefault();
      panne("le moteur de calcul s'est arrêté" + (e.message ? " (" + e.message + ")" : ""));
    };
  }

  function panne(raison) {
    panneMoteur = new Error(raison);
    for (const a of attentes.values()) a.ko(panneMoteur);
    attentes.clear();
    erreurChargement(panneMoteur);
  }

  // ---------- nombres et textes ----------

  // Milliers d'Excel : « 1 250,00 » (espace, U+00A0, U+202F) ou « 1.250,00 ». Un seul point sans virgule (« 1.250 ») reste une décimale.
  const MILLIERS_ESPACE = /^[-+−]?[1-9]\d{0,2}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?$/;
  const MILLIERS_POINT = /^[-+−]?[1-9]\d{0,2}(?:(?:\.\d{3})+,\d+|(?:\.\d{3}){2,})$/;
  const sansMilliers = (c) => (MILLIERS_ESPACE.test(c) ? c.replace(/[ \u00a0\u202f]/g, "") : MILLIERS_POINT.test(c) ? c.replace(/\./g, "") : c);

  // Valeur écrite par la page dans un champ : virgule décimale, sans arrondi (« nombre » relit les deux).
  const virgule = (v) => (typeof v === "number" || /^-?\d*\.\d+$/.test(v) ? String(v).replace(".", ",") : v);

  // « 0,25 » ou « 0.25 » devient un nombre ; un texte qui n'en est pas un reste texte (le calcul le signalera).
  function nombre(v) {
    if (v === null || v === undefined) return "";
    if (typeof v === "number") return v;
    const t = sansMilliers(String(v).trim()).replace(",", ".");
    if (t === "") return "";
    if (!/^[-+−]?\d*\.?\d+(e[-+]?\d+)?$/i.test(t)) return String(v);
    const n = Number(t.replace("−", "-"));
    return Number.isFinite(n) ? n : String(v); // « 1e999 » reste un texte, signalé : jamais « sans limite »
  }

  const echapper = (t) => String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

  // Markdown minimal des explications du calcul : tableaux, listes « - », gras. Le texte est échappé avant tout.
  function markdown(texte) {
    const gras = (t) => echapper(t).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    const lignes = String(texte).split("\n");
    let html = "", i = 0;
    while (i < lignes.length) {
      const l = lignes[i];
      if (l.startsWith("|")) {
        const bloc = [];
        while (i < lignes.length && lignes[i].startsWith("|")) bloc.push(lignes[i++]);
        const cellules = (x) => x.replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
        const [tete, , ...corps] = bloc;
        html += '<div class="defile"><table><thead><tr>' + cellules(tete).map((c) => `<th>${gras(c)}</th>`).join("") + "</tr></thead><tbody>"
          + corps.map((r) => "<tr>" + cellules(r).map((c) => `<td>${gras(c)}</td>`).join("") + "</tr>").join("") + "</tbody></table></div>";
      } else if (l.startsWith("- ")) {
        html += "<ul>";
        while (i < lignes.length && lignes[i].startsWith("- ")) html += `<li>${gras(lignes[i++].slice(2))}</li>`;
        html += "</ul>";
      } else {
        if (l.trim()) html += `<p>${gras(l)}</p>`;
        i++;
      }
    }
    return html;
  }

  // ---------- thème clair / sombre, icônes ----------

  const sombre = () => document.documentElement.dataset.theme === "dark";

  // Couleurs des figures du pont (plots/_common.py) → version sombre. Le script du <head> pose data-theme avant l'affichage.
  const COULEURS_SOMBRES = { "#FFFFFF": "#1A1626", "#3D246C": "#EDE6F7", "#E2DDF1": "#352E4D", "#5C4B99": "#9F91CC", "#17692F": "#4CC77A", "#B3141F": "#FF6B73" };
  const enSombre = (x) => JSON.parse(JSON.stringify(x).replace(/#[0-9A-Fa-f]{6}|rgba\(255,255,255,0\.8\)/g,
    (c) => COULEURS_SOMBRES[c.toUpperCase()] || (c[0] === "r" ? "rgba(26,22,38,0.8)" : c)));

  function poserTheme(theme) {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("chainecotes.theme", theme); } catch (e) { /* sans mémoire */ }
    for (const d of document.querySelectorAll(".js-plotly-plot")) if (d._figure) tracer(d, d._figure);
    document.dispatchEvent(new Event("themechange")); // les pages qui dessinent seules (silhouettes du schéma) se redessinent
  }

  // ---------- taille d'affichage ----------

  // Normale (16 px), grande (18 px) ou très grande (20 px) : police de base de la page, dont toutes les tailles du site
  // dépendent (rem). Posée sur <html data-taille> par le script du <head> avant l'affichage ; choix gardé dans ce navigateur.
  const TAILLES = [["normale", "Normale"], ["grande", "Grande"], ["tres-grande", "Très grande"]];
  const rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
  const tailleCourante = () => document.documentElement.dataset.taille || "normale";

  // Fonctions rappelées quand la taille change : les seuils de largeur sont en rem (ils grandissent avec la police).
  const suivisLargeur = [];
  // poser(oui) est appelé quand l'élément atteint (ou perd) « seuil » rem de large (nombre, ou fonction qui le donne) ;
  // rien n'est décidé tant qu'il est caché.
  function suivreLargeur(el, seuil, poser) {
    let avant = null;
    const maj = () => {
      if (!el.clientWidth) return;
      const oui = el.clientWidth >= (typeof seuil === "function" ? seuil() : seuil) * rem();
      if (oui !== avant) { avant = oui; poser(oui); }
    };
    new ResizeObserver(maj).observe(el);
    suivisLargeur.push(maj);
    maj();
  }

  function poserTaille(t) {
    if (t === "normale") delete document.documentElement.dataset.taille;
    else document.documentElement.dataset.taille = t;
    try { localStorage.setItem("chainecotes.taille", t); } catch (e) { /* sans mémoire */ }
    for (const maj of suivisLargeur) maj();
    for (const d of document.querySelectorAll(".js-plotly-plot")) if (d._figure) tracer(d, d._figure); // polices des graphiques
    document.dispatchEvent(new Event("taillechange")); // le schéma (silhouettes) et les tableaux suivent la nouvelle taille
    document.dispatchEvent(new Event("affichagechange"));
  }

  // Figures : polices, marges et hauteur suivent la taille d'affichage (k = 1 en taille normale : figure inchangée).
  function agrandir(x, k) {
    if (Array.isArray(x)) return x.length && typeof x[0] === "object" ? x.map((v) => agrandir(v, k)) : x; // valeurs : inchangées
    if (!x || typeof x !== "object" || ArrayBuffer.isView(x)) return x;
    const o = {};
    for (const [cle, v] of Object.entries(x)) {
      o[cle] = agrandir(v, k);
      if (/font$/i.test(cle) && o[cle] && typeof o[cle].size === "number") o[cle].size = v.size * k; // font, tickfont, textfont…
    }
    return o;
  }
  function figureALaTaille(data, layout) {
    const k = rem() / 16;
    if (k === 1) return [data, layout];
    const l = agrandir(layout, k);
    if (!(l.font && typeof l.font.size === "number")) l.font = { ...l.font, size: 12 * k }; // tailles par défaut de Plotly
    const bulle = l.hoverlabel || {};
    if (!(bulle.font && typeof bulle.font.size === "number")) l.hoverlabel = { ...bulle, font: { ...bulle.font, size: 13 * k } };
    const m = { l: 80, r: 80, t: 100, b: 80, ...layout.margin };
    l.margin = { ...m, l: m.l * k, r: m.r * k, t: m.t * k, b: m.b * k };
    l.height = (layout.height || 450) * k;
    return [agrandir(data, k), l];
  }

  // Impression : le papier est blanc ; si le thème sombre est affiché, tout (figures comprises) est redessiné en clair le temps de l'impression.
  let themeAvantImpression = null;
  window.addEventListener("beforeprint", () => {
    if (!sombre()) return;
    themeAvantImpression = "dark";
    document.documentElement.dataset.theme = "light";
    document.dispatchEvent(new Event("themechange"));
    for (const d of document.querySelectorAll(".js-plotly-plot")) if (d._figure) tracer(d, d._figure);
  });
  window.addEventListener("afterprint", () => {
    if (!themeAvantImpression) return;
    document.documentElement.dataset.theme = themeAvantImpression;
    themeAvantImpression = null;
    document.dispatchEvent(new Event("themechange"));
    for (const d of document.querySelectorAll(".js-plotly-plot")) if (d._figure) tracer(d, d._figure);
  });

  const ICONES = {
    accueil: '<path d="M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10"/>',
    recherche: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-5-5"/>',
    analyser: '<path d="M3 7v10M21 7v10M3 12h18M7 9l-4 3 4 3M17 9l4 3-4 3"/>',
    mecanisme: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>',
    tolerances: '<path d="M12 3v12M6 9h12M6 20h12"/>',
    aides: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17h.01"/>',
    theme: '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>',
    dupliquer: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h8"/>',
    monter: '<path d="M6 15l6-6 6 6"/>',
    descendre: '<path d="M6 9l6 6 6-6"/>',
  };
  const icone = (id) => `<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${ICONES[id]}</svg>`;

  // Exposants écrits « ·10⁵ » → « e5 » : Excel lit un nombre, pas du texte (miroir de versTableur dans core/nombres.py).
  const HAUT = "⁰¹²³⁴⁵⁶⁷⁸⁹";
  const versTableur = (t) => t.replace(/·10([⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)/g, (m, e) => "e" + [...e].map((c) => (HAUT.includes(c) ? HAUT.indexOf(c) : c === "⁻" ? "-" : "+")).join(""));

  // Copie dans le presse-papiers ; vrai si c'est fait.
  async function copier(texte) {
    try { await navigator.clipboard.writeText(texte); return true; } catch (e) { /* page non sécurisée ou refus : copie de secours */ }
    const z = Object.assign(document.createElement("textarea"), { value: texte });
    z.style.cssText = "position:fixed;top:0;left:0;opacity:0"; // la page ne défile pas jusqu'à lui
    document.body.append(z);
    z.select();
    const ok = document.execCommand("copy");
    z.remove();
    return ok;
  }

  // Copie d'un texte qui demande du calcul : le presse-papiers reçoit la promesse tout de suite (dans le clic), sinon le
  // navigateur peut refuser une écriture faite plusieurs secondes après le geste. Lève l'erreur de la promesse si elle échoue.
  async function copierDiffere(promesseTexte) {
    promesseTexte.catch(() => {}); // l'erreur est traitée plus bas, pas comme « rejet non géré »
    try {
      if (window.ClipboardItem && navigator.clipboard && navigator.clipboard.write) {
        const blob = promesseTexte.then((t) => new Blob([t], { type: "text/plain" }));
        blob.catch(() => {}); // même erreur que la promesse, traitée plus bas
        await navigator.clipboard.write([new ClipboardItem({ "text/plain": blob })]);
        return true;
      }
    } catch (e) { /* refus ou promesse en erreur : copie classique, qui relève l'erreur du calcul s'il y en a une */ }
    return copier(await promesseTexte);
  }

  // ---------- retour visible des boutons ----------

  // Message flottant en bas de l'écran (un seul, réutilisé) ; « erreur » reste plus longtemps. action (facultative) :
  // { libelle, agir } pose un bouton dans le message, qui reste alors 6 s. Rend une fonction qui referme ce message-là.
  let minuterieMessage = 0, numeroMessage = 0;
  function boiteMessage() {
    let t = $("message-flottant");
    if (!t) {
      t = Object.assign(document.createElement("div"), { id: "message-flottant", className: "message-flottant" });
      t.setAttribute("role", "status");
      t.setAttribute("aria-live", "polite");
      document.body.append(t);
    }
    return t;
  }
  function messageFlottant(texte, niveau = "succes", action) {
    const t = boiteMessage();
    clearTimeout(minuterieMessage);
    const numero = ++numeroMessage;
    const fermer = () => {
      if (numero !== numeroMessage) return; // un autre message a pris la place
      clearTimeout(minuterieMessage);
      t.classList.remove("visible");
      t.inert = true; // le bouton d'un message effacé ne se clique plus et ne prend plus le focus
    };
    t.textContent = texte;
    if (action) {
      const b = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit", textContent: action.libelle });
      b.addEventListener("click", () => { fermer(); action.agir(); });
      t.append(b);
    }
    t.inert = false;
    t.className = "message-flottant " + niveau + (action ? " avec-action" : "");
    void t.offsetWidth; // relance l'animation si un message était déjà affiché
    t.classList.add("visible");
    minuterieMessage = setTimeout(fermer, action ? 6000 : niveau === "erreur" ? 3500 : 2200);
    return fermer;
  }

  // Le bouton devient vert avec une coche (rouge avec une croix si ko) pendant 2 s, puis reprend son texte.
  function retour(bouton, ok, texteOk, texteKo) {
    if (!bouton) return;
    if (bouton.dataset.libelle === undefined) bouton.dataset.libelle = bouton.textContent;
    bouton.style.minWidth = bouton.offsetWidth + "px"; // la largeur ne saute pas quand le texte change
    bouton.classList.remove("retour-ok", "retour-ko");
    void bouton.offsetWidth;
    bouton.classList.add(ok ? "retour-ok" : "retour-ko");
    bouton.textContent = (ok ? "✓ " : "✗ ") + (ok ? texteOk : texteKo);
    clearTimeout(bouton._retour);
    bouton._retour = setTimeout(() => {
      bouton.classList.remove("retour-ok", "retour-ko");
      bouton.textContent = bouton.dataset.libelle;
      bouton.style.minWidth = "";
    }, 2000);
  }

  // Bouton (facultatif) + message flottant : le retour habituel d'une action.
  function confirmer(bouton, ok, texteOk, texteKo, message) {
    retour(bouton, ok, texteOk, texteKo);
    messageFlottant(message || (ok ? texteOk : texteKo), ok ? "succes" : "erreur");
  }

  // ---------- copie d'un bloc en image (presse-papiers) ----------

  let chargementImage = null;
  function chargerHtmlToImage() {
    if (window.htmlToImage) return Promise.resolve(window.htmlToImage);
    chargementImage = chargementImage || new Promise((ok, ko) => {
      const s = Object.assign(document.createElement("script"), {
        src: "https://cdn.jsdelivr.net/npm/html-to-image@1.11.11/dist/html-to-image.js",
        integrity: "sha384-UbfRVKN3/elS1r7JcK2FhmPP+KlJ4CvYwbyYD7tH+uTkbT9bNJr9eJeQ0FoFbAgz", crossOrigin: "anonymous" });
      s.onload = () => ok(window.htmlToImage);
      s.onerror = () => { chargementImage = null; ko(new Error("html-to-image")); };
      document.head.append(s);
    });
    return chargementImage;
  }

  // PNG du bloc dans le thème affiché : une figure Plotly seule est exportée par Plotly ; un autre bloc est recopié
  // hors écran dans un cadre (sans ses boutons) puis dessiné par html-to-image.
  async function imageDuBloc(cible) {
    const racine = getComputedStyle(document.documentElement);
    const fond = racine.getPropertyValue("--carte").trim() || "#FFFFFF";
    if (cible.classList.contains("js-plotly-plot")) {
      return (await fetch(await Plotly.toImage(cible, { format: "png", scale: 2 }))).blob();
    }
    const h2i = await chargerHtmlToImage();
    const largeur = Math.max(cible.scrollWidth, cible.getBoundingClientRect().width);
    const copie = cible.cloneNode(true);
    copie.querySelectorAll(".barre-image, .barre-export, .copier, .poignee, .poignee-hauteur").forEach((b) => b.remove());
    copie.open = true; // un bloc replié (details) est copié ouvert
    const cadre = Object.assign(document.createElement("div"), { className: "cadre-image" });
    cadre.style.padding = "8px";
    cadre.style.width = Math.ceil(largeur + 16) + "px";
    cadre.append(copie);
    const hors = Object.assign(document.createElement("div"), { className: "capture-hors-ecran" });
    hors.setAttribute("aria-hidden", "true");
    hors.append(cadre);
    document.body.append(hors);
    try {
      await document.fonts.ready;
      return await h2i.toBlob(cadre, { pixelRatio: 2, backgroundColor: fond, width: cadre.offsetWidth, height: cadre.offsetHeight });
    } finally { hors.remove(); }
  }

  // Rend « copie », « telechargee » ou « echec ». L'écriture est lancée dans le clic (promesse du blob) : exigence des navigateurs.
  async function copierImage(cible, nom = "chaine-de-cotes.png") {
    const blob = imageDuBloc(cible);
    try {
      if (!window.ClipboardItem || !navigator.clipboard || !navigator.clipboard.write) throw new Error("presse-papiers");
      await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
      return "copie";
    } catch (e) { /* copie refusée : l'image est téléchargée à la place */ }
    try {
      const b = await blob;
      if (!b) return "echec";
      const url = URL.createObjectURL(b);
      const a = Object.assign(document.createElement("a"), { href: url, download: nom });
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      return "telechargee";
    } catch (e) { return "echec"; }
  }

  // Dit ce qu'est devenue l'image demandée (résultat de copierImage), sur le bouton et par un message.
  function retourImage(bouton, r) {
    if (r === "copie") confirmer(bouton, true, "Image copiée", "", "Image copiée dans le presse-papiers : à coller dans Word, un mail…");
    else if (r === "telechargee") confirmer(bouton, true, "Image téléchargée", "", "Copie refusée par le navigateur : l'image a été téléchargée à la place.");
    else confirmer(bouton, false, "", "Copie impossible", "");
  }

  // ---------- menu déroulant ----------

  // Menu ouvert depuis son bouton, en « popover » : au-dessus de tout, jamais rogné par une colonne qui défile, placé pour
  // rester à l'écran. Flèches, Début, Fin ; Échap, Tab, un choix ou un clic dehors le ferment ; le focus revient au bouton.
  function menuDeroulant(bouton, menu) {
    const choix = () => [...menu.querySelectorAll('[role^="menuitem"]:not(:disabled)')];
    const ouvert = () => bouton.getAttribute("aria-expanded") === "true";
    const placer = () => {
      const r = bouton.getBoundingClientRect(), m = 8, large = document.documentElement.clientWidth;
      menu.style.maxHeight = innerHeight - 2 * m + "px";
      const l = menu.offsetWidth, h = menu.offsetHeight;
      const dessous = r.bottom + 4 + h <= innerHeight - m, dessus = !dessous && r.top - 4 - h >= m;
      menu.style.left = Math.max(m, Math.min(r.left, large - l - m)) + "px";
      menu.style.top = (dessous ? r.bottom + 4 : dessus ? r.top - 4 - h : Math.max(m, innerHeight - m - h)) + "px";
      menu.style.transformOrigin = dessus ? "left bottom" : "left top";
    };
    const fermer = (rendre) => {
      if (!ouvert()) return;
      bouton.setAttribute("aria-expanded", "false");
      if (rendre) bouton.focus({ preventScroll: true });
      menu.hidePopover();
    };
    const ouvrir = (dernier) => {
      bouton.setAttribute("aria-expanded", "true");
      menu.showPopover();
      placer();
      const liste = choix();
      liste[dernier ? liste.length - 1 : 0]?.focus({ preventScroll: true });
    };
    bouton.addEventListener("click", () => (ouvert() ? fermer(true) : ouvrir(false)));
    bouton.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp" && !(e.key === "Escape" && ouvert())) return;
      e.preventDefault();
      if (e.key === "Escape") fermer(true);
      else ouvrir(e.key === "ArrowUp");
    });
    menu.addEventListener("keydown", (e) => {
      if (e.key === "Tab") { fermer(true); return; } // le focus repart du bouton vers l'élément suivant
      const liste = choix(), i = liste.indexOf(document.activeElement), n = liste.length;
      const cible = { ArrowDown: (i + 1) % n, ArrowUp: (i - 1 + n) % n, Home: 0, End: n - 1 }[e.key];
      if (cible === undefined && e.key !== "Escape") return;
      e.preventDefault();
      e.stopPropagation();
      if (e.key === "Escape") fermer(true);
      else liste[cible]?.focus({ preventScroll: true });
    });
    // en capture : le menu se ferme et rend le focus avant l'action choisie, qui peut le déplacer à son tour
    menu.addEventListener("click", (e) => { if (e.target.closest('[role^="menuitem"]')) fermer(true); }, true);
    document.addEventListener("click", (e) => {
      if (!ouvert() || menu.contains(e.target) || bouton.contains(e.target)) return;
      fermer(document.activeElement === document.body || menu.contains(document.activeElement));
    }, true);
    menu.addEventListener("focusout", (e) => { if (e.relatedTarget && e.relatedTarget !== bouton && !menu.contains(e.relatedTarget)) fermer(false); });
    const suivre = (e) => { // la page défile ou change de taille : le menu suit son bouton, et se ferme s'il sort de l'écran
      if (!ouvert() || (e.target instanceof Node && menu.contains(e.target))) return;
      const r = bouton.getBoundingClientRect();
      if (!r.height || r.bottom < 0 || r.top > innerHeight) fermer(false);
      else placer();
    };
    window.addEventListener("scroll", suivre, true);
    window.addEventListener("resize", () => fermer(false)); // la mise en page change : le menu se referme
    window.addEventListener("beforeprint", () => fermer(false));
  }

  // Petite barre « Copier l'image » ; cible : un élément ou une fonction qui le donne. Dans un <summary>, le clic ne replie rien.
  function boutonImage(cible, nom) {
    const b = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit copie-image", textContent: "Copier l'image" });
    b.dataset.aide = "Met une image de ce bloc dans le presse-papiers : à coller dans Word, un mail, un compte rendu.";
    b.addEventListener("click", async (e) => {
      e.preventDefault();
      e.stopPropagation();
      b.disabled = true;
      const r = await copierImage(typeof cible === "function" ? cible() : cible, nom);
      b.disabled = false;
      retourImage(b, r);
    });
    const barre = Object.assign(document.createElement("div"), { className: "barre-image" });
    barre.append(b);
    return barre;
  }

  // ---------- bulles d'aide au survol ----------

  // Lexique des termes affichés par le calcul (en-têtes, grandeurs, onglets) : le premier motif trouvé donne la bulle.
  const LEXIQUE = [
    [/^Pire des cas|pire cas\)/i, "Toutes les cotes à leur limite la plus défavorable en même temps : le jeu est garanti à 100 %, mais les tolérances demandées sont serrées."],
    [/Bender/, "Statistique prudente : la dispersion est multipliée par 1,5 pour couvrir des procédés mal centrés."],
    [/^RSS/, "Calcul statistique : les écarts des cotes se compensent en partie. Presque tous les assemblages ont leur jeu dans cet intervalle (moyenne ± k écarts-types σ)."],
    [/^Monte-Carlo/, "Des assemblages tirés au hasard par l'ordinateur, pour vérifier le calcul statistique."],
    [/Cpk/, "Capabilité réelle : marge entre le jeu moyen et la limite la plus proche, divisée par 3σ. Elle baisse si le jeu est décentré. On vise 1,33 ou plus."],
    [/^Cpi/, "Capabilité inertielle (Pillet) : inertie maxi divisée par l'inertie du jeu. Il faut 1 ou plus."],
    [/^Cp$/, "Capabilité potentielle : largeur de l'intervalle exigé (Jmax − Jmin) divisée par 6σ. Elle ne regarde pas le centrage."],
    [/^ppm/, "Parties par million : nombre d'assemblages hors limites sur un million fabriqués."],
    [/^IT inertiel/, "Intervalle de tolérance que le maillon pourrait avoir en tolérancement inertiel."],
    [/^IT /, "Intervalle de tolérance : ES − EI, la largeur permise autour de la cote."],
    [/^ES/, "Écart supérieur : cote maxi − cote nominale."],
    [/^EI/, "Écart inférieur : cote mini − cote nominale."],
    [/^C moy/, "Cote moyenne : le milieu de l'intervalle de tolérance."],
    [/^Jeu nominal/, "Jeu obtenu avec toutes les cotes à leur valeur nominale."],
    [/^Jeu moyen/, "Jeu obtenu avec toutes les cotes au milieu de leur tolérance."],
    [/^Jeu mini$|^Jeu maxi$/, "Limite du jeu au pire des cas : toutes les cotes au plus défavorable."],
    [/^Jeu mini|^Jeu maxi/, "Plus petit ou plus grand jeu possible, selon la méthode de la ligne."],
    [/^Verdict/, "Vert : le jeu reste dans ses limites. Orange : en statistique seulement. Rouge : il en sort."],
    [/^Écart-type|^σ \(/, "Écart-type σ : la dispersion habituelle autour de la moyenne. Environ 99,7 % des valeurs sont à moins de 3σ de la moyenne."],
    [/^α/, "Coefficient de dilatation : allongement en µm, par mètre de longueur et par degré."],
    [/^Part pire cas/, "Poids du maillon dans la dispersion du jeu au pire des cas."],
    [/^Part statistique|Sobol/, "Part de la variance du jeu due à ce maillon : le plus gros est celui à resserrer en premier."],
    [/^Inertie maxi/, "Inertie à ne pas dépasser : (Jmax − Jmin) / 6."],
    [/^Inertie/, "Inertie (Pillet) : elle réunit la dispersion et le décentrage en un seul nombre, √(σ² + écart²)."],
    [/^Décalage thermique/, "Variation du jeu moyen entre la température de référence et la température de service."],
    [/^Quantile/, "Valeur du jeu sous laquelle se trouve ce pourcentage des assemblages simulés."],
    [/si resserré/, "Valeur obtenue si l'on resserre ce seul maillon à la moitié de son IT."],
    [/^Sensibilité$/, "Quels maillons pèsent le plus sur le jeu, et ce que l'on gagne à en resserrer un."],
    [/^Statistiques$/, "Tirage Monte-Carlo et tolérancement inertiel."],
    [/^Graphiques$/, "Schéma, histogramme du jeu et Pareto des maillons."],
    [/^Explications du calcul$/, "Le calcul refait pas à pas, formule par formule."],
  ];

  // Pose la bulle du lexique sur un élément d'après son texte (rien si le terme n'y est pas).
  function aide(el) {
    const trouve = LEXIQUE.find(([motif]) => motif.test(el.textContent.trim()));
    if (trouve) el.dataset.aide = trouve[1];
    return el;
  }

  // Une seule bulle pour toute la page, montrée au survol ou au focus d'un élément [data-aide].
  // En position fixe : elle n'est pas rognée par les tableaux qui défilent. À la souris, la première attend 300 ms ; les
  // suivantes viennent aussitôt tant qu'une bulle a été visible il y a moins de 500 ms. Au clavier : aussitôt.
  function bulles() {
    const b = Object.assign(document.createElement("div"), { id: "bulle", hidden: true });
    b.setAttribute("role", "tooltip");
    document.body.append(b);
    const DELAI = 300, ENCHAINEMENT = 500; // ms
    let attente = 0, cible = null, cacheeA = -Infinity;
    const effacer = () => {
      clearTimeout(attente);
      if (!b.hidden) { b.hidden = true; cacheeA = performance.now(); }
    };
    const congedier = () => { effacer(); cacheeA = -Infinity; }; // clic, défilement, touche : la suivante attend de nouveau
    const aidee = (e) => (e.target.closest ? e.target.closest("[data-aide]") : null);
    const montrer = (el, enchainee) => {
      if (!el.isConnected || !el.getClientRects().length) return; // disparu pendant l'attente
      b.textContent = el.dataset.aide;
      delete b.dataset.touche;
      b.classList.toggle("lignes", el.dataset.aide.includes("\n")); // bulle à plusieurs paragraphes (définition + exemple)
      b.classList.toggle("enchainee", enchainee);
      b.hidden = false;
      const r = el.getBoundingClientRect();
      b.style.left = Math.max(8, Math.min(r.left, innerWidth - b.offsetWidth - 8)) + "px";
      b.style.top = (r.bottom + 6 + b.offsetHeight > innerHeight ? Math.max(8, r.top - b.offsetHeight - 6) : r.bottom + 6) + "px";
    };
    document.addEventListener("mouseover", (e) => {
      const el = aidee(e);
      if (el === cible) return; // toujours le même élément : ni nouvelle attente, ni retour après un clic
      const enchainee = !b.hidden || performance.now() - cacheeA < ENCHAINEMENT;
      cible = el;
      effacer();
      if (!el) return;
      if (enchainee) montrer(el, true);
      else attente = setTimeout(() => montrer(el, false), DELAI);
    });
    document.addEventListener("focusin", (e) => {
      if (!e.target.matches(":focus-visible")) return; // focus pris à la souris : le survol s'en charge
      effacer();
      cible = aidee(e);
      if (cible) montrer(cible, false);
    });
    document.documentElement.addEventListener("mouseleave", () => { cible = null; effacer(); }); // la souris quitte la page
    document.addEventListener("focusout", effacer, true);
    for (const ev of ["keydown", "scroll"]) document.addEventListener(ev, congedier, true); // Échap ou saisie : la bulle s'efface
    // au doigt, toucher un titre de colonne ou un libellé marqué « ? » montre son explication (pas les boutons ni les champs)
    let touchee = null;
    document.addEventListener("pointerdown", (e) => {
      touchee = e.pointerType === "touch" && !e.target.closest("input, select, textarea, button, a, summary, label.case") ? aidee(e) : null;
    }, true);
    document.addEventListener("click", (e) => {
      if (!touchee || touchee !== aidee(e)) return congedier(); // un clic l'efface
      if (!b.hidden && cible === touchee && b.dataset.touche === "1") return congedier(); // nouvel appui sur le même repère : la bulle se ferme
      clearTimeout(attente);
      cible = touchee;
      montrer(touchee, false);
      b.dataset.touche = "1";
    }, true);
    for (const el of document.querySelectorAll("th")) if (!el.dataset.aide) aide(el);
    aidesNavigation();
  }

  // ---------- phrases de navigation ----------
  // Une phrase (15 mots au plus) pour chaque module, dossier, onglet ou bouton de navigation interne : ce qu'il contient.
  // Un seul endroit : la table ci-dessous. Clés :
  //   « bloc:<id> »     bloc repliable (<details class="bandeau" id>) et le bouton de la barre ou de la rangée qui y mène ;
  //   « page:<id> »     page du site, sur son bouton de la sous-barre (Tolérances, Aides) et de l'Accueil ;
  //   « onglet:<id> »   onglet des résultats ; « etape:<n> » étape du parcours guidé (0 à 4) ; « guide:… » Précédent / Suivant ;
  //   « filtre:<…> »    filtre de la bibliothèque d'exemples ; « id:<id> » bouton d'une carte de l'Accueil ;
  //   « titre:<début> » titre d'un bloc repliable ordinaire (sans classe bandeau) ou bouton du sommaire des sources, d'après son texte.
  // Sans phrase dans la table, un bloc ou un bouton n'a pas de bulle (rien d'inventé). Jamais sur un élément qui a déjà un data-aide
  // ou un title : les phrases écrites à la main (index.html, js/) gardent la priorité. Pour un nouveau bandeau : id + une ligne ici.
  const AIDES_NAVIGATION = {
    "bloc:b-depart": "Choisir un exemple, rouvrir une étude ou repartir de zéro.",
    "bloc:b-condition": "Le jeu à garantir : son nom, son minimum et son maximum.",
    "bloc:b-maillons": "Une ligne par cote de la chaîne, avec son sens et sa tolérance.",
    "bloc:apercu-section": "Le dessin de la chaîne et la liste des incohérences trouvées.",
    "bloc:resultats": "Verdict, statistiques, graphiques et explications du calcul.",
    "bloc:page-repartir": "Calcule les tolérances qui tiennent le jeu demandé, au moindre coût.",
    "bloc:page-comparer": "Met plusieurs chaînes ou deux scénarios côte à côte.",
    "bloc:page-dossier": "Refait chaque calcul à la main, à joindre à votre note de calcul.",
    "bloc:geo-famille-forme": "Rectitude, planéité, circularité, cylindricité : la forme d'un élément seul.",
    "bloc:geo-famille-orientation": "Parallélisme, perpendicularité et inclinaison par rapport à une référence.",
    "bloc:geo-famille-position": "Position, coaxialité et symétrie par rapport à des références.",
    "bloc:geo-famille-battement": "Battement simple ou total d'une surface qui tourne autour d'un axe.",
    "bloc:geo-complements": "Modificateurs et symboles qui complètent un cadre de tolérance.",
    "page:analyser": "Saisir une chaîne de cotes, la calculer et lire le verdict.",
    "page:repartir": "Calcule les tolérances qui tiennent le jeu demandé, au moindre coût.",
    "page:comparer": "Met plusieurs chaînes ou deux scénarios côte à côte.",
    "page:dossier": "Refait chaque calcul à la main, à joindre à votre note de calcul.",
    "page:mecanisme": "Calcule d'un coup plusieurs chaînes d'un même assemblage et repère la plus fragile.",
    "page:assistant": "Construit la chaîne de cotes depuis vos pièces et leurs contacts.",
    "page:exemples": "Études déjà remplies, avec leur verdict, à ouvrir dans l'Étude.",
    "page:materiaux": "Dilatation des matériaux et allongement d'une cote selon la température.",
    "page:sources": "Normes et ouvrages qui appuient chaque partie du site.",
    "page:validation": "Cas calculés à la main, formules écrites et vérification du solveur du site.",
    "page:arbrealesage": "Jeu ou serrage entre un arbre et un alésage, d'après leurs tolérances.",
    "page:ajustement": "Choisit un ajustement ISO 286 d'après la fonction de la liaison.",
    "page:iso286": "Intervalles de tolérance, écarts fondamentaux et calculatrice ISO 286.",
    "page:generales": "Tolérances générales ISO 2768 d'une cote sans indication de tolérance.",
    "page:geometriques": "Symboles et zones de tolérance de forme, d'orientation, de position et de battement.",
    "page:filetage": "Diamètres, profil et perçage des filetages métriques et gaz.",
    "page:rugosite": "États de surface : Ra, classes N et procédés de fabrication.",
    "page:rotulage": "Angle dont l'arbre s'incline dans l'alésage, d'après le jeu.",
    "page:angles": "Convertit un angle entre degrés, minutes, secondes, radians et milliradians.",
    "onglet:resultats": "Verdicts, maillons et capabilité de chaque cote.",
    "etape:0": "Choisir un exemple ou rouvrir une étude.",
    "etape:1": "Fixer le jeu à garantir : son minimum et son maximum.",
    "etape:2": "Lister les cotes de la chaîne, avec leur sens et leur tolérance.",
    "etape:3": "Lancer le calcul et lire le verdict.",
    "etape:4": "Compléter le cartouche, puis enregistrer le dossier et l'étude.",
    "guide:precedent": "Revient à l'étape précédente du parcours guidé.",
    "guide:suivant": "Passe à l'étape suivante du parcours guidé.",
    "filtre:tous": "Tous les exemples de la bibliothèque.",
    "filtre:conforme": "Seulement les exemples dont le jeu tient au pire des cas.",
    "filtre:nonconforme": "Seulement les exemples dont le jeu sort des limites au pire des cas.",
    "id:ac-exemple": "Ouvre la bibliothèque d'exemples déjà remplis, avec leur verdict.",
    "id:ac-guide": "Lance le parcours en cinq étapes expliquées.",
    "id:ac-ouvrir": "Rouvre une étude enregistrée au format .json.",
    "titre:Réglages du calcul": "Procédé garanti k, températures et décentrage utilisés par le calcul.",
    "titre:Options du calcul": "Nombre de tirages, graine et seuil de Cpk pour toutes les chaînes.",
    "titre:En savoir plus": "Méthodes de calcul, outils, mode d'emploi et limites de l'outil.",
    "titre:Mes études": "Les études gardées dans ce navigateur, à rouvrir, exporter ou importer.",
    "titre:Correction Δ": "Correction à ajouter à l'écart de certains alésages, selon la qualité.",
    "titre:Valeurs exactes": "Les mêmes valeurs sans arrondi, pour contrôler le calcul.",
    "titre:Calibrer l'écran": "Règle l'échelle pour que le dessin ait sa taille réelle à l'écran.",
    "titre:Sources et courbes": "D'où viennent les valeurs des matériaux et leurs courbes de dilatation.",
    "titre:Description et maillons": "Le texte de l'exemple et la liste de ses cotes.",
    "titre:Schéma": "Le dessin de la chaîne de cotes de cet exemple.",
    "titre:Méthodologie": "La démarche suivie pour construire cette chaîne.",
    "titre:Étude : méthodes": "Les ouvrages derrière le pire des cas, la statistique et Monte-Carlo.",
    "titre:Optimiser, Comparer": "Les sources de la répartition des tolérances et de la comparaison des chaînes.",
    "titre:Dossier de validation et": "Les références du dossier de validation et des fichiers exportés.",
    "titre:Ajustements ISO 286": "Les normes des ajustements, des écarts et des intervalles de tolérance.",
    "titre:Tolérances générales": "Les tableaux de tolérances générales ISO 2768 et leur édition.",
    "titre:Tolérances géométriques": "Les normes des symboles et zones de tolérance géométrique.",
    "titre:Filetage": "Les normes des diamètres, profils et perçages des filetages.",
    "titre:Rugosité": "Les normes de l'état de surface : Ra, classes N et procédés.",
    "titre:Rotulage et angles": "Les références du calcul de l'angle de rotulage.",
    "titre:Matériaux et dilatation": "Les sources des coefficients et des courbes de dilatation.",
    "titre:Assistant de chaîne et": "Les références de l'assistant et des exemples de la bibliothèque.",
    "titre:Logiciels": "Les logiciels et bibliothèques utilisés, avec leur licence.",
  };

  // Pose la phrase de la table sur les éléments de navigation (présents, puis ajoutés plus tard : menu, onglets, cartes, sources).
  function aidesNavigation() {
    const SEL = "summary, #menu .sous button, #ac-outils button, #page-accueil .carte > button, [role=tab], #guide-etapes li > button, "
      + ".js-precedent, .js-suivant, #ex-filtre button, #src-sommaire button";
    const cle = (el) => {
      const d = el.dataset;
      if (el.tagName === "SUMMARY") {
        const bloc = el.parentElement;
        return bloc.classList.contains("bandeau") ? bloc.id && "bloc:" + bloc.id : "titre:" + el.textContent.trim();
      }
      if (d.cible) return "bloc:" + d.cible;
      if (d.page) return "page:" + d.page;
      if (el.getAttribute("role") === "tab") return "onglet:" + d.id;
      if (el.matches("#guide-etapes li > button")) return "etape:" + [...el.closest("ol").children].indexOf(el.parentElement);
      if (el.matches(".js-precedent")) return "guide:precedent";
      if (el.matches(".js-suivant")) return "guide:suivant";
      if (el.closest("#ex-filtre")) return "filtre:" + (d.filtre || "tous");
      if (el.closest("#src-sommaire")) return "titre:" + el.textContent.trim();
      return el.id && "id:" + el.id;
    };
    const phrase = (k) => {
      if (!k) return undefined;
      if (!k.startsWith("titre:")) return AIDES_NAVIGATION[k];
      const debut = Object.keys(AIDES_NAVIGATION).filter((c) => c.startsWith("titre:") && k.startsWith(c)).sort((a, b) => b.length - a.length)[0];
      return AIDES_NAVIGATION[debut];
    };
    const poser = (el) => {
      if (el.dataset.aide || el.title || el.closest("[data-aide]") || el.querySelector("[data-aide]")) return; // déjà une aide : on la garde
      const texte = phrase(cle(el));
      if (texte) el.dataset.aide = texte;
    };
    const balayer = (racine) => {
      if (racine.matches(SEL)) poser(racine);
      racine.querySelectorAll(SEL).forEach(poser);
    };
    balayer(document.body);
    const neufs = new Set();
    new MutationObserver((lots) => {
      for (const l of lots) for (const n of l.addedNodes) if (n.nodeType === 1) neufs.add(n);
      if (!neufs.size) return;
      clearTimeout(aidesNavigation.attente);
      aidesNavigation.attente = setTimeout(() => { const a = [...neufs]; neufs.clear(); a.forEach(balayer); }, 30);
    }).observe(document.body, { childList: true, subtree: true });
  }

  // ---------- éléments de page ----------

  function message(el, niveau, texte) {
    el.className = "message " + niveau;
    el.textContent = texte;
    el.hidden = !texte;
  }

  // Tableau {entetes, lignes, classes} du pont ; classes : une classe de couleur par ligne (dernière colonne).
  function tableau(t) {
    const enveloppe = document.createElement("div");
    enveloppe.className = "defile";
    const tab = document.createElement("table");
    const tete = tab.createTHead().insertRow();
    for (const e of t.entetes) {
      const th = document.createElement("th");
      th.textContent = e;
      tete.append(aide(th));
    }
    const corps = tab.createTBody();
    t.lignes.forEach((ligne, i) => {
      const tr = corps.insertRow();
      ligne.forEach((c, j) => {
        const td = tr.insertCell();
        td.textContent = c;
        if (j === 0) aide(td); // première colonne : nom de la méthode ou de la grandeur
        if (j > 0) td.className = "num";
        if (t.classes && j === (t.colonneClasse ?? ligne.length - 1)) td.className = "verdict " + t.classes[i];
      });
    });
    enveloppe.append(tab);
    const b = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit copier", textContent: "Copier le tableau" });
    b.dataset.aide = "Copie le tableau avec des tabulations : à coller directement dans Excel.";
    b.addEventListener("click", async () => {
      const ok = await copier(versTableur([t.entetes, ...t.lignes].map((l) => l.join("\t")).join("\n")));
      confirmer(b, ok, "Copié", "Copie impossible", ok ? "Tableau copié : collez-le dans Excel." : "Copie refusée par le navigateur.");
    });
    const bloc = document.createElement("div");
    bloc.className = "tableau";
    const csv = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit copier", textContent: "Exporter (.csv)" });
    csv.dataset.aide = "Enregistre le tableau en .csv (séparateur « ; », virgule décimale) : s'ouvre directement dans Excel.";
    csv.addEventListener("click", () => {
      const cellule = (c) => { const x = versTableur(String(c)); return /[;"\n]/.test(x) ? '"' + x.replaceAll('"', '""') + '"' : x; };
      telecharger("tableau.csv", "\ufeff" + [t.entetes, ...t.lignes].map((l) => l.map(cellule).join(";")).join("\r\n"), "text/csv;charset=utf-8");
    });
    bloc.append(enveloppe, b, csv, boutonImage(bloc, "tableau.png"));
    Poignees.tableau(enveloppe, t.entetes.slice(0, 4).join("|")); // une hauteur gardée par sorte de tableau
    return bloc;
  }

  function metriques(liste) {
    const grille = document.createElement("div");
    grille.className = "metriques";
    for (const [nom, valeur] of liste) {
      const d = document.createElement("div");
      d.className = "metrique";
      const a = document.createElement("span"), b = document.createElement("strong");
      a.textContent = nom;
      // « < 30 ppm (0 rebut sur …) » : la parenthèse passe dessous, en petit ; le texte copié reste entier
      const [, tete, detail] = /^(.*?)( \(0 rebut .*\))$/.exec(valeur) || [null, valeur];
      b.textContent = tete;
      if (detail) {
        const s = document.createElement("small");
        s.textContent = detail;
        b.append(s);
      }
      d.append(aide(a), b);
      grille.append(d);
    }
    return grille;
  }

  function titre(texte, niveau = "h3") {
    const h = document.createElement(niveau);
    h.textContent = texte;
    return h;
  }

  function legende(texte) {
    const p = document.createElement("p");
    p.className = "legende";
    p.textContent = texte;
    return p;
  }

  // Figure étroite (téléphone) : Plotly ne coupe pas les lignes. Le titre passe à la ligne entre deux mots, un long texte
  // ancré à gauche après sa première virgule.
  function couperEtroit(layout, largeur) {
    const l = { ...layout }, place = Math.floor((largeur - 16) / 8);
    if (l.title && l.title.text) {
      const lignes = l.title.text.split("<br>").flatMap((ligne) => ligne.split(" ").reduce((t, mot) => {
        if (t.length && (t[t.length - 1] + " " + mot).length <= place) t[t.length - 1] += " " + mot;
        else t.push(mot);
        return t;
      }, []));
      l.title = { ...l.title, text: lignes.join("<br>") };
      if (lignes.length > 1) l.margin = { ...l.margin, t: Math.max((l.margin || {}).t || 0, 40 + 22 * lignes.length) };
    }
    if (l.annotations) l.annotations = l.annotations.map((a) => (a.xref === "paper" && a.xanchor === "left" && a.text.length > place && a.text.includes(", ")
      ? { ...a, text: a.text.replace(", ", ",<br>"), align: "left" } : a));
    return l;
  }

  // Figure Plotly du pont : titre sur plusieurs lignes et légende sous le graphique pour tenir sur un téléphone.
  function tracer(div, f) {
    div._figure = f; // gardée pour redessiner au changement de thème
    if (!window.Plotly) { // plotly.js encore en route : la figure est dessinée à son arrivée (la dernière demandée)
      bibliotheque("plotly").then(() => { if (div._figure === f) tracer(div, f); }, () => {});
      return;
    }
    if (sombre()) f = { data: enSombre(f.data), layout: { ...enSombre(f.layout), hoverlabel: { bgcolor: "#241F36", font: { color: "#EDE6F7" } } } };
    const layout = { ...f.layout, autosize: true };
    delete layout.width;
    if (layout.title && layout.title.text) {
      // sur un téléphone à l'horizontale, les précisions restent sur la même ligne
      layout.title = { ...layout.title, text: layout.title.text.replaceAll(" | ", Poignees.couche.matches ? " · " : "<br>"), x: 0.01, xanchor: "left" };
      if (layout.title.text.includes("<br>")) layout.margin = { ...layout.margin, t: Math.max((layout.margin || {}).t || 0, 90) };
    }
    if (layout.showlegend !== false) {
      layout.legend = { ...layout.legend, orientation: "h", x: 0, xanchor: "left", y: -0.28, yanchor: "top" };
      layout.margin = { ...layout.margin, b: Math.max((layout.margin || {}).b || 0, 130) };
    }
    // dessin à la même échelle sur les deux axes (rotulage) : hauteur d'après la largeur, légende juste dessous, sans grand vide
    const { xaxis, yaxis } = layout;
    if (layout.showlegend !== false && yaxis?.scaleanchor && xaxis?.range && yaxis.range && div.clientWidth > 0) {
      const etendue = (axe) => Math.abs(axe.range[1] - axe.range[0]);
      const m = { l: 80, r: 80, t: 100, ...layout.margin };
      const dessin = Math.max(180, Math.min(340, ((div.clientWidth - m.l - m.r) * etendue(yaxis)) / etendue(xaxis)));
      layout.margin = { ...m, b: 90 };
      layout.height = Math.round(m.t + dessin + 90);
    }
    const [donnees, miseEnPage] = figureALaTaille(f.data, div.clientWidth > 0 && div.clientWidth < 480 ? couperEtroit(layout, div.clientWidth) : layout);
    // responsive: false : la largeur et la hauteur sont suivies par js/poignees.js
    // au doigt : aucune barre d'outils, glisser = déplacer la vue (et non tracer un cadre de zoom) ; le défilement vertical de la page reste libre (style.css, « Portable, tactile »)
    const doigt = matchMedia("(pointer: coarse)").matches;
    Plotly.react(div, donnees, Poignees.preparerFigure(div, doigt && miseEnPage.dragmode === undefined ? { ...miseEnPage, dragmode: "pan" } : miseEnPage), { responsive: false, displaylogo: false, displayModeBar: doigt ? false : "hover", scrollZoom: false }); // souris : barre d'outils au survol, molette réservée au défilement de la page
    if (!div.getAttribute("role")) { // figure = image pour un lecteur d'écran, avec son titre comme nom
      div.setAttribute("role", "img");
      const titre = (f.layout && f.layout.title && (f.layout.title.text || f.layout.title)) || "";
      if (typeof titre === "string" && titre && !div.getAttribute("aria-label")) div.setAttribute("aria-label", "Graphique : " + titre.replaceAll(" | ", ", ").replace(/<[^>]*>/g, " "));
    }
    if (!div._barre && div.dataset.sansImage === undefined && div.parentNode) { // une seule barre « Copier l'image » au-dessus de la figure
      div._barre = boutonImage(div, "graphique.png");
      const svg = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit", textContent: "Image vectorielle (SVG)" });
      svg.dataset.aide = "Enregistre le graphique en image vectorielle (.svg), à agrandir sans perte dans un compte rendu.";
      svg.addEventListener("click", async () => {
        try {
          const url = await Plotly.toImage(div, { format: "svg" });
          telecharger("graphique.svg", await (await fetch(url)).blob(), "image/svg+xml");
        } catch (e) { messageFlottant("Export SVG impossible : " + e.message, "erreur"); }
      });
      div._barre.prepend(svg);
      div.before(div._barre);
    }
    zoomDeuxDoigts(div);
    Poignees.suivreFigure(div);
  }

  // Zoom des figures Plotly cartésiennes : pincement à deux doigts (écran tactile) et pincement du pavé tactile (molette + Ctrl).
  // La molette seule reste réservée au défilement de la page ; un doigt déplace la vue (dragmode « pan » au tactile).
  function zoomDeuxDoigts(div) {
    if (div._zoomDoigts) return;
    div._zoomDoigts = true;
    const axesXY = () => {
      const fl = div._fullLayout;
      if (!fl || !fl.xaxis || !fl.xaxis.range || !fl.yaxis || !fl.yaxis.range) return null; // pas une figure cartésienne
      return fl;
    };
    // facteur k > 1 : on zoome (étendue divisée par k), autour du point (cx, cy) en pixels de la page
    const zoomer = (k, cx, cy) => {
      const fl = axesXY();
      if (!fl || !(k > 0) || !isFinite(k)) return;
      const rect = div.getBoundingClientRect();
      const maj = {};
      for (const [nom, vertical] of [["xaxis", false], ["yaxis", true]]) {
        const a = fl[nom];
        const [r0, r1] = a.range.map(Number);
        const longueur = a._length || 1, decalage = a._offset || 0;
        const pos = vertical ? (cy - rect.top - decalage) : (cx - rect.left - decalage);
        let f = vertical ? 1 - pos / longueur : pos / longueur;
        f = Math.min(1, Math.max(0, f));
        const c = r0 + f * (r1 - r0);
        maj[nom + ".range"] = [c - (c - r0) / k, c + (r1 - c) / k];
        maj[nom + ".autorange"] = false;
      }
      Plotly.relayout(div, maj);
    };
    div.addEventListener("wheel", (e) => {
      if (!e.ctrlKey || !axesXY()) return; // pincement du pavé tactile : Ctrl + molette
      e.preventDefault();
      zoomer(Math.exp(-e.deltaY * 0.01), e.clientX, e.clientY);
    }, { passive: false });
    const doigts = new Map();
    let dist0 = 0;
    const mesure = () => { const [a, b] = [...doigts.values()]; return { d: Math.hypot(a.x - b.x, a.y - b.y), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }; };
    div.addEventListener("pointerdown", (e) => {
      if (e.pointerType !== "touch") return;
      doigts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (doigts.size === 2) dist0 = mesure().d;
    }, true);
    div.addEventListener("pointermove", (e) => {
      if (!doigts.has(e.pointerId)) return;
      doigts.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (doigts.size !== 2 || !axesXY() || !(dist0 > 10)) return;
      const m = mesure();
      if (m.d > 10) { zoomer(m.d / dist0, m.x, m.y); dist0 = m.d; }
    }, true);
    for (const t of ["pointerup", "pointercancel", "pointerleave"]) div.addEventListener(t, (e) => { doigts.delete(e.pointerId); dist0 = doigts.size === 2 ? mesure().d : 0; }, true);
  }

  // Téléphone tourné pendant l'utilisation : les figures reprennent la mise en page de la nouvelle orientation.
  Poignees.couche.addEventListener("change", () => {
    for (const d of document.querySelectorAll(".js-plotly-plot")) if (d._figure) tracer(d, d._figure);
  });

  // Onglets : onglets = [{ id, titre, rendu(panneau) }] ; le rendu se fait à l'ouverture (Plotly a besoin d'un panneau visible).
  function onglets(barre, panneau, liste, actif) {
    const ouvrir = (id) => {
      for (const b of barre.children) {
        b.setAttribute("aria-selected", String(b.dataset.id === id));
        b.tabIndex = b.dataset.id === id ? 0 : -1;
        if (b.dataset.id === id) panneau.setAttribute("aria-labelledby", b.id);
      }
      panneau.replaceChildren();
      liste.find((o) => o.id === id).rendu(panneau);
    };
    barre.replaceChildren(...liste.map((o) => {
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("role", "tab");
      b.dataset.id = o.id;
      b.id = (barre.id || "onglets") + "-" + o.id;
      b.setAttribute("aria-controls", panneau.id || (panneau.id = (barre.id || "onglets") + "-panneau"));
      b.textContent = o.titre;
      b.addEventListener("click", () => ouvrir(o.id));
      return aide(b);
    }));
    if (!barre._clavier) { // écouteur posé une fois, même si la barre est refaite à chaque calcul
      barre._clavier = true;
      barre.addEventListener("keydown", (e) => {
        const tous = [...barre.children];
        const i = tous.indexOf(document.activeElement);
        const vers = { ArrowRight: (i + 1) % tous.length, ArrowLeft: (i - 1 + tous.length) % tous.length, Home: 0, End: tous.length - 1 }[e.key];
        if (i < 0 || vers === undefined) return;
        e.preventDefault();
        tous[vers].click();
        tous[vers].focus();
      });
    }
    ouvrir(liste.some((o) => o.id === actif) ? actif : liste[0].id);
  }

  // Boutons « data-simple » (ajout, suppression, enregistrement) : le second clic d'un double-clic est ignoré.
  document.addEventListener("click", (e) => {
    if (e.detail > 1 && e.target.closest("[data-simple]")) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);

  function telecharger(nomFichier, contenu, type = "application/json") {
    const url = URL.createObjectURL(new Blob([contenu], { type }));
    const a = document.createElement("a");
    a.href = url;
    a.download = nomFichier;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    messageFlottant("Fichier enregistré : " + nomFichier);
  }

  // Nombre venu d'une table JSON écrit à la française (« 0,8 ») ; case absente → vide.
  const fr = (v) => (v === null || v === undefined ? "" : String(v).replace(".", ","));

  // Liste déroulante remplie : options = [[valeur, texte], …].
  function remplir(select, options, valeur) {
    select.replaceChildren(...options.map(([v, t]) => Object.assign(document.createElement("option"), { value: v, textContent: t })));
    if (valeur !== undefined) select.value = String(valeur);
    return select;
  }

  // Tableau de valeurs de plages (data/iso286.json) : {plages, colonnes} → table, colonnes choisies.
  function matrice(t, noms, premiere = "Plage de cote (mm)") {
    return tableau({ entetes: [premiere, ...noms], lignes: t.plages.map((p, i) => [p, ...noms.map((n) => fr(t.colonnes[n][i]))]) });
  }

  // Paquets Python lourds, chargés à la première utilisation seulement (ex. jinja2 pour le dossier de validation).
  const paquets = (noms) => demande("paquets", { noms });

  // Paquet Python pur absent de Pyodide, pris sur PyPI à la première utilisation (ex. openpyxl pour l'export Excel).
  const pip = (nom) => demande("pip", { nom });

  // Code Python exécuté dans le moteur (essais, console) : await App.python("1 + 1").
  const python = (code) => demande("python", { code });

  // ---------- pages et démarrage ----------

  function enregistrerPage(page) {
    pages.push(page);
  }

  // Bandeau d'état en haut de page : texte vide → bandeau caché ; pas (1 à 4) → barre d'avancement du démarrage.
  function etat(texte, pas) {
    $("etat").className = "message info";
    $("etat-texte").textContent = texte;
    $("etat").hidden = !texte;
    $("avance").hidden = !pas;
    if (pas) $("avance").value = pas;
  }

  const UTILISENT_ETUDE = ["mecanisme"]; // pages qui travaillent sur l'étude de la page Étude
  // regroupées sous « Tolérances », dans l'ordre de la sous-barre
  const TOLERANCES = ["arbrealesage", "ajustement", "iso286", "generales", "geometriques", "filetage", "rugosite", "rotulage", "angles"];
  const AIDES = ["assistant", "exemples", "materiaux", "validation", "sources"]; // regroupées sous « Aides »
  const FAMILLES = { tolerances: TOLERANCES, aides: AIDES }; // entrées de la barre qui ont leur liste de pages
  // Sommaire de la page Étude : [élément, titre]. Un élément « page-… » déclaré avec dans: "analyser" est un bloc de la page.
  const SOMMAIRE = [["b-depart", "Départ"], ["b-condition", "Condition"], ["b-maillons", "Maillons"], ["resultats", "Résultats"],
    ["page-repartir", "Optimiser"], ["page-comparer", "Comparer"], ["page-dossier", "Dossier"]];
  const dernieres = Object.fromEntries(Object.entries(FAMILLES).map(([f, ids]) => [f, ids[0]])); // dernière page vue de chaque liste
  const famille = (id) => Object.keys(FAMILLES).find((f) => FAMILLES[f].includes(id));
  let courante = "accueil";

  const haut = (id) => {
    const p = pages.find((x) => x.id === id);
    return p && p.dans ? p.dans : famille(id) || id;
  };

  // Un graphique tracé pendant que sa page était cachée a une largeur par défaut : on l'ajuste quand il devient visible.
  function ajusterGraphiques(racine) {
    for (const g of racine.querySelectorAll(".js-plotly-plot")) Poignees.ajuster(g);
  }

  function allerBandeau(el) {
    if (el.hidden) return;
    el.open = true;
    const col = $("etude-resultat");
    if (etudeCote() && col.contains(el)) {
      // Étude côte à côte : le résultat est dans la colonne collante de droite, qui défile seule ; la page ne bouge
      // que si l'étude est encore plus bas, ou si la colonne est remontée avec la fin de l'étude (depuis Optimiser, Comparer
      // ou Dossier, plus bas) : juste assez pour que la colonne retrouve sa place sous la barre
      const r = $("etude").getBoundingClientRect(), barre = $("barre").offsetHeight, place = barre + col.offsetHeight + 8;
      if (r.top > innerHeight / 2) window.scrollTo({ top: scrollY + r.top - barre - 8, behavior: "smooth" });
      else if (r.bottom < place) window.scrollTo({ top: scrollY + r.bottom - place, behavior: "smooth" });
      col.scrollTo({ top: el.getBoundingClientRect().top - col.getBoundingClientRect().top + col.scrollTop - 8, behavior: "smooth" });
      return;
    }
    el.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // Préparation des pages (page.apres) : celles de départ avant d'activer le site, les autres en arrière-plan, une par une.
  // Une page ouverte avant d'être prête est préparée tout de suite (même promesse : jamais deux fois).
  const pretes = new Set(), enCours = new Map();
  function preparer(page) {
    if (!enCours.has(page.id)) {
      enCours.set(page.id, (async () => {
        await page.apres(pont);
        const zone = ZONES.find((z) => z[0] === "page-" + page.id);
        if (zone) { try { diviser(zone); } catch (e) { console.warn("Page à deux volets indisponible :", zone[0], e); } } // une page qui ne s'y prête pas reste comme avant
        pretes.add(page.id);
        if (page.dans && page.afficher && $("page-" + page.id).open) page.afficher(); // bloc déjà ouvert : mise à jour d'après l'étude
      })());
    }
    return enCours.get(page.id);
  }
  const reposNavigateur = () => new Promise((fin) => (window.requestIdleCallback ? requestIdleCallback(fin, { timeout: 400 }) : setTimeout(fin, 30)));

  let courantePrecedente = null;
  // defiler : faux quand l'appelant place lui-même la page ; focus : faux pour un saut à l'intérieur de la page Étude ;
  // remplacer : l'adresse remplace l'entrée courante de l'historique au lieu d'en ajouter une.
  function afficherPage(id, { defiler = true, focus = true, remplacer = false } = {}) {
    noterAdresse(remplacer); // avant tout changement : la position quittée est gardée
    const page = pages.find((p) => p.id === id);
    const bloc = page && !page.module ? $("page-" + id) : null;
    if (page && bloc && !pretes.has(id) && !bloc.inert) {
      // page pas encore préparée (elle attend peut-être Python) : affichée tout de suite, inactive jusqu'à ce qu'elle soit prête
      bloc.inert = true;
      bloc.setAttribute("aria-busy", "true");
      if (calculPret) etat("Préparation de la page…");
      preparer(page).then(() => {
        bloc.inert = false;
        bloc.removeAttribute("aria-busy");
        if (calculPret && !panneMoteur) etat("");
      }, (e) => {
        bloc.inert = false;
        bloc.removeAttribute("aria-busy");
        $("etat").hidden = false;
        $("etat").className = "message erreur";
        $("etat-texte").textContent = "Cette page n'a pas pu se préparer : " + e;
      });
    }
    const ecran = page && page.dans ? page.dans : id; // les blocs de l'étude s'affichent dans la page Étude
    const avant = pages.find((p) => p.id === courante);
    const autreEcran = ecran !== ((avant && avant.dans) || courante);
    for (const p of pages) if (!p.dans && !p.module) $("page-" + p.id).hidden = p.id !== ecran;
    if (defiler && autreEcran && !(page && page.dans)) window.scrollTo({ top: 0, behavior: "instant" }); // nouvelle page : en haut
    if (famille(id)) dernieres[famille(id)] = id;
    courante = id;
    $("etude-cours").hidden = !(actif && UTILISENT_ETUDE.includes(id));
    if (!$("etude-cours").hidden) {
      const p = exposition.analyser.probleme();
      $("etude-texte").textContent = `Étude en cours : « ${p.condition.nom || "sans nom"} », ${p.maillons.length} maillon(s).`;
    }
    majMenu();
    if (actif && focus && courantePrecedente !== id) { // navigation : le focus va au titre de la page (lecteur d'écran, clavier)
      const h = [...$("page-" + (page && page.dans ? id : ecran)).querySelectorAll("h2, summary h2")].find((x) => x.offsetParent !== null);
      if (h) { h.tabIndex = -1; h.focus({ preventScroll: true }); }
    }
    courantePrecedente = id;
    document.title = (page && id !== "accueil" ? page.titre + " · " : "") + "Chaînes de cotes 1D";
    requestAnimationFrame(() => ajusterGraphiques($("page-" + ecran)));
    if (page && page.dans) {
      if (exposition.analyser) exposition.analyser.guide(false); // un bloc d'étude se lit en mode expert
      const el = $("page-" + id);
      el.open = true;
      if (page.afficher) page.afficher();
      if (defiler) requestAnimationFrame(() => allerBandeau(el));
    } else if (page && page.afficher) page.afficher(); // la page se remet à jour d'après l'étude en cours
  }

  // Saut vers un bloc de la page Étude (sommaire, recherche) : même chemin que les pages ; en mode guidé, l'étape du bloc
  // s'ouvre. Faux si le bloc n'a encore rien à montrer.
  function allerSection(id) {
    if (courante !== "analyser") afficherPage("analyser", { focus: false });
    const el = $(id);
    if (!el || el.hidden) return false;
    exposition.analyser.montrerEtape(el);
    if (el.tagName === "DETAILS") el.open = true;
    requestAnimationFrame(() => allerBandeau(el));
    return true;
  }

  // ---------- adresses : une par page (« #/exemples »), pour « Précédent », « Suivant », l'actualisation et les favoris ----------

  // Une adresse ne désigne qu'un écran (page, mode, étape), jamais l'étude. « #etude=… » (étude partagée) est lue par chaine.js.
  const ADRESSES = { accueil: "", analyser: "#/etude", repartir: "#/etude/optimiser", comparer: "#/etude/comparer", dossier: "#/etude/dossier", angles: "#/rotulage/convertir" };
  const adressePage = (id) => ADRESSES[id] ?? "#/" + id;
  const urlDe = (ancre) => location.pathname + location.search + ancre;
  const nouvelleEntree = () => performance.timeOrigin + performance.now();

  function adresseCourante() {
    const etape = courante === "analyser" ? exposition.analyser?.etape() : null;
    return etape === null || etape === undefined ? adressePage(courante) : "#/etude/etape-" + (etape + 1);
  }

  // { page, etape } désigné par une ancre ; null : adresse inconnue.
  function lireAdresse(ancre) {
    const a = ancre.replace(/\/+$/, "");
    if (a === "" || a === "#") return { page: "accueil" };
    const e = /^#\/etude\/etape-([1-5])$/.exec(a);
    if (e) return { page: "analyser", etape: Number(e[1]) - 1 };
    const p = pages.find((x) => !x.module && adressePage(x.id) === a);
    return p ? { page: p.id } : null;
  }

  let routage = false; // l'adresse suit l'écran (après la préparation de l'accueil et de l'étude)
  let entree = 0; // entrée de l'historique affichée
  let enAttente = null; // changement à inscrire : { y, titre, remplacer }
  const defilements = new Map(); // position de défilement de chaque entrée quittée

  // À appeler AVANT de changer de page, de mode ou d'étape : une seule entrée par geste, même s'il change plusieurs choses.
  function noterAdresse(remplacer = false) {
    if (!routage) return;
    if (!enAttente) {
      enAttente = { y: scrollY, titre: document.title, remplacer };
      queueMicrotask(ecrireAdresse);
    } else if (remplacer) enAttente.remplacer = true;
  }

  function ecrireAdresse() {
    const { y, titre, remplacer } = enAttente;
    enAttente = null;
    const ancre = adresseCourante();
    if (ancre === location.hash) return; // même écran : pas de nouvelle entrée
    if (remplacer) { history.replaceState({ cc: entree, y: 0 }, "", urlDe(ancre)); return; }
    const nouveau = document.title;
    document.title = titre; // l'entrée quittée garde son titre dans l'historique du navigateur
    history.replaceState({ cc: entree, y }, "");
    defilements.set(entree, y);
    entree = nouvelleEntree();
    history.pushState({ cc: entree, y: 0 }, "", urlDe(ancre));
    document.title = nouveau;
  }

  // Affiche l'écran désigné par l'adresse (ouverture, « Précédent », « Suivant », adresse tapée), sans créer d'entrée.
  // y : position à retrouver ; null : arrivée normale sur la page.
  function ouvrirAdresse(y = null) {
    let cible = lireAdresse(location.hash);
    if (!cible) { // adresse inconnue : accueil
      cible = { page: "accueil" };
      history.replaceState(history.state, "", urlDe(""));
    }
    routage = false;
    try {
      afficherPage(cible.page, { defiler: y === null });
      if (cible.page === "analyser") exposition.analyser.ouvrirEtape(cible.etape ?? null);
    } finally { routage = true; }
    if (y !== null) requestAnimationFrame(() => requestAnimationFrame(() => window.scrollTo({ top: y, behavior: "instant" })));
  }

  function suivreHistorique() {
    history.scrollRestoration = "manual";
    entree = history.state?.cc ?? nouvelleEntree();
    history.replaceState({ cc: entree, y: 0 }, "");
    window.addEventListener("popstate", () => {
      if (!routage) return;
      defilements.set(entree, scrollY);
      const etat = history.state;
      entree = etat?.cc ?? nouvelleEntree();
      if (!etat) history.replaceState({ cc: entree, y: 0 }, "");
      const ancre = location.hash;
      if (ancre.startsWith("#etude=")) return; // étude partagée : ouverte par chaine.js
      if (ancre && !ancre.startsWith("#/") && document.getElementById(ancre.slice(1))) return; // ancre interne : même page
      ouvrirAdresse(defilements.get(entree) ?? etat?.y ?? 0);
    });
  }

  // Remet à jour les blocs ouverts de l'étude (Optimiser, Comparer, Dossier) d'après l'étude en cours.
  function majBlocs() {
    for (const p of pages) if (p.dans && p.afficher && pretes.has(p.id) && $("page-" + p.id).open) p.afficher();
  }

  // Menu qui défile (téléphone) : un fondu sur le bord signale ce qui dépasse, et l'entrée courante se centre.
  function indiceDefilement(barre) {
    const maj = () => {
      barre.classList.toggle("fondu-gauche", barre.scrollLeft > 4);
      barre.classList.toggle("fondu-droite", barre.scrollLeft + barre.clientWidth < barre.scrollWidth - 4);
    };
    if (!barre._indice) { barre._indice = true; barre.addEventListener("scroll", maj, { passive: true }); window.addEventListener("resize", maj); }
    const a = barre.querySelector('[aria-current="true"]');
    // positions comptées depuis la rangée elle-même : sur une ligne partagée (téléphone tourné), elle ne part pas du bord
    if (a && barre.scrollWidth > barre.clientWidth) barre.scrollLeft = Math.max(0, a.offsetLeft - barre.offsetLeft - (barre.clientWidth - a.offsetWidth) / 2);
    maj();
  }

  // Barre fixe en haut : Accueil, Étude, Mécanisme, Tolérances, Aides ; dessous, le sommaire de l'étude ou la liste des
  // pages de l'entrée (Tolérances, Aides).
  let boutonFichier = null; // créé une fois par menu() ; majMenu() le remet dans la barre à chaque reconstruction
  function majMenu() {
    const h = haut(courante);
    for (const b of document.querySelectorAll("#menu .principal button")) b.setAttribute("aria-current", String(b.dataset.id === h));
    const sous = document.querySelector("#menu .sous");
    const bouton = (texte, clic, enCoursDAffichage) => {
      const b = Object.assign(document.createElement("button"), { type: "button", textContent: texte, disabled: !actif });
      b.setAttribute("aria-current", String(enCoursDAffichage));
      b.addEventListener("click", clic);
      return b;
    };
    sous.hidden = h !== "analyser" && !FAMILLES[h];
    if (sous.dataset.pour !== h) { sous.dataset.pour = h; sous.scrollLeft = 0; } // autre liste : « Calculer » reste en vue
    if (h === "analyser") {
      const calculer = bouton("Calculer", () => exposition.analyser.calculer(), false); // toujours sous la main, où que l'on soit dans la page
      calculer.classList.add("primaire", "calculer-barre");
      calculer.title = "Calcule l'étude (Ctrl+Entrée)";
      // interrupteur « Guidé / Libre / Expert », à côté de « Calculer » (visible aussi sur téléphone)
      const pageEtude = $("page-analyser");
      const modeActuel = pageEtude.classList.contains("guidee") ? "guide" : pageEtude.classList.contains("libre") ? "libre" : "expert";
      const modes = Object.assign(document.createElement("div"), { className: "modes" });
      modes.setAttribute("role", "group");
      modes.setAttribute("aria-label", "Mode d'affichage de l'étude");
      modes.append(...[["guide", "Guidé", "Une étape à la fois, avec des explications."], ["libre", "Libre", "Les maillons se dessinent à la souris sur un plan, à côté du tableau."], ["expert", "Expert", "Toute l'étude sur une seule page."]].map(([mode, titre, bulle]) => {
        const libreIndispo = mode === "libre" && !(exposition.analyser && exposition.analyser.libreDispo && exposition.analyser.libreDispo()); // script absent ou deux cotes condition
        const b = Object.assign(document.createElement("button"), { type: "button", textContent: titre, title: bulle, disabled: !actif || libreIndispo });
        b.dataset.mode = mode;
        b.setAttribute("aria-pressed", String(mode === modeActuel));
        b.addEventListener("click", () => {
          if (courante !== "analyser") afficherPage("analyser"); // depuis Optimiser, Comparer ou Dossier
          exposition.analyser.basculerMode(mode);
        });
        return b;
      }));
      boutonFichier.disabled = !actif;
      sous.replaceChildren(calculer, boutonFichier, modes, ...SOMMAIRE.map(([cible, titre]) => {
        const b = bouton(titre, () => {
          const page = pages.find((p) => "page-" + p.id === cible);
          if (page) afficherPage(page.id);
          else allerSection(cible);
        }, false);
        b.dataset.cible = cible; // clé de la phrase d'infobulle (AIDES_NAVIGATION)
        return b;
      }));
    } else if (FAMILLES[h]) {
      sous.replaceChildren(...FAMILLES[h].map((id) => {
        const b = bouton(pages.find((p) => p.id === id).titre, () => { afficherPage(id); window.scrollTo(0, 0); }, id === courante);
        b.dataset.page = id;
        return b;
      }));
    }
    if (h === "analyser" && actif) exposition.analyser.majBoutonsCalcul();
    majPrimaire();
    indiceDefilement(document.querySelector("#menu .principal"));
    if (!sous.hidden) indiceDefilement(sous);
  }

  // Un seul bouton mis en avant : celui de la barre passe en secondaire quand le « Calculer » de la page (ou d'« Optimiser
  // les tolérances ») est à l'écran, et en mode guidé (le parcours met en avant l'action de l'étape).
  const calculerEnVue = new Set();
  function majPrimaire() {
    const b = document.querySelector("#menu .calculer-barre");
    if (!b) return;
    const second = calculerEnVue.size > 0 || (!$("page-analyser").hidden && $("page-analyser").classList.contains("guidee"));
    b.classList.toggle("primaire", !second);
    b.classList.toggle("secondaire", second);
  }
  let observateurCalculer = null;
  function suivreCalculer() { // refait quand la barre change de hauteur : un bouton caché dessous ne compte pas
    observateurCalculer?.disconnect();
    calculerEnVue.clear();
    observateurCalculer = new IntersectionObserver((vus) => {
      for (const v of vus) {
        if (v.isIntersecting && v.intersectionRatio >= 0.5) calculerEnVue.add(v.target);
        else calculerEnVue.delete(v.target);
      }
      majPrimaire();
    }, { rootMargin: `-${$("barre").offsetHeight}px 0px 0px 0px`, threshold: [0, 0.5] });
    for (const id of ["calculer", "rp-calculer"]) observateurCalculer.observe($(id));
  }

  function menu() {
    const entrees = [["accueil", "Accueil", "Présentation et points de départ."], ["analyser", "Étude", "Saisir une chaîne de cotes et la calculer."],
      ["mecanisme", "Mécanisme", "Calculer d'un coup plusieurs chaînes d'un même assemblage."],
      ["tolerances", "Tolérances", "Ajustements ISO 286, tolérances générales et géométriques, filetage, rugosité, rotulage et angles."],
      ["aides", "Aides", "Assistant de chaîne, exemples, matériaux, validation du calcul et sources de toute l'application."]];
    const principal = document.createElement("div");
    principal.className = "principal";
    principal.append(...entrees.map(([id, titre, bulle]) => {
      const b = Object.assign(document.createElement("button"), { type: "button", innerHTML: icone(id) + `<span class="nom">${titre}</span>`, disabled: id !== "accueil" }); // icône et titre : textes écrits ici
      b.dataset.id = id;
      b.dataset.aide = bulle;
      b.addEventListener("click", () => { afficherPage(dernieres[id] || id); window.scrollTo(0, 0); });
      return b;
    }));
    // réglages d'affichage dans le menu « ⋯ » : taille (trois choix exclusifs), thème, puis le lien de téléchargement
    const reglages = $("menu-reglages");
    const theme = Object.assign(document.createElement("button"), { type: "button", className: "theme" });
    theme.setAttribute("role", "menuitem");
    theme.tabIndex = -1;
    const majTheme = () => { theme.innerHTML = icone("theme") + (sombre() ? "Thème clair" : "Thème sombre"); };
    theme.addEventListener("click", () => poserTheme(sombre() ? "light" : "dark"));
    document.addEventListener("themechange", majTheme);
    majTheme();
    const tailles = TAILLES.map(([id, nom]) => {
      const b = Object.assign(document.createElement("button"), { type: "button", textContent: "Taille : " + nom.toLowerCase() });
      b.setAttribute("role", "menuitemradio");
      b.tabIndex = -1;
      b.dataset.taille = id;
      b.addEventListener("click", () => poserTaille(id));
      return b;
    });
    const majTaille = () => { for (const b of tailles) b.setAttribute("aria-checked", String(b.dataset.taille === tailleCourante())); };
    document.addEventListener("affichagechange", majTaille);
    majTaille();
    reglages.prepend(...tailles, theme);
    menuDeroulant($("reglages"), reglages);
    // menu « Fichier » : ouvrir, enregistrer, partager ; ses entrées sont dans index.html, leurs actions dans js/chaine.js
    boutonFichier = Object.assign(document.createElement("button"), { type: "button", id: "fichier-menu", className: "fichier-barre", textContent: "Fichier" });
    boutonFichier.setAttribute("aria-haspopup", "menu");
    boutonFichier.setAttribute("aria-expanded", "false");
    boutonFichier.setAttribute("aria-controls", "menu-fichier");
    boutonFichier.title = "Ouvrir une étude, l'enregistrer, copier le lien ou le texte pour une IA (Ctrl+O, Ctrl+S)";
    menuDeroulant(boutonFichier, $("menu-fichier"));
    const sous = document.createElement("div");
    sous.className = "sous";
    sous.hidden = true;
    $("menu").hidden = false;
    $("menu").replaceChildren(principal, sous);
  }

  // Bandeaux repliables : l'état ouvert / replié de chacun est gardé dans ce navigateur ; l'ouverture d'un bloc le met à jour.
  function bandeaux() {
    let memo = {};
    try { memo = JSON.parse(localStorage.getItem("chainecotes.bandeaux") || "{}"); } catch (e) { memo = {}; }
    for (const d of document.querySelectorAll("details.bandeau")) {
      if (d.id in memo) d.open = memo[d.id];
      d.addEventListener("toggle", () => {
        if (!d.dataset.survol) { // un bloc seulement déplié au survol n'est pas gardé ouvert
          memo[d.id] = d.open;
          try { localStorage.setItem("chainecotes.bandeaux", JSON.stringify(memo)); } catch (e) { /* stockage bloqué : sans mémoire */ }
        }
        const page = pages.find((p) => p.dans && "page-" + p.id === d.id);
        if (d.open) ajusterGraphiques(d);
        if (d.open && page && page.afficher && pretes.has(page.id)) page.afficher();
      });
    }
  }

  // Rangée de boutons d'accès rapide d'une page à blocs repliables, collée sous la barre (style.css, .acces-sections).
  // page : élément de la page (reçoit la classe « avec-acces ») ; apres : élément après lequel la rangée est insérée ;
  // sections : [{ id: id du <details class="bandeau">, libelle: texte court du bouton, aide: une phrase au survol et au focus }] ;
  // nom : nom du groupe pour les lecteurs d'écran. Un bouton ouvre le bloc (l'état est mémorisé par bandeaux()) et y défile ;
  // il se masque quand son bloc est masqué (hidden sur le bloc ou un parent dans la page). Renvoie la rangée.
  function accesSections(page, apres, sections, nom) {
    const rangee = document.createElement("div");
    rangee.className = "acces-sections";
    rangee.setAttribute("role", "group");
    rangee.setAttribute("aria-label", nom || "Aller à une section de la page");
    const cibles = sections.map((s) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "primaire";
      b.textContent = s.libelle;
      if (s.aide) b.dataset.aide = s.aide; // bulle commune du site (survol et focus clavier)
      const titre = $(s.id)?.querySelector("summary");
      if (s.aide && titre && !titre.dataset.aide && !titre.querySelector("[data-aide]")) titre.dataset.aide = s.aide; // la même phrase sur le titre du bloc
      b.addEventListener("click", () => {
        const bloc = $(s.id);
        if (!bloc || b.hidden) return;
        bloc.open = true;
        bloc.querySelector("summary").focus({ preventScroll: true });
        bloc.scrollIntoView({ behavior: "smooth", block: "start" });
      });
      rangee.append(b);
      return [b, s.id];
    });
    const masque = (el) => { for (let n = el; n && n !== page; n = n.parentElement) if (n.hidden) return true; return false; };
    const majVisibles = () => {
      for (const [b, id] of cibles) { const m = !$(id) || masque($(id)); if (b.hidden !== m) b.hidden = m; }
      const tous = cibles.every(([b]) => b.hidden);
      if (rangee.hidden !== tous) rangee.hidden = tous;
    };
    // ses propres changements (boutons, rangée) ne relancent pas la mise à jour
    new MutationObserver((l) => { if (l.some((m) => !rangee.contains(m.target))) majVisibles(); }).observe(page, { attributes: true, attributeFilter: ["hidden"], subtree: true });
    // la rangée collée cache le haut de la page : un bloc atteint s'arrête sous elle (--acces-h, lu par style.css)
    new ResizeObserver(() => page.style.setProperty("--acces-h", rangee.offsetHeight ? rangee.offsetHeight + 8 + "px" : "")).observe(rangee);
    page.classList.add("avec-acces");
    apres.after(rangee);
    majVisibles();
    return rangee;
  }

  // Ouverture et fermeture glissées d'un bloc repliable (style.css) : seulement le temps d'un geste de l'utilisateur.
  function glisser(d) {
    clearTimeout(d.finGlisse);
    d.classList.add("glissant");
    d.finGlisse = setTimeout(() => d.classList.remove("glissant"), 300);
  }

  // Blocs repliables, à la souris : un titre survolé un instant déplie son bloc. Il se replie quand la souris repart par le
  // haut ou le côté (jamais vers le bas : la page sauterait sous le pointeur) ; un clic le garde ouvert. Au doigt : inchangé.
  function depliageAuSurvol() {
    let titre = null, attente = 0;
    const annuler = () => { clearTimeout(attente); titre = null; };
    const revenir = (e) => clearTimeout(e.currentTarget.repli);
    const quitter = (e) => {
      const d = e.currentTarget;
      if (!d.dataset.survol || e.clientY >= d.getBoundingClientRect().bottom - 1) return;
      d.repli = setTimeout(() => { if (d.dataset.survol) { delete d.dataset.survol; glisser(d); d.open = false; } }, 400);
    };
    const garder = (d) => {
      clearTimeout(d.repli);
      delete d.dataset.survol;
      if (d.classList.contains("bandeau")) d.dispatchEvent(new Event("toggle")); // son état ouvert est alors mémorisé
    };
    document.addEventListener("pointermove", (e) => { // un vrai mouvement : un titre qui défile sous la souris ne s'ouvre pas
      if (e.pointerType !== "mouse" || e.buttons) return;
      const s = e.target.closest("summary");
      if (s === titre) return;
      annuler();
      titre = s;
      const d = s && s.parentElement;
      if (!d || d.open) return;
      attente = setTimeout(() => {
        if (!s.matches(":hover")) return;
        d.dataset.survol = "1";
        glisser(d);
        d.open = true;
        d.addEventListener("pointerleave", quitter);
        d.addEventListener("pointerenter", revenir);
      }, 300);
    });
    document.documentElement.addEventListener("pointerleave", annuler);
    document.addEventListener("wheel", () => clearTimeout(attente), { passive: true });
    document.addEventListener("click", (e) => {
      clearTimeout(attente);
      const s = e.target.closest("summary");
      if (s && s.parentElement.dataset.survol) { e.preventDefault(); garder(s.parentElement); }
      else if (s) glisser(s.parentElement); // clic ou touche sur un titre
    }, true);
    // Cliquer ou saisir dans le contenu : le bloc ne doit plus se refermer.
    for (const ev of ["pointerdown", "focusin"]) document.addEventListener(ev, (e) => {
      for (let d = e.target.closest("details[data-survol]"); d; d = d.parentElement.closest("details[data-survol]")) {
        if (!d.querySelector(":scope > summary").contains(e.target)) garder(d);
      }
    }, true);
  }

  // Partager le site et le projet :feuille de partage du téléphone (Messages, WhatsApp, Mail, AirDrop…) ; sur ordinateur, les liens sont copiés.
  async function partagerSite() {
    const texte = "Chaînes de cotes 1D : calcul de chaînes de cotes (pire des cas, statistique, Monte-Carlo) dans le navigateur.\nSite : https://theo33-oss.github.io/chaines-de-cotes-1D/\nProjet : https://github.com/theo33-oss/chaines-de-cotes-1D";
    if (navigator.share) {
      try { await navigator.share({ title: "Chaînes de cotes 1D", text: texte }); } catch (e) { if (e && e.name !== "AbortError") messageFlottant("Partage impossible : " + e.message, "erreur"); }
      return;
    }
    const ok = await copier(texte);
    messageFlottant(ok ? "Liens du site et du projet copiés : collez-les dans votre message." : "Copie impossible : le navigateur refuse l'accès au presse-papiers.", ok ? "succes" : "erreur");
  }

  // « Actualiser le site » : efface les copies gardées (service worker, caches) et recharge en contournant le cache.
  async function actualiserSite() {
    // l'adresse github.io est partagée avec d'autres projets (MecaStruct…) : on ne touche qu'au service worker et aux caches de ce site
    const ici = new URL("./", location.href).href;
    try { for (const r of await navigator.serviceWorker.getRegistrations()) if (r.scope === ici) await r.unregister(); } catch (e) { /* pas de service worker */ }
    try { for (const n of await caches.keys()) if (n.startsWith("chainecotes-") && n !== "chainecotes-cdn") await caches.delete(n); } catch (e) { /* pas de cache */ } // Python compilé compris
    location.replace(location.pathname + "?maj=" + Date.now() + location.hash);
  }

  // Compare le numéro de build de cette page à celui de la page en ligne : si elles diffèrent, un bandeau propose d'actualiser.
  async function verifierMiseAJour(build) {
    if (!build || !/^https?:$/.test(location.protocol)) return;
    try {
      const rep = await fetch("version.txt?verif=" + Date.now(), { cache: "no-store" });
      const enLigne = rep.ok ? (await rep.text()).trim() : "";
      if (!/^[0-9a-f]{8}$/.test(enLigne) || enLigne === build) return;
      const bandeau = Object.assign(document.createElement("p"), { className: "message avertissement", textContent: `Une version plus récente du site est disponible (cette page : ${build}, en ligne : ${enLigne}). ` });
      bandeau.setAttribute("role", "status");
      bandeau.append(Object.assign(document.createElement("button"), { type: "button", className: "primaire", textContent: "Actualiser le site", onclick: actualiserSite }));
      document.querySelector("main").prepend(bandeau);
    } catch (e) { /* hors ligne : rien à comparer */ }
  }

  // Bibliothèques tierces (Plotly, Pyodide) : chargées par le script, pas par la page, pour que le menu et l'accueil s'affichent
  // tout de suite au lieu d'attendre ces gros fichiers. Empreinte « integrity » : le navigateur refuse un fichier modifié.
  const BIBLIOTHEQUES = {
    // version « basic » de Plotly : courbes, barres et secteurs, les seuls graphiques du site, pour un quart du poids
    plotly: ["https://cdn.jsdelivr.net/npm/plotly.js-basic-dist-min@3.0.1/plotly-basic.min.js", "sha384-f7DYOxgF8vFtWQJTH76yjeKSWvD1nr0M+XqZKbw8A11Af7XsTqZmRBvxrUcTgYW9"],
    pyodide: ["https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.js", "sha384-0Tw0jFeRF+UzB1HbzjzDi5ZNMyMclQPHmYkEquv9V+lAj/rZBHxu1c35Uq28kDPo"],
  };
  const chargees = {};
  function bibliotheque(nom) {
    chargees[nom] = chargees[nom] || new Promise((ok, ko) => {
      const [src, integrity] = BIBLIOTHEQUES[nom];
      const s = Object.assign(document.createElement("script"), { src, integrity, crossOrigin: "anonymous" });
      s.onload = () => ok();
      s.onerror = () => { delete chargees[nom]; ko(new Error(`${nom} n'a pas pu être chargé (connexion ou bloqueur de contenu)`)); };
      document.head.append(s);
    });
    return chargees[nom];
  }

  // ---------- pages à deux volets : saisie à gauche, résultat à droite, largeur réglable ----------

  // Sur grand écran, la saisie d'une page et son résultat se mettent côte à côte, avec un séparateur à glisser (flèches, double-clic :
  // moitié-moitié) et un bouton « Côte à côte / Empilé ». Choix gardés par page. Les blocs sont déplacés, pas copiés : leurs écouteurs restent.
  const ZONES = [
    // [page, élément qui porte le contenu (null : la page elle-même), résultat, clé de mémoire, libellé]
    ["page-comparer", "cmp-comparatif", "cmp-sortie", "comparer", "la comparaison"],
    ["page-repartir", null, "rp-resultat", "repartir", "l'optimisation"],
    ["page-mecanisme", null, "mc-resultat", "mecanisme", "le mécanisme"],
    ["page-assistant", null, "as-resultat", "assistant", "l'assistant"],
    ["page-arbrealesage", null, "aa-resultat", "arbrealesage", "l'ajustement"],
    ["page-ajustement", null, "aj-resultat", "ajustement", "l'ajustement"],
    ["page-rotulage", "ro-liaison", "ro-resultat", "rotulage", "le rotulage"],
    ["page-filetage", null, "fil-resultat", "filetage", "le filetage"],
    ["page-dossier", null, "dos-resultat", "dossier", "le dossier"],
  ];

  // Seuils (en rem : ils suivent la taille d'affichage) : 73 rem = 1200 px d'écran en taille normale, 100 rem = 1600 px.
  // Dans la colonne de gauche de l'étude côte à côte, le schéma ne passe à côté du tableau des maillons qu'à partir de
  // 96 rem : en dessous, le tableau serait rogné (il défilerait de côté).
  const SEUIL_VOLETS = 73, SEUIL_ETUDE = 100, SEUIL_SCHEMA_COTE = 96;

  function diviser([idPage, idHote, idResultat, cle, quoi]) {
    const page = $(idPage), resultat = $(idResultat);
    if (!page || !resultat) return;
    const hote = idHote ? $(idHote) : page;
    const enfants = [...hote.children].filter((x) => x.tagName !== "SUMMARY");
    if (!enfants.includes(resultat)) return; // le résultat doit être un bloc direct de la page : sinon elle reste comme avant
    const zone = document.createElement("div");
    zone.className = "zone-divisee";
    zone.id = "zone-" + cle;
    const barre = document.createElement("div");
    barre.className = "zone-barre ligne";
    const sep = document.createElement("div");
    sep.id = "sep-" + cle;
    sep.className = "zone-sep";
    sep.setAttribute("role", "separator");
    sep.setAttribute("aria-orientation", "vertical");
    sep.setAttribute("aria-label", `Largeur de la saisie et du résultat de ${quoi} : glisser, flèches gauche et droite, double-clic pour moitié-moitié`);
    sep.setAttribute("aria-valuemin", "25");
    sep.setAttribute("aria-valuemax", "75");
    sep.tabIndex = 0;
    sep.title = "Glisser pour changer la largeur (double-clic : moitié-moitié)";
    sep.innerHTML = '<span aria-hidden="true">⋮</span>';
    for (const e of enfants) zone.append(e);
    resultat.before(sep);
    zone.prepend(barre);
    hote.append(zone);
    volets(zone, sep, barre, cle, 50);
    // le résultat apparaît (hidden retiré) : la colonne de droite n'existe que s'il y a quelque chose à y mettre
    const suivre = () => zone.classList.toggle("avec-resultat", !resultat.hidden);
    new MutationObserver(suivre).observe(resultat, { attributes: true, attributeFilter: ["hidden"] });
    suivre();
    suivreLargeur(zone, SEUIL_VOLETS, (oui) => zone.classList.toggle("cote-possible", oui));
  }

  // Réglages communs des deux volets : bouton « Empiler / Côte à côte », « Moitié-moitié » et séparateur à glisser
  // (souris, doigt, flèches ; double-clic ou touche Début : moitié-moitié). Choix gardés par page (clé).
  function volets(zone, sep, barre, cle, partDefaut) {
    const bCote = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit" });
    const bMoitie = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit", textContent: "Moitié-moitié" });
    bMoitie.dataset.aide = "Deux colonnes de même largeur.";
    barre.append(bCote, bMoitie);
    const lire = (k, defaut) => { try { return localStorage.getItem("chainecotes." + k + "." + cle) ?? defaut; } catch (e) { return defaut; } };
    const garder = (k, v) => { try { localStorage.setItem("chainecotes." + k + "." + cle, String(v)); } catch (e) { /* sans mémoire */ } };
    let cote = lire("cote", "1") === "1";
    let part = Number(lire("part", String(partDefaut))) || partDefaut;
    const appliquer = () => {
      zone.classList.toggle("cote", cote);
      zone.style.setProperty("--part", String(part));
      sep.setAttribute("aria-valuenow", String(part));
      bCote.textContent = cote ? "Empiler" : "Côte à côte";
      bCote.dataset.aide = cote ? "Saisie au-dessus, résultat en dessous." : "Saisie à gauche, résultat à droite.";
      bMoitie.hidden = !cote;
    };
    const poser = (p, memoriser = true) => { part = Math.max(25, Math.min(75, Math.round(p))); appliquer(); if (memoriser) garder("part", part); };
    bCote.addEventListener("click", () => { cote = !cote; garder("cote", cote ? "1" : "0"); appliquer(); });
    bMoitie.addEventListener("click", () => { poser(50); document.dispatchEvent(new Event("taillechange")); });
    Poignees.brancher(sep, {
      axe: "x",
      valeur: () => part,
      depuis: (e) => { const r = zone.getBoundingClientRect(); return ((e.clientX - r.left) / r.width) * 100; },
      poser: (p) => poser(p, false),
      garder: () => poser(part),
      auto: () => poser(50),
      pas: (touche) => ({ ArrowLeft: -2, ArrowRight: 2 }[touche]),
    });
    appliquer();
  }

  // Page Étude, mode expert, grand écran : saisie (départ, condition, maillons et schéma) à gauche, résultat à droite,
  // dans une colonne collante qui reste visible pendant la saisie. Mode guidé, tablette, téléphone : une seule colonne.
  function etudeDivisee() {
    const zone = $("etude"), sep = $("etude-sep");
    const barre = Object.assign(document.createElement("div"), { className: "zone-barre ligne" });
    zone.prepend(barre);
    volets(zone, sep, barre, "etude", 55); // à 60, les annotations des graphiques sont rognées à 1920 px
    suivreLargeur(zone, SEUIL_ETUDE, (oui) => zone.classList.toggle("cote-possible", oui));
  }
  // vrai quand la page Étude est affichée sur deux colonnes
  const etudeCote = () => {
    const zone = $("etude"), page = $("page-analyser");
    return !!zone && !page.hidden && !page.classList.contains("guidee") && zone.classList.contains("cote-possible") && zone.classList.contains("cote");
  };

  // Hauteur de la barre collante (elle grandit avec la taille d'affichage et passe sur deux lignes sur un écran étroit) :
  // les blocs collants se placent dessous et le défilement vers un bandeau s'arrête juste sous elle.
  function suivreBarre() {
    const barre = $("barre");
    new ResizeObserver(() => {
      document.documentElement.style.setProperty("--haut-barre", Math.ceil(barre.offsetHeight) + "px");
      suivreCalculer();
    }).observe(barre);
  }

  // Téléphone tourné : ce que l'on lisait reste à l'écran. Le premier élément visible sous la barre est noté après
  // chaque défilement ou geste, puis replacé quand la fenêtre change d'orientation (et encore après le redessin des figures).
  function suivreRotation() {
    const barre = $("barre"), auDoigt = matchMedia("(pointer: coarse)");
    const couchee = () => innerWidth > innerHeight;
    let orientation = couchee(), repere = null, attenteNote = 0, attentePose = 0, enRotation = false;
    const noter = () => {
      if (enRotation || !auDoigt.matches || couchee() !== orientation) return;
      repere = null;
      if (scrollY < 10) return; // tout en haut : on y reste
      const haut = barre.getBoundingClientRect().bottom;
      const boites = ".defile, .cmp-region, .dos-zone"; // une boîte qui défile compte en entier, pas ses lignes
      for (const el of document.querySelectorAll(`main :is(h2, h3, h4, p, li, label, summary, button, .figure, .jauge, ${boites})`)) {
        const r = el.getBoundingClientRect();
        if (!r.height || r.bottom <= haut + 8 || r.top >= innerHeight || el.closest(".ia-flottant, #guide-bas") || el.parentElement.closest(boites)) continue;
        if (el.checkVisibility && !el.checkVisibility()) continue; // contenu d'un bloc replié
        repere = { el, ecart: r.top - haut, part: (r.top - haut) / r.height };
        return;
      }
    };
    const noterBientot = () => { clearTimeout(attenteNote); attenteNote = setTimeout(noter, 200); };
    for (const ev of ["scroll", "click", "touchend"]) document.addEventListener(ev, noterBientot, { capture: true, passive: true });
    const replacer = () => {
      if (!repere || !repere.el.isConnected || !repere.el.getClientRects().length) return;
      const r = repere.el.getBoundingClientRect();
      // un élément en partie passé sous la barre garde la même part cachée
      const voulu = repere.ecart >= 0 ? Math.min(repere.ecart, innerHeight / 4) : repere.part * r.height;
      scrollBy({ top: r.top - barre.getBoundingClientRect().bottom - voulu, behavior: "instant" });
    };
    window.addEventListener("resize", () => {
      if (couchee() === orientation) return;
      orientation = couchee();
      if (!auDoigt.matches) return;
      enRotation = true;
      clearTimeout(attenteNote);
      clearTimeout(attentePose);
      requestAnimationFrame(replacer);
      attentePose = setTimeout(() => { replacer(); enRotation = false; }, 500);
    });
  }

  // Durées du démarrage (ms), lisibles dans la console : App.mesures
  const mesures = {};
  async function chronometre(nom, travail) {
    const t = performance.now();
    try { return await travail(); } finally { mesures[nom] = Math.round(performance.now() - t); }
  }

  // Paquets de Pyodide nécessaires au démarrage (plotly demande narwhals et packaging), pris pendant que Python s'ouvre.
  const PAQUETS_DEPART = ["numpy", "narwhals", "packaging"];

  // Avancement du chargement, envoyé par le moteur.
  function avancement(pas) {
    if (panneMoteur || calculPret) return;
    if (pas === 2) etat("Préparation 2/3 : graphiques (plotly)…", 2);
    if (pas === 3) etat("Préparation 3/3 : tables et exemples…", 3);
  }

  // Le moteur (moteur.js, fil à part) charge Python et le calcul ; la page reste utilisable pendant ce temps.
  // Lancé dès la lecture de ce fichier, sans attendre les scripts des pages.
  // Adresses propres à chaque contenu (?v=empreinte, posée dans la page par construire_web.py) : jamais un ancien calcul,
  // et le service worker les relit dans sa copie sans redemander au serveur.
  function lancerMoteur() {
    const meta = (nom) => document.querySelector(`meta[name="${nom}"]`)?.content;
    const adresse = (chemin) => new URL(chemin, location.href).href;
    const [srcPyodide, integrityPyodide] = BIBLIOTHEQUES.pyodide;
    const fichiers = {
      moteur: adresse("moteur.js?v=" + (meta("moteur") || Date.now())),
      zip: adresse("chainecotes.zip?v=" + (meta("zip") || Date.now())),
      textePont: adresse("pont.py?v=" + (meta("pont") || Date.now())),
      // plotly allégé (fabriqué par construire_web.py) : son nom change avec son contenu, le service worker le garde
      plotly: adresse(meta("plotly")),
    };
    creerMoteur(fichiers.moteur);
    const pret = demande("demarrer", {
      pyodideJs: { adresse: srcPyodide, integrity: integrityPyodide }, // empreinte vérifiée par le moteur avant exécution
      indexURL: srcPyodide.slice(0, srcPyodide.lastIndexOf("/") + 1),
      paquets: PAQUETS_DEPART,
      zip: fichiers.zip,
      textePont: fichiers.textePont,
      plotly: fichiers.plotly,
    });
    pret.catch(() => {}); // l'erreur est traitée à l'attente, dans demarrer
    return { pret, fichiers: Object.values(fichiers) };
  }

  // Usage hors ligne (https ou localhost seulement) : le service worker reçoit la liste de tout ce que la page et le moteur ont
  // chargé, car à la première visite rien n'est passé par lui.
  async function preparerHorsLigne(adresses, build) {
    if (!("serviceWorker" in navigator) || !window.isSecureContext) return;
    const reg = await navigator.serviceWorker.register("sw.js");
    try { await reg.update(); } catch (e) { /* hors ligne */ }
    const nouveau = reg.installing || reg.waiting; // nouvelle version : attendre qu'elle ait effacé les anciennes copies
    if (nouveau && nouveau.state !== "activated") {
      await new Promise((ok) => nouveau.addEventListener("statechange", () => { if (nouveau.state === "activated" || nouveau.state === "redundant") ok(); }));
    }
    const actifSw = (await navigator.serviceWorker.ready).active;
    const page = new URL(location.pathname, location.href).href;
    const balises = document.querySelectorAll("script[src], link[rel~=stylesheet], link[rel~=icon], link[rel=manifest], link[rel=apple-touch-icon], img[src]");
    const liste = [page, ...[...balises].map((b) => b.src || b.href), ...adresses, ...["icone-192.png", "icone-512.png"].map((f) => new URL(f, location.href).href)];
    actifSw.postMessage({ type: "precache", page, build, adresses: [...new Set(liste)] });
  }

  // Chargement impossible ou moteur arrêté : message et « Réessayer » (la saisie est gardée dans ce navigateur).
  let horloge = 0;
  function erreurChargement(e) {
    const enMarche = calculPret; // arrêt après le démarrage : le moteur est relancé sans recharger la page
    calculPret = false;
    $("etat").hidden = false;
    $("etat").className = "message erreur";
    $("etat").setAttribute("role", "alert");
    $("etat-texte").textContent = enMarche ? "Le calcul s'est arrêté. Votre saisie reste à l'écran : relancez-le. Détail : " + e
      : "Le calcul n'a pas pu se charger (la connexion Internet est nécessaire la première fois). Vérifiez la connexion, puis réessayez. Détail : " + e;
    $("avance").hidden = true; clearInterval(horloge);
    $("etat-reessayer")?.remove();
    const b = Object.assign(document.createElement("button"), { id: "etat-reessayer", type: "button", className: "secondaire petit", textContent: enMarche ? "Relancer le calcul" : "Réessayer" });
    b.addEventListener("click", enMarche ? relancer : () => location.reload());
    $("etat").append(b);
  }

  async function relancer() {
    moteur.terminate();
    $("etat-temps").textContent = "";
    panneMoteur = null;
    $("etat").setAttribute("role", "status");
    $("etat-reessayer").remove();
    etat("Relance du calcul…");
    try { await lancerMoteur().pret; } catch (e) { panne("le calcul n'a pas redémarré (" + e.message + ")"); return; }
    calculPret = true;
    etat("");
  }

  async function demarrer() {
    const debut = performance.now();
    const plotlyPret = bibliotheque("plotly"); // en route avant tout le reste
    plotlyPret.catch(() => {}); // l'erreur est traitée à l'attente, plus bas
    const build = document.querySelector('meta[name="build"]')?.content || "";
    if (build) $("version").textContent += " · édition " + build;
    $("actualiser").addEventListener("click", actualiserSite);
    $("partager").addEventListener("click", partagerSite);
    // lien « Aller au contenu » : le focus va au contenu sans changer l'adresse (le « # » sert aux liens d'étude)
    document.querySelector(".evitement")?.addEventListener("click", (e) => { e.preventDefault(); $("contenu").focus(); });
    verifierMiseAJour(build);
    // secondes écoulées pendant la préparation : on voit que ça avance (aria-hidden : pas d'annonce toutes les secondes)
    horloge = setInterval(() => { $("etat-temps").textContent = ` ${Math.round((performance.now() - debut) / 1000)} s`; }, 1000);
    // « Actualiser le site » recharge avec ?maj=… (contourne le cache) : une fois chargée, l'adresse redevient propre
    // (sinon elle se retrouve dans les liens copiés)
    if (/[?&]maj=/.test(location.search)) history.replaceState(null, "", location.pathname + location.hash);
    menu();
    boiteMessage(); // zone annoncée par les lecteurs d'écran : présente avant le premier message
    suivreBarre();
    suivreRotation();
    etudeDivisee();
    bandeaux();
    depliageAuSurvol();
    for (const id of ["maillons", "as-cotes", "as-contacts", "ep-cotes", "ep-contacts"]) Poignees.tableau($(id).parentElement, id);
    Poignees.tableau($("cmp-tableau"), "comparatif");
    bulles();
    suivreHistorique();
    // l'accueil se lit pendant le chargement (ses boutons s'activent ensuite) ; une adresse d'une autre page attend un instant
    const arrivee = lireAdresse(location.hash);
    if (!arrivee || arrivee.page === "accueil") afficherPage("accueil");
    $("etude-modifier").addEventListener("click", () => afficherPage("analyser"));
    if (!exposition.analyser) { // un bloqueur de publicité ou un cache périmé a retenu un script
      afficherPage("accueil");
      $("etat").className = "message erreur";
      $("etat-texte").textContent = "Un script de la page n'a pas été chargé. Rechargez avec Ctrl+F5 ; si un bloqueur de publicité est actif, désactivez-le pour cette page.";
      $("avance").hidden = true; clearInterval(horloge);
      return;
    }
    // L'accueil et l'étude se préparent sans attendre Python : on peut naviguer et saisir tout de suite.
    try {
      await chronometre("pages", async () => { for (const p of pages.filter((x) => x.id === "accueil" || x.id === "analyser")) await preparer(p); });
    } catch (e) {
      afficherPage("accueil");
      erreurChargement(e);
      return;
    }
    actif = true;
    for (const b of document.querySelectorAll("#menu button, #page-accueil button")) b.disabled = false;
    majMenu();
    routage = true;
    if (location.hash.startsWith("#etude=")) exposition.analyser.ouvrirLien(); // étude partagée : ouverte avant toute saisie
    else ouvrirAdresse(); // la page désignée par l'adresse (actualisation, favori, lien)
    let adressesMoteur = [];
    try {
      const charge = await calcul.pret;
      Object.assign(mesures, charge.mesures);
      adressesMoteur = [...calcul.fichiers, ...charge.adresses];
      await plotlyPret;
      await exposition.analyser.premierApercu(); // premier aperçu de l'étude dessiné
    } catch (e) {
      if (!panneMoteur) { panneMoteur = new Error("le calcul n'a pas pu se charger"); erreurChargement(e); }
      return;
    }
    calculPret = true;
    majBlocs();
    etat("");
    $("pret").hidden = false;
    preparerHorsLigne(adressesMoteur, build).catch((e) => console.warn("Hors ligne indisponible :", e));
    clearInterval(horloge);
    mesures.total = Math.round(performance.now() - debut);
    console.info("Chaînes de cotes prêt (ms)", mesures);
    // Les autres pages se préparent ensuite, une par une, quand le navigateur est au repos : la saisie reste fluide.
    (async () => {
      for (const p of pages) {
        if (pretes.has(p.id) || enCours.has(p.id)) continue;
        await reposNavigateur();
        try { await preparer(p); } catch (e) { console.warn("Page non préparée en arrière-plan :", p.id, e); }
      }
      mesures.arriere_plan = Math.round(performance.now() - debut);
    })();
  }

  const calcul = lancerMoteur();

  const exposition = { $, versTableur, mesures, pont, python, actualiserSite, verifierMiseAJour, sombre, icone, copier, copierDiffere, copierImage, boutonImage, retourImage, menuDeroulant, messageFlottant, retour, confirmer, etat, nombre, virgule, sansMilliers, fr, echapper, markdown, message, tableau, metriques, titre, legende, tracer, onglets, remplir, matrice, telecharger, paquets, pip, enregistrerPage, afficherPage, allerSection, noterAdresse, majPrimaire, majBlocs, demarrer, allerBandeau, accesSections, etudeCote, suivreLargeur, SEUIL_VOLETS, SEUIL_SCHEMA_COTE };
  return exposition; // les pages ajoutent leurs propres points d'entrée (App.analyser)
})();

// Molette sur une liste déroulante : option précédente / suivante (un seul écouteur pour tous les <select>, même créés plus tard).
// Seule la liste qui a le focus (cliquée ou atteinte au clavier) réagit : sinon, faire défiler la page changerait une saisie.
// Aux extrémités, la page défile normalement ; Ctrl (zoom) et les listes ouvertes gardent leur comportement natif.
(() => {
  const PAUSE_MS = 60; // un cran = une option, même avec une molette à inertie
  let dernier = 0;
  const utilisable = (o) => !o.disabled && !o.hidden && !(o.parentElement.tagName === "OPTGROUP" && o.parentElement.disabled);
  document.addEventListener("wheel", (e) => {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.deltaY === 0 || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
    const s = e.target instanceof Element ? e.target.closest("select") : null;
    if (!s || s !== document.activeElement || s.disabled || s.multiple || s.size > 1) return;
    const sens = e.deltaY > 0 ? 1 : -1;
    const options = Array.from(s.options);
    let i = s.selectedIndex + sens;
    while (i >= 0 && i < options.length && !utilisable(options[i])) i += sens;
    if (i < 0 || i >= options.length) return; // extrémité : la page défile
    e.preventDefault();
    const t = performance.now();
    if (t - dernier < PAUSE_MS) return;
    dernier = t;
    s.selectedIndex = i;
    s.dispatchEvent(new Event("input", { bubbles: true }));
    s.dispatchEvent(new Event("change", { bubbles: true }));
  }, { passive: false });
  // Infobulle courte, seulement si la liste n'en a pas déjà une.
  document.addEventListener("pointerover", (e) => {
    const s = e.target instanceof Element ? e.target.closest("select") : null;
    if (s && !s.disabled && !s.multiple && !s.title && !s.dataset.aide && !s.closest("[data-aide]")) s.title = "Clic puis molette : changer la valeur";
  });
})();
