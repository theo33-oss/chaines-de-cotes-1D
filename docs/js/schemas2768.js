"use strict";
// Schémas de la page « Générales » (ISO 2768) : un dessin par caractéristique, dessiné en SVG. Il montre la longueur à
// saisir et la zone de tolérance (exagérée). Avec les valeurs de la calculette, ou sans valeurs en tête des tableaux.
// Largeur du repère : 320 pour tous, texte de 13 (au moins 12 px à l'écran sur un téléphone).

(() => {
  const echapper = (t) => String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const r1 = (v) => Math.round(v * 10) / 10;

  // ---------- éléments du dessin technique ----------

  const forme = (classe, d) => `<path class="${classe}" d="${d}"/>`;
  const ligne = (classe, x1, y1, x2, y2) => forme(classe, `M${r1(x1)} ${r1(y1)}L${r1(x2)} ${r1(y2)}`);
  const zone = (x, y, l, h) => `<rect class="zone" x="${x}" y="${y}" width="${l}" height="${h}"/>`;

  // Texte ; ancre : start, middle ou end ; angle en degrés autour de son point.
  function texte(x, y, contenu, classe = "", ancre = "middle", angle = 0) {
    const tourne = angle ? ` transform="rotate(${angle} ${r1(x)} ${r1(y)})"` : "";
    return `<text class="${classe}" x="${r1(x)}" y="${r1(y)}" text-anchor="${ancre}"${tourne}>${echapper(contenu)}</text>`;
  }

  // Pointe de flèche pleine en (x, y), tournée dans la direction a (radians, repère de l'écran).
  function pointe(x, y, a, classe = "") {
    const c = Math.cos(a), s = Math.sin(a), bx = x - 9 * c, by = y - 9 * s;
    return forme("pointe " + classe, `M${r1(x)} ${r1(y)}L${r1(bx - 3 * s)} ${r1(by + 3 * c)}L${r1(bx + 3 * s)} ${r1(by - 3 * c)}Z`);
  }

  // Ligne de cote avec une flèche à chaque bout.
  function cote(x1, y1, x2, y2, classe = "fin") {
    const a = Math.atan2(y2 - y1, x2 - x1);
    return ligne(classe, x1, y1, x2, y2) + pointe(x2, y2, a, classe) + pointe(x1, y1, a + Math.PI, classe);
  }

  // Ligne de repère (points successifs), flèche au dernier point.
  function repere(...points) {
    const [x1, y1] = points[points.length - 2], [x2, y2] = points[points.length - 1];
    return forme("fin", "M" + points.map((p) => p.join(" ")).join("L")) + pointe(x2, y2, Math.atan2(y2 - y1, x2 - x1));
  }

  // Cadre de tolérance : symbole ISO 1101 (dessins de js/geometriques.js), largeur t, puis les références (une lettre ou
  // une liste, éventuellement vide).
  const caseValeur = (t) => Math.max(36, t.length * 8 + 14);
  const caseReference = (r) => Math.max(28, r.length * 8 + 12);
  const largeurCadre = (t, ref) => [].concat(ref || []).reduce((l, r) => l + caseReference(r), 28 + caseValeur(t));
  function cadre(x, y, symbole, t, ref) {
    const boite = (bx, bl) => `<rect class="cadre" x="${bx}" y="${y}" width="${bl}" height="22"/>`;
    let s = boite(x, 28) + `<g class="symbole-iso" transform="translate(${x + 4} ${y + 1}) scale(.833)">${App.symbolesISO[symbole]}</g>`;
    let bx = x + 28;
    for (const [i, contenu] of [t, ...[].concat(ref || [])].entries()) {
      const l = i ? caseReference(contenu) : caseValeur(contenu);
      s += boite(bx, l) + texte(bx + l / 2, y + 16, contenu);
      bx += l;
    }
    return s;
  }

  // Référence : triangle plein posé en (x, y) sur l'élément, trait puis lettre encadrée à la hauteur yCase.
  function reference(x, y, yCase, lettre) {
    return forme("pointe", `M${x - 7} ${y}H${x + 7}L${x} ${y + 9}Z`) + ligne("fin", x, y + 9, x, yCase)
      + `<rect class="cadre" x="${x - 10}" y="${yCase}" width="20" height="20"/>` + texte(x, yCase + 15, lettre);
  }

  // repris par les dessins de la page « Géométriques » (js/dessinsgeo.js)
  // Référence sur un axe (ISO 5459) : cote de diamètre en x, entre les traits d'attache y1 et y2, flèches à l'extérieur ;
  // la ligne de cote se prolonge sous y2 jusqu'au triangle. xNom, yNom : place de la mention de diamètre.
  function coteAxe(x, y1, y2, lettre, nom = "Ø d", xNom = x - 5, yNom = (y1 + y2) / 2, angle = -90) {
    const base = y2 + 16; // flèche (9) puis un tronçon visible de la ligne de cote (7)
    return ligne("fin", x, y1 - 14, x, base) + pointe(x, y1, Math.PI / 2) + pointe(x, y2, -Math.PI / 2)
      + texte(xNom, yNom, nom, "", "middle", angle) + reference(x, base, base + 15, lettre);
  }

  App.traits = { echapper, r1, forme, ligne, texte, pointe, cote, repere, cadre, coteAxe };

  // ---------- un dessin par caractéristique ----------
  // v : { dim (saisie, « 50 mm »), ecart, admise, t } ; une valeur absente laisse le nom de la grandeur, sans chiffre.

  const DESSINS = {
    lineaires: {
      hauteur: 198,
      nom: "dimension linéaire, cote nominale et zone entre les deux cotes limites",
      dessin: (v) => [
        texte(240, 18, v.ecart || "± écart", "valeur"),
        forme("piece", "M30 52H240V128H30Z"),
        zone(224, 40, 32, 100), ligne("limite", 224, 34, 224, 146), ligne("limite", 256, 34, 256, 146),
        forme("contour", "M30 52H240V128H30Z"),
        texte(218, 38, "mini", "", "end"), texte(262, 38, "maxi", "", "start"),
        ligne("fin", 30, 132, 30, 172), ligne("fin", 240, 132, 240, 172),
        cote(30, 166, 240, 166, "saisie"),
        texte(135, 160, v.dim ? "cote nominale " + v.dim : "cote nominale", "saisie"),
        texte(160, 190, v.admise ? "Cote admise : " + v.admise : "Cote admise : entre mini et maxi"),
      ],
    },
    aretes_abattues: {
      hauteur: 192,
      nom: "arêtes abattues, rayon et chanfrein avec leur zone de tolérance",
      dessin: (v) => {
        const piece = "M40 116A44 44 0 0 1 84 72H236L280 116V160H40Z";
        return [
          texte(160, 18, v.ecart || "± écart", "valeur"),
          forme("piece", piece),
          forme("zone", "M40 134A62 62 0 0 1 102 72H66A26 26 0 0 0 40 98Z"),
          forme("zone", "M216 72H256L280 96V136Z"),
          forme("limite", "M40 134A62 62 0 0 1 102 72M40 98A26 26 0 0 1 66 72M216 72L280 136M256 72L280 96"),
          forme("contour", piece),
          forme("fin", "M79 116H89M84 111V121"),
          ligne("saisie", 84, 116, 52.9, 84.9), pointe(52.9, 84.9, -3 * Math.PI / 4, "saisie"),
          texte(88, 134, v.dim ? "rayon " + v.dim : "rayon", "saisie", "start"),
          ligne("fin", 236, 68, 236, 42), ligne("fin", 280, 112, 280, 42),
          cote(236, 48, 280, 48, "saisie"),
          texte(300, 40, v.dim ? "chanfrein " + v.dim : "chanfrein", "saisie", "end"),
          texte(160, 183, v.admise ? "Cote admise : " + v.admise : "Écart sur le rayon ou le chanfrein"),
        ];
      },
    },
    angles: {
      hauteur: 232,
      nom: "dimension angulaire, plus court côté à saisir et zone de tolérance de l'angle",
      dessin: (v) => {
        const rad = Math.PI / 180, x = 60, y = 185, a = 42 * rad;
        const point = (angle, d) => [x + d * Math.cos(angle * rad), y - d * Math.sin(angle * rad)].map(r1);
        const [ex, ey] = point(42, 150), [bx, by] = point(33, 165), [hx, hy] = point(51, 165), [ax, ay] = point(42, 56);
        const nx = -Math.sin(a), ny = -Math.cos(a); // normale au petit côté, vers l'extérieur de l'angle
        const decale = (px, py, d) => [px + d * nx, py + d * ny];
        const [c1x, c1y] = decale(x, y, 42), [c2x, c2y] = decale(ex, ey, 42), [tx, ty] = decale((x + ex) / 2, (y + ey) / 2, 49);
        return [
          forme("zone", `M${x} ${y}L${bx} ${by}L${hx} ${hy}Z`),
          ligne("limite", x, y, bx, by), ligne("limite", x, y, hx, hy),
          forme("contour", `M305 ${y}H${x}L${ex} ${ey}`),
          forme("fin", `M${x + 56} ${y}A56 56 0 0 0 ${ax} ${ay}`),
          pointe(x + 56, y, Math.PI / 2), pointe(ax, ay, Math.atan2(-Math.cos(a), -Math.sin(a))),
          texte(126, 168, "angle", "", "start"),
          texte(206, 98, v.ecart || "± écart", "valeur", "start"),
          ligne("fin", ...decale(x, y, 4), ...decale(x, y, 48)), ligne("fin", ...decale(ex, ey, 4), ...decale(ex, ey, 48)),
          cote(c1x, c1y, c2x, c2y, "saisie"),
          texte(tx, ty, v.dim ? "côté court " + v.dim : "plus court côté", "saisie", "middle", -42),
          texte(205, 203, "plus long côté"),
          texte(160, 224, "À saisir : le plus court côté de l'angle"),
        ];
      },
    },
    rectitude_planeite: {
      hauteur: 254,
      nom: "rectitude et planéité, zone entre deux droites ou deux plans distants de t",
      dessin: (v) => {
        const onde = "M30 74C60 60 90 88 130 74S200 62 230 76S270 78 286 70";
        const t = v.t ? v.t.replace(" mm", "") : "t";
        return [
          cadre(40, 6, "rectitude", t), cadre(60 + largeurCadre(t), 6, "planeite", t),
          texte(312, 46, v.t ? "t = " + v.t : "zone t", "valeur", "end"),
          forme("piece", onde + "V108H30Z"),
          zone(30, 62, 256, 24), ligne("limite", 30, 62, 286, 62), ligne("limite", 30, 86, 286, 86),
          forme("contour", onde + "V108H30V74"),
          repere([54, 28], [54, 62]), repere([74 + largeurCadre(t), 28], [74 + largeurCadre(t), 62]),
          ligne("fin", 286, 62, 304, 62), ligne("fin", 286, 86, 304, 86),
          ligne("fin", 298, 52, 298, 62), pointe(298, 62, Math.PI / 2), ligne("fin", 298, 100, 298, 86), pointe(298, 86, -Math.PI / 2),
          texte(308, 79, "t", "valeur"),
          ligne("fin", 30, 112, 30, 134), ligne("fin", 286, 76, 286, 134),
          cote(30, 128, 286, 128, "saisie"),
          texte(158, 123, v.dim ? "longueur de la ligne " + v.dim : "longueur de la ligne", "saisie"),
          texte(160, 156, "Planéité : plus grand côté ou diamètre"),
          forme("piece contour", "M30 170H170V216H30Z"),
          ligne("fin", 30, 219, 30, 244), ligne("fin", 170, 219, 170, 244),
          cote(30, 238, 170, 238, "saisie"),
          texte(100, 233, v.dim || "plus grand côté", "saisie"),
          '<circle class="piece contour" cx="244" cy="196" r="30"/>',
          cote(214, 196, 274, 196, "saisie"),
          texte(244, 244, v.dim ? "ou Ø " + v.dim : "ou diamètre", "saisie"),
        ];
      },
    },
    perpendicularite: {
      hauteur: 264,
      nom: "perpendicularité, référence sur le plus long côté et zone sur le plus court",
      dessin: (v) => {
        const piece = "M70 70H100V170H300V200H70Z";
        const t = v.t ? v.t.replace(" mm", "") : "t";
        return [
          forme("piece", piece),
          zone(60, 70, 20, 130), ligne("limite", 60, 62, 60, 200), ligne("limite", 80, 62, 80, 200),
          forme("contour", "M70 70H100V170H300V200H70C66 190 62 175 70 155S78 105 70 70"),
          ligne("fin", 44, 56, 60, 56), pointe(60, 56, 0), ligne("fin", 96, 56, 80, 56), pointe(80, 56, Math.PI),
          ligne("fin", 60, 50, 60, 62), ligne("fin", 80, 50, 80, 62),
          texte(104, 60, v.t ? "t = " + v.t : "zone t", "valeur", "start"),
          cadre(132, 100, "perpendicularite", t, "A"), repere([132, 111], [74, 111]),
          ligne("fin", 56, 70, 24, 70), ligne("fin", 56, 200, 24, 200),
          cote(30, 70, 30, 200, "saisie"),
          texte(23, 135, v.dim ? "côté court " + v.dim : "plus court côté", "saisie", "middle", -90),
          reference(200, 200, 214, "A"),
          texte(218, 229, "plus long côté", "", "start"),
          texte(160, 256, "À saisir : le plus court côté"),
        ];
      },
    },
    symetrie: {
      hauteur: 234,
      nom: "symétrie, référence sur le plan médian du plus long élément et zone sur l'élément court",
      dessin: (v) => {
        const piece = "M50 58H280V95H180V135H280V172H50Z";
        const t = v.t ? v.t.replace(" mm", "") : "t";
        return [
          cadre(312 - largeurCadre(t, "A"), 2, "symetrie", t, "A"),
          forme("piece contour", piece),
          zone(180, 105, 116, 20), ligne("limite", 180, 105, 290, 105), ligne("limite", 180, 125, 290, 125),
          ligne("axe", 36, 115, 306, 115),
          forme("contour", "M184 118C205 108 235 122 255 114S280 112 288 116"),
          ligne("fin", 180, 92, 180, 40), ligne("fin", 280, 55, 280, 40), cote(180, 46, 280, 46),
          texte(230, 40, "élément court"),
          ligne("fin", 283, 95, 302, 95), ligne("fin", 283, 135, 302, 135), cote(296, 95, 296, 135), repere([296, 24], [296, 95]),
          texte(115, 96, v.t ? "t = " + v.t : "zone t", "valeur"), repere([158, 92], [186, 106]),
          texte(115, 140, "plan médian A"),
          ligne("fin", 47, 58, 24, 58), ligne("fin", 47, 172, 24, 172), cote(30, 58, 30, 172),
          reference(30, 172, 186, "A"),
          ligne("fin", 50, 176, 50, 206), ligne("fin", 280, 176, 280, 206),
          cote(50, 200, 280, 200, "saisie"),
          texte(165, 194, v.dim ? "plus long élément " + v.dim : "plus long élément", "saisie"),
          texte(160, 226, "Référence A : le plus long élément"),
        ];
      },
    },
    battement_circulaire: {
      hauteur: 240,
      nom: "battement circulaire radial et axial autour de l'axe de référence A",
      dessin: (v) => {
        const t = v.t ? v.t.replace(" mm", "") : "t";
        const l = largeurCadre(t, "A");
        return [
          forme("piece contour", "M34 96H118V136H34Z"), forme("piece", "M118 70H220V162H118Z"),
          zone(118, 62, 102, 16), ligne("limite", 118, 62, 220, 62), ligne("limite", 118, 78, 220, 78),
          zone(212, 78, 16, 84), ligne("limite", 212, 78, 212, 162), ligne("limite", 228, 62, 228, 162),
          forme("contour", "M118 70C140 64 155 76 175 70S205 66 220 70C226 95 214 120 220 140S222 155 220 162H118V70"),
          ligne("axe", 14, 116, 250, 116),
          forme("fin", "M24 98A8 18 0 1 0 24 134"), pointe(25, 134, 0.35),
          texte(14, 56, v.t ? "t = " + v.t : "zone t", "valeur", "start"),
          cadre(206 - l, 8, "battement", t, "A"), repere([168, 30], [168, 66]),
          texte(230, 56, "radial", "", "start"),
          cadre(312 - l, 188, "battement", t, "A"), repere([264, 188], [264, 142], [224, 142]),
          texte(270, 136, "axial", "", "start"),
          coteAxe(60, 96, 136, "A", "Ø d", 42, 90, 0), // mention posée à plat au-dessus : dans la pièce, elle couperait l'axe
          texte(160, 232, "Rien à saisir : une valeur par classe"),
        ];
      },
    },
  };

  // Figure d'une caractéristique. valeurs : lignes [nom, texte] du calcul ; dimension : la saisie écrite à la française ;
  // les deux absentes pour la version sans valeurs.
  App.schema2768 = (nature, valeurs, dimension) => {
    const d = DESSINS[nature];
    const lu = Object.fromEntries(valeurs || []);
    const v = { dim: dimension ? dimension + " mm" : "", ecart: lu["Écart"], admise: lu["Cote admise"], t: lu["Largeur de zone t"] };
    const figure = Object.assign(document.createElement("figure"), { className: "schema" });
    figure.innerHTML = `<svg viewBox="0 0 320 ${d.hauteur}" role="img">${d.dessin(v).join("")}</svg><figcaption class="legende"></figcaption>`; // dessin écrit ici
    const saisie = valeurs ? [...(v.dim ? ["saisie " + v.dim] : []), ...valeurs.map(([n, t]) => `${n.toLowerCase()} ${t}`)] : [];
    figure.firstChild.setAttribute("aria-label", [`Schéma : ${d.nom}`, ...saisie].join(" ; "));
    figure.lastChild.textContent = (nature === "battement_circulaire" ? "" : "En vert : la longueur à saisir. ")
      + "En ambre : la zone de tolérance, exagérée pour être visible.";
    return figure;
  };
})();
