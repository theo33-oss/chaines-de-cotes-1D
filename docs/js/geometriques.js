"use strict";
// Page « Géométriques » : symboles ISO 1101 en cartes, avec un exemple de cadre de tolérance, puis les symboles
// complémentaires en tableaux ; les textes viennent de pont.py. Un clic sur un symbole le copie (js/copie.js). Survol d'une
// carte ou bouton « Voir l'exemple » : panneau flottant avec le dessin de js/dessinsgeo.js. En haut, accès aux familles.

(() => {
  const { $ } = App;

  // Dessins des symboles (repère 24 × 24), formes du tableau 2 de l'ISO 1101:2017 : plusieurs caractères Unicode manquent
  // dans les polices courantes, le dessin s'affiche partout. Un symbole sans dessin garde son caractère.
  const DESSINS = {
    rectitude: '<path d="M3 12h18"/>',
    planeite: '<path d="M8 7h14l-6 10H2z"/>',
    circularite: '<circle cx="12" cy="12" r="8"/>',
    cylindricite: '<circle cx="12" cy="12" r="5"/><path d="M4.4 15.2l7-12.1M12.6 20.9l7-12.1"/>',
    profil_ligne: '<path d="M4 16a8 8 0 0 1 16 0"/>',
    profil_surface: '<path d="M4 16a8 8 0 0 1 16 0z"/>',
    parallelisme: '<path d="M5 20l8-16M11 20l8-16"/>',
    perpendicularite: '<path d="M12 4v16M3 20h18"/>',
    inclinaison: '<path d="M19 6L4 19h17"/>',
    localisation: '<circle cx="12" cy="12" r="6"/><path d="M12 2v20M2 12h20"/>',
    coaxialite: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/>',
    symetrie: '<path d="M7 6h10M3 12h18M7 18h10"/>',
    battement: '<path d="M5 19l9-9.7"/><path class="plein" d="M18 5l-2.4 6.6-4-3.7z"/>',
    battement_total: '<path d="M4 19h8M4 19l5-8.8M12 19l5-8.8"/><path class="plein" d="M12 5l-.6 6.8-4.8-2.7zM20 5l-.6 6.8-4.8-2.7z"/>',
  };
  App.symbolesISO = DESSINS; // repris dans les cadres des schémas de la page « Générales » (js/schemas2768.js)

  const element = (nom, proprietes, ...enfants) => {
    const el = Object.assign(document.createElement(nom), proprietes);
    el.append(...enfants);
    return el;
  };

  function dessin(s) {
    if (!DESSINS[s.id]) return element("span", {}, s.symbole);
    const el = element("span", { className: "gd" });
    el.innerHTML = `<svg viewBox="0 0 24 24" role="img">${DESSINS[s.id]}</svg>`; // dessin écrit ici
    el.firstChild.setAttribute("aria-label", "Symbole : " + s.nom);
    return el;
  }

  // Case du symbole : un clic copie son caractère Unicode.
  function caseSymbole(nom, proprietes, s) {
    const el = element(nom, proprietes, dessin(s));
    el.dataset.copie = s.symbole;
    return el;
  }

  // Cadre de tolérance en cases : symbole, largeur de zone, puis les références.
  function cadre(s) {
    const cases = s.exemple.map((texte, i) => (i ? element("span", {}, texte) : caseSymbole("span", {}, s)));
    const bloc = element("div", { className: "cadre-tol" }, ...cases);
    bloc.setAttribute("role", "group");
    bloc.setAttribute("aria-label", `Exemple de cadre de tolérance : ${s.nom}, ${s.exemple.slice(1).join(", ")}`);
    return bloc;
  }

  // ---------- panneau « exemple » : un seul, ouvert au survol (souris) ou par le bouton de la carte (clavier, doigt) ----------

  const DELAI_OUVERTURE = 500, DELAI_FERMETURE = 250; // ms ; la fermeture laisse le temps de passer de la carte au panneau
  let demarche = []; // les quatre libellés puis la condition (data/exemples_geometriques.json)
  let panneau = null; // construit au premier besoin
  let vue = null; // { s, carte, bouton, contenu, fixe } du panneau ouvert ; fixe : ouvert par le bouton
  let attente = 0, fin = 0;

  // Ce que montre le panneau : l'exemple de cours s'il y en a un, sinon la zone et le cadre déjà affichés sur la carte.
  function contenuApercu(s) {
    const c = s.cours;
    const textes = c ? [c.tolere, c.reference, c.nominal, c.zone] : [null, null, null, s.zone];
    return {
      titre: s.nom,
      sousTitre: c ? "Exemple de cours : " + c.titre : "Illustration de la zone de tolérance. " + s.lecture,
      dessin: App.dessinTolerance(s.id, c ? c.cadre : s.exemple),
      lignes: [...textes.map((t, i) => [demarche[i], t]), ["Condition", demarche[4]], ["Intérêt", c?.usage]].filter(([, t]) => t),
    };
  }

  function creerPanneau() {
    const bouton = (texte, action) => {
      const b = element("button", { type: "button", className: "secondaire petit", textContent: texte });
      b.addEventListener("click", () => action(b));
      return b;
    };
    const titre = element("h3", { id: "geo-apercu-titre" });
    const sousTitre = element("p", { className: "legende" });
    const fermeture = bouton("Fermer", () => fermer(true));
    const figure = element("figure", { className: "schema" });
    const lignes = element("dl", {});
    const copie = bouton("Copier l'image", async (b) => {
      const { s, contenu } = vue;
      b.disabled = true;
      const r = await App.copierDessin(App.svgTolerance(contenu), `tolerance-${s.id}.png`);
      b.disabled = false;
      App.retourImage(b, r);
    });
    const fichier = bouton("Télécharger le SVG", () => App.telecharger(`tolerance-${vue.s.id}.svg`, App.svgTolerance(vue.contenu), "image/svg+xml"));
    panneau = element("div", { id: "geo-apercu", hidden: true },
      element("div", { className: "geo-apercu-tete" }, element("div", {}, titre, sousTitre), fermeture),
      figure, lignes, element("div", { className: "ligne geo-apercu-actions" }, copie, fichier));
    panneau.setAttribute("role", "dialog");
    panneau.setAttribute("aria-labelledby", titre.id);
    panneau.addEventListener("pointerenter", () => clearTimeout(fin));
    panneau.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") fermerBientot(); });
    panneau.addEventListener("keydown", (e) => { // Tab au bord du panneau : il se ferme et le focus repart de la carte
      if (e.key !== "Tab") return;
      const boutons = [...panneau.querySelectorAll("button")];
      if (document.activeElement === boutons[e.shiftKey ? 0 : boutons.length - 1]) fermer(true);
    });
    document.body.append(panneau);
    return (contenu) => {
      titre.textContent = contenu.titre;
      sousTitre.textContent = contenu.sousTitre;
      figure.innerHTML = `<svg viewBox="0 0 360 ${contenu.dessin.hauteur}" role="img">${contenu.dessin.contenu}</svg>`; // dessin écrit dans js/dessinsgeo.js
      figure.firstChild.setAttribute("aria-label", "Dessin : " + contenu.dessin.nom);
      lignes.replaceChildren(...contenu.lignes.flatMap(([nom, texte]) => [element("dt", { textContent: nom }), element("dd", { textContent: texte })]));
    };
  }

  // À côté de la carte, sinon au-dessus ou au-dessous ; sur un écran étroit, en bas de la fenêtre. Toujours entier à l'écran.
  function placer() {
    const m = 8, large = document.documentElement.clientWidth, haut = innerHeight;
    const r = vue.carte.getBoundingClientRect();
    const ideal = Math.min(30 * parseFloat(getComputedStyle(document.documentElement).fontSize), large - 2 * m);
    const droite = large - r.right - 2 * m, gauche = r.left - 2 * m, aDroite = droite >= ideal || droite >= gauche;
    const cote = large > 640 && Math.max(droite, gauche) >= Math.min(340, ideal);
    const l = cote ? Math.min(ideal, aDroite ? droite : gauche) : ideal;
    const dessus = r.top - 2 * m, dessous = haut - r.bottom - 2 * m;
    const vertical = !cote && large > 640 && Math.max(dessus, dessous) >= 260;
    panneau.style.width = l + "px";
    panneau.style.maxHeight = (vertical ? Math.max(dessus, dessous) : haut - 2 * m) + "px";
    const h = panneau.offsetHeight, borne = (v, max) => Math.max(m, Math.min(v, max));
    let x = borne(r.left + r.width / 2 - l / 2, large - l - m), y = haut - h - m;
    if (cote) {
      x = aDroite ? r.right + m : r.left - m - l;
      y = borne(r.top + r.height / 2 - h / 2, haut - h - m);
    } else if (vertical) y = borne(dessus >= dessous ? r.top - m - h : r.bottom + m, haut - h - m);
    panneau.style.left = x + "px";
    panneau.style.top = y + "px";
  }

  let remplir = null; // posé par creerPanneau

  // fixe : ouvert par le bouton de la carte (il prend le focus et reste ouvert quand la souris s'en va).
  function ouvrir(s, carte, bouton, fixe) {
    clearTimeout(attente);
    clearTimeout(fin);
    remplir = remplir || creerPanneau();
    if (vue?.carte !== carte) fermer(false);
    const nouveau = !vue;
    vue = { s, carte, bouton, contenu: nouveau ? contenuApercu(s) : vue.contenu, fixe };
    bouton.setAttribute("aria-expanded", "true");
    panneau.hidden = false;
    if (nouveau) remplir(vue.contenu);
    placer();
    if (nouveau) panneau.scrollTop = 0;
    if (fixe) panneau.querySelector("button").focus({ preventScroll: true });
  }

  // rendre : le focus revient au bouton de la carte s'il était dans le panneau.
  function fermer(rendre) {
    clearTimeout(fin);
    if (!vue) return;
    const { bouton } = vue;
    const dedans = panneau.contains(document.activeElement);
    vue = null;
    panneau.hidden = true;
    bouton.setAttribute("aria-expanded", "false");
    if (rendre && dedans) bouton.focus({ preventScroll: true });
  }

  function fermerBientot() {
    clearTimeout(fin);
    if (vue && !vue.fixe) fin = setTimeout(() => fermer(false), DELAI_FERMETURE);
  }

  // Survol à la souris et bouton d'une carte. Un panneau ouvert par un bouton n'est pas remplacé par un survol.
  function brancherApercu(s, carte, bouton) {
    carte.addEventListener("pointerenter", (e) => {
      if (e.pointerType !== "mouse") return;
      if (vue?.carte === carte) clearTimeout(fin);
      else attente = setTimeout(() => { if (!vue?.fixe) ouvrir(s, carte, bouton, false); }, DELAI_OUVERTURE);
    });
    carte.addEventListener("pointerleave", (e) => {
      if (e.pointerType !== "mouse") return;
      clearTimeout(attente);
      if (vue?.carte === carte) fermerBientot();
    });
    bouton.addEventListener("click", () => {
      if (vue?.carte === carte && vue.fixe) fermer(true);
      else ouvrir(s, carte, bouton, true);
    });
  }

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    clearTimeout(attente);
    if (!vue) return;
    e.preventDefault();
    e.stopPropagation();
    fermer(true);
  }, true);
  // clic ailleurs : le panneau ouvert par un bouton se ferme (le lien temporaire d'un téléchargement ne compte pas)
  document.addEventListener("click", (e) => {
    if (vue?.fixe && !panneau.contains(e.target) && !vue.bouton.contains(e.target) && !e.target.closest("a[download]")) fermer(false);
  }, true);
  window.addEventListener("scroll", (e) => { // la page défile : le panneau suit sa carte, et se ferme si elle sort de l'écran
    if (!vue || panneau.contains(e.target)) return;
    const r = vue.carte.getBoundingClientRect();
    if (document.documentElement.clientWidth > 640 && (r.bottom < 0 || r.top > innerHeight)) fermer(false);
    else placer();
  }, true);
  window.addEventListener("resize", () => { if (vue) placer(); });
  window.addEventListener("beforeprint", () => fermer(false));
  new MutationObserver(() => { // autre page du site (menu, « Précédent »)
    if (!$("page-geometriques").hidden) return;
    clearTimeout(attente);
    fermer(false);
  }).observe($("page-geometriques"), { attributes: true, attributeFilter: ["hidden"] });

  // ---------- accès aux familles : défilement sans toucher à l'adresse (le routeur du site lit « #/… ») ----------

  // symboles ISO dessinés sur chaque bouton (décor : le nom de la famille suffit au lecteur d'écran)
  const LOGOS = {
    forme: ["planeite", "circularite", "cylindricite"],
    orientation: ["parallelisme", "perpendicularite", "inclinaison"],
    position: ["localisation", "coaxialite", "symetrie"],
    regles: [],
  };

  for (const b of $("geo-acces").querySelectorAll("button")) {
    const logos = element("span", { className: "geo-logos" });
    logos.setAttribute("aria-hidden", "true");
    logos.innerHTML = LOGOS[b.dataset.famille].map((id) => `<svg viewBox="0 0 24 24">${DESSINS[id]}</svg>`).join(""); // dessins écrits ici
    b.prepend(logos);
    b.addEventListener("click", () => {
      const section = $("geo-famille-" + b.dataset.famille);
      if (!section) return; // page pas encore préparée
      section.open = true; // une famille repliée se déplie quand on la demande
      section.querySelector("summary").focus({ preventScroll: true });
      section.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  // un exemple ouvert se ferme quand on replie un bloc : sa carte n'est plus à l'écran
  for (const d of $("page-geometriques").querySelectorAll("details.bandeau")) {
    d.addEventListener("toggle", () => { if (!d.open) fermer(false); });
  }

  // Remplit le bandeau repliable d'une famille (écrit dans index.html : son état ouvert ou replié est mémorisé).
  function famille(f) {
    const bandeau = $("geo-famille-" + f.id), titre = bandeau.querySelector("summary");
    titre.querySelector("h2").textContent = f.nom;
    bandeau.replaceChildren(titre, App.legende(f.description), element("div", { className: "cartes symboles" }, ...f.symboles.map(carte)));
  }

  function carte(s) {
    const titres = element("div", {}, element("h4", { textContent: s.nom }), element("p", { className: "pastille info", textContent: s.referenceTexte }));
    const tete = element("div", { className: "symbole-tete" }, caseSymbole("div", { className: "symbole-dessin" }, s), titres);
    const bloc = element("article", { className: "carte symbole", id: "geo-" + s.id }, tete, element("p", { textContent: s.zone }));
    if (s.aussi) bloc.append(element("p", { className: "legende", textContent: `S'emploie aussi en : ${s.aussi}.` }));
    const voir = element("button", { type: "button", className: "secondaire petit voir-exemple", textContent: "Voir l'exemple" });
    voir.setAttribute("aria-haspopup", "dialog");
    voir.setAttribute("aria-expanded", "false");
    voir.setAttribute("aria-label", "Voir l'exemple : " + s.nom);
    bloc.append(cadre(s), element("p", { className: "legende", textContent: s.lecture }), voir);
    brancherApercu(s, bloc, voir);
    return bloc;
  }

  // Caractère Unicode de la lettre entourée (Ⓐ à Ⓩ) ; un autre texte reste tel quel.
  const entouree = (lettre) => (/^[A-Z]$/.test(lettre) ? String.fromCharCode(0x24b6 + lettre.charCodeAt(0) - 65) : lettre);

  // Lettre entourée dessinée : le caractère Unicode manque ou change de taille selon la police.
  function lettreCerclee(lettre) {
    const el = element("span", { className: "gd cerclee" });
    el.innerHTML = '<svg viewBox="0 0 24 24" role="img"><circle cx="12" cy="12" r="10.5"/><text x="12" y="16.6" text-anchor="middle"></text></svg>';
    el.querySelector("text").textContent = lettre;
    el.firstChild.setAttribute("aria-label", lettre + " entouré");
    return el;
  }

  // Un groupe de symboles complémentaires en tableau ; « Copier le tableau » et le .csv gardent les lettres entourées.
  function groupeModificateurs(g) {
    const bloc = App.tableau({
      entetes: ["Symbole", "Sens", "Norme"],
      lignes: g.symboles.map((m) => [m.cercle ? entouree(m.symbole) : m.symbole, m.sens, m.norme]),
    });
    const lignes = bloc.querySelector("tbody").rows;
    g.symboles.forEach((m, i) => {
      // Définition précise (data/references_tolerances.json) : bulle commune du site, sur la ligne entière (survol, focus clavier,
      // appui au doigt). Pas sur la cellule : une cellule qui a une bulle ne se copie plus. Rien n'entre dans le .csv ni dans le texte copié.
      if (m.definition) lignes[i].dataset.aide = m.exemple ? `${m.definition}\nExemple : ${m.exemple}` : m.definition;
      if (!m.cercle) return;
      const td = lignes[i].cells[0];
      td.dataset.copie = entouree(m.symbole);
      td.replaceChildren(lettreCerclee(m.symbole));
    });
    return element("section", {}, App.titre(g.nom, "h4"), bloc);
  }

  // Court paragraphe « dans une chaîne de cotes » : ce que devient une zone de tolérance dans le calcul, et où l'ajouter.
  function chaine() {
    const ouvrir = element("button", { type: "button", className: "secondaire petit", textContent: "Ouvrir l'étude" });
    ouvrir.addEventListener("click", () => App.afficherPage("analyser"));
    $("geo-affichage").after(element("section", { id: "geo-chaine" },
      element("h3", { textContent: "Dans une chaîne de cotes" }),
      element("p", { className: "legende", textContent: "Une zone de largeur t devient un maillon de cote nulle et d'écarts ± t/2. Pour un défaut d'orientation (parallélisme, perpendicularité) "
        + "ou un battement axial, on y ajoute un facteur de levier 2·d/L (d : distance au milieu de la surface, L : sa longueur ; jamais moins que 1), qui compte la bascule de la surface. "
        + "Le battement radial et la position Ø t restent ± t/2. Dans l'étude, le bouton « Ajouter un défaut géométrique » (étape Maillons) fait ce calcul pour vous." }),
      ouvrir));
  }

  async function apres(pont) {
    const d = JSON.parse(await pont.geometriquesDonnees());
    $("geo-norme").textContent = d.norme;
    App.message($("geo-cadre"), "info", d.cadre);
    $("geo-affichage").textContent = d.affichage;
    demarche = d.demarche;
    d.familles.forEach(famille);
    chaine();
    const m = d.modificateurs;
    $("geo-complements").querySelector("h2").textContent = m.titre;
    $("geo-modificateurs").replaceChildren(App.legende(m.note),
      element("div", { className: "textes modificateurs" }, ...m.groupes.map(groupeModificateurs)));
  }

  App.enregistrerPage({ id: "geometriques", titre: "Géométriques", apres });
})();
