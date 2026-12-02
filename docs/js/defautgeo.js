"use strict";
// « Ajouter un défaut géométrique » (page Étude, tableau des maillons) : formulaire d'un défaut d'orientation ou de battement
// (type, zone t, longueur de référence L, levier d, sens, loi). Le maillon, le facteur et la phrase viennent du pont
// (maillonGeometriqueTexte, qui appelle core/geometrie.py) : aucun calcul ici, seulement le dessin (js/dessinsgeo.js).

(() => {
  const { $, nombre } = App;

  const TYPES = [
    ["parallelisme", "Parallélisme ∥"],
    ["perpendicularite", "Perpendicularité ⟂"],
    ["battement_axial", "Battement axial ↗ (avec levier)"],
    ["battement_radial", "Battement radial ↗ (± t/2, sans levier)"],
  ];

  const AIDE = [
    "<p><strong>d</strong> est la distance du point de la chaîne au <strong>milieu</strong> de la surface tolérée, mesurée le long de la surface, et <strong>L</strong> sa longueur ; "
    + "pour un battement axial, d = rayon du point d'appui et L = diamètre où le battement est mesuré.</p>",
    "<p>Le maillon vaut ± t/2 × 2d/L (jamais moins que ± t/2) et ne dépasse ± t/2 que si le point est hors de la surface (d &gt; L/2) ; "
    + "sur la surface, la zone ± t/2 couvre déjà la bascule et la forme.</p>",
    "<p>Une tolérance d'orientation ne place pas la surface : gardez la cote qui la situe. Si celle-ci borne déjà toute la surface "
    + "(enveloppe Ⓔ, localisation, profil), ce maillon compte t/2 de trop, du côté de la sécurité.</p>",
    "<p>Le levier ne sert qu'au parallélisme, à la perpendicularité et au battement <strong>axial</strong>. Le battement radial reste ± t/2 d'excentration, sans levier ; "
    + "une position Ø t se projette aussi en ± t/2 (déjà géré par l'application).</p>",
  ].join("");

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
    const type = App.remplir(element("select", { id: "dg-type" }), TYPES, "parallelisme");
    const t = saisie("dg-t", "0,05");
    const L = saisie("dg-L", "40");
    const d = saisie("dg-d", "60");
    const sens = App.remplir(element("select", { id: "dg-sens" }), [["+", "+ (agrandit le jeu)"], ["-", "− (réduit le jeu)"]], "+");
    const loi = App.remplir(element("select", { id: "dg-loi" }), [["uniforme", "Uniforme (habituel)"], ["normale", "Normale"], ["triangulaire", "Triangulaire"]], "uniforme");
    const champL = champ("Longueur de référence L (mm)", L, "Longueur de la surface tolérée (ou, pour un battement axial, diamètre où il est mesuré).");
    const champD = champ("Levier d (mm)", d, "Distance du point de la chaîne au MILIEU de la surface, mesurée le long de la surface.");
    const grille = element("div", { className: "grille" },
      champ("Type de défaut", type, "Parallélisme, perpendicularité ou battement : le défaut devient un maillon de cote nulle et d'écarts ± t/2."),
      champ("Tolérance t (mm)", t, "Largeur de la zone de tolérance du cadre."),
      champL, champD,
      champ("Sens dans la chaîne", sens, "« + » si l'agrandir agrandit le jeu, « − » s'il le réduit."),
      champ("Loi", loi, "Comment les pièces se répartissent dans la zone : uniforme par défaut."));
    const phrase = element("p", { className: "proj-valeurs", role: "status" });
    const note = element("p", { className: "message info", hidden: true });
    const erreur = element("p", { className: "message erreur", role: "alert", hidden: true });
    const schema = element("figure", { className: "schema dg-schema" });
    const ajouter = element("button", { type: "button", className: "primaire", textContent: "Ajouter à la chaîne" });
    const fermer = element("button", { type: "button", className: "secondaire", textContent: "Fermer" });
    const retour = element("p", { className: "message succes", role: "status", hidden: true });
    const aide = element("div", { className: "proj-texte-html" });
    aide.innerHTML = AIDE; // texte écrit ici
    conteneur.replaceChildren(
      element("h3", { textContent: "Ajouter un défaut géométrique" }),
      grille, phrase, note, erreur, schema,
      element("div", { className: "ligne boutons" }, ajouter, fermer), retour, aide);

    let jeton = 0, courant = null; // courant : dernière réponse du pont sans erreur
    const valeur = (c) => { const v = nombre(c.value); return v === "" ? "" : v; };

    function majSchema() {
      const tv = nombre(t.value), Lv = nombre(L.value), dv = nombre(d.value);
      const radial = type.value === "battement_radial";
      const rapport = !radial && typeof Lv === "number" && typeof dv === "number" && Lv > 0 && dv > 0 ? dv / Lv : null;
      const dessin = App.dessinLevier({ t: typeof tv === "number" ? String(tv).replace(".", ",") : "t", L: typeof Lv === "number" && !radial ? String(Lv).replace(".", ",") : "L", d: typeof dv === "number" && !radial ? String(dv).replace(".", ",") : "d", rapport });
      schema.innerHTML = `<svg viewBox="0 0 360 ${dessin.hauteur}" role="img">${dessin.contenu}</svg>`; // dessin écrit dans js/dessinsgeo.js
      schema.firstChild.setAttribute("aria-label", "Dessin : " + dessin.nom);
      schema.hidden = radial;
    }

    async function maj() {
      const mien = ++jeton;
      const radial = type.value === "battement_radial";
      champL.hidden = champD.hidden = radial;
      retour.hidden = true;
      majSchema();
      if (t.value.trim() === "") { // rien de saisi : une invitation plutôt qu'une erreur
        courant = null;
        ajouter.disabled = true;
        phrase.textContent = "Saisissez la tolérance t du cadre (par exemple 0,05 mm).";
        note.hidden = erreur.hidden = true;
        return;
      }
      let r;
      try { r = JSON.parse(await pont.maillonGeometriqueTexte(type.value, valeur(t), valeur(L), valeur(d), sens.value, loi.value, JSON.stringify(App.analyser.noms()))); } catch (e) { r = { erreur: "Erreur inattendue : " + e }; }
      if (mien !== jeton) return;
      courant = r.erreur ? null : r;
      ajouter.disabled = !courant;
      phrase.textContent = courant ? courant.phrase : "";
      App.message(erreur, "erreur", r.erreur || "");
      App.message(note, "info", courant ? courant.note : "");
    }

    for (const c of [type, t, L, d, sens, loi]) c.addEventListener("input", maj);
    ajouter.addEventListener("click", () => {
      if (!courant) return;
      const m = courant.maillon;
      App.analyser.ajouterMaillons([m]);
      App.message(retour, "succes", `« ${m.nom} » ajouté à la chaîne (facteur ${String(courant.facteur).replace(".", ",")}, visible dans la colonne « Facteur » de « Angle et levier »). Ajustez le sens et vérifiez que la chaîne se ferme.`);
      jeton++; // la réponse en cours porte l'ancien nom : tout est refait avec le nouveau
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
