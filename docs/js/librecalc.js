"use strict";
// Mode « Libre » : logique pure (sans page) du dessin de maillons à la souris sur un plan.
// Points en PIXELS DE L'IMAGE, y vers le bas. En mm, y est retourné vers le haut : v = ((x2-x1)·s, -(y2-y1)·s).
// Se teste sous Node (module.exports) et s'utilise dans le navigateur (App.libreCalc).

(() => {
  const RAD = Math.PI / 180;
  const ECHELLE_MIN_PX = 10; // distance minimale entre les deux points d'étalonnage
  const ECHELLE_SURE_PX = 200; // en dessous, l'étalonnage est accepté mais sa précision est annoncée
  const arrondi1 = (x) => Math.round(x * 10) / 10;
  const propre = (x) => (Math.abs(x) < 1e-9 ? 0 : x); // évite -0 et les poussières de calcul
  const fini = (x) => typeof x === "number" && Number.isFinite(x);
  const point = (p) => Array.isArray(p) && p.length >= 2 && fini(p[0]) && fini(p[1]);

  // ---------- échelle et axe ----------

  // Échelle en mm par pixel d'après deux points du plan et la longueur réelle qui les sépare.
  function etalonner(p1, p2, mm) {
    if (!point(p1) || !point(p2)) throw new Error("Étalonnage impossible : points invalides.");
    if (!fini(mm) || mm <= 0) throw new Error("Étalonnage impossible : la longueur réelle doit être un nombre positif (mm).");
    const d = Math.hypot(p2[0] - p1[0], p2[1] - p1[1]);
    if (d < ECHELLE_MIN_PX) throw new Error("Étalonnage impossible : les deux points sont trop proches (moins de 10 px).");
    return mm / d;
  }

  // Avertissement d'un étalonnage trop court ('' à partir de 200 px) : erreur sur les cotes pour 1 px d'erreur.
  function avertissementEtalonnage(p1, p2) {
    if (!point(p1) || !point(p2)) return "";
    const d = Math.hypot(p2[0] - p1[0], p2[1] - p1[1]);
    if (d < ECHELLE_MIN_PX || d >= ECHELLE_SURE_PX) return "";
    const erreur = String(arrondi1(100 / d)).replace(".", ",");
    return `Étalonnage sur ${Math.floor(d)} px seulement : 1 px d'erreur = ${erreur} % sur les cotes. Prenez deux points plus éloignés (200 px ou plus).`;
  }

  // Avertissement d'un jeu (p1 → p2) vertical ou oblique par rapport à l'axe choisi ('' à moins de 5°).
  function avertissementJeu(axe, p1, p2) {
    if (!point(p1) || !point(p2)) return "";
    const vx = Math.abs(p2[0] - p1[0]), vy = Math.abs(p2[1] - p1[1]);
    if (Math.hypot(vx, vy) < 1e-9) return "";
    const v = axe === "v";
    const ecart = Math.round(Math.atan2(v ? vx : vy, v ? vy : vx) / RAD);
    if (ecart < 5) return "";
    const nom = v ? "vertical" : "horizontal", autre = v ? "horizontale" : "verticale";
    if (ecart >= 80) return `Le jeu est ${v ? "horizontal" : "vertical"} alors que l'axe est ${nom} : chaîne ${autre} ?`;
    if (ecart > 45) return `Le jeu est oblique (${ecart}° de l'axe ${nom}) : chaîne ${autre} ?`;
    return `Le jeu est oblique (${ecart}° de l'axe ${nom}) : les cotes sont calculées sur l'axe, pas dans la direction du jeu.`;
  }

  // Sens de la chaîne (vecteur unitaire, y vers le haut) : « h » (1,0), « v » (0,1) ; inversé si le jeu pointe à contre-sens.
  function orienterAxe(axe, p1Jeu, p2Jeu, s) {
    const u = axe === "v" ? [0, 1] : [1, 0];
    if (!point(p1Jeu) || !point(p2Jeu)) return u;
    const k = fini(s) && s > 0 ? s : 1;
    const vx = (p2Jeu[0] - p1Jeu[0]) * k, vy = -(p2Jeu[1] - p1Jeu[1]) * k;
    return vx * u[0] + vy * u[1] < 0 ? [propre(-u[0]), propre(-u[1])] : u;
  }

  // ---------- flèche → maillon ----------

  // Arrondi d'une cote en mm au pas donné (0,1 par défaut ; 0,5 ; 1). Pas absent, nul ou négatif : aucun arrondi (poussières de calcul retirées).
  function arrondirCote(x, pas) {
    if (!fini(x)) return x;
    if (pas === undefined) pas = 0.1;
    if (!fini(pas) || pas <= 0) return propre(Math.round(x * 1e6) / 1e6);
    return propre(Math.round(Math.round(x / pas) * pas * 1e6) / 1e6);
  }

  // Un maillon d'après sa flèche (p1 → p2 en pixels), l'échelle s (mm/px, ou null) et le sens u de l'axe.
  // Convention : δ = atan2(v×u, v·u), v×u = vx·uy − vy·ux. Sens « + » si la projection sur l'axe est positive.
  // options : { arrondi } pas d'arrondi de la cote en mm (0,1 par défaut ; null : aucun) ;
  //           { parallele } vrai : la cote est la PROJECTION de la flèche sur l'axe et l'angle vaut 0 (cotes parallèles à l'axe).
  function maillonDeFleche(p1, p2, s, u, options) {
    const o = options || {};
    const pas = o.arrondi === undefined ? 0.1 : o.arrondi;
    const k = fini(s) && s > 0 ? s : 1;
    const sansEchelle = !(fini(s) && s > 0);
    const axe = Array.isArray(u) && fini(u[0]) && fini(u[1]) ? u : [1, 0];
    const vx = (p2[0] - p1[0]) * k, vy = -(p2[1] - p1[1]) * k;
    const longueur = Math.hypot(vx, vy);
    const base = { longueurMm: sansEchelle ? null : longueur, cote: sansEchelle ? null : arrondirCote(longueur, pas) };
    if (longueur === 0) return { ...base, sens: "+", angle: 0, compte: false, avertissement: "ne compte pas : flèche de longueur nulle" };

    let delta = Math.atan2(vx * axe[1] - vy * axe[0], vx * axe[0] + vy * axe[1]) / RAD;
    const projection = longueur * Math.cos(delta * RAD);
    const sens = projection > 0 ? "+" : "-";
    if (Math.abs(delta) > 90) delta -= 180 * Math.sign(delta); // angle ramené dans [−90 ; 90]
    let angle = arrondi1(delta);
    if (Math.abs(angle) < 0.5) angle = 0;
    angle = propre(angle);

    // Perpendiculaire (90° pile, ou arrondi à 90,0) : la flèche ne compte pas et devient une « liaison » ;
    // l'angle renvoyé est alors 0, jamais ±90 (la saisie de la page refuse tout angle hors ]−90 ; 90[).
    if (Math.abs(angle) >= 89.5) return { ...base, sens, angle: 0, compte: false, avertissement: "ne compte pas : perpendiculaire à l'axe (liaison)" };
    const avertissement = Math.abs(angle) >= 80 ? "presque perpendiculaire : peu d'influence" : "";
    if (o.parallele) { // cote parallèle à l'axe : la projection devient la cote, aucun angle n'est écrit
      const proj = Math.abs(projection);
      return { ...base, longueurMm: sansEchelle ? null : proj, cote: sansEchelle ? null : arrondirCote(proj, pas), sens, angle: 0, angleDessin: angle, compte: true, avertissement };
    }
    return { ...base, sens, angle, compte: true, avertissement };
  }

  // Même calcul, avec une cote parallèle à l'axe (projection de la flèche) et un angle nul.
  const maillonDeFlecheParallele = (p1, p2, s, u, options) => maillonDeFleche(p1, p2, s, u, { ...(options || {}), parallele: true });

  // Sens à écrire dans le tableau : le signe de la projection de la flèche, inversé si la boucle la parcourt à l'envers
  // (resultatBoucle : résultat de boucle() ; indice : rang de la flèche dans la liste donnée à boucle()).
  function sensEffectif(sens, indice, resultatBoucle) {
    const plus = sens !== "-";
    const envers = !!(resultatBoucle && Array.isArray(resultatBoucle.alEnvers) && resultatBoucle.alEnvers.includes(indice));
    return plus !== envers ? "+" : "-";
  }

  // ---------- cote pilotante (édition d'une cote sur le plan) ----------

  // Nouveau point d'arrivée (pixels image) pour que la flèche depart → arrivee mesure valeurMm (mm), dans la même direction.
  // parallele : la cote est la projection sur l'axe u ; elle devient valeurMm (signe conservé) et la composante perpendiculaire reste la même.
  // Sinon : la longueur devient valeurMm. null : échelle absente, valeur ≤ 0 ou non finie, points invalides.
  function pointPourCote(depart, arrivee, s, u, valeurMm, parallele) {
    if (!point(depart) || !point(arrivee)) return null;
    if (!(fini(s) && s > 0)) return null;
    if (!fini(valeurMm) || valeurMm <= 0) return null;
    const axe = Array.isArray(u) && fini(u[0]) && fini(u[1]) ? u : [1, 0];
    const vx = (arrivee[0] - depart[0]) * s, vy = -(arrivee[1] - depart[1]) * s;
    let nx, ny;
    if (parallele) {
      const proj = vx * axe[0] + vy * axe[1];
      const signe = proj < 0 ? -1 : 1;
      nx = vx - proj * axe[0] + signe * valeurMm * axe[0];
      ny = vy - proj * axe[1] + signe * valeurMm * axe[1];
    } else {
      const longueur = Math.hypot(vx, vy);
      const d = longueur > 0 ? [vx / longueur, vy / longueur] : axe;
      nx = d[0] * valeurMm; ny = d[1] * valeurMm;
    }
    return [propre(depart[0] + nx / s), propre(depart[1] - ny / s)];
  }

  // ---------- longueur saisie au clavier pendant le tracé ----------

  // Arrivée (pixels image) d'une flèche partie de `depart`, dans la direction de `visee`, dont la cote vaut longueurMm (mm).
  // parallele : la cote est la projection sur l'axe u, la flèche est donc plus longue qu'elle ; perpendiculaire à l'axe (liaison), longueurMm
  // reste sa longueur. null : échelle absente, longueur ≤ 0 ou non finie, points invalides, aucune direction (visée sur le départ).
  function pointALongueur(depart, visee, s, u, longueurMm, parallele) {
    if (!point(depart) || !point(visee)) return null;
    if (!(fini(s) && s > 0) || !fini(longueurMm) || longueurMm <= 0) return null;
    const dx = visee[0] - depart[0], dy = visee[1] - depart[1], n = Math.hypot(dx, dy);
    if (!(n > 1e-9)) return null;
    let d = longueurMm / s;
    if (parallele) {
      const axe = Array.isArray(u) && fini(u[0]) && fini(u[1]) ? u : [1, 0];
      const cos = Math.abs(dx * axe[0] - dy * axe[1]) / n;
      if (cos >= 0.01) d /= cos; // en dessous (plus de 89,4°) : liaison, pas de projection à viser
    }
    return [propre(depart[0] + (dx / n) * d), propre(depart[1] + (dy / n) * d)];
  }

  // ---------- sélection au rectangle ----------

  // Ce qui est entièrement dans le rectangle de coins a et b (pixels image, bords compris) : identifiants des points, rangs des flèches
  // dont les deux bouts sont dedans, et le jeu (booléen) s'il l'est aussi.
  function elementsDansRectangle(points, fleches, jeu, a, b) {
    if (!point(a) || !point(b)) return { points: [], fleches: [], jeu: false };
    const x1 = Math.min(a[0], b[0]), x2 = Math.max(a[0], b[0]), y1 = Math.min(a[1], b[1]), y2 = Math.max(a[1], b[1]);
    const ids = (Array.isArray(points) ? points : []).filter((p) => p && p.x >= x1 && p.x <= x2 && p.y >= y1 && p.y <= y2).map((p) => p.id);
    const dedans = new Set(ids);
    const tient = (f) => !!f && dedans.has(f.de) && dedans.has(f.vers);
    const rangs = [];
    (Array.isArray(fleches) ? fleches : []).forEach((f, i) => { if (tient(f)) rangs.push(i); });
    return { points: ids, fleches: rangs, jeu: tient(jeu) };
  }

  // Dessin d'une cote de dessin technique pour la flèche p1 → p2 (pixels image, y vers le bas) : ligne de cote décalée de `decalage`
  // (du côté « haut » de l'écran ; à gauche pour une flèche verticale), traits de rappel de p1 et p2 (à `ecart` du point, jusqu'à
  // `depassement` au-delà de la ligne de cote) et, si options.boite = [largeur, hauteur], centre de la zone de valeur posée au-dessus de la ligne.
  // options : { ecart, depassement, boite, espace }. null si les points sont confondus ou invalides.
  function geometrieCote(p1, p2, decalage, options) {
    if (!point(p1) || !point(p2)) return null;
    const o = options || {};
    const dx = p2[0] - p1[0], dy = p2[1] - p1[1], longueur = Math.hypot(dx, dy);
    if (longueur < 1e-9) return null;
    const ux = dx / longueur, uy = dy / longueur;
    let nx = -uy, ny = ux; // normale ; orientée vers le haut de l'écran (à gauche si la flèche est verticale)
    if (ny > 1e-9 || (Math.abs(ny) <= 1e-9 && nx > 0)) { nx = -nx; ny = -ny; }
    nx = propre(nx); ny = propre(ny);
    const d = fini(decalage) ? decalage : 0, sg = d < 0 ? -1 : 1;
    const ecart = fini(o.ecart) ? o.ecart : 0, depassement = fini(o.depassement) ? o.depassement : 0;
    const au = (p, t) => [p[0] + nx * t, p[1] + ny * t];
    const a = au(p1, d), b = au(p2, d), m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const rappel = (p) => { const de = au(p, sg * ecart), vers = au(p, d + sg * depassement); return [de[0], de[1], vers[0], vers[1]]; };
    let texte = null;
    if (Array.isArray(o.boite) && fini(o.boite[0]) && fini(o.boite[1])) {
      const espace = fini(o.espace) ? o.espace : 2;
      const decal = Math.abs(nx) * o.boite[0] / 2 + Math.abs(ny) * o.boite[1] / 2 + espace;
      texte = [m[0] + nx * decal, m[1] + ny * decal];
    }
    return { longueur, u: [ux, uy], n: [nx, ny], ligne: [a[0], a[1], b[0], b[1]], rappels: [rappel(p1), rappel(p2)], milieu: m, texte };
  }

  // Cote parallèle à l'axe de la chaîne (axe : y vers le haut) pour une flèche p1 → p2 qui peut être oblique : traits de rappel perpendiculaires
  // à l'axe, ligne de cote parallèle à l'axe posée au-delà du plus avancé des deux points. Elle porte donc la projection, comme la valeur écrite.
  // Même sortie que geometrieCote (longueur : projection en pixels). null si la projection est nulle ou les points invalides.
  function geometrieCoteAxe(p1, p2, axe, decalage, options) {
    if (!point(p1) || !point(p2)) return null;
    const o = options || {};
    const u = Array.isArray(axe) && fini(axe[0]) && fini(axe[1]) && Math.hypot(axe[0], axe[1]) > 0 ? axe : [1, 0];
    const k = Math.hypot(u[0], u[1]);
    let ex = u[0] / k, ey = -u[1] / k; // direction de l'axe, repère image
    const t = (p2[0] - p1[0]) * ex + (p2[1] - p1[1]) * ey;
    if (Math.abs(t) < 1e-9) return null;
    if (t < 0) { ex = -ex; ey = -ey; } // ligne orientée de p1 vers p2
    let nx = -ey, ny = ex; // normale ; orientée vers le haut de l'écran (à gauche si l'axe est vertical)
    if (ny > 1e-9 || (Math.abs(ny) <= 1e-9 && nx > 0)) { nx = -nx; ny = -ny; }
    nx = propre(nx); ny = propre(ny);
    const d = fini(decalage) ? decalage : 0, sg = d < 0 ? -1 : 1;
    const ecart = fini(o.ecart) ? o.ecart : 0, depassement = fini(o.depassement) ? o.depassement : 0;
    const s1 = p1[0] * nx + p1[1] * ny, s2 = p2[0] * nx + p2[1] * ny;
    const base = sg > 0 ? Math.max(s1, s2) : Math.min(s1, s2);
    const h1 = base - s1 + d, h2 = base - s2 + d; // distance de chaque point à la ligne de cote, le long de la normale
    const au = (p, h) => [p[0] + nx * h, p[1] + ny * h];
    const a = au(p1, h1), b = au(p2, h2), m = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const rappel = (p, h) => { const de = au(p, sg * ecart), vers = au(p, h + sg * depassement); return [de[0], de[1], vers[0], vers[1]]; };
    let texte = null;
    if (Array.isArray(o.boite) && fini(o.boite[0]) && fini(o.boite[1])) {
      const espace = fini(o.espace) ? o.espace : 2;
      const decal = Math.abs(nx) * o.boite[0] / 2 + Math.abs(ny) * o.boite[1] / 2 + espace;
      texte = [m[0] + nx * decal, m[1] + ny * decal];
    }
    return { longueur: Math.abs(t), u: [propre(ex), propre(ey)], n: [nx, ny], ligne: [a[0], a[1], b[0], b[1]], rappels: [rappel(p1, h1), rappel(p2, h2)], milieu: m, texte };
  }

  // Points qui suivent l'arrivée de la flèche n° indice quand sa cote ou son angle change : ceux qu'on atteint depuis cette arrivée par les
  // autres flèches (liaisons comprises ; le jeu n'en est pas une), dans l'ordre du parcours. boucle vrai : le départ est atteint aussi (une autre
  // suite de flèches relie les deux bouts) ; seule l'arrivée bouge alors, et une flèche voisine absorbe le changement.
  function pointsEntraines(fleches, indice) {
    const liste = Array.isArray(fleches) ? fleches : [];
    const f = liste[indice];
    if (!f || f.de === f.vers) return { ids: [], boucle: false };
    const voisins = new Map();
    const lier = (a, b) => { if (!voisins.has(a)) voisins.set(a, []); voisins.get(a).push(b); };
    liste.forEach((g, i) => { if (i !== indice && g && g.de !== g.vers) { lier(g.de, g.vers); lier(g.vers, g.de); } });
    const vus = new Set([f.vers]), file = [f.vers];
    for (let t = 0; t < file.length; t++) for (const v of voisins.get(file[t]) || []) if (!vus.has(v)) { vus.add(v); file.push(v); }
    return vus.has(f.de) ? { ids: [f.vers], boucle: true } : { ids: file, boucle: false };
  }

  // Le tableau et le dessin donnent-ils le même jeu ? termes : lignes du tableau { sens, cote (mm), angle (°) } ; les cotes vides ne comptent
  // pas. jeuMm : jeu dessiné, projeté sur l'axe ; tol : écart toléré par cote (arrondi) ; hors : flèches hors boucle qui ont une ligne.
  // '' s'ils sont d'accord ou si le jeu dessiné est inconnu (plan non étalonné).
  const texteMm = (x) => String(propre(Math.round(x * 1000) / 1000)).replace(".", ",");
  function avertissementSomme(termes, jeuMm, tol, hors) {
    if (!fini(jeuMm) || !Array.isArray(termes)) return "";
    const t0 = fini(tol) && tol > 0 ? tol : 0;
    let somme = 0, marge = t0, n = 0;
    for (const t of termes) {
      if (!t || !fini(t.cote) || t.cote <= 0) continue;
      const a = fini(t.angle) ? t.angle * RAD : 0;
      somme += (t.sens === "-" ? -1 : 1) * t.cote * Math.cos(a);
      marge += t0 + Math.abs(t.cote * Math.sin(a)) * 0.05 * RAD; // angle écrit au dixième de degré
      n++;
    }
    if (!n || Math.abs(somme - jeuMm) <= marge) return "";
    const h = fini(hors) && hors > 0 ? Math.floor(hors) : 0;
    return `Le tableau donne un jeu de ${texteMm(somme)} mm, le dessin ${texteMm(jeuMm)} mm : `
      + (h ? `${h} flèche(s) hors boucle comptent dans le tableau ; supprimez-les, ou retirez-les du tableau, si elles ne font pas partie de la chaîne.`
        : "une cote ou une ligne du tableau ne correspond pas au dessin (cote retapée, maillon sans flèche ?).");
  }

  // ---------- cote d'angle (arc entre l'axe de la chaîne et la flèche) ----------

  // Direction de la flèche dep → fin par rapport à l'axe u : longueur en pixels, sens (+1 / -1) et angle ramené dans ]−90 ; 90[ (même convention que maillonDeFleche).
  function directionAngle(dep, fin, axe) {
    if (!point(dep) || !point(fin)) return null;
    const u = Array.isArray(axe) && fini(axe[0]) && fini(axe[1]) && Math.hypot(axe[0], axe[1]) > 0 ? axe : [1, 0];
    const n = Math.hypot(u[0], u[1]), ux = u[0] / n, uy = u[1] / n;
    const vx = fin[0] - dep[0], vy = -(fin[1] - dep[1]), longueur = Math.hypot(vx, vy);
    if (longueur < 1e-9) return null;
    const delta = Math.atan2(vx * uy - vy * ux, vx * ux + vy * uy) / RAD;
    const sens = vx * ux + vy * uy < 0 ? -1 : 1;
    return { ux, uy, vx, vy, longueur, sens, angle: delta - (Math.abs(delta) > 90 ? 180 * Math.sign(delta) : 0) };
  }

  // Nouveau point d'arrivée (pixels image) pour que la flèche dep → fin fasse angleDeg avec l'axe, en pivotant autour de dep :
  // la longueur en pixels (donc la longueur réelle) et le sens (+ / −) sont conservés. null si angle hors ]−90 ; 90[, flèche nulle ou points invalides.
  function pointApresAngle(dep, fin, angleDeg, axe) {
    if (!fini(angleDeg) || Math.abs(angleDeg) >= 90) return null;
    const d = directionAngle(dep, fin, axe);
    if (!d) return null;
    const t = -angleDeg * RAD, c = Math.cos(t), s = Math.sin(t);
    const dx = d.sens * (d.ux * c - d.uy * s), dy = d.sens * (d.ux * s + d.uy * c);
    return [propre(dep[0] + dx * d.longueur), propre(dep[1] - dy * d.longueur)];
  }

  // Dessin de la cote d'angle (pixels image, y vers le bas) : demi-droite parallèle à l'axe partant de dep, vers le côté de la flèche, et
  // arc de rayon `rayon` jusqu'à la flèche. options : { ecartTexte } distance de l'étiquette au-delà de l'arc, { prolongement } dépassement de la demi-droite.
  // sweep : drapeau « sweep » du A de SVG. null si l'angle arrondi est nul (< 0,5°), si la flèche est nulle ou si le rayon est invalide.
  function geometrieAngle(dep, fin, axe, rayon, options) {
    const o = options || {};
    const d = directionAngle(dep, fin, axe);
    if (!d || !fini(rayon) || rayon <= 0 || Math.abs(d.angle) < 0.5) return null;
    const ax = d.sens * d.ux, ay = -d.sens * d.uy; // direction de la demi-droite, en repère image
    const bx = d.vx / d.longueur, by = -d.vy / d.longueur; // direction de la flèche, en repère image
    const au = (x, y, t) => [dep[0] + x * t, dep[1] + y * t];
    const bn = Math.hypot(ax + bx, ay + by) || 1, mx = (ax + bx) / bn, my = (ay + by) / bn;
    const prol = fini(o.prolongement) ? o.prolongement : rayon * 0.15, ecart = fini(o.ecartTexte) ? o.ecartTexte : rayon * 0.4;
    const fin2 = au(ax, ay, rayon + prol);
    return {
      angle: d.angle, rayon, sweep: ax * by - ay * bx > 0 ? 1 : 0,
      debut: au(ax, ay, rayon), fin: au(bx, by, rayon),
      demiDroite: [dep[0], dep[1], fin2[0], fin2[1]], texte: au(mx, my, rayon + ecart),
    };
  }

  // ---------- aimantation ----------

  // Position du curseur après aimantation. Seuils en pixels ÉCRAN (divisés par le zoom pour passer en pixels image).
  function aimanter(curseur, depart, points, options) {
    const o = options || {};
    const cx = curseur[0], cy = curseur[1];
    const zoom = fini(o.zoom) && o.zoom > 0 ? o.zoom : 1;
    const sPoint = (fini(o.seuilPoint) ? o.seuilPoint : 10) / zoom;
    const sAlign = (fini(o.seuilAlignement) ? o.seuilAlignement : 6) / zoom;
    const sAngle = fini(o.seuilAngle) ? o.seuilAngle : 5;
    const liste = Array.isArray(points) ? points.filter((p) => p && fini(p.x) && fini(p.y)) : [];
    const surPoint = (x, y) => { // point existant le plus proche, dans le seuil
      let meilleur = null, dMin = Infinity;
      for (const p of liste) {
        const d = Math.hypot(p.x - x, p.y - y);
        if (d <= sPoint && d < dMin) { dMin = d; meilleur = p; }
      }
      return meilleur ? { x: meilleur.x, y: meilleur.y, cible: { type: "point", id: meilleur.id } } : null;
    };

    // Contrainte à l'axe (Maj) : le curseur est projeté sur la droite de direction o.axe passant par le point de départ.
    // Les points existants restent accrocheurs (sous le curseur ou sous sa projection) : pas de point doublon.
    if (Array.isArray(o.axe) && fini(o.axe[0]) && fini(o.axe[1]) && Array.isArray(depart) && point(depart)) {
      const n = Math.hypot(o.axe[0], o.axe[1]);
      if (n > 0) {
        const ux = o.axe[0] / n, uy = o.axe[1] / n;
        const t = (cx - depart[0]) * ux + (cy - depart[1]) * uy;
        const x = depart[0] + propre(t * ux), y = depart[1] + propre(t * uy);
        const pris = surPoint(cx, cy) || surPoint(x, y);
        if (pris) return pris;
        const angle = ((Math.atan2(-(y - depart[1]), x - depart[0]) / RAD) % 360 + 360) % 360;
        return { x, y, cible: t === 0 ? null : { type: "angle", angle: propre(angle) } };
      }
    }

    // 1) point existant (même avec Maj)
    const pris = surPoint(cx, cy);
    if (pris) return pris;
    if (o.desactive) return { x: cx, y: cy, cible: null };

    // 2) angle par rapport au point de départ (longueur conservée) ; angle mesuré y vers le haut, de 0 à 360
    let angle = null, longueur = 0;
    if (Array.isArray(depart) && point(depart)) {
      const dx = cx - depart[0], dy = -(cy - depart[1]);
      longueur = Math.hypot(dx, dy);
      if (longueur > 0) {
        const brut = ((Math.atan2(dy, dx) / RAD) % 360 + 360) % 360;
        const droit = Math.round(brut / 90) * 90;
        if (Math.abs(brut - droit) <= sAngle) angle = droit;
        else if (o.pas15) angle = Math.round(brut / 15) * 15;
        if (angle !== null) angle = ((angle % 360) + 360) % 360;
      }
    }

    // 3) angle retenu : on va à l'intersection avec un alignement proche, sans jamais quitter la direction
    if (angle !== null) {
      const c = Math.cos(angle * RAD), s = Math.sin(angle * RAD);
      const t0 = (cx - depart[0]) * c - (cy - depart[1]) * s;
      let croise = null, eMin = Infinity;
      for (const p of liste) {
        for (const axe of ["x", "y"]) {
          const comp = axe === "x" ? c : -s; // composante de la direction, repère image
          if (Math.abs(p[axe] - (axe === "x" ? cx : cy)) > sAlign || Math.abs(comp) < 1e-9) continue;
          const t = (p[axe] - depart[axe === "x" ? 0 : 1]) / comp;
          const e = Math.abs(t - t0);
          if (t <= 0 || e > 2 * sAlign || e >= eMin) continue;
          eMin = e;
          croise = {
            x: axe === "x" ? p.x : depart[0] + propre(t * c),
            y: axe === "y" ? p.y : depart[1] - propre(t * s),
            cible: { type: "alignement", axe, id: p.id },
          };
        }
      }
      return croise || { x: depart[0] + propre(longueur * c), y: depart[1] - propre(longueur * s), cible: { type: "angle", angle } };
    }

    // 4) sans angle : alignement horizontal ou vertical avec un point existant
    let align = null, dMin = Infinity;
    for (const p of liste) {
      const dx = Math.abs(p.x - cx), dy = Math.abs(p.y - cy);
      if (dx <= sAlign && dx < dMin) { dMin = dx; align = { x: p.x, y: cy, cible: { type: "alignement", axe: "x", id: p.id } }; }
      if (dy <= sAlign && dy < dMin) { dMin = dy; align = { x: cx, y: p.y, cible: { type: "alignement", axe: "y", id: p.id } }; }
    }
    return align || { x: cx, y: cy, cible: null };
  }

  // ---------- boucle de cotes ----------

  // Les flèches (de → vers, ids de points) forment-elles un chemin du début du jeu à sa fin ?
  // Chemin le plus court trouvé en largeur sur le graphe non orienté. Si la boucle est ouverte, « ouvertAu » est le point
  // atteignable le plus éloigné du début du jeu (là où la chaîne s'arrête), et le chemin sert jusqu'à ce point.
  function boucle(points, fleches, jeu) {
    const liste = Array.isArray(fleches) ? fleches : [];
    const tous = (arr) => arr.map((_, i) => i);
    if (!jeu || jeu.de === undefined || jeu.de === null) return { ferme: false, ouvertAu: null, horsBoucle: tous(liste), alEnvers: [] };

    const adjacence = new Map(); // id → [{ voisin, i }]
    const ajouter = (a, b, i) => { if (!adjacence.has(a)) adjacence.set(a, []); adjacence.get(a).push({ voisin: b, i }); };
    liste.forEach((f, i) => {
      if (!f || f.de === f.vers) return;
      ajouter(f.de, f.vers, i);
      ajouter(f.vers, f.de, i);
    });

    // largeur d'abord depuis jeu.de
    const parent = new Map([[jeu.de, null]]); // id → { de, i } (point précédent et flèche empruntée)
    const distance = new Map([[jeu.de, 0]]);
    const file = [jeu.de];
    for (let t = 0; t < file.length; t++) {
      const a = file[t];
      for (const { voisin, i } of adjacence.get(a) || []) {
        if (distance.has(voisin)) continue;
        distance.set(voisin, distance.get(a) + 1);
        parent.set(voisin, { de: a, i });
        file.push(voisin);
      }
    }

    const ferme = jeu.vers !== jeu.de && distance.has(jeu.vers);
    let bout = jeu.de;
    if (ferme) bout = jeu.vers;
    else {
      const pos = new Map((Array.isArray(points) ? points : []).filter((p) => p && fini(p.x) && fini(p.y)).map((p) => [p.id, p]));
      const cible = pos.get(jeu.vers);
      const proche = (id) => { const p = pos.get(id); return cible && p ? Math.hypot(p.x - cible.x, p.y - cible.y) : 0; };
      let dMax = -1;
      for (const [id, d] of distance) {
        if (d > dMax || (d === dMax && proche(id) < proche(bout))) { dMax = d; bout = id; }
      }
    }

    const surChemin = new Set(), alEnvers = [];
    for (let id = bout; parent.get(id); id = parent.get(id).de) {
      const { de: avant, i } = parent.get(id);
      surChemin.add(i);
      const f = liste[i]; // parcours avant → id : à l'envers si la flèche part de id et arrive à avant
      if (f.de === id && f.vers === avant) alEnvers.push(i);
    }
    alEnvers.sort((a, b) => a - b);
    const horsBoucle = tous(liste).filter((i) => !surChemin.has(i));
    return { ferme, ouvertAu: ferme ? null : bout, horsBoucle, alEnvers };
  }

  // ---------- images gardées dans le navigateur ----------

  // Clés des images à supprimer : on garde les `maxi` plus récentes (date décroissante ; sans date = la plus ancienne) et les `protegees`.
  function clesAPurger(entrees, protegees, maxi) {
    const liste = (Array.isArray(entrees) ? entrees : []).filter((e) => e && e.cle !== undefined && e.cle !== null);
    const gardees = new Set((Array.isArray(protegees) ? protegees : []).filter((c) => c !== undefined && c !== null));
    const recentes = liste.map((e, i) => ({ cle: e.cle, date: fini(e.date) ? e.date : 0, i })).sort((a, b) => b.date - a.date || a.i - b.i);
    for (const e of recentes.slice(0, Math.max(0, maxi))) gardees.add(e.cle);
    return recentes.filter((e) => !gardees.has(e.cle)).map((e) => e.cle);
  }

  // ---------- noms et identifiants ----------

  // « A » … « Z », « AA », « AB »… : premier nom non utilisé.
  function nomSuivant(points) {
    const pris = new Set((Array.isArray(points) ? points : []).map((p) => p && p.nom));
    for (let n = 0; ; n++) {
      let nom = "", k = n;
      do { nom = String.fromCharCode(65 + (k % 26)) + nom; k = Math.floor(k / 26) - 1; } while (k >= 0);
      if (!pris.has(nom)) return nom;
    }
  }

  // « P1 », « P2 »… : premier identifiant libre.
  function idSuivant(points) {
    const pris = new Set((Array.isArray(points) ? points : []).map((p) => p && p.id));
    for (let n = 1; ; n++) if (!pris.has("P" + n)) return "P" + n;
  }

  // Côté (+1 ou -1 le long de la normale n) où poser une étiquette au point m, à l'opposé des centres voisins (cotes de longueur) ;
  // égalité ou aucun voisin : +1. Poids 1/distance : seuls les voisins proches comptent.
  function coteEtiquette(m, n, voisins) {
    let somme = 0;
    for (const c of Array.isArray(voisins) ? voisins : []) {
      const dx = c[0] - m[0], dy = c[1] - m[1], d = Math.hypot(dx, dy);
      if (d > 0) somme += (dx * n[0] + dy * n[1]) / (d * d);
    }
    return somme > 1e-12 ? -1 : 1;
  }

  // Suppression groupée : choix = { points: [id], fleches: [indice], jeu: booléen }. Les flèches attachées à un point retiré partent avec lui,
  // et le jeu aussi s'il touche un point retiré. Rend les points et le jeu restants et les indices (croissants) des flèches retirées ; rien n'est modifié.
  function retirerElements(points, fleches, jeu, choix) {
    const ch = choix || {};
    const ids = new Set(Array.isArray(ch.points) ? ch.points : []);
    const idx = new Set(Array.isArray(ch.fleches) ? ch.fleches : []);
    const liste = Array.isArray(fleches) ? fleches : [];
    const retirees = [];
    liste.forEach((f, i) => { if (idx.has(i) || (f && (ids.has(f.de) || ids.has(f.vers)))) retirees.push(i); });
    const jeuRetire = !!jeu && (!!ch.jeu || ids.has(jeu.de) || ids.has(jeu.vers));
    return { points: (Array.isArray(points) ? points : []).filter((p) => !(p && ids.has(p.id))), jeu: jeuRetire ? null : (jeu || null), retirees };
  }

  const api = { pointALongueur, elementsDansRectangle, retirerElements, coteEtiquette, etalonner, avertissementEtalonnage, avertissementJeu, orienterAxe, maillonDeFleche, maillonDeFlecheParallele, pointPourCote, geometrieCote, geometrieCoteAxe, pointsEntraines, avertissementSomme, pointApresAngle, geometrieAngle, arrondirCote, clesAPurger, sensEffectif, aimanter, boucle, nomSuivant, idSuivant };
  if (typeof App !== "undefined") App.libreCalc = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})();
