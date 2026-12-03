"use strict";
// Schéma pédagogique de « Angle et levier » (colonnes du tableau de js/chaine.js) : une cote inclinée de θ par rapport à
// l'axe de la chaîne, sa projection sur l'axe (cote × cos θ) et le coefficient a = facteur × cos θ. Aucun calcul de chaîne
// ici : seulement la trigonométrie du dessin et des phrases d'explication.

(() => {
  const NS = "http://www.w3.org/2000/svg";
  const LIMITE = 80; // le dessin ne dépasse pas ± 80° (le champ, lui, accepte jusqu'à ± 90° exclu)
  const O = { x: 46, y: 120 }, L = 118; // origine de la cote et longueur dessinée

  const svg = (nom, attributs = {}, ...enfants) => {
    const el = document.createElementNS(NS, nom);
    for (const [k, v] of Object.entries(attributs)) el.setAttribute(k, v);
    el.append(...enfants);
    return el;
  };
  const texte = (x, y, contenu, classe = "proj-texte", ancre = "middle") => {
    const t = svg("text", { x: x.toFixed(1), y: y.toFixed(1), class: classe, "text-anchor": ancre });
    t.textContent = contenu;
    return t;
  };
  const nb = (v, chiffres = 4) => v.toLocaleString("fr-FR", { maximumFractionDigits: chiffres });
  const nombreOuNul = (v) => {
    const x = App.nombre(v);
    return typeof x === "number" && Number.isFinite(x) ? x : null;
  };

  // Dessin : repère de l'écran (y vers le bas), θ positif vers le haut.
  function dessiner(angle) {
    const th = Math.max(-LIMITE, Math.min(LIMITE, angle)), r = (th * Math.PI) / 180;
    const c = Math.cos(r), s = Math.sin(r);
    const A = { x: O.x + L * c, y: O.y - L * s }; // extrémité de la cote inclinée
    const bas = th >= 0; // projection écrite du côté opposé à la cote, pour ne pas la recouvrir
    const dessin = svg("svg", { viewBox: "0 0 340 240", role: "img", class: "proj-svg" });
    dessin.append(
      svg("defs", {},
        svg("marker", { id: "proj-fleche", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" },
          svg("path", { d: "M0 0 10 5 0 10z", class: "proj-pointe" }))),
      svg("line", { x1: 16, y1: O.y, x2: 326, y2: O.y, class: "proj-axe", "marker-end": "url(#proj-fleche)" }),
      texte(326, O.y + 16, "axe de la chaîne", "proj-texte discret", "end"),
      svg("line", { x1: O.x.toFixed(1), y1: O.y, x2: A.x.toFixed(1), y2: O.y, class: "proj-proj" }),
      svg("line", { x1: A.x.toFixed(1), y1: A.y.toFixed(1), x2: A.x.toFixed(1), y2: O.y, class: "proj-guide" }),
      svg("line", { x1: O.x, y1: O.y, x2: A.x.toFixed(1), y2: A.y.toFixed(1), class: "proj-cote", "marker-end": "url(#proj-fleche)" }),
    );
    if (Math.abs(th) > 3) { // repère d'angle droit au pied de la perpendiculaire
      const d = 7, sx = A.x > O.x ? -1 : 1, sy = th > 0 ? 1 : -1;
      dessin.append(svg("path", { d: `M${(A.x + sx * d).toFixed(1)} ${O.y} v${-sy * d} h${-sx * d}`, class: "proj-droit", fill: "none" }));
    }
    if (Math.abs(th) > 2) { // arc de l'angle θ et son nom
      const rayon = 38, fin = { x: O.x + rayon * c, y: O.y - rayon * s };
      dessin.append(
        svg("path", { d: `M${O.x + rayon} ${O.y} A${rayon} ${rayon} 0 0 ${th > 0 ? 0 : 1} ${fin.x.toFixed(1)} ${fin.y.toFixed(1)}`, class: "proj-arc", fill: "none" }),
        texte(O.x + 56 * Math.cos(r / 2), O.y - 56 * Math.sin(r / 2) + 4, "θ", "proj-texte proj-theta"));
    }
    const milieu = { x: (O.x + A.x) / 2, y: (O.y + A.y) / 2 };
    dessin.append(
      texte(milieu.x + 17 * (bas ? -s : s), milieu.y + 17 * (bas ? -c : c) + 4, "cote", "proj-texte proj-etiquette-cote"), // de l'autre côté de la cote que l'axe
      texte((O.x + A.x) / 2, bas ? O.y + 18 : O.y - 10, "projection = cote × cos θ", "proj-texte proj-etiquette-proj"),
    );
    return dessin;
  }

  // Phrase des valeurs du maillon : coefficient a et effet d'une variation de 0,1 mm de la cote.
  function phraseValeurs({ nom, angle, facteur }) {
    const th = nombreOuNul(angle) ?? 0, f = nombreOuNul(facteur) ?? 1;
    const debut = nom ? `Maillon « ${nom} » : ` : "Exemple : ";
    if (Math.abs(th) >= 90 || !(f > 0)) return debut + "valeurs hors limites (voir le message sous le champ) ; le dessin garde l'angle limite.";
    const a = f * Math.cos((th * Math.PI) / 180);
    return `${debut}θ = ${nb(th, 2)} °, facteur ${nb(f, 4)} : coefficient a = ${nb(f, 4)} × cos(${nb(th, 2)} °) = ${nb(a)}. `
      + `Une variation de 0,1 mm de cette cote change le jeu de ${nb(Math.abs(a) * 0.1)} mm.`;
  }

  let zone = null;

  function monter(conteneur) {
    zone = {
      schema: Object.assign(document.createElement("div"), { className: "proj-schema" }),
      valeurs: Object.assign(document.createElement("p"), { className: "proj-valeurs" }),
    };
    const titre = Object.assign(document.createElement("h3"), { textContent: "Angle et levier d'une cote" });
    // Bouton pour cacher le schéma et l'explication (choix gardé dans ce navigateur)
    const bouton = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit proj-bascule" });
    const explication = Object.assign(document.createElement("div"), { className: "proj-texte-html" });
    explication.innerHTML = [ // texte écrit ici
      "<p>Une cote mesurée selon une direction <strong>inclinée de θ</strong> par rapport à l'axe de la chaîne ne compte dans le jeu que par sa <strong>projection</strong> sur cet axe : cote × cos θ.</p>",
      "<p>Son coefficient dans la chaîne est donc <strong>a = facteur × cos θ</strong>, au lieu de ±1. À 0° la cote est sur l'axe (a = 1) ; à 60° elle ne compte que pour moitié ; à 90° elle est perpendiculaire à l'axe et ne compte plus. Sa tolérance agit sur le jeu dans la même proportion.</p>",
      "<p>Le <strong>facteur</strong> est un effet de levier : il multiplie l'effet de la cote sur le jeu (par exemple 2·d/L pour un défaut d'orientation, voir la page Géométriques). Il vaut 1 par défaut et doit rester strictement positif.</p>",
      "<p>L'angle reste <strong>strictement entre −90° et +90°</strong> : au-delà, cos θ change de signe et le sens de la cote s'inverse. Pour inverser une cote, changez son sens (+ ou −), pas son angle.</p>",
    ].join("");
    const corps = Object.assign(document.createElement("div"), { className: "proj-corps" });
    corps.append(zone.schema, zone.valeurs, explication);
    const clef = "chainecotes.projection.masquee";
    const regler = (masque) => {
      corps.hidden = masque;
      bouton.textContent = masque ? "Afficher l'explication" : "Masquer l'explication";
      bouton.setAttribute("aria-expanded", String(!masque));
    };
    let masque = false;
    try { masque = localStorage.getItem(clef) === "1"; } catch (_) { /* stockage indisponible : affiché */ }
    regler(masque);
    bouton.addEventListener("click", () => {
      masque = !masque;
      regler(masque);
      try { localStorage.setItem(clef, masque ? "1" : "0"); } catch (_) { /* tant pis */ }
    });
    const entete = Object.assign(document.createElement("div"), { className: "proj-entete" });
    entete.append(titre, bouton);
    conteneur.replaceChildren(entete, corps);
    afficher({});
  }

  // Met le dessin et la phrase à jour pour un maillon : { nom, angle, facteur } (texte ou nombres ; vide : 30° et 1, en exemple).
  function afficher({ nom = "", angle = "", facteur = "" } = {}) {
    if (!zone) return;
    const saisi = nombreOuNul(angle);
    const th = saisi ?? (nom ? 0 : 30);
    const dessin = dessiner(th);
    dessin.setAttribute("aria-label", `Cote inclinée de ${nb(th, 2)} degrés par rapport à l'axe de la chaîne et sa projection sur l'axe, de longueur cote fois cosinus de l'angle.`);
    zone.schema.replaceChildren(dessin);
    zone.valeurs.textContent = phraseValeurs({ nom, angle: saisi ?? (nom ? 0 : 30), facteur });
  }

  App.projection = { monter, afficher };
})();
