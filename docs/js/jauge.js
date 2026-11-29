"use strict";
// Jauge sous le verdict : les limites Jmin et Jmax, les plages du jeu et le jeu moyen sur un même axe. Les nombres et leurs
// textes viennent du calcul (decision.jauge de pont.py) ; ici, seulement le dessin (HTML, positions en %).

const Jauge = (() => {
  // Place de chaque valeur sur l'axe, en %. L'échelle est linéaire, sauf si un vide entre une limite et le jeu dépasse
  // 4 fois l'étendue du jeu : il est alors raccourci et marqué (« échelle coupée »), pour que le jeu reste lisible.
  // limites : celles qui existent ; bas, haut : extrémités du jeu. Rend { place(x), coupures : [%] }.
  function echelle(limites, bas, haut) {
    const grand = Math.max(...[...limites, bas, haut].map(Math.abs));
    let base = haut - bas;
    if (!(base > grand * 1e-9)) { // plage de largeur nulle : l'écart entre les limites, sinon la distance à la limite
      const ecart = limites.length === 2 ? Math.abs(limites[1] - limites[0]) : 0;
      base = ecart || Math.max(0, ...limites.map((l) => Math.abs(l - bas))) || grand * 0.1 || 1;
      if (!(base > grand * 1e-9)) base = grand * 0.1 || 1;
    }
    const points = [...new Set([...limites, bas, haut])].sort((a, b) => a - b);
    const vus = [0], coupes = [];
    for (let i = 1; i < points.length; i++) {
      const vide = points[i] - points[i - 1];
      const coupe = vide > 4 * base && !(points[i - 1] >= bas && points[i] <= haut);
      vus.push(vus[i - 1] + (coupe ? 1.5 * base : vide));
      if (coupe) coupes.push((vus[i - 1] + vus[i]) / 2);
    }
    const total = vus[vus.length - 1];
    const marge = Math.max(total * 0.1, base * 0.25);
    const pourcent = (v) => ((v + marge) / (total + 2 * marge)) * 100;
    const place = (x) => {
      let i = 1;
      while (i < points.length - 1 && x > points[i]) i++;
      if (points.length === 1) return pourcent(x - points[0]);
      const t = (x - points[i - 1]) / (points[i] - points[i - 1]);
      return pourcent(vus[i - 1] + t * (vus[i] - vus[i - 1]));
    };
    return { place, coupures: coupes.map(pourcent) };
  }

  function element(balise, classe, texte) {
    const e = document.createElement(balise);
    if (classe) e.className = classe;
    if (texte !== undefined) e.textContent = texte;
    return e;
  }

  // Où en est une plage face aux limites, en toutes lettres (la couleur n'est pas le seul signal).
  function position(p, j) {
    if (j.jmin === null && j.jmax === null) return "";
    if (p.sous && p.dessus) return "sous Jmin et au-dessus de Jmax";
    if (p.sous) return "sous Jmin";
    if (p.dessus) return "au-dessus de Jmax";
    return j.jmin !== null && j.jmax !== null ? "dans les limites" : "limite tenue";
  }

  // Phrase lue par un lecteur d'écran à la place du dessin.
  function phrase(j) {
    const limites = [j.jmin !== null ? `Jmin ${j.jminTexte} mm` : "", j.jmax !== null ? `Jmax ${j.jmaxTexte} mm` : ""].filter(Boolean);
    return [`Jauge de « ${j.nom || "sans nom"} »`,
      limites.length ? "limites : " + limites.join(", ") : "aucune limite",
      ...j.plages.map((p) => `${p.nom} : de ${p.texte}${position(p, j) ? ", " + position(p, j) : ""}`),
      `jeu moyen : ${j.moyenTexte}`].join(". ") + ".";
  }

  // Les noms des limites sous l'axe : placés en %, chacun reste dans la largeur ; quand ils se toucheraient, le second
  // passe sur une deuxième ligne (mesuré à chaque changement de largeur de la piste ; à l'impression, toujours deux lignes).
  function bornes(j, place) {
    const liste = [["jmin", "Jmin"], ["jmax", "Jmax"]].filter(([c]) => j[c] !== null)
      .map(([c, nom]) => ({ texte: `${nom} ${j[c + "Texte"]}`, p: place(j[c]) }));
    const zone = element("div", "jauge-bornes");
    for (const x of liste) {
      const s = element("span", "", x.texte);
      s.style.left = x.p + "%";
      s.style.transform = `translateX(-${x.p}%)`;
      zone.append(s);
    }
    return zone;
  }

  function espacer(zone) {
    const [a, b] = zone.children;
    if (!b || !zone.offsetWidth) return;
    zone.classList.remove("serrees");
    zone.classList.toggle("serrees", a.getBoundingClientRect().right + 10 > b.getBoundingClientRect().left);
  }

  // j : decision.jauge du calcul. Rend l'élément à poser dans la page.
  function dessiner(j) {
    const limites = [j.jmin, j.jmax].filter((x) => x !== null);
    const { place, coupures } = echelle(limites,
      Math.min(j.moyen, ...j.plages.map((p) => p.min)), Math.max(j.moyen, ...j.plages.map((p) => p.max)));
    const racine = element("div", "jauge" + (j.plages.length > 2 ? " decalee" : ""));
    racine.setAttribute("role", "img");
    racine.setAttribute("aria-label", phrase(j));
    const piste = element("div", "jauge-piste");
    const poser = (classe, gauche, largeur, donnee) => {
      const e = element("span", classe);
      e.style.left = gauche + "%";
      if (largeur !== undefined) e.style.width = largeur + "%";
      if (donnee) Object.assign(e.dataset, donnee);
      piste.append(e);
    };
    if (limites.length) {
      const a = j.jmin !== null ? place(j.jmin) : 0, b = j.jmax !== null ? place(j.jmax) : 100;
      if (j.jmin !== null) poser("jauge-zone hors", 0, a);
      poser("jauge-zone ok", a, Math.max(0, b - a));
      if (j.jmax !== null) poser("jauge-zone hors", b, 100 - b);
    }
    for (const c of ["jmin", "jmax"]) if (j[c] !== null) poser("jauge-borne", place(j[c]), undefined, { borne: c });
    for (const x of coupures) poser("jauge-coupure", x);
    for (const p of j.plages) poser("jauge-plage " + p.cle, place(p.min), place(p.max) - place(p.min), { plage: p.cle });
    poser("jauge-moyen", place(j.moyen));

    const legende = element("ul", "jauge-legende");
    const ligne = (cle, nom, valeur, etat, hors) => {
      const li = element("li");
      li.append(element("i", "jauge-cle " + cle), element("span", "", nom));
      if (valeur) li.append(" ", element("b", "", valeur));
      if (etat) li.append(" ", element("em", hors ? "hors" : "", etat));
      legende.append(li);
    };
    for (const p of j.plages) ligne(p.cle, p.nom, p.texte, position(p, j), p.sous || p.dessus);
    ligne("moyen", "Jeu moyen", j.moyenTexte);
    if (limites.length) {
      ligne("ok", "Zone conforme");
      ligne("hors", "Hors limites");
    } else ligne("sans", "Aucune limite exigée");
    if (coupures.length) ligne("coupure", "Échelle coupée");
    const noms = bornes(j, place);
    racine.append(piste, noms, legende);
    new ResizeObserver(() => espacer(noms)).observe(piste); // la piste garde sa hauteur : pas de boucle
    return racine;
  }

  return { dessiner, echelle };
})();
