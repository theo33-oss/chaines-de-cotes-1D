"use strict";
// Mode « Libre » de la page Étude : on dessine les maillons à la souris sur un plan (de préférence une vue en coupe importée),
// et le tableau des maillons se met à jour en direct. La logique de calcul est dans js/librecalc.js (App.libreCalc) ;
// ce fichier est l'interface : barre d'outils, dessin SVG (Pointer Events), fiches, plan gardé dans le navigateur (IndexedDB).
// Points en PIXELS DE L'IMAGE, y vers le bas. Texte saisi : toujours textContent, jamais innerHTML.
//
// etude (donné par js/chaine.js) : lignes(), creerLigne({nom, sens, cote, angle}) → id, ecrireLigne(id, champs), supprimerLigne(id), supprimerLignes([ids]) (sans historique : la vue appelle memoriser()),
// montrerLigne(id), lierLigne(rang) → id, condition() (nom, jmin, jmax en nombres ; jminTexte, jmaxTexte tels que saisis), poserCondition({nom, jmin, jmax}),
// montrerCondition(), memoriser(), message(texte, niveau), apercu().

(() => {
  const { nombre } = App;
  const MAX_ELEMENTS = 200; // points, flèches (limite du fichier d'étude)
  const MAX_OCTETS = 2 * 1024 * 1024; // plan gardé (après réduction) : 2 Mo au plus
  const MAX_OCTETS_IMPORT = 20 * 1024 * 1024; // fichier à importer : 20 Mo au plus, avant réduction
  const MAX_COTE_PX = 2000; // image réduite à 2000 px sur son grand côté
  const MAX_PIXELS = 1e8; // au-delà, le navigateur risque de manquer de mémoire
  const LARGEUR_DEFAUT = 1000, HAUTEUR_DEFAUT = 700; // grille sans image
  const SEUIL_GLISSE = 4, SEUIL_LONG = 8, DELAI_LONG = 500; // pixels écran, pixels écran, ms
  const NS = "http://www.w3.org/2000/svg";
  const NOM_BASE = "chainecotes", MAGASIN = "plans";
  const MAX_ORPHELINS = 8; // boutons « À dessiner » visibles ; les autres vont dans le <details> « +N »
  const MAX_PLANS_GARDES = 5; // images de plans gardées dans le navigateur (les plus récentes)
  const DECALAGE_COTE = 24; // pixels écran entre la flèche et sa ligne de cote
  const CLE_DISPOSITION = "chainecotes.libreDisposition"; // « cote » (tableau à côté du plan, défaut) ou « dessous »

  const texte = (v) => String(v ?? "").trim();
  const fini = (x) => typeof x === "number" && Number.isFinite(x);
  const r2 = (x) => Math.round(x * 100) / 100;
  const fr = (v) => String(v).replace(".", ",");
  const bornes = (x, a, b) => Math.min(Math.max(x, a), b);

  // Éléments HTML et SVG : `texte` pose textContent ; un attribut à false ou null est omis.
  const fabrique = (creer) => (nom, attrs = {}, ...enfants) => {
    const e = creer(nom);
    for (const [cle, v] of Object.entries(attrs)) {
      if (cle === "texte") e.textContent = v;
      else if (v === true) e.setAttribute(cle, "");
      else if (v !== false && v !== null && v !== undefined) e.setAttribute(cle, String(v));
    }
    e.append(...enfants);
    return e;
  };
  const h = fabrique((n) => document.createElement(n));
  const s = fabrique((n) => document.createElementNS(NS, n));

  // parallele : cotes parallèles à l'axe (vrai par défaut) ; arrondi : pas d'arrondi des cotes en mm (0,1 par défaut ; null : aucun).
  const planVide = (axe = "h") => ({ axe, echelle: null, etalon: null, image: null, points: [], fleches: [], jeu: null, parallele: true, arrondi: 0.1 });
  const ARRONDIS = [["0.1", "0,1 mm"], ["0.5", "0,5 mm"], ["1", "1 mm"], ["aucun", "Aucun"]];

  // ---------- plan gardé dans le navigateur (IndexedDB : base « chainecotes », magasin « plans », clé = empreinte SHA-256) ----------

  let basePromesse = null;
  function base() {
    if (!basePromesse) {
      basePromesse = new Promise((ok, ko) => {
        if (typeof indexedDB === "undefined") { ko(new Error("IndexedDB indisponible")); return; }
        const ouvrir = (version) => {
          const r = version ? indexedDB.open(NOM_BASE, version) : indexedDB.open(NOM_BASE);
          r.onupgradeneeded = () => { if (!r.result.objectStoreNames.contains(MAGASIN)) r.result.createObjectStore(MAGASIN); };
          r.onsuccess = () => {
            const db = r.result;
            if (db.objectStoreNames.contains(MAGASIN)) { ok(db); return; }
            const suivante = db.version + 1; // base déjà créée sans ce magasin : on la monte d'une version
            db.close();
            ouvrir(suivante);
          };
          r.onerror = () => ko(r.error || new Error("Ouverture impossible"));
          r.onblocked = () => ko(new Error("Base bloquée par un autre onglet"));
        };
        ouvrir();
      });
      basePromesse.catch(() => { basePromesse = null; }); // nouvel essai à la prochaine demande
    }
    return basePromesse;
  }
  const transaction = (mode, action) => base().then((db) => new Promise((ok, ko) => {
    const t = db.transaction(MAGASIN, mode);
    const r = action(t.objectStore(MAGASIN));
    t.oncomplete = () => ok(r.result);
    t.onerror = t.onabort = () => ko(t.error || new Error("Transaction annulée"));
  }));
  // Enregistrement : { blob, date } (les anciens enregistrements sont le Blob seul, sans date).
  const garderPlan = (empreinte, blob) => transaction("readwrite", (m) => m.put({ blob, date: Date.now() }, empreinte));
  const lirePlan = (empreinte) => transaction("readonly", (m) => m.get(empreinte))
    .then((v) => (v instanceof Blob ? v : v && v.blob instanceof Blob ? v.blob : null));

  // Ne garde que les MAX_PLANS_GARDES images les plus récentes, plus celles de `protegees` (empreintes).
  function purgerPlans(protegees) {
    return base().then((db) => new Promise((ok, ko) => {
      const t = db.transaction(MAGASIN, "readwrite"), m = t.objectStore(MAGASIN), vus = [];
      const c = m.openCursor();
      c.onsuccess = () => {
        const cur = c.result;
        if (cur) { const v = cur.value; vus.push({ cle: cur.key, date: v && !(v instanceof Blob) && fini(v.date) ? v.date : 0 }); cur.continue(); return; }
        for (const cle of App.libreCalc.clesAPurger(vus, protegees, MAX_PLANS_GARDES)) m.delete(cle);
      };
      t.oncomplete = () => ok();
      t.onerror = t.onabort = () => ko(t.error || new Error("Purge annulée"));
    }));
  }

  async function empreinteDe(blob) {
    if (typeof crypto === "undefined" || !crypto.subtle) return ("t" + blob.size + "-" + Date.now().toString(36)).slice(0, 100);
    const h256 = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
    return [...new Uint8Array(h256)].map((o) => o.toString(16).padStart(2, "0")).join("");
  }

  // Feuille de style de l'image exportée : le SVG exporté n'a pas accès à style.css, donc couleurs fixes (fond blanc, textes noirs).
  const STYLE_EXPORT = [
    ".libre-papier{fill:#fff}", ".libre-trait-grille{fill:none;stroke:#C9C1E0;stroke-width:1;opacity:.6}", ".libre-cadre{stroke:#8578B2;fill:none}",
    ".libre-fleche .libre-trait{stroke:#5C4B99;stroke-linecap:round}", ".libre-fleche .libre-pointe{fill:#5C4B99}",
    ".libre-fleche.libre-hors .libre-trait{stroke:#D9730D}", ".libre-fleche.libre-hors .libre-pointe{fill:#D9730D}",
    ".libre-fleche.libre-liaison .libre-trait{stroke:#5E5577}", ".libre-fleche.libre-liaison .libre-pointe{fill:#5E5577}",
    ".libre-jeu .libre-trait{stroke:#0B3D1A}", ".libre-jeu .libre-pointe{fill:#0B3D1A}",
    ".libre-etiquette{fill:#000;stroke:#fff;stroke-linejoin:round;paint-order:stroke;font-family:Arial,Helvetica,sans-serif}",
    ".libre-liaison .libre-etiquette{font-style:italic}", ".libre-etiquette-jeu{font-weight:600}", ".libre-etiquette-fond-jeu{fill:#fff;fill-opacity:.92}", ".libre-nom-point{font-weight:600}",
    ".libre-rond{fill:#fff;stroke:#000}", ".libre-etalon line,.libre-etalon circle{stroke:#5E5577;fill:#5E5577}",
    ".libre-theorique rect{fill:#fff;stroke:#000}", ".libre-theorique text{fill:#000;font-family:Arial,Helvetica,sans-serif}",
    ".libre-cote-trait{stroke:#5C4B99;fill:none}", ".libre-cote-pointe{fill:#5C4B99}", ".libre-cote.libre-hors .libre-cote-trait{stroke:#D9730D}",
    ".libre-cote.libre-hors .libre-cote-pointe{fill:#D9730D}", ".libre-cote-fond{fill:#fff;fill-opacity:.85;stroke:#C9C1E0}",
    ".libre-cote-valeur{fill:#000;font-family:Arial,Helvetica,sans-serif}",
    ".libre-angle-trait{stroke:#8A7FB5;fill:none}", ".libre-angle-fond{fill:#fff;fill-opacity:.85;stroke:#D9D3EA}",
    ".libre-angle-valeur{fill:#3E3470;font-family:Arial,Helvetica,sans-serif}",
  ].join("\n");

  const enDataUrl = (blob) => new Promise((ok, ko) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result));
    r.onerror = () => ko(r.error || new Error("Image illisible"));
    r.readAsDataURL(blob);
  });

  function chargerImage(blob) {
    return new Promise((ok, ko) => {
      const url = URL.createObjectURL(blob);
      const im = new Image();
      im.onload = () => ok({ im, url });
      im.onerror = () => { URL.revokeObjectURL(url); ko(new Error("Image illisible.")); };
      im.src = url;
    });
  }

  // ---------- la vue ----------

  App.vueLibre = (etude) => {
    const C = App.libreCalc;
    let actif = false, bloque = false;
    let etat = planVide();
    let urlImage = null, imageAbsente = false, jetonImage = 0;
    let outil = "dessiner", modePoint = false, pas15 = false;
    let selection = null; // { type: "point", id } | { type: "fleche", f } | { type: "jeu" }
    let geste = null; // geste en cours (un seul pointeur)
    const pointeurs = new Map(); // doigts posés (pointerId -> position écran) : sert au pincement à deux doigts
    let pincement = null; // { ids, d, mx, my } : zoom et déplacement à deux doigts en cours
    let apresPincement = false; // un doigt reste posé après un pincement : il ne lance aucun geste
    let derniereTape = null, dernierPave = 0; // double appui sur le fond ; dernier évènement de molette venu d'un pavé tactile
    let etalon1 = null, etalon2 = null; // points d'étalonnage en cours
    let ligneADessiner = null; // { id } : ligne du tableau à laquelle la prochaine flèche sera rattachée
    let vb = { x: 0, y: 0, w: LARGEUR_DEFAUT, h: HAUTEUR_DEFAUT };
    let cache = { lignes: [], parId: new Map(), condition: null };
    let ui = null; // interface, construite à la première activation
    let planAnime = 0, signatureOrphelins = "", minuteurHistorique = 0, dessinAnime = 0;
    let blobImage = null; // image du plan telle que gardée (pour l'exporter en image)
    let multi = []; // points choisis par Maj ou Ctrl + clic (touche F : flèche du premier vers le second)
    let dernierClient = null; // dernière position du pointeur sur le plan (touche P)
    let cotation1 = null; // outil Cotation : premier point choisi (id)
    let chaine = null; // outils Dessiner et Jeu, clic-clic : point de départ de la flèche en cours (id) ; en Dessiner, l'arrivée devient le départ suivant
    let derniereTapeLigne = null; // dernier clic de la chaîne (double clic : fin de chaîne)
    let edition = null; // cote en cours de saisie sur le plan : { f, input }
    let derniereTapeCote = null; // dernier appui sur une valeur de cote (double clic ou double appui)
    let longueur = null; // longueur en cours de saisie au clavier pendant le tracé : { input, depart }
    const vuCote = new WeakMap(); // flèche -> texte de la cote de sa ligne à la dernière mise d'aplomb (détecte une saisie dans le tableau)
    const vuSensAngle = new WeakMap(); // flèche -> { sens, angle } de sa ligne à la dernière mise d'aplomb (sens ou angle retapé : signalé)

    // ----- accès au plan et au tableau -----

    const dimensions = () => (etat.image ? { L: etat.image.largeur, H: etat.image.hauteur } : { L: LARGEUR_DEFAUT, H: HAUTEUR_DEFAUT });
    const pointPar = (id) => etat.points.find((p) => p.id === id);
    const nomPoint = (id) => { const p = pointPar(id); return p ? (p.nom || p.id) : "?"; };
    const memoriser = () => etude.memoriser();
    let proposeEtalon = false; // bannière « Étalonner » affichée pendant une chaîne sur un plan non étalonné
    let indiceAngleDonne = false; // l'indication « bouton Angle » n'est donnée qu'une fois par session
    const statut = (t) => { if (ui) ui.statut.textContent = t; };

    function lireTableau() {
      const lignes = etude.lignes() || [];
      let condition = null;
      try { condition = etude.condition(); } catch (e) { /* sans condition lisible */ }
      cache = { lignes, parId: new Map(lignes.filter((l) => l.id !== null && l.id !== undefined).map((l) => [l.id, l])), condition };
    }
    const ligneDe = (f) => (f.lien !== null && f.lien !== undefined ? cache.parId.get(f.lien) : undefined);

    function zoomEcran() { // pixels écran par pixel de l'image
      const m = ui && ui.svg.getScreenCTM();
      return m && m.a > 0 ? m.a : 1;
    }
    function versPlan(e) { // coordonnées de l'image d'un événement pointeur
      const m = ui.svg.getScreenCTM();
      if (!m) return [0, 0];
      const pt = ui.svg.createSVGPoint();
      pt.x = e.clientX; pt.y = e.clientY;
      const q = pt.matrixTransform(m.inverse());
      return [q.x, q.y];
    }
    // Maj : sans aimantation ; avec un point de départ (aimanter), la flèche suit l'axe de la chaîne.
    const options = (e, extra) => ({ zoom: zoomEcran(), pas15, desactive: !!(e && e.shiftKey), axe: e && e.shiftKey ? axeU() : null, ...extra });

    // ----- maillon d'une flèche et écriture dans le tableau -----

    function axeU() {
      const a = etat.jeu && pointPar(etat.jeu.de), b = etat.jeu && pointPar(etat.jeu.vers);
      return C.orienterAxe(etat.axe, a ? [a.x, a.y] : null, b ? [b.x, b.y] : null, etat.echelle);
    }
    const optionsCalcul = () => ({ parallele: etat.parallele !== false, arrondi: etat.arrondi });
    function calculer(f, u) {
      const a = pointPar(f.de), b = pointPar(f.vers);
      return C.maillonDeFleche([a.x, a.y], [b.x, b.y], etat.echelle, u || axeU(), optionsCalcul());
    }
    // Écart toléré entre une cote écrite et la mesure du dessin : demi-pas d'arrondi, plus l'arrondi des coordonnées du plan.
    const tolCote = () => (fini(etat.arrondi) && etat.arrondi > 0 ? etat.arrondi / 2 : 0) + 0.005 + 0.01 * (fini(etat.echelle) ? etat.echelle : 0);
    const texteAngle = (m) => (m.angle !== 0 ? String(m.angle) : "");
    const aLigne = (f) => !f.liaison && f.lien !== null && f.lien !== undefined && cache.parId.has(f.lien);

    // Boucle de cotes du plan (null sans jeu). Une liaison retirée du tableau à la main (elle a une longueur sur l'axe) ne sert pas de
    // chemin ; une liaison perpendiculaire (projection nulle sur l'axe) peut en servir sans changer la somme.
    function boucleCourante(u) {
      if (!(etat.jeu && pointPar(etat.jeu.de) && pointPar(etat.jeu.vers))) return null;
      const axe = u || axeU();
      const liste = etat.fleches.map((f) => (f.liaison && pointPar(f.de) && pointPar(f.vers) && calculer(f, axe).compte ? { de: f.de, vers: f.de } : { de: f.de, vers: f.vers }));
      return C.boucle(etat.points, liste, etat.jeu);
    }

    // Sens et angle sont toujours remis d'aplomb ; la cote seulement tant qu'elle est vide ou égale à celle que le dessin avait écrite.
    // Le sens tient compte de la boucle : une flèche parcourue à l'envers entre dans la somme avec le signe inverse de sa projection.
    function ecrireGeometrie(f, u, bc, indice) {
      if (f.liaison) return null;
      const l = ligneDe(f);
      if (!l || !pointPar(f.de) || !pointPar(f.vers)) return null;
      const m = calculer(f, u);
      const sens = C.sensEffectif(m.sens, indice, bc);
      const champs = {};
      if (l.sens !== sens) champs.sens = sens;
      const actuel = nombre(l.angle);
      if ((actuel === "" ? 0 : actuel) !== m.angle) champs.angle = texteAngle(m);
      if (m.cote !== null) {
        const vide = texte(l.cote) === "";
        const libre = vide || (f.coteEcrite !== null && f.coteEcrite !== undefined && nombre(l.cote) === f.coteEcrite);
        // cote saisie sur le plan (non arrondie) : tant que le dessin la donne au pas d'arrondi près, elle reste telle quelle
        const tient = libre && !vide && m.longueurMm !== null && Math.abs(m.longueurMm - f.coteEcrite) <= tolCote();
        if (libre && !tient) {
          if (nombre(l.cote) !== m.cote) champs.cote = String(m.cote);
          f.coteEcrite = m.cote; f.mesuree = true; // cote mesurée sur le dessin
        } else if (!libre) { f.coteEcrite = null; f.mesuree = false; } // cote retapée à la main : le dessin ne l'écrase plus
      }
      if (Object.keys(champs).length) etude.ecrireLigne(f.lien, champs);
      return m;
    }

    // Une flèche qui ne compte pas (perpendiculaire à l'axe, ou nulle) devient une liaison : dessinée, mais sans ligne dans le tableau.
    // Elle retrouve sa ligne dès qu'elle compte de nouveau (sauf si elle a été retirée du tableau à la main). Vrai : le tableau a changé.
    function majLiaisons(u) {
      let change = false;
      for (const f of etat.fleches) {
        if (!pointPar(f.de) || !pointPar(f.vers)) continue;
        const m = calculer(f, u);
        if (f.liaison && f.liaisonAuto === undefined) f.liaisonAuto = !m.compte; // flèche lue d'un fichier ou de l'historique
        if (!m.compte && !f.liaison) { devenirLiaison(f, true); change = true; }
        else if (m.compte && f.liaison && f.liaisonAuto) { cesserLiaison(f, m); change = true; }
      }
      return change;
    }
    function devenirLiaison(f, auto) {
      const l = ligneDe(f);
      if (l) f.memoire = { nom: l.nom, cote: l.cote, coteEcrite: f.coteEcrite, loi: l.loi, es: l.es, ei: l.ei, iso: l.iso }; // pour la retrouver
      if (aLigne(f)) etude.supprimerLignes([f.lien]);
      f.lien = null; f.liaison = true; f.liaisonAuto = auto; f.coteEcrite = null; f.mesuree = false;
      lireTableau();
    }
    function cesserLiaison(f, m) {
      const mem = f.memoire || {};
      const gardee = mem.cote !== undefined && texte(mem.cote) !== "" && nombre(mem.cote) !== mem.coteEcrite; // cote retapée à la main
      const cote = gardee ? String(mem.cote) : (m.cote !== null ? String(m.cote) : "");
      try {
        f.lien = etude.creerLigne({ nom: texte(mem.nom) || nomMaillonDefaut(), sens: m.sens, cote, angle: texteAngle(m) });
      } catch (err) { etude.message("Maillon non recréé : " + (err && err.message ? err.message : "erreur"), "erreur"); return false; }
      const autres = {};
      for (const cle of ["loi", "es", "ei", "iso"]) if (mem[cle] !== undefined && mem[cle] !== "" && mem[cle] !== null) autres[cle] = mem[cle];
      if (Object.keys(autres).length) etude.ecrireLigne(f.lien, autres);
      f.coteEcrite = gardee || m.cote === null ? null : m.cote;
      f.mesuree = f.coteEcrite !== null;
      f.liaison = false; f.liaisonAuto = undefined; f.memoire = null;
      lireTableau();
      return true;
    }

    // Remet d'aplomb sens, angle et cote de toutes les flèches (le plus court chemin de la boucle a pu changer).
    // transitions faux (pendant un glissement de point) : aucune ligne n'est créée ni supprimée ; elles le seront au relâchement.
    function recalculerTout(transitions = true) {
      lireTableau();
      const u = axeU();
      if (transitions && majLiaisons(u)) lireTableau();
      const bc = boucleCourante(u);
      etat.fleches.forEach((f, i) => ecrireGeometrie(f, u, bc, i));
      lireTableau();
      noterCotes();
    }
    function noterCotes() {
      for (const f of etat.fleches) {
        const l = aLigne(f) ? ligneDe(f) : null;
        if (l) { vuCote.set(f, texte(l.cote)); vuSensAngle.set(f, { sens: l.sens, angle: angleNombre(l.angle) }); } else { vuCote.delete(f); vuSensAngle.delete(f); }
      }
    }
    function angleNombre(x) { const v = nombre(x); return typeof v === "number" && fini(v) ? v : 0; }
    // La cote affichée vient de la mesure du dessin (et non d'une saisie) : elle s'écrit « ≈ ».
    function estMesuree(f) { const l = aLigne(f) ? ligneDe(f) : null; return !!(l && f.mesuree && fini(f.coteEcrite) && nombre(l.cote) === f.coteEcrite); }

    function nomMaillonDefaut() {
      const pris = new Set(cache.lignes.map((l) => texte(l.nom)));
      let n = cache.lignes.length + 1;
      while (pris.has("Maillon " + n)) n++;
      return "Maillon " + n;
    }

    // Points choisis par Maj ou Ctrl + clic, tant que le dernier d'entre eux est la sélection courante.
    // multi mêle des identifiants de points (texte), des flèches (objets) et JEU_CHOIX pour le jeu.
    const JEU_CHOIX = "#jeu";
    const estPointChoix = (x) => typeof x === "string" && x !== JEU_CHOIX;
    const elementDeSelection = (sel) => (!sel ? undefined : sel.type === "point" ? sel.id : sel.type === "fleche" ? sel.f : JEU_CHOIX);
    const selectionDe = (x) => (x === JEU_CHOIX ? { type: "jeu" } : typeof x === "string" ? { type: "point", id: x } : { type: "fleche", f: x });
    const choixCourant = () => {
      const cur = elementDeSelection(selection);
      if (cur === undefined || !multi.includes(cur)) return [];
      return multi.filter((x) => (x === JEU_CHOIX ? !!etat.jeu : typeof x === "string" ? !!pointPar(x) : etat.fleches.includes(x)));
    };
    const multiCourant = () => choixCourant().filter(estPointChoix); // les points seuls : touche F

    // ----- création et suppression -----

    function creerPoint(x, y) {
      if (etat.points.length >= MAX_ELEMENTS) { etude.message(`Plan limité à ${MAX_ELEMENTS} points.`, "avertissement"); return null; }
      const { L, H } = dimensions();
      const p = { id: C.idSuivant(etat.points), nom: C.nomSuivant(etat.points), x: r2(bornes(x, 0, L)), y: r2(bornes(y, 0, H)) };
      etat.points.push(p);
      return p;
    }

    // Crée la flèche et sa ligne du tableau (ou rattache la flèche à la ligne choisie dans la ligne « À dessiner »).
    // Flèche qui ne compte pas (perpendiculaire à l'axe) : liaison, sans ligne. L'appelant lance ensuite recalculerTout().
    // saisie : cote (mm) tapée au clavier pendant le tracé ; elle est écrite telle quelle, le dessin ne l'arrondit pas.
    function creerMaillon(deId, versId, saisie = null) {
      if (etat.fleches.length >= MAX_ELEMENTS) { etude.message(`Plan limité à ${MAX_ELEMENTS} flèches.`, "avertissement"); return null; }
      const f = { de: deId, vers: versId, lien: null, coteEcrite: null, liaison: false };
      const m = calculer(f);
      lireTableau();
      if (!m.compte) { // la ligne choisie dans « À dessiner », s'il y en a une, reste en attente d'une autre flèche
        f.liaison = true; f.liaisonAuto = true;
        etat.fleches.push(f);
        return { f, m };
      }
      if (ligneADessiner && cache.parId.has(ligneADessiner.id)) {
        f.lien = ligneADessiner.id;
        ligneADessiner = null;
        etat.fleches.push(f);
        if (saisie !== null) { etude.ecrireLigne(f.lien, { cote: String(saisie) }); f.coteEcrite = saisie; }
      } else {
        try {
          const cote = saisie !== null ? saisie : m.cote;
          f.lien = etude.creerLigne({ nom: nomMaillonDefaut(), sens: m.sens, cote: cote !== null ? String(cote) : "", angle: texteAngle(m) });
        } catch (err) { etude.message("Maillon non créé : " + (err && err.message ? err.message : "erreur"), "erreur"); return null; }
        f.coteEcrite = saisie !== null ? saisie : m.cote; f.mesuree = saisie === null && m.cote !== null;
        etat.fleches.push(f);
      }
      lireTableau();
      return { f, m };
    }

    // Retire des flèches du plan et leurs lignes du tableau d'un seul coup (une seule étape d'historique, enregistrée par l'appelant).
    function retirerFleches(liste) {
      const ids = liste.filter(aLigne).map((f) => f.lien);
      etat.fleches = etat.fleches.filter((x) => !liste.includes(x));
      if (ids.length) etude.supprimerLignes(ids);
    }
    function supprimerFleche(f) { retirerFleches([f]); }
    function supprimerPoint(id) {
      const touchees = etat.fleches.filter((f) => f.de === id || f.vers === id);
      if (etat.jeu && (etat.jeu.de === id || etat.jeu.vers === id)) etat.jeu = null;
      etat.points = etat.points.filter((p) => p.id !== id);
      retirerFleches(touchees);
    }
    // Supprime la sélection, simple ou multiple, en une seule étape (un recalcul, une entrée d'historique).
    function supprimerSelection() {
      if (!selection) return;
      let items = choixCourant();
      if (!items.length) items = [elementDeSelection(selection)];
      selection = null; multi = [];
      fermerFiche();
      const r = C.retirerElements(etat.points, etat.fleches, etat.jeu, {
        points: items.filter(estPointChoix),
        fleches: items.filter((x) => typeof x === "object").map((f) => etat.fleches.indexOf(f)).filter((i) => i >= 0),
        jeu: items.includes(JEU_CHOIX),
      });
      const aRetirer = r.retirees.map((i) => etat.fleches[i]);
      etat.points = r.points; etat.jeu = r.jeu;
      retirerFleches(aRetirer);
      recalculerTout();
      dessiner(); majOrphelins();
      memoriser();
      ui.svg.focus({ preventScroll: true }); // l'élément qui avait le focus n'existe plus : les raccourcis du plan restent actifs
      statut(items.length > 1 ? `${items.length} éléments supprimés.` : "Supprimé.");
    }

    // Flèche hors boucle : elle compte dans le calcul tant qu'elle a une ligne ; « Retirer du tableau » en fait une liaison.
    function retirerDuTableau(f) {
      if (f.liaison) return;
      devenirLiaison(f, false);
      recalculerTout(false);
      selection = { type: "fleche", f };
      dessiner(); majOrphelins();
      ouvrirFiche(null);
      memoriser();
      statut("Flèche retirée du tableau : c'est une liaison, elle ne compte plus dans le calcul.");
    }
    function rendreAuTableau(f) {
      if (!f.liaison || !pointPar(f.de) || !pointPar(f.vers)) return;
      const m = calculer(f);
      if (!m.compte) { statut("Cette flèche est perpendiculaire à l'axe : elle ne peut pas être un maillon."); return; }
      if (!cesserLiaison(f, m)) return;
      recalculerTout();
      selection = { type: "fleche", f };
      dessiner(); majOrphelins();
      ouvrirFiche(null);
      memoriser();
      statut("Flèche remise dans le tableau.");
    }

    // ----- sélection et fiches -----

    function selectionner(sel, ancre, avecFiche = true) {
      selection = sel;
      multi = [];
      dessiner();
      if (avecFiche) ouvrirFiche(ancre); else fermerFiche();
    }
    function deselectionner() {
      if (!selection && ui && ui.fiche.hidden) return;
      selection = null;
      multi = [];
      fermerFiche();
      dessiner();
    }
    function fermerFiche() {
      if (!ui) return;
      ui.fiche.hidden = true;
      ui.fiche.replaceChildren();
      ui.ficheRefs = null;
    }

    function ouvrirFiche(ancre) {
      if (!ui || !selection) { fermerFiche(); return; }
      const F = ui.fiche;
      F.replaceChildren();
      const refs = ui.ficheRefs = {};
      const fermer = h("button", { type: "button", class: "secondaire petit libre-fermer", "aria-label": "Fermer la fiche", texte: "×" });
      fermer.addEventListener("click", () => { fermerFiche(); ui.svg.focus({ preventScroll: true }); });
      const champ = (etiquette, saisie) => h("label", {}, h("span", { texte: etiquette }), saisie);
      const bouton = (t, fn, classe = "") => { const b = h("button", { type: "button", class: ("secondaire petit " + classe).trim(), texte: t }); b.addEventListener("click", fn); return b; };

      if (selection.type === "point") {
        const p = pointPar(selection.id);
        if (!p) { fermerFiche(); return; }
        F.setAttribute("aria-label", "Fiche du point " + (p.nom || p.id));
        refs.nom = h("input", { type: "text", maxlength: "40", value: p.nom, autocomplete: "off" });
        refs.nom.addEventListener("input", () => { p.nom = refs.nom.value.slice(0, 40); dessiner(); });
        refs.nom.addEventListener("change", () => { if (!texte(p.nom)) { p.nom = C.nomSuivant(etat.points.filter((q) => q !== p)); refs.nom.value = p.nom; dessiner(); } memoriser(); });
        refs.coord = h("p", { class: "libre-info" });
        refs.liens = h("div", { class: "libre-liens" });
        F.append(h("div", { class: "libre-fiche-tete" }, h("strong", { texte: "Point" }), fermer), champ("Nom du point", refs.nom), refs.coord, refs.liens,
          h("div", { class: "libre-actions" }, bouton("Supprimer", supprimerSelection, "libre-danger")));
      } else if (selection.type === "fleche") {
        const f = selection.f;
        const l = ligneDe(f);
        if (f.liaison) { // liaison : flèche dessinée sans ligne dans le tableau
          F.setAttribute("aria-label", "Fiche de la liaison");
          refs.sens = h("p", { class: "libre-info" });
          refs.rendre = bouton("Remettre dans le tableau", () => rendreAuTableau(f));
          // cote théorique (encadrée) : indication dessinée le long de la liaison, hors calcul et hors tableau
          refs.theorique = h("input", { type: "text", inputmode: "decimal", value: fini(f.theorique) ? fr(f.theorique) : "", placeholder: "facultative", autocomplete: "off" });
          refs.theorique.addEventListener("input", () => {
            const t = texte(refs.theorique.value), n = t === "" ? null : nombre(t);
            if (t !== "" && typeof n !== "number") { refs.theorique.setAttribute("aria-invalid", "true"); return; }
            refs.theorique.removeAttribute("aria-invalid");
            f.theorique = n;
            dessiner();
          });
          refs.theorique.addEventListener("change", () => memoriser());
          F.append(h("div", { class: "libre-fiche-tete" }, h("strong", { texte: "Liaison" }), fermer), refs.sens,
            champ("Cote théorique (mm)", refs.theorique),
            h("div", { class: "libre-actions" }, refs.rendre, bouton("Supprimer", supprimerSelection, "libre-danger")));
          majFiche();
          F.hidden = false;
          positionnerFiche(ancre);
          return;
        }
        if (!l) { fermerFiche(); return; }
        F.setAttribute("aria-label", "Fiche du maillon " + texte(l.nom));
        refs.nom = h("input", { type: "text", maxlength: "80", value: l.nom ?? "", autocomplete: "off" });
        refs.cote = h("input", { type: "text", inputmode: "decimal", value: l.cote ?? "", placeholder: "à saisir", autocomplete: "off" });
        refs.loi = h("select", {}, ...["normale", "uniforme", "triangulaire"].map((v) => h("option", { value: v, texte: v })));
        refs.loi.value = l.loi || "normale";
        refs.es = h("input", { type: "text", inputmode: "decimal", value: l.es ?? "", placeholder: "ex. 0,1", autocomplete: "off" });
        refs.ei = h("input", { type: "text", inputmode: "decimal", value: l.ei ?? "", placeholder: "ex. -0,1", autocomplete: "off" });
        refs.iso = h("input", { type: "text", maxlength: "20", value: l.iso ?? "", placeholder: "ex. h7", autocomplete: "off" });
        refs.sens = h("p", { class: "libre-info" });
        refs.avert = h("p", { class: "libre-avert", hidden: true });
        refs.retirer = bouton("Retirer du tableau", () => retirerDuTableau(f));
        refs.retirer.title = "La flèche devient une liaison : elle reste dessinée mais n'a plus de ligne et ne compte plus dans le calcul";
        refs.retirer.hidden = true;
        const ecrire = (champs) => { if (ligneDe(f)) { etude.ecrireLigne(f.lien, champs); lireTableau(); dessiner(); } };
        refs.nom.addEventListener("input", () => ecrire({ nom: refs.nom.value }));
        refs.cote.addEventListener("input", () => ecrire({ cote: refs.cote.value }));
        refs.loi.addEventListener("change", () => ecrire({ loi: refs.loi.value }));
        refs.es.addEventListener("input", () => ecrire({ es: refs.es.value })); // saisir un écart efface la désignation ISO de la ligne
        refs.ei.addEventListener("input", () => ecrire({ ei: refs.ei.value }));
        refs.iso.addEventListener("change", () => ecrire({ iso: refs.iso.value })); // la désignation recalcule ES et EI
        F.append(h("div", { class: "libre-fiche-tete" }, h("strong", { texte: "Maillon" }), fermer),
          champ("Nom", refs.nom), champ("Cote (mm)", refs.cote),
          h("div", { class: "libre-deux" }, champ("ES (mm)", refs.es), champ("EI (mm)", refs.ei)),
          champ("Désignation ISO", refs.iso), champ("Loi", refs.loi), refs.sens, refs.avert,
          h("div", { class: "libre-actions" },
            bouton("Retourner", () => retourner(f)),
            bouton("Ouvrir la ligne", () => { if (ligneDe(f)) etude.montrerLigne(f.lien); }),
            refs.retirer,
            bouton("Supprimer", supprimerSelection, "libre-danger")));
      } else {
        F.setAttribute("aria-label", "Fiche du jeu");
        const c = cache.condition || {};
        refs.nom = h("input", { type: "text", maxlength: "80", value: c.nom ?? "", autocomplete: "off" });
        refs.jmin = h("input", { type: "text", inputmode: "decimal", value: c.jminTexte ?? "", placeholder: "aucune", autocomplete: "off" });
        refs.jmax = h("input", { type: "text", inputmode: "decimal", value: c.jmaxTexte ?? "", placeholder: "aucune", autocomplete: "off" });
        const poserC = (champs) => { if (etude.poserCondition) { etude.poserCondition(champs); lireTableau(); dessiner(); } };
        refs.nom.addEventListener("input", () => poserC({ nom: refs.nom.value }));
        refs.jmin.addEventListener("input", () => poserC({ jmin: refs.jmin.value }));
        refs.jmax.addEventListener("input", () => poserC({ jmax: refs.jmax.value }));
        refs.sens = h("p", { class: "libre-info" });
        F.append(h("div", { class: "libre-fiche-tete" }, h("strong", { texte: "Jeu (cote condition)" }), fermer),
          champ("Nom", refs.nom), h("div", { class: "libre-deux" }, champ("Jmin (mm)", refs.jmin), champ("Jmax (mm)", refs.jmax)), refs.sens,
          h("div", { class: "libre-actions" },
            bouton("Retourner", () => retourner(null)),
            bouton("Ouvrir les champs du jeu", () => etude.montrerCondition()),
            bouton("Supprimer", supprimerSelection, "libre-danger")));
      }
      majFiche();
      F.hidden = false;
      positionnerFiche(ancre);
    }
    function positionnerFiche(ancre) {
      const F = ui.fiche;
      const sc = ui.scene.getBoundingClientRect();
      const ax = ancre ? ancre.x : sc.left + sc.width / 2, ay = ancre ? ancre.y : sc.top + 40;
      const x = bornes(ax - sc.left + 14, 4, Math.max(4, sc.width - F.offsetWidth - 4));
      const y = bornes(ay - sc.top + 14, 4, Math.max(4, sc.height - F.offsetHeight - 4));
      F.style.left = x + "px"; F.style.top = y + "px";
      F.focus({ preventScroll: true });
    }

    // Parties de la fiche qui suivent le tableau et le dessin (jamais un champ que l'utilisateur est en train de saisir).
    function majFiche() {
      if (!ui || ui.fiche.hidden || !ui.ficheRefs || !selection) return;
      const r = ui.ficheRefs;
      const poser = (champ, v) => { if (champ && document.activeElement !== champ && champ.value !== String(v ?? "")) champ.value = String(v ?? ""); };
      if (selection.type === "point") {
        const p = pointPar(selection.id);
        if (!p) { fermerFiche(); return; }
        poser(r.nom, p.nom);
        const { H } = dimensions();
        r.coord.textContent = etat.echelle
          ? `Position : x = ${fr(r2(p.x * etat.echelle))} mm, y = ${fr(r2((H - p.y) * etat.echelle))} mm (depuis le coin bas gauche du plan).`
          : `Position : x = ${Math.round(p.x)} px, y = ${Math.round(p.y)} px. Étalonnez le plan pour la lire en mm.`;
        const liens = etat.fleches.map((f, i) => [f, i]).filter(([f]) => f.de === p.id || f.vers === p.id);
        r.liens.replaceChildren();
        if (liens.length) {
          r.liens.append(h("span", { texte: "Flèches rattachées" }));
          for (const [f] of liens) {
            const l = ligneDe(f);
            const b = h("button", { type: "button", class: "secondaire petit", texte: `${texte(l && l.nom) || "Maillon"} (${nomPoint(f.de)} → ${nomPoint(f.vers)})` });
            b.addEventListener("click", () => selectionner({ type: "fleche", f }, null));
            r.liens.append(b);
          }
        }
      } else if (selection.type === "fleche") {
        const f = selection.f, l = ligneDe(f);
        if (f.liaison) {
          const m = pointPar(f.de) && pointPar(f.vers) ? calculer(f) : null;
          r.sens.textContent = `Liaison de ${nomPoint(f.de)} vers ${nomPoint(f.vers)} : elle n'a pas de ligne dans le tableau et ne compte pas dans le calcul.`
            + (m && !m.compte ? " Elle est perpendiculaire à l'axe : elle ne peut pas être un maillon." : "");
          if (r.rendre) r.rendre.hidden = !(m && m.compte);
          if (r.theorique && !r.theorique.hasAttribute("aria-invalid")) poser(r.theorique, fini(f.theorique) ? fr(f.theorique) : "");
          return;
        }
        if (!l) { fermerFiche(); return; }
        poser(r.nom, l.nom); poser(r.cote, l.cote); poser(r.loi, l.loi || "normale");
        poser(r.es, l.es); poser(r.ei, l.ei); poser(r.iso, l.iso);
        const m = pointPar(f.de) && pointPar(f.vers) ? calculer(f) : null;
        if (r.retirer) { const bc = boucleCourante(); r.retirer.hidden = !(bc && bc.horsBoucle.includes(etat.fleches.indexOf(f))); }
        r.sens.textContent = `Sens : ${l.sens === "-" ? "− (contre l'axe)" : "+ (dans le sens de l'axe)"}, de ${nomPoint(f.de)} vers ${nomPoint(f.vers)}. Lecture seule : « Retourner » inverse la flèche.`;
        r.avert.hidden = !(m && m.avertissement);
        r.avert.textContent = m ? m.avertissement : "";
      } else if (etat.jeu) {
        const c = cache.condition || {};
        poser(r.nom, c.nom); poser(r.jmin, c.jminTexte); poser(r.jmax, c.jmaxTexte);
        r.sens.textContent = `Jeu de ${nomPoint(etat.jeu.de)} vers ${nomPoint(etat.jeu.vers)}. Les mêmes valeurs se saisissent dans les champs de la cote condition.`;
      }
    }

    function retourner(f) {
      if (f) [f.de, f.vers] = [f.vers, f.de];
      else if (etat.jeu) [etat.jeu.de, etat.jeu.vers] = [etat.jeu.vers, etat.jeu.de];
      else return;
      recalculerTout(); // le sens des autres flèches peut changer avec le chemin de la boucle
      dessiner(); majFiche();
      memoriser();
      statut("Flèche retournée.");
    }

    // ----- dessin -----

    const ligneTexte = (f) => {
      if (f.liaison) return { nom: "liaison", cote: "", tol: "", libelle: "liaison" };
      const l = ligneDe(f);
      if (!l) return { nom: "Maillon", cote: "", tol: "", libelle: "Maillon" };
      const nom = texte(l.nom) || "Maillon", cote = texte(l.cote);
      const tol = texte(l.iso) || (texte(l.es) || texte(l.ei) ? `${texte(l.es) || 0} / ${texte(l.ei) || 0}` : "");
      return { nom, cote, tol, libelle: `${nom} : ${cote || "à saisir"}${tol ? ` (${tol})` : ""}`, court: tol ? `${nom} (${tol})` : nom };
    };

    // Valeur écrite sur la cote d'un maillon : texte de la ligne du tableau, sinon cote calculée par l'échelle, sinon « ? ».
    function valeurCote(f) {
      const l = ligneDe(f), saisie = l ? texte(l.cote) : "";
      if (saisie) { const mesuree = estMesuree(f); return { affiche: (mesuree ? "≈ " : "") + fr(saisie).slice(0, 14), editable: saisie, saisie: true, mesuree }; }
      const m = pointPar(f.de) && pointPar(f.vers) ? calculer(f) : null;
      return m && m.cote !== null ? { affiche: fr(m.cote), editable: String(m.cote), saisie: false } : { affiche: "?", editable: "", saisie: false };
    }
    // Géométrie de la cote d'une flèche, avec le centre de sa zone de valeur (k : unités du plan par pixel écran).
    function geoCote(f, k, affiche) {
      const a = pointPar(f.de), b = pointPar(f.vers);
      if (!a || !b) return null;
      const larg = Math.max(34, affiche.length * 7.2 + 12) * k, haut = 18 * k;
      const opts = { ecart: 3 * k, depassement: 5 * k, boite: [larg, haut], espace: 2 * k };
      // cotes parallèles : la ligne de cote suit l'axe et porte la projection ; sinon elle suit la flèche et porte sa longueur
      const g = etat.parallele !== false ? C.geometrieCoteAxe([a.x, a.y], [b.x, b.y], axeU(), DECALAGE_COTE * k, opts) : C.geometrieCote([a.x, a.y], [b.x, b.y], DECALAGE_COTE * k, opts);
      return g ? { ...g, larg, haut } : null;
    }
    const tactile = () => typeof matchMedia === "function" && matchMedia("(any-pointer: coarse)").matches;

    // Cote de dessin technique d'une flèche qui compte : traits de rappel, ligne de cote à pointes, valeur au milieu (cliquable).
    function dessinerCote(f, i, k, exp, sel, hors) {
      const val = valeurCote(f), geo = geoCote(f, k, val.affiche);
      if (!geo) return null;
      const lt = ligneTexte(f);
      const g = s("g", {
        class: "libre-cote" + (hors ? " libre-hors" : "") + (sel ? " libre-select" : "") + (val.saisie ? "" : " libre-cote-calculee") + (val.mesuree ? " libre-cote-mesuree" : ""),
        "data-k": exp ? null : "c:" + i, tabindex: exp ? null : "0", role: exp ? null : "button",
        "aria-label": exp ? null : `Cote ${lt.nom} ${val.affiche === "?" ? "à saisir" : fr(val.editable) + " mm" + (val.mesuree ? ", mesurée sur le plan" : "")}, Entrée pour modifier`,
      });
      const [x1, y1, x2, y2] = geo.ligne, [ux, uy] = geo.u, sw = 1.25 * k;
      for (const r of geo.rappels) g.append(s("line", { class: "libre-cote-trait", x1: r[0], y1: r[1], x2: r[2], y2: r[3], "stroke-width": sw }));
      g.append(s("line", { class: "libre-cote-trait", x1, y1, x2, y2, "stroke-width": sw }));
      const ht = Math.min(9 * k, geo.longueur / 3), aile = ht * 0.33; // pointes tournées vers l'extérieur, au contact des traits de rappel
      for (const [px, py, dx, dy] of [[x1, y1, ux, uy], [x2, y2, -ux, -uy]]) {
        g.append(s("path", { class: "libre-cote-pointe", d: `M${px} ${py}L${px + dx * ht - dy * aile} ${py + dy * ht + dx * aile}L${px + dx * ht + dy * aile} ${py + dy * ht - dx * aile}Z` }));
      }
      const [cx, cy] = geo.texte;
      if (!exp) { // zone de prise : au moins 44 px au doigt
        const pl = Math.max(geo.larg, 44 * k), ph = (tactile() ? 44 : 26) * k;
        g.append(s("rect", { class: "libre-cote-prise", x: cx - pl / 2, y: cy - ph / 2, width: pl, height: ph }));
      }
      g.append(s("rect", { class: "libre-cote-fond", x: cx - geo.larg / 2, y: cy - geo.haut / 2, width: geo.larg, height: geo.haut, rx: 3 * k, "stroke-width": k }),
        s("text", { class: "libre-cote-valeur", x: cx, y: cy + 4.3 * k, "font-size": 12.5 * k, "text-anchor": "middle", texte: val.affiche }));
      return g;
    }

    // Cote d'angle d'un maillon (non parallèle) : géométrie de l'arc, rayon constant en pixels écran (k : unités du plan par pixel écran).
    const texteDegres = (v) => fr(v).replace("-", "−") + "°";
    function geoAngle(f, k) {
      const a = pointPar(f.de), b = pointPar(f.vers);
      if (!a || !b || f.liaison) return null;
      const m = calculer(f);
      if (!m.compte || m.angle === 0) return null;
      const L = Math.hypot(b.x - a.x, b.y - a.y), rayon = Math.min(38 * k, L * 0.4);
      if (rayon < 12 * k) return null;
      const g = C.geometrieAngle([a.x, a.y], [b.x, b.y], axeU(), rayon, { ecartTexte: 15 * k, prolongement: 6 * k });
      return g ? { ...g, valeur: m.angle, libelle: texteDegres(m.angle), larg: Math.max(34, texteDegres(m.angle).length * 7.2 + 10) * k, haut: 18 * k } : null;
    }

    function dessinerAngle(f, i, k, exp, sel) {
      const geo = geoAngle(f, k);
      if (!geo) return null;
      const lt = ligneTexte(f), sw = 1.1 * k;
      const g = s("g", {
        class: "libre-angle" + (sel ? " libre-select" : ""),
        "data-k": exp ? null : "a:" + i, tabindex: exp ? null : "0", role: exp ? null : "button",
        "aria-label": exp ? null : `Angle ${lt.nom} ${fr(geo.valeur)} degrés, Entrée pour modifier`,
      });
      const [dx1, dy1, dx2, dy2] = geo.demiDroite;
      g.append(s("line", { class: "libre-angle-trait", x1: dx1, y1: dy1, x2: dx2, y2: dy2, "stroke-width": sw, "stroke-dasharray": `${4 * k} ${3 * k}` }),
        s("path", { class: "libre-angle-trait", d: `M${geo.debut[0]} ${geo.debut[1]}A${geo.rayon} ${geo.rayon} 0 0 ${geo.sweep} ${geo.fin[0]} ${geo.fin[1]}`, "stroke-width": sw }));
      const [cx, cy] = geo.texte;
      if (!exp) {
        const pl = Math.max(geo.larg, 44 * k), ph = (tactile() ? 44 : 26) * k;
        g.append(s("rect", { class: "libre-cote-prise", x: cx - pl / 2, y: cy - ph / 2, width: pl, height: ph }));
      }
      g.append(s("rect", { class: "libre-angle-fond", x: cx - geo.larg / 2, y: cy - geo.haut / 2, width: geo.larg, height: geo.haut, rx: 3 * k, "stroke-width": k }),
        s("text", { class: "libre-angle-valeur", x: cx, y: cy + 4.3 * k, "font-size": 12 * k, "text-anchor": "middle", texte: geo.libelle }));
      return g;
    }

    function fleche(g, a, b, k, large) { // trait + pointe dans le groupe g ; renvoie le point de bout de trait
      const dx = b.x - a.x, dy = b.y - a.y, len = Math.hypot(dx, dy);
      if (len < 1e-6) return null;
      const ux = dx / len, uy = dy / len;
      const ht = Math.min(12 * k, len / 2), aile = ht * 0.42;
      const bx = b.x - ux * ht, by = b.y - uy * ht;
      const trait = s("line", { class: "libre-trait", x1: a.x, y1: a.y, x2: bx, y2: by, "stroke-width": large * k });
      const pointe = s("path", { class: "libre-pointe", d: `M${b.x} ${b.y}L${bx - uy * aile} ${by + ux * aile}L${bx + uy * aile} ${by - ux * aile}Z` });
      g.append(trait, pointe);
      return { trait, ux, uy, len };
    }

    // dessous : l'étiquette passe sous le trait (côté opposé à la cote) ; taille : corps du texte en pixels écran.
    function etiquette(g, a, b, ux, uy, k, t, classe, dessous = false, taille = 13) {
      let nx = -uy, ny = ux;
      if (ny > 0) { nx = -nx; ny = -ny; } // l'étiquette passe au-dessus du trait
      if (dessous) { nx = -nx; ny = -ny; }
      const d = dessous ? taille + 1 : 13;
      const x = (a.x + b.x) / 2 + nx * d * k, y = (a.y + b.y) / 2 + ny * d * k + (dessous ? 0.35 * taille * k : 0);
      g.append(s("text", { class: "libre-etiquette " + classe, x, y, "font-size": taille * k, "stroke-width": 3.5 * k, "text-anchor": "middle", texte: t }));
    }

    // Étiquette du jeu : décalée perpendiculairement au trait, du côté opposé aux cotes de longueur voisines, sur un fond opaque.
    function etiquetteJeu(g, a, b, ux, uy, k, t) {
      let nx = -uy, ny = ux;
      if (ny > 0) { nx = -nx; ny = -ny; }
      const m = [(a.x + b.x) / 2, (a.y + b.y) / 2];
      const voisins = [];
      for (const f of etat.fleches) {
        if (f.liaison) continue;
        const geo = geoCote(f, k, "00");
        if (geo) voisins.push(geo.texte);
      }
      const cote = C.coteEtiquette(m, [nx, ny], voisins);
      const larg = (t.length * 7.5 + 10) * k, haut = 17 * k;
      // noms des maillons, sous leur flèche : une chaîne fermée met souvent le jeu sur la même ligne, l'étiquette s'écarte alors
      const noms = [];
      for (const f of etat.fleches) {
        const p = !f.liaison && pointPar(f.de), q = !f.liaison && pointPar(f.vers);
        const len = p && q ? Math.hypot(q.x - p.x, q.y - p.y) : 0;
        if (!len) continue;
        let ux = -(q.y - p.y) / len, uy = (q.x - p.x) / len;
        if (uy < 0) { ux = -ux; uy = -uy; }
        noms.push([(p.x + q.x) / 2 + ux * 12 * k, (p.y + q.y) / 2 + uy * 12 * k, ligneTexte(f).court.length * 6 * k]);
      }
      let x, y;
      for (let d = 20; d <= 44; d += 12) {
        x = m[0] + nx * cote * d * k; y = m[1] + ny * cote * d * k;
        if (!noms.some(([px, py, l]) => Math.abs(px - x) < (larg + l) / 2 && Math.abs(py - y) < (haut + 12 * k) / 2)) break;
      }
      g.append(s("rect", { class: "libre-etiquette-fond-jeu", x: x - larg / 2, y: y - haut / 2 - 1.5 * k, width: larg, height: haut, rx: 3 * k }),
        s("text", { class: "libre-etiquette libre-etiquette-jeu", x, y: y + 3.5 * k, "font-size": 13 * k, "stroke-width": 3.5 * k, "text-anchor": "middle", texte: t }));
    }

    // Cote théorique d'une liaison : valeur dans un cadre rectangulaire, du côté opposé à l'étiquette, le long de la liaison.
    function cadreTheorique(g, a, b, ux, uy, k, t) {
      let nx = -uy, ny = ux;
      if (ny > 0) { nx = -nx; ny = -ny; } // normale de l'étiquette (au-dessus du trait) : le cadre passe de l'autre côté
      const larg = (t.length * 7.5 + 12) * k, haut = 18 * k;
      const decal = Math.abs(nx) * larg / 2 + Math.abs(ny) * haut / 2 + 6 * k;
      const cx = (a.x + b.x) / 2 - nx * decal, cy = (a.y + b.y) / 2 - ny * decal;
      g.append(s("g", { class: "libre-theorique" },
        s("rect", { x: cx - larg / 2, y: cy - haut / 2, width: larg, height: haut, "stroke-width": 1.5 * k }),
        s("text", { x: cx, y: cy + 4.5 * k, "font-size": 13 * k, "text-anchor": "middle", texte: t })));
    }

    // Un seul dessin par image, même si plusieurs évènements (pointeur, tableau) arrivent avant elle.
    function dessiner() {
      if (!ui || dessinAnime) return;
      const pret = () => { dessinAnime = 0; if (ui) dessinerMaintenant(); };
      dessinAnime = typeof requestAnimationFrame === "function" ? requestAnimationFrame(pret) : setTimeout(pret, 0);
    }
    function dessinerMaintenant() {
      if (!ui) return;
      const cleFocus = document.activeElement && ui.svg.contains(document.activeElement) ? document.activeElement.getAttribute("data-k") : null;
      const bc = peindre(ui.couches, 1 / zoomEcran(), null);
      if (cleFocus) {
        const retrouve = [...ui.svg.querySelectorAll("[data-k]")].find((n) => n.getAttribute("data-k") === cleFocus);
        if (retrouve) retrouve.focus({ preventScroll: true });
      }
      majEtat(bc);
      placerSaisie();
      if (longueur && longueur.depart !== chaine) fermerLongueur(); // chaîne finie ou changée (historique, fichier) : saisie abandonnée
      ui.boutonSupprimer.disabled = !selection;
    }

    // Peint le plan dans les couches (fond, étalon, flèches, points) avec le facteur k (unités du plan par pixel écran).
    // exp : null à l'écran ; { href } pour l'export en image (image de fond en data URL, rien de sélectionné, pas de zones de prise).
    function peindre(couches, k, exp) {
      const { L, H } = dimensions();
      for (const nom of ["fond", "etalon", "fleches", "points"]) couches[nom].replaceChildren();
      const tousChoisis = exp ? [] : choixCourant();
      const choisis = tousChoisis.filter(estPointChoix);

      // fond : image du plan, ou grille
      const href = exp ? exp.href : urlImage;
      if (href && etat.image) couches.fond.append(s("image", { href, x: 0, y: 0, width: L, height: H, class: "libre-image" }));
      else couches.fond.append(s("rect", { class: "libre-papier", x: 0, y: 0, width: L, height: H }), s("rect", { x: 0, y: 0, width: L, height: H, fill: "url(#libre-grille)" }));
      couches.fond.append(s("rect", { class: "libre-cadre", x: 0, y: 0, width: L, height: H, fill: "none", "stroke-width": k }));

      // étalonnage
      if (etat.etalon) {
        const [x1, y1, x2, y2, mm] = etat.etalon;
        const g = s("g", { class: "libre-etalon", "aria-hidden": "true" });
        const a = { x: x1, y: y1 }, b = { x: x2, y: y2 };
        g.append(s("line", { x1, y1, x2, y2, "stroke-width": 2 * k, "stroke-dasharray": `${6 * k} ${4 * k}` }),
          s("circle", { cx: x1, cy: y1, r: 3.5 * k }), s("circle", { cx: x2, cy: y2, r: 3.5 * k }));
        etiquette(g, a, b, (x2 - x1) / (Math.hypot(x2 - x1, y2 - y1) || 1), (y2 - y1) / (Math.hypot(x2 - x1, y2 - y1) || 1), k, `${fr(mm)} mm`, "libre-etiquette-etalon");
        couches.etalon.append(g);
      }

      // flèches
      const jeuOk = etat.jeu && pointPar(etat.jeu.de) && pointPar(etat.jeu.vers);
      const bc = boucleCourante();
      const hors = new Set(bc ? bc.horsBoucle : []), envers = new Set(bc ? bc.alEnvers : []);
      const cotes = []; // cotes posées par-dessus les flèches : leur valeur reste toujours cliquable
      etat.fleches.forEach((f, i) => {
        const a = pointPar(f.de), b = pointPar(f.vers);
        if (!a || !b) return;
        const sel = !exp && ((selection && selection.type === "fleche" && selection.f === f) || tousChoisis.includes(f));
        const lt = ligneTexte(f);
        const g = s("g", {
          class: "libre-fleche" + (f.liaison ? " libre-liaison" : hors.has(i) ? " libre-hors" : "") + (envers.has(i) ? " libre-envers" : "") + (sel ? " libre-select" : ""),
          "data-k": exp ? null : "f:" + i, tabindex: exp ? null : "0", role: exp ? null : "button",
          "aria-label": exp ? null : f.liaison ? `Liaison, de ${nomPoint(f.de)} vers ${nomPoint(f.vers)} : ne compte pas dans le calcul. Entrée : ouvrir la fiche.`
            : `Maillon ${lt.nom}, de ${nomPoint(f.de)} vers ${nomPoint(f.vers)}, cote ${lt.cote || "à saisir"}. Entrée : ouvrir la fiche.`,
        });
        if (!exp) g.append(s("line", { class: "libre-prise", x1: a.x, y1: a.y, x2: b.x, y2: b.y, "stroke-width": 16 * k }));
        const t = fleche(g, a, b, k, sel ? 3.5 : 2);
        if (!t) return;
        if (f.liaison) t.trait.setAttribute("stroke-dasharray", `${2 * k} ${5 * k}`);
        else if (envers.has(i)) t.trait.setAttribute("stroke-dasharray", `${7 * k} ${4 * k}`);
        if (f.liaison) etiquette(g, a, b, t.ux, t.uy, k, lt.libelle, "");
        else { // maillon : la valeur est portée par la cote ; le nom reste sous la flèche, plus petit
          etiquette(g, a, b, t.ux, t.uy, k, lt.court, "libre-etiquette-nom", true, 11);
          const c = dessinerCote(f, i, k, exp, sel, hors.has(i));
          if (c) cotes.push(c);
          const ang = dessinerAngle(f, i, k, exp, sel);
          if (ang) cotes.push(ang);
        }
        if (f.liaison && fini(f.theorique)) cadreTheorique(g, a, b, t.ux, t.uy, k, fr(f.theorique));
        couches.fleches.append(g);
      });

      // jeu (cote condition)
      if (jeuOk) {
        const a = pointPar(etat.jeu.de), b = pointPar(etat.jeu.vers);
        const sel = !exp && ((selection && selection.type === "jeu") || tousChoisis.includes(JEU_CHOIX));
        const g = s("g", { class: "libre-fleche libre-jeu" + (sel ? " libre-select" : ""), "data-k": exp ? null : "j", tabindex: exp ? null : "0", role: exp ? null : "button",
          "aria-label": exp ? null : `Jeu, de ${nomPoint(etat.jeu.de)} vers ${nomPoint(etat.jeu.vers)}. Entrée : ouvrir la fiche.` });
        if (!exp) g.append(s("line", { class: "libre-prise", x1: a.x, y1: a.y, x2: b.x, y2: b.y, "stroke-width": 16 * k }));
        const t = fleche(g, a, b, k, sel ? 4 : 2.75);
        if (t) {
          t.trait.setAttribute("stroke-dasharray", `${2 * k} ${3 * k}`);
          etiquetteJeu(g, a, b, t.ux, t.uy, k, texte(cache.condition && cache.condition.nom) || "Jeu");
        }
        couches.fleches.append(g);
      }
      couches.fleches.append(...cotes);

      // points
      for (const p of etat.points) {
        const sel = !exp && ((selection && selection.type === "point" && selection.id === p.id) || choisis.includes(p.id));
        const g = s("g", { class: "libre-point" + (sel ? " libre-select" : ""), "data-k": exp ? null : "p:" + p.id, tabindex: exp ? null : "0", role: exp ? null : "button",
          "aria-label": exp ? null : `Point ${p.nom || p.id}, x ${Math.round(p.x)}, y ${Math.round(p.y)}. Entrée : ouvrir la fiche, flèches du clavier : déplacer.` });
        if (!exp) g.append(s("circle", { class: "libre-prise", cx: p.x, cy: p.y, r: 11 * k }));
        g.append(s("circle", { class: "libre-rond", cx: p.x, cy: p.y, r: (sel ? 6.5 : 5) * k, "stroke-width": (sel ? 2.5 : 1.75) * k }),
          s("text", { class: "libre-etiquette libre-nom-point", x: p.x + 8 * k, y: p.y - 8 * k, "font-size": 13 * k, "stroke-width": 3.5 * k, texte: p.nom || p.id }));
        couches.points.append(g);
      }
      return bc;
    }

    // Jeu vertical ou oblique par rapport à l'axe choisi ; étalonnage trop court ('' sinon).
    function avertJeu() {
      const a = etat.jeu && pointPar(etat.jeu.de), b = etat.jeu && pointPar(etat.jeu.vers);
      const t = a && b ? C.avertissementJeu(etat.axe, [a.x, a.y], [b.x, b.y]) : "";
      return t && t.endsWith("?") ? t + " Voir le choix de l'axe." : t;
    }
    // Jeu dessiné en mm, projeté sur l'axe (null : plan non étalonné, jeu absent ou perpendiculaire à l'axe).
    function jeuDessine(u) {
      const a = etat.jeu && pointPar(etat.jeu.de), b = etat.jeu && pointPar(etat.jeu.vers);
      if (!a || !b || !etat.echelle) return null;
      const m = C.maillonDeFleche([a.x, a.y], [b.x, b.y], etat.echelle, u || axeU(), { parallele: true, arrondi: null });
      return m.compte ? (m.sens === "+" ? 1 : -1) * m.longueurMm : null;
    }
    // Boucle fermée dont le tableau ne donne pas le jeu dessiné (flèches hors boucle, cote retapée...) ; '' sinon.
    function avertSomme(bc) {
      if (!(bc && bc.ferme)) return "";
      const hors = bc.horsBoucle.filter((i) => etat.fleches[i] && !etat.fleches[i].liaison).length;
      const termes = cache.lignes.map((l) => ({ sens: l.sens, cote: nombre(l.cote), angle: angleNombre(l.angle) }));
      return C.avertissementSomme(termes, jeuDessine(), tolCote(), hors);
    }
    function avertEtalon() {
      const q = etat.etalon;
      return etat.echelle && q ? C.avertissementEtalonnage([q[0], q[1]], [q[2], q[3]]) : "";
    }

    // Boucle de cotes, échelle et plan absent.
    function majEtat(bc) {
      if (!ui) return;
      const e = ui.etat;
      e.hidden = false;
      const hors = bc ? bc.horsBoucle.filter((i) => etat.fleches[i] && !etat.fleches[i].liaison).length : 0; // les liaisons ne comptent pas
      if (!etat.jeu || !pointPar(etat.jeu.de) || !pointPar(etat.jeu.vers)) {
        e.className = "libre-etat message info";
        e.textContent = "Pas de jeu : avec l'outil Jeu (J), tirez la flèche de la cote condition entre deux points.";
      } else if (bc && bc.ferme) {
        e.className = "libre-etat message succes";
        e.textContent = "Boucle fermée : les maillons relient les deux bouts du jeu."
          + (hors ? ` ${hors} flèche(s) hors boucle : comptées dans le calcul (en orange).` : "")
          + (bc.alEnvers.length ? ` ${bc.alEnvers.length} parcourue(s) à l'envers (en tirets).` : "");
      } else {
        e.className = "libre-etat message avertissement";
        e.textContent = `Boucle ouverte au point ${nomPoint(bc && bc.ouvertAu)}.`
          + (hors ? ` ${hors} flèche(s) hors boucle : comptées dans le calcul (en orange).` : "");
      }
      const jeuDouteux = avertJeu();
      if (jeuDouteux) { e.className = "libre-etat message avertissement"; e.textContent += " " + jeuDouteux; }
      const somme = avertSomme(bc);
      if (somme) { e.className = "libre-etat message avertissement"; e.textContent += " " + somme; }
      const court = avertEtalon();
      ui.echelle.textContent = etat.echelle
        ? `Échelle : 1 px = ${fr(Number(etat.echelle.toPrecision(4)))} mm. Les cotes se calculent d'après le dessin.${court ? " " + court : ""}`
        : "Plan non étalonné : les cotes restent à saisir. Étalonnez le plan (E) pour les calculer.";
      ui.absent.hidden = !(imageAbsente && etat.image);
      ui.absent.textContent = etat.image ? `Plan absent de ce navigateur : réimportez ${etat.image.nom}.` : "";
    }

    // Aperçu pendant un tirage : flèche élastique, cible mise en évidence, guide d'alignement ou d'angle.
    function tracerApercu(dep, v) {
      const t = ui.couches.temp;
      t.replaceChildren();
      const k = 1 / zoomEcran();
      const c = v.cible;
      if (c && c.type === "alignement") {
        const q = pointPar(c.id);
        if (q) t.append(s("line", { class: "libre-guide", x1: q.x, y1: q.y, x2: v.x, y2: v.y, "stroke-width": 1.5 * k, "stroke-dasharray": `${5 * k} ${4 * k}` }));
      } else if (c && c.type === "angle") {
        const dx = v.x - dep.x, dy = v.y - dep.y, len = Math.hypot(dx, dy) || 1, plus = 60 * k;
        t.append(s("line", { class: "libre-guide", x1: dep.x, y1: dep.y, x2: v.x + dx / len * plus, y2: v.y + dy / len * plus, "stroke-width": 1.5 * k, "stroke-dasharray": `${5 * k} ${4 * k}` }));
      }
      const g = s("g", { class: "libre-elastique" });
      const bout = fleche(g, dep, v, k, 2.25);
      if (bout) {
        const longueur = Math.hypot(v.x - dep.x, v.y - dep.y);
        const m = etat.echelle ? C.maillonDeFleche([dep.x, dep.y], [v.x, v.y], etat.echelle, axeU(), optionsCalcul()) : null; // cote selon le mode (projection si parallèle)
        const lib = m && m.cote !== null ? `${fr(m.cote)} mm` : `${Math.round(longueur)} px`;
        etiquette(g, dep, v, bout.ux, bout.uy, k, lib + (c && c.type === "angle" ? ` · ${Math.round(c.angle)}°` : ""), "libre-etiquette-apercu");
      }
      if (c && c.type === "point") {
        const q = pointPar(c.id);
        if (q) g.append(s("circle", { class: "libre-cible", cx: q.x, cy: q.y, r: 11 * k, "stroke-width": 2.5 * k, fill: "none" }));
      } else g.append(s("circle", { class: "libre-bout", cx: v.x, cy: v.y, r: 3.5 * k }));
      t.append(g);
    }
    const effacerApercu = () => { if (ui) ui.couches.temp.replaceChildren(); };

    function tracerEtalonnageEnCours(p) {
      if (!ui) return;
      const t = ui.couches.temp, k = 1 / zoomEcran();
      t.replaceChildren();
      if (!etalon1) return;
      const fin = etalon2 || p;
      const g = s("g", { class: "libre-etalon", "aria-hidden": "true" });
      g.append(s("circle", { cx: etalon1[0], cy: etalon1[1], r: 4 * k }));
      if (fin) {
        g.append(s("line", { x1: etalon1[0], y1: etalon1[1], x2: fin[0], y2: fin[1], "stroke-width": 2 * k, "stroke-dasharray": `${6 * k} ${4 * k}` }),
          s("circle", { cx: fin[0], cy: fin[1], r: 4 * k }));
      }
      t.append(g);
    }

    // ----- vue : zoom et déplacement -----

    const poserVue = () => ui.svg.setAttribute("viewBox", `${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
    function ajuster() {
      if (!ui) return;
      const { L, H } = dimensions();
      const r = ui.svg.getBoundingClientRect();
      const ratio = r.width > 0 && r.height > 0 ? r.width / r.height : L / H;
      if (L / H > ratio) { vb = { x: 0, y: (H - L / ratio) / 2, w: L, h: L / ratio }; }
      else { vb = { x: (L - H * ratio) / 2, y: 0, w: H * ratio, h: H }; }
      poserVue();
      dessiner();
    }
    function zoomerEn(p, facteur) {
      const { L } = dimensions();
      const w = bornes(vb.w * facteur, L / 60, L * 6);
      const f = w / vb.w;
      vb = { x: p[0] - (p[0] - vb.x) * f, y: p[1] - (p[1] - vb.y) * f, w, h: vb.h * f };
      poserVue();
      dessiner();
    }
    const zoomerCentre = (facteur) => zoomerEn([vb.x + vb.w / 2, vb.y + vb.h / 2], facteur);
    function deplacerVue(dxEcran, dyEcran) {
      const k = zoomEcran();
      vb = { ...vb, x: vb.x - dxEcran / k, y: vb.y - dyEcran / k };
      poserVue();
    }

    // Pincement à deux doigts : zoom autour du milieu des doigts, et la vue suit le déplacement de ce milieu.
    function demarrerPincement() {
      annulerPourPincement();
      const [a, b] = [...pointeurs.entries()].slice(0, 2);
      pincement = { ids: [a[0], b[0]], d: Math.hypot(a[1].x - b[1].x, a[1].y - b[1].y), mx: (a[1].x + b[1].x) / 2, my: (a[1].y + b[1].y) / 2 };
      apresPincement = true;
      for (const id of pincement.ids) { try { ui.svg.setPointerCapture(id); } catch (err) { /* capture refusée : le suivi continue sans elle */ } }
    }
    function majPincement() {
      const a = pointeurs.get(pincement.ids[0]), b = pointeurs.get(pincement.ids[1]);
      if (!a || !b) return;
      const d = Math.hypot(a.x - b.x, a.y - b.y), mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      if (d >= 10 && pincement.d >= 10) zoomerEn(versPlan({ clientX: pincement.mx, clientY: pincement.my }), pincement.d / d);
      deplacerVue(mx - pincement.mx, my - pincement.my);
      pincement.d = d; pincement.mx = mx; pincement.my = my;
    }
    // Un doigt de plus arrive : le geste du premier doigt (appui long, tirage, déplacement de point) est abandonné sans rien créer.
    function annulerPourPincement() {
      if (!geste) return;
      if (geste.type === "deplace" && geste.orig) {
        const p = pointPar(geste.id);
        if (p) { p.x = geste.orig.x; p.y = geste.orig.y; recalculerTout(); dessiner(); majFiche(); }
      }
      annulerGeste();
    }
    // Doigt ou souris perdu (annulé par le système, capture retirée) : le doigt est oublié, le geste qu'il menait est abandonné.
    function abandonnerPointeur(e) {
      oublierPointeur(e);
      if (geste && geste.pid === e.pointerId) annulerPourPincement();
    }
    function oublierPointeur(e) {
      if (e.pointerType === "mouse") return;
      pointeurs.delete(e.pointerId);
      if (pincement && pointeurs.size < 2) {
        for (const id of pincement.ids) { try { ui.svg.releasePointerCapture(id); } catch (err) { /* déjà relâché */ } }
        pincement = null;
      }
      if (pointeurs.size === 0) { apresPincement = false; pincement = null; }
    }

    // Molette : seul Ctrl + molette (pincement d'un pavé tactile) zoome. Les deux doigts glissés sur le pavé et la molette de souris
    // font défiler la page, comme partout ailleurs : on ne les intercepte pas. Zoom aussi par les boutons + / − et le clavier.
    function surMolette(e) {
      if (!e.ctrlKey) return;
      e.preventDefault();
      const u = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 400 : 1;
      zoomerEn(versPlan(e), Math.exp(e.deltaY * u * 0.01));
    }

    // ----- outils et gestes -----

    const INFOS_OUTILS = {
      dessiner: "Dessiner : clic : départ, clic : fin de la flèche (ou taper sa longueur puis Entrée), Échap : terminer. Maj : suivre l'axe.",
      jeu: "Jeu : clic : départ, clic : fin de la flèche du jeu, Échap : annuler. Maj : suivre l'axe.",
      cotation: "Outil Cotation : cliquez deux points ; la cote de la flèche qui les relie s'ouvre (la flèche est créée si elle n'existe pas). Échap : quitter.",
      etalonner: "Outil Étalonner : cliquez deux points dont vous connaissez la distance réelle.",
      deplacer: "Outil Déplacer : glissez un point pour le déplacer, ou le fond pour déplacer la vue ; Maj ou Ctrl + glisser sur le fond : sélectionner au rectangle.",
    };
    function setOutil(nom) {
      if (outil !== nom) annulerEtalonnage();
      fermerEdition(false);
      fermerLongueur();
      outil = nom;
      chaine = null;
      annulerGeste();
      majUI();
      statut(INFOS_OUTILS[nom]);
    }

    function annulerEtalonnage() {
      etalon1 = etalon2 = null;
      cotation1 = null;
      if (ui) { ui.etalonnage.hidden = true; effacerApercu(); }
    }
    function annulerGeste() {
      if (!geste) return false;
      clearTimeout(geste.minuteur);
      try { ui.svg.releasePointerCapture(geste.pid); } catch (e) { /* déjà relâché */ }
      geste = null;
      effacerApercu();
      return true;
    }

    function cibleDe(e) {
      const n = e.target && e.target.closest ? e.target.closest("[data-k]") : null;
      if (!n || !ui.svg.contains(n)) return null;
      const cle = n.getAttribute("data-k");
      if (cle.startsWith("p:")) return pointPar(cle.slice(2)) ? { type: "point", id: cle.slice(2) } : null;
      if (cle.startsWith("f:")) { const f = etat.fleches[Number(cle.slice(2))]; return f ? { type: "fleche", f } : null; }
      if (cle.startsWith("c:")) { const f = etat.fleches[Number(cle.slice(2))]; return f ? { type: "cote", f } : null; }
      if (cle.startsWith("a:")) { const f = etat.fleches[Number(cle.slice(2))]; return f ? { type: "angle", f } : null; }
      return cle === "j" ? { type: "jeu" } : null;
    }

    // Clic gauche sur le vide, clic droit, appui long ou bouton « Point » : pose un point à la position aimantée (ou sélectionne celui qui s'y trouve).
    function poserOuSelectionner(p, e) {
      const v = C.aimanter(p, null, etat.points, options(e));
      if (v.cible && v.cible.type === "point") {
        selectionner({ type: "point", id: v.cible.id }, null, false);
        statut(`Point ${nomPoint(v.cible.id)} sélectionné.`);
        return;
      }
      const q = creerPoint(v.x, v.y);
      if (!q) return;
      selection = { type: "point", id: q.id };
      fermerFiche();
      dessiner();
      memoriser();
      statut(`Point ${q.nom} posé.`);
    }

    function surPointerDown(e) {
      if (e.pointerType === "touch") {
        if (e.isPrimary) { pointeurs.clear(); pincement = null; apresPincement = false; } // aucun autre doigt n'est posé : rien ne peut rester bloqué
        pointeurs.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (pointeurs.size >= 2 || apresPincement) {
          if (pointeurs.size === 2 && !pincement) demarrerPincement();
          e.preventDefault();
          return;
        }
      }
      if (e.button === 2) { e.preventDefault(); if (chaine) { terminerChaine(); return; } if (!geste) poserOuSelectionner(versPlan(e), e); return; }
      if (e.button !== 0 || geste) return;
      fermerLongueur();
      const cible = cibleDe(e);
      geste = { pid: e.pointerId, x0: e.clientX, y0: e.clientY, p0: versPlan(e), cible, bouge: false, type: null, vb0: { ...vb }, echelle0: zoomEcran(), viseur: null, maj: e.shiftKey || e.ctrlKey || e.metaKey };
      try { ui.svg.setPointerCapture(e.pointerId); } catch (err) { /* capture refusée : le geste reste suivi sans elle */ }
      if (e.pointerType !== "mouse") {
        geste.minuteur = setTimeout(() => { // appui long = clic droit
          if (!geste || geste.bouge) return;
          geste.bouge = true; geste.type = "long";
          if (geste.cible && geste.cible.type === "cote") ouvrirEdition(geste.cible.f); // appui long sur une valeur de cote : la modifier
          else if (geste.cible && geste.cible.type === "angle") ouvrirEdition(geste.cible.f, { angle: true }); // idem pour un angle
          else poserOuSelectionner(geste.p0, e);
        }, DELAI_LONG);
      }
    }

    function demarrerGeste(e) {
      const g = geste, c = g.cible;
      if (c && c.type === "point" && (outil === "dessiner" || outil === "jeu" || outil === "cotation")) g.type = "tirage";
      else if (c && c.type === "point" && outil === "deplacer") { const q = pointPar(c.id); g.type = "deplace"; g.id = c.id; g.orig = q ? { x: q.x, y: q.y } : null; selection = { type: "point", id: c.id }; fermerFiche(); }
      else if (!c && outil === "deplacer" && g.maj) g.type = "rectangle"; // Maj ou Ctrl + glisser sur le fond
      else g.type = "vue";
    }

    function tracerRectangle(a, b) {
      ui.couches.temp.replaceChildren(s("rect", { class: "libre-rectangle", x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]),
        width: Math.abs(b[0] - a[0]), height: Math.abs(b[1] - a[1]), "stroke-width": 1.5 / zoomEcran() }));
    }
    // Ajoute à la sélection les points, flèches et jeu entièrement dans le rectangle.
    function selectionnerRectangle(a, b) {
      const r = C.elementsDansRectangle(etat.points, etat.fleches, etat.jeu, a, b);
      const dedans = [...r.points, ...r.fleches.map((i) => etat.fleches[i]), ...(r.jeu ? [JEU_CHOIX] : [])];
      if (!dedans.length) { statut("Rien n'est entièrement dans le rectangle."); return; }
      let avant = choixCourant();
      if (!avant.length && selection) avant = [elementDeSelection(selection)];
      multi = [...new Set([...avant, ...dedans])];
      selection = selectionDe(multi[multi.length - 1]);
      fermerFiche(); dessiner();
      ui.svg.focus({ preventScroll: true });
      statut(`${multi.length} élément(s) choisi(s). Suppr supprime la sélection ; Maj ou Ctrl + clic pour en ajouter ou en retirer.`);
    }

    function surPointerMove(e) {
      if (!ui) return;
      dernierClient = { clientX: e.clientX, clientY: e.clientY };
      if (e.pointerType === "touch" && pointeurs.has(e.pointerId)) {
        pointeurs.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (pincement) { majPincement(); return; }
        if (apresPincement) return;
      }
      if (!geste) {
        if (outil === "etalonner" && etalon1 && !etalon2) {
          const v = C.aimanter(versPlan(e), null, etat.points, options(e));
          tracerEtalonnageEnCours([v.x, v.y]);
        } else if (outil === "cotation" && cotation1) { // aperçu comme l'outil Dessiner
          const dep = pointPar(cotation1);
          if (dep) tracerApercu(dep, C.aimanter(versPlan(e), [dep.x, dep.y], etat.points.filter((q) => q.id !== dep.id), options(e)));
        } else if (chaine) { apercuChaine(e); placerLongueur(); }
        return;
      }
      if (e.pointerId !== geste.pid) return;
      const d = Math.hypot(e.clientX - geste.x0, e.clientY - geste.y0);
      if (!geste.bouge) {
        if (geste.minuteur && d > SEUIL_LONG) { clearTimeout(geste.minuteur); geste.minuteur = 0; }
        if (d <= SEUIL_GLISSE || geste.type === "long") return;
        geste.bouge = true;
        clearTimeout(geste.minuteur);
        demarrerGeste(e);
      }
      if (geste.type === "tirage") {
        const dep = pointPar(geste.cible.id);
        if (!dep) { annulerGeste(); return; }
        const autres = etat.points.filter((q) => q.id !== dep.id);
        geste.viseur = C.aimanter(versPlan(e), [dep.x, dep.y], autres, options(e));
        tracerApercu(dep, geste.viseur);
      } else if (geste.type === "deplace") {
        const p = pointPar(geste.id);
        if (!p) { annulerGeste(); return; }
        const autres = etat.points.filter((q) => q.id !== p.id);
        const v = C.aimanter(versPlan(e), null, autres, options(e));
        const { L, H } = dimensions();
        p.x = r2(bornes(v.x, 0, L)); p.y = r2(bornes(v.y, 0, H));
        dessiner(); majFiche();
        if (!planAnime) planAnime = requestAnimationFrame(() => { planAnime = 0; if (geste && geste.type === "deplace") recalculerTout(false); });
      } else if (geste.type === "rectangle") {
        tracerRectangle(geste.p0, versPlan(e));
      } else if (geste.type === "vue") {
        vb = { ...vb, x: geste.vb0.x - (e.clientX - geste.x0) / geste.echelle0, y: geste.vb0.y - (e.clientY - geste.y0) / geste.echelle0 };
        poserVue();
      }
    }

    function surPointerUp(e) {
      oublierPointeur(e);
      if (!geste || e.pointerId !== geste.pid) return;
      const g = geste;
      annulerGeste();
      if (g.type === "long") return;
      if (!g.bouge) { clic(g, e); return; }
      if (g.type === "tirage") finirTirage(g);
      else if (g.type === "rectangle") selectionnerRectangle(g.p0, versPlan(e));
      else if (g.type === "deplace") {
        const p = pointPar(g.id);
        if (p) { recalculerTout(); dessiner(); majFiche(); majOrphelins(); memoriser(); statut(`Point ${p.nom} déplacé.`); }
      }
    }

    // Appui sans glissement : selon l'outil et l'objet touché.
    function clic(g, e) {
      const c = g.cible, ancre = { x: e.clientX, y: e.clientY };
      if (outil === "etalonner") { clicEtalonnage(g.p0, e); return; }
      if (c && c.type === "cote") { clicCote(c.f, e); return; }
      if (c && c.type === "angle") { clicCote(c.f, e, true); return; }
      if (outil === "cotation") { clicCotation(g.p0, e, c); return; }
      if (!c && outil === "deplacer" && !modePoint) { // double appui (ou double clic) sur le fond : voir tout le plan
        const t = e.timeStamp, d = derniereTape;
        if (d && t - d.t < 400 && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 30) { derniereTape = null; ajuster(); statut("Vue ajustée au plan."); return; }
        derniereTape = { t, x: e.clientX, y: e.clientY };
      }
      if (!c && modePoint) { poserOuSelectionner(g.p0, e); return; } // bouton Point : le clic gauche sur le vide pose un point
      const enChaine = (outil === "dessiner" || outil === "jeu") && chaine && pointPar(chaine);
      if ((outil === "dessiner" || outil === "jeu") && (!c || c.type === "point") && (enChaine || !(c && (e.ctrlKey || e.metaKey || e.shiftKey)))) { clicLigne(g.p0, e, c); return; } // clic-clic
      if (c && (c.type === "point" || c.type === "fleche" || c.type === "jeu") && (e.shiftKey || e.ctrlKey || e.metaKey)) { basculerMulti(c.type === "point" ? c.id : c.type === "fleche" ? c.f : JEU_CHOIX); return; } // Maj ou Ctrl + clic : choisir plusieurs éléments
      if (c && c.type === "point") { selectionner({ type: "point", id: c.id }, ancre); return; }
      if (c && c.type === "fleche") { selectionner({ type: "fleche", f: c.f }, ancre); return; }
      if (c && c.type === "jeu") { selectionner({ type: "jeu" }, ancre); return; }
      deselectionner();
    }

    function basculerMulti(item) {
      let cur = choixCourant();
      const base = elementDeSelection(selection);
      if (!cur.length && base !== undefined && base !== item) cur = [base];
      multi = cur.includes(item) ? cur.filter((x) => x !== item) : [...cur, item];
      selection = multi.length ? selectionDe(multi[multi.length - 1]) : null;
      fermerFiche(); dessiner();
      const pts = multi.filter(estPointChoix);
      statut(multi.length === 2 && pts.length === 2 ? `Points ${nomPoint(multi[0])} et ${nomPoint(multi[1])} choisis : touche F pour tirer la flèche du premier vers le second, ou Suppr pour les supprimer.`
        : `${multi.length} élément(s) choisi(s). Maj ou Ctrl + clic pour en ajouter ou en retirer ; Suppr supprime la sélection ; avec deux points, F tire la flèche du premier vers le second.`);
    }

    // Touche F : flèche (maillon) du premier vers le second des deux points choisis.
    function flecheDesPointsChoisis() {
      const m = multiCourant();
      if (m.length !== 2) { statut("Touche F : choisissez d'abord deux points (Maj ou Ctrl + clic) ; la flèche ira du premier vers le second."); return; }
      finirMaillon(m[0], m[1]);
    }

    // Touche P : point à la dernière position du pointeur sur le plan, ou au centre de la vue.
    function poserAuPointeur(e) {
      const p = dernierClient ? versPlan(dernierClient) : [vb.x + vb.w / 2, vb.y + vb.h / 2];
      poserOuSelectionner(p, e);
    }

    function finirTirage(g) {
      const dep = pointPar(g.cible.id), v = g.viseur;
      if (!dep || !v) return;
      if (Math.hypot(v.x - dep.x, v.y - dep.y) < 1) { statut("Flèche trop courte : rien n'a été créé."); return; }
      let versId;
      if (v.cible && v.cible.type === "point") versId = v.cible.id;
      else { const q = creerPoint(v.x, v.y); if (!q) return; versId = q.id; }
      if (versId === dep.id) return;
      chaine = null;

      if (outil === "cotation") { cotationEntre(dep.id, versId); return; }
      if (outil === "jeu") { finirJeu(dep.id, versId); return; }
      finirMaillonEtalonne(dep.id, versId);
    }

    function finirJeu(depId, versId) {
      etat.jeu = { de: depId, vers: versId };
      selection = { type: "jeu" };
      fermerFiche();
      recalculerTout();
      dessiner(); majOrphelins();
      memoriser();
      const douteux = avertJeu();
      statut(`Jeu tracé de ${nomPoint(depId)} vers ${nomPoint(versId)}. Ses champs : fiche du jeu, « Ouvrir les champs du jeu ».${douteux ? " " + douteux : ""}`);
      if (douteux) etude.message(douteux, "avertissement");
    }

    // Maillon de la flèche tracée à la souris ; plan non étalonné : la cote reste vide et l'étude demande de la compléter, on propose l'étalonnage tout de suite.
    // enChaine : une chaîne clic-clic continue ; on ne change pas d'outil, la bannière propose le bouton « Étalonner ».
    function finirMaillonEtalonne(depId, versId, enChaine = false, saisie = null) {
      const cree = finirMaillon(depId, versId, saisie);
      if (cree && !etat.echelle && enChaine) {
        proposeEtalon = true;
        majUI();
        statut("Plan non étalonné : les cotes restent à saisir. Terminez la chaîne puis cliquez « Étalonner » dans la bannière.");
        etude.message("Plan non étalonné : étalonnez-le (deux points de distance connue) pour calculer les cotes.", "avertissement");
      } else if (cree && !etat.echelle) {
        setOutil("etalonner");
        statut("Plan non étalonné : cliquez deux points dont vous connaissez la distance réelle, les cotes se rempliront toutes seules.");
        etude.message("Plan non étalonné : étalonnez-le (deux points de distance connue) pour calculer les cotes.", "avertissement");
      }
      return cree;
    }

    // ----- clic-clic (outils Dessiner et Jeu) -----

    function terminerChaine() {
      if (!chaine) return;
      fermerLongueur();
      chaine = null; derniereTapeLigne = null;
      effacerApercu();
      statut("Chaîne terminée.");
    }

    // Aperçu élastique du point de départ au pointeur (sans bouton enfoncé). e : évènement du pointeur ou de la touche Maj.
    function apercuChaine(e) {
      const dep = chaine ? pointPar(chaine) : null;
      if (!dep) { chaine = null; effacerApercu(); return; }
      const client = dernierClient || e;
      if (!client || client.clientX === undefined) return;
      tracerApercu(dep, C.aimanter(versPlan(client), [dep.x, dep.y], etat.points.filter((q) => q.id !== dep.id), options(e)));
    }

    // ----- longueur saisie au clavier pendant le tracé -----

    function fermerLongueur() {
      const l = longueur;
      if (!l) return;
      longueur = null;
      l.input.remove();
    }
    // Le champ suit le pointeur (ou le point de départ si la position n'est pas connue), sans passer dessous.
    function placerLongueur() {
      if (!longueur || !ui) return;
      const m = ui.svg.getScreenCTM(), dep = pointPar(longueur.depart);
      if (!m || !dep) return;
      let c = dernierClient;
      if (!c) { const pt = ui.svg.createSVGPoint(); pt.x = dep.x; pt.y = dep.y; const q = pt.matrixTransform(m); c = { clientX: q.x, clientY: q.y }; }
      const r = ui.scene.getBoundingClientRect(), w = longueur.input.offsetWidth || 104, ha = longueur.input.offsetHeight || 32;
      longueur.input.style.left = bornes(c.clientX - r.left + 14 + w / 2, w / 2 + 2, Math.max(w / 2 + 2, r.width - w / 2 - 2)) + "px";
      longueur.input.style.top = bornes(c.clientY - r.top + 14 + ha / 2, ha / 2 + 2, Math.max(ha / 2 + 2, r.height - ha / 2 - 2)) + "px";
    }
    // Premier chiffre tapé pendant une chaîne de l'outil Dessiner.
    function ouvrirLongueur(premier) {
      const dep = chaine ? pointPar(chaine) : null;
      if (!dep) return;
      if (!etat.echelle) { statut("Plan non étalonné : étalonnez-le (outil Étalonner) avant de saisir une longueur au clavier."); return; }
      const input = h("input", { type: "text", inputmode: "decimal", class: "libre-cote-saisie libre-longueur-saisie", autocomplete: "off", spellcheck: "false",
        "aria-label": "Longueur du maillon, en mm. Entrée : créer le maillon dans la direction visée ; Échap : annuler." });
      input.value = premier;
      longueur = { input, depart: dep.id };
      input.addEventListener("input", () => input.removeAttribute("aria-invalid"));
      input.addEventListener("keydown", (e) => {
        e.stopPropagation(); // les raccourcis du plan (0, D, Suppr…) ne s'appliquent pas à la saisie
        if (e.key === "Enter") { e.preventDefault(); validerLongueur(e); }
        else if (e.key === "Escape") { e.preventDefault(); fermerLongueur(); ui.svg.focus({ preventScroll: true }); statut("Saisie de la longueur annulée."); }
        else if (e.key === "Tab") e.preventDefault();
      });
      input.addEventListener("blur", () => { if (longueur && longueur.input === input) fermerLongueur(); });
      ui.scene.append(input);
      placerLongueur();
      input.focus({ preventScroll: true });
      input.setSelectionRange(premier.length, premier.length);
      statut("Longueur en mm (virgule acceptée) : visez la direction puis Entrée ; Échap : annuler.");
    }
    function validerLongueur(e) {
      const { input, depart } = longueur;
      const refuser = (t) => { input.setAttribute("aria-invalid", "true"); statut(t); };
      const dep = pointPar(depart);
      if (!dep) { fermerLongueur(); return; }
      const n = nombre(input.value);
      if (typeof n !== "number" || !fini(n) || n <= 0) { refuser("Longueur invalide : saisissez un nombre positif en mm."); return; }
      const autres = etat.points.filter((q) => q.id !== dep.id);
      const v = dernierClient ? C.aimanter(versPlan(dernierClient), [dep.x, dep.y], autres, options(e)) : null;
      const q = v ? C.pointALongueur([dep.x, dep.y], [v.x, v.y], etat.echelle, axeU(), n, etat.parallele !== false) : null;
      if (!q) { refuser("Aucune direction visée : écartez le pointeur du point de départ."); return; }
      const { L, H } = dimensions(), x = r2(q[0]), y = r2(q[1]);
      if (x < 0 || x > L || y < 0 || y > H) { refuser(`${fr(n)} mm dans cette direction : le point sortirait du plan.`); return; }
      const deja = autres.find((p) => Math.hypot(p.x - x, p.y - y) * etat.echelle <= tolCote()); // sur un point existant : c'est lui (boucle refermée)
      let id = deja && deja.id;
      if (!id) { const p = creerPoint(x, y); if (!p) return; id = p.id; }
      fermerLongueur();
      ui.svg.focus({ preventScroll: true });
      derniereTapeLigne = null;
      if (finirMaillonEtalonne(dep.id, id, true, n)) chaine = id;
      apercuChaine(e);
    }

    // Clic gauche en Dessiner ou Jeu : un premier clic (point existant ou vide) pose le départ, le suivant termine la flèche.
    function clicLigne(p, e, c) {
      const dep = chaine ? pointPar(chaine) : null;
      let id;
      if (c && c.type === "point") id = c.id;
      else {
        const v = C.aimanter(p, dep ? [dep.x, dep.y] : null, etat.points, options(e));
        if (v.cible && v.cible.type === "point") id = v.cible.id;
        else {
          const q = creerPoint(v.x, v.y);
          if (!q) return;
          id = q.id;
          if (!dep) memoriser(); // premier point posé sur le vide : son propre pas d'historique ; le second est enregistré avec la flèche
        }
      }
      const prec = derniereTapeLigne;
      derniereTapeLigne = { t: e.timeStamp, x: e.clientX, y: e.clientY };
      if (!dep) {
        chaine = id; selection = { type: "point", id }; multi = [];
        fermerFiche(); dessiner();
        statut(`Point ${nomPoint(id)} : cliquez l'arrivée de la flèche (Échap : terminer).`);
        apercuChaine(e);
        return;
      }
      if (id === dep.id) {
        if (prec && e.timeStamp - prec.t < 450 && Math.hypot(e.clientX - prec.x, e.clientY - prec.y) < 30) terminerChaine(); // double clic : fin de chaîne, rien de créé
        else { statut(`Choisissez un autre point que ${nomPoint(id)}.`); apercuChaine(e); }
        return;
      }
      if (outil === "jeu") { chaine = null; derniereTapeLigne = null; finirJeu(dep.id, id); return; }
      const cree = finirMaillonEtalonne(dep.id, id, true);
      if (outil !== "dessiner") return; // l'étalonnage proposé a changé d'outil : la chaîne est finie
      if (cree) chaine = id; // l'arrivée devient le départ de la flèche suivante
      apercuChaine(e);
    }

    // Crée le maillon de depId vers versId (tirage à la souris ou touche F) et met le tableau et le dessin à jour.
    function finirMaillon(depId, versId, saisie = null) {
      const cree = creerMaillon(depId, versId, saisie);
      if (!cree) { dessiner(); return null; } // limite atteinte ou ligne refusée : le point créé reste visible
      multi = [];
      selection = { type: "fleche", f: cree.f };
      fermerFiche();
      recalculerTout();
      dessiner(); majOrphelins();
      memoriser();
      if (cree.f.liaison) {
        const t = `Liaison tracée de ${nomPoint(depId)} vers ${nomPoint(versId)} : perpendiculaire à l'axe, elle ne compte pas dans le calcul et n'a pas de ligne dans le tableau.`;
        statut(t);
        etude.message(t, "avertissement");
        return cree.f;
      }
      const lt = ligneTexte(cree.f);
      let indice = "";
      if (etat.parallele !== false && cree.m.angleDessin && !indiceAngleDonne) { indiceAngleDonne = true; indice = " Pour coter l'angle, activez le bouton Angle."; } // une fois par session
      const cote = saisie !== null ? saisie : cree.m.cote;
      statut(`Maillon ${lt.nom} créé de ${nomPoint(depId)} vers ${nomPoint(versId)}${cote !== null ? `, ${fr(cote)} mm` : ", cote à saisir"}.${cree.m.avertissement ? " Attention : " + cree.m.avertissement + "." : ""}${indice}`);
      if (cree.m.avertissement) etude.message(cree.m.avertissement.charAt(0).toUpperCase() + cree.m.avertissement.slice(1) + ".", "avertissement");
      return cree.f;
    }

    // ----- étalonnage -----

    function clicEtalonnage(p, e) {
      if (etalon2) return;
      const v = C.aimanter(p, null, etat.points, options(e));
      if (!etalon1) {
        etalon1 = [r2(v.x), r2(v.y)];
        tracerEtalonnageEnCours(null);
        statut("Premier point posé. Cliquez le second point de la longueur connue.");
      } else {
        etalon2 = [r2(v.x), r2(v.y)];
        tracerEtalonnageEnCours(etalon2);
        ui.etalonnage.hidden = false;
        ui.distance.value = "";
        ui.distance.focus({ preventScroll: true });
        statut("Saisissez la distance réelle entre les deux points, en mm.");
      }
    }
    function validerEtalonnage() {
      if (!etalon1 || !etalon2) return;
      const mm = nombre(ui.distance.value);
      if (typeof mm !== "number") { etude.message("Distance réelle : saisissez un nombre en mm.", "erreur"); statut("Distance réelle invalide."); ui.distance.focus(); return; }
      try {
        etat.echelle = C.etalonner(etalon1, etalon2, mm);
      } catch (err) { etude.message(err.message, "erreur"); statut(err.message); return; }
      etat.etalon = [etalon1[0], etalon1[1], etalon2[0], etalon2[1], mm];
      annulerEtalonnage();
      recalculerTout();
      outil = "dessiner";
      majUI(); dessiner(); majFiche();
      memoriser();
      ui.svg.focus({ preventScroll: true }); // le champ de distance disparaît : les raccourcis du plan restent actifs
      const court = avertEtalon();
      statut(`Plan étalonné : 1 px = ${fr(Number(etat.echelle.toPrecision(4)))} mm.${court ? " " + court : ""}`);
      if (court) etude.message(court, "avertissement");
    }

    // ----- cotes sur le plan : édition en place, cote pilotante, outil Cotation -----

    // Appui sur la valeur d'une cote : un double clic (ou double appui) la modifie ; avec l'outil Cotation, un seul suffit.
    function clicCote(f, e, angle = false) {
      const t = e.timeStamp, d = derniereTapeCote;
      if (outil === "cotation" || (d && d.f === f && d.angle === angle && t - d.t < 450 && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 30)) { derniereTapeCote = null; ouvrirEdition(f, { angle }); return; }
      derniereTapeCote = { t, f, angle, x: e.clientX, y: e.clientY };
      selection = { type: "fleche", f }; multi = [];
      fermerFiche(); dessiner();
      statut(angle ? "Double-clic sur l'angle pour le modifier (Entrée au clavier, appui long au doigt)." : "Double-clic sur la cote pour la modifier (Entrée au clavier, appui long au doigt).");
    }

    // Lignes du tableau qui ont une flèche, dans l'ordre du tableau (Tab passe à la cote suivante).
    const ordreCotes = () => etat.fleches.filter((f) => aLigne(f) && pointPar(f.de) && pointPar(f.vers))
      .sort((a, b) => cache.lignes.indexOf(ligneDe(a)) - cache.lignes.indexOf(ligneDe(b)));

    function focusCote(f) {
      if (!ui) return;
      const cle = "c:" + etat.fleches.indexOf(f);
      const n = [...ui.svg.querySelectorAll("[data-k]")].find((x) => x.getAttribute("data-k") === cle);
      (n || ui.svg).focus({ preventScroll: true });
    }

    // Zone de saisie posée sur la cote, dans le plan, pré-remplie et sélectionnée.
    function ouvrirEdition(f, opts = {}) {
      if (!ui || !aLigne(f) || !pointPar(f.de) || !pointPar(f.vers)) return false;
      const angle = !!opts.angle;
      if (angle && !geoAngle(f, 1 / zoomEcran())) return false;
      fermerEdition(false);
      if (!(selection && selection.type === "fleche" && selection.f === f)) { selection = { type: "fleche", f }; multi = []; fermerFiche(); dessiner(); }
      const val = valeurCote(f), lt = ligneTexte(f);
      const input = h("input", { type: "text", inputmode: "decimal", class: "libre-cote-saisie", autocomplete: "off", spellcheck: "false",
        "aria-label": angle ? `Angle ${lt.nom}, en degrés. Entrée : valider ; Échap : annuler.` : `Cote ${lt.nom}, en mm. Entrée : valider ; Échap : annuler ; Tab : cote suivante.` });
      input.value = angle ? fr(calculer(f).angle) : val.editable ? fr(val.editable) : "";
      edition = { f, input, t: Date.now(), angle };
      input.addEventListener("input", () => input.removeAttribute("aria-invalid"));
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); validerEdition(true); }
        else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); fermerEdition(true); statut(angle ? "Modification de l'angle annulée." : "Modification de la cote annulée."); }
        else if (e.key === "Tab" && angle) { e.preventDefault(); e.stopPropagation(); validerEdition(true); }
        else if (e.key === "Tab") {
          e.preventDefault(); e.stopPropagation();
          const liste = ordreCotes(), suivante = liste[liste.indexOf(f) + (e.shiftKey ? -1 : 1)];
          if (!validerEdition(false)) return;
          if (suivante && aLigne(suivante)) ouvrirEdition(suivante);
          else { focusCote(f); statut(e.shiftKey ? "Première cote du tableau." : "Dernière cote du tableau."); }
        }
      });
      input.addEventListener("blur", () => { // clic ailleurs : la valeur est validée ; invalide, la saisie se ferme sans rien modifier
        if (!edition || edition.input !== input) return;
        if (Date.now() - edition.t < 400) { setTimeout(() => { if (edition && edition.input === input) input.focus({ preventScroll: true }); }, 0); return; } // le doigt qui vient de l'ouvrir ne la ferme pas
        if (!validerEdition(false)) fermerEdition(false);
      });
      ui.scene.append(input);
      placerSaisie();
      input.focus({ preventScroll: true });
      input.select();
      if (!opts.garderStatut) statut(angle ? `Angle « ${lt.nom} » : saisissez la valeur en degrés (entre −90 et 90 exclus). Entrée : valider ; Échap : annuler.`
        : `Cote « ${lt.nom} » : saisissez la valeur en mm. Entrée : valider ; Échap : annuler ; Tab : cote suivante.`);
      return true;
    }

    function fermerEdition(rendreFocus) {
      const ed = edition;
      if (!ed) return;
      edition = null;
      ed.input.remove();
      if (rendreFocus) focusCote(ed.f);
    }

    // La zone de saisie suit sa cote (zoom, déplacement de la vue, flèche déplacée).
    function placerSaisie() {
      if (!edition || !ui) return;
      const { f, input } = edition;
      if (!etat.fleches.includes(f) || !aLigne(f)) { fermerEdition(false); return; }
      const m = ui.svg.getScreenCTM(), geo = edition.angle ? geoAngle(f, 1 / zoomEcran()) : geoCote(f, 1 / zoomEcran(), valeurCote(f).affiche);
      if (!m || !geo) { if (edition.angle) fermerEdition(false); return; }
      const pt = ui.svg.createSVGPoint();
      pt.x = geo.texte[0]; pt.y = geo.texte[1];
      const q = pt.matrixTransform(m), r = ui.scene.getBoundingClientRect();
      const w = input.offsetWidth || 104, ha = input.offsetHeight || 32;
      input.style.left = bornes(q.x - r.left, w / 2 + 2, Math.max(w / 2 + 2, r.width - w / 2 - 2)) + "px";
      input.style.top = bornes(q.y - r.top, ha / 2 + 2, Math.max(ha / 2 + 2, r.height - ha / 2 - 2)) + "px";
    }

    // Valide la saisie. Vrai : cote appliquée (la saisie est fermée). Faux : valeur invalide, bordure rouge, rien n'est modifié.
    function validerEdition(rendreFocus) {
      const ed = edition;
      if (!ed) return true;
      const { f, input } = ed;
      const n = nombre(input.value);
      if (ed.angle) {
        if (typeof n !== "number" || !fini(n) || Math.abs(n) >= 90) {
          input.setAttribute("aria-invalid", "true");
          statut(`Angle invalide : « ${String(input.value).trim().slice(0, 20)} ». Saisissez un nombre entre −90 et 90 exclus (en degrés) ; rien n'est modifié.`);
          return false;
        }
        fermerEdition(false);
        appliquerAngle(f, n);
        if (rendreFocus) focusAngle(f);
        return true;
      }
      if (typeof n !== "number" || !fini(n) || n <= 0) {
        input.setAttribute("aria-invalid", "true");
        statut(`Cote invalide : « ${String(input.value).trim().slice(0, 20)} ». Saisissez un nombre positif en mm (virgule ou point) ; rien n'est modifié.`);
        return false;
      }
      fermerEdition(false);
      if (!appliquerCote(f, n, false)) statut("Cote non modifiée : le maillon n'est plus sur le plan.");
      if (rendreFocus) focusCote(f);
      return true;
    }

    // Où mettre le point d'arrivée de f pour qu'elle mesure n mm : { nouveau: [x, y] } ou { raison } si le dessin ne peut pas suivre.
    function viserCote(f, n) {
      if (!etat.echelle) return { raison: "plan non étalonné : le dessin n'est pas déplacé" };
      const a = pointPar(f.de), b = pointPar(f.vers), u = axeU();
      const q = C.pointPourCote([a.x, a.y], [b.x, b.y], etat.echelle, u, n, etat.parallele !== false);
      if (!q) return { raison: "flèche de longueur nulle : le dessin n'est pas déplacé" };
      const { L, H } = dimensions(), nouveau = [r2(q[0]), r2(q[1])];
      if (nouveau[0] < 0 || nouveau[0] > L || nouveau[1] < 0 || nouveau[1] > H) return { raison: "le point sortirait du plan : le dessin n'est pas déplacé" };
      const m = C.maillonDeFleche([a.x, a.y], nouveau, etat.echelle, u, { ...optionsCalcul(), arrondi: null });
      if (!m.compte) return { raison: "la flèche deviendrait perpendiculaire à l'axe (liaison) : le dessin n'est pas déplacé" };
      return { nouveau };
    }

    // L'arrivée de f va en `nouveau` et emporte, de la même translation, les points qui en dépendent (pointsEntraines).
    // { positions: Map id -> [x, y], boucle } ou { raison } si un point entraîné sortirait du plan.
    function entrainer(f, nouveau) {
      const b = pointPar(f.vers), dx = nouveau[0] - b.x, dy = nouveau[1] - b.y;
      const e = C.pointsEntraines(etat.fleches, etat.fleches.indexOf(f));
      const { L, H } = dimensions(), positions = new Map();
      for (const id of e.ids) {
        const p = pointPar(id);
        if (!p) continue;
        const q = id === f.vers ? [nouveau[0], nouveau[1]] : [r2(p.x + dx), r2(p.y + dy)];
        if (q[0] < 0 || q[0] > L || q[1] < 0 || q[1] > H) return { raison: `le point ${nomPoint(id)}, entraîné, sortirait du plan : le dessin n'est pas déplacé` };
        positions.set(id, q);
      }
      return { positions, boucle: e.boucle };
    }
    function poser(positions) { for (const [id, q] of positions) { const p = pointPar(id); p.x = q[0]; p.y = q[1]; } }
    const texteEntraines = (r) => (r.positions && r.positions.size > 1 ? ` avec ${r.positions.size - 1} point(s) qui en dépendent`
      : r.boucle ? " (une boucle de flèches relie ses deux bouts : la flèche voisine absorbe le changement)" : "");

    const empreinteLigne = (g) => { const l = !g.liaison && aLigne(g) ? ligneDe(g) : null; return l ? [g.liaison, texte(l.cote), texte(l.sens), texte(l.angle)].join("|") : "liaison:" + !!g.liaison; };

    // Cote pilotante : la ligne du tableau reçoit n (mm) et le point d'arrivée de la flèche est déplacé pour qu'elle mesure n, dans la même direction
    // (projection sur l'axe si les cotes sont parallèles, longueur sinon). Les autres flèches qui partagent ce point sont recalculées.
    // depuisTableau : la ligne porte déjà n (saisie dans le tableau), rien n'y est écrit. Une seule étape d'historique. Renvoie null si la flèche a disparu.
    function appliquerCote(f, n, depuisTableau) {
      lireTableau();
      const l = ligneDe(f), a = pointPar(f.de), b = pointPar(f.vers);
      if (!l || f.liaison || !a || !b) return null;
      const lt = ligneTexte(f), nom = `Cote « ${lt.nom} » : ${fr(n)} mm`;
      const m0 = etat.echelle ? calculer(f) : null;
      const dejaBon = !!(m0 && m0.longueurMm !== null && Math.abs(m0.longueurMm - n) <= tolCote());
      if (!depuisTableau && dejaBon && nombre(l.cote) === n) { statut(nom + " : inchangée."); return { deplace: false, autres: 0 }; }
      let viser = dejaBon ? null : viserCote(f, n);
      if (viser && viser.nouveau) viser = entrainer(f, viser.nouveau); // les points qui dépendent de l'arrivée suivent : le jeu bouge
      const deplace = !!(viser && viser.positions);
      const avant = new Map(etat.fleches.map((g) => [g, empreinteLigne(g)]));
      if (!depuisTableau) etude.ecrireLigne(f.lien, { cote: String(n) });
      if (deplace) poser(viser.positions);
      f.coteEcrite = deplace || dejaBon ? n : null; // saisie telle quelle (sans arrondi) ; si le dessin ne suit pas, la cote reste « tapée à la main »
      f.mesuree = false; // cote saisie
      recalculerTout();
      let autres = 0;
      for (const [g, cle] of avant) if (g !== f && empreinteLigne(g) !== cle) autres++;
      selection = { type: "fleche", f }; multi = [];
      dessiner(); majOrphelins(); majFiche();
      memoriser();
      statut(deplace ? `${nom}, point ${nomPoint(f.vers)} déplacé${texteEntraines(viser)}.${autres ? ` ${autres} autre(s) maillon(s) modifié(s).` : ""}`
        : dejaBon ? `${nom}.` : `${nom} ${depuisTableau ? "dans le tableau" : "écrite dans le tableau"} ; ${viser.raison}.`);
      return { deplace, autres };
    }

    function focusAngle(f) {
      if (!ui) return;
      const cle = "a:" + etat.fleches.indexOf(f);
      const n = [...ui.svg.querySelectorAll("[data-k]")].find((x) => x.getAttribute("data-k") === cle);
      (n || ui.svg).focus({ preventScroll: true });
    }

    // Angle saisi : la flèche pivote autour de son point de départ en gardant sa longueur ; le champ angle du tableau est réécrit par recalculerTout().
    function appliquerAngle(f, n) {
      lireTableau();
      const a = pointPar(f.de), b = pointPar(f.vers);
      if (!a || !b || f.liaison || !aLigne(f)) return null;
      const nom = `Angle « ${ligneTexte(f).nom} » : ${fr(n)}°`;
      if (etat.parallele !== false) { statut("Les cotes sont parallèles à l'axe : pas d'angle à modifier."); return null; }
      if (Math.abs(n - calculer(f).angle) < 0.05) { statut(nom + " : inchangé."); return null; }
      const q = C.pointApresAngle([a.x, a.y], [b.x, b.y], n, axeU());
      if (!q) { statut("Angle non modifié : flèche de longueur nulle."); return null; }
      const { L, H } = dimensions(), nouveau = [r2(q[0]), r2(q[1])];
      if (nouveau[0] < 0 || nouveau[0] > L || nouveau[1] < 0 || nouveau[1] > H) { statut(nom + " : le point sortirait du plan, rien n'est modifié."); return null; }
      const ent = entrainer(f, nouveau);
      if (ent.raison) { statut(`${nom} : ${ent.raison}.`); return null; }
      const avant = new Map(etat.fleches.map((g) => [g, empreinteLigne(g)]));
      poser(ent.positions);
      recalculerTout();
      let autres = 0;
      for (const [g, cle] of avant) if (g !== f && empreinteLigne(g) !== cle) autres++;
      selection = { type: "fleche", f }; multi = [];
      dessiner(); majOrphelins(); majFiche();
      memoriser();
      statut(`${nom}, point ${nomPoint(f.vers)} déplacé${texteEntraines(ent)}.${autres ? ` ${autres} autre(s) maillon(s) modifié(s).` : ""}`);
      return { autres };
    }

    // Une cote retapée dans le tableau (plan étalonné) redessine la flèche ; une seule tentative par saisie, jamais pendant un geste de dessin.
    function synchroniserTableau() {
      if (geste) return;
      const remis = []; // sens ou angle retapé sur une ligne dessinée : le dessin les remet d'aplomb (recalculerTout), on le dit
      for (const f of etat.fleches) {
        const vu = vuSensAngle.get(f), l = aLigne(f) ? ligneDe(f) : null;
        if (!vu || !l) continue;
        const angle = angleNombre(l.angle);
        if (l.sens !== vu.sens || (angle !== vu.angle && angle !== 0)) { remis.push(`« ${ligneTexte(f).nom} »`); vuSensAngle.set(f, { sens: l.sens, angle }); }
      }
      if (remis.length) statut(`Le sens et l'angle d'un maillon dessiné suivent sa flèche : ${remis.join(", ")} remis d'aplomb. Pour les changer, déplacez les points sur le plan (l'angle : double-clic sur sa cote d'angle).`);
      if (!etat.echelle) return;
      for (const f of [...etat.fleches]) {
        if (!aLigne(f) || !pointPar(f.de) || !pointPar(f.vers) || !vuCote.has(f)) continue;
        const t = texte(ligneDe(f).cote);
        if (vuCote.get(f) === t) continue;
        vuCote.set(f, t);
        const v = nombre(t);
        if (typeof v !== "number" || !fini(v) || v <= 0) continue;
        const m = calculer(f);
        if (!m.compte || m.longueurMm === null || Math.abs(m.longueurMm - v) <= tolCote()) continue;
        appliquerCote(f, v, true);
      }
    }

    // Outil Cotation : deux clics (ou un glissement) entre deux points. Une flèche existe entre eux : sa cote s'ouvre ; sinon elle est créée.
    function clicCotation(p, e, c) {
      if (c && c.type === "fleche") { if (aLigne(c.f)) ouvrirEdition(c.f); else statut("Cette flèche est une liaison : elle n'a pas de cote."); return; }
      if (c && c.type === "jeu") return;
      const dep = cotation1 ? pointPar(cotation1) : null;
      let id;
      if (c && c.type === "point") id = c.id;
      else {
        const v = C.aimanter(p, dep ? [dep.x, dep.y] : null, etat.points, options(e));
        if (v.cible && v.cible.type === "point") id = v.cible.id;
        else {
          const q = creerPoint(v.x, v.y);
          if (!q) return;
          id = q.id;
          if (!dep) memoriser(); // premier point posé sur le vide : son propre pas d'historique ; le second est enregistré avec la flèche
        }
      }
      if (!dep) {
        cotation1 = id; selection = { type: "point", id }; multi = [];
        fermerFiche(); dessiner();
        statut(`Point ${nomPoint(id)} choisi : cliquez le second point.`);
        return;
      }
      if (id === dep.id) { statut(`Choisissez un autre point que ${nomPoint(id)}.`); return; }
      cotationEntre(dep.id, id);
    }

    function cotationEntre(aId, bId) {
      cotation1 = null; effacerApercu();
      const f = etat.fleches.find((g) => (g.de === aId && g.vers === bId) || (g.de === bId && g.vers === aId));
      if (f) {
        selection = { type: "fleche", f }; multi = [];
        fermerFiche(); dessiner();
        if (aLigne(f)) ouvrirEdition(f);
        else statut("Cette flèche est une liaison : elle n'a pas de cote.");
        return;
      }
      const cree = finirMaillon(aId, bId);
      if (cree && aLigne(cree)) ouvrirEdition(cree, { garderStatut: true });
    }

    // ----- clavier -----

    function ouvrirElement(n) { // Entrée ou Espace sur un point ou une flèche
      const cle = n.getAttribute("data-k"), r = n.getBoundingClientRect(), ancre = { x: r.left + r.width / 2, y: r.top + r.height / 2 };
      if (cle.startsWith("p:")) selectionner({ type: "point", id: cle.slice(2) }, ancre);
      else if (cle.startsWith("f:")) { const f = etat.fleches[Number(cle.slice(2))]; if (f) selectionner({ type: "fleche", f }, ancre); }
      else if (cle.startsWith("c:")) { const f = etat.fleches[Number(cle.slice(2))]; if (f) ouvrirEdition(f); }
      else if (cle.startsWith("a:")) { const f = etat.fleches[Number(cle.slice(2))]; if (f) ouvrirEdition(f, { angle: true }); }
      else selectionner({ type: "jeu" }, ancre);
    }

    function surClavier(e) {
      if (e.key === "Shift") { if (chaine) apercuChaine(e); return; } // Maj enfoncée ou relâchée : l'aperçu suit l'axe ou non
      if (chaine && e.key === "Enter") return; // Entrée pendant une chaîne : rien
      if (e.key === "Escape") {
        if (chaine) { terminerChaine(); e.preventDefault(); return; }
        if (annulerGeste() || etalon1 || cotation1) { annulerEtalonnage(); e.preventDefault(); statut("Annulé."); return; }
        if (ligneADessiner) { ligneADessiner = null; signatureOrphelins = ""; majOrphelins(); statut("Rattachement annulé."); e.preventDefault(); return; }
        if (outil === "cotation") { setOutil("dessiner"); e.preventDefault(); return; } // Échap quitte l'outil Cotation
        if (selection || !ui.fiche.hidden) { const cible = selection; deselectionner(); e.preventDefault(); if (cible) ui.svg.focus({ preventScroll: true }); }
        return;
      }
      if (e.target.closest("input, select, textarea") || e.ctrlKey || e.metaKey || e.altKey) return;
      if (chaine && outil === "dessiner" && /^[0-9.,]$/.test(e.key)) { ouvrirLongueur(e.key); e.preventDefault(); return; } // avant « 0 : ajuster »
      if (ui.svg.contains(e.target)) { // le plan a le focus : + et − zooment, 0 ajuste
        if (e.key === "+" || e.key === "=") { zoomerCentre(1 / 1.25); e.preventDefault(); return; }
        if (e.key === "-" || e.key === "_") { zoomerCentre(1.25); e.preventDefault(); return; }
        if (e.key === "0") { ajuster(); e.preventDefault(); return; }
      }
      if (e.key.toLowerCase() === "p") { poserAuPointeur(e); e.preventDefault(); return; }
      if (e.key.toLowerCase() === "f") { flecheDesPointsChoisis(); e.preventDefault(); return; }
      const outils = { d: "dessiner", j: "jeu", c: "cotation", e: "etalonner", v: "deplacer" };
      if (outils[e.key.toLowerCase()]) { setOutil(outils[e.key.toLowerCase()]); e.preventDefault(); return; }
      if ((e.key === "Delete" || e.key === "Backspace") && selection) {
        const surLePlan = ui.svg.contains(e.target) || e.target === ui.scene || e.target === ui.fiche || e.target === ui.zone; // pas sur un bouton ou un champ de la barre
        if (surLePlan) { supprimerSelection(); e.preventDefault(); }
        return;
      }
      if (e.key.startsWith("Arrow") && selection && selection.type === "point") {
        const p = pointPar(selection.id);
        if (!p) return;
        const pas = e.shiftKey ? 10 : 1, { L, H } = dimensions();
        const dx = e.key === "ArrowRight" ? pas : e.key === "ArrowLeft" ? -pas : 0, dy = e.key === "ArrowDown" ? pas : e.key === "ArrowUp" ? -pas : 0;
        p.x = r2(bornes(p.x + dx, 0, L)); p.y = r2(bornes(p.y + dy, 0, H));
        recalculerTout(); dessiner(); majFiche(); majOrphelins();
        clearTimeout(minuteurHistorique);
        minuteurHistorique = setTimeout(() => { minuteurHistorique = 0; memoriser(); }, 600); // une seule entrée d'historique pour une série de pas
        e.preventDefault();
        return;
      }
      if ((e.key === "Enter" || e.key === " ") && e.target.getAttribute && e.target.getAttribute("data-k") && ui.svg.contains(e.target)) { ouvrirElement(e.target); e.preventDefault(); }
    }

    // ----- plan importé -----

    function libererImage() {
      jetonImage++;
      if (urlImage) URL.revokeObjectURL(urlImage);
      urlImage = null;
      blobImage = null;
      imageAbsente = false;
    }

    async function importer(fichier) {
      const refuser = (t) => { etude.message(t, "erreur"); statut(t); };
      if (!fichier) return;
      if (fichier.size > MAX_OCTETS_IMPORT) { refuser("Plan refusé : 20 Mo au plus (PNG ou JPEG)."); return; }
      let o;
      try { o = new Uint8Array(await fichier.slice(0, 12).arrayBuffer()); } catch (e) { refuser("Plan illisible."); return; }
      const png = o.length >= 8 && [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a].every((v, i) => o[i] === v);
      const jpeg = o.length >= 3 && o[0] === 0xff && o[1] === 0xd8 && o[2] === 0xff;
      if (!png && !jpeg) { refuser("Plan refusé : seuls les fichiers PNG et JPEG sont acceptés."); return; }
      let blob = fichier, larg, haut;
      try {
        const { im, url } = await chargerImage(fichier);
        URL.revokeObjectURL(url);
        larg = im.naturalWidth; haut = im.naturalHeight;
        if (!larg || !haut || larg * haut > MAX_PIXELS) { refuser("Plan refusé : image vide ou trop grande."); return; }
        const maxi = Math.max(larg, haut);
        if (maxi > MAX_COTE_PX || fichier.size > MAX_OCTETS) { // grande image ou fichier lourd : redessiné à 2000 px au plus
          const f = Math.min(1, MAX_COTE_PX / maxi);
          larg = Math.max(1, Math.round(larg * f)); haut = Math.max(1, Math.round(haut * f));
          const canvas = document.createElement("canvas");
          canvas.width = larg; canvas.height = haut;
          const ctx = canvas.getContext("2d");
          ctx.drawImage(im, 0, 0, larg, haut);
          blob = await new Promise((ok) => canvas.toBlob(ok, png ? "image/png" : "image/jpeg", 0.9));
          if (blob && blob.size > MAX_OCTETS && png) { // PNG encore trop lourd : JPEG sur fond blanc
            ctx.globalCompositeOperation = "destination-over";
            ctx.fillStyle = "#fff";
            ctx.fillRect(0, 0, larg, haut);
            blob = await new Promise((ok) => canvas.toBlob(ok, "image/jpeg", 0.85));
          }
          if (!blob) { refuser("Plan illisible : réduction impossible."); return; }
        }
        if (blob.size > MAX_OCTETS) { refuser("Plan refusé : encore plus de 2 Mo après réduction à 2000 px."); return; }
      } catch (err) { refuser("Plan illisible : " + (err && err.message ? err.message : "image invalide") + ""); return; }
      if (etat.points.length || etat.fleches.length || etat.jeu) { // le plan a déjà des maillons dessinés : choix de l'utilisateur
        const choix = await demanderChoixImage();
        if (choix === "annuler") { statut("Import annulé : l'image du plan n'a pas changé."); return; }
        if (choix === "supprimer") viderMaillonsDessines();
      }
      const empreinte = await empreinteDe(blob);
      let gardee = true;
      try { await garderPlan(empreinte, blob); } catch (e) { gardee = false; }
      if (gardee) purgerPlans([empreinte, etat.image && etat.image.empreinte]).catch(() => { /* purge impossible : les images restent */ });
      appliquerImage(blob, { nom: texte(fichier.name).slice(0, 80) || "plan", largeur: larg, hauteur: haut, empreinte }, gardee);
    }

    // Petit dialogue modal (Échap = annuler) : « garder », « supprimer » ou « annuler ».
    function demanderChoixImage() {
      const d = ui && ui.dialogueImage;
      if (!d || typeof d.showModal !== "function") return Promise.resolve("garder");
      return new Promise((fin) => {
        d.returnValue = "";
        d.addEventListener("close", () => fin(d.returnValue || "annuler"), { once: true });
        d.showModal();
        const b = d.querySelector("button");
        if (b) b.focus();
      });
    }

    // Efface points, flèches, jeu et échelle ; les lignes du tableau restent (elles reviennent dans « À dessiner »).
    function viderMaillonsDessines() {
      const reglages = { parallele: etat.parallele, arrondi: etat.arrondi };
      etat = { ...planVide(etat.axe), ...reglages };
      selection = null; multi = []; ligneADessiner = null;
      annulerEtalonnage(); annulerGeste(); fermerFiche(); fermerEdition(false);
      lireTableau();
    }

    function appliquerImage(blob, meta, gardee) {
      const ancien = etat.image, avant = dimensions(); // sans image, le plan est la grille
      libererImage();
      urlImage = URL.createObjectURL(blob);
      blobImage = blob;
      etat.image = meta;
      const memeTaille = avant.L === meta.largeur && avant.H === meta.hauteur;
      let note = "";
      const avaitEchelle = !!etat.echelle, autreImage = !ancien || ancien.empreinte !== meta.empreinte;
      if (!memeTaille && (etat.echelle || etat.points.length)) {
        if (etat.echelle) { etat.echelle = null; etat.etalon = null; } // l'échelle ne vaut plus pour cette taille d'image
        note = " Nouvelle taille d'image : les points gardent leur position en pixels.";
      }
      // Une échelle existait pour une autre image (taille différente, ou même taille mais empreinte différente) : jamais gardée en silence.
      const avertEchelle = avaitEchelle && (!memeTaille || autreImage) ? "L'échelle n'a pas été recalculée : réétalonnez ce plan." : "";
      if (avertEchelle) note += " " + avertEchelle;
      if (!gardee) note += " Le plan n'a pas pu être gardé dans ce navigateur : il faudra le réimporter à la prochaine ouverture.";
      selection = null; fermerFiche();
      ajuster(); majUI(); majOrphelins();
      memoriser();
      statut(`Plan « ${meta.nom} » importé (${meta.largeur} × ${meta.hauteur} px).${note}`);
      if (note) etude.message(note.trim(), avertEchelle ? "avertissement" : "info");
    }

    // Image d'un plan lu (fichier, historique) : retrouvée dans le navigateur par son empreinte.
    async function retrouverImage(meta) {
      const jeton = ++jetonImage;
      if (urlImage) URL.revokeObjectURL(urlImage);
      urlImage = null; blobImage = null;
      imageAbsente = false;
      let blob = null;
      try { blob = await lirePlan(meta.empreinte); } catch (e) { /* sans base : plan absent */ }
      if (jeton !== jetonImage) return;
      if (blob instanceof Blob) { urlImage = URL.createObjectURL(blob); blobImage = blob; }
      else { imageAbsente = true; blobImage = null; }
      dessiner();
      if (imageAbsente) statut(`Plan absent de ce navigateur : réimportez ${meta.nom}.`);
    }

    function effacerPlan() {
      if (!etat.points.length && !etat.image && !etat.echelle && !etat.jeu) { statut("Le plan est déjà vide."); return; }
      const reglages = { parallele: etat.parallele, arrondi: etat.arrondi }; // les réglages du plan restent
      etat = { ...planVide(etat.axe), ...reglages };
      libererImage();
      selection = null; multi = []; ligneADessiner = null;
      annulerEtalonnage(); annulerGeste(); fermerFiche(); fermerEdition(false);
      lireTableau();
      ajuster(); majUI(); majOrphelins();
      memoriser();
      statut("Plan effacé. Les maillons du tableau sont conservés : ils apparaissent dans la ligne « À dessiner ».");
    }

    // ----- maillons du tableau sans flèche -----

    function majOrphelins() {
      if (!ui) return;
      const dessines = new Set(etat.fleches.map((f) => f.lien).filter((x) => x !== null && x !== undefined));
      const libres = cache.lignes.filter((l) => !(l.id !== null && l.id !== undefined && dessines.has(l.id)));
      const sig = JSON.stringify([libres.map((l) => [l.id, l.rang, l.nom]), ligneADessiner && ligneADessiner.id]);
      if (sig === signatureOrphelins) return;
      signatureOrphelins = sig;
      const avant = hautPlan();
      ui.orphelins.hidden = !libres.length;
      // ligne compacte « À dessiner : » : les 8 premières lignes en boutons, le reste dans un <details> « +N »
      const liste = ui.listeOrphelins, listeReste = ui.listeReste, reste = ui.resteOrphelins;
      liste.replaceChildren();
      listeReste.replaceChildren();
      reste.hidden = libres.length <= MAX_ORPHELINS;
      ui.resumeReste.textContent = `+${Math.max(0, libres.length - MAX_ORPHELINS)}`;
      libres.forEach((l, i) => {
        const choisi = !!(ligneADessiner && l.id !== null && l.id !== undefined && ligneADessiner.id === l.id);
        const nom = texte(l.nom) || `Maillon ${l.rang + 1}`;
        const b = h("button", { type: "button", class: "secondaire petit", "aria-pressed": String(choisi), title: `${nom} : rattacher la prochaine flèche tracée à ce maillon`, "aria-label": `Dessiner « ${nom} »`, texte: nom });
        b.addEventListener("click", () => {
          if (choisi) { ligneADessiner = null; statut("Rattachement annulé."); }
          else {
            const id = l.id !== null && l.id !== undefined ? l.id : etude.lierLigne(l.rang);
            ligneADessiner = { id };
            outil = "dessiner";
            majUI();
            statut(`Tirez maintenant la flèche du maillon « ${texte(l.nom) || "sans nom"} » : elle lui sera rattachée.`);
          }
          signatureOrphelins = "";
          lireTableau(); majOrphelins();
        });
        (i < MAX_ORPHELINS ? liste : listeReste).append(b);
        if (choisi && i >= MAX_ORPHELINS) reste.open = true; // la ligne en attente reste visible
      });
      garderPlan(avant);
    }

    // Flèches dont la ligne a disparu du tableau : retirées du plan.
    function retirerOrphelines() {
      const perdues = etat.fleches.filter((f) => !f.liaison && !(f.lien !== null && f.lien !== undefined && cache.parId.has(f.lien)));
      if (ligneADessiner && !cache.parId.has(ligneADessiner.id)) ligneADessiner = null;
      if (!perdues.length) return;
      etat.fleches = etat.fleches.filter((f) => !perdues.includes(f));
      if (selection && selection.type === "fleche" && perdues.includes(selection.f)) { selection = null; fermerFiche(); }
      etude.message(`${perdues.length > 1 ? perdues.length + " flèches retirées" : "1 flèche retirée"} du plan : le maillon n'est plus dans le tableau.`, "info");
    }

    function rafraichir() {
      if (!actif || !ui) return;
      lireTableau();
      dessiner(); majOrphelins(); majFiche();
    }

    // ----- état du plan : lecture, écriture, fichier -----

    // Plan au format du fichier d'étude : `lien` est le rang de la ligne du tableau (les identifiants internes n'en font pas partie).
    function exporter() {
      const lignes = etude.lignes() || [];
      const rang = new Map();
      lignes.forEach((l, i) => { if (l.id !== null && l.id !== undefined) rang.set(l.id, fini(l.rang) ? l.rang : i); });
      return {
        axe: etat.axe,
        echelle: etat.echelle,
        etalon: etat.etalon ? [...etat.etalon] : null,
        image: etat.image ? { ...etat.image } : null,
        points: etat.points.map((p) => ({ id: p.id, nom: p.nom, x: p.x, y: p.y })),
        fleches: etat.fleches.map((f) => ({ de: f.de, vers: f.vers, lien: !f.liaison && f.lien !== null && f.lien !== undefined && rang.has(f.lien) ? rang.get(f.lien) : null, coteEcrite: fini(f.coteEcrite) ? f.coteEcrite : null, ...(f.liaison ? { liaison: true } : {}), ...(fini(f.theorique) ? { theorique: f.theorique } : {}), ...(!f.liaison && f.mesuree && fini(f.coteEcrite) ? { mesuree: true } : {}) })),
        jeu: etat.jeu ? { de: etat.jeu.de, vers: etat.jeu.vers } : null,
        ...(etat.parallele === false ? { parallele: false } : {}), // absent = vrai
        ...(etat.arrondi !== 0.1 ? { arrondi: etat.arrondi } : {}), // absent = 0,1 mm ; null = aucun arrondi
      };
    }
    const estVide = () => !etat.points.length && !etat.fleches.length && !etat.jeu && !etat.echelle && !etat.image;

    // Plan reçu (fichier, historique) → état interne, en vérifiant tout : rangs → identifiants de lignes, valeurs et limites.
    function nettoyer(brut) {
      const p = brut && typeof brut === "object" ? brut : {};
      const lignes = etude.lignes() || [];
      const idDe = (r) => {
        const l = Number.isInteger(r) ? lignes.find((x) => x.rang === r) : null; // `rang` : place dans tout le tableau, pas dans la liste filtrée
        if (!l) return null;
        return l.id !== null && l.id !== undefined ? l.id : etude.lierLigne(r);
      };
      const res = planVide(p.axe === "v" ? "v" : "h");
      if (fini(p.echelle) && p.echelle > 0) res.echelle = p.echelle;
      if (Array.isArray(p.etalon) && p.etalon.length === 5 && p.etalon.every(fini) && p.etalon[4] > 0) res.etalon = [...p.etalon];
      const im = p.image;
      if (im && typeof im === "object" && Number.isInteger(im.largeur) && Number.isInteger(im.hauteur) && im.largeur > 0 && im.hauteur > 0
        && im.largeur <= 20000 && im.hauteur <= 20000 && typeof im.empreinte === "string" && im.empreinte) {
        res.image = { nom: String(im.nom ?? "plan").slice(0, 80), largeur: im.largeur, hauteur: im.hauteur, empreinte: im.empreinte.slice(0, 100) };
      }
      const ids = new Set();
      for (const q of Array.isArray(p.points) ? p.points : []) {
        if (res.points.length >= MAX_ELEMENTS) break;
        if (!q || typeof q.id !== "string" || !q.id || q.id.length > 20 || ids.has(q.id) || !fini(q.x) || !fini(q.y)) continue;
        ids.add(q.id);
        res.points.push({ id: q.id, nom: String(q.nom ?? "").slice(0, 40), x: q.x, y: q.y });
      }
      const liees = new Set(); // deux flèches liées à la même ligne : la première reste, l'autre est retirée
      for (const f of Array.isArray(p.fleches) ? p.fleches : []) {
        if (res.fleches.length >= MAX_ELEMENTS) break;
        if (!f || !ids.has(f.de) || !ids.has(f.vers) || f.de === f.vers) continue;
        const liaison = f.liaison === true;
        const lien = liaison ? null : idDe(f.lien);
        if (lien !== null) { if (liees.has(lien)) continue; liees.add(lien); }
        res.fleches.push({ de: f.de, vers: f.vers, lien, coteEcrite: fini(f.coteEcrite) ? f.coteEcrite : null, liaison, theorique: fini(f.theorique) ? f.theorique : null, mesuree: !liaison && f.mesuree === true });
      }
      res.parallele = p.parallele !== false;
      if (p.arrondi === null || p.arrondi === 0) res.arrondi = null;
      else if (fini(p.arrondi) && p.arrondi > 0 && p.arrondi <= 1000) res.arrondi = p.arrondi; // autre valeur ou absent : 0,1 mm
      if (p.jeu && ids.has(p.jeu.de) && ids.has(p.jeu.vers) && p.jeu.de !== p.jeu.vers) res.jeu = { de: p.jeu.de, vers: p.jeu.vers };
      return res;
    }

    function appliquerPlan(brut, recadrer) {
      const plan = nettoyer(brut);
      annulerGeste(); annulerEtalonnage(); fermerEdition(false);
      selection = null; multi = []; ligneADessiner = null;
      fermerFiche();
      const memeImage = plan.image && etat.image && plan.image.empreinte === etat.image.empreinte && urlImage;
      etat = plan;
      if (!plan.image) libererImage();
      else if (!memeImage) retrouverImage(plan.image);
      lireTableau();
      signatureOrphelins = "";
      if (ui) {
        majUI();
        if (recadrer) ajuster(); else dessiner();
        majOrphelins();
      }
    }

    // ----- image du plan annoté (PNG) -----

    // PNG du plan entier (image de fond, points, flèches, étiquettes ; ni poignées ni sélection), fond blanc et textes noirs.
    async function fabriquerPng() {
      const { L, H } = dimensions();
      let href = null;
      if (urlImage && etat.image) {
        let blob = blobImage;
        if (!blob) blob = await (await fetch(urlImage)).blob();
        href = await enDataUrl(blob); // un blob: dans un SVG sérialisé ne se charge pas : la toile resterait vierge
      }
      const couches = {};
      const svgEx = s("svg"); // l'espace de noms est déclaré à la sérialisation
      const f = bornes(2000 / Math.max(L, H), 1, 3), W = Math.round(L * f), HH = Math.round(H * f);
      svgEx.setAttribute("width", String(W)); svgEx.setAttribute("height", String(HH)); svgEx.setAttribute("viewBox", `0 0 ${L} ${H}`);
      svgEx.append(s("style", { texte: STYLE_EXPORT }),
        s("defs", {}, s("pattern", { id: "libre-grille", width: 50, height: 50, patternUnits: "userSpaceOnUse" }, s("path", { class: "libre-trait-grille", d: "M50 0H0V50" }))),
        s("rect", { x: 0, y: 0, width: L, height: H, fill: "#fff" }));
      for (const nom of ["fond", "etalon", "fleches", "points"]) { couches[nom] = s("g", {}); svgEx.append(couches[nom]); }
      peindre(couches, Math.max(L, H) / 800, { href });
      const image = couches.fond.querySelector("image");
      if (image && href) image.setAttributeNS("http://www.w3.org/1999/xlink", "xlink:href", href); // anciens navigateurs
      const xml = new XMLSerializer().serializeToString(svgEx);
      const url = URL.createObjectURL(new Blob([xml], { type: "image/svg+xml;charset=utf-8" }));
      try {
        const im = await new Promise((ok, ko) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => ko(new Error("dessin illisible")); i.src = url; });
        const toile = document.createElement("canvas");
        toile.width = W; toile.height = HH;
        const ctx = toile.getContext("2d");
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, W, HH);
        ctx.drawImage(im, 0, 0, W, HH);
        const png = await new Promise((ok) => toile.toBlob(ok, "image/png"));
        if (!png) throw new Error("image trop grande pour ce navigateur");
        return png;
      } finally { URL.revokeObjectURL(url); }
    }

    // copier vrai : image mise dans le presse-papiers (téléchargée si le navigateur refuse) ; faux : téléchargée.
    async function exporterImage(copier) {
      if (!etat.points.length && !etat.image) { statut("Le plan est vide : rien à exporter."); return; }
      const promesse = fabriquerPng();
      promesse.catch(() => {}); // l'erreur est traitée plus bas
      try {
        if (copier && typeof ClipboardItem !== "undefined" && navigator.clipboard && navigator.clipboard.write) {
          try { await navigator.clipboard.write([new ClipboardItem({ "image/png": promesse })]); statut("Image du plan copiée dans le presse-papiers."); return; } catch (e) { /* refusée : téléchargement */ }
        }
        const png = await promesse;
        App.telecharger("plan-annote.png", png, "image/png");
        statut("Image du plan enregistrée : plan-annote.png (dossier des téléchargements).");
      } catch (err) {
        const t = "Image du plan impossible : " + (err && err.message ? err.message : "erreur");
        etude.message(t, "erreur"); statut(t);
      }
    }

    // ----- modèles de plans (js/libremodeles.js) -----

    // Remplace le plan et les maillons du tableau par un petit plan d'exemple (sans image, échelle déjà calibrée).
    function chargerModele(id) {
      const modele = (App.libreModeles || []).find((m) => m.id === id);
      if (!modele) return;
      lireTableau();
      const rempli = !estVide() || cache.lignes.some((l) => texte(l.nom) || texte(l.cote) || texte(l.es) || texte(l.ei) || texte(l.iso));
      if (rempli && typeof confirm === "function" && !confirm(`Charger le modèle « ${modele.nom} » ? Il remplace le plan et les maillons du tableau (Ctrl + Z pour annuler).`)) {
        statut("Chargement du modèle annulé.");
        return;
      }
      const anciens = cache.lignes.map((l) => l.id).filter((x) => x !== null && x !== undefined);
      const ids = [];
      try {
        for (const m of modele.maillons) ids.push(etude.creerLigne({ nom: m.nom, sens: m.sens, cote: String(m.cote) }));
      } catch (err) {
        etude.supprimerLignes(ids);
        etude.message("Modèle non chargé : " + (err && err.message ? err.message : "erreur"), "erreur");
        return;
      }
      ids.forEach((lid, i) => { const m = modele.maillons[i]; etude.ecrireLigne(lid, { es: m.es ?? "", ei: m.ei ?? "", ...(m.loi ? { loi: m.loi } : {}) }); });
      if (anciens.length) etude.supprimerLignes(anciens);
      if (modele.condition && etude.poserCondition) etude.poserCondition(modele.condition);
      lireTableau();
      const plan = JSON.parse(JSON.stringify(modele.plan));
      for (const f of plan.fleches) {
        const ligne = Number.isInteger(f.lien) ? cache.parId.get(ids[f.lien]) : null; // `lien` du modèle : rang dans la liste des maillons
        f.lien = ligne ? ligne.rang : null;
      }
      appliquerPlan(plan, true);
      outil = "dessiner";
      recalculerTout();
      majUI(); dessiner(); majOrphelins();
      memoriser();
      const t = `Modèle « ${modele.nom} » chargé : plan étalonné, maillons et jeu créés. Ce sont des valeurs d'exemple : remplacez-les par les vôtres.`;
      statut(t);
      etude.message(t, "info");
    }

    // ----- interface -----

    // Disposition du mode Libre : « cote » (tableau à côté du plan, sur écran large) ou « dessous » (empilés). La classe
    // .libre-dessous va sur #zone-maillons (règles dans style.css) ; le choix est gardé dans le navigateur.
    function dispositionCourante() {
      try { return localStorage.getItem(CLE_DISPOSITION) === "dessous" ? "dessous" : "cote"; } catch (e) { return "cote"; }
    }
    function poserDisposition(d, garder) {
      const conteneur = document.getElementById("zone-maillons");
      if (conteneur) conteneur.classList.toggle("libre-dessous", d === "dessous");
      if (ui) ui.boutonDisposition.setAttribute("aria-pressed", String(d !== "dessous"));
      if (garder) {
        try { localStorage.setItem(CLE_DISPOSITION, d); } catch (e) { /* sans mémoire */ }
        statut(d === "dessous" ? "Tableau des maillons sous le plan." : "Tableau des maillons à côté du plan (écran large).");
      }
    }

    // Bandeaux et aide d'outil au-dessus du plan : quand on travaille sur le plan, la page compense leur hauteur,
    // sinon il glisse sous le pointeur et le clic suivant tombe à côté.
    const hautPlan = () => actif && ui.scene.contains(document.activeElement) ? ui.scene.getBoundingClientRect().top : null;
    function garderPlan(avant) {
      const d = avant === null ? 0 : ui.scene.getBoundingClientRect().top - avant;
      if (d) window.scrollBy({ top: d, behavior: "instant" });
    }

    function majUI() {
      if (!ui) return;
      const avant = hautPlan();
      for (const [nom, b] of Object.entries(ui.boutonsOutils)) b.setAttribute("aria-pressed", String(outil === nom));
      ui.boutonPoint.setAttribute("aria-pressed", String(modePoint));
      ui.axe.value = etat.axe;
      ui.aimant.checked = pas15;
      ui.parallele.setAttribute("aria-pressed", String(etat.parallele === false));
      const pas = etat.arrondi === null ? "aucun" : String(etat.arrondi);
      if (![...ui.arrondi.options].some((o) => o.value === pas)) ui.arrondi.append(h("option", { value: pas, texte: `${fr(pas)} mm` })); // pas venu d'un fichier
      ui.arrondi.value = pas;
      ui.proposeEtalon.hidden = !(proposeEtalon && !etat.echelle && outil !== "etalonner");
      ui.svg.setAttribute("class", "libre-svg libre-outil-" + outil);
      ui.aideOutil.textContent = INFOS_OUTILS[outil] || "";
      garderPlan(avant);
    }

    function construire() {
      const zone = document.getElementById("libre-zone");
      if (!zone) return null;
      zone.replaceChildren();
      const bouton = (t, titre, fn, attrs = {}) => {
        const b = h("button", { type: "button", class: "secondaire petit", title: titre, texte: t, ...attrs });
        b.addEventListener("click", fn);
        return b;
      };
      const boutonsOutils = {};
      const groupeOutils = h("div", { class: "libre-groupe", role: "group", "aria-label": "Outils de dessin" });
      for (const [nom, t, touche] of [["dessiner", "Dessiner", "D"], ["jeu", "Jeu", "J"], ["cotation", "Cotation", "C"], ["etalonner", "Étalonner", "E"], ["deplacer", "Déplacer", "V"]]) {
        const b = bouton(`${t} (${touche})`, INFOS_OUTILS[nom], () => setOutil(nom), { "aria-pressed": "false", "aria-keyshortcuts": touche });
        boutonsOutils[nom] = b;
        groupeOutils.append(b);
      }
      const boutonPoint = bouton("Point", "Poser un point au prochain clic gauche (utile au doigt)", () => { modePoint = !modePoint; majUI(); statut(modePoint ? "Touchez le plan pour poser un point." : "Pose de points par clic gauche désactivée."); }, { "aria-pressed": "false" });

      const boutonSupprimer = bouton("Supprimer", "Supprimer la sélection (Suppr)", () => { if (selection) supprimerSelection(); }, { "aria-keyshortcuts": "Delete", id: "libre-supprimer", disabled: true });
      boutonSupprimer.classList.add("libre-danger");

      const fichier = h("input", { type: "file", accept: "image/png,image/jpeg", hidden: true, tabindex: "-1" });
      fichier.addEventListener("change", () => { const f = fichier.files && fichier.files[0]; fichier.value = ""; importer(f); });
      const boutonImport = bouton("Importer un plan", "Importer une vue en coupe (PNG ou JPEG, 20 Mo au plus ; réduite à 2000 px, 2 Mo gardés)", () => fichier.click());

      const axe = h("select", { id: "libre-axe" }, h("option", { value: "h", texte: "Horizontal" }), h("option", { value: "v", texte: "Vertical" }));
      axe.addEventListener("change", () => { etat.axe = axe.value === "v" ? "v" : "h"; recalculerTout(); dessiner(); majFiche(); memoriser(); statut(`Axe ${etat.axe === "v" ? "vertical" : "horizontal"}.`); });
      const aimant = h("input", { type: "checkbox", id: "libre-aimant" });
      aimant.addEventListener("change", () => { pas15 = aimant.checked; });

      // Bouton « Angle » : actif = cotes en vraie longueur avec angle (etat.parallele faux) ; la clé parallele du fichier ne change pas.
      const parallele = bouton("Angle", "Actif : une flèche oblique donne sa vraie longueur et un angle. Inactif : sa projection sur l'axe.", () => {
        etat.parallele = etat.parallele === false;
        recalculerTout(); dessiner(); majFiche(); memoriser(); majUI();
        statut(etat.parallele ? "Cotes parallèles à l'axe : une flèche oblique donne sa projection sur l'axe, sans angle." : "Cotes en vraie longueur : une flèche oblique donne sa longueur et un angle.");
      }, { "aria-pressed": "false", id: "libre-parallele" });
      const arrondi = h("select", { id: "libre-arrondi" }, ...ARRONDIS.map(([v, t]) => h("option", { value: v, texte: t })));
      arrondi.addEventListener("change", () => {
        etat.arrondi = arrondi.value === "aucun" ? null : Number(arrondi.value);
        recalculerTout(); dessiner(); majFiche(); memoriser();
        statut(etat.arrondi === null ? "Cotes sans arrondi." : `Cotes arrondies à ${fr(etat.arrondi)} mm.`);
      });
      const modeles = App.libreModeles && App.libreModeles.length
        ? h("select", { id: "libre-modele", "aria-label": "Charger un modèle de plan", title: "Charge un petit plan d'exemple (valeurs d'exemple) à la place du plan actuel" },
          h("option", { value: "", texte: "Modèle…" }), ...App.libreModeles.map((m) => h("option", { value: m.id, texte: m.nom })))
        : null;
      if (modeles) modeles.addEventListener("change", () => { const id = modeles.value; modeles.value = ""; if (id) chargerModele(id); });

      const groupeZoom = h("div", { class: "libre-groupe", role: "group", "aria-label": "Zoom" },
        bouton("+", "Zoomer", () => zoomerCentre(1 / 1.25), { "aria-label": "Zoomer" }),
        bouton("−", "Dézoomer", () => zoomerCentre(1.25), { "aria-label": "Dézoomer" }),
        bouton("Ajuster", "Voir tout le plan", ajuster));

      // Bascule « Tableau à côté » : enfoncé, le tableau des maillons est à droite du plan (écran large) ; sinon dessous. Sans effet (bouton caché) sur écran étroit.
      const boutonDisposition = bouton("Tableau à côté", "Tableau des maillons à côté du plan (écran large) ou dessous", () => poserDisposition(dispositionCourante() === "dessous" ? "cote" : "dessous", true),
        { "aria-pressed": "true", class: "secondaire petit libre-bascule-disposition" });

      const barre = h("div", { class: "libre-barre" }, groupeOutils, boutonPoint, boutonSupprimer, boutonImport, fichier,
        h("label", { class: "libre-champ", for: "libre-axe" }, h("span", { texte: "Axe de la chaîne" }), axe), groupeZoom,
        h("label", { class: "libre-case", for: "libre-aimant" }, aimant, h("span", { texte: "Aimanter à 15°" })),
        parallele,
        h("label", { class: "libre-champ", for: "libre-arrondi" }, h("span", { texte: "Arrondi des cotes" }), arrondi),
        ...(modeles ? [modeles] : []),
        bouton("Image du plan", "Télécharge le plan annoté (fond, points, flèches, étiquettes) en PNG, sur fond blanc", () => exporterImage(false)),
        bouton("Copier l'image", "Copie le plan annoté dans le presse-papiers (téléchargé si le navigateur refuse)", () => exporterImage(true)),
        boutonDisposition,
        bouton("Effacer le plan", "Retire points, flèches, jeu, échelle et image ; le tableau est conservé", effacerPlan));

      const distance = h("input", { type: "text", inputmode: "decimal", id: "libre-distance", autocomplete: "off" });
      distance.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); validerEtalonnage(); } });
      const etalonnage = h("div", { class: "libre-etalonnage", hidden: true },
        h("label", { for: "libre-distance" }, h("span", { texte: "Distance réelle entre les deux points (mm)" }), distance),
        bouton("Valider", "Calculer l'échelle", validerEtalonnage), bouton("Annuler", "Abandonner l'étalonnage", () => { annulerEtalonnage(); statut("Étalonnage annulé."); }));

      const proposeEtalonnage = h("div", { class: "libre-etalonnage libre-propose-etalon", hidden: true, role: "status" },
        h("span", { texte: "Plan non étalonné : les cotes restent à saisir." }),
        bouton("Étalonner", "Étalonner le plan (deux points de distance connue) ; la chaîne en cours s'arrête", () => { proposeEtalon = false; setOutil("etalonner"); }));

      const svg = s("svg", { class: "libre-svg", role: "group", "aria-label": "Plan : points et flèches des maillons", tabindex: "-1", preserveAspectRatio: "xMidYMid meet" });
      svg.append(s("defs", {}, s("pattern", { id: "libre-grille", width: 50, height: 50, patternUnits: "userSpaceOnUse" }, s("path", { class: "libre-trait-grille", d: "M50 0H0V50" }))));
      const couches = {};
      for (const nom of ["fond", "etalon", "fleches", "points", "temp"]) { couches[nom] = s("g", { class: "libre-couche-" + nom }); svg.append(couches[nom]); }
      couches.temp.setAttribute("pointer-events", "none");

      const fiche = h("div", { class: "libre-fiche", role: "dialog", tabindex: "-1", hidden: true });
      const absent = h("p", { class: "libre-absent message avertissement", role: "status", hidden: true });
      const scene = h("div", { class: "libre-scene" }, svg, fiche);

      const aideOutil = h("p", { class: "libre-info libre-aide-outil" });
      const statutVif = h("p", { class: "libre-statut", role: "status", "aria-live": "polite" });
      const etatBoucle = h("p", { class: "libre-etat message info" });
      const echelle = h("p", { class: "libre-echelle" });
      // Ligne compacte sous la barre : lignes du tableau sans flèche ; un bouton rattache la prochaine flèche tracée à sa ligne.
      const listeOrphelins = h("div", { class: "libre-liste" });
      const listeReste = h("div", { class: "libre-liste" });
      const resumeReste = h("summary", { title: "Autres maillons à dessiner", texte: "+0" });
      const resteOrphelins = h("details", { class: "libre-reste", hidden: true }, resumeReste, listeReste);
      const orphelins = h("div", { class: "libre-orphelins", hidden: true, role: "group", "aria-label": "Maillons du tableau sans flèche : choisir celui à dessiner" },
        h("span", { class: "libre-info", texte: "À dessiner :" }), listeOrphelins, resteOrphelins);
      // Aide repliée par défaut ; la phrase de l'outil actif reste sur la ligne d'état (statutVif).
      const aide = h("details", { class: "libre-aide-details" }, h("summary", { texte: "Aide" }),
        h("p", { class: "libre-aide", texte: "Bouton Point, clic droit, appui long ou touche P : poser un point. Outil Dessiner : clic sur un point ou sur le vide pour le départ, second clic pour l'arrivée (la flèche suivante part de là) ; Échap, clic droit ou double clic terminent la chaîne ; Maj suit l'axe. Glisser d'un point à un autre marche aussi. Plan étalonné : après le départ, taper la longueur (virgule acceptée) puis Entrée crée le maillon dans la direction visée. Outil Déplacer : Maj ou Ctrl + glisser sur le fond sélectionne ce qui est entièrement dans le rectangle. Seuls le pincement (écran ou pavé tactile) et Ctrl + molette zooment ; la molette seule et deux doigts glissés sur le pavé font défiler la page. Glisser sur le fond (ou outil Déplacer) : déplacer la vue ; double appui sur le fond (outil Déplacer) ou 0 : tout voir ; + et − : zoom au clavier. Échap : annuler. Suppr : supprimer la sélection. Flèches du clavier : déplacer le point sélectionné (Maj : 10 px). P : poser un point à la position du pointeur (ou au centre de la vue). Maj ou Ctrl + clic sur deux points, puis F : tirer la flèche du premier vers le second. Fiche d'une liaison : cote théorique facultative, dessinée dans un cadre, hors calcul. « Cotes parallèles à l'axe » : une flèche oblique donne sa projection sur l'axe, sans angle. « À dessiner » : choisir une ligne du tableau sans flèche, puis tirer sa flèche sur le plan. Double-clic sur une cote : la modifier (la flèche se déplace) ; outil Cotation (C) : coter deux points." }));

      const dialogueImage = h("dialog", { class: "libre-dialogue", "aria-labelledby": "libre-dialogue-titre" },
        h("p", { id: "libre-dialogue-titre", class: "libre-dialogue-titre", texte: "Ce plan contient déjà des maillons dessinés. Que faire avec la nouvelle image ?" }),
        h("p", { class: "libre-info", texte: "Les lignes du tableau sont conservées dans tous les cas." }),
        h("div", { class: "libre-actions" },
          bouton("Garder les maillons dessinés", "Les points et flèches restent à leur place ; l'échelle n'est gardée que si la taille de l'image est la même", () => dialogueImage.close("garder")),
          bouton("Supprimer les maillons dessinés", "Efface points, flèches, jeu et échelle ; les lignes du tableau reviennent dans « À dessiner »", () => dialogueImage.close("supprimer"), { class: "secondaire petit libre-danger" }),
          bouton("Annuler", "Ne pas changer l'image", () => dialogueImage.close("annuler"))));
      zone.append(barre, dialogueImage, orphelins, etalonnage, proposeEtalonnage, absent, aideOutil, scene, etatBoucle, echelle, statutVif, aide);

      ui = { zone, aideOutil, svg, couches, fiche, ficheRefs: null, scene, statut: statutVif, etat: etatBoucle, echelle, absent, orphelins, listeOrphelins, listeReste, resteOrphelins, resumeReste, etalonnage, proposeEtalon: proposeEtalonnage, distance, boutonsOutils, boutonPoint, boutonSupprimer, dialogueImage, boutonDisposition, axe, aimant, parallele, arrondi };
      poserDisposition(dispositionCourante(), false);

      svg.addEventListener("contextmenu", (e) => e.preventDefault());
      svg.addEventListener("pointerdown", surPointerDown);
      svg.addEventListener("pointermove", surPointerMove);
      svg.addEventListener("pointerup", surPointerUp);
      svg.addEventListener("pointercancel", abandonnerPointeur);
      // capture perdue sans pointerup (geste interrompu par le système) : rien ne reste bloqué. Seule la perte de capture du svg lui-même
      // compte : celle de la capture implicite d'un doigt sur un point (remplacée par celle du svg au début du geste) remonte jusqu'ici.
      svg.addEventListener("lostpointercapture", (e) => { if (e.target === svg) abandonnerPointeur(e); });
      svg.addEventListener("wheel", surMolette, { passive: false });
      zone.addEventListener("keydown", surClavier);
      zone.addEventListener("keyup", (e) => { if (e.key === "Shift" && chaine) apercuChaine(e); });
      if (typeof ResizeObserver !== "undefined") {
        new ResizeObserver(() => { if (actif) dessiner(); }).observe(svg); // dessiner() regroupe déjà les demandes d'une même image
      }
      majUI();
      return ui;
    }

    // Tableau modifié (saisie, fichier, historique) : noms, cotes et tolérances affichés sur le dessin suivent.
    document.addEventListener("etudechange", () => { if (actif && ui) rafraichir(); });

    const api = {
      get active() { return actif; },

      activer() {
        if (actif) return;
        if (bloque) { etude.message("Le mode Libre n'est pas disponible avec deux cotes condition.", "info"); return; }
        if (!ui && !construire()) { etude.message("Mode Libre indisponible : zone de dessin introuvable.", "erreur"); return; }
        ui.zone.hidden = false;
        actif = true;
        lireTableau();
        noterCotes(); // les cotes déjà dans le tableau ne sont pas prises pour une saisie
        majUI();
        ajuster();
        majOrphelins();
        statut(INFOS_OUTILS[outil]);
      },

      desactiver() {
        if (!actif && !(ui && !ui.zone.hidden)) return;
        chaine = null; annulerGeste(); annulerEtalonnage(); fermerEdition(false); fermerLongueur();
        if (minuteurHistorique) { clearTimeout(minuteurHistorique); minuteurHistorique = 0; memoriser(); } // pas écrit au clavier en attente : enregistré avant de quitter
        actif = false;
        if (ui) ui.zone.hidden = true;
      },

      // Deux cotes condition : le mode Libre n'est pas proposé.
      permettre(deux) {
        bloque = !!deux;
        if (bloque && actif) {
          api.desactiver();
          etude.message("Mode Libre désactivé : il ne gère qu'une cote condition (deux sont définies).", "info");
        }
      },

      // Appelé à chaque aperçu : relit le tableau, retire les flèches dont la ligne a disparu, met à jour noms et valeurs.
      suivre() {
        if (bloque) return; // deux cotes condition : le tableau ne montre qu'une chaîne, les flèches des autres lignes ne sont pas touchées
        lireTableau();
        retirerOrphelines();
        if (actif) { // sens, angle et cote remis d'aplomb (colonne « Angle et levier » masquée, sens changé à la main) ; sans effet si rien n'a changé
          synchroniserTableau(); // cote retapée dans le tableau : la flèche est redessinée (plan étalonné)
          recalculerTout(!geste);
          rafraichir();
        }
      },

      // État du plan pour l'historique (même format que le bloc du fichier : rangs de lignes).
      lire() { return exporter(); },
      poser(e) { appliquerPlan(e, false); },

      // Bloc `plan` du fichier d'étude, ou null si le plan est vide.
      pourFichier() { return estVide() ? null : exporter(); },
      // Bloc `plan` d'un fichier ouvert (ou null : pas de plan).
      reprise(plan) { appliquerPlan(plan, true); },
    };
    return api;
  };
})();
