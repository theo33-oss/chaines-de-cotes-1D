"use strict";
// Page « Géométriques », bandeau « Règles » : ce qui relie les cotes et les tolérances d'un plan, et ce que cela change
// dans une chaîne de cotes. Une fiche par règle : un dessin (défauts exagérés), la règle, puis son effet dans la chaîne.
// Textes et dessins écrits ici, affichés sans attendre Python. Traits communs : js/schemas2768.js et js/dessinsgeo.js.

(() => {
  const { forme, ligne, texte, pointe, cote, cadre, trace, onde, bande, exacte, datum } = App.traits;

  const rect = (classe, x, y, l, h) => `<rect class="${classe}" x="${x}" y="${y}" width="${l}" height="${h}"/>`;
  const rond = (classe, x, y, r) => `<circle class="${classe}" cx="${x}" cy="${y}" r="${r}"/>`;

  // ---------- dessins (repère large de 360, texte de 13) ----------

  function enveloppe() {
    const arbre = "M50 68Q170 44 290 68V122Q170 98 50 122Z"; // épaisseur constante de 54, flèche de 12
    return [
      forme("piece", arbre),
      rect("zone", 38, 62, 264, 54), ligne("limite", 38, 62, 302, 62), ligne("limite", 38, 116, 302, 116),
      forme("reel", arbre),
      cote(170, 56, 170, 110), texte(178, 90, "20 partout", "", "start"),
      ligne("fin", 176, 56, 334, 56), ligne("fin", 294, 122, 334, 122), cote(326, 56, 326, 122),
      texte(344, 89, "20,05", "valeur", "middle", -90),
      texte(170, 32, "enveloppe parfaite Ø 20", "valeur"),
      texte(170, 148, "Mesures bonnes, mais il n'entre pas dans un trou de 20."),
    ];
  }

  function ambigue() {
    const bas = (x) => 128 - (x - 150) * 0.12; // face basse réelle, inclinée
    return [
      forme("piece", `M50 60H150V${bas(150)}L300 ${bas(300)}V160H50Z`),
      forme("contour", `M150 ${bas(150)}V60M300 ${bas(300)}V160H50V60`),
      ligne("reel", 50, 60, 150, 60), ligne("reel", 150, bas(150), 300, bas(300)),
      ligne("axe", 150, 60, 322, 60), ligne("axe", 62, bas(62), 150, bas(150)),
      cote(90, 60, 90, bas(90)), texte(98, 100, "a", "valeur", "start"),
      cote(280, 60, 280, bas(280)), texte(272, 90, "b", "valeur", "end"),
      texte(180, 34, "30 ± 0,05 : est-ce a ou b ?"),
      texte(50, 194, "À écrire :", "", "start"), exacte(140, 189, "30"), texte(166, 194, "et", "", "start"), cadre(192, 178, "localisation", "0,1", "A"),
    ];
  }

  function inclusion() {
    const reel = onde([24, 90], [216, 82], 4, 0.8);
    return [
      forme("piece", trace([[24, 176], ...reel, [216, 176]]) + "Z"),
      forme("contour", "M24 90V176H216V82"),
      bande([16, 88], [224, 88], 36), bande([16, 86], [224, 86], 18).replace('"zone"', '"zone moyenne"'), bande([16, 90.3], [224, 81.7], 6).replace('"zone"', '"zone etroite"'),
      forme("reel", trace(reel)),
      datum(120, 176, 90, "A", 6),
      cadre(252, 34, "localisation", "0,2", "A"), ligne("fin", 252, 45, 220, 58), rond("pointe", 220, 58, 2),
      cadre(252, 74, "parallelisme", "0,1", "A"), ligne("fin", 252, 85, 220, 73), rond("pointe", 220, 73, 2),
      cadre(252, 114, "planeite", "0,04"), ligne("fin", 252, 125, 220, 84), rond("pointe", 220, 84, 2),
      ligne("fin", 48, 88, 6, 88), cote(8, 88, 8, 176), exacte(26, 136, "30"),
    ];
  }

  // Coin de trois plans vu en perspective : un point y est repéré par ses distances (0 à 1) le long des trois arêtes.
  function references() {
    const p = (u, v, w) => [180 - 118 * u + 118 * v, 112 + 56 * u + 56 * v - 84 * w];
    const plan = (...points) => forme("zone", trace(points.map((q) => p(...q))) + "Z") + forme("limite", trace(points.map((q) => p(...q))) + "Z");
    const appui = (q, sens, n) => { // flèche qui pousse la pièce, terminée au point d'appui
      const [x, y] = p(...q), [ox, oy] = p(q[0] - 0.24 * sens[0], q[1] - 0.24 * sens[1], q[2] - 0.3 * sens[2]);
      return ligne("reel", ox, oy, x, y) + rond("cadre", ox, oy, 8.5) + texte(ox, oy + 4.5, n) + pointe(x, y, Math.atan2(y - oy, x - ox));
    };
    const arete = (a, b) => ligne("contour", ...p(...a), ...p(...b));
    const g = 0.1, d = 0.86, h = 0.72;
    return [
      plan([0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]), plan([0, 0, 0], [0, 1, 0], [0, 1, 1], [0, 0, 1]), plan([0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]),
      arete([d, g, g], [d, d, g]), arete([d, d, g], [g, d, g]), arete([d, g, h], [d, d, h]), arete([d, d, h], [g, d, h]),
      arete([g, d, h], [g, g, h]), arete([g, g, h], [d, g, h]), arete([d, g, g], [d, g, h]), arete([d, d, g], [d, d, h]), arete([g, d, g], [g, d, h]),
      appui([0.66, 0.16, g], [0, 0, 1], "1"), appui([0.2, 0.7, g], [0, 0, 1], "2"), appui([0.8, 0.58, g], [0, 0, 1], "3"),
      appui([g, 0.34, 0.45], [1, 0, 0], "4"), appui([g, 0.74, 0.45], [1, 0, 0], "5"),
      appui([0.5, g, 0.45], [0, 1, 0], "6"),
      texte(180, 252, "A : 3 appuis (1, 2, 3)", "valeur"),
      texte(12, 30, "C : 1 appui", "valeur", "start"), texte(12, 46, "(6)", "valeur", "start"),
      texte(348, 30, "B : 2 appuis", "valeur", "end"), texte(348, 46, "(4, 5)", "valeur", "end"),
    ];
  }

  function matiere() {
    // tenon de largeur l dans l'état virtuel large de 44, incliné jusqu'à le toucher
    const tenon = (x, l, nom, defaut) => {
      const s = 22 - l / 2;
      return rect("zone", x - 22, 62, 44, 88) + forme("piece reel", `M${x - l / 2 - s} 150L${x - l / 2 + s} 62H${x + l / 2 + s}L${x + l / 2 - s} 150Z`)
        + ligne("limite", x - 22, 54, x - 22, 150) + ligne("limite", x + 22, 54, x + 22, 150)
        + rect("piece contour", x - 62, 150, 124, 26) + texte(x, 46, nom) + texte(x, 196, defaut, "valeur");
    };
    return [
      tenon(90, 39, "Ø 10 (le plus gros)", "défaut ≤ 0,05"), tenon(270, 27, "Ø 9,9 (le plus petit)", "défaut ≤ 0,15"),
      texte(180, 92, "même état"), texte(180, 108, "virtuel"), texte(180, 126, "Ø 10,05", "valeur"),
      ligne("fin", 146, 104, 121, 104), pointe(121, 104, Math.PI), ligne("fin", 214, 104, 239, 104), pointe(239, 104, 0),
      cadre(112, 6, "perpendicularite", "Ø0,05 Ⓜ", "A"),
    ];
  }

  function vis() {
    // plaque coupée, percée d'un trou de x − r à x + r
    const plaque = (c, x, r, y, h) => rect("piece contour", c - 72, y, x - r - c + 72, h) + rect("piece contour", x + r, y, c + 72 - x - r, h);
    const corps = (x, y) => rect("cadre", x - 21, 48, 42, 16) + rect("cadre", x - 11, 64, 22, y - 64) + ligne("axe", x, 40, x, y + 8);
    return [
      texte(92, 24, "Vissé"), plaque(92, 88, 16, 64, 34), plaque(92, 93, 11, 98, 48), corps(93, 136),
      forme("fin", "M82 104L104 108M82 111L104 115M82 118L104 122M82 125L104 129"),
      texte(92, 172, "jeu mini ≥ t1 + t2", "valeur"),
      texte(268, 24, "Boulonné"), plaque(268, 263, 16, 64, 34), plaque(268, 273, 16, 98, 34), corps(268, 156), rect("cadre", 247, 132, 42, 15),
      texte(268, 172, "jeu mini ≥ (t1 + t2) / 2", "valeur"),
    ];
  }

  function groupe() {
    const xs = [66, 142, 218, 294];
    const plaque = (y) => rect("piece contour", 36, y - 15, 288, 30) + xs.map((x) => rond("cadre", x, y, 7) + ligne("axe", x, y - 20, x, y + 38)).join("");
    const entre = (y, dessin) => xs.slice(1).map((x, i) => cote(xs[i], y, x, y) + dessin((x + xs[i]) / 2)).join("");
    return [
      plaque(26), entre(60, (x) => texte(x, 54, "20 ± 0,1")),
      texte(180, 84, "Du premier au dernier trou : ± 0,3", "valeur"),
      cadre(36, 104, "localisation", "Ø0,1 CZ"), texte(152, 120, "sur les 4 trous", "", "start"),
      plaque(154), entre(188, (x) => exacte(x, 188, "20")),
      texte(180, 218, "Du premier au dernier trou : ± 0,1", "valeur"),
    ];
  }

  // ---------- fiches ----------

  const FICHES = [
    { titre: "La cote ne limite pas la forme", hauteur: 160, dessin: enveloppe,
      nom: "arbre courbé, mesuré à 20 partout, qui dépasse l'enveloppe parfaite de diamètre 20",
      regle: "Une cote ± se vérifie entre deux points face à face. Un arbre courbé peut donc respecter sa cote et ne pas entrer dans l'alésage. Avec Ⓔ, il doit tenir dans l'enveloppe parfaite, à sa cote de maximum de matière.",
      chaine: "sans Ⓔ, ajoutez la tolérance de forme (rectitude) sous la pièce ; avec Ⓔ, n'ajoutez rien." },
    { titre: "Un ± entre deux faces décalées est ambigu", hauteur: 210, dessin: ambigue,
      nom: "marche dont une face est inclinée : la hauteur mesurée change selon la face de départ",
      regle: "Une cote ± demande deux surfaces face à face. Entre deux marches, le résultat dépend de la face prise comme départ. On encadre la cote et on localise une face par rapport à l'autre.",
      chaine: "30 encadré avec une localisation de 0,1 devient 30 ± 0,05." },
    { titre: "La position contient l'orientation, qui contient la forme", hauteur: 220, dessin: inclusion,
      nom: "trois zones emboîtées : localisation 0,2, parallélisme 0,1 et planéité 0,04",
      regle: "Avec les mêmes références, chaque zone doit être plus étroite que celle qui la contient : planéité, puis parallélisme, puis localisation. L'inverse n'apporte rien au plan.",
      chaine: "ne comptez que la plus large, ici ± 0,1. Contact hors de la face : la bascule s'ajoute, avec son levier." },
    { titre: "Trois références pour bloquer la pièce", hauteur: 262, dessin: references,
      nom: "pièce posée dans un coin : trois appuis sur A, deux sur B, un sur C",
      regle: "La première référence prend 3 appuis, la deuxième 2, la troisième 1 : les 6 mouvements sont bloqués. Changer l'ordre des lettres change la mesure.",
      chaine: "prenez pour références les surfaces de contact de l'assemblage. Les cotes partent alors du contact et la chaîne est plus courte." },
    { titre: "Maximum de matière Ⓜ : le jeu profite à la géométrie", hauteur: 206, dessin: matiere,
      nom: "deux tenons de tailles différentes, inclinés, dans le même état virtuel de diamètre 10,05",
      regle: "Plus le tenon est petit, plus il a le droit d'être incliné, tant qu'il reste dans l'état virtuel (Ø maxi + t). À réserver aux montages avec jeu, jamais à un ajustement serré ni à un filetage.",
      chaine: "pour le jeu mini, comptez Ø maxi + t. Pour un écart de position, le défaut peut atteindre t + IT." },
    { titre: "Vis ou boulon : quel jeu de passage ?", hauteur: 184, dessin: vis,
      nom: "assemblage vissé, avec un seul trou de passage, et assemblage boulonné, avec deux trous de passage",
      regle: "t1 et t2 sont les localisations Ø des deux trous ; le jeu mini est le plus petit trou moins la plus grosse vis. Un taraudage fixe la vis, il faut donc deux fois plus de jeu.",
      chaine: "vis M10, trous de passage Ø 11 mini, t1 = t2 = 0,4. Vissé : 1 − 0,8, il reste 0,2 mm. Boulonné : 1 − 0,4, il reste 0,6 mm." },
    { titre: "Trous localisés en groupe : rien ne se cumule", hauteur: 228, dessin: groupe,
      nom: "quatre trous cotés de proche en proche, puis localisés ensemble",
      regle: "Cotés de proche en proche, les écarts s'ajoutent. Localisés ensemble (CZ), les trous ont tous leur zone à sa place exacte : l'entraxe varie de ± t, quel que soit le nombre de trous.",
      chaine: "entraxe entre deux trous du groupe : un seul maillon, ± t." },
  ];

  const element = (nom, proprietes, ...enfants) => {
    const el = Object.assign(document.createElement(nom), proprietes);
    el.append(...enfants);
    return el;
  };

  function fiche(f) {
    const figure = element("figure", { className: "schema" });
    figure.innerHTML = `<svg viewBox="0 0 360 ${f.hauteur}" role="img">${f.dessin().join("")}</svg>`; // dessin écrit ici
    figure.firstChild.setAttribute("aria-label", "Dessin : " + f.nom);
    return element("article", { className: "carte symbole regle" }, element("h4", { textContent: f.titre }), figure,
      element("p", { textContent: f.regle }), element("p", { className: "regle-chaine" }, element("strong", { textContent: "Dans la chaîne : " }), f.chaine));
  }

  document.getElementById("geo-famille-regles").append(
    App.legende("Ce qui relie les cotes et les symboles d'un plan, et ce que cela change dans le calcul. Défauts exagérés sur les dessins."),
    element("div", { className: "cartes symboles" }, ...FICHES.map(fiche)));
})();
