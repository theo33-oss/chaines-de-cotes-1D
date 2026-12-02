"use strict";
// Page « Filetage » : dimensions d'un taraudage ou d'une vis (M, MF, G), à chaque choix, et dessin à l'échelle
// (1 mm de la pièce = 1 mm à l'écran une fois l'écran calibré) ; tout vient de pont.py.

(() => {
  const { $ } = App;
  let pont = null;
  let donnees = null;
  let code = "M"; // standard choisi
  let element = "ecrou";

  App.accesSections($("page-filetage"), $("fil-erreur"), [
    { id: "fil-dessin", libelle: "Dessin", aide: "Le profil du filet dessiné à l'échelle, avec le calibrage de l'écran." },
    { id: "fil-b-diametres", libelle: "Diamètres", aide: "Les diamètres du filet pour la classe choisie." },
    { id: "fil-b-profil", libelle: "Profil et perçage", aide: "Le profil du filet et le diamètre de perçage avant taraudage." },
    { id: "fil-remarques-titre", libelle: "Remarques", aide: "Les points d'attention sur ce filetage." },
  ], "Aller à une section de la page Filetage");

  const standard = () => donnees.standards.find((s) => s.code === code);
  const presser = (zone, valeur) => { for (const b of $(zone).children) b.setAttribute("aria-pressed", String(b.dataset.valeur === valeur)); };

  // Chaque liste garde le choix précédent quand il existe encore.
  function listerPas() {
    const avant = $("fil-pas").value;
    const { pas } = standard().diametres.find((d) => d.valeur === $("fil-diametre").value);
    App.remplir($("fil-pas"), pas, pas.some(([v]) => v === avant) ? avant : pas[0][0]);
  }

  function listerClasses() {
    const avant = $("fil-classe").value;
    const classes = standard().classes[element];
    $("fil-classe-bloc").hidden = !classes.length;
    App.remplir($("fil-classe"), classes.map((c) => [c, c]), classes.includes(avant) ? avant : classes[0]);
  }

  function choisirStandard(nouveau) {
    const avant = $("fil-diametre").value;
    code = nouveau;
    const s = standard();
    presser("fil-standard", code);
    $("fil-nom").textContent = s.nom;
    App.remplir($("fil-diametre"), s.diametres.map((d) => [d.valeur, d.texte]), s.diametres.some((d) => d.valeur === avant) ? avant : donnees.defauts[code]);
    listerPas();
    listerClasses();
    calculer();
  }

  // ---------- dessin à l'échelle ----------

  const PX_PAR_MM = 96 / 25.4; // millimètre du navigateur : faux sur la plupart des écrans tant qu'ils ne sont pas calibrés
  const CLE_ECRAN = "chainecotes.ecran"; // { pxmm, zoom } : pixels par millimètre réel, et zoom lors du calibrage
  let calibrage = null;
  try {
    const c = JSON.parse(localStorage.getItem(CLE_ECRAN));
    if (c && c.pxmm >= 2 && c.pxmm <= 10) calibrage = c;
  } catch (e) { /* sans mémoire ou illisible : réglage par défaut */ }
  let pxmm = calibrage ? calibrage.pxmm : PX_PAR_MM;
  let agrandissement = 1;
  let gabarit = "barre";
  let figure = null; // dernier dessin demandé (pont.py)

  const nombre = (v) => String(v).replace(".", ",");
  const n = (v) => Math.round(v * 100) / 100; // coordonnée en pixels
  const trait = (classe, d) => `<path class="${classe}" d="${d}"/>`;

  // Trois quarts de cercle (quart ouvert en haut à droite) : filet vu de face.
  function troisQuarts(cx, cy, r) {
    const point = (degres) => `${n(cx + r * Math.cos((degres * Math.PI) / 180))} ${n(cy + r * Math.sin((degres * Math.PI) / 180))}`;
    return trait("fil-fin", `M${point(3)}A${n(r)} ${n(r)} 0 1 1 ${point(273)}`);
  }

  // Vue de face à gauche, coupe (écrou) ou vue de côté (vis) à droite, cotes au-dessus et en dessous : les textes ne se
  // chevauchent pas, même quand la pièce ne fait que quelques pixels. Longueurs en mm × k.
  function dessiner() {
    if (!figure) return;
    const { ecrou, diametre, interieur, textes, designation } = figure;
    const k = pxmm * agrandissement;
    const filete = diametre; // longueur filetée illustrative
    const matiere = 0.4 * diametre + 1; // pièce autour du taraudage : illustrative
    const percage = 1.25 * filete; // profondeur de perçage d'un trou borgne
    const pointe = ecrou && interieur !== null ? interieur / 2 / Math.tan(Math.PI / 3) : 0; // foret à 120°
    const hauteur = (ecrou ? diametre + 2 * matiere : diametre) * k;
    const longueur = (ecrou ? percage + pointe + matiere : 1.5 * filete) * k;
    const R = (diametre * k) / 2, r = interieur === null ? null : (interieur * k) / 2, L = filete * k;

    const marge = 8, tete = 32, zone = Math.max(hauteur, 24);
    const colonne = Math.max(hauteur + 12, 96);
    const cx = marge + colonne / 2, cy = tete + zone / 2;
    const x0 = marge + colonne + 20, x1 = x0 + longueur;
    const xc = x0 + L / 2; // abscisse des traits de repère et début des cotes
    const bas = tete + zone;
    const largeurTexte = Math.max(...textes.map((t) => t.length)) * 7; // à 13 px
    const largeur = Math.ceil(Math.max(x1, xc + largeurTexte, x0 + 90) + marge), haut = Math.ceil(bas + 82);
    const texte = (x, y, t, ancre = "start") => `<text x="${n(x)}" y="${n(y)}" text-anchor="${ancre}">${App.echapper(t)}</text>`;
    const repere = (de, a) => trait("fil-fin", `M${n(xc)} ${n(de)}V${n(a)}`) + `<circle cx="${n(xc)}" cy="${n(a)}" r="1.8" fill="currentColor"/>`;
    let s = "";

    // vue de face
    if (ecrou) {
      s += `<rect class="fil-fort" x="${n(cx - hauteur / 2)}" y="${n(cy - hauteur / 2)}" width="${n(hauteur)}" height="${n(hauteur)}"/>`;
      if (r !== null) s += `<circle class="fil-fort" cx="${n(cx)}" cy="${n(cy)}" r="${n(r)}"/>`;
      s += troisQuarts(cx, cy, R);
    } else {
      s += `<circle class="fil-fort" cx="${n(cx)}" cy="${n(cy)}" r="${n(R)}"/>`;
      if (r !== null) s += troisQuarts(cx, cy, r);
    }
    const demi = hauteur / 2 + 5;
    s += trait("fil-axe", `M${n(cx - demi)} ${n(cy)}H${n(cx + demi)}M${n(cx)} ${n(cy - demi)}V${n(cy + demi)}`);

    // coupe ou vue de côté
    if (ecrou) {
      const contour = `M${n(x0)} ${n(cy - hauteur / 2)}H${n(x1)}V${n(cy + hauteur / 2)}H${n(x0)}Z`;
      if (r !== null) {
        const fond = x0 + percage * k;
        const trou = `M${n(x0)} ${n(cy - r)}H${n(fond)}L${n(fond + pointe * k)} ${n(cy)}L${n(fond)} ${n(cy + r)}H${n(x0)}Z`;
        s += `<path fill="url(#fil-hachures)" fill-rule="evenodd" d="${contour}${trou}"/>`; // hachures jusqu'au trait fort
        s += trait("fil-fort", trou) + trait("fil-fort", `M${n(fond)} ${n(cy - r)}V${n(cy + r)}`);
      }
      s += trait("fil-fort", contour) + trait("fil-fin", `M${n(x0)} ${n(cy - R)}h${n(L)}M${n(x0)} ${n(cy + R)}h${n(L)}`);
    } else {
      const creux = Math.min(6, R / 3); // trait d'interruption de la tige
      s += trait("fil-fort", `M${n(x1)} ${n(cy - R)}H${n(x0)}V${n(cy + R)}H${n(x1)}`);
      s += trait("fil-fin", `M${n(x1)} ${n(cy - R)}C${n(x1 + creux)} ${n(cy - R / 3)} ${n(x1 - creux)} ${n(cy + R / 3)} ${n(x1)} ${n(cy + R)}`);
      if (r !== null) s += trait("fil-fin", `M${n(x0)} ${n(cy - r)}h${n(L)}M${n(x0)} ${n(cy + r)}h${n(L)}`);
    }
    s += trait("fil-fort", `M${n(x0 + L)} ${n(cy - R)}V${n(cy + R)}`); // limite de la longueur filetée
    s += trait("fil-axe", `M${n(x0 - 6)} ${n(cy)}H${n(x1 + 6)}`);

    // cotes et noms des vues
    s += texte(xc - 4, 15, textes[0]) + repere(20, cy - R);
    if (r !== null) s += repere(bas + 7, cy + r);
    s += texte(xc - 4, bas + 21, textes[1]) + texte(xc - 4, bas + 41, textes[2]);
    s += texte(cx, bas + 68, "Vue de face", "middle") + texte(x0, bas + 68, ecrou ? "Coupe" : "Vue de côté");

    const nom = `${ecrou ? "Taraudage" : "Vis"} ${designation} : vue de face et ${ecrou ? "coupe" : "vue de côté"}, échelle ×${agrandissement}. ${textes.join(", ")}.`;
    $("fil-cadre").innerHTML =
      `<svg width="${largeur}" height="${haut}" viewBox="0 0 ${largeur} ${haut}" role="img" aria-label="${App.echapper(nom)}">` +
      '<defs><pattern id="fil-hachures" patternUnits="userSpaceOnUse" width="5" height="5" patternTransform="rotate(45)"><path class="fil-fin" d="M0 0V5"/></pattern></defs>' +
      s + "</svg>";
    $("fil-dessin-note").textContent = ecrou
      ? "Représentation conventionnelle d'un trou borgne taraudé. Longueur filetée illustrative (égale au diamètre nominal) ; profondeur de perçage = 1,25 × cette longueur, pointe de foret à 120° ; contour de la pièce illustratif." +
        (interieur === null ? " Diamètre de perçage non disponible : le trou et les hachures ne sont pas dessinés." : "")
      : "Représentation conventionnelle : une vis ne se coupe pas dans sa longueur. Longueur filetée illustrative (égale au diamètre nominal) ; tige lisse interrompue, illustrative.";
  }

  // Mention de l'échelle et repère de 5 mm.
  function direEchelle() {
    const memeZoom = !!calibrage && Math.abs(calibrage.zoom - devicePixelRatio) < 0.01;
    const juste = memeZoom && calibrage.pxmm === pxmm;
    const echelle = agrandissement === 1 ? "Échelle ×1 (taille réelle)" : `Agrandi ×${agrandissement} (pas la taille réelle)`;
    const ecran = juste ? "écran calibré"
      : calibrage && !memeZoom ? "taille approximative : zoom ou écran changé, recalibrez"
        : "taille approximative tant que l'écran n'est pas calibré";
    $("fil-echelle-etat").textContent = `${echelle} · ${ecran}`;
    $("fil-echelle-etat").className = "pastille " + (juste && agrandissement === 1 ? "info" : "avertissement");
    $("fil-repere").style.width = 5 * pxmm + "px";
    $("fil-repere-texte").textContent = "Repère : 5 mm à l'écran, à vérifier à la règle" +
      (agrandissement === 1 ? "." : ` (${nombre(5 / agrandissement)} mm de la pièce sur ce dessin).`);
  }

  // Forme à comparer à l'objet réel ; la carte (85,60 × 53,98 mm) se met debout quand le cadre est trop étroit.
  function etalonner() {
    const barre = gabarit === "barre", forme = $("fil-etalon");
    let [l, h] = barre ? [50, 0] : [85.6, 53.98];
    const place = forme.parentElement.clientWidth - 16;
    if (!barre && place > 0 && l * pxmm > place) [l, h] = [h, l];
    forme.className = barre ? "fil-barre" : "fil-carte";
    forme.style.width = l * pxmm + "px";
    forme.style.height = barre ? "" : h * pxmm + "px";
    $("fil-etalon-texte").textContent = barre ? "La barre doit mesurer 50 mm, de trait à trait."
      : `Le contour doit épouser une carte bancaire ${h > l ? "tenue debout " : ""}(85,60 × 53,98 mm).`;
  }

  function mettreALEchelle() {
    $("fil-reglage").value = pxmm;
    dessiner();
    direEchelle();
    etalonner();
  }

  function preparerDessin() {
    for (const b of $("fil-agrandir").children) {
      b.addEventListener("click", () => {
        agrandissement = Number(b.dataset.valeur);
        presser("fil-agrandir", b.dataset.valeur);
        mettreALEchelle();
      });
    }
    for (const b of $("fil-gabarit").children) {
      b.addEventListener("click", () => {
        gabarit = b.dataset.valeur;
        presser("fil-gabarit", gabarit);
        etalonner();
      });
    }
    $("fil-reglage").addEventListener("input", () => { pxmm = Number($("fil-reglage").value); mettreALEchelle(); });
    $("fil-calibrage").addEventListener("toggle", etalonner);
    $("fil-valider").addEventListener("click", () => {
      calibrage = { pxmm, zoom: devicePixelRatio };
      let garde = true;
      try { localStorage.setItem(CLE_ECRAN, JSON.stringify(calibrage)); } catch (e) { garde = false; }
      direEchelle();
      App.messageFlottant(garde ? "Calibrage enregistré dans ce navigateur." : "Calibrage appliqué, mais le navigateur ne le gardera pas.");
    });
    $("fil-oublier").addEventListener("click", () => {
      calibrage = null;
      pxmm = PX_PAR_MM;
      try { localStorage.removeItem(CLE_ECRAN); } catch (e) { /* sans mémoire */ }
      mettreALEchelle();
    });
    window.addEventListener("resize", () => { direEchelle(); etalonner(); }); // zoom du navigateur, téléphone tourné
    mettreALEchelle();
  }

  // ---------- calcul ----------

  let jeton = 0; // seule la réponse du dernier choix s'affiche
  async function calculer() {
    const mien = ++jeton;
    let r;
    try {
      r = JSON.parse(await pont.filetageCalculer(code, $("fil-diametre").value, $("fil-pas").value, element, $("fil-classe").value));
    } catch (e) { r = { erreur: "Erreur inattendue : " + e }; }
    if (mien !== jeton) return;
    App.message($("fil-erreur"), "erreur", r.erreur || "");
    $("fil-resultat").hidden = !!r.erreur;
    $("fil-dessin").hidden = !!r.erreur;
    if (r.erreur) return;
    figure = r.dessin;
    dessiner();
    $("fil-titre").textContent = r.titre;
    $("fil-reperes").replaceChildren(App.metriques(r.reperes));
    $("fil-diametres").replaceChildren(App.tableau(r.diametres));
    $("fil-profil").replaceChildren(App.tableau(r.profil));
    $("fil-absence").textContent = r.absence;
    $("fil-remarques-titre").hidden = !r.remarques.length;
    $("fil-remarques").replaceChildren(...r.remarques.map((t) => Object.assign(document.createElement("li"), { textContent: t })));
  }

  async function apres(p) {
    pont = p;
    donnees = JSON.parse(await pont.filetageDonnees());
    $("fil-standard").replaceChildren(...donnees.standards.map((s) => {
      const b = Object.assign(document.createElement("button"), { type: "button", textContent: s.code });
      b.dataset.valeur = s.code;
      b.dataset.aide = s.nom + ".";
      b.addEventListener("click", () => choisirStandard(s.code));
      return b;
    }));
    for (const b of $("fil-element").children) {
      b.addEventListener("click", () => {
        element = b.dataset.valeur;
        presser("fil-element", element);
        listerClasses();
        calculer();
      });
    }
    $("fil-diametre").addEventListener("change", () => { listerPas(); calculer(); });
    for (const id of ["fil-pas", "fil-classe"]) $(id).addEventListener("change", calculer);
    preparerDessin();
    choisirStandard(code);
  }

  App.enregistrerPage({ id: "filetage", titre: "Filetage", apres });
})();
