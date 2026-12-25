"use strict";
// Page « Analyser » : saisie de la chaîne, aperçu en direct, calcul complet, enregistrement et ouverture d'une étude.
// Aucun calcul ici : tout vient de pont.py (le Python de l'application de bureau).

(() => {
  const { $, nombre, icone } = App;
  let pont = null;
  let vue = null; // vue « Pièces » des maillons (js/piecesetude.js)
  let libre = null; // vue « Libre » : dessin des maillons à la souris (js/libre.js) ; null si le script manque
  // cartouche et révisions sont reportés tels quels dans le fichier enregistré ; pieces : bloc de la vue « Pièces » (js/piecesetude.js),
  // hors de la saisie, de l'historique et des révisions. plan : bloc de la vue « Libre » (js/libre.js), repris à chaque étude ouverte,
  // mais son historique à lui (pilePlans) suit celui de l'étude. Une étude ouverte remplace tout l'objet.
  let etude = { cartouche: null, revisions: [], pieces: null, plan: null };
  let materiaux = [];
  let materiauxCharges = false; // la liste vient du calcul : avant son arrivée, le matériau saisi est gardé tel quel
  let ongletActif = "resultats";
  let premier = null; // promesse du premier aperçu (et des listes du calcul), attendue par le démarrage

  const CHAMPS_CONNUS = ["nom", "sens", "cote", "iso", "es", "ei", "loi", "materiau", "alpha", "tservice", "image", "imageAngle", "sens2"];
  const MAX_MAILLONS = 200; // plafond des ajouts (collage, import), comme Mes études et les liens
  const MAILLON_VIDE = { nom: "", sens: "+", cote: "", iso: "", es: "", ei: "", loi: "normale", materiau: "", alpha: "", tservice: "", image: "", imageAngle: "", sens2: "" };

  // Silhouettes de pièces (symboles « img-… » de index.html) : image facultative de chaque maillon sur le schéma
  const IMAGES = { arbre: "Arbre", "arbre-epaule": "Arbre épaulé", carter: "Carter", roulement: "Roulement", entretoise: "Entretoise",
    rondelle: "Rondelle", circlips: "Circlips", ecrou: "Écrou", vis: "Vis", bague: "Bague à collerette", coussinet: "Coussinet", pignon: "Pignon",
    poulie: "Poulie", clavette: "Clavette", couvercle: "Couvercle", joint: "Joint torique", ressort: "Ressort", cale: "Cale de réglage",
    goupille: "Goupille", plaque: "Plaque" };
  // Le schéma est une image Plotly : la silhouette y entre en SVG autonome, aux couleurs de la figure (claire ou sombre).
  const STYLE_IMAGE = () => {
    const trait = App.sombre() ? "#EDE6F7" : "#3D246C", fond = App.sombre() ? "#4B3F7A" : "#CFC6EC";
    return `<style>.pi-s{stroke:${trait};stroke-width:1.6;fill:${fond};stroke-linejoin:round}`
      + `.pi-n{stroke:${trait};stroke-width:1.6;fill:none;stroke-linecap:round;stroke-linejoin:round}`
      + `.pi-a{stroke:${trait};stroke-width:1;stroke-dasharray:7 2 1.5 2;fill:none;opacity:.7}</style>`;
  };
  // Images personnelles : gardées dans ce navigateur seulement (jamais dans le fichier d'étude, jamais envoyées).
  // Un maillon y fait référence par « perso:<nom> ». Réduites à 256 px à l'ajout.
  const CLE_IMAGES = "chainecotes.images";
  const PERSO = "perso:";
  const MAX_IMAGES = 10;
  const TAILLE_MAX = 200000; // octets, par fichier choisi
  const AJOUT_IMAGE = "__perso__"; // valeur de l'option « Mon image… » de la liste (jamais enregistrée : la liste revient à l'image d'avant)
  const IMAGE_VALIDE = /^data:image\/(png|jpeg|svg\+xml);base64,[A-Za-z0-9+/=]+$/;
  let perso = {};
  let cibleImage = null; // liste « Image » du maillon qui a demandé « Mon image… » : elle prend l'image choisie
  // Type réel du fichier d'après ses premiers octets (PNG, JPEG) ou son texte (SVG), jamais d'après son extension ; null si autre chose.
  async function typeReel(f) {
    const o = new Uint8Array(await f.slice(0, 8).arrayBuffer());
    if (o.length >= 4 && o[0] === 0x89 && o[1] === 0x50 && o[2] === 0x4E && o[3] === 0x47) return "image/png";
    if (o.length >= 3 && o[0] === 0xFF && o[1] === 0xD8 && o[2] === 0xFF) return "image/jpeg";
    const t = (await f.text()).replace(/^﻿/, "").trimStart();
    return /^(<svg[\s>]|<\?xml)/i.test(t) && /<svg[\s>]/i.test(t) ? "image/svg+xml" : null;
  }
  // Un SVG n'est jamais mis dans la page comme du HTML : seulement en image « data: » (<img>, <image>), où ses scripts ne tournent pas.
  const lireUrl = (f, type) => new Promise((ok, ko) => {
    const r = new FileReader();
    r.onload = () => ok(r.result);
    r.onerror = () => ko(r.error);
    r.readAsDataURL(new Blob([f], { type }));
  });
  function demanderImage(choix) {
    cibleImage = choix;
    $("perso-fichier").click();
  }
  function lirePerso() {
    try {
      const brut = JSON.parse(localStorage.getItem(CLE_IMAGES) || "{}");
      perso = Object.fromEntries(Object.entries(brut).filter(([, v]) => typeof v === "string" && IMAGE_VALIDE.test(v)));
    } catch (e) { perso = {}; }
  }
  function garderPerso() {
    try { localStorage.setItem(CLE_IMAGES, JSON.stringify(perso)); return true; } catch (e) { return false; }
  }
  const estPerso = (id) => typeof id === "string" && id.startsWith(PERSO);
  const imageConnue = (id) => (estPerso(id) ? Object.hasOwn(perso, id.slice(PERSO.length)) : Object.hasOwn(IMAGES, id));
  const angleDe = (v) => Number(App.nombre(v)) || 0;

  // Contenu SVG (boîte 40 × 40) d'une image : silhouette du catalogue ou image personnelle.
  function corpsImage(id) {
    if (estPerso(id)) return `<image href="${perso[id.slice(PERSO.length)]}" x="0" y="0" width="40" height="40" preserveAspectRatio="xMidYMid meet"/>`;
    return $("img-" + id).innerHTML;
  }
  const sourceImage = (id, angle) => "data:image/svg+xml," + encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40">${STYLE_IMAGE()}<g transform="rotate(${angleDe(angle)} 20 20)">${corpsImage(id)}</g></svg>`);

  // Ajoute au schéma du pont la silhouette de chaque maillon qui en a une : sous sa flèche, au milieu, comme une pièce
  // sous sa ligne de cote. Le nom reste au-dessus de la flèche ; les lignes sont plus hautes pour loger la silhouette.
  function vignettes(fig, maillons, div = $("apercu-fig")) {
    const L = fig.layout, mg = L.margin || {}, notes = L.annotations || [];
    if (!maillons.some((m) => imageConnue(m.image))) return;
    const COTE = 44, LIGNE = 70; // px : côté de la silhouette, hauteur d'une ligne du schéma
    const hautY = L.yaxis.range[1] - L.yaxis.range[0];
    L.height = (mg.t ?? 100) + (mg.b ?? 80) + LIGNE * hautY;
    // Plotly place une image dans une boîte en unités des axes : on convertit les pixels d'après la taille du tracé
    const pxX = Math.max(div.clientWidth - (mg.l ?? 80) - (mg.r ?? 80), 100) / (L.xaxis.range[1] - L.xaxis.range[0]);
    L.images = [];
    maillons.forEach((m, i) => {
      const note = notes.find((n) => n.name === "libelle:" + i);
      const fleche = note && notes.find((n) => String(n.name).startsWith("maillon:") && n.y === note.y);
      if (!fleche || !imageConnue(m.image)) return;
      L.images.push({ source: sourceImage(m.image, m.imageAngle), xref: "x", yref: "y", x: (fleche.x + fleche.ax) / 2, y: fleche.y - 4 / LIGNE,
        xanchor: "center", yanchor: "top", sizex: COTE / pxX, sizey: COTE / LIGNE, sizing: "contain", layer: "above" });
    });
  }

  // Étude affichée à l'ouverture : 6 cotes (4 dans un sens, 2 dans l'autre) ; les cotes C et F ont une grande tolérance
  // (± 0,1 mm), les autres une tolérance fine. Jeu de 0,25 à 0,90 mm pour 0,20 à 1,00 demandé : conforme au pire des cas.
  const CAS_DE_BASE = {
    condition: { nom: "Jeu J", jmin: 0.2, jmax: 1 },
    maillons: [
      { nom: "Pièce A", sens: "+", cote: 20, es: 0.05, ei: 0 },
      { nom: "Pièce B", sens: "+", cote: 15, es: 0.05, ei: 0 },
      { nom: "Pièce C (grande tolérance)", sens: "+", cote: 30, es: 0.1, ei: -0.1 },
      { nom: "Pièce D", sens: "+", cote: 25, es: 0.05, ei: 0 },
      { nom: "Carter E", sens: "-", cote: 50, es: 0.05, ei: -0.05 },
      { nom: "Carter F (grande tolérance)", sens: "-", cote: 39.5, es: 0.1, ei: -0.1 },
    ],
  };

  const ETUDE_VIERGE = { condition: { nom: "Jeu J" }, maillons: [{ nom: "", sens: "+" }] };

  // ---------- tableau des maillons ----------

  function champ(valeur, classe, numerique) {
    const el = document.createElement("input");
    el.type = "text";
    el.value = typeof valeur === "number" ? App.virgule(valeur) : valeur ?? "";
    el.className = classe;
    if (numerique) el.inputMode = "decimal";
    return el;
  }

  function liste(classe, options, valeur) {
    const el = document.createElement("select");
    el.className = classe;
    for (const [v, texte] of options) {
      const o = document.createElement("option");
      o.value = v;
      o.textContent = texte;
      el.append(o);
    }
    el.value = valeur;
    return el;
  }

  // Options de la liste « Image » : catalogue, mes images, et l'image d'une étude ouverte si elle manque dans ce navigateur.
  function optionsImages(courante) {
    const options = [["", "(aucune)"], ...Object.entries(IMAGES), ...Object.keys(perso).map((n) => [PERSO + n, "Mes images : " + n])];
    if (courante && !imageConnue(courante)) options.push([courante, `${estPerso(courante) ? courante.slice(PERSO.length) : courante} (absente de ce navigateur)`]);
    options.push([AJOUT_IMAGE, "Mon image…"]);
    return options;
  }

  // Sens d'une cote dans une chaîne : « + », « − » ; avec deux cotes condition, une cote peut aussi être hors de la chaîne.
  const optionsSens = (deux) => [["+", "+ (agrandit)"], ["-", "− (réduit)"], ...(deux ? [["", "— (hors chaîne)"]] : [])];
  const valeurSens = (v, deux) => (v === "-" ? "-" : v === "+" ? "+" : deux ? "" : "+");
  const optionsMateriaux = (courant) => [["", "(aucun)"], ...(materiauxCharges || !courant ? materiaux : [courant]).map((n) => [n, n])];
  const valeurMateriau = (v) => (materiauxCharges ? (materiaux.includes(v) ? v : "") : v || "");

  // Liste des matériaux arrivée : les listes « Matériau » du tableau sont complétées sur place (la saisie en cours n'est pas refaite).
  function majMateriaux() {
    let change = false;
    for (const s of document.querySelectorAll("#maillons .m-mat")) {
      const v = s.value;
      s.replaceChildren(...optionsMateriaux(v).map(([val, texte]) => Object.assign(document.createElement("option"), { value: val, textContent: texte })));
      s.value = valeurMateriau(v);
      if (s.value !== v) change = true;
    }
    if (change) apercuDiffere();
  }

  function ligneMaillon(m, numero) {
    const deux = $("deux-cf").checked;
    const tr = document.createElement("tr");
    tr._extra = m.extra || {}; // champs que la page ne saisit pas (facteur, angle, mesures de l'atelier…) : gardés intacts
    if (m.idPlan) tr._idPlan = m.idPlan; // repère de la ligne dans le dessin de la vue « Libre » : jamais dans le fichier ni dans le calcul
    const cellules = [
      ["Nom", champ(m.nom, "m-nom")],
      ["Sens (CF1)", liste("m-sens", optionsSens(deux), valeurSens(m.sens, deux))],
      ["Sens CF2", liste("m-sens2", optionsSens(true), valeurSens(m.sens2 ?? m.sens, true))],
      ["Cote nominale", champ(m.cote, "m-cote", true)],
      ["Désignation ISO 286", champ(m.iso, "m-iso")],
      ["Écart supérieur ES", champ(m.es, "m-es", true)],
      ["Écart inférieur EI", champ(m.ei, "m-ei", true)],
      ["Loi", liste("m-loi", [["normale", "normale"], ["uniforme", "uniforme"], ["triangulaire", "triangulaire"]], m.loi || "normale")],
      ["Matériau", liste("m-mat", optionsMateriaux(m.materiau), valeurMateriau(m.materiau))],
      ["Coefficient de dilatation α", champ(m.alpha, "m-alpha", true)],
      ["Température de service", champ(m.tservice, "m-tserv", true)],
    ];
    cellules.forEach(([nom, el], i) => {
      el.setAttribute("aria-label", `${nom}, maillon ${numero}`);
      const td = document.createElement("td");
      if (i === 1) td.className = "td-sens";
      if (i === 2) td.className = "td-cf2";
      if (i >= 4 && i <= 6) td.className = "td-ecarts"; // ISO 286, ES, EI : colonnes à part (bouton « Écarts et ISO »)
      if (i === 7) td.className = "td-loi";
      if (i >= 8) td.className = "td-therm" + (i === 10 ? " td-tcote" : "");
      td.append(el);
      tr.append(td);
    });
    // désignation ISO 286 : liste déroulante des désignations courantes à cette cote ; le choix remplit ES et EI
    const f = (c) => tr.querySelector("." + c);
    // colonne « Tolérance » : un seul champ (H7, ±0,1, +0,1/-0,02) qui écrit ISO, ES et EI ; ces trois champs restent la source de vérité
    const tdTol = Object.assign(document.createElement("td"), { className: "td-tol" });
    const tol = champ("", "m-tol");
    tol.placeholder = "H7, ±0,1…";
    tol.title = AIDE_TOLERANCE;
    tol.setAttribute("aria-label", `Tolérance, maillon ${numero}`);
    // en cours de frappe : le champ n'est pas réécrit, mais ES et EI suivent dès que la saisie est valide (pause de 250 ms, tout de suite après un espace ou un collage) ;
    // une saisie incomplète (« H » seul) n'affiche aucune erreur et n'écrase rien : Entrée, Tab ou la sortie du champ valident pour de bon
    const valider = () => { clearTimeout(tol._minuterie); return appliquerTolerance(tr); };
    tol.addEventListener("input", (e) => {
      tol.dataset.saisie = "1";
      signalerTolerance(tr, "");
      clearTimeout(tol._minuterie);
      const tout = e.inputType === "insertFromPaste" || e.data === " ";
      tol._minuterie = setTimeout(() => appliquerTolerance(tr, true), tout ? 0 : 250);
    });
    tol.addEventListener("keydown", (e) => { if (e.key === "Enter") valider(); });
    tol.addEventListener("change", valider);
    tol.addEventListener("blur", () => { if (tol.dataset.saisie) valider(); }); // texte revenu à sa valeur de départ : « change » ne part pas
    // ES et EI sous le champ : deux petits champs qui reflètent (et modifient) les champs ES/EI ; en lecture seule si une désignation ISO est saisie
    const paire = Object.assign(document.createElement("div"), { className: "tol-paire" });
    for (const [classe, sigle, nom] of [["tol-es", "ES", "supérieur"], ["tol-ei", "EI", "inférieur"]]) {
      const petit = champ("", classe, true);
      petit.title = AIDE_ECART(sigle, nom);
      petit.setAttribute("aria-label", `Écart ${nom} ${sigle}, maillon ${numero}`);
      petit.addEventListener("input", () => signalerTolerance(tr, ""));
      petit.addEventListener("change", () => appliquerEcartsTol(tr, petit));
      const etiquette = Object.assign(document.createElement("label"), { className: "tol-ecart" });
      etiquette.append(Object.assign(document.createElement("span"), { textContent: sigle }), petit);
      paire.append(etiquette);
    }
    tdTol.append(tol, paire, Object.assign(document.createElement("span"), { className: "tol-decode" }));
    f("m-cote").closest("td").after(tdTol);
    afficherTolerance(tr);
    f("m-iso").setAttribute("list", "liste-iso");
    f("m-iso").placeholder = "ex. h7";
    f("m-iso").addEventListener("focus", () => listeIso(f("m-cote").value));
    for (const c of ["m-iso", "m-cote"]) f(c).addEventListener("change", () => appliquerIso(tr));
    // cote tapée : les écarts d'une désignation ISO se recalculent pendant la frappe (pause de 250 ms)
    f("m-cote").addEventListener("input", () => {
      clearTimeout(tr._minuterieCote);
      tr._minuterieCote = setTimeout(() => { if (f("m-iso").value.trim() && typeof nombre(f("m-cote").value) === "number") appliquerIso(tr); }, 250);
    });
    for (const c of ["m-es", "m-ei"]) f(c).addEventListener("input", () => { f("m-iso").value = ""; f("m-iso").classList.remove("invalide"); }); // écarts saisis : plus de désignation
    f("m-es").addEventListener("change", () => { // « ±0,1 » dans ES : ES = 0,1 et EI = −0,1
      const m = /^(?:±|\+\/-|\+-)\s*(\d*[.,]?\d+)$/.exec(f("m-es").value.trim());
      if (m) { f("m-es").value = m[1]; f("m-ei").value = "-" + m[1]; }
    });
    // image de la pièce : aperçu, liste (catalogue + mes images) et inclinaison ; colonne affichée si « Représentation » est cochée
    const tdImage = Object.assign(document.createElement("td"), { className: "td-image" });
    const choix = liste("m-image", optionsImages(m.image), m.image || "");
    choix.setAttribute("aria-label", `Image de la pièce, maillon ${numero}`);
    const angle = champ(m.imageAngle, "m-angle", true);
    angle.setAttribute("aria-label", `Inclinaison de l'image en degrés, maillon ${numero}`);
    angle.placeholder = "0°";
    const NS = "http://www.w3.org/2000/svg";
    const vue = document.createElementNS(NS, "svg");
    vue.setAttribute("viewBox", "0 0 40 40");
    vue.setAttribute("aria-hidden", "true");
    const montrer = () => {
      vue.replaceChildren();
      if (!imageConnue(choix.value)) return;
      const g = document.createElementNS(NS, "g");
      g.setAttribute("transform", `rotate(${angleDe(angle.value)} 20 20)`);
      const el = document.createElementNS(NS, estPerso(choix.value) ? "image" : "use");
      if (estPerso(choix.value)) {
        for (const [k, v] of [["href", perso[choix.value.slice(PERSO.length)]], ["x", 0], ["y", 0], ["width", 40], ["height", 40], ["preserveAspectRatio", "xMidYMid meet"]]) el.setAttribute(k, v);
      } else el.setAttribute("href", "#img-" + choix.value);
      g.append(el);
      vue.append(g);
    };
    const tourner = (delta, nom) => {
      const b = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit", textContent: delta < 0 ? "↺" : "↻", title: `Tourner de 90° ${delta < 0 ? "à gauche" : "à droite"}` });
      b.setAttribute("aria-label", `${nom}, maillon ${numero}`);
      b.addEventListener("click", () => {
        angle.value = String((((angleDe(angle.value) + delta) % 360) + 360) % 360);
        angle.dispatchEvent(new Event("input", { bubbles: true })); // l'aperçu suit
      });
      return b;
    };
    let precedent = choix.value; // « Mon image… » ouvre le choix du fichier ; la liste garde l'image d'avant tant que rien n'est chargé
    choix.addEventListener("change", (e) => {
      if (choix.value !== AJOUT_IMAGE) { precedent = choix.value; return; }
      e.stopImmediatePropagation();
      choix.value = precedent;
      demanderImage(choix);
    });
    choix.addEventListener("change", montrer);
    angle.addEventListener("input", montrer);
    montrer();
    const haut = Object.assign(document.createElement("div"), { className: "image-haut" });
    haut.append(vue, choix);
    const bas = Object.assign(document.createElement("div"), { className: "image-bas" });
    bas.append(Object.assign(document.createElement("span"), { textContent: "Inclinaison" }), angle, Object.assign(document.createElement("span"), { textContent: "°" }),
      tourner(-90, "Tourner à gauche"), tourner(90, "Tourner à droite"));
    tdImage.append(haut, bas);
    tr.append(...celluleLevier(tr, m, numero), tdImage);
    tr.append(cellulePoids());
    const td =Object.assign(document.createElement("td"), { className: "actions" });
    const agir = (libelle, contenu, action) => { // dupliquer, monter, descendre, supprimer (sans action) : un bouton par geste sur la ligne
      const b = Object.assign(document.createElement("button"), { type: "button", className: "secondaire", title: libelle, innerHTML: contenu });
      b.setAttribute("aria-label", `${libelle}, maillon ${numero}`);
      if (!action) b.dataset.simple = ""; // un double-clic ne supprime pas aussi la ligne suivante
      b.addEventListener("click", () => {
        if (!action) { supprimerMaillon(numero); return focusLigne(numero - 1, ".actions [title=Supprimer]"); }
        const lignes = lireMaillons();
        action(lignes);
        afficherMaillons(lignes);
        if (libelle === "Dupliquer") focusLigne(numero, ".m-nom");
        else focusLigne(libelle === "Monter" ? numero - 2 : numero, `.actions [title=${libelle}]`);
        apercuDiffere();
      });
      return b;
    };
    td.append(
      agir("Dupliquer", icone("dupliquer"), (l) => l.splice(numero, 0, { ...l[numero - 1], nom: l[numero - 1].nom + " (copie)", extra: { ...l[numero - 1].extra }, idPlan: undefined })), // la copie n'est pas liée au dessin
      agir("Monter", icone("monter"), (l) => { if (numero > 1) l.splice(numero - 2, 0, ...l.splice(numero - 1, 1)); }),
      agir("Descendre", icone("descendre"), (l) => { if (numero < l.length) l.splice(numero, 0, ...l.splice(numero - 1, 1)); }),
      agir("Supprimer", "✕"),
    );
    tr.append(td);
    return tr;
  }

  // Le tableau vient d'être réécrit : le focus va sur la ligne de rang `i` (bornée), sinon sur « Ajouter un maillon ».
  function focusLigne(i, selecteur) {
    const lignes = $("maillons").tBodies[0].rows;
    (lignes[Math.max(0, Math.min(i, lignes.length - 1))]?.querySelector(selecteur) || $("ajouter")).focus();
  }

  // Une ligne dont le nom commence par « <nom de la ligne précédente non liée> : » est un défaut rattaché à cette pièce
  // (classe m-lie : léger retrait et trait à gauche). Détection faite à l'affichage : rien n'est gardé dans le fichier d'étude.
  function marquerLiees() {
    let piece = "";
    for (const tr of document.querySelectorAll("#maillons tbody tr")) {
      const nom = tr.querySelector(".m-nom").value;
      const liee = piece.trim() !== "" && nom.startsWith(piece + " : ");
      tr.classList.toggle("m-lie", liee);
      if (!liee) piece = nom;
    }
  }

  // deplier : les maillons viennent d'ailleurs (exemple, fichier, collage, « Annuler ») : une colonne masquée qui a une valeur à voir s'ouvre
  function afficherMaillons(maillons, deplier = false) {
    const lignes = maillons.map((m, i) => ligneMaillon(m, i + 1));
    document.querySelector("#maillons tbody").replaceChildren(...lignes);
    marquerLiees();
    if (pont) for (const tr of lignes) if (tr.querySelector(".m-iso").value.trim()) { // les écarts suivent la désignation
      const complet = tr.querySelector(".m-es").value !== "" && tr.querySelector(".m-ei").value !== "";
      const attente = appliquerIso(tr);
      if (complet) confirmationsIso.add(attente);
    }
    if (deplier) deplierColonnes(maillons);
    majMesures();
  }

  // Champs du fichier que le tableau ne montre pas mais qui changent (mesures) ou devraient changer (dérive) les résultats.
  const MESURES = ["sigma_reel", "moyenne_reelle"];
  const rempli = (v) => v !== undefined && v !== null && v !== "";
  function majMesures() {
    const rangs = (cles) => [...document.querySelectorAll("#maillons tbody tr")]
      .map((tr, i) => (cles.some((k) => rempli(tr._extra?.[k]) && (k !== "derive" || nombre(tr._extra[k]) !== 0)) ? tr.querySelector(".m-nom").value.trim() || `ligne ${i + 1}` : null))
      .filter((x) => x !== null);
    const mesures = rangs(MESURES), derive = rangs(["derive"]);
    const zone = $("mesures-info");
    zone.hidden = !mesures.length && !derive.length;
    $("mesures-texte").textContent = mesures.length ? `Mesures d'atelier comptées dans le calcul : ${mesures.join(", ")}.` : "";
    $("mesures-retirer").hidden = !mesures.length;
    $("derive-texte").hidden = !derive.length;
    $("derive-texte").textContent = derive.length ? `Dérive d'usure non étudiée ici : ${derive.join(", ")}.` : "";
  }
  function retirerMesures() {
    memoriser();
    for (const tr of document.querySelectorAll("#maillons tbody tr")) {
      const { sigma_reel, moyenne_reelle, ...reste } = tr._extra || {}; // nouvel objet : l'historique garde l'ancien
      tr._extra = reste;
    }
    majMesures();
    $("resultats").hidden = true;
    memoriser();
    apercu();
    proposerAnnuler("Mesures d'atelier retirées");
  }

  // ---------- colonnes du tableau : Écarts et ISO, Loi (affichage seulement), puis Thermique, Image, 2e condition (cases existantes) ----------

  const CLE_COLONNES = "chainecotes.colonnes";
  const colonnes = { ecarts: false, loi: false, levier: false };

  function colonnesGardees() {
    try { return JSON.parse(localStorage.getItem(CLE_COLONNES) || "{}") || {}; } catch (e) { return {}; }
  }
  function gardeColonnes() { // appelé par un geste de l'utilisateur seulement : un exemple chargé ne change pas ce choix
    try { localStorage.setItem(CLE_COLONNES, JSON.stringify({ ecarts: colonnes.ecarts, loi: colonnes.loi, thermique: $("thermique").checked, image: $("representation").checked, levier: colonnes.levier })); } catch (e) { /* sans mémoire */ }
  }

  // Valeur que la colonne Tolérance ne montre pas à elle seule : loi autre que normale ; ES ou EI seul, sans désignation ISO.
  function deplierColonnes(maillons) {
    const partiel = maillons.some((m) => {
      const es = nombre(m.es), ei = nombre(m.ei);
      return !String(m.iso || "").trim() && (es !== "" || ei !== "") && !(typeof es === "number" && typeof ei === "number");
    });
    const autreLoi = maillons.some((m) => (m.loi || "normale") !== "normale");
    const avecLevier = maillons.some((m) => { const e = m.extra || {}; return (nombre(e.facteur) !== "" && nombre(e.facteur) !== 1) || (nombre(e.angle) !== "" && nombre(e.angle) !== 0); });
    if (!(partiel && !colonnes.ecarts) && !(autreLoi && !colonnes.loi) && !(avecLevier && !colonnes.levier)) return;
    if (partiel) colonnes.ecarts = true;
    if (autreLoi) colonnes.loi = true;
    if (avecLevier) colonnes.levier = true;
    colonnesThermiques();
  }

  // ---------- colonne « Part de variance » : part de la variance du jeu due à chaque maillon (partsVariance de l'aperçu) ----------

  function cellulePoids() {
    const td = Object.assign(document.createElement("td"), { className: "td-poids" });
    for (const k of [1, 2]) {
      const d = Object.assign(document.createElement("div"), { className: "poids poids-cf" + k });
      d.append(
        Object.assign(document.createElement("span"), { className: "poids-cf", textContent: "CF" + k }),
        Object.assign(document.createElement("span"), { className: "poids-barre" }),
        Object.assign(document.createElement("span"), { className: "poids-val", textContent: "–" }),
      );
      d.querySelector(".poids-barre").append(document.createElement("i"));
      td.append(d);
    }
    return td;
  }

  // parts : % par maillon de la chaîne k, dans l'ordre de ses maillons (null : pas de valeur) ; indices : rang de ces maillons dans le tableau
  function poserPoids(k, parts, indices) {
    const valide = Array.isArray(parts) && parts.length === indices.length;
    document.querySelectorAll("#maillons tbody tr").forEach((tr, i) => {
      const d = tr.querySelector(".poids-cf" + k);
      if (!d) return;
      const rang = valide ? indices.indexOf(i) : -1, p = rang >= 0 ? Number(parts[rang]) : NaN;
      const barre = d.querySelector(".poids-barre i"), val = d.querySelector(".poids-val");
      if (!Number.isFinite(p)) {
        barre.style.width = "0";
        val.textContent = "–";
        d.title = valide && rang < 0 ? "Ce maillon n'est pas dans cette chaîne." : "";
        return;
      }
      barre.style.width = Math.max(0, Math.min(100, p)) + "%";
      val.textContent = p > 0 && p < 0.5 ? "< 1 %" : Math.round(p) + " %";
      d.title = `${p.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} % de la variance du jeu`;
    });
  }

  function lireMaillons() {
    return [...document.querySelectorAll("#maillons tbody tr")].map((tr) => ({
      nom: tr.querySelector(".m-nom").value,
      sens: tr.querySelector(".m-sens").value,
      sens2: tr.querySelector(".m-sens2").value,
      cote: tr.querySelector(".m-cote").value,
      iso: tr.querySelector(".m-iso").value,
      es: tr.querySelector(".m-es").value,
      ei: tr.querySelector(".m-ei").value,
      loi: tr.querySelector(".m-loi").value,
      materiau: tr.querySelector(".m-mat").value,
      alpha: tr.querySelector(".m-alpha").value,
      tservice: tr.querySelector(".m-tserv").value,
      image: tr.querySelector(".m-image").value,
      imageAngle: tr.querySelector(".m-angle").value,
      extra: extraLigne(tr),
      idPlan: tr._idPlan, // suit la ligne d'un affichage à l'autre (supprimer, monter, coller…) ; lireCommun ne le reprend pas
    }));
  }

  // ---------- colonnes « Facteur » et « Angle » : facteur de levier et angle de la cote avec l'axe de la chaîne ----------
  // Les deux valeurs sont les champs « facteur » et « angle » du maillon (fichier d'étude et calcul) : gardées dans extra, que la
  // ligne relit ici à chaque lecture (champ vidé : champ retiré). Le schéma est celui de js/projection.js.

  // Premier refus d'une saisie de facteur ou d'angle : { champ, message }, ou null si elle est bonne ou vide.
  function refusLevier(facteur, angle) {
    const f = nombre(facteur), a = nombre(angle);
    if (typeof f === "string" && f !== "") return { champ: "facteur", message: "Facteur : un nombre est attendu (par exemple 1 ou 2,5)." };
    if (typeof a === "string" && a !== "") return { champ: "angle", message: "Angle : un nombre est attendu, en degrés." };
    if (typeof f === "number" && !(f > 0)) return { champ: "facteur", message: "Le facteur doit être strictement positif (1 par défaut)." };
    if (typeof a === "number" && Math.abs(a) >= 90) {
      return { champ: "angle", message: "L'angle doit rester strictement entre −90° et +90° : au-delà, cos θ devient négatif et le sens de la cote s'inverse. Pour inverser une cote, changez son sens (+ ou −)." };
    }
    return null;
  }

  function celluleLevier(tr, m, numero) { // renvoie les deux cellules : facteur, angle
    const [tdFacteur, tdAngle] = [1, 2].map(() => Object.assign(document.createElement("td"), { className: "td-levier" })); // une cellule par colonne
    const f = champ(m.extra && m.extra.facteur, "m-facteur", true), a = champ(m.extra && m.extra.angle, "m-incl", true);
    f.placeholder = "1";
    a.placeholder = "0°";
    f.setAttribute("aria-label", `Facteur de levier, maillon ${numero}`);
    a.setAttribute("aria-label", `Angle de la cote avec l'axe de la chaîne, en degrés, maillon ${numero}`);
    const note = Object.assign(document.createElement("span"), { className: "levier-note legende" });
    note.setAttribute("aria-live", "polite");
    const maj = (voir) => {
      const refus = refusLevier(f.value, a.value);
      for (const [champEl, nom] of [[f, "facteur"], [a, "angle"]]) {
        const mauvais = Boolean(refus && refus.champ === nom);
        champEl.classList.toggle("invalide", mauvais);
        champEl.setAttribute("aria-invalid", String(mauvais));
      }
      note.classList.toggle("levier-refus", Boolean(refus));
      const fv = nombre(f.value), av = nombre(a.value);
      note.textContent = refus ? refus.message
        : fv === "" && av === "" ? ""
        : "coefficient a = " + ((typeof fv === "number" ? fv : 1) * Math.cos(((typeof av === "number" ? av : 0) * Math.PI) / 180)).toLocaleString("fr-FR", { maximumFractionDigits: 4 });
      if (voir) App.projection.afficher({ nom: tr.querySelector(".m-nom").value.trim() || `n° ${numero}`, angle: a.value, facteur: f.value });
    };
    for (const c of [f, a]) {
      c.addEventListener("input", () => maj(true));
      c.addEventListener("focus", () => maj(true));
    }
    queueMicrotask(() => maj(false)); // la ligne est dans le tableau : le nom du maillon est lisible
    tdFacteur.append(f);
    tdAngle.append(a, note);
    return [tdFacteur, tdAngle];
  }

  // Champs que la page ne saisit pas (extra), plus le facteur et l'angle des deux colonnes ci-dessus (vide : champ retiré).
  function extraLigne(tr) {
    const extra = { ...tr._extra };
    for (const [cle, classe] of [["facteur", "m-facteur"], ["angle", "m-incl"]]) {
      const v = nombre(tr.querySelector("." + classe).value);
      if (v === "") delete extra[cle];
      else extra[cle] = v;
    }
    return extra;
  }

  // ---------- champ « Tolérance » : réaffichage d'après ISO, ES et EI, et saisie ----------

  const AIDE_TOLERANCE = "Désignation ISO (H7, g6), ±0,1 ou +0,1/-0,02. Vide : tolérance générale. Remplit ISO 286, ES et EI.";
  const ecartTexte = (v) => v.toLocaleString("en-US", { maximumFractionDigits: 9, useGrouping: false }).replace(".", ",");
  const ecartSigne = (v) => (v === 0 ? "0" : (v > 0 ? "+" : "-") + ecartTexte(Math.abs(v)));

  const AIDE_ECART = (sigle, nom) => `Écart ${nom} ${sigle} en mm (virgule ou point). Vide si une désignation ISO est saisie : calculé.`;

  // ES ou EI saisis dans la case Tolérance : ils s'écrivent dans les champs ES/EI (source de vérité) et vident la désignation ISO.
  // ES < EI : refus, rien n'est écrasé.
  function appliquerEcartsTol(tr, edite) {
    const pes = tr.querySelector(".tol-es"), pei = tr.querySelector(".tol-ei");
    const es = tr.querySelector(".m-es"), ei = tr.querySelector(".m-ei"), iso = tr.querySelector(".m-iso");
    // seul le champ édité est réécrit tel quel (même fichier d'étude que dans les champs ES/EI) ; l'autre garde sa valeur
    let tes = edite === pes ? pes.value.trim() : es.value, tei = edite === pei ? pei.value.trim() : ei.value;
    const demi = edite === pes && /^(?:±|\+\/-|\+-)\s*(\d*[.,]?\d+)$/.exec(tes); // « ±0,1 » dans ES : ES = 0,1 et EI = −0,1
    if (demi) { tes = demi[1]; tei = "-" + demi[1]; }
    const a = nombre(tes), b = nombre(tei);
    if (typeof a === "number" && typeof b === "number" && a < b) {
      const fr = (v) => ecartTexte(v).replace("-", "−");
      signalerTolerance(tr, `ES (${fr(a)}) doit être au moins égal à EI (${fr(b)}) : écrire d'abord l'écart supérieur.`);
      return afficherTolerance(tr, true); // les petits champs reprennent les écarts gardés
    }
    signalerTolerance(tr, "");
    delete tr.querySelector(".m-tol").dataset.saisie;
    if (es.value !== tes || ei.value !== tei || iso.value) {
      iso.value = "";
      iso.classList.remove("invalide");
      iso.title = "";
      es.value = tes;
      ei.value = tei;
    }
    afficherTolerance(tr);
  }

  // Message sous le champ (vide : retire l'erreur et remet l'aide).
  function signalerTolerance(tr, erreur) {
    const tol = tr.querySelector(".m-tol"), decode = tr.querySelector(".tol-decode");
    const avait = decode.classList.contains("erreur");
    tol.classList.toggle("invalide", !!erreur);
    tol.title = erreur || AIDE_TOLERANCE;
    decode.classList.toggle("erreur", !!erreur);
    if (erreur) decode.textContent = erreur;
    else if (avait) decode.textContent = "";
  }

  // Le champ se réécrit d'après ISO, ES et EI (changés à la main, par un exemple, un collage ou « Annuler ») ; ES et EI s'affichent dessous.
  // garderErreur : le refus affiché reste (ES < EI).
  function afficherTolerance(tr, garderErreur) {
    const tol = tr.querySelector(".m-tol"), decode = tr.querySelector(".tol-decode");
    if (!tol) return;
    const iso = tr.querySelector(".m-iso").value.trim();
    const ves = tr.querySelector(".m-es").value, vei = tr.querySelector(".m-ei").value;
    const es = nombre(ves), ei = nombre(vei);
    const complets = typeof es === "number" && typeof ei === "number";
    const pes = tr.querySelector(".tol-es"), pei = tr.querySelector(".tol-ei");
    const joli = (v, n) => (typeof n === "number" ? ecartSigne(n) : v);
    for (const [p, v, n] of [[pes, ves, es], [pei, vei, ei]]) {
      if (document.activeElement !== p || garderErreur) p.value = joli(v, n); // pas pendant la frappe
      p.readOnly = !!iso;
      p.classList.toggle("calcule", !!iso);
    }
    if (tol.dataset.saisie) return; // frappe en cours : la validation décide
    let texte = "";
    if (complets) texte = iso || (es === -ei && es > 0 ? "±" + ecartTexte(es) : `${ecartSigne(es)} / ${ecartSigne(ei)}`);
    else if (iso) texte = iso;
    tol.value = texte;
    tol.classList.remove("invalide");
    tol.title = AIDE_TOLERANCE;
    if (garderErreur) return;
    decode.classList.remove("erreur");
    decode.textContent = !complets && (ves !== "" || vei !== "") ? "ES ou EI incomplet" : "";
  }

  // Un texte saisi (ou collé) devient ISO, ES et EI. Refus (texte illisible, ES < EI, désignation inconnue) : rien n'est écrasé.
  async function lireToleranceTexte(texte, cote) {
    if (!pont) return { erreur: "Le calcul se charge : réessayez dans un instant." };
    let r;
    try { r = JSON.parse(await pont.toleranceLire(texte, typeof cote === "number" ? cote : null)); } catch (e) { return { erreur: "Tolérance non vérifiée : " + e }; }
    if (r.genre === "iso" && typeof cote !== "number") return { erreur: "Saisissez d'abord la cote nominale : les écarts en dépendent." };
    return r;
  }

  const ecartsEcrits = (r) => (r.genre === "ecarts" ? { iso: "", es: App.virgule(r.es), ei: App.virgule(r.ei) } : r.genre === "vide" ? { iso: "", es: "", ei: "" } : { iso: r.iso });

  // doux : pendant la frappe. Saisie vide ou refusée : rien n'est signalé ni écrasé, et le champ n'est pas réécrit.
  function appliquerTolerance(tr, doux) {
    const attente = poserTolerance(tr, doux), fini = () => ecartsAttendus.delete(attente);
    ecartsAttendus.add(attente);
    attente.then(fini, fini);
    return attente;
  }

  async function poserTolerance(tr, doux) {
    const tol = tr.querySelector(".m-tol"), texte = tol.value;
    if (doux && !texte.trim()) return; // tout effacé : ES et EI ne sont vidés qu'à la validation
    const etat = () => (doux ? [".m-cote"] : [".m-cote", ".m-iso", ".m-es", ".m-ei"]).map((c) => tr.querySelector(c).value).join("|");
    const avant = etat();
    if (!doux) {
      delete tol.dataset.saisie;
      signalerTolerance(tr, "");
    }
    const r = await lireToleranceTexte(texte, nombre(tr.querySelector(".m-cote").value));
    if (tol.value !== texte || etat() !== avant) return; // saisie changée entre-temps : la nouvelle saisie décide
    if (r.erreur) return doux ? undefined : signalerTolerance(tr, r.erreur);
    const champs = ecartsEcrits(r), iso = tr.querySelector(".m-iso");
    iso.value = champs.iso;
    iso.classList.remove("invalide");
    iso.title = "";
    if (champs.es !== undefined) {
      tr.querySelector(".m-es").value = champs.es;
      tr.querySelector(".m-ei").value = champs.ei;
    } else await appliquerIso(tr); // désignation : ES et EI viennent du calcul
    afficherTolerance(tr);
    apercuDiffere();
  }

  // ---------- désignation ISO 286 : liste déroulante, écarts ES et EI remplis ----------

  const cacheIso = new Map(); // cote → promesse de la liste [désignation, texte] : un seul appel du pont par cote
  let coteListeIso = null; // cote de la dernière liste demandée : une réponse plus ancienne ne la remplace pas

  function listeIso(coteTexte) {
    const c = nombre(coteTexte), dl = $("liste-iso");
    coteListeIso = c;
    if (typeof c !== "number" || !(c > 0)) return dl.replaceChildren();
    if (!cacheIso.has(c)) {
      cacheIso.set(c, pont.isoListe(c).then((t) => JSON.parse(t)));
      cacheIso.get(c).catch(() => cacheIso.delete(c)); // redemandée la prochaine fois
    }
    cacheIso.get(c).then((liste) => {
      if (coteListeIso !== c) return;
      dl.replaceChildren(...liste.map(([d, texte]) => Object.assign(document.createElement("option"), { value: d, label: texte, textContent: texte })));
    }, (e) => console.warn("Liste ISO 286 indisponible :", e));
  }

  // Une désignation saisie ou choisie remplit ES et EI d'après la cote de la ligne ; une désignation fausse est signalée sur la case.
  const ecartsAttendus = new Set(); // remplissages en cours : « Calculer » les attend, sinon la saisie changerait juste après
  function appliquerIso(tr) {
    const remplissage = remplirEcarts(tr), fini = () => ecartsAttendus.delete(remplissage);
    ecartsAttendus.add(remplissage);
    remplissage.then(fini, fini);
    return remplissage;
  }

  async function remplirEcarts(tr) {
    try { await remplirEcartsIso(tr); } finally { afficherTolerance(tr); }
  }

  async function remplirEcartsIso(tr) {
    const iso = tr.querySelector(".m-iso"), champCote = tr.querySelector(".m-cote"), c = nombre(champCote.value), d = iso.value.trim();
    iso.classList.remove("invalide");
    iso.title = "";
    if (!d) return;
    const signaler = (texte) => { iso.classList.add("invalide"); iso.title = texte; };
    if (typeof c !== "number") return signaler("Saisissez d'abord la cote nominale : les écarts en dépendent.");
    let r;
    try { r = JSON.parse(await pont.isoEcarts(d, c)); } catch (e) { r = { erreur: "Désignation non vérifiée : " + e }; }
    if (iso.value.trim() !== d || nombre(champCote.value) !== c) return; // saisie changée entre-temps : la nouvelle demande décide
    if (r.erreur) return signaler(r.erreur);
    const es = tr.querySelector(".m-es"), ei = tr.querySelector(".m-ei");
    if (nombre(es.value) === r.es && nombre(ei.value) === r.ei) return;
    // écarts ajoutés à l'état affiché de l'historique, sans nouvelle entrée : sinon « Annuler » reviendrait sans cesse ici
    const complete = JSON.stringify(lireCommun()) === pile[position];
    es.value = App.virgule(r.es);
    ei.value = App.virgule(r.ei);
    if (complete) {
      const avant = pile[position];
      pile[position] = JSON.stringify(lireCommun());
      if (suppression && suppression.etat === avant) suppression.etat = pile[position]; // le message « Annuler » reste valable
      garderEtude(pile[position]);
    }
    apercuDiffere(); // un aperçu déjà lancé avait les anciens écarts
  }

  // ---------- collage depuis un tableur ----------

  // Cellules copiées d'un tableur → lignes {nom, sens, iso, cote, es, ei} : un texte = nom, « + » ou « − » = sens, « h7 » après le nom = désignation
  // ISO 286, puis les nombres dans l'ordre cote, ES, EI. Une ligne sans nombre (titres de colonnes) est ignorée.
  const sansMilliers = (c) => App.sansMilliers(c);
  const N_TOL = "\\d+(?:[.,]\\d+)?";
  const CELLULE_TOLERANCE = new RegExp(`^(?:(?:±|\\+/-|\\+-)\\s*${N_TOL}|[-+−]?${N_TOL}\\s*(?:[/;]|\\s)\\s*[-+−]?${N_TOL}|[-+−]${N_TOL}\\s*[-+−]${N_TOL})$`);

  // Tolérance collée, après son analyse par le calcul. Refusée alors qu'elle précédait tout nombre : elle a pu prendre la place de la cote,
  // les nombres suivants seraient décalés et ne sont pas écrits.
  function poserToleranceCollee(l, r) {
    if (r.erreur) { if (l.tolDevant) { delete l.cote; delete l.es; delete l.ei; } }
    else if (l.es === undefined) Object.assign(l, ecartsEcrits(r));
    delete l.tol;
    delete l.tolDevant;
  }

  // Cellules séparées par des tabulations ; sinon par « ; » s'il y en a deux sur une ligne (un seul : « 0,1;-0,1 » est une tolérance).
  const separateur = (texte) => (!texte.includes("\t") && /^[^\n]*;[^\n]*;/m.test(texte) ? ";" : "\t");
  const estTableau = (texte) => /[\t\n]/.test(texte.replace(/[\r\n]+$/, "")) || separateur(texte) === ";";
  const estNombre = (c) => /^[-+−]?\d+(?:[.,]\d+)?$/.test(c);

  // Cellules vides : les colonnes de la cote, d'ES et d'EI, communes à toutes les lignes. Au-delà de trois, les premières toujours
  // vides (colonne ISO…) sont écartées.
  function colonnesNombres(rangees) {
    const vide = (j) => rangees.every((r) => !r[j]);
    const largeur = Math.max(0, ...rangees.map((r) => r.length));
    const avec = [...Array(largeur).keys()].filter((j) => rangees.some((r) => estNombre(r[j] || "")));
    if (!avec.length) return [];
    let debut = avec[0];
    let sens = debut - 1; // colonnes vides après le sens : la cote manque, ES ne prend pas sa place
    while (sens >= 0 && vide(sens)) sens--;
    if (sens >= 0 && rangees.some((r) => /^[-+−]$/.test(r[sens] || ""))) debut = sens + 1;
    const colonnes = [];
    for (let j = debut; j <= avec[avec.length - 1]; j++) if (avec.includes(j) || vide(j)) colonnes.push(j);
    while (colonnes.length > 3 && colonnes.some(vide)) colonnes.splice(colonnes.findIndex(vide), 1);
    return colonnes.slice(0, 3);
  }

  // Ligne collée posée sur le maillon courant. Cellules vides : la désignation ISO n'est retirée que si un écart la remplace.
  const fusionLigne = (courante, l, garderIso) =>
    ({ ...(courante || MAILLON_VIDE), ...(garderIso || (l.vides && l.es === undefined && l.ei === undefined) ? {} : { iso: "" }), ...l });

  function collage(texte) {
    const sep = separateur(texte), lignes = [];
    const rangees = texte.replace(/\r/g, "").split("\n").map((l) => l.split(sep).map((x) => sansMilliers(x.trim())));
    const donnees = rangees.filter((r) => r.some((c) => estNombre(c) || CELLULE_TOLERANCE.test(c)));
    // sans cellule vide, les nombres sont pris dans l'ordre (lignes de longueurs différentes comprises)
    const colonnes = donnees.some((r) => r.includes("")) ? colonnesNombres(donnees) : null;
    for (const r of rangees) {
      const m = {}, nombres = [];
      for (const c of r.filter(Boolean)) {
        if (CELLULE_TOLERANCE.test(c) && m.tol === undefined) { m.tol = c; if (!nombres.length) m.tolDevant = true; } // « ±0,1 », « +0,1/-0,02 » : analysé par le calcul
        else if (/^[-+−]$/.test(c) && m.sens === undefined) m.sens = c === "+" ? "+" : "-";
        else if (estNombre(c)) nombres.push(c.replace("−", "-"));
        else if (m.nom !== undefined && /^[A-Za-z]{1,2}\d{1,2}$/.test(c)) m.iso = c;
        else if (m.nom === undefined) m.nom = c;
      }
      if (!nombres.length && m.tol === undefined) continue;
      const places = colonnes ? colonnes.map((j) => (estNombre(r[j] || "") ? r[j].replace("−", "-") : undefined)) : nombres;
      if (colonnes) Object.defineProperty(m, "vides", { value: true }); // non énumérable : ne passe pas dans le maillon
      ["cote", "es", "ei"].forEach((k, i) => { if (places[i] !== undefined) m[k] = places[i]; });
      lignes.push(m);
    }
    return lignes;
  }

  // ---------- sauvegarde automatique, nom de fichier, lien de partage ----------

  const CLE_ETUDE = "chainecotes.etude"; // dernière étude, reprise à la prochaine visite

  function etudeGardee() {
    try {
      const p = JSON.parse(localStorage.getItem(CLE_ETUDE) || "null");
      return p && p.condition && Array.isArray(p.maillons) && p.maillons.length ? p : null;
    } catch (e) { return null; }
  }

  // Étude remplacée par un lien : gardée à part jusqu'au retour, sinon la visite suivante ne reprendrait que celle du lien.
  const CLE_PRECEDENTE = "chainecotes.precedente"; // { probleme, revisions }
  const CLE_LIEN = "chainecotes.lien"; // étude d'un lien telle qu'ouverte : inchangée, elle ne remplace pas la précédente
  const empreinteCas = (p) => JSON.stringify([p.condition.nom, p.condition.jmin, p.condition.jmax, p.maillons.map((m) => [m.nom, m.sens, m.cote, m.es, m.ei])]);
  const lireStock = (cle) => { try { return localStorage.getItem(cle); } catch (e) { return null; } };
  const montrerRetour = () => { $("revenir").hidden = !lireStock(CLE_PRECEDENTE); };

  // Faux : le navigateur refuse de la garder.
  function garderPrecedente() {
    memoriser();
    const commun = lireCommun();
    if (pile[position] === lireStock(CLE_LIEN) || empreinteCas(commun) === empreinteCas(CAS_DE_BASE)) return true; // rien à perdre
    const pieces = vue.pourFichier(), plan = libre ? libre.pourFichier() : null;
    try {
      localStorage.setItem(CLE_PRECEDENTE, JSON.stringify({ probleme: { ...commun, ...(pieces ? { pieces } : {}), ...(plan ? { plan } : {}) }, revisions: etude.revisions }));
      return true;
    } catch (e) { return false; }
  }

  // Remplace l'étude par une étude déjà contrôlée (lien, précédente, autre onglet).
  function installer(p, revisions) {
    etude = { cartouche: p.cartouche || null, revisions: revisions || [], pieces: p.pieces || null, plan: null };
    poserProbleme(p);
    poserPlan(p.plan);
    $("resultats").hidden = true;
    App.message($("erreur"), "erreur", "");
    apercu();
  }

  function revenir() {
    let g = null;
    try { g = JSON.parse(lireStock(CLE_PRECEDENTE)); } catch (e) { /* illisible */ }
    if (!g || App.etudes.controlerEtude(g.probleme)) return messageFichier("erreur", "Étude précédente illisible.");
    const annuler = avantRemplacement(), avant = lireStock(CLE_PRECEDENTE);
    garderPrecedente(); // l'étude quittée, si elle a changé depuis le lien, prend la place
    if (lireStock(CLE_PRECEDENTE) === avant) try { localStorage.removeItem(CLE_PRECEDENTE); } catch (e) { /* sans mémoire */ }
    installer(g.probleme, Array.isArray(g.revisions) ? g.revisions : []);
    montrerRetour();
    messageFichier("succes", "Étude précédente rétablie.");
    annuler("Étude remplacée par la précédente");
  }

  // Bandeau du haut de la page : stockage plein, ou étude changée dans un autre onglet.
  function alerter(texte, bouton) {
    const zone = $("etude-alerte");
    App.message(zone, "avertissement", texte);
    if (bouton && texte) zone.append(" ", bouton);
  }
  let pleinSignale = false; // le bandeau affiché parle du stockage

  function reprendreAutreOnglet() {
    const p = etudeGardee();
    let revisions = [];
    try { revisions = JSON.parse(lireStock("chainecotes.revisions") || "[]"); } catch (e) { /* illisibles : sans elles */ }
    alerter("");
    if (!p || App.etudes.controlerEtude(p)) return messageFichier("erreur", "Étude de l'autre onglet illisible.");
    const annuler = avantRemplacement();
    installer({ ...p, plan: planGarde() }, Array.isArray(revisions) ? revisions : []);
    annuler("Étude remplacée par celle de l'autre onglet");
  }

  function autreOnglet(e) {
    if (e.key !== CLE_ETUDE || !e.newValue || e.newValue === pile[position]) return;
    const b = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit", textContent: "Reprendre la sienne" });
    b.addEventListener("click", reprendreAutreOnglet);
    pleinSignale = false;
    alerter("Étude modifiée dans un autre onglet : la prochaine saisie ici la remplacera.", b);
  }

  // « chaine_jeu_axial » d'après le nom de la cote condition (sans accents ni espaces).
  const nomFichier = () => "chaine_" + ($("c-nom").value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^A-Za-z0-9]+/g, "_").replace(/^_+|_+$/g, "").toLowerCase() || "de_cotes");

  // Le lien contient l'étude compressée, après le « # » : elle ne passe par aucun serveur.
  async function lireLimite(flux, max = 2e6) { // un lien piégé ne doit pas se décompresser en gigaoctets
    const lecteur = flux.getReader(), morceaux = [];
    let total = 0;
    for (;;) {
      const { done, value } = await lecteur.read();
      if (done) break;
      total += value.length;
      if (total > max) { lecteur.cancel(); throw new Error("contenu trop volumineux"); }
      morceaux.push(value);
    }
    return new TextDecoder().decode(await new Blob(morceaux).arrayBuffer());
  }

  const LIEN_MAX = 8000;
  async function lienDe(etudeLue) {
    const flux = new Blob([JSON.stringify(etudeLue)]).stream().pipeThrough(new CompressionStream("deflate-raw"));
    const octets = new Uint8Array(await new Response(flux).arrayBuffer());
    return location.href.split("#")[0] + "#etude=" + btoa(String.fromCharCode(...octets)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  }

  // Pièces saisies qui ne partent pas avec l'étude (maillons changés depuis la saisie, ou deux cotes condition) : phrase d'avertissement, sinon "".
  // À appeler quand `vue.pourFichier()` a renvoyé null.
  const piecesEcartees = () => !vue.ecartees() ? "" : $("deux-cf").checked
    ? "Pièces non enregistrées : le format à deux cotes condition n'en contient pas."
    : "Pièces non enregistrées : les maillons ont changé (nom, sens ou nombre) depuis la saisie par pièces. Rouvrez la vue Pièces pour les accorder.";

  async function copierLien() {
    try {
      const base = lireCommun(), pieces = vue.pourFichier(), plan = libre ? libre.pourFichier() : null;
      const blocs = { ...(pieces ? { pieces } : {}), ...(plan ? { plan } : {}) };
      if (etude.revisions.length) blocs.revisions = etude.revisions;
      let lien = await lienDe({ ...base, ...blocs }), sansPieces = false, sansPlan = false, sansRevisions = false;
      if (blocs.revisions && lien.length > LIEN_MAX) { delete blocs.revisions; sansRevisions = true; lien = await lienDe({ ...base, ...blocs }); }
      if (plan && lien.length > LIEN_MAX) { delete blocs.plan; sansPlan = true; lien = await lienDe({ ...base, ...blocs }); } // lien trop long avec le plan : sans lui d'abord
      if (pieces && lien.length > LIEN_MAX) { lien = await lienDe(base); sansPieces = true; } // encore trop long avec les pièces : l'étude seule
      if (lien.length > LIEN_MAX) return messageFichier("avertissement", "Étude trop grande pour un lien : utilisez « Enregistrer l'étude » et envoyez le fichier.");
      const ecartees = pieces ? "" : piecesEcartees();
      const copie = await App.copier(lien);
      App.confirmer($("copier-lien"), copie, "Lien copié", "Copie impossible", copie ? "Lien copié : collez-le dans un message." : "Copie refusée par le navigateur.");
      messageFichier(copie ? (sansPieces || sansPlan || sansRevisions || ecartees ? "avertissement" : "succes") : "erreur", copie
        ? "Lien copié : collez-le dans un message. Il contient l'étude, rien n'est envoyé sur Internet." + (sansPieces ? " Les pièces en sont omises (lien trop long) : elles partent avec « Enregistrer l'étude »." : "") + (sansPlan ? " Le dessin libre en est omis (lien trop long) : il part avec « Enregistrer l'étude »." : "") + (sansRevisions ? " Les révisions en sont omises (lien trop long) : elles partent avec « Enregistrer l'étude »." : "") + (ecartees ? " " + ecartees : "")
        : "Copie impossible : le navigateur l'a refusée.");
    } catch (e) { messageFichier("erreur", "Lien impossible : " + e.message); }
  }

  async function ouvrirLien() {
    const m = /^#etude=([A-Za-z0-9_-]+)$/.exec(location.hash);
    if (!m) return;
    history.replaceState(history.state, "", location.href.split("#")[0]); // un F5 ne doit pas écraser les modifications faites ensuite
    lienEnAttente = true;
    effacerApercuGarde();
    try {
      const octets = Uint8Array.from(atob(m[1].replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
      const p = JSON.parse(await lireLimite(new Blob([octets]).stream().pipeThrough(new DecompressionStream("deflate-raw"))));
      const refus = App.etudes.controlerEtude(p); // tout est contrôlé avant de toucher à la saisie
      if (refus) throw new Error(refus);
      const annuler = avantRemplacement();
      const gardee = garderPrecedente();
      lienEnAttente = false;
      installer(p, (App.etudes.nettoyerRevisions(p.revisions) || []).filter((r) => !App.etudes.controlerEtude(r.probleme)));
      try { localStorage.setItem(CLE_LIEN, JSON.stringify(lireCommun())); } catch (e) { /* sans mémoire */ }
      montrerRetour();
      if (gardee) messageFichier("succes", "Étude ouverte depuis un lien. Cliquez sur Calculer.");
      else messageFichier("avertissement", "Étude ouverte depuis un lien. Stockage plein : la précédente n'est pas gardée, faites « ↶ Annuler » pour la retrouver.");
      annuler("Étude remplacée par celle du lien");
    } catch (e) {
      console.warn("Lien d'étude :", e);
      messageFichier("erreur", "Lien illisible : il est incomplet ou abîmé. Copiez-le de nouveau en entier.");
      lienEnAttente = false;
      montrerApercuGarde(); // l'étude affichée reste celle d'avant
    }
    App.afficherPage("analyser", { remplacer: true }); // l'adresse du lien devient celle de l'étude
  }

  // ---------- problème ↔ saisie ----------

  // État complet de la saisie : une chaîne, ou deux (condition2 et sens2 de chaque maillon) quand « Deux cotes condition » est cochée.
  function lireCommun() {
    const deux = $("deux-cf").checked;
    const therm = $("thermique").checked;
    const maillons = lireMaillons().map((m) => ({
      ...m.extra,
      nom: m.nom, sens: m.sens, ...(deux ? { sens2: m.sens2 } : {}), loi: m.loi, iso: m.iso.trim(),
      cote: nombre(m.cote), es: nombre(m.es), ei: nombre(m.ei),
      image: m.image, // gardée même si « Représentation » est décochée
      imageAngle: nombre(m.imageAngle),
      ...(therm ? { materiau: m.materiau, alpha: nombre(m.alpha), tservice: nombre(m.tservice) } : {}),
    }));
    const probleme = {
      condition: { nom: $("c-nom").value, jmin: nombre($("c-jmin").value), jmax: nombre($("c-jmax").value) },
      reglages: {
        kSigma: nombre($("r-k").value), tref: nombre($("r-tref").value), tservice: nombre($("r-tserv").value),
        modeT: $("r-mode").value, decentrage: nombre($("r-dec").value), tolGenerale: $("r-tolgen").value,
      },
      maillons,
    };
    if (deux) probleme.condition2 = { nom: $("c2-nom").value, jmin: nombre($("c2-jmin").value), jmax: nombre($("c2-jmax").value) };
    if (etude.cartouche) probleme.cartouche = etude.cartouche;
    return probleme;
  }

  // Une cote est dans la chaîne si son sens y est « + » ou « − » (toujours vrai avec une seule cote condition).
  const dansChaine = (sens, deux) => !deux || sens === "+" || sens === "-";
  const cfActive = () => ($("deux-cf").checked && document.querySelector('input[name="cf-actif"]:checked').value === "2" ? 2 : 1);

  // Problème d'une seule chaîne (CF1 ou CF2) tiré de l'état complet : ce que le calcul de l'application reçoit.
  function chaineCF(c, k) {
    const deux = c.condition2 !== undefined;
    const cle = k === 2 ? "sens2" : "sens";
    const { condition2, ...base } = c;
    return {
      ...base,
      condition: k === 2 ? condition2 : c.condition,
      maillons: c.maillons.filter((m) => dansChaine(m[cle], deux)).map((m) => { const { sens2, ...reste } = m; return { ...reste, sens: m[cle] }; }),
    };
  }
  const lignesCF = (k) => lireMaillons().filter((m) => dansChaine(k === 2 ? m.sens2 : m.sens, $("deux-cf").checked));
  const indicesCF = (k) => lireMaillons().map((m, i) => (dansChaine(k === 2 ? m.sens2 : m.sens, $("deux-cf").checked) ? i : -1)).filter((i) => i >= 0);

  // Problème de la cote condition active : celui des pages Optimiser, Comparer et Dossier.
  function lireProbleme() {
    return chaineCF(lireCommun(), cfActive());
  }

  // Maillon d'un problème (champs absents ou null possibles) → ligne du tableau ; les champs non saisis vont dans extra.
  function versLigne(m) {
    return {
      ...MAILLON_VIDE, ...Object.fromEntries(CHAMPS_CONNUS.filter((k) => m[k] != null).map((k) => [k, m[k]])),
      extra: Object.fromEntries(Object.entries(m).filter(([k]) => !CHAMPS_CONNUS.includes(k))),
    };
  }

  function poserProbleme(p) {
    const c = p.condition || {}, r = p.reglages || {};
    $("c-nom").value = c.nom ?? "Jeu J";
    const v = App.virgule;
    $("c-jmin").value = v(c.jmin ?? "");
    $("c-jmax").value = v(c.jmax ?? "");
    $("r-k").value = v(r.kSigma ?? 3);
    $("r-tref").value = v(r.tref ?? 20);
    $("r-tserv").value = v(r.tservice ?? r.tref ?? 20);
    $("r-mode").value = r.modeT ?? "uniforme";
    $("r-dec").value = v(r.decentrage ?? 0);
    $("r-tolgen").value = r.tolGenerale ?? "";
    const c2 = p.condition2;
    $("deux-cf").checked = Boolean(c2);
    $("c2-nom").value = c2 ? c2.nom ?? "Jeu J2" : "Jeu J2";
    $("c2-jmin").value = c2 ? v(c2.jmin ?? "") : "";
    $("c2-jmax").value = c2 ? v(c2.jmax ?? "") : "";
    document.querySelector('input[name="cf-actif"][value="1"]').checked = true;
    const maillons = (p.maillons || []).map(versLigne);
    afficherMaillons(maillons, true);
    // la température de chaque maillon (20 °C dans les fichiers du bureau) ne compte pas : seuls un matériau, un α,
    // le mode « par cote » ou une température de service différente de la référence activent l'effet thermique
    const avecThermique = maillons.some((m) => m.materiau || m.alpha !== "")
      || r.modeT === "par_cote" || (r.tservice != null && r.tservice !== (r.tref ?? 20));
    $("thermique").checked = avecThermique;
    $("representation").checked = maillons.some((m) => m.image);
    colonnesThermiques();
    document.dispatchEvent(new Event("etuderemplacee")); // le cartouche du dossier suit la nouvelle étude
  }

  function colonnesThermiques() {
    const t = $("maillons");
    t.classList.toggle("therm", $("thermique").checked);
    t.classList.toggle("tcote", $("thermique").checked && $("r-mode").value === "par_cote");
    t.classList.toggle("images", $("representation").checked);
    t.classList.toggle("ecarts", colonnes.ecarts);
    t.classList.toggle("loi", colonnes.loi);
    t.classList.toggle("levier", colonnes.levier);
    $("levier-aide").hidden = !colonnes.levier;
    const deux = $("deux-cf").checked;
    for (const [id, actif] of [["col-ecarts", colonnes.ecarts], ["col-loi", colonnes.loi], ["col-levier", colonnes.levier], ["col-therm", $("thermique").checked], ["col-image", $("representation").checked], ["col-cf2", deux]]) {
      $(id).setAttribute("aria-pressed", String(actif));
    }
    vue.permettre(deux);
    if (libre) libre.permettre(deux);
    if (deux && libreActif) { libreActif = false; majGuide(); } // « Libre » ne gère qu'une cote condition : retour à l'affichage Expert
    else majBoutonLibre();
    t.classList.toggle("cf2", deux);
    $("cf2-champs").hidden = !deux;
    $("cf-choix").hidden = !deux;
    $("perso-zone").hidden = !$("representation").checked;
    $("zone-maillons").classList.toggle("large", $("representation").checked || $("thermique").checked || colonnes.ecarts || colonnes.loi || colonnes.levier || deux || vue.active()); // colonnes en plus : tableau plus large
  }

  // ---------- aperçu en direct ----------

  // Deux minuteries : le dessin (schéma et verdict) suit vite la saisie ; le reste (historique « Annuler », résultat
  // « ancien », résumés) attend la vraie pause. « dessine » : l'état au dernier dessin demandé.
  let minuterie = null, minuterieDessin = null, dessine = null;
  const etatDessin = () => JSON.stringify(lireCommun()) + $("representation").checked + vue.active();
  function apercuDiffere() {
    clearTimeout(minuterieDessin);
    clearTimeout(minuterie);
    minuterieDessin = setTimeout(lancerApercu, 150);
    minuterie = setTimeout(() => (etatDessin() === dessine ? suivre() : apercu()), 350);
  }

  // ---------- vue « Libre » : repères des lignes du tableau et plan (js/libre.js) ----------

  const lignesTableau = () => [...document.querySelectorAll("#maillons tbody tr")];
  const ligneDePlan = (id) => lignesTableau().find((tr) => tr._idPlan === id) || null;
  let compteurPlan = 0;
  // Repère de la ligne dans le dessin (« L1 », « L2 »…) : donné au premier besoin, jamais réutilisé dans cette page.
  function reperer(tr) {
    if (!tr._idPlan) {
      let id;
      do id = "L" + ++compteurPlan; while (ligneDePlan(id));
      tr._idPlan = id;
    }
    return tr._idPlan;
  }
  // État du dessin pour l'historique : le plan lu par la vue, et le repère de chaque ligne du tableau.
  const etatPlan = () => ({ plan: libre ? JSON.stringify(libre.lire() ?? null) : "", ids: lignesTableau().map((tr) => tr._idPlan || "") });
  // Étude remplacée : son plan (ou aucun) est confié à la vue, une fois les lignes affichées.
  function poserPlan(plan) {
    etude.plan = plan || null;
    if (!libre) return;
    libre.reprise(etude.plan);
    if (etude.plan && libreDispo()) basculerMode("libre"); // une étude qui a un plan s'ouvre dans la vue Libre (reprise ne l'active pas)
  }

  // Accès de la vue « Libre » à l'étude : les lignes de la chaîne active (repère `id` : propriété tr._idPlan, qui reste sur la ligne
  // quand le tableau est réaffiché), la cote condition, l'historique et les messages. Les champs des lignes sont du texte, tel que saisi
  // (« 12,5 », vide possible) ; seule la cote condition donne des nombres (null : limite absente ou illisible).
  function etudeLibre() {
    const num = (v) => { const n = nombre(v); return typeof n === "number" ? n : null; };
    const poser = (tr, classe, valeur) => { // écrit dans le vrai champ, comme une saisie (« input » puis « change ») ; faux : rien n'a changé
      const el = tr.querySelector("." + classe), brut = valeur === null || valeur === undefined ? "" : String(valeur);
      const texte = ["nom", "sens", "loi", "iso"].some((c) => classe === "m-" + c) ? brut : App.virgule(brut);
      if (el.value === texte) return false;
      el.value = texte;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    };
    // Le dessin lit le tableau tout de suite après chaque écriture : « etudechange » part sans attendre. L'aperçu (calcul, historique)
    // suit la pause de saisie habituelle (350 ms), ce qui regroupe les écritures d'un glissement ; la vue enregistre l'étape avec memoriser().
    const signaler = () => document.dispatchEvent(new Event("etudechange"));
    return {
      lignes() {
        const k = cfActive(), tous = lignesTableau(), lues = lireMaillons();
        return indicesCF(k).map((rang) => {
          const m = lues[rang], tr = tous[rang];
          return {
            id: reperer(tr), rang, nom: m.nom, sens: valeurSens(k === 2 ? m.sens2 : m.sens, false), cote: m.cote,
            angle: tr.querySelector(".m-incl").value, es: m.es, ei: m.ei, iso: m.iso.trim(), loi: m.loi,
          };
        });
      },
      creerLigne({ nom = "", sens = "+", cote = "", angle = 0 } = {}) {
        const a = num(angle) ?? 0, plus = sens === "-" ? "-" : "+";
        const ligne = { ...MAILLON_VIDE, nom, sens: plus, sens2: plus, cote: cote === null ? "" : App.virgule(String(cote)), extra: a !== 0 ? { angle: a } : {} };
        afficherMaillons([...lireMaillons(), ligne]);
        const nouvelle = lignesTableau().at(-1);
        const id = reperer(nouvelle);
        if (a !== 0) deplierColonnes([ligne]); // la colonne « Angle et levier » s'ouvre si un angle est posé
        apercuDiffere();
        signaler();
        return id;
      },
      ecrireLigne(id, partiels = {}) {
        const tr = ligneDePlan(id);
        if (!tr) return false;
        let change = false;
        for (const [cle, classe] of [["nom", "m-nom"], ["sens", "m-sens"], ["cote", "m-cote"], ["loi", "m-loi"], ["angle", "m-incl"], ["es", "m-es"], ["ei", "m-ei"]]) {
          if (partiels[cle] !== undefined && poser(tr, classe, partiels[cle])) change = true;
        }
        if (partiels.iso !== undefined && poser(tr, "m-iso", partiels.iso)) change = true; // en dernier : la désignation recalcule ES et EI
        if (partiels.angle !== undefined && num(partiels.angle)) deplierColonnes([{ es: "", ei: "", extra: { angle: partiels.angle } }]);
        if (change) signaler();
        return change;
      },
      supprimerLigne(id) {
        const tr = ligneDePlan(id);
        if (!tr) return;
        supprimerMaillon(lignesTableau().indexOf(tr) + 1);
        signaler();
      },
      // Plusieurs lignes d'un coup (suppression d'un point et de ses flèches) : ni étape d'historique ni message « Annuler » par ligne ;
      // la vue enregistre une seule étape ensuite, avec memoriser(). Renvoie le nombre de lignes retirées.
      supprimerLignes(ids) {
        const tous = lignesTableau();
        const rangs = new Set((Array.isArray(ids) ? ids : []).map((id) => tous.indexOf(ligneDePlan(id))).filter((i) => i >= 0));
        if (!rangs.size) return 0;
        afficherMaillons(lireMaillons().filter((_, i) => !rangs.has(i)));
        apercuDiffere();
        signaler();
        return rangs.size;
      },
      montrerLigne(id) {
        const tr = ligneDePlan(id);
        if (!tr) return;
        const bandeau = tr.closest("details");
        if (bandeau) bandeau.open = true;
        tr.scrollIntoView({ behavior: "smooth", block: "center" });
        tr.style.outline = "2px solid var(--accent)"; // surlignage temporaire de la ligne
        tr.style.outlineOffset = "-2px";
        setTimeout(() => { tr.style.outline = ""; tr.style.outlineOffset = ""; }, 1600);
      },
      lierLigne(rang) {
        const tr = lignesTableau()[rang];
        return tr ? reperer(tr) : null;
      },
      condition: () => ({ nom: $("c-nom").value, jmin: num($("c-jmin").value), jmax: num($("c-jmax").value), jminTexte: $("c-jmin").value, jmaxTexte: $("c-jmax").value }),
      // Écrit nom, Jmin et/ou Jmax (ceux qui sont donnés) dans les vrais champs de la cote condition, comme une saisie ; faux : rien n'a changé.
      poserCondition({ nom, jmin, jmax } = {}) {
        let change = false;
        for (const [valeur, id] of [[nom, "c-nom"], [jmin, "c-jmin"], [jmax, "c-jmax"]]) {
          if (valeur === undefined) continue;
          const el = $(id), brut = valeur === null ? "" : String(valeur), t = id === "c-nom" ? brut : App.virgule(brut);
          if (el.value === t) continue;
          el.value = t;
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true }));
          change = true;
        }
        if (change) signaler();
        return change;
      },
      montrerCondition() {
        const champ = $("c-nom"), bandeau = champ.closest("details");
        if (bandeau) bandeau.open = true;
        champ.scrollIntoView({ behavior: "smooth", block: "center" });
        champ.focus({ preventScroll: true });
      },
      memoriser: () => memoriser(),
      message: (texte, niveau = "succes") => messageFichier(niveau === "info" ? "succes" : niveau, texte),
      apercu: () => apercu(),
    };
  }

  // ---------- historique : Ctrl+Z / Ctrl+Y sur toute l'étude (ajout, suppression, exemple chargé, saisie) ----------

  const pile = []; // instantanés de l'étude (texte JSON) ; position = instantané affiché
  const pileRevisions = []; // révisions de l'étude de chaque instantané (elles ne sont pas dans la saisie)
  const pilePlans = []; // dessin de la vue « Libre » (et repères des lignes) de chaque instantané : un seul Ctrl+Z annule dessin et ligne ensemble
  const CLE_REVISIONS = "chainecotes.revisions"; // révisions de la dernière étude, reprises avec elle
  const CLE_PLAN = "chainecotes.plan"; // plan de la vue « Libre » de la dernière étude, repris avec elle
  const memesRevisions = (a, b) => a === b || (a?.length === 0 && b?.length === 0);
  let position = -1;
  let restauration = false;
  const MAX_HISTORIQUE = 100;

  // Garde l'étude dans ce navigateur ; la mention de la page ne s'affiche que si l'écriture a réussi.
  function garderEtude(instantane) {
    // étude refusée par le navigateur : on s'arrête, l'ancienne reste entière avec ses révisions et son plan
    try { localStorage.setItem(CLE_ETUDE, instantane); } catch (e) {
      $("etude-gardee").hidden = true;
      pleinSignale = true;
      alerter("Stockage du navigateur plein ou interdit : cette étude n'est pas gardée. Enregistrez-la en fichier.");
      return;
    }
    const perdus = [];
    try {
      localStorage.removeItem(CLE_REVISIONS); // d'abord : jamais les révisions d'une autre étude
      if (etude.revisions.length) localStorage.setItem(CLE_REVISIONS, JSON.stringify(etude.revisions));
    } catch (e) { perdus.push("les révisions"); }
    try { // plan de la vue « Libre » : d'abord retiré, jamais celui d'une autre étude
      localStorage.removeItem(CLE_PLAN);
      const plan = libre && libre.pourFichier();
      if (plan) localStorage.setItem(CLE_PLAN, JSON.stringify(plan));
    } catch (e) { perdus.push("le dessin libre"); }
    $("etude-gardee").hidden = perdus.includes("les révisions");
    if (perdus.length) alerter(`Stockage du navigateur plein : non gardé, ${perdus.join(" et ")}. Enregistrez l'étude en fichier.`);
    else if (pleinSignale) alerter("");
    pleinSignale = perdus.length > 0;
  }

  const planGarde = () => { try { return JSON.parse(localStorage.getItem(CLE_PLAN) || "null"); } catch (e) { return null; } };

  // Suppression d'un maillon : un message propose « Annuler » (l'annulation de l'historique) tant que l'étude n'a pas changé.
  let suppression = null; // { etat : étude juste après la suppression, fermer : referme le message }
  function supprimerMaillon(numero) {
    clearTimeout(minuterie);
    memoriser(); // une saisie en cours est d'abord gardée : « Annuler » revient juste avant la suppression
    const lignes = lireMaillons();
    const [retiree] = lignes.splice(numero - 1, 1);
    afficherMaillons(lignes);
    memoriser();
    apercuDiffere();
    const nom = retiree.nom.trim();
    proposerAnnuler(nom ? `Ligne « ${nom} » supprimée` : `Ligne ${numero} supprimée`);
  }

  // Message avec « Annuler », valable tant que l'étude reste celle qu'il suit. avantRetour : ce que l'historique ne garde pas.
  function proposerAnnuler(texte, avantRetour) {
    if (suppression) suppression.fermer();
    const suivi = { etat: pile[position] };
    const agir = () => {
      if (JSON.stringify(lireCommun()) !== suivi.etat) return App.messageFlottant("L'étude a changé depuis : utilisez « ↶ Annuler ».", "erreur"); // jamais une autre action faite entre-temps
      if (avantRetour) avantRetour();
      aller(-1);
    };
    suivi.fermer = App.messageFlottant(texte, "info", { libelle: "Annuler", agir });
    suppression = suivi;
  }

  // À appeler juste avant de remplacer toute l'étude (fichier, exemple, lien, étude vierge…) ; la fonction rendue, appelée après
  // l'aperçu, propose « Annuler ». Les pièces ne sont pas dans l'historique : elles sont gardées ici.
  function avantRemplacement() {
    clearTimeout(minuterie);
    memoriser();
    const avant = pile[position], pieces = etude.pieces;
    return (texte) => { if (pile[position] !== avant) proposerAnnuler(texte, () => { etude.pieces = pieces; }); };
  }

  function majHistorique() {
    if (suppression && pile[position] !== suppression.etat) { suppression.fermer(); suppression = null; } // l'étude a changé
    $("annuler").disabled = position <= 0;
    $("retablir").disabled = position >= pile.length - 1;
  }

  // Appelé à chaque aperçu (donc après chaque pause de saisie ou changement de structure) : garde l'état s'il a changé.
  let instantaneCalcule = null; // état de l'étude au dernier calcul : s'il change, le résultat affiché est « ancien »
  function marquerAncien(instantane) {
    const ancien = !$("resultats").hidden && instantaneCalcule !== null && instantane !== instantaneCalcule;
    $("resultats").classList.toggle("ancien", ancien);
    $("resultat-ancien").hidden = !ancien;
  }

  function memoriser() {
    if (restauration) return;
    const instantane = JSON.stringify(lireCommun());
    marquerAncien(instantane);
    const dessin = etatPlan();
    if (instantane === pile[position] && memesRevisions(etude.revisions, pileRevisions[position]) && dessin.plan === pilePlans[position]?.plan) {
      pilePlans[position] = dessin; // même état : seuls les repères de lignes ont pu s'ajouter, ils sont gardés sans nouvelle entrée
      return;
    }
    pile.splice(position + 1);
    pileRevisions.splice(position + 1);
    pilePlans.splice(position + 1);
    pile.push(instantane);
    pileRevisions.push(etude.revisions);
    pilePlans.push(dessin);
    if (pile.length > MAX_HISTORIQUE) { pile.shift(); pileRevisions.shift(); pilePlans.shift(); }
    garderEtude(instantane);
    position = pile.length - 1;
    majHistorique();
  }

  function aller(delta) {
    clearTimeout(minuterie);
    memoriser(); // une saisie en cours (moins de 350 ms) est d'abord gardée : on peut l'annuler
    const cible = position + delta;
    if (cible < 0 || cible >= pile.length) return;
    position = cible;
    const garder = $("representation").checked; // la case « Représentation » est un réglage d'affichage, pas une donnée
    restauration = true;
    try {
      const retrouve = JSON.parse(pile[position]);
      etude = { cartouche: retrouve.cartouche || null, revisions: pileRevisions[position], pieces: etude.pieces, plan: etude.plan }; // sans le cartouche, « Annuler » resterait bloqué ; les pièces ne sont pas dans l'historique
      poserProbleme(retrouve);
      if (libre && pilePlans[position]) { // le dessin et les repères de ses lignes reviennent avec le tableau
        const { plan, ids } = pilePlans[position];
        lignesTableau().forEach((tr, i) => { tr._idPlan = ids[i] || undefined; });
        libre.poser(JSON.parse(plan));
      }
      $("representation").checked = garder;
      colonnesThermiques();
      $("resultats").hidden = true; // les résultats affichés ne sont plus ceux de l'étude
      apercu();
    } finally {
      restauration = false;
    }
    garderEtude(JSON.stringify(lireCommun())); // l'état retrouvé est celui à reprendre à la prochaine visite
    majHistorique();
  }

  // Résumé affiché dans le titre d'un bandeau, utile quand il est replié.
  function majResumes() {
    const lim = (v, vide) => (String(v).trim() === "" ? vide : String(v).trim()); // côté sans limite : −∞ ou +∞
    $("resume-condition").textContent = `${$("c-nom").value || "sans nom"} : ${lim($("c-jmin").value, "−∞")} à ${lim($("c-jmax").value, "+∞")} mm`;
    $("cf-nom1").textContent = "CF1 : " + ($("c-nom").value || "sans nom");
    $("cf-nom2").textContent = "CF2 : " + ($("c2-nom").value || "sans nom");
    if ($("deux-cf").checked) $("resume-condition").textContent += ` ; ${$("c2-nom").value || "sans nom"} : ${lim($("c2-jmin").value, "−∞")} à ${lim($("c2-jmax").value, "+∞")} mm`;
    $("resume-maillons").textContent = `${$("maillons").tBodies[0].rows.length} maillon(s)`;
  }

  // Demande d'aperçu d'une chaîne au calcul : sa réponse, ou { exception } si l'appel a échoué.
  // echelle : flèches du schéma proportionnelles aux cotes (vrai) ou « schéma lisible » (faux), choix gardé dans ce navigateur
  const CLE_ECHELLE = "chainecotes.echelle";
  let echelle = true;
  try { echelle = localStorage.getItem(CLE_ECHELLE) !== "0"; } catch (e) { /* sans mémoire */ }
  const demandeApercu = (probleme) => {
    const texte = JSON.stringify(probleme), cle = cleApercu(texte);
    return pont.apercu(texte, echelle).then((t) => { const r = JSON.parse(t); garderApercu(cle, t); return r; }).catch((e) => ({ exception: e }));
  };

  // ---------- aperçu gardé, montré tant que Python n'a pas répondu ----------
  // Clé : édition du site, échelle et texte exact envoyé au calcul. Tout autre cas : rien n'est montré. Seuls le schéma,
  // le verdict et les contrôles sont posés ; aucun état ni bouton qui suppose Python prêt. Le vrai aperçu le remplace.
  const EDITION = document.querySelector('meta[name="build"]')?.content || "";
  const CLE_APERCUS = "chainecotes.apercus"; // [[clé, réponse du calcul], …] : les deux dernières (deux cotes condition)
  const cleApercu = (texte) => JSON.stringify([EDITION, echelle, texte]);
  let apercuGardeMontre = false, pythonARepondu = false;
  let entreeDepart = null; // [clé, réponse] de l'étude de départ (depart.json, fait par construire_web.py)
  let lienEnAttente = false; // étude d'un lien pas encore installée : l'étude encore affichée n'est pas celle demandée
  // Écarts d'une désignation ISO redemandés à l'affichage d'une étude qui les a déjà : ils ne périment pas l'aperçu gardé.
  const confirmationsIso = new WeakSet();

  function apercusGardes() {
    try {
      const a = JSON.parse(localStorage.getItem(CLE_APERCUS) || "[]");
      return Array.isArray(a) ? a : [];
    } catch (e) { return []; }
  }

  function garderApercu(cle, reponse) {
    if (!EDITION || cle.length + reponse.length > 300000) return;
    try { localStorage.setItem(CLE_APERCUS, JSON.stringify([...apercusGardes().filter((x) => x?.[0] !== cle), [cle, reponse]].slice(-2))); } catch (e) { /* stockage plein ou interdit */ }
  }

  // Réponses gardées pour la saisie actuelle (une par cote condition), ou null s'il en manque une ou si la saisie est en cours.
  function reponsesGardees(c) {
    if (lienEnAttente || tolRefusee(true) || document.querySelector("#maillons .m-tol[data-saisie]")) return null;
    if ([...ecartsAttendus].some((p) => !confirmationsIso.has(p))) return null;
    const memoire = [...apercusGardes(), entreeDepart];
    const reponses = (c.condition2 === undefined ? [1] : [1, 2]).map((k) => {
      const cle = cleApercu(JSON.stringify(chaineCF(c, k)));
      const r = JSON.parse(memoire.find((x) => x?.[0] === cle)?.[1] ?? "null");
      return r?.fig?.data && r.fig.layout && Array.isArray(r.controles) && (r.erreur || (r.pireCas && r.statistique)) ? r : null;
    });
    return reponses.every(Boolean) ? reponses : null;
  }

  function montrerApercuGarde() {
    if (pythonARepondu || !EDITION) return;
    try {
      const c = lireCommun(), reponses = reponsesGardees(c);
      if (!reponses) return effacerApercuGarde();
      apercuGardeMontre = true;
      titresCF(c);
      const [r1, r2] = reponses;
      apercuUne(r1, lignesCF(1), IDS_APERCU[0]);
      if (r2) apercuUne(r2, lignesCF(2), IDS_APERCU[1]);
      poserControles(r1, r2);
    } catch (e) { // gardé abîmé : démarrage comme sans lui
      console.warn("Aperçu gardé ignoré :", e);
      effacerApercuGarde();
    }
  }

  function effacerApercuGarde() {
    if (!apercuGardeMontre) return;
    apercuGardeMontre = false;
    for (const ids of IDS_APERCU) {
      App.message($(ids.verdict), "", "");
      App.message($(ids.stat), "", "");
      const fig = $(ids.fig);
      fig._figure = null; // un dessin qui attend plotly.js est abandonné
      window.Plotly?.purge(fig);
      $(ids.legende).textContent = "";
    }
    $("controles").replaceChildren();
  }

  function chargerDepart() {
    if (!EDITION || apercuGardeMontre) return;
    fetch("depart.json?v=" + EDITION).then((r) => (r.ok ? r.json() : null)).then((d) => {
      if (!d || typeof d.texte !== "string" || typeof d.reponse !== "string") return;
      entreeDepart = [JSON.stringify([d.edition, d.echelle, d.texte]), d.reponse]; // même règle de clé que les aperçus gardés
      montrerApercuGarde();
    }).catch(() => { /* absent, abîmé ou hors ligne : on attend Python */ });
  }

  // Aperçu d'une chaîne : verdict du pire des cas, schéma (avec silhouettes si demandé). Renvoie la réponse du pont, ou null.
  function apercuUne(r, lignes, ids) {
    if (r.exception) {
      App.message($(ids.verdict), "erreur", "Aperçu impossible : " + r.exception);
      App.message($(ids.stat), "", "");
      return null;
    }
    if (r.erreur) App.message($(ids.verdict), "avertissement", "Saisie à compléter : " + r.erreur);
    else App.message($(ids.verdict), r.pireCas.niveau, r.pireCas.texte);
    if (r.erreur) App.message($(ids.stat), "", ""); // r.statistique et r.partsVariance : part de variance par maillon, pour la colonne « Part de variance »
    else App.message($(ids.stat), r.statistique.niveau, r.statistique.texte);
    if (!vue.active()) { // vue « Pièces » : le plan de la chaîne remplace le schéma
      if ($("representation").checked) vignettes(r.fig, lignes, $(ids.fig));
      App.tracer($(ids.fig), r.fig);
      $(ids.legende).textContent = r.erreur ? "" : r.legende;
    }
    return r;
  }

  // Un seul aperçu à la fois : une saisie faite pendant qu'il se calcule en relance un, sur l'état le plus récent.
  // Rend la promesse de l'aperçu en cours.
  let apercuEnCours = null, apercuARefaire = false;
  function apercu() {
    clearTimeout(minuterieDessin); // le dessin est demandé tout de suite
    suivre();
    return lancerApercu();
  }
  function suivre() { // tout ce qui suit l'étude, sans le dessin
    marquerSaisie();
    memoriser();
    vue.suivre(); // la vue « Pièces » se raccorde à l'étude (exemple, fichier, « Annuler »)
    if (libre) libre.suivre(); // la vue « Libre » aussi : lignes ajoutées, retirées ou changées dans le tableau
    document.dispatchEvent(new Event("etudechange")); // le dossier de validation déjà généré se signale comme ancien
    majResumes();
  }
  function lancerApercu() { // l'étude n'a pas changé (bouton « Schéma lisible ») : seul le dessin est redemandé
    montrerApercuGarde(); // tant que Python n'a pas répondu : suit la saisie (montré ou effacé)
    if (apercuEnCours) {
      apercuARefaire = true;
      return apercuEnCours;
    }
    apercuEnCours = apercuCalcul().catch((e) => console.error("Aperçu :", e)).finally(() => {
      apercuEnCours = null;
      if (apercuARefaire) { apercuARefaire = false; lancerApercu(); }
    });
    return apercuEnCours;
  }

  const IDS_APERCU = [
    { verdict: "apercu-verdict", stat: "apercu-stat", fig: "apercu-fig", legende: "apercu-legende" },
    { verdict: "apercu-verdict2", stat: "apercu-stat2", fig: "apercu-fig2", legende: "apercu-legende2" },
  ];

  function titresCF(c) {
    const deux = c.condition2 !== undefined;
    $("apercu-cf2").hidden = !deux;
    $("apercu-cf1-titre").hidden = !deux;
    $("apercu-cf1-titre").textContent = "CF1 : " + (c.condition.nom || "sans nom");
    if (deux) $("apercu-cf2-titre").textContent = "CF2 : " + (c.condition2.nom || "sans nom");
  }

  function poserControles(r1, r2) {
    const avec = (r, prefixe) => r.controles.map((x) => ({ ...x, message: prefixe + x.message }));
    $("controles").replaceChildren(...[...avec(r1, r2 ? "CF1 : " : ""), ...(r2 ? avec(r2, "CF2 : ") : [])].map((x) => {
      const li = document.createElement("li");
      li.className = x.niveau;
      li.textContent = ({ erreur: "Erreur : ", avertissement: "Attention : ", info: "À noter : " }[x.niveau] || "") + x.message;
      return li;
    }));
  }

  async function apercuCalcul() {
    const c = lireCommun(), deux = c.condition2 !== undefined;
    dessine = etatDessin();
    titresCF(c);
    const lignes1 = lignesCF(1), lignes2 = deux ? lignesCF(2) : null;
    const [d1, d2] = await Promise.all([demandeApercu(chaineCF(c, 1)), deux ? demandeApercu(chaineCF(c, 2)) : null]);
    if (d1.exception || d2?.exception) effacerApercuGarde(); // rien de gardé ne reste à côté d'une erreur
    apercuGardeMontre = false;
    pythonARepondu = true;
    const r1 = apercuUne(d1, lignes1, IDS_APERCU[0]);
    const r2 = deux ? apercuUne(d2, lignes2, IDS_APERCU[1]) : null;
    poserPoids(1, r1?.partsVariance, indicesCF(1));
    poserPoids(2, deux ? r2?.partsVariance : null, deux ? indicesCF(2) : []);
    const complet = !!r1 && (!deux || !!r2), limites = conditionValide();
    maillonsValides = complet && [r1, r2].filter(Boolean).every((r) => (!r.erreur || !limites) && !r.controles.some((x) => x.niveau === "erreur" && x.maillon !== null));
    majEtapes();
    if (complet) poserControles(r1, r2);
  }

  // ---------- résultats ----------

  // Les figures d'un onglet ne sont demandées au pont qu'à sa première ouverture, avec le texte du calcul affiché, puis
  // gardées dans r.figures (la promesse tant qu'elle n'est pas arrivée, la liste ensuite).
  const ONGLETS_FIGURES = ["statistiques", "graphiques", "sensibilite"];
  function chargerFigures(r, onglet) {
    return (r.figures[onglet] ||= pont.figures(r.texte, onglet).then((t) => {
      const s = JSON.parse(t);
      if (s.erreur) throw new Error(s.erreur);
      return (r.figures[onglet] = s.figures);
    }).catch((e) => { delete r.figures[onglet]; throw e; }));
  }

  function figures(panneau, r, onglet) {
    const repere = document.createComment("figures"); // leur place, avant ce que l'onglet ajoute après elles
    panneau.append(repere);
    const poser = (liste) => {
      if (repere.parentNode !== panneau) return; // un autre onglet ou un autre calcul a été affiché entre-temps
      for (const [i, f] of liste.entries()) {
        const d = document.createElement("div");
        d.className = "figure";
        d.dataset.cle = `${panneau.getAttribute("aria-labelledby")}-${i}`; // hauteur gardée par onglet et par rang
        repere.before(d);
        App.tracer(d, f.fig);
        repere.before(App.legende(f.legende));
      }
    };
    if (Array.isArray(r.figures[onglet])) return poser(r.figures[onglet]);
    chargerFigures(r, onglet).then(poser, (e) => {
      const m = document.createElement("p");
      App.message(m, "erreur", "Graphiques indisponibles : " + e.message);
      if (repere.parentNode === panneau) repere.before(m);
    });
  }

  function onglets(r) {
    const res = r.resultats, st = r.statistiques;
    return [
      {
        id: "resultats", titre: "Résultats",
        rendu(p) {
          const repetes = r.decision?.repetes || []; // déjà sous le verdict : pas écrits deux fois
          p.append(App.metriques(res.metriques.filter(([nom]) => !repetes.includes(nom))));
          if (r.details.length) {
            const ul = document.createElement("ul");
            ul.className = "details";
            for (const d of r.details) ul.append(Object.assign(document.createElement("li"), { textContent: d }));
            p.append(ul);
          }
          p.append(App.titre("Verdicts"), App.legende(res.limites), App.tableau(res.verdicts));
          p.append(App.titre("Maillons"), App.tableau(res.maillons), App.legende(res.legendeMaillons));
          if (res.capabilite) p.append(App.titre("Capabilité de chaque cote"), App.tableau(res.capabilite));
        },
      },
      {
        id: "statistiques", titre: "Statistiques",
        rendu(p) {
          if (st.monteCarlo) p.append(App.legende(st.monteCarlo.texte), App.tableau(st.monteCarlo.table));
          else p.append(App.legende("Pas de tirage Monte-Carlo : l'écart-type du jeu est nul, il n'y a rien à simuler."));
          p.append(App.titre("Tolérancement inertiel (Pillet)"), App.metriques(st.inertiel.metriques));
          if (st.inertiel.table) {
            p.append(App.tableau(st.inertiel.table), App.legende(
              "L'inertie d'une cote mêle sa dispersion et son décentrage. Répartir l'inertie maxi du jeu également autorise des IT "
              + "environ √n fois plus larges que l'IT à contribution égale au pire des cas, à condition que chaque cote soit produite "
              + "avec cette inertie. Ordres de grandeur pour discuter d'une cotation, pas une cotation."));
          } else p.append(App.legende(st.inertiel.info));
          figures(p, r, "statistiques");
        },
      },
      { id: "graphiques", titre: "Graphiques", rendu: (p) => figures(p, r, "graphiques") },
      {
        id: "sensibilite", titre: "Sensibilité",
        rendu(p) {
          p.append(App.legende("L'indice de Sobol d'un maillon est la part de la variance du jeu qu'il explique (somme = 100 %). "
            + "Resserrer la tolérance du maillon au plus fort indice est le levier le plus efficace."));
          figures(p, r, "sensibilite");
          if (r.sensibilite.table) {
            p.append(App.tableau(r.sensibilite.table), App.legende(
              "Colonnes « si resserré » : un seul maillon est ramené à 50 % de son IT, les autres gardent leur tolérance ; moyenne du procédé et limites inchangées."));
          }
        },
      },
      {
        id: "explications", titre: "Explications du calcul",
        rendu(p) {
          for (const s of r.explications) {
            p.append(App.titre(s.titre));
            const texte = document.createElement("div");
            texte.innerHTML = App.markdown(s.texte); // texte échappé par App.markdown
            p.append(texte);
            for (const f of s.formules) {
              const d = document.createElement("div");
              d.className = "formule";
              d.innerHTML = f; // HTML produit par core/formules.texVersHtml, qui échappe le texte
              p.append(d);
            }
          }
        },
      },
    ];
  }

  // Chiffres clés et cause principale sous le verdict (données « decision » du pont) ; « Aller à la cause » ouvre le tableau
  // des maillons sur la cote qui pèse le plus.
  function afficherDecision(d) {
    $("decision").hidden = !d;
    $("jauge-zone").replaceChildren(...(d?.jauge ? [Jauge.dessiner(d.jauge)] : []));
    if (!d) return;
    $("decision-chiffres").replaceChildren(...(d.chiffres?.length ? [App.metriques(d.chiffres)] : []));
    for (const nom of $("decision-chiffres").querySelectorAll(".metrique span")) {
      if (nom.textContent.startsWith("Hors tolérance")) nom.dataset.aide = "Parties par million (ppm) : nombre d'assemblages hors limites sur un million fabriqués.";
    }
    const cause = d.principaux && d.principaux[0] && d.principaux[0].part > 0 ? d.principaux[0] : null; // sans dispersion, pas de cause
    $("decision-cause").hidden = !cause;
    if (cause) {
      const autre = d.principaux[1];
      const egalite = autre && Math.abs(autre.part - cause.part) < 0.5; // deux cotes qui pèsent pareil : on le dit
      $("decision-cause-texte").textContent = egalite
        ? `« ${cause.nom} » et « ${autre.nom} » (${Math.round(cause.part)} % de la variance du jeu chacune, à égalité)`
        : `« ${cause.nom} » (${Math.round(cause.part)} % de la variance du jeu)`;
      $("decision-aller").onclick = () => {
        const ligne = [...document.querySelectorAll("#maillons tbody tr")].find((tr) => tr.querySelector(".m-nom").value === cause.nom);
        if (!ligne) return;
        vue.basculer(false); // la cause se corrige dans le tableau
        App.afficherPage("analyser", { focus: false }); // depuis un bloc : l'adresse revient à l'étude, « Précédent » y retourne
        $("b-maillons").open = true;
        ligne.scrollIntoView({ behavior: "smooth", block: "center" });
        (ligne.querySelector(".m-iso").value ? ligne.querySelector(".m-iso") : ligne.querySelector(".m-es")).focus();
      };
    }
  }

  // Icône du verdict, d'une forme propre à chaque niveau (la couleur n'est pas le seul signal).
  const DESSINS_VERDICT = {
    succes: '<circle cx="12" cy="12" r="10"/><path d="M7 12.5l3.5 3.5L17 9"/>',
    avertissement: '<path d="M12 3L2 20.5h20z"/><path d="M12 10v4.5M12 17.5v.01"/>',
    erreur: '<path d="M8 2.5h8L21.5 8v8L16 21.5H8L2.5 16V8z"/><path d="M8.5 8.5l7 7M15.5 8.5l-7 7"/>',
    info: '<circle cx="12" cy="12" r="10"/><path d="M7.5 12h9"/>',
  };
  function iconeVerdict(niveau) {
    const connu = Object.hasOwn(DESSINS_VERDICT, niveau) ? niveau : "info";
    return `<svg class="icone-verdict" data-niveau="${connu}" viewBox="0 0 24 24" aria-hidden="true">${DESSINS_VERDICT[connu]}</svg>`;
  }

  // demande : l'état de la saisie au moment du calcul ; si elle a changé depuis, le résultat s'affiche « ancien ».
  function afficherResultats(r, demande) {
    $("resultats").hidden = false;
    instantaneCalcule = demande.instantane;
    marquerAncien(JSON.stringify(lireCommun()));
    afficherDecision(r.decision);
    $("t-resultats").textContent = demande.deux ? `Résultats : CF${demande.k} « ${demande.nom || "sans nom"} »` : "Résultats";
    App.message($("verdict"), r.niveau, r.titre);
    $("verdict").insertAdjacentHTML("afterbegin", iconeVerdict(r.niveau)); // dessin écrit ici, sans donnée de l'utilisateur
    $("conseil").textContent = r.conseil ? "À faire : " + r.conseil : "";
    $("opt-invite").hidden = r.niveau !== "erreur"; // jeu non tenu : on propose d'optimiser les tolérances
    // mode guidé : le verdict en langage courant (chiffres, puis conseils)
    const puces = (liste) => liste.map((t) => Object.assign(document.createElement("li"), { textContent: t }));
    $("plain-details").replaceChildren(...puces(r.details));
    const ul = Object.assign(document.createElement("ul"), { className: "details" });
    ul.append(...puces(r.conseils));
    $("plain-conseils").replaceChildren(...(r.conseils.length ? [App.titre("Que faire ?"), ul] : []));
    $("avertissements").replaceChildren(...r.avertissements.map((t) => Object.assign(document.createElement("li"), { textContent: t })));
    App.onglets($("onglets"), $("panneau"), onglets(r).map((o) => ({ ...o, rendu: (p) => { ongletActif = o.id; o.rendu(p); } })), ongletActif);
    App.majBlocs();
  }

  // Jeu mal centré : propose de décaler le nominal d'une cote (le solveur refait le calcul pour chacune). Les propositions
  // viennent du pont (rien avec une seule limite, un jeu centré ou un verdict bon). « Appliquer » écrit la cote dans le tableau.
  let recentrage = null; // { liste, lignes (ligne du tableau de chaque cote), instantane : étude au moment du calcul }
  async function proposerRecentrage(mien, { commun, k, probleme, lignes, autreLignes }) {
    $("recentrage").hidden = true;
    recentrage = null;
    let r;
    try {
      const args = [JSON.stringify(probleme)];
      if (autreLignes) {
        args.push(JSON.stringify(chaineCF(commun, k === 1 ? 2 : 1)), JSON.stringify(lignes.map((i) => { const j = autreLignes.indexOf(i); return j < 0 ? null : j; })));
      }
      r = JSON.parse(await pont.recentrer(...args));
    } catch (e) {
      console.error("Recentrage :", e);
      return;
    }
    if (mien !== jetonCalcul || r.erreur || !r.propositions.length || $("resultats").hidden) return; // un autre calcul a remplacé celui-ci
    recentrage = { liste: r.propositions, lignes, instantane: JSON.stringify(commun) };
    const choix = $("recentrage-maillon");
    choix.replaceChildren(...r.propositions.map((p, i) => Object.assign(document.createElement("option"), { value: String(i), textContent: p.nom.trim() || `Ligne ${lignes[p.indice] + 1}` })));
    choix.hidden = r.propositions.length < 2;
    $("recentrage-texte").textContent = r.propositions[0].texte;
    $("recentrage").hidden = false;
  }

  // Écrit la nouvelle cote nominale dans le tableau, recalcule, et propose « Annuler » tant que l'étude n'a pas changé.
  function appliquerRecentrage() {
    const p = recentrage && recentrage.liste[Number($("recentrage-maillon").value) || 0];
    if (!p) return;
    if (JSON.stringify(lireCommun()) !== recentrage.instantane) {
      $("recentrage").hidden = true;
      return App.messageFlottant("L'étude a changé depuis le calcul : recalculez d'abord.", "erreur");
    }
    clearTimeout(minuterie);
    vue.basculer(false); // la cote se change dans le tableau
    memoriser(); // l'état d'avant est gardé : « Annuler » y revient exactement
    const tr = document.querySelectorAll("#maillons tbody tr")[recentrage.lignes[p.indice]];
    tr.querySelector(".m-cote").value = App.virgule(p.nouvelleCote);
    $("recentrage").hidden = true;
    apercu();
    calculer();
    const nom = p.nom.trim() || "ligne " + (recentrage.lignes[p.indice] + 1);
    proposerAnnuler(`Cote de « ${nom} » : ${App.virgule(p.cote)} → ${App.virgule(p.nouvelleCote)} mm`);
  }

  // Le calcul se fait dans le moteur (la page reste fluide) ; pendant ce temps les boutons « Calculer » sont désactivés et,
  // s'il dure, montrent un indicateur. La même demande n'est jamais lancée deux fois ; une autre étude (exemple chargé)
  // remplace le calcul en cours.
  let jetonCalcul = 0, enCalcul = null, indicateur = false, attenteIndicateur = 0;
  function majBoutonsCalcul() {
    for (const b of document.querySelectorAll("#calculer, #recalculer, #menu .calculer-barre")) {
      b.disabled = enCalcul !== null;
      b.classList.toggle("occupe", indicateur);
      if (enCalcul === null) b.removeAttribute("aria-busy");
      else b.setAttribute("aria-busy", "true");
    }
  }

  // Résultat d'un calcul demandé : le verdict apparaît en douceur et la jauge se déploie, une seule fois.
  let finApparition = 0;
  function apparaitre() {
    const zone = $("resultats");
    clearTimeout(finApparition);
    zone.classList.remove("apparait");
    void zone.offsetWidth; // relance l'animation d'un calcul à l'autre
    zone.classList.add("apparait");
    finApparition = setTimeout(() => zone.classList.remove("apparait"), 500);
  }

  // Une tolérance refusée reste affichée dans sa case alors que ES et EI gardent l'ancienne valeur : rien ne doit être calculé
  // ni exporté d'ici là. Message de la première case refusée (chaîne active, ou toutes les lignes), "" s'il n'y en a pas.
  function tolRefusee(toutes) {
    const rangs = lignesTableau(), vus = toutes ? rangs.map((_, i) => i) : indicesCF(cfActive());
    const i = vus.find((n) => rangs[n].querySelector(".m-tol.invalide, .m-iso.invalide"));
    if (i === undefined) return "";
    const nom = rangs[i].querySelector(".m-nom").value.trim();
    return `Tolérance refusée, ligne ${i + 1}${nom ? ` (« ${nom} »)` : ""} : corrigez-la d'abord.`;
  }
  // La même, après les vérifications de saisie encore en cours.
  async function refusTolerance(toutes) {
    if (ecartsAttendus.size) await Promise.allSettled(ecartsAttendus);
    return tolRefusee(toutes);
  }

  async function calculer() {
    const pieces = vue.attente(); // une saisie par pièces en cours met d'abord les maillons à jour
    if (pieces) await pieces;
    // les ES et EI d'après les désignations ISO font partie de la saisie : sans eux, le résultat s'afficherait « ancien »
    if (ecartsAttendus.size) await Promise.allSettled(ecartsAttendus);
    const commun = lireCommun(), k = cfActive(), probleme = chaineCF(commun, k); // la saisie au moment du clic
    const lignes = indicesCF(k), autreLignes = commun.condition2 === undefined ? null : indicesCF(k === 1 ? 2 : 1);
    const refus = tolRefusee();
    if (refus) {
      ++jetonCalcul; // un calcul encore en cours ne doit plus s'afficher
      enCalcul = null;
      indicateur = false;
      clearTimeout(attenteIndicateur);
      majBoutonsCalcul();
      $("resultats").hidden = true;
      App.message($("erreur"), "erreur", refus);
      return voirErreur();
    }
    const demande = k + JSON.stringify(commun);
    if (enCalcul === demande) return;
    const mien = ++jetonCalcul;
    if (enCalcul === null) attenteIndicateur = setTimeout(() => { indicateur = true; majBoutonsCalcul(); }, 150);
    enCalcul = demande;
    majBoutonsCalcul();
    App.message($("erreur"), "erreur", "");
    try {
      const texte = JSON.stringify(probleme);
      const r = JSON.parse(await pont.calculer(texte));
      if (mien !== jetonCalcul) return; // un calcul plus récent a été demandé : sa réponse seule s'affiche
      if (r.erreur) {
        $("resultats").hidden = true;
        App.message($("erreur"), "erreur", r.erreur);
        voirErreur();
      } else {
        Object.assign(r, { texte, figures: {} });
        // onglet à figures resté ouvert : elles arrivent avec le verdict, sans panneau vide entre les deux
        if (ONGLETS_FIGURES.includes(ongletActif)) await chargerFigures(r, ongletActif).catch(() => {});
        if (mien !== jetonCalcul) return;
        afficherResultats(r, { instantane: JSON.stringify(commun), deux: commun.condition2 !== undefined, k, nom: probleme.condition.nom });
        apparaitre();
        proposerRecentrage(mien, { commun, k, probleme, lignes, autreLignes });
        // mode expert : le verdict est sous le tableau des maillons (ou dans la colonne de droite, côte à côte), on y amène l'utilisateur
        if (!guide.actif && !$("page-analyser").hidden) {
          if (App.etudeCote()) App.allerBandeau($("resultats"));
          else $("resultats").scrollIntoView({ behavior: "smooth", block: "start" });
        }
      }
    } catch (e) {
      if (mien === jetonCalcul) { App.message($("erreur"), "erreur", "Erreur inattendue : " + e); voirErreur(); }
    } finally {
      if (mien === jetonCalcul) {
        enCalcul = null;
        indicateur = false;
        clearTimeout(attenteIndicateur);
        majBoutonsCalcul();
      }
    }
  }

  // ---------- exemples, fichiers ----------

  function messageFichier(niveau, texte) {
    App.message($("message-fichier"), niveau, texte);
    if (texte && niveau !== "succes") signalerCache($("message-fichier"), niveau);
  }

  // Vrai : l'élément est affiché (ni replié, ni dans une autre étape) et dans la fenêtre.
  const aLEcran = (el) => { const r = el.getBoundingClientRect(); return el.checkVisibility() && r.bottom > 0 && r.top < window.innerHeight; };

  // Message écrit dans un bloc replié, une autre étape ou hors écran : repris en message flottant, avec « Voir ».
  function signalerCache(el, niveau) {
    setTimeout(() => { // après la mise en page de ce qui accompagne le message (étude remplacée, page affichée)
      if ($("page-analyser").hidden || el.hidden || aLEcran(el)) return;
      App.messageFlottant(el.textContent, niveau, { libelle: "Voir", agir: () => {
        const etape = el.closest("[data-etape]");
        if (guide.actif && etape) allerEtape(Number(etape.dataset.etape) - 1);
        const bloc = el.closest("details");
        if (bloc) bloc.open = true;
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      } });
    }, 0);
  }

  // Erreur du calcul (sous « Calculer ») : amenée à l'écran, ou reprise en message flottant si son étape n'est pas affichée.
  function voirErreur() {
    const el = $("erreur");
    if ($("page-analyser").hidden) return;
    if (!el.checkVisibility()) signalerCache(el, "erreur");
    else if (!aLEcran(el)) el.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  // Cote, Jmin et Jmax illisibles (ou Jmin au-dessus de Jmax) : le champ fautif est marqué.
  function marquerSaisie() {
    const lu = (el) => nombre(el.value);
    const marquer = (el, faux) => {
      el.classList.toggle("invalide", faux);
      if (faux) el.setAttribute("aria-invalid", "true");
      else el.removeAttribute("aria-invalid");
    };
    const illisible = (v) => v !== "" && typeof v !== "number";
    for (const p of ["c", "c2"]) {
      const bas = $(p + "-jmin"), haut = $(p + "-jmax"), a = lu(bas), b = lu(haut);
      const inverses = typeof a === "number" && typeof b === "number" && a > b;
      marquer(bas, illisible(a) || inverses);
      marquer(haut, illisible(b) || inverses);
    }
    for (const el of document.querySelectorAll("#maillons .m-cote")) marquer(el, illisible(lu(el)));
  }

  // ---------- parcours guidé : les mêmes sections, montrées une étape à la fois ----------

  const ETAPES = [
    ["Point de départ", "Une chaîne de cotes répond à une question : <strong>le jeu entre deux pièces reste-t-il dans ses limites ?</strong> Partez d'un exemple, d'une étude déjà enregistrée, ou de la chaîne en cours."],
    ["Cote condition", "La <strong>cote condition</strong> est le jeu (ou le serrage, le dépassement) à garantir. Donnez-lui un nom et ses limites : <strong>Jmin</strong> est le plus petit jeu acceptable, <strong>Jmax</strong> le plus grand."],
    ["Maillons", "Ajoutez une ligne par cote de la chaîne : son <strong>sens</strong> (« + » si elle agrandit le jeu, « − » si elle le réduit), sa <strong>cote nominale</strong> et sa <strong>tolérance</strong> (désignation ISO comme H7, ou écarts ES / EI)."],
    ["Calcul et verdict", "Le calcul est lancé à l'ouverture de cette étape. Lisez le verdict : il dit si le jeu tient et sur quelle cote agir. Après une modification, cliquez sur <strong>Calculer</strong>."],
    ["Dossier", "Complétez le cartouche, puis enregistrez le dossier et l'étude."],
  ];
  const guide = { actif: false, etape: 0 };
  // Mode « Libre » : la disposition Expert, avec le dessin des maillons (zone #libre-zone) ; jamais en même temps que le parcours guidé.
  // Comme le mode guidé, il n'est gardé qu'en mémoire (l'adresse de la page est celle du mode Expert).
  let libreActif = false;
  const libreDispo = () => Boolean(libre) && !$("deux-cf").checked;
  const majBoutonLibre = () => { for (const b of document.querySelectorAll('#menu .modes button[data-mode="libre"]')) b.disabled = !libreDispo(); };
  const modeCourant = () => (guide.actif ? "guide" : libreActif ? "libre" : "expert");
  const visitees = new Set(); // étapes déjà ouvertes dans cette étude
  let maillonsValides = false; // d'après les contrôles du dernier aperçu

  // Une limite au moins, des nombres, et Jmin pas au-dessus de Jmax.
  function limitesValides(prefixe) {
    const a = nombre($(prefixe + "-jmin").value), b = nombre($(prefixe + "-jmax").value);
    return [a, b].every((v) => v === "" || typeof v === "number") && !(a === "" && b === "") && !(a !== "" && b !== "" && a > b);
  }
  const conditionValide = () => limitesValides("c") && (!$("deux-cf").checked || limitesValides("c2"));
  // Données de chaque étape : valides ou non (la coche d'une étape faite en dépend).
  const ETAPE_VALIDE = [
    () => $("maillons").tBodies[0].rows.length > 0,
    conditionValide,
    () => maillonsValides && $("maillons").tBodies[0].rows.length > 0,
    () => !$("resultats").hidden && $("resultat-ancien").hidden,
    () => !$("dos-resultat").hidden && $("dos-ancien").hidden,
  ];

  // Coches de la barre d'étapes et bouton mis en avant : « Calculer » à l'étape 4 tant que le résultat manque, « Suivant » sinon.
  function majEtapes() {
    [...$("guide-etapes").children].forEach((li, i) => {
      const courante = i === guide.etape;
      const faite = !courante && (i < guide.etape || visitees.has(i)) && ETAPE_VALIDE[i]();
      li.classList.toggle("faite", faite);
      li.firstChild.setAttribute("aria-current", courante ? "step" : "false");
      li.firstChild.setAttribute("aria-label", `Étape ${i + 1} : ${ETAPES[i][0]}${faite ? " (faite)" : ""}`);
    });
    const aCalculer = guide.actif && guide.etape === 3 && !ETAPE_VALIDE[3]();
    const mettreEnAvant = (b, oui) => { b.classList.toggle("primaire", oui); b.classList.toggle("secondaire", !oui); };
    for (const b of document.querySelectorAll("#guide-bas .js-suivant")) mettreEnAvant(b, !aCalculer && !b.disabled);
    mettreEnAvant($("calculer"), !guide.actif || aCalculer);
    App.majPrimaire();
  }

  function majGuide() {
    const page = $("page-analyser");
    page.classList.toggle("guidee", guide.actif);
    for (const el of page.querySelectorAll("[data-etape]")) {
      const courante = Number(el.dataset.etape) === guide.etape + 1;
      el.classList.toggle("etape-courante", courante);
      if (courante && guide.actif && el.tagName === "DETAILS") el.open = true; // un bandeau replié reste lisible dans le parcours guidé
    }
    const liste = $("guide-etapes");
    if (!liste.childElementCount) { // construite une fois : le focus reste sur le bouton cliqué
      liste.replaceChildren(...ETAPES.map(([titre], i) => {
        const li = document.createElement("li");
        const b = Object.assign(document.createElement("button"), { type: "button" });
        b.innerHTML = `<span class="num" aria-hidden="true">${i + 1}</span><span class="nom">${titre}</span>`; // textes écrits ici
        b.addEventListener("click", () => allerEtape(i));
        li.append(b);
        return li;
      }));
    }
    if (guide.actif) visitees.add(guide.etape);
    $("guide-titre").textContent = ETAPES[guide.etape][0];
    $("guide-position").textContent = `Étape ${guide.etape + 1} sur ${ETAPES.length}`;
    $("guide-texte").innerHTML = ETAPES[guide.etape][1]; // textes écrits ici, sans donnée de l'utilisateur
    const precedent = page.querySelector(".js-precedent"), suivant = page.querySelector(".js-suivant"), focus = document.activeElement;
    precedent.disabled = guide.etape === 0;
    suivant.disabled = guide.etape === ETAPES.length - 1;
    // au clavier, au bout du parcours : le focus passe à l'autre bouton au lieu de se perdre
    if ((focus === precedent || focus === suivant) && focus.disabled) (focus === precedent ? suivant : precedent).focus({ preventScroll: true });
    // la zone du dessin n'est montrée qu'en mode Libre (« Pièces » et « Libre » ne se partagent pas la zone des maillons)
    if (libreActif && vue.active()) vue.basculer(false);
    page.classList.toggle("libre", libreActif);
    if (libre) { if (libreActif) libre.activer(); else libre.desactiver(); } // la vue montre ou cache elle-même sa zone
    // l'interrupteur « Guidé / Libre / Expert » de la barre collante suit le mode
    for (const b of document.querySelectorAll("#menu .modes button")) b.setAttribute("aria-pressed", String(b.dataset.mode === modeCourant()));
    majBoutonLibre();
    majEtapes();
  }

  function allerEtape(i) {
    App.noterAdresse();
    guide.etape = Math.min(Math.max(i, 0), ETAPES.length - 1);
    majGuide();
    window.scrollTo(0, 0);
    if (guide.etape === 3) calculer(); // étape « Calcul et verdict » : pas de clic de plus
  }

  function modeGuide(actif, etape = 0) {
    App.noterAdresse();
    if (actif && etape === 0) visitees.clear(); // nouveau parcours
    guide.actif = actif;
    if (actif) libreActif = false; // « Expert » (actif faux) laisse le mode Libre comme il est
    guide.etape = etape;
    majGuide();
  }

  // Interrupteur de la barre collante : change de mode sans revenir à la première étape.
  // mode : "guide", "expert" ou "libre" ; l'ancien appel avec un booléen reste admis (vrai : guidé, faux : expert).
  function basculerMode(mode) {
    const cible = mode === true ? "guide" : mode === false ? "expert" : mode;
    if (!["guide", "expert", "libre"].includes(cible) || cible === modeCourant()) return;
    if (cible === "libre" && !libreDispo()) {
      messageFichier("avertissement", libre ? "Le mode Libre ne gère qu'une cote condition : décochez « Deux cotes condition » (étape 2) pour l'utiliser." : "Le mode Libre n'est pas disponible : le script du dessin n'est pas chargé.");
      return;
    }
    App.noterAdresse();
    guide.actif = cible === "guide";
    libreActif = cible === "libre";
    if (guide.actif) allerEtape(guide.etape);
    else { majGuide(); window.scrollTo(0, 0); }
  }

  // Adresse « #/etude » (i = null) ou « #/etude/etape-n » (ouverture, « Précédent », « Suivant ») : remet le mode et l'étape.
  // Le calcul de l'étape 4 n'est refait que si le résultat manque ou date, après le premier aperçu.
  // « #/etude » désigne les modes Expert et Libre (même disposition) : le mode Libre en cours est gardé.
  function ouvrirEtape(i) {
    if (i === null) return libreActif ? undefined : basculerMode("expert");
    if (guide.actif && guide.etape === i) return;
    guide.actif = true;
    libreActif = false;
    guide.etape = i;
    majGuide();
    window.scrollTo(0, 0);
    if (i === 3) Promise.resolve(premier).then(() => { if (guide.actif && guide.etape === 3 && !ETAPE_VALIDE[3]()) calculer(); }, () => {});
  }

  function remplacerPar(probleme, texte) {
    const annuler = avantRemplacement();
    etude = { cartouche: null, revisions: [], plan: null };
    poserProbleme(probleme);
    poserPlan(null);
    $("resultats").hidden = true;
    App.message($("erreur"), "erreur", "");
    messageFichier("info", "");
    apercu();
    annuler(texte);
  }

  async function ouvrirFichier(fichier) {
    if (!fichier) return;
    let o;
    try {
      const texte = await fichier.text();
      o = JSON.parse(await pont.ouvrir(texte));
      if (o.erreur) { // pas une étude : peut-être un fichier de mécanisme (une ou deux chaînes)
        const m = JSON.parse(await pont.mecaImporter(texte));
        if (!m.erreur && m.chaines && m.chaines.length === 1) o = { probleme: m.chaines[0], revisions: [] };
        else if (!m.erreur && m.chaines && m.chaines.length === 2) {
          const f = JSON.parse(await pont.cfFusionner(JSON.stringify({ chaines: m.chaines })));
          if (f.erreur) return messageFichier("erreur", f.erreur);
          const annuler = avantRemplacement();
          etude = { cartouche: f.commun.cartouche || null, revisions: [], plan: null };
          poserProbleme(f.commun);
          poserPlan(null);
          $("resultats").hidden = true;
          App.message($("erreur"), "erreur", "");
          messageFichier(f.avertissement ? "avertissement" : "succes", `Mécanisme « ${fichier.name} » ouvert comme étude à deux cotes condition. ${f.avertissement}`.trim());
          apercu();
          annuler("Étude remplacée par le fichier");
          return;
        } else if (!m.erreur && m.chaines) return messageFichier("erreur", `Ce mécanisme contient ${m.chaines.length} chaînes : ouvrez-le dans la page Mécanisme (l'étude en accepte 2 au plus).`);
      }
    } catch (e) {
      messageFichier("erreur", "Lecture impossible : " + e);
      return;
    }
    if (o.erreur) {
      messageFichier("erreur", o.erreur);
      return;
    }
    const annuler = avantRemplacement();
    etude = { cartouche: o.probleme.cartouche || null, revisions: o.revisions || [], pieces: o.probleme.pieces || null, plan: null };
    poserProbleme(o.probleme);
    poserPlan(o.probleme.plan);
    $("resultats").hidden = true;
    App.message($("erreur"), "erreur", "");
    messageFichier("succes", `Étude « ${fichier.name} » ouverte : ${o.probleme.maillons.length} maillon(s)${o.probleme.pieces ? ", avec ses pièces" : ""}${o.probleme.plan ? ", avec son dessin libre" : ""}. Cliquez sur Calculer.`);
    apercu();
    annuler("Étude remplacée par le fichier");
  }

  // L'étude et son nom de fichier sont lus au clic ; le téléchargement suit la réponse du calcul.
  async function enregistrer() {
    const c = lireCommun(), nom = nomFichier(), revisions = etude.revisions;
    try {
      if (c.condition2 !== undefined) { // deux cotes condition : fichier de mécanisme à deux chaînes, lisible aussi par le bureau
        const chaines = [];
        for (const chaine of [chaineCF(c, 1), chaineCF(c, 2)]) { // chaque chaîne est d'abord nettoyée et validée, comme dans la page Mécanisme
          const v = JSON.parse(await pont.mecaChaine(JSON.stringify(chaine)));
          if (v.erreur) return messageFichier("erreur", "Enregistrement impossible : " + v.erreur);
          chaines.push(v.probleme);
        }
        const m = JSON.parse(await pont.mecaExporter(JSON.stringify({ nom: "Étude à deux cotes condition", chaines })));
        if (m.erreur) return messageFichier("erreur", "Enregistrement impossible : " + m.erreur);
        App.telecharger(nom + "_2_CF.json", m.contenu);
        const perdues = piecesEcartees();
        messageFichier(perdues ? "avertissement" : "succes", `Étude à deux cotes condition enregistrée au format Mécanisme : ${nom}_2_CF.json. Les révisions du dossier ne sont gardées qu'avec une seule cote condition.${perdues ? " " + perdues : ""}`);
        return;
      }
      const probleme = chaineCF(c, cfActive());
      const pieces = vue.pourFichier(), plan = libre ? libre.pourFichier() : null;
      // blocs facultatifs : sans pièces ni plan saisis, le fichier est celui d'avant
      const ecrire = async (p, pl) => JSON.parse(await pont.sauver(JSON.stringify({ ...probleme, ...(p ? { pieces: p } : {}), ...(pl ? { plan: pl } : {}) }), JSON.stringify(revisions)));
      // blocs refusés (nom trop long, trop de cotes…) : l'étude part avec ce qui passe, sans tout perdre
      const essais = [[pieces, plan]];
      if (plan) essais.push([pieces, null]);
      if (pieces) essais.push([null, plan]);
      if (pieces && plan) essais.push([null, null]);
      let r, premiereErreur = "", gardePieces = pieces, gardePlan = plan;
      for (const [p, pl] of essais) {
        r = await ecrire(p, pl);
        if (!r.erreur) { gardePieces = p; gardePlan = pl; break; }
        premiereErreur ||= r.erreur;
      }
      const refus = !r.erreur && (gardePieces !== pieces || gardePlan !== plan) ? String(premiereErreur).replace(/\.\s*$/, "") : "";
      const refuses = pieces && !gardePieces ? (plan && !gardePlan ? "pièces et dessin libre non enregistrés" : "pièces non enregistrées") : "dessin libre non enregistré";
      if (r.erreur) {
        messageFichier("erreur", "Enregistrement impossible : " + r.erreur);
        return;
      }
      App.telecharger(nom + ".json", r.contenu);
      const perdues = refus ? "" : pieces ? "" : piecesEcartees();
      messageFichier(refus || perdues ? "avertissement" : "succes", `Étude enregistrée : ${nom}.json (dossier des téléchargements)${gardePieces ? ", pièces comprises" : ""}${gardePlan ? ", dessin libre compris" : ""}${refus ? `, ${refuses} : ${refus}` : ""}.${perdues ? " " + perdues : ""}`);
    } catch (e) {
      messageFichier("erreur", "Enregistrement impossible : " + e);
    }
  }

  async function apres(p) {
    pont = p;
    vue = App.vuePieces(p, {
      lire: lireMaillons, afficher: afficherMaillons, memoriser, apercu, disposer: colonnesThermiques, vide: MAILLON_VIDE,
      deux: () => $("deux-cf").checked, objet: () => etude,
      condition: () => { // [nom, jmin, jmax] pour le pont ; un côté sans limite vaut ± 10¹⁸
        const limite = (id, vide) => { const v = nombre($(id).value); return Number.isFinite(v) ? v : vide; };
        return [$("c-nom").value, limite("c-jmin", -1e18), limite("c-jmax", 1e18)];
      },
    });
    // « Libre » ne partage pas la zone des maillons avec « Pièces » : ouvrir les pièces rend la main au mode Expert
    $("voir-pieces").addEventListener("click", () => { if (libreActif && vue.active()) { libreActif = false; majGuide(); } });
    if (App.vueLibre) libre = App.vueLibre(etudeLibre());
    let exemples = [];
    const choix = $("exemple");
    const casDeBase = () => Object.assign(document.createElement("option"), { value: "", textContent: "Cas de base : 6 cotes (modifiable)" });
    choix.replaceChildren(casDeBase());
    choix.value = "";
    const decrire = () => {
      $("description").textContent = (exemples.find((e) => e.id === choix.value) || {}).description
        || "Cas de base affiché ci-dessous : 6 cotes (4 « + », 2 « − »), dont deux (C et F) à grande tolérance. Modifiez-le, ou choisissez un exemple.";
    };
    choix.addEventListener("change", decrire);
    decrire();
    // Listes venues du calcul (matériaux, exemples) : remplies à l'arrivée de Python, sans toucher à ce qui est saisi.
    const listes = Promise.all([pont.materiaux(), pont.exemples()]).then(([m, ex]) => {
      materiaux = JSON.parse(m);
      materiauxCharges = true;
      majMateriaux();
      exemples = JSON.parse(ex);
      const garde = choix.value;
      choix.replaceChildren(...exemples.map((e) => Object.assign(document.createElement("option"), { value: e.id, textContent: e.titre })));
      choix.prepend(casDeBase());
      choix.value = garde;
      decrire();
    });
    listes.catch((e) => console.warn("Listes du calcul indisponibles :", e)); // le bandeau du haut dit pourquoi
    let jetonExemple = 0;
    $("charger").addEventListener("click", async () => {
      const mien = ++jetonExemple;
      if (!choix.value) return remplacerPar(CAS_DE_BASE, "Étude remplacée par le cas de base"); // retour au cas de base
      let probleme;
      try { probleme = JSON.parse(await pont.charger(choix.value)); } catch (e) { return messageFichier("erreur", "Exemple illisible : " + e); }
      if (mien !== jetonExemple) return; // un autre chargement a été demandé entre-temps
      const annuler = avantRemplacement();
      etude = { cartouche: null, revisions: [], plan: null };
      poserProbleme(probleme);
      poserPlan(null);
      $("resultats").hidden = true;
      App.message($("erreur"), "erreur", "");
      messageFichier("info", "");
      $("b-depart").open = false;
      calculer();
      apercu();
      annuler("Étude remplacée par l'exemple");
    });
    $("vierge").addEventListener("click", () => {
      jetonExemple++; // un exemple encore attendu ne la remplacera pas
      choix.value = "";
      decrire();
      remplacerPar(ETUDE_VIERGE, "Étude vierge : la précédente est effacée");
    });
    $("ouvrir").addEventListener("click", () => $("fichier").click());
    $("ouvrir-etude").addEventListener("click", () => $("fichier").click());
    $("fichier").addEventListener("change", async (e) => { await ouvrirFichier(e.target.files[0]); e.target.value = ""; });
    $("enregistrer").addEventListener("click", enregistrer);
    $("annuler").addEventListener("click", () => aller(-1));
    $("retablir").addEventListener("click", () => aller(1));
    document.addEventListener("keydown", (e) => {
      if ($("page-analyser").hidden || e.altKey) return;
      const touche = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey;
      // champs de texte qui ne sont pas la saisie de l'étude (recherche, comparer, répartir, cartouche, pièces, petits formulaires) :
      // annulation du navigateur
      if (ctrl && (touche === "z" || touche === "y") && e.target.matches("textarea, input:not([type=checkbox], [type=radio])")
        && e.target.closest("#recherche, #page-comparer, #page-dossier, #page-repartir, .vue-pieces, #levier-aide, #defaut-geo, #import-csv")) return;
      if (ctrl && touche === "z") aller(e.shiftKey ? 1 : -1);
      else if (ctrl && touche === "y") aller(1);
      else if (ctrl && touche === "s") { if (!e.repeat) enregistrer(); } // touches maintenues : un seul fichier
      else if (ctrl && touche === "o") $("fichier").click();
      else if (ctrl && touche === "enter" && !e.target.closest("form, #page-comparer, #page-dossier, #page-repartir, #recherche")) {
        if (!$("calculer").disabled) guide.actif ? allerEtape(3) : calculer();
      } else return;
      e.preventDefault();
    });
    $("ajouter").addEventListener("click", () => {
      if ($("maillons").tBodies[0].rows.length >= MAX_MAILLONS) return App.message($("coller-message"), "erreur", `${MAX_MAILLONS} maillons au plus.`);
      afficherMaillons([...lireMaillons(), { ...MAILLON_VIDE }]);
      focusLigne($("maillons").tBodies[0].rows.length - 1, ".m-nom");
      apercuDiffere();
    });
    $("calculer").addEventListener("click", calculer);
    $("recalculer").addEventListener("click", calculer);
    // place du schéma par rapport au tableau des maillons : droite, gauche, dessus ou dessous (choix gardé dans ce navigateur)
    const PLACES = { droite: "à droite", gauche: "à gauche", dessus: "au-dessus", dessous: "en dessous" };
    const NOMS = Object.keys(PLACES);
    let place = "droite";
    try {
      place = localStorage.getItem("chainecotes.schemaPlace") || (localStorage.getItem("chainecotes.schemaDessous") === "1" ? "dessous" : "droite");
    } catch (e) { /* sans mémoire */ }
    if (!PLACES[place]) place = "droite";
    // sans la place (saisie de moins de 73 rem : écran de moins de 1200 px en taille normale, ou colonne de gauche de l'étude
    // côte à côte), « gauche » et « droite » n'existent pas : la page affiche le schéma dessous, et le bouton le dit
    let lateral = false;
    const permises = () => (lateral ? NOMS : ["dessus", "dessous"]);
    const courante = () => (permises().includes(place) ? place : "dessous");
    const dispo = () => {
      $("zone-maillons").classList.toggle("lateral", lateral);
      for (const p of NOMS) $("zone-maillons").classList.toggle(p, p === place);
      $("disposition").textContent = "Schéma : " + PLACES[courante()];
    };
    App.suivreLargeur($("etude-saisie"), () => (App.etudeCote() ? App.SEUIL_SCHEMA_COTE : App.SEUIL_VOLETS), (oui) => { lateral = oui; dispo(); });
    const poser = (p, annonce) => {
      place = p;
      try { localStorage.setItem("chainecotes.schemaPlace", place); } catch (e) { /* sans mémoire */ }
      dispo();
      apercu();
      if (annonce) App.messageFlottant("Schéma placé " + PLACES[courante()] + ".");
    };
    const suivante = () => permises()[(permises().indexOf(courante()) + 1) % permises().length];
    dispo();
    // poignée : on tire le schéma vers un bord du tableau des maillons ; un cadre pointillé montre la place visée
    const poignee = Object.assign(document.createElement("button"), { type: "button", className: "poignee", textContent: "⠿" });
    poignee.setAttribute("aria-label", "Déplacer le schéma : le tirer vers un bord, ou appuyer sur Entrée pour changer de place");
    poignee.title = "Tirer pour placer le schéma à gauche, à droite, au-dessus ou en dessous du tableau";
    $("apercu-section").querySelector("summary").prepend(poignee);
    const cibleDepot = (x, y) => { // bord le plus proche du pointeur, en fraction de la zone ; sous 1200 px, seulement dessus ou dessous
      const r = $("zone-maillons").getBoundingClientRect();
      const d = { gauche: (x - r.left) / r.width, droite: (r.right - x) / r.width, dessus: (y - r.top) / r.height, dessous: (r.bottom - y) / r.height };
      return permises().reduce((a, b) => (d[b] < d[a] ? b : a));
    };
    const cadreDepot = (cible) => {
      const r = $("zone-maillons").getBoundingClientRect();
      let c = $("depot-schema");
      if (!c) { c = document.createElement("div"); c.id = "depot-schema"; document.body.append(c); }
      const lateral = cible === "gauche" || cible === "droite";
      const w = lateral ? r.width * 0.4 : r.width, h = lateral ? r.height : Math.min(r.height * 0.3, 260);
      c.style.left = (cible === "droite" ? r.right - w : r.left) + "px";
      c.style.top = (cible === "dessous" ? r.bottom - h : r.top) + "px";
      c.style.width = w + "px";
      c.style.height = h + "px";
      c.dataset.texte = "Placer le schéma " + PLACES[cible];
    };
    let glisse = null;
    const finGlisse = () => { $("depot-schema")?.remove(); $("apercu-section").classList.remove("deplace"); document.body.classList.remove("glisse"); glisse = null; };
    poignee.addEventListener("pointerdown", (e) => {
      if (e.button) return;
      e.preventDefault();
      poignee.setPointerCapture(e.pointerId);
      glisse = { cible: cibleDepot(e.clientX, e.clientY), bouge: false };
      $("apercu-section").classList.add("deplace");
      document.body.classList.add("glisse");
      cadreDepot(glisse.cible);
    });
    poignee.addEventListener("pointermove", (e) => {
      if (!glisse) return;
      glisse.bouge = true;
      glisse.cible = cibleDepot(e.clientX, e.clientY);
      cadreDepot(glisse.cible);
    });
    poignee.addEventListener("pointerup", () => {
      if (!glisse) return;
      const { cible, bouge } = glisse;
      finGlisse();
      if (bouge && cible !== courante()) poser(cible, true);
    });
    poignee.addEventListener("pointercancel", finGlisse);
    poignee.addEventListener("keydown", (e) => { if (e.key === "Escape" && glisse) finGlisse(); });
    poignee.addEventListener("click", (e) => { // clic sans glisser (clavier) : place suivante
      e.preventDefault();
      e.stopPropagation();
      if (e.detail === 0) poser(suivante(), true);
    });
    // largeur du tableau des maillons face au schéma (en %, côte à côte) : séparateur à glisser, flèches, double-clic ou « Moitié-moitié »
    const zone = $("zone-maillons"), sep = $("separateur");
    let part = 0;
    try { part = Number(localStorage.getItem("chainecotes.schemaPart")) || 0; } catch (e) { /* sans mémoire */ }
    const poserPart = (p, garder = true) => {
      part = Math.max(25, Math.min(75, Math.round(p)));
      zone.style.setProperty("--part", String(part));
      sep.setAttribute("aria-valuenow", String(part));
      if (garder) { try { localStorage.setItem("chainecotes.schemaPart", String(part)); } catch (e) { /* sans mémoire */ } }
    };
    if (part) poserPart(part, false);
    const gauche = () => zone.classList.contains("gauche");
    Poignees.brancher(sep, {
      axe: "x",
      valeur: () => part || 60,
      depuis: (e) => { // la part est celle du tableau, qu'il soit à gauche ou à droite du schéma
        const r = zone.getBoundingClientRect(), x = ((e.clientX - r.left) / r.width) * 100;
        return gauche() ? 100 - x : x;
      },
      poser: (p) => poserPart(p, false),
      garder: () => poserPart(part),
      auto: () => poserPart(50),
      pas: (touche) => ({ ArrowLeft: gauche() ? 2 : -2, ArrowRight: gauche() ? -2 : 2 }[touche]),
    });
    $("moitie").addEventListener("click", () => {
      if (place === "dessus" || place === "dessous") poser("droite");
      poserPart(50);
      document.dispatchEvent(new Event("taillechange"));
    });
    // les silhouettes des pièces sont placées d'après la largeur du schéma : il est redessiné dès qu'on relâche une poignée
    let redessin = 0;
    const redessiner = () => { clearTimeout(redessin); redessin = setTimeout(() => { if (pont) apercu(); }, 0); };
    for (const id of ["apercu-fig", "apercu-fig2"]) $(id)._redessiner = redessiner;
    // « Copier l'image » dans le titre du schéma (copié avec son verdict et ses contrôles) ; les résultats : menu « Exporter »
    $("apercu-section").querySelector("summary").append(App.boutonImage($("apercu-section"), "schema-et-controles.png"));
    App.menuDeroulant($("exporter"), $("menu-export"));
    $("export-image").addEventListener("click", async () => {
      const b = $("export-image");
      b.disabled = true;
      const r = await App.copierImage($("resultats"), "resultats.png");
      b.disabled = false;
      App.retourImage($("exporter"), r);
    });
    $("export-word").addEventListener("click", () => App.afficherPage("dossier"));
    $("disposition").addEventListener("click", () => poser(suivante()));
    // images personnelles (restent dans ce navigateur)
    lirePerso();
    const direImage = (niveau, texte) => App.message($("perso-message"), niveau, texte);
    const reduire = async (fichier, type) => {
      const bmp = await createImageBitmap(fichier);
      const k = Math.min(1, 256 / Math.max(bmp.width, bmp.height));
      const c = document.createElement("canvas");
      c.width = Math.max(1, Math.round(bmp.width * k));
      c.height = Math.max(1, Math.round(bmp.height * k));
      c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height);
      return c.toDataURL(type, 0.85);
    };
    $("perso-ajouter").addEventListener("click", () => { cibleImage = null; $("perso-fichier").click(); });
    $("perso-fichier").addEventListener("change", async (e) => {
      const avant = { ...perso };
      const cible = cibleImage, ligne = cible?.closest("tr");
      const rang = ligne ? [...document.querySelectorAll("#maillons tbody tr")].indexOf(ligne) : -1;
      cibleImage = null;
      let ajoutees = 0, derniere = null;
      for (const f of e.target.files) {
        if (f.size > TAILLE_MAX) { direImage("avertissement", `« ${f.name} » pèse plus de ${TAILLE_MAX / 1000} Ko : image refusée. Réduisez-la ou exportez-la en plus petit.`); continue; }
        const type = f.size ? await typeReel(f) : null;
        if (!type) { direImage("avertissement", `« ${f.name} » n'est pas une image PNG, JPEG ou SVG valable : refusée.`); continue; }
        if (Object.keys(perso).length >= MAX_IMAGES) { direImage("avertissement", `Limite de ${MAX_IMAGES} images atteinte : retirez-en avant d'en ajouter.`); break; }
        try {
          let nom = f.name.replace(/\.[^.]+$/, "").trim().slice(0, 40) || "image", i = 2;
          const base = nom;
          while (Object.hasOwn(perso, nom)) nom = `${base} (${i++})`;
          perso[nom] = type === "image/svg+xml" ? await lireUrl(f, type) : await reduire(f, type);
          derniere = nom;
          ajoutees++;
        } catch (err) { direImage("erreur", `Lecture impossible de « ${f.name} ».`); }
      }
      e.target.value = "";
      if (!ajoutees) return;
      if (!garderPerso()) {
        perso = avant;
        direImage("erreur", "Le navigateur n'a pas de place pour garder ces images : retirez-en d'abord.");
        return;
      }
      direImage("succes", `${ajoutees} image(s) ajoutée(s) : choisissez-les dans la liste « Image » de chaque maillon.`);
      afficherMaillons(lireMaillons());
      const choisie = rang >= 0 ? document.querySelectorAll("#maillons tbody tr")[rang]?.querySelector(".m-image") : null;
      if (choisie && derniere) { // « Mon image… » : la liste du maillon prend l'image chargée
        choisie.value = PERSO + derniere;
        choisie.dispatchEvent(new Event("change", { bubbles: true }));
      }
      apercu();
    });
    $("perso-effacer").addEventListener("click", () => {
      if (!Object.keys(perso).length) { direImage("info", "Aucune image personnelle à retirer."); return; }
      if (!confirm("Retirer toutes vos images de ce navigateur ? Les maillons qui les utilisent perdront leur image.")) return;
      perso = {};
      try { localStorage.removeItem(CLE_IMAGES); } catch (err) { /* rien à effacer */ }
      direImage("info", "Mes images retirées de ce navigateur.");
      afficherMaillons(lireMaillons());
      apercu();
    });
    $("deux-cf").addEventListener("change", () => {
      let lignes = lireMaillons();
      if ($("deux-cf").checked) {
        if (!$("c2-nom").value.trim()) $("c2-nom").value = "Jeu J2";
        if (!$("c2-jmin").value.trim() && !$("c2-jmax").value.trim()) { $("c2-jmin").value = $("c-jmin").value; $("c2-jmax").value = $("c-jmax").value; } // mêmes limites au départ : à ajuster
        // la deuxième cote condition part des mêmes maillons que la première (même sens) : à chacun de retirer ceux qui n'en font pas partie
        lignes = lignes.map((m) => ({ ...m, sens2: m.sens === "+" || m.sens === "-" ? m.sens : "+" }));
      } else {
        const gardees = lignes.filter((m) => m.sens === "+" || m.sens === "-");
        if (gardees.length < lignes.length) messageFichier("info", `${lignes.length - gardees.length} maillon(s) propre(s) à la CF2 retiré(s).`);
        lignes = gardees;
        document.querySelector('input[name="cf-actif"][value="1"]').checked = true;
      }
      afficherMaillons(lignes); // les listes « Sens » changent d'options
      colonnesThermiques();
      $("resultats").hidden = true;
      App.majBlocs();
      apercu();
    });
    for (const r of document.querySelectorAll('input[name="cf-actif"]')) {
      r.addEventListener("change", () => { $("resultats").hidden = true; App.majBlocs(); });
    }
    $("opt-aller").addEventListener("click", () => App.afficherPage("repartir"));
    $("recentrage-appliquer").addEventListener("click", appliquerRecentrage);
    $("recentrage-maillon").addEventListener("change", () => { if (recentrage) $("recentrage-texte").textContent = recentrage.liste[Number($("recentrage-maillon").value) || 0].texte; });
    for (const b of document.querySelectorAll("#page-analyser .js-precedent")) b.addEventListener("click", () => allerEtape(guide.etape - 1));
    for (const b of document.querySelectorAll("#page-analyser .js-suivant")) b.addEventListener("click", () => allerEtape(guide.etape + 1));
    $("guide-vers-dossier").addEventListener("click", () => App.afficherPage("dossier"));
    $("guide-enregistrer").addEventListener("click", enregistrer);
    majGuide();
    // résultat ou dossier affiché, retiré ou devenu ancien : coches et bouton mis en avant suivent
    const suivi = new MutationObserver(majEtapes);
    for (const id of ["resultats", "resultat-ancien", "dos-resultat", "dos-ancien"]) suivi.observe($(id), { attributes: true, attributeFilter: ["hidden"] });
    // la barre du parcours, fixée en bas de la fenêtre : sa hauteur est réservée sous la page (0 quand elle est cachée)
    new ResizeObserver(() => document.documentElement.style.setProperty("--bas-guide", $("guide-bas").offsetHeight + "px")).observe($("guide-bas"));
    $("thermique").addEventListener("change", () => { colonnesThermiques(); gardeColonnes(); apercuDiffere(); });
    $("r-mode").addEventListener("change", colonnesThermiques);
    $("representation").addEventListener("change", () => { colonnesThermiques(); gardeColonnes(); }); // l'aperçu suit (écouteur « change » de la page)
    // boutons « Colonnes en plus » : les deux premiers ne règlent que l'affichage ; les trois autres basculent la case qui existe déjà
    const basculer = (id) => { $(id).checked = !$(id).checked; $(id).dispatchEvent(new Event("change", { bubbles: true })); };
    $("col-ecarts").addEventListener("click", () => { colonnes.ecarts = !colonnes.ecarts; colonnesThermiques(); gardeColonnes(); });
    $("col-loi").addEventListener("click", () => { colonnes.loi = !colonnes.loi; colonnesThermiques(); gardeColonnes(); });
    $("col-levier").addEventListener("click", () => {
      colonnes.levier = !colonnes.levier;
      if (!colonnes.levier) { // colonne retirée : les angles sont remis à zéro (le facteur est gardé : un défaut géométrique en dépend)
        for (const a of document.querySelectorAll("#maillons .m-incl")) {
          if (a.value === "") continue;
          a.value = "";
          a.dispatchEvent(new Event("input", { bubbles: true }));
          a.dispatchEvent(new Event("change", { bubbles: true }));
        }
      }
      colonnesThermiques();
      gardeColonnes();
    });
    App.projection.monter($("levier-aide")); // schéma et explication de la projection (js/projection.js)
    App.defautGeo.monter($("defaut-geo"), pont, $("ajouter-geo")); // formulaire « défaut géométrique » (js/defautgeo.js)
    App.importMaillons.monter($("import-csv"), pont, $("importer-csv")); // « Importer un CSV » (js/importmaillons.js)
    $("col-therm").addEventListener("click", () => basculer("thermique"));
    $("col-image").addEventListener("click", () => basculer("representation"));
    $("col-cf2").addEventListener("click", () => basculer("deux-cf"));
    $("page-analyser").addEventListener("input", apercuDiffere);
    $("maillons").addEventListener("input", (e) => { if (e.target.classList.contains("m-nom")) marquerLiees(); }); // le lien d'un défaut suit son nom
    const boutonEchelle = $("echelle");
    boutonEchelle.setAttribute("aria-pressed", String(!echelle));
    boutonEchelle.addEventListener("click", () => {
      echelle = !echelle;
      boutonEchelle.setAttribute("aria-pressed", String(!echelle));
      try { localStorage.setItem(CLE_ECHELLE, echelle ? "1" : "0"); } catch (e) { /* sans mémoire */ }
      lancerApercu();
    });
    // « change » à la sortie d'un champ dont la saisie est déjà dessinée : ignoré
    $("page-analyser").addEventListener("change", () => { if (etatDessin() !== dessine) apercuDiffere(); });
    // collage de cellules d'un tableur dans le tableau des maillons
    $("maillons").addEventListener("paste", async (e) => {
      const texte = e.clipboardData.getData("text");
      if (!estTableau(texte)) return; // une seule cellule : collage normal
      // une colonne collée dans « Tolérance » : une tolérance par ligne, à partir de cette ligne
      const colonneTol = e.target.classList.contains("m-tol");
      const nouvelles = colonneTol ? texte.replace(/\r/g, "").replace(/\n$/, "").split("\n").map((l) => ({ tol: l.split("\t")[0].trim() })) : collage(texte);
      if (!nouvelles.length) return;
      e.preventDefault();
      const tr = e.target.closest("tr"), debut = tr ? [...tr.parentNode.children].indexOf(tr) : 0;
      if (debut + nouvelles.length > MAX_MAILLONS) return App.message($("coller-message"), "erreur", `Collage refusé : ${MAX_MAILLONS} maillons au plus (${nouvelles.length} lignes collées à partir de la ligne ${debut + 1}).`);
      const lignes = lireMaillons(), refus = [], refusees = new Set();
      const attente = Promise.all(nouvelles.map(async (l, i) => { // les tolérances collées sont analysées par le calcul
        if (l.tol === undefined) return;
        const base = lignes[debut + i], cote = nombre(l.cote ?? base?.cote ?? "");
        const r = await lireToleranceTexte(l.tol, cote);
        if (r.erreur) { refus.push(`ligne ${debut + i + 1}, « ${l.tol} » : ${r.erreur}`); refusees.add(l); }
        poserToleranceCollee(l, r);
      }));
      ecartsAttendus.add(attente);
      await attente.finally(() => ecartsAttendus.delete(attente));
      const courantes = lireMaillons();
      nouvelles.forEach((l, i) => { courantes[debut + i] = fusionLigne(courantes[debut + i], l, colonneTol || refusees.has(l)); });
      afficherMaillons(courantes, true);
      apercuDiffere();
      const bilan = `${nouvelles.length} ligne(s) collée(s) depuis le tableur (à partir de la ligne ${debut + 1}). Ctrl+Z pour annuler.`;
      App.message($("coller-message"), refus.length ? "erreur" : "succes", refus.length ? `${bilan} Tolérance refusée, valeurs gardées : ${refus.join(" ; ")}` : bilan);
    });
    $("maillons").addEventListener("change", (e) => { // ES ou EI changés à la main : le champ Tolérance suit
      if (e.target.matches(".m-es, .m-ei")) afficherTolerance(e.target.closest("tr"));
    });
    $("copier-lien").addEventListener("click", copierLien);
    window.addEventListener("hashchange", ouvrirLien); // lien collé dans la barre d'adresse de la page déjà ouverte
    window.addEventListener("storage", autreOnglet);
    $("mesures-retirer").addEventListener("click", retirerMesures);
    $("revenir").addEventListener("click", revenir);
    montrerRetour();
    document.addEventListener("themechange", () => { if (pont) apercu(); }); // silhouettes du schéma aux couleurs du thème
    // texte de l'étude (données, résultats, démarche) : fabriqué par le calcul, pour le bloc-notes et pour une IA
    // (l'étude est lue au clic, avant la réponse du calcul)
    const texteDeLEtude = async (ia) => {
      const refus = await refusTolerance();
      if (refus) throw new Error(refus);
      const probleme = lireProbleme();
      const r = JSON.parse(await (ia ? pont.texteIA(JSON.stringify(probleme)) : pont.texteEtude(JSON.stringify(probleme))));
      if (r.erreur) throw new Error(r.erreur);
      return r.texte;
    };
    $("export-txt").addEventListener("click", async () => {
      const b = $("exporter"), nom = nomFichier(); // le retour s'affiche sur le bouton du menu, refermé
      try {
        App.telecharger(nom + ".txt", await texteDeLEtude(false), "text/plain;charset=utf-8");
        App.retour(b, true, "Enregistré", "");
      } catch (e) {
        App.confirmer(b, false, "", "Export impossible", "Export impossible : " + e.message);
      }
    });
    // « Demander à une IA » : copie la consigne et l'étude ; rien n'est envoyé, l'utilisateur colle lui-même
    const iaBouton = $("ia-bouton"), iaPanneau = $("ia-panneau");
    iaBouton.disabled = false;
    const iaFermer = () => { iaPanneau.hidden = true; };
    iaBouton.addEventListener("click", async () => {
      iaBouton.disabled = true;
      // le texte se prépare après le clic (réponse du calcul) mais la copie est demandée dans le clic même
      const texte = texteDeLEtude(true);
      let ok = false, erreur = "";
      try { ok = await App.copierDiffere(texte); } catch (e) { erreur = e.message; }
      iaBouton.disabled = false;
      App.confirmer(null, ok, "Étude copiée", erreur ? "Impossible : " + erreur : "Copie impossible",
        ok ? "Étude copiée : collez-la dans l'IA (Ctrl+V)." : (erreur ? "Impossible : " + erreur : "Copie refusée par le navigateur."));
      iaPanneau.hidden = !ok;
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") iaFermer(); });
    document.addEventListener("click", (e) => { if (!$("ia-flottant").contains(e.target)) iaFermer(); });
    // résultats et tableau de cotation : les fichiers du bureau, avec leurs modules chargés à la première utilisation
    for (const [id, genre, suffixe] of [["export-resultats", "resultats", "_resultats.csv"], ["export-cotation-xlsx", "cotation-xlsx", "_cotation.xlsx"], ["export-cotation-csv", "cotation-csv", "_cotation.csv"]]) {
      $(id).addEventListener("click", async () => {
        const refus = await refusTolerance();
        if (refus) return App.messageFlottant(refus, "erreur");
        const etat = $("export-excel-etat"), probleme = lireProbleme(), nom = nomFichier();
        etat.textContent = "Préparation du fichier (la première fois : quelques secondes)…";
        try {
          if (genre === "resultats") await App.paquets(["pandas"]); else await App.pip("openpyxl>=3.1,<4");
          const r = JSON.parse(await pont.exporterTableur(JSON.stringify(probleme), genre));
          if (r.erreur) { etat.textContent = r.erreur; return; }
          App.telecharger(nom + suffixe, Uint8Array.from(atob(r.base64), (c) => c.charCodeAt(0)), suffixe.endsWith(".csv") ? "text/csv;charset=utf-8" : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
          etat.textContent = `Fichier enregistré : ${nom}${suffixe} (dossier des téléchargements).`;
        } catch (e) { etat.textContent = "Export impossible : " + e; }
      });
    }
    $("export-excel").addEventListener("click", async () => {
      const refus = await refusTolerance();
      if (refus) return App.messageFlottant(refus, "erreur");
      const b = $("export-excel"), etat = $("export-excel-etat");
      const probleme = lireProbleme(), nom = nomFichier(); // l'étude au moment du clic
      b.disabled = true;
      etat.textContent = "Préparation du classeur (la première fois, le module Excel se charge : quelques secondes)…";
      try {
        await App.pip("openpyxl>=3.1,<4"); // absent de Pyodide : pris sur PyPI à la première utilisation
        const r = JSON.parse(await pont.exporterExcel(JSON.stringify(probleme)));
        if (r.erreur) { etat.textContent = r.erreur; return; }
        App.telecharger(nom + ".xlsx", Uint8Array.from(atob(r.base64), (c) => c.charCodeAt(0)), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
        etat.textContent = `Classeur enregistré : ${nom}.xlsx (dossier des téléchargements).`;
      } catch (e) {
        etat.textContent = "Export impossible : " + e;
      } finally {
        b.disabled = false;
      }
    });
    let reprise = false;
    try {
      const gardee = etudeGardee();
      if (gardee) {
        let revisions = [];
        try { revisions = JSON.parse(localStorage.getItem(CLE_REVISIONS) || "[]"); } catch (e2) { /* illisibles : sans elles */ }
        etude = { cartouche: gardee.cartouche || null, revisions: Array.isArray(revisions) ? revisions : [], pieces: null, plan: null };
        poserProbleme(gardee);
        etude.pieces = vue.reprise(); // les pièces saisies pour cette étude, gardées avec elle dans ce navigateur
        poserPlan(planGarde()); // de même pour le plan de la vue « Libre »
        messageFichier("info", "Dernière étude reprise (gardée dans ce navigateur). Pour repartir du cas de base : choisissez « Cas de base » dans la liste, puis « Charger cet exemple ».");
        reprise = true;
      }
    } catch (e) { reprise = false; } // étude gardée illisible : on repart du cas de base
    if (!reprise) poserProbleme(CAS_DE_BASE);
    const gardees = colonnesGardees(); // colonnes choisies lors d'une visite précédente (en plus de celles que l'étude demande)
    colonnes.ecarts ||= gardees.ecarts === true;
    colonnes.loi ||= gardees.loi === true;
    colonnes.levier ||= gardees.levier === true;
    if (gardees.thermique === true) $("thermique").checked = true;
    if (gardees.image === true) $("representation").checked = true;
    colonnesThermiques();
    lienEnAttente = location.hash.startsWith("#etude="); // le démarrage ouvre ce lien juste après
    premier = Promise.all([listes, apercu()]);
    premier.catch(() => {}); // attendue par le démarrage, qui affiche l'erreur
    chargerDepart();
  }

  // Points d'entrée pour les autres pages (exemples, assistant d'ajustement) : elles alimentent la chaîne de cette page.
  App.analyser = {
    calculer, // le bouton « Calculer » de la barre collante
    majBoutonsCalcul, // ce bouton est refait avec la barre : il reprend l'état du calcul en cours
    guide: modeGuide, // modeGuide(true, 0) : parcours guidé à l'étape 1 ; modeGuide(false) : mode expert
    basculerMode, // basculerMode("guide" | "expert" | "libre") ; un booléen est admis (vrai : guidé, faux : expert)
    libreDispo, // le mode Libre peut être choisi : script chargé et une seule cote condition
    etape: () => (guide.actif ? guide.etape : null), // pour l'adresse de la page
    ouvrirEtape,
    // saut vers un bloc : en mode guidé, l'étape qui le contient s'ouvre
    montrerEtape(el) {
      const n = Number(el.dataset.etape);
      if (guide.actif && n && n - 1 !== guide.etape) allerEtape(n - 1);
    },
    ouvrirFichier: () => $("fichier").click(),
    // Remplace l'étude par un problème (dict du pont) et lance le calcul.
    charger(probleme) {
      const annuler = avantRemplacement();
      etude = { cartouche: null, revisions: [], plan: null };
      poserProbleme(probleme);
      poserPlan(null);
      $("resultats").hidden = true;
      App.message($("erreur"), "erreur", "");
      messageFichier("info", "");
      apercu();
      calculer();
      annuler("Étude remplacée");
    },
    // Ajoute des maillons (dicts du pont) à la suite de ceux de la chaîne.
    ajouterMaillons(liste) { // faux : refusé (plafond), rien n'est ajouté
      if (lireMaillons().length + liste.length > MAX_MAILLONS) return false;
      afficherMaillons([...lireMaillons(), ...liste.map(versLigne)], true);
      $("resultats").hidden = true;
      apercu();
      return true;
    },
    // Pièces de la chaîne active : { rang (ligne du tableau, à partir de 0), nom, sens ("+" ou "-"), es, ei (écarts saisis, texte) }, pour
    // « Ajouter un défaut géométrique » (es − ei = IT de la pièce, pour la phrase « IT effectif »).
    pieces() {
      const lignes = lireMaillons(), k = cfActive();
      return indicesCF(k).map((rang) => ({ rang, nom: lignes[rang].nom, sens: valeurSens(k === 2 ? lignes[rang].sens2 : lignes[rang].sens, false), es: lignes[rang].es, ei: lignes[rang].ei }));
    },
    // Insère un maillon (dict du pont) juste sous la pièce de nom `nomPiece` (la ligne `rang`, ou, si elle a bougé, la première de ce nom
    // dans la chaîne active). Il prend dans l'autre chaîne le sens de la pièce, et recopie son facteur et son angle (même |a| que la pièce) sauf
    // si le maillon porte déjà son facteur (ancien fichier, avec levier). Rend le numéro de la ligne insérée (à partir de 1), ou 0 si la pièce n'existe plus.
    insererSous(rang, nomPiece, m) {
      const lignes = lireMaillons(), k = cfActive(), dans = indicesCF(k);
      const place = dans.includes(rang) && lignes[rang].nom === nomPiece ? rang : dans.find((i) => lignes[i].nom === nomPiece);
      if (place === undefined) return 0;
      const autre = k === 2 ? "sens" : "sens2";
      const { facteur, angle } = lignes[place].extra || {};
      const heritage = { ...(facteur !== undefined && facteur !== "" ? { facteur } : {}), ...(angle !== undefined && angle !== "" ? { angle } : {}) };
      lignes.splice(place + 1, 0, versLigne({ ...heritage, ...m, [k === 2 ? "sens2" : "sens"]: m.sens, [autre]: lignes[place][autre] }));
      afficherMaillons(lignes, true);
      $("resultats").hidden = true;
      apercu();
      return place + 2;
    },
    // Étude complète (avec sa deuxième cote condition éventuelle) pour « Mes études » ; ouvrirEtude la remplace, sans la recalculer.
    // Avec le plan de la vue « Libre » s'il y en a un (clé « plan », comme dans le fichier d'étude).
    etudeComplete() {
      const commun = lireCommun(), plan = libre ? libre.pourFichier() : null, pieces = vue.pourFichier();
      return { ...commun, ...(pieces ? { pieces } : {}), ...(plan ? { plan } : {}) };
    },
    ouvrirEtude(probleme, revisions) {
      const annuler = avantRemplacement();
      etude = { cartouche: probleme.cartouche || null, revisions: revisions || [], pieces: probleme.pieces || null, plan: null };
      poserProbleme(probleme);
      poserPlan(probleme.plan);
      $("resultats").hidden = true;
      App.message($("erreur"), "erreur", "");
      messageFichier("info", "");
      apercu();
      annuler("Étude remplacée");
    },
    ouvrirLien, // appelé dès que la page est prête (avant Python) : un lien « #etude=… » ouvre l'étude partagée
    premierApercu: () => premier,
    noms: () => lignesCF(cfActive()).map((m) => m.nom),
    tref: () => nombre($("r-tref").value) || 20,
    probleme: lireProbleme,
    refusTolerance, // à attendre avant de calculer ou d'exporter depuis une autre page
    // cartouche et révisions de l'étude (reportés dans le fichier enregistré et dans le dossier de validation)
    cartouche: () => etude.cartouche,
    poserCartouche(c) { etude.cartouche = c && Object.keys(c).length ? c : null; },
    revisions: () => etude.revisions,
    // « Annuler » revient en arrière : les révisions sont dans l'historique avec l'étude.
    poserRevisions(liste, message) {
      memoriser();
      etude.revisions = liste;
      memoriser();
      document.dispatchEvent(new Event("etuderemplacee"));
      proposerAnnuler(message);
    },
    chargerRevision(r) {
      if (App.etudes.controlerEtude(r.probleme)) return false;
      const annuler = avantRemplacement();
      installer(r.probleme, etude.revisions);
      annuler(`Révision ${r.indice} chargée`);
      return true;
    },
    // Problème d'une révision : la chaîne active (le format n'a qu'une cote condition), avec ses pièces.
    complete() {
      const c = lireCommun(), pieces = vue.pourFichier();
      return { ...(c.condition2 !== undefined ? chaineCF(c, cfActive()) : c), ...(pieces ? { pieces } : {}) };
    },
    limites: () => (cfActive() === 2 ? [$("c2-jmin").value, $("c2-jmax").value] : [$("c-jmin").value, $("c-jmax").value]),
    chaines: () => { const c = lireCommun(); return c.condition2 !== undefined ? [chaineCF(c, 1), chaineCF(c, 2)] : [chaineCF(c, 1)]; },
    poserLimites(jmin, jmax) {
      $(cfActive() === 2 ? "c2-jmin" : "c-jmin").value = jmin;
      $(cfActive() === 2 ? "c2-jmax" : "c-jmax").value = jmax;
      $("resultats").hidden = true;
      apercu();
    },
    // « Appliquer à l'étude » : remplace les écarts de chaque maillon (la désignation ISO est vidée).
    appliquerEcarts(ecarts) {
      const lignes = [...document.querySelectorAll("#maillons tbody tr")], indices = indicesCF(cfActive());
      indices.map((k) => lignes[k]).forEach((tr, i) => { // les écarts sont ceux de la chaîne active : ses maillons, dans l'ordre
        if (!ecarts[i]) return;
        tr.querySelector(".m-iso").value = "";
        // valeurs exactes, sans arrondi : un jeu qui tombe pile sur une limite deviendrait « non conforme » d'un millionième
        tr.querySelector(".m-es").value = App.virgule(ecarts[i].es);
        tr.querySelector(".m-ei").value = App.virgule(ecarts[i].ei);
        // cote nominale : écrite seulement si elle change (maillon « modifiable »), valeur exacte
        const cote = ecarts[i].cote, champ = tr.querySelector(".m-cote");
        if (typeof cote === "number" && champ && nombre(champ.value) !== cote) champ.value = App.virgule(cote);
        afficherTolerance(tr);
      });
      $("resultats").hidden = true;
      apercu();
    },
  };

  App.enregistrerPage({ id: "analyser", titre: "Étude", apres });
})();
