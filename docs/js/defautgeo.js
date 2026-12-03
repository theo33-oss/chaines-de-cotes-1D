"use strict";
// « Ajouter un défaut géométrique » (page Étude, tableau des maillons) : formulaire d'un défaut de forme, d'orientation, de position
// ou de battement (pièce concernée, type, zone t, sens). Règle unique : le défaut devient une ligne de ± t/2 (IT = t), facteur 1, loi
// uniforme, placée juste sous sa pièce et nommée « <pièce> : <défaut> ». Le maillon, le facteur et la phrase viennent du pont
// (maillonGeometriqueTexte, qui appelle core/geometrie.py) : aucun calcul ici, seulement le dessin (js/dessinsgeo.js, un par famille).

(() => {
  const { $, nombre } = App;

  // Types groupés par famille : [famille, titre du groupe, [[identifiant du pont, libellé]…]]
  const FAMILLES = [
    ["forme", "Forme", [["rectitude", "Rectitude ⏤"], ["planeite", "Planéité ⏥"], ["circularite", "Circularité ○"], ["cylindricite", "Cylindricité ⌭"],
      ["profil_ligne", "Profil d'une ligne ⌒"], ["profil_surface", "Profil d'une surface ⌓"]]],
    ["orientation", "Orientation", [["parallelisme", "Parallélisme ∥"], ["perpendicularite", "Perpendicularité ⟂"], ["inclinaison", "Inclinaison ∠"]]],
    ["position", "Position", [["localisation", "Localisation ⌖"], ["coaxialite", "Coaxialité ◎"], ["symetrie", "Symétrie ⌯"]]],
    ["battement", "Battement", [["battement_axial", "Battement axial ↗"], ["battement_radial", "Battement radial ↗"]]],
  ];
  const familleDe = (type) => (FAMILLES.find(([, , liste]) => liste.some(([id]) => id === type)) || FAMILLES[0])[0];

  // Aide affichée sous le schéma, selon le type choisi (mêmes textes que _AIDE_GEO de docs/pont.py), avec « quand ne pas l'ajouter ».
  const FORME = "La surface réelle tient entre deux plans écartés de t. Le point de contact peut bouger de ± t/2 : on ajoute t à l'IT de la pièce au pire des cas. À ne pas ajouter si la cote porte Ⓔ.";
  const RAYON = "t est un écart de rayons. La surface bouge de ± t/2 sur le rayon. Chaîne écrite en diamètres : mettez facteur 2. À ne pas ajouter si le diamètre porte Ⓔ.";
  const PROFIL = "Sans référence : forme, ± t/2. Avec référence : la cote est encadrée (sans ±), et cette ligne remplace son IT.";
  const ORIENTATION = "Surface inclinée au plus de t sur la longueur de la face ; si le contact est hors de la face (bras, collerette), mettez 2d/L dans la colonne Facteur. À ne pas ajouter si la cote porte Ⓔ.";
  const POSITION = "Cote encadrée : pas d'IT, la zone la remplace (ne pas additionner).";
  const AIDE = {
    rectitude: FORME, planeite: FORME, circularite: RAYON, cylindricite: RAYON, profil_ligne: PROFIL, profil_surface: PROFIL,
    parallelisme: ORIENTATION, perpendicularite: ORIENTATION, inclinaison: ORIENTATION,
    localisation: POSITION, symetrie: POSITION, coaxialite: POSITION + " t est un écart de rayons : chaîne écrite en diamètres, mettez facteur 2.",
    battement_axial: "Contrôlé à chaque rayon de la face : ± t/2 sans levier.",
    battement_radial: "t est un écart de rayons (excentration ± t/2). Chaîne écrite en diamètres : mettez facteur 2.",
  };

  const element = (nom, proprietes, ...enfants) => {
    const el = Object.assign(document.createElement(nom), proprietes);
    el.append(...enfants);
    return el;
  };

  // Étiquette + champ ; aide : bulle au survol (data-aide, comme les autres champs de la page).
  const champ = (texte, controle, aide) => {
    const l = element("label", {}, texte, controle);
    if (aide) l.dataset.aide = aide;
    return l;
  };
  const saisie = (id, placeholder) => element("input", { id, type: "text", inputmode: "decimal", placeholder, autocomplete: "off" });

  function monter(conteneur, pont, bouton) {
    const piece = element("select", { id: "dg-piece" });
    const type = element("select", { id: "dg-type" },
      ...FAMILLES.map(([, titre, liste]) => element("optgroup", { label: titre }, ...liste.map(([id, libelle]) => element("option", { value: id, textContent: libelle })))));
    type.value = "planeite";
    const t = saisie("dg-t", "0,05");
    const sens = App.remplir(element("select", { id: "dg-sens" }), [["+", "+ (agrandit le jeu)"], ["-", "− (réduit le jeu)"]], "+");
    const grille = element("div", { className: "grille" },
      champ("Pièce concernée", piece, "La pièce de la chaîne active dont on regarde le défaut : il est ajouté juste sous sa ligne, avec son sens."),
      champ("Type de défaut", type, "Forme, orientation, position ou battement : le défaut devient un maillon de cote nulle, d'écarts ± t/2 (IT = t), de loi uniforme."),
      champ("Tolérance t (mm)", t, "Largeur de la zone de tolérance du cadre."),
      champ("Sens dans la chaîne", sens, "« + » si l'agrandir agrandit le jeu, « − » s'il le réduit."));
    const phrase = element("p", { className: "proj-valeurs", role: "status" });
    const note = element("p", { className: "message info", hidden: true });
    const erreur = element("p", { className: "message erreur", role: "alert", hidden: true });
    const schema = element("figure", { className: "schema dg-schema" });
    const ajouter = element("button", { type: "button", className: "primaire", textContent: "Ajouter à la chaîne" });
    const fermer = element("button", { type: "button", className: "secondaire", textContent: "Fermer" });
    const retour = element("p", { className: "message succes", role: "status", hidden: true });
    const aide = element("p", { className: "proj-texte-html" });
    conteneur.replaceChildren(
      element("h3", { textContent: "Ajouter un défaut géométrique" }),
      grille, phrase, note, erreur, schema,
      element("div", { className: "ligne boutons" }, ajouter, fermer), retour, aide);

    let jeton = 0, courant = null; // courant : dernière réponse du pont sans erreur
    let pieces = [], signature = ""; // pièces de la chaîne active (App.analyser.pieces) et leur empreinte
    const valeur = (c) => { const v = nombre(c.value); return v === "" ? "" : v; };
    const choisie = () => pieces.find((x) => String(x.rang) === piece.value) || null;

    // Remet à jour la liste des pièces (la chaîne a pu changer) en gardant le choix ; le sens suit la pièce quand le choix change.
    function listerPieces() {
      const avant = choisie();
      const nouvelles = App.analyser.pieces();
      const empreinte = JSON.stringify(nouvelles);
      if (empreinte === signature) return;
      signature = empreinte;
      pieces = nouvelles;
      piece.replaceChildren(...pieces.map((x) => element("option", { value: String(x.rang), textContent: x.nom.trim() || `Ligne ${x.rang + 1} (sans nom)` })));
      const gardee = avant && (pieces.find((x) => x.rang === avant.rang && x.nom === avant.nom) || pieces.find((x) => x.nom === avant.nom));
      piece.value = String((gardee || pieces[0] || { rang: "" }).rang);
      if (!gardee && pieces[0]) sens.value = choisie().sens; // nouvelle pièce : son sens par défaut
    }

    // Schéma de la FAMILLE du type choisi (js/dessinsgeo.js) et aide du type.
    function majSchema() {
      const tv = nombre(t.value);
      const dessin = App.dessinDefaut(familleDe(type.value), { t: typeof tv === "number" && tv > 0 ? String(tv).replace(".", ",") : "t" });
      schema.innerHTML = `<svg viewBox="0 0 360 ${dessin.hauteur}" role="img">${dessin.contenu}</svg>`; // dessin écrit dans js/dessinsgeo.js
      schema.firstChild.setAttribute("aria-label", "Dessin : " + dessin.nom);
      aide.textContent = AIDE[type.value] || "";
    }

    // IT de la pièce choisie (es − ei, en mm) pour la phrase « IT effectif » ; vide si ses écarts ne sont pas saisis en nombres.
    function itDeLaPiece(cible) {
      const es = nombre(cible.es), ei = nombre(cible.ei);
      return typeof es === "number" && typeof ei === "number" && es > ei ? Math.round((es - ei) * 1e9) / 1e9 : "";
    }

    async function maj() {
      const mien = ++jeton;
      retour.hidden = true;
      majSchema();
      listerPieces();
      const cible = choisie();
      if (!cible) { // aucune ligne dans la chaîne active : rien à accompagner
        courant = null;
        ajouter.disabled = true;
        phrase.textContent = "";
        note.hidden = true;
        App.message(erreur, "erreur", "Aucune pièce dans la chaîne : ajoutez d'abord une ligne au tableau.");
        return;
      }
      if (t.value.trim() === "") { // rien de saisi : une invitation plutôt qu'une erreur
        courant = null;
        ajouter.disabled = true;
        phrase.textContent = "Saisissez la tolérance t du cadre (par exemple 0,05 mm).";
        note.hidden = erreur.hidden = true;
        return;
      }
      let r;
      try { r = JSON.parse(await pont.maillonGeometriqueTexte(type.value, valeur(t), "", "", sens.value, "uniforme", JSON.stringify(App.analyser.noms()), cible.nom, itDeLaPiece(cible))); } catch (e) { r = { erreur: "Erreur inattendue : " + e }; }
      if (mien !== jeton) return;
      courant = r.erreur ? null : r;
      ajouter.disabled = !courant;
      phrase.textContent = courant ? courant.phrase : "";
      App.message(erreur, "erreur", r.erreur || "");
      App.message(note, "info", courant ? courant.note : "");
    }

    for (const c of [type, t, sens]) c.addEventListener("input", maj);
    piece.addEventListener("focus", () => { const avant = piece.value; listerPieces(); if (piece.value !== avant) maj(); }); // la chaîne a pu changer depuis l'ouverture
    piece.addEventListener("change", () => { const p = choisie(); if (p) sens.value = p.sens; maj(); }); // le sens est celui de la pièce, modifiable ensuite
    ajouter.addEventListener("click", () => {
      const cible = choisie();
      if (!courant || !cible) return;
      const m = courant.maillon;
      const numero = App.analyser.insererSous(cible.rang, cible.nom, m);
      jeton++; // la réponse en cours porte l'ancien nom : tout est refait avec le nouveau
      if (!numero) { // la pièce a été renommée ou supprimée depuis le dernier calcul
        maj().then(() => App.message(erreur, "erreur", `La pièce « ${cible.nom} » n'existe plus dans la chaîne : choisissez une pièce de la liste.`));
        return;
      }
      App.message(retour, "succes", `« ${m.nom} » inséré juste sous « ${cible.nom} » (ligne ${numero} du tableau, ± t/2, IT = t). Son sens est celui de la pièce : changez-le si le défaut agit dans l'autre sens. Chaîne en diamètres, ou contact hors de la face : réglez la colonne « Facteur » de « Angle et levier ».`);
      maj().then(() => { retour.hidden = false; });
    });
    const ouvrir = (voir) => {
      conteneur.hidden = !voir;
      bouton.setAttribute("aria-expanded", String(voir));
      if (voir) { maj(); t.focus(); }
    };
    bouton.setAttribute("aria-expanded", "false");
    bouton.addEventListener("click", () => ouvrir(conteneur.hidden));
    fermer.addEventListener("click", () => { ouvrir(false); bouton.focus(); });
  }

  App.defautGeo = { monter };
})();
