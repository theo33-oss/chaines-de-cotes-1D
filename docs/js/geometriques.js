"use strict";
// Page « Géométriques » : symboles ISO 1101 en cartes, avec un exemple de cadre de tolérance, puis les symboles
// complémentaires en tableaux ; les textes viennent de pont.py. Un clic sur un symbole le copie (js/copie.js).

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

  function carte(s) {
    const titres = element("div", {}, element("h4", { textContent: s.nom }), element("p", { className: "pastille info", textContent: s.referenceTexte }));
    const tete = element("div", { className: "symbole-tete" }, caseSymbole("div", { className: "symbole-dessin" }, s), titres);
    const bloc = element("article", { className: "carte symbole", id: "geo-" + s.id }, tete, element("p", { textContent: s.zone }));
    if (s.aussi) bloc.append(element("p", { className: "legende", textContent: `S'emploie aussi en : ${s.aussi}.` }));
    bloc.append(cadre(s), element("p", { className: "legende", textContent: s.lecture }));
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
      if (!m.cercle) return;
      const td = lignes[i].cells[0];
      td.dataset.copie = entouree(m.symbole);
      td.replaceChildren(lettreCerclee(m.symbole));
    });
    return element("section", {}, App.titre(g.nom, "h4"), bloc);
  }

  async function apres(pont) {
    const d = JSON.parse(await pont.geometriquesDonnees());
    $("geo-norme").textContent = d.norme;
    App.message($("geo-cadre"), "info", d.cadre);
    $("geo-affichage").textContent = d.affichage;
    $("geo-familles").replaceChildren(...d.familles.map((f) => element("section", {},
      App.titre(f.nom), App.legende(f.description), element("div", { className: "cartes symboles" }, ...f.symboles.map(carte)))));
    const m = d.modificateurs;
    $("geo-modificateurs").replaceChildren(App.titre(m.titre), App.legende(m.note),
      element("div", { className: "textes modificateurs" }, ...m.groupes.map(groupeModificateurs)));
  }

  App.enregistrerPage({ id: "geometriques", titre: "Géométriques", apres });
})();
