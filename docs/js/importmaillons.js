"use strict";
// « Importer un CSV » (page Étude, tableau des maillons) : un fichier CSV (ou texte copié d'un tableur) devient des maillons,
// d'abord affichés en aperçu, puis ajoutés à la chaîne. La lecture est faite par le pont (maillonsImporter, qui appelle
// services/import_maillons.py) : un classeur .xlsx est refusé avec le conseil de l'enregistrer en CSV.

(() => {
  const element = (nom, proprietes, ...enfants) => {
    const el = Object.assign(document.createElement(nom), proprietes);
    el.append(...enfants);
    return el;
  };

  // Un CSV d'Excel français est souvent en Windows-1252 : UTF-8 d'abord, sinon Windows-1252.
  function lireTexte(octets) {
    try { return new TextDecoder("utf-8", { fatal: true }).decode(octets); } catch (e) { return new TextDecoder("windows-1252").decode(octets); }
  }

  function monter(conteneur, pont, bouton) {
    const fichier = element("input", { type: "file", accept: ".csv,.txt,.tsv,text/csv,text/plain" });
    fichier.setAttribute("aria-label", "Fichier CSV de maillons");
    const modele = element("button", { type: "button", className: "secondaire petit", textContent: "Télécharger un modèle CSV" });
    const erreur = element("p", { className: "message erreur", role: "alert", hidden: true });
    const info = element("p", { className: "message info", role: "status", hidden: true });
    const apercu = element("div", { className: "defile" });
    const ajouter = element("button", { type: "button", className: "primaire", textContent: "Ajouter à la chaîne", hidden: true });
    const fermer = element("button", { type: "button", className: "secondaire", textContent: "Fermer" });
    const retour = element("p", { className: "message succes", role: "status", hidden: true });
    let lus = null; // maillons lus sans erreur, en attente d'ajout

    conteneur.replaceChildren(
      element("h3", { textContent: "Importer un CSV" }),
      element("p", { className: "legende", textContent: "Une ligne de titres (Maillon, Sens, Cote nominale, ISO 286 ou ES et EI, Loi…), puis un maillon par ligne ; séparateur point-virgule, tabulation ou virgule. "
        + "Un classeur Excel : enregistrez-le d'abord en CSV. Les maillons lus s'affichent ici avant d'être ajoutés à la suite de la chaîne." }),
      element("div", { className: "ligne" }, fichier, modele), erreur, info, apercu,
      element("div", { className: "ligne boutons" }, ajouter, fermer), retour);

    function vider() {
      lus = null;
      apercu.replaceChildren();
      ajouter.hidden = true;
      erreur.hidden = info.hidden = retour.hidden = true;
    }

    async function lire() {
      const f = fichier.files[0];
      vider();
      if (!f) return;
      const noms = JSON.stringify(App.analyser.noms());
      let r;
      try {
        const texte = /\.(xlsx|xlsm|xls|ods)$/i.test(f.name) ? "" : lireTexte(new Uint8Array(await f.arrayBuffer())); // un classeur n'est pas lu : le pont donne le conseil
        r = JSON.parse(await pont.maillonsImporter(texte, f.name, noms));
      } catch (e) { r = { erreur: "Lecture impossible : " + e }; }
      if (r.erreur) return App.message(erreur, "erreur", r.erreur);
      apercu.replaceChildren(App.tableau(r.apercu));
      if (r.erreurs.length) { // une seule ligne fausse invalide l'import : rien n'est pris à moitié
        const liste = r.erreurs.slice(0, 8).join(" ");
        return App.message(erreur, "erreur", `${f.name} : ${r.erreurs.length} problème(s), rien n'est ajouté. ${liste}${r.erreurs.length > 8 ? " …" : ""} Corrigez le fichier puis choisissez-le de nouveau.`);
      }
      lus = r.maillons;
      ajouter.textContent = `Ajouter ${lus.length} maillon${lus.length > 1 ? "s" : ""} à la chaîne`;
      ajouter.hidden = false;
      App.message(info, "info", `${lus.length} maillon(s) lu(s) dans ${f.name}. Vérifiez l'aperçu, puis ajoutez-les à la chaîne.`);
    }

    fichier.addEventListener("change", lire);
    modele.addEventListener("click", async () => App.telecharger("modele_maillons.csv", "﻿" + await pont.maillonsModeleCsv(), "text/csv;charset=utf-8"));
    ajouter.addEventListener("click", () => {
      if (!lus) return;
      const n = lus.length;
      if (!App.analyser.ajouterMaillons(lus)) return App.message(erreur, "erreur", "Rien n'est ajouté : 200 maillons au plus.");
      vider();
      fichier.value = "";
      App.message(retour, "succes", `${n} maillon(s) ajouté(s) à la chaîne. Vérifiez le sens de chacun et que la chaîne se ferme. Ctrl+Z annule.`);
    });
    const ouvrir = (voir) => {
      conteneur.hidden = !voir;
      bouton.setAttribute("aria-expanded", String(voir));
      if (voir) fichier.focus();
    };
    bouton.setAttribute("aria-expanded", "false");
    bouton.addEventListener("click", () => ouvrir(conteneur.hidden));
    fermer.addEventListener("click", () => { ouvrir(false); bouton.focus(); });
  }

  App.importMaillons = { monter };
})();
