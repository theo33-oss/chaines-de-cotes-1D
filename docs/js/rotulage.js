"use strict";
// Pages « Rotulage » (angle de rotulage d'une liaison arbre / alésage, #/rotulage) et « Angles » (convertisseur d'angles,
// #/rotulage/convertir), reliées par deux sous-onglets ; tout vient de pont.py.

(() => {
  const { $, nombre, fr } = App;
  // champs du convertisseur de chaque unité (les trois champs des degrés-minutes-secondes vont ensemble)
  const CHAMPS = { deg: ["cv-deg"], arcmin: ["cv-arcmin"], arcsec: ["cv-arcsec"], rad: ["cv-rad"], mrad: ["cv-mrad"], dms: ["cv-d", "cv-m", "cv-s"] };
  let pont = null;
  let donnees = null; // tables ISO 286 : présentes quand la page est prête
  let attente = null; // ajustement envoyé par la page « Arbre / alésage », posé dès que la page est prête

  const valeur = (nom) => document.querySelector(`input[name="${nom}"]:checked`).value;
  const dire = (id, niveau, texte) => App.message($(id), niveau, texte);

  // Au survol d'une valeur (colonnes « mini » et « maxi ») : son équivalent en minutes d'angle. textes : une liste
  // [mini, maxi] pour toutes les lignes, ou une liste par ligne.
  function survoler(bloc, textes) {
    [...bloc.querySelectorAll("tbody tr")].forEach((tr, i) => {
      const ligne = Array.isArray(textes[0]) ? textes[i] : textes;
      ligne?.forEach((texte, j) => { if (tr.cells[j + 1]) tr.cells[j + 1].title = texte; });
    });
  }

  // Ligne d'écarts sous un bloc (« ES +0,025 / EI 0 mm · à Ø 50 mm ») : chaque écart se copie au clic (data-copie).
  function ecarts(id, e) {
    const el = $(id);
    el.hidden = !e;
    if (!e) { el.replaceChildren(); return; }
    const valeurDe = (x) => {
      const v = Object.assign(document.createElement("span"), { className: "ecart", textContent: `${x.nom} ${x.texte}` });
      v.dataset.copie = x.copie;
      return v;
    };
    el.replaceChildren(valeurDe(e.es), " / ", valeurDe(e.ei), Object.assign(document.createElement("span"), { className: "ecart-unite", textContent: ` mm · ${e.diametre}` }));
  }

  let jeton = 0; // seule la réponse de la dernière saisie s'affiche
  async function calculer() {
    const mien = ++jeton;
    const mode = valeur("ro-mode");
    $("ro-iso").hidden = mode !== "iso";
    $("ro-main").hidden = mode !== "main";
    const saisie = {
      mode, diametre: nombre($("ro-d").value), longueur: nombre($("ro-l").value), dessin: valeur("ro-dessin"),
      designation: App.ajustementISO.designation("ro"), jeuMini: nombre($("ro-jmin").value), jeuMaxi: nombre($("ro-jmax").value),
    };
    let r;
    try { r = JSON.parse(await pont.rotulageLiaison(JSON.stringify(saisie))); } catch (e) { r = { erreur: "Erreur inattendue : " + e }; }
    if (mien !== jeton) return;
    // ajustement inexistant : le message reste en rouge, les listes montrent la valeur corrigée par le Python
    dire("ro-erreur", "erreur", r.erreur || r.correction || "");
    if (!r.erreur && r.correction && r.choix) App.ajustementISO.listes("ro", donnees, r.choix[0], r.choix[1]);
    ecarts("ro-al-ecarts", r.erreur ? null : r.ecarts?.[0]);
    ecarts("ro-ar-ecarts", r.erreur ? null : r.ecarts?.[1]);
    $("ro-resultat").hidden = !!r.erreur;
    if (r.erreur) return;
    dire("ro-message", "info", r.message);
    $("ro-jeu").textContent = r.jeu;
    dire("ro-avertissement", "avertissement", r.avertissement);
    $("ro-angles").replaceChildren(App.tableau(r.angles));
    $("ro-debattement").replaceChildren(App.tableau(r.debattement));
    $("ro-exacts").replaceChildren(App.tableau(r.exacts));
    $("ro-message").title = r.survol.message;
    for (const cle of ["angles", "debattement", "exacts"]) survoler($("ro-" + cle), r.survol[cle]);
    $("ro-critere").replaceChildren(App.metriques(r.critere.valeurs));
    dire("ro-explication", r.critere.tranche ? "info" : "avertissement", r.critere.explication);
    $("ro-source").textContent = r.critere.source;
    App.tracer($("ro-fig"), r.fig);
    $("ro-legende").textContent = r.legende;
  }

  let jetonAngle = 0;
  async function convertir(unite) {
    const mien = ++jetonAngle;
    // « 0, » en cours de frappe vaut 0 ; un champ vide ou un signe seul ne dit encore rien
    const textes = CHAMPS[unite].map((id) => $(id).value.trim().replace(/[.,]$/, "").replace(/^[-+−]$/, ""));
    const autres = Object.entries(CHAMPS).filter(([u]) => u !== unite).flatMap(([, ids]) => ids);
    if (textes.every((t) => t === "")) {
      for (const id of autres) $(id).value = "";
      $("cv-resume").textContent = "";
      $("cv-resultat").replaceChildren();
      dire("cv-erreur", "erreur", "");
      return;
    }
    const valeurs = textes.map(nombre);
    let r;
    try { r = JSON.parse(await pont.convertisseurAngle(unite, JSON.stringify(unite === "dms" ? valeurs : valeurs[0]))); } catch (e) { r = { erreur: "Erreur inattendue : " + e }; }
    if (mien !== jetonAngle) return;
    dire("cv-erreur", "erreur", r.erreur || "");
    // erreur : les autres champs sont vidés, aucune valeur périmée ne reste à côté de la saisie
    for (const id of autres) $(id).value = r.erreur ? "" : r[id.slice(3)];
    $("cv-resume").textContent = r.erreur ? "" : r.texte;
    $("cv-resultat").replaceChildren(...(r.erreur ? [] : [App.tableau(r.table)]));
  }

  // Ajustement en attente : posé dans les champs, puis calculé. Faux s'il n'y en a pas ou si la page n'est pas prête.
  function appliquer() {
    if (!donnees || !attente) return false;
    const { cote, alesage, arbre } = attente;
    attente = null;
    $("ro-d").value = fr(cote);
    document.querySelector('input[name="ro-mode"][value="iso"]').checked = true;
    App.ajustementISO.listes("ro", donnees, alesage, arbre);
    calculer();
    return true;
  }

  async function apres(p) {
    pont = p;
    const d = JSON.parse(await pont.iso286Donnees());
    App.ajustementISO.listes("ro", d);
    donnees = d;
    for (const id of ["ro-d", "ro-l", "ro-jmin", "ro-jmax", "ro-al-lettre", "ro-al-qualite", "ro-ar-lettre", "ro-ar-qualite"]) $(id).addEventListener("input", calculer);
    for (const radio of document.querySelectorAll('input[name="ro-mode"], input[name="ro-dessin"]')) radio.addEventListener("change", calculer);
    if (!appliquer()) await calculer();
  }

  async function apresAngles(p) {
    pont = p;
    for (const [unite, ids] of Object.entries(CHAMPS)) for (const id of ids) $(id).addEventListener("input", () => convertir(unite));
    await convertir("deg");
  }

  // Sous-onglets : chacun a son adresse ; le focus reste sur l'onglet choisi.
  for (const b of document.querySelectorAll(".sous-pages button")) {
    b.addEventListener("click", () => {
      App.afficherPage(b.dataset.page, { focus: false });
      document.querySelector(`#page-${b.dataset.page} .sous-pages [aria-current]`).focus({ preventScroll: true });
    });
  }

  // Appelée par « Calculer le rotulage » : cote (mm), alesage et arbre ([lettre, qualité]).
  App.rotulage = {
    reprendre(cote, alesage, arbre) {
      attente = { cote, alesage, arbre };
      App.afficherPage("rotulage");
    },
  };
  App.enregistrerPage({ id: "rotulage", titre: "Rotulage", apres, afficher: appliquer });
  App.enregistrerPage({ id: "angles", titre: "Angles", apres: apresAngles });
})();
