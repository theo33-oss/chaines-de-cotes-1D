"use strict";
// Dessins explicatifs de la page « Géométriques » : un par symbole ISO 1101 (pièce avec son cadre de tolérance, élément
// réel aux défauts exagérés, référence, élément nominal et zone de tolérance), puis leur export en SVG autonome et en
// image. Mêmes traits que les schémas des tolérances générales (js/schemas2768.js) ; repère large de 360, texte de 13.

(() => {
  const { forme, ligne, texte, pointe, cote, repere, cadre, coteAxe, echapper, r1 } = App.traits;
  const rad = Math.PI / 180;

  // ---------- éléments ----------

  const trace = (points) => "M" + points.map(([x, y]) => `${r1(x)} ${r1(y)}`).join("L");

  // Élément réel d'une ligne droite de a à b : écarté d'elle d'au plus « amplitude » (défaut exagéré, toujours le même).
  function onde(a, b, amplitude, phase = 0, n = 48) {
    const dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy);
    return Array.from({ length: n + 1 }, (_, i) => {
      const u = i / n, e = amplitude * (0.65 * Math.sin(11 * u + phase) + 0.35 * Math.sin(27 * u + 2 * phase));
      return [a[0] + dx * u - (dy / l) * e, a[1] + dy * u + (dx / l) * e];
    });
  }

  // Contour réel autour d'un cercle : rayon r augmenté du défaut(angle).
  const contour = (cx, cy, r, defaut) => Array.from({ length: 121 }, (_, i) => {
    const a = (i * 3) * rad, d = r + defaut(a);
    return [cx + d * Math.cos(a), cy + d * Math.sin(a)];
  });

  const dOvale = (cx, cy, rx, ry) =>
    `M${r1(cx)} ${r1(cy - ry)}A${rx} ${ry} 0 1 0 ${r1(cx)} ${r1(cy + ry)}A${rx} ${ry} 0 1 0 ${r1(cx)} ${r1(cy - ry)}Z`;
  const ovale = (classe, cx, cy, rx, ry = rx) => forme(classe, dOvale(cx, cy, rx, ry));

  // Couronne entre deux cercles de même centre.
  const couronne = (cx, cy, r, R) =>
    `<path class="zone" fill-rule="evenodd" d="${dOvale(cx, cy, R, R)}${dOvale(cx, cy, r, r)}"/>` + ovale("limite", cx, cy, r) + ovale("limite", cx, cy, R);

  // Zone entre deux droites (ou deux plans vus par la tranche) : de a à b, à « demi » de part et d'autre.
  function bande(a, b, demi) {
    const l = Math.hypot(b[0] - a[0], b[1] - a[1]), nx = -(b[1] - a[1]) / l * demi, ny = (b[0] - a[0]) / l * demi;
    const haut = [[a[0] + nx, a[1] + ny], [b[0] + nx, b[1] + ny]], bas = [[a[0] - nx, a[1] - ny], [b[0] - nx, b[1] - ny]];
    return forme("zone", trace([...haut, bas[1], bas[0]]) + "Z") + forme("limite", trace(haut)) + forme("limite", trace(bas));
  }

  // Zone cylindrique couchée (axe horizontal, de x1 à x2, rayon r) ou debout (de y1 à y2).
  const cylindreCouche = (x1, x2, y, r) => forme("zone", `M${x1} ${y - r}H${x2}A5 ${r} 0 0 1 ${x2} ${y + r}H${x1}A5 ${r} 0 0 1 ${x1} ${y - r}Z`)
    + ligne("limite", x1, y - r, x2, y - r) + ligne("limite", x1, y + r, x2, y + r) + ovale("limite", x1, y, 5, r) + ovale("limite", x2, y, 5, r);
  const cylindreDebout = (y1, y2, x, r) => forme("zone", `M${x - r} ${y1}A${r} 5 0 0 1 ${x + r} ${y1}V${y2}A${r} 5 0 0 1 ${x - r} ${y2}Z`)
    + ligne("limite", x - r, y1, x - r, y2) + ligne("limite", x + r, y1, x + r, y2) + ovale("limite", x, y1, r, 5) + ovale("limite", x, y2, r, 5);

  // Largeur de zone : deux flèches opposées, posées à l'extérieur des limites p et q.
  function largeur(p, q, depasse = 15) {
    const a = Math.atan2(q[1] - p[1], q[0] - p[0]), c = Math.cos(a) * depasse, s = Math.sin(a) * depasse;
    return ligne("fin", p[0] - c, p[1] - s, q[0] + c, q[1] + s) + pointe(p[0], p[1], a) + pointe(q[0], q[1], a + Math.PI);
  }

  const boite = (x, y, l, h) => `<rect class="cadre" x="${r1(x)}" y="${r1(y)}" width="${l}" height="${h}"/>`;

  // Cote théorique exacte : valeur encadrée, centrée en (x, y).
  function exacte(x, y, valeur) {
    const l = Math.max(24, valeur.length * 8 + 10);
    return boite(x - l / 2, y - 9, l, 18) + texte(x, y + 5, valeur);
  }

  // Référence : triangle plein posé en (x, y), tourné vers l'extérieur (angle en degrés, 90 = vers le bas), puis lettre.
  function datum(x, y, angle, lettre, long = 14) {
    const c = Math.cos(angle * rad), s = Math.sin(angle * rad), loin = (d) => [x + d * c, y + d * s];
    const [cx, cy] = loin(19 + long);
    return forme("pointe", trace([[x - 7 * s, y + 7 * c], [x + 7 * s, y - 7 * c], loin(9)]) + "Z")
      + forme("fin", trace([loin(9), loin(9 + long)])) + boite(cx - 10, cy - 10, 20, 20) + texte(cx, cy + 5, lettre);
  }

  // Arc fléché au bout (rotation de la pièce).
  const fleche = (d, x, y, angle) => forme("fin", d) + pointe(x, y, angle);

  // Comparateur : touche en (x, y), cadran de centre (cx, cy) et de rayon r.
  function comparateur(x, y, cx, cy, r) {
    const a = Math.atan2(y - cy, x - cx);
    return ligne("contour", x, y, cx + r * Math.cos(a), cy + r * Math.sin(a)) + ovale("pointe", x, y, 2.5)
      + ovale("cadre", cx, cy, r) + ovale("fin", cx, cy, r - 5) + ligne("contour", cx, cy, cx + (r - 8) * 0.64, cy - (r - 8) * 0.77) + ovale("pointe", cx, cy, 2);
  }

  // Légende commune, sous chaque dessin.
  const legende = (y) => forme("reel", trace(onde([24, y], [58, y], 4, 1, 16))) + texte(66, y + 4, "réel", "", "start")
    + ligne("nominal", 130, y, 168, y) + texte(176, y + 4, "nominal", "", "start")
    + '<rect class="zone" x="256" y="' + (y - 6) + '" width="28" height="12"/>' + ligne("limite", 256, y - 6, 284, y - 6) + ligne("limite", 256, y + 6, 284, y + 6)
    + texte(292, y + 4, "zone", "", "start");

  Object.assign(App.traits, { trace, onde, bande, exacte, datum }); // repris par les fiches « Règles » (js/reglesgeo.js)

  // ---------- un dessin par symbole ----------
  // t : largeur de la zone, refs : lettres du cadre (valeurs de l'exemple affiché).

  const DESSINS = {
    rectitude: {
      hauteur: 250,
      nom: "rectitude de l'axe d'un cylindre, zone cylindrique de diamètre t",
      dessin: (t, refs) => {
        const axe = onde([70, 150], [270, 150], 10, 0.4);
        return [
          forme("piece contour", "M70 110H270V190H70Z"),
          cylindreCouche(70, 270, 150, 13),
          ligne("nominal", 54, 150, 298, 150),
          forme("reel", trace(axe)),
          ligne("fin", 70, 110, 38, 110), ligne("fin", 70, 190, 38, 190), cote(46, 110, 46, 190),
          texte(40, 150, "Ø d", "", "middle", -90),
          repere([80, 55], [46, 55], [46, 110]), cadre(80, 44, "rectitude", t, refs),
          ligne("fin", 276, 137, 292, 137), ligne("fin", 276, 163, 292, 163), largeur([286, 137], [286, 163]),
          texte(292, 128, t, "valeur", "start"),
          texte(170, 214, "axe réel dans un cylindre de " + t),
        ];
      },
    },
    planeite: {
      hauteur: 250,
      nom: "planéité d'une face d'appui, zone entre deux plans distants de t orientés au mieux sur la face",
      dessin: (t, refs) => {
        const face = onde([50, 160], [290, 148], 8, 2.2);
        const yFace = face[10][1];
        return [
          forme("piece", trace([[50, 56], [290, 56], ...[...face].reverse()]) + "Z"),
          bande([38, 160.6], [302, 147.4], 12),
          forme("contour", "M50 160V56H290V148"),
          ligne("nominal", 30, 161, 312, 146.9),
          forme("reel", trace(face)),
          texte(170, 92, "face d'appui en dessous"),
          texte(170, 110, "zone orientée au mieux sur elle"),
          cadre(130, 190, "planeite", t, refs), repere([130, 201], [face[10][0], 201], [face[10][0], yFace + 1]),
          ligne("fin", 302, 135.4, 320, 134.5), ligne("fin", 302, 159.4, 320, 158.5), largeur([314, 134.8], [314, 158.8]),
          texte(322, 121, t, "valeur", "start"),
        ];
      },
    },
    circularite: {
      hauteur: 290,
      nom: "circularité d'une section d'arbre, zone entre deux cercles concentriques dont les rayons diffèrent de t",
      dessin: (t, refs) => {
        const reel = contour(170, 160, 72, (a) => 6 * Math.sin(3 * a + 0.6) + 2.5 * Math.sin(7 * a));
        const sur = reel[104]; // point du contour en haut à droite (angle de 312°)
        return [
          forme("piece", trace(reel) + "Z"),
          couronne(170, 160, 61, 83),
          ligne("axe", 74, 160, 266, 160), ligne("axe", 170, 64, 170, 256),
          ovale("nominal", 170, 160, 72),
          forme("reel", trace(reel) + "Z"),
          cadre(250, 40, "circularite", t, refs), repere([sur[0] + sur[1] - 62 > 262 ? sur[0] + sur[1] - 62 : 262, 62], sur),
          largeur([98.1, 201.5], [117.2, 190.5]), texte(88, 224, t, "valeur", "end"),
          forme("piece contour", "M14 24H84V54H14Z"), ligne("axe", 8, 39, 90, 39), ligne("contour axe", 58, 16, 58, 62),
          texte(50, 78, "section"),
        ];
      },
    },
    cylindricite: {
      hauteur: 262,
      nom: "cylindricité d'une portée, zone entre deux cylindres coaxiaux dont les rayons diffèrent de t",
      dessin: (t, refs) => {
        const haut = onde([40, 102], [200, 102], 6.5, 0.9), bas = onde([40, 198], [200, 198], 6.5, 3.6);
        const bout = contour(292, 150, 48, (a) => 5 * Math.sin(3 * a + 1.2) + 1.8 * Math.sin(7 * a));
        const ellipses = (x) => ovale("limite", x, 150, 9, 57) + ovale("limite", x, 150, 6, 39);
        return [
          forme("piece", trace([...haut, ...[...bas].reverse()]) + "Z"),
          '<path class="zone" d="M40 93H200V111H40ZM40 189H200V207H40Z"/>',
          ligne("limite", 40, 93, 200, 93), ligne("limite", 40, 111, 200, 111), ligne("limite", 40, 189, 200, 189), ligne("limite", 40, 207, 200, 207),
          ellipses(40), ellipses(200),
          ligne("axe", 24, 150, 218, 150), ligne("nominal", 40, 102, 200, 102), ligne("nominal", 40, 198, 200, 198),
          forme("reel", trace(haut)), forme("reel", trace(bas)),
          forme("fin", trace([haut[0], bas[0]])), forme("fin", trace([haut[48], bas[48]])),
          forme("piece", trace(bout) + "Z"),
          couronne(292, 150, 39, 57),
          ligne("axe", 228, 150, 356, 150), ligne("axe", 292, 86, 292, 214),
          ovale("nominal", 292, 150, 48), forme("reel", trace(bout) + "Z"),
          cadre(96, 32, "cylindricite", t, refs), repere([96, 43], [haut[9][0], 43], haut[9]),
          largeur([319.6, 122.4], [332.3, 109.7]), texte(354, 86, t, "valeur", "end"),
          texte(120, 230, "vue de côté"), texte(292, 230, "vue en bout"),
        ];
      },
    },
    profil_ligne: {
      hauteur: 270,
      nom: "profil d'une ligne, bande de largeur t centrée sur le profil théorique, enveloppe de cercles de diamètre t",
      dessin: (t, refs) => {
        const y = (u) => 150 - 50 * Math.sin(Math.PI * u) - 14 * Math.sin(2 * Math.PI * u);
        // point du profil à la fraction u, écarté de e suivant la normale (positif : vers le haut)
        const point = (u, e = 0) => {
          const pente = (y(u + 0.001) - y(u - 0.001)) / (0.002 * 260), n = Math.hypot(1, pente);
          return [50 + 260 * u + (e * pente) / n, y(u) - e / n];
        };
        const profil = (e) => Array.from({ length: 61 }, (_, i) => point(i / 60, typeof e === "function" ? e(i / 60) : e));
        const reel = profil((u) => 8 * (0.65 * Math.sin(13 * u + 0.5) + 0.35 * Math.sin(29 * u)));
        return [
          forme("piece", trace([...reel, [310, 224], [50, 224]]) + "Z"),
          forme("zone", trace([...profil(12), ...profil(-12).reverse()]) + "Z"),
          forme("limite", trace(profil(12))), forme("limite", trace(profil(-12))),
          ...[0.12, 0.32, 0.55, 0.86].map((u) => ovale("fin", ...point(u), 12)),
          forme("contour", trace([reel[0], [50, 224], [310, 224], reel[60]])),
          forme("nominal", trace(profil(0))),
          forme("reel", trace(reel)),
          cadre(40, 24, "profil_ligne", t, refs), repere([106, 35], [132, 35], point(0.41, 4)),
          largeur(point(0.7, 12), point(0.7, -12)), texte(point(0.7, 34)[0], point(0.7, 34)[1], t, "valeur", "start"),
          texte(180, 190, "dans chaque section"), texte(180, 210, "cercles de diamètre t sur le profil"),
        ];
      },
    },
    profil_surface: {
      hauteur: 300,
      nom: "profil d'une surface, volume d'épaisseur t centré sur la surface théorique, enveloppe de sphères de diamètre t",
      dessin: (t, refs) => {
        const y = (u) => 150 - 38 * Math.sin(Math.PI * u);
        // vue en perspective cavalière : u le long du profil, p la profondeur (0 devant, 1 au fond), h au-dessus de la surface
        const point = (u, p, h = 0) => [50 + 210 * u + 56 * p, y(u) - 40 * p - h];
        const profil = (p, h = 0) => Array.from({ length: 49 }, (_, i) => point(i / 48, p, typeof h === "function" ? h(i / 48) : h));
        const reel = (p) => profil(p, (u) => 7 * (0.65 * Math.sin(12 * u + 4 * p) + 0.35 * Math.sin(25 * u + p)));
        const sphere = (u, p) => ovale("fin", ...point(u, p), 12) + ovale("fin", ...point(u, p), 12, 4);
        const devant = reel(0), fond = reel(1);
        return [
          forme("piece contour", trace([[260, 222], [316, 182], fond[48], devant[48]]) + "Z"),
          forme("piece", trace([...devant, ...[...fond].reverse()]) + "Z"),
          forme("piece", trace([...devant, [260, 222], [50, 222]]) + "Z"),
          forme("zone", trace([...profil(0, 12), ...profil(0, -12).reverse()]) + "Z"),
          ...[0, 1].flatMap((p) => [forme("limite", trace(profil(p, 12))), forme("limite", trace(profil(p, -12)))]),
          ...[0, 1].flatMap((u) => [12, -12].map((h) => forme("limite", trace([point(u, 0, h), point(u, 1, h)])))),
          forme("contour", trace([devant[0], [50, 222], [260, 222], devant[48]])),
          forme("nominal", trace(profil(0))), forme("nominal", trace(profil(1))),
          ...[0, 0.5, 1].map((p) => forme("reel", trace(reel(p)))),
          forme("reel", trace([devant[0], reel(0.5)[0], fond[0]])), forme("reel", trace([devant[48], reel(0.5)[48], fond[48]])),
          sphere(0.22, 0), sphere(0.66, 0.5),
          cadre(16, 26, "profil_surface", t, refs), repere([110, 37], [134, 37], point(0.3, 0.5, 3)),
          // cote de la zone sortie sur le côté libre : lignes d'attache dans le prolongement des limites du fond, puis flèches
          ligne("fin", ...point(1, 1, 12).map((v, i) => v + [2, 0][i]), 334, point(1, 1, 12)[1]), ligne("fin", ...point(1, 1, -12).map((v, i) => v + [2, 0][i]), 334, point(1, 1, -12)[1]),
          cote(328, point(1, 1, 12)[1], 328, point(1, 1, -12)[1]), texte(333, point(1, 1)[1] + 5, t, "valeur", "start"),
          ligne("fin", 50, 150, 24, 150), cote(30, 150, 30, 222), exacte(30, 186, "h"),
          ligne("fin", 24, 222, 50, 222), datum(110, 222, 90, refs[0] || "A"),
          texte(166, 190, "sphères de diamètre t"), texte(166, 208, "h : cote théorique exacte"),
        ];
      },
    },
    parallelisme: {
      hauteur: 280,
      nom: "parallélisme d'une face, zone entre deux plans distants de t et parallèles au plan de référence",
      dessin: (t, refs) => {
        const face = onde([60, 90], [270, 90], 7, 1.7).map(([x, y], i) => [x, y + (i / 48) * 6 - 3]);
        const appui = onde([60, 190], [270, 190], 3, 0.3);
        const paralleles = (x, y) => ligne("contour", x - 6, y + 6, x, y - 6) + ligne("contour", x + 1, y + 6, x + 7, y - 6);
        return [
          forme("piece", trace([...face, ...[...appui].reverse()]) + "Z"),
          bande([44, 90], [292, 90], 12),
          forme("fin", trace([face[0], appui[0]])), forme("fin", trace([face[48], appui[48]])),
          ligne("nominal", 44, 90, 294, 90),
          forme("reel", trace(face)), forme("reel", trace(appui)),
          ligne("contour", 34, 193, 306, 193), paralleles(282, 193), paralleles(282, 78),
          texte(306, 211, "plan " + refs[0] + " associé", "", "end"),
          datum(96, 193, 90, refs[0]),
          cadre(128, 26, "parallelisme", t, refs), repere([128, 37], [face[11][0], 37], face[11]),
          ligne("fin", 292, 78, 316, 78), ligne("fin", 292, 102, 316, 102), largeur([308, 78], [308, 102]),
          texte(316, 66, t, "valeur", "start"),
          texte(168, 146, "face supérieure tolérancée"),
        ];
      },
    },
    perpendicularite: {
      hauteur: 292,
      nom: "perpendicularité de l'axe d'un cylindre, zone cylindrique de diamètre t perpendiculaire au plan de référence",
      dessin: (t, refs) => {
        const axe = onde([167, 190], [179, 80], 4, 0);
        const appui = onde([50, 218], [300, 218], 3, 1.1);
        return [
          forme("piece", trace([[50, 190], [300, 190], ...[...appui].reverse()]) + "Z"),
          forme("contour", trace([appui[0], [50, 190], [300, 190], appui[48]])),
          forme("piece contour", "M127 190L139 80H219L207 190Z"),
          cylindreDebout(80, 190, 173, 13),
          ligne("nominal", 173, 64, 173, 220), forme("nominal", "M185 221V209H173"),
          forme("reel", trace(axe)), forme("reel", trace(appui)),
          ligne("contour", 30, 221, 330, 221), texte(330, 239, "plan " + refs[0] + " associé", "", "end"),
          datum(110, 221, 90, refs[0]),
          ligne("fin", 139, 80, 139, 46), ligne("fin", 219, 80, 219, 46), cote(139, 52, 219, 52), texte(157, 45, "Ø d"),
          repere([240, 52], [219, 52]), cadre(240, 41, "perpendicularite", t, refs),
          largeur([160, 110], [186, 110]), ligne("fin", 201, 110, 232, 110), texte(236, 115, t, "valeur", "start"),
        ];
      },
    },
    inclinaison: {
      hauteur: 296,
      nom: "inclinaison d'une face à 30 degrés, zone entre deux plans distants de t parallèles au plan nominal",
      dessin: (t, refs) => {
        const pente = Math.tan(30 * rad), sur = (x) => [x, 119 + (x - 144) * pente];
        const face = onde(sur(110), sur(272), 8, 2.6);
        // cote de la zone sortie du dessin, côté libre au-dessus de la pièce : les deux plans sont prolongés par des lignes
        // d'attache, la ligne de cote est perpendiculaire à eux (60° sur l'horizontale), flèches sur les lignes d'attache
        const u = [Math.cos(30 * rad), pente / Math.hypot(1, pente) * 1], n = [u[1], -u[0]];
        const debut = sur(98), loin = (d, e) => [debut[0] - d * u[0] + e * n[0], debut[1] - d * u[1] + e * n[1]];
        return [
          forme("piece", trace([[60, 215], [60, face[0][1]], ...face, [272, 215]]) + "Z"),
          bande(sur(98), sur(286), 12),
          forme("contour", trace([face[48], [272, 215], [60, 215], [60, face[0][1]], face[0]])),
          ligne("nominal", ...sur(80), ...sur(310)),
          forme("reel", trace(face)),
          ligne("fin", 36, 215, 344, 215), datum(200, 215, 90, refs[0]),
          ligne("fin", 60, face[0][1], 60, 56), datum(60, 74, 180, refs[1] || "B"),
          // angle théorique exact pris depuis A, au point où le plan nominal le coupe ; la zone n'est pas située
          forme("fin", "M244 215A66 66 0 0 1 252.8 182"), pointe(244, 215, Math.PI / 2), pointe(252.8, 182, -60 * rad),
          exacte(220, 198, "30°"),
          cadre(206, 24, "inclinaison", t, refs), repere([206, 35], [164, 35], face[8]),
          ligne("fin", ...loin(0, 12), ...loin(26, 12)), ligne("fin", ...loin(0, -12), ...loin(26, -12)),
          cote(...loin(22, -12), ...loin(22, 12)), texte(...loin(22, 12).map((v, i) => v + [10, -6][i]), t, "valeur", "start"),
        ];
      },
    },
    localisation: {
      hauteur: 280,
      nom: "localisation d'une face, zone entre deux plans distants de t centrés sur le plan nominal à la cote encadrée",
      dessin: (t, refs) => {
        const face = onde([70, 87], [250, 87], 7, 0.8), appui = onde([70, 208], [250, 208], 3, 2);
        return [
          forme("piece", trace([...face, ...[...appui].reverse()]) + "Z"),
          bande([54, 91], [266, 91], 13),
          forme("fin", trace([face[0], appui[0]])), forme("fin", trace([face[48], appui[48]])),
          ligne("nominal", 54, 91, 296, 91),
          forme("reel", trace(face)), forme("reel", trace(appui)),
          ligne("contour", 44, 211, 308, 211), texte(308, 229, "plan " + refs[0] + " associé", "", "end"),
          datum(110, 211, 90, refs[0]),
          cote(288, 91, 288, 211), exacte(288, 151, "30"),
          cadre(150, 26, "localisation", t, refs), repere([150, 37], [face[11][0], 37], face[11]),
          ligne("fin", 54, 78, 34, 78), ligne("fin", 54, 104, 34, 104), largeur([40, 78], [40, 104]),
          texte(34, 54, t, "valeur", "start"),
          texte(162, 150, "zone centrée sur le plan à 30"),
        ];
      },
    },
    coaxialite: {
      hauteur: 290,
      nom: "coaxialité de deux portées d'un arbre, zone cylindrique de diamètre t centrée sur l'axe de référence",
      dessin: (t, refs) => {
        const axe = onde([170, 146], [290, 135], 3.5, 0.2);
        return [
          forme("piece contour", "M50 90H170V190H50Z"),
          forme("piece contour", "M170 114L290 103V167L170 178Z"),
          cylindreCouche(170, 290, 140, 13),
          ligne("nominal", 36, 140, 306, 140),
          forme("reel", trace(axe)),
          texte(110, 126, "axe " + refs[0]), texte(110, 76, "portée de référence"),
          ligne("fin", 50, 90, 20, 90), ligne("fin", 50, 190, 20, 190), coteAxe(26, 90, 190, refs[0], "Ø d1"),
          ligne("fin", 290, 103, 322, 103), ligne("fin", 290, 167, 322, 167), cote(316, 103, 316, 167), texte(332, 135, "Ø d2", "", "middle", -90),
          repere([316, 58], [316, 103]), cadre(220, 36, "coaxialite", t, refs),
          largeur([236, 127], [236, 153], 16), ligne("fin", 236, 169, 236, 200), texte(236, 216, t, "valeur"),
          texte(180, 256, "tolérancé : l'axe de la seconde portée (à droite)"),
        ];
      },
    },
    symetrie: {
      hauteur: 290,
      nom: "symétrie d'un tenon, zone entre deux plans distants de t centrés sur le plan médian de référence",
      dessin: (t, refs) => {
        // surface médiane réelle, puis les deux faces du tenon à 40 de part et d'autre
        const median = onde([181, 160], [170, 80], 3, 0);
        const gauche = median.map(([x, y]) => [x - 40, y]), droite = median.map(([x, y]) => [x + 40, y]);
        return [
          forme("piece contour", trace([[60, 212], [60, 160], ...gauche, ...[...droite].reverse(), [290, 160], [290, 212]]) + "Z"),
          bande([175, 160], [175, 80], 13),
          ligne("nominal", 175, 64, 175, 226),
          forme("reel", trace(median)),
          ligne("fin", ...gauche[48], gauche[48][0], 44), ligne("fin", ...droite[48], droite[48][0], 44), cote(gauche[48][0], 50, droite[48][0], 50),
          repere([240, 50], [droite[48][0], 50]), cadre(240, 39, "symetrie", t, refs),
          largeur([162, 108], [188, 108]), ligne("fin", 203, 108, 232, 108), texte(236, 113, t, "valeur", "start"),
          ligne("fin", 60, 212, 60, 244), ligne("fin", 290, 212, 290, 244), cote(60, 236, 290, 236),
          datum(290, 236, 0, refs[0], 8),
          texte(175, 256, "plan " + refs[0] + " : médian des faces latérales"),
        ];
      },
    },
    battement: {
      hauteur: 360,
      nom: "battement radial d'une portée entre deux paliers, dans chaque section deux cercles centrés sur l'axe commun",
      dessin: (t, refs) => {
        const section = contour(160, 250, 58, (a) => 5 * Math.cos(a + 0.5) + 2.6 * Math.sin(5 * a));
        const [lettreA, lettreB] = (refs[0] || "A-B").split("-");
        return [
          forme("piece contour", "M40 66H100V110H40Z"), forme("piece contour", "M260 66H320V110H260Z"),
          forme("piece contour", "M100 48H260V128H100Z"),
          ligne("nominal", 30, 88, 330, 88),
          ligne("contour axe", 200, 40, 200, 138), texte(200, 153, "section"),
          ligne("fin", 40, 66, 18, 66), ligne("fin", 40, 110, 18, 110), coteAxe(24, 66, 110, lettreA),
          ligne("fin", 320, 66, 342, 66), ligne("fin", 320, 110, 342, 110), coteAxe(336, 66, 110, lettreB || "B", "Ø d", 349),
          cadre(118, 6, "battement", t, refs), repere([118, 17], [106, 17], [106, 48]),
          forme("piece", trace(section) + "Z"),
          couronne(160, 250, 48, 68),
          ligne("axe", 84, 250, 236, 250), ligne("axe", 160, 174, 160, 326),
          ovale("nominal", 160, 250, 58), ovale("pointe", 160, 250, 3),
          forme("reel", trace(section) + "Z"),
          comparateur(...section[0], 290, 250, 24), texte(300, 292, "comparateur"),
          largeur([126.1, 216.1], [111.9, 201.9], -20), largeur([111.9, 201.9], [126.1, 216.1]), texte(100, 188, t, "valeur", "end"),
          fleche("M128.5 327.9A84 84 0 0 1 82.1 281.5", 82.1, 281.5, 248 * rad), texte(60, 322, "rotation"),
          texte(236, 186, "axe " + refs[0], "", "start"), ligne("fin", 232, 190, 163, 247),
        ];
      },
    },
    battement_total: {
      hauteur: 280,
      nom: "battement total radial, toute la surface entre deux cylindres coaxiaux à l'axe de référence",
      dessin: (t, refs) => {
        const haut = onde([110, 110], [290, 110], 7, 1.4), bas = onde([110, 210], [290, 210], 7, 3.9);
        const ellipses = (x) => ovale("limite", x, 160, 9, 59) + ovale("limite", x, 160, 6, 41);
        return [
          forme("piece contour", "M40 135H110V185H40Z"),
          forme("piece", trace([...haut, ...[...bas].reverse()]) + "Z"),
          '<path class="zone" d="M110 101H290V119H110ZM110 201H290V219H110Z"/>',
          ligne("limite", 110, 101, 290, 101), ligne("limite", 110, 119, 290, 119), ligne("limite", 110, 201, 290, 201), ligne("limite", 110, 219, 290, 219),
          ellipses(110), ellipses(290),
          ligne("nominal", 26, 160, 346, 160), texte(200, 154, "axe " + refs[0]),
          ligne("nominal", 110, 110, 290, 110), ligne("nominal", 110, 210, 290, 210),
          forme("reel", trace(haut)), forme("reel", trace(bas)),
          forme("fin", trace([haut[0], bas[0]])), forme("fin", trace([haut[48], bas[48]])),
          ligne("fin", 40, 135, 14, 135), ligne("fin", 40, 185, 14, 185), coteAxe(20, 135, 185, refs[0]),
          cadre(22, 34, "battement_total", t, refs), repere([116, 45], [haut[10][0], 45], haut[10]),
          comparateur(...haut[27], haut[27][0], 56, 20),
          cote(180, 22, 244, 22), texte(252, 27, "déplacement", "", "start"),
          fleche("M322 138A9 23 0 1 1 320 181", 320, 181, 175 * rad), texte(328, 128, "rotation"),
          ligne("fin", 294, 201, 316, 201), ligne("fin", 294, 219, 316, 219), largeur([310, 201], [310, 219]), texte(318, 215, t, "valeur", "start"),
          texte(200, 238, "toute la surface en une fois"),
        ];
      },
    },
  };

  // Dessin d'un symbole : { hauteur, nom, contenu (éléments SVG) } ; cadreTol : [symbole, largeur t, références…].
  App.dessinTolerance = (id, cadreTol) => {
    const d = DESSINS[id];
    if (!d) return null;
    const [, t, ...refs] = cadreTol;
    return { hauteur: d.hauteur, nom: d.nom, contenu: d.dessin(t, refs).join("") + legende(d.hauteur - 12) };
  };

  // ---------- schémas de « Ajouter un défaut géométrique » : un par FAMILLE (forme, orientation, position, battement) ----------
  // Chacun montre le lien avec la cote 1D : une zone de largeur t fait varier la cote de ± t/2. Repère de 360 sur 220.

  // Pièce rectangle de x 60 à 300 ; sa face du haut suit « haut » (points) ; fond à y = 170.
  const piece1D = (haut) => forme("piece", trace([...haut, [300, 170], [60, 170]]) + "Z") + forme("contour", trace(haut)) + forme("contour", "M60 170H300");

  // Cote de la pièce à x = 30, de y = 170 (fond) à y = 90 (face), avec son étiquette tournée.
  const coteDePiece = (etiquette) => ligne("fin", 60, 170, 26, 170) + ligne("fin", 60, 90, 26, 90) + cote(30, 170, 30, 90)
    + texte(18, 130, etiquette, "", "middle", -90);

  // Largeur t de la zone, à droite de la pièce : traits de rappel, flèches et valeur.
  const largeurT = (y1, y2) => ligne("fin", 300, y1, 330, y1) + ligne("fin", 300, y2, 330, y2)
    + largeur([322, y1], [322, y2], 14) + texte(332, (y1 + y2) / 2 + 5, "t", "valeur", "start");

  const FAMILLES = {
    forme: {
      nom: "défaut de forme : la face réelle ondule dans une zone de largeur t, ce qui fait varier la cote de la pièce de plus ou moins t/2",
      dessin: () => {
        const face = onde([60, 90], [300, 90], 6.5, 0.9);
        return [
          piece1D(face),
          forme("zone", "M52 80H308V100H52Z"), ligne("limite", 52, 80, 308, 80), ligne("limite", 52, 100, 308, 100),
          ligne("nominal", 52, 90, 308, 90),
          forme("reel", trace(face)),
          texte(180, 142, "pièce"),
          coteDePiece("cote de la pièce"),
          largeurT(80, 100),
          texte(180, 30, "cette zone de largeur t fait varier"), texte(180, 48, "la cote de ± t/2", "valeur"),
          texte(180, 192, "IT effectif = IT de la pièce + t", "valeur"),
        ];
      },
    },
    orientation: {
      nom: "défaut d'orientation : la face réelle, droite mais inclinée, reste dans une zone de largeur t parallèle à la référence A, ce qui fait varier la cote depuis A de plus ou moins t/2",
      dessin: () => {
        const haut = [[60, 96], [300, 84]];
        return [
          piece1D(haut),
          bande([52, 90], [308, 90], 10), ligne("nominal", 52, 90, 308, 90),
          forme("reel", trace(haut)),
          texte(180, 142, "pièce"),
          datum(110, 170, 90, "A", 0),
          coteDePiece("cote depuis A"),
          largeurT(80, 100),
          texte(180, 30, "inclinée au plus de t sur la longueur de la face"), texte(180, 48, "la cote bouge de ± t/2", "valeur"),
        ];
      },
    },
    position: {
      nom: "défaut de position : l'axe réel reste dans une zone ronde de diamètre t centrée sur la cote encadrée, ce qui fait varier la cote de plus ou moins t/2 sur l'axe de la chaîne",
      dessin: (tl) => [
        forme("piece contour", "M50 66H290V150H50Z"),
        datum(50, 108, 180, "A"),
        ligne("fin", 50, 66, 50, 42), ligne("fin", 200, 66, 200, 42), cote(50, 50, 200, 50), exacte(125, 50, "50"),
        ligne("nominal", 150, 108, 250, 108), ligne("nominal", 200, 74, 200, 154),
        forme("reel", dOvale(207, 113, 26, 26)),
        ovale("zone", 200, 108, 12), ovale("limite", 200, 108, 12),
        ligne("reel", 202, 109, 212, 117), ligne("reel", 212, 109, 202, 117),
        ligne("fin", 212, 104, 244, 96), texte(246, 100, "zone Ø " + tl, "valeur", "start"),
        ligne("fin", 188, 120, 188, 172), ligne("fin", 212, 120, 212, 172), largeur([188, 164], [212, 164], 12),
        texte(180, 22, "cote encadrée : pas d'IT, la zone la remplace"),
        texte(200, 190, "± t/2 sur l'axe de la chaîne", "valeur"),
      ],
    },
    battement: {
      nom: "battement : un comparateur lit une variation de t pendant la rotation, soit plus ou moins t/2 sur le rayon pour le battement radial, et plus ou moins t/2 sur toute la face pour le battement axial",
      dessin: () => {
        const haut = onde([80, 80], [280, 80], 4.5, 0.7), face = onde([280, 80], [280, 160], 4.5, 1.9, 24);
        const bas = [[80, 160], [280, 160]];
        return [
          forme("piece", trace([...haut, ...[...face].slice(1), ...bas.reverse()]) + "Z"), forme("contour", "M80 80V160H280"),
          bande([80, 80], [280, 80], 9), bande([280, 80], [280, 160], 9),
          forme("reel", trace(haut)), forme("reel", trace(face)),
          ligne("nominal", 36, 120, 300, 120), texte(38, 114, "axe A", "", "start"),
          comparateur(haut[17][0], haut[17][1], haut[17][0], 36, 20),
          texte(180, 34, "radial, aiguille : t", "", "start"), texte(180, 52, "rayon ± t/2", "valeur", "start"),
          comparateur(face[5][0], face[5][1], 322, face[5][1], 20),
          texte(180, 178, "axial : sur toute la face, ± t/2", "valeur"),
          texte(180, 195, "la zone de largeur t fait varier la cote de ± t/2"),
        ];
      },
    },
  };

  // Schéma d'une famille de défaut (« forme », « orientation », « position » ou « battement ») :
  // { hauteur, nom, contenu }, ou null si la famille est inconnue. t : valeur écrite pour la largeur de zone (« t » par défaut).
  App.dessinDefaut = (famille, { t = "t" } = {}) => {
    const f = FAMILLES[famille];
    if (!f) return null;
    const tl = t === "t" ? "t" : "t = " + t;
    return { hauteur: 220, nom: f.nom, contenu: f.dessin(tl).join("") + legende(210) };
  };

  // ---------- export : SVG autonome (couleurs écrites, fond blanc, traits sombres) et image ----------

  const C = { encre: "#2A1B4A", discret: "#5E5577", alt: "#F1EEF8", zone: "#FFE8B8", limite: "#8A5A00", reel: "#C0262D", nominal: "#1E7B3C", blanc: "#FFFFFF", noir: "#000000" };
  const POLICE = "Arial, Helvetica, sans-serif";
  // mêmes règles que les « .schema … » de style.css, en couleurs du thème clair
  const TRAITS = {
    piece: { fill: C.alt, stroke: "none" },
    contour: { stroke: C.encre, "stroke-width": 1.5 },
    fin: { "stroke-width": 0.8 },
    axe: { "stroke-width": 0.8, "stroke-dasharray": "12 3 2 3" },
    zone: { fill: C.zone, "fill-opacity": 0.85, stroke: "none" },
    limite: { stroke: C.limite, "stroke-width": 1.2, "stroke-dasharray": "5 3" },
    pointe: { fill: C.encre, stroke: "none" },
    cadre: { fill: C.blanc, stroke: C.noir, "stroke-width": 1.3 },
    reel: { stroke: C.reel, "stroke-width": 2 },
    nominal: { stroke: C.nominal, "stroke-width": 1.3, "stroke-dasharray": "9 3 2 3" },
    valeur: { fill: C.limite, "font-weight": "bold" },
  };

  function habiller(el) {
    const a = el.localName === "text" ? { fill: C.encre, stroke: "none", "font-size": 13 }
      : ["path", "rect", "circle"].includes(el.localName) ? { fill: "none", stroke: C.encre, "stroke-linejoin": "round" } : {};
    for (const nom of el.classList) Object.assign(a, TRAITS[nom]);
    if (el.classList.contains("piece") && el.classList.contains("contour")) a.fill = C.alt;
    if (el.parentElement?.classList.contains("symbole-iso")) {
      Object.assign(a, { "stroke-width": 1.6, "stroke-linecap": "round" });
      if (el.classList.contains("plein")) Object.assign(a, { fill: C.encre, "stroke-width": 1 });
    }
    for (const [cle, valeur] of Object.entries(a)) el.setAttribute(cle, valeur);
  }

  // Coupe un texte en lignes d'au plus « large » ; la première commence après « retrait ».
  function couper(mots, large, retrait, mesure) {
    const lignes = [""];
    for (const mot of mots.split(" ")) {
      const i = lignes.length - 1, essai = lignes[i] ? `${lignes[i]} ${mot}` : mot;
      if (lignes[i] && mesure(essai) > large - (i ? 0 : retrait)) lignes.push(mot);
      else lignes[i] = essai;
    }
    return lignes;
  }

  // SVG complet : titre, sous-titre, dessin, puis les lignes [libellé, texte] coupées à la largeur.
  App.svgTolerance = ({ titre, sousTitre, dessin, lignes }) => {
    const toile = document.createElement("canvas").getContext("2d");
    const mesure = (police) => (t) => { toile.font = police; return toile.measureText(t).width; };
    const ecrit = (x, y, contenu, taille, couleur, autres = "") =>
      `<text x="${x}" y="${r1(y)}" font-size="${taille}" fill="${couleur}"${autres}>${contenu}</text>`;
    const texteSimple = mesure(`11.5px ${POLICE}`), gras = mesure(`bold 11.5px ${POLICE}`);
    let y = 18;
    const blocs = [ecrit(10, y, echapper(titre), 15, C.encre, ' font-weight="bold"')];
    for (const l of couper(sousTitre, 336, 0, texteSimple)) blocs.push(ecrit(10, (y += 16), echapper(l), 11.5, C.discret));
    const doc = new DOMParser().parseFromString(`<svg xmlns="http://www.w3.org/2000/svg">${dessin.contenu}</svg>`, "image/svg+xml");
    for (const el of doc.documentElement.querySelectorAll("*")) habiller(el);
    for (const el of doc.documentElement.querySelectorAll("[class]")) el.removeAttribute("class");
    const serie = new XMLSerializer();
    const corps = [...doc.documentElement.childNodes].map((n) => serie.serializeToString(n)).join("").replaceAll(' xmlns="http://www.w3.org/2000/svg"', "");
    blocs.push(`<g transform="translate(0 ${y + 8})">${corps}</g>`);
    y += 8 + dessin.hauteur + 6;
    for (const [libelle, valeur] of lignes) {
      const tete = libelle + " : ";
      couper(valeur, 336, gras(tete), texteSimple).forEach((l, i) => {
        y += 15;
        blocs.push(ecrit(10, y, (i ? "" : `<tspan font-weight="bold">${echapper(tete)}</tspan>`) + echapper(l), 11.5, C.encre, ' xml:space="preserve"'));
      });
      y += 3;
    }
    const h = Math.ceil(y + 10);
    return `<svg xmlns="http://www.w3.org/2000/svg" width="720" height="${2 * h}" viewBox="0 0 360 ${h}" font-family="${POLICE}">`
      + `<rect width="360" height="${h}" fill="${C.blanc}"/>${blocs.join("")}</svg>`;
  };

  // Image PNG (trois points par unité du repère) tirée du SVG autonome.
  async function enPng(svg) {
    const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml;charset=utf-8" }));
    try {
      const image = Object.assign(new Image(), { src: url });
      await image.decode();
      const toile = Object.assign(document.createElement("canvas"), { width: image.naturalWidth * 1.5, height: image.naturalHeight * 1.5 });
      toile.getContext("2d").drawImage(image, 0, 0, toile.width, toile.height);
      return await new Promise((ok, ko) => toile.toBlob((b) => (b ? ok(b) : ko(new Error("image"))), "image/png"));
    } finally { URL.revokeObjectURL(url); }
  }

  // Presse-papiers : SVG et PNG si le navigateur accepte le SVG, PNG seul sinon ; à défaut le PNG est téléchargé.
  // Rend « copie », « telechargee » ou « echec », comme App.copierImage (retour : App.retourImage).
  App.copierDessin = async (svg, nom) => {
    const png = enPng(svg);
    png.catch(() => {}); // l'erreur est traitée plus bas
    if (window.ClipboardItem && navigator.clipboard?.write) {
      const essais = [{ "image/png": png }];
      if (ClipboardItem.supports?.("image/svg+xml")) essais.unshift({ "image/svg+xml": new Blob([svg], { type: "image/svg+xml" }), "image/png": png });
      for (const types of essais) {
        try { await navigator.clipboard.write([new ClipboardItem(types)]); return "copie"; } catch (e) { /* essai suivant */ }
      }
    }
    try {
      App.telecharger(nom, await png, "image/png");
      return "telechargee";
    } catch (e) { return "echec"; }
  };
})();
