"use strict";
// Page « Accueil » : trois actions pour démarrer, le reste (méthodes, outils, limites) sous « En savoir plus ».

(() => {
  const { $ } = App;

  async function apres() {
    $("ac-exemple").addEventListener("click", () => App.afficherPage("exemples"));
    $("ac-guide").addEventListener("click", () => {
      App.afficherPage("analyser");
      App.analyser.guide(true, 0);
      window.scrollTo(0, 0);
    });
    $("ac-expert").addEventListener("click", () => {
      App.afficherPage("analyser");
      App.analyser.guide(false);
      window.scrollTo(0, 0);
    });
    $("ac-ouvrir").addEventListener("click", () => {
      App.afficherPage("analyser");
      App.analyser.guide(false);
      App.analyser.ouvrirFichier(); // le clic vient de l'utilisateur : le navigateur accepte d'ouvrir le sélecteur
    });
    $("ac-assistant").addEventListener("click", () => App.afficherPage("assistant"));
    // liens vers tous les outils : construits ici, une fois toutes les pages enregistrées
    const titres = { analyser: "Étudier une chaîne", repartir: "Optimiser les tolérances", comparer: "Comparer deux scénarios", mecanisme: "Mécanisme (plusieurs chaînes)",
      dossier: "Dossier de validation", assistant: "Assistant de chaîne", exemples: "Bibliothèque d'exemples", arbrealesage: "Arbre et alésage (jeu, serrage)",
      ajustement: "Choisir un ajustement ISO 286", iso286: "Tables ISO 286", generales: "Tolérances générales ISO 2768",
      geometriques: "Tolérances géométriques ISO 1101", filetage: "Filetage (M, MF, G)", rugosite: "Rugosité", rotulage: "Rotulage d'une liaison", angles: "Convertisseur d'angles",
      materiaux: "Matériaux et dilatation", validation: "Validation et formules", sources: "Sources et bibliographie" };
    $("ac-outils").replaceChildren(...Object.entries(titres).map(([id, texte]) => {
      const b = Object.assign(document.createElement("button"), { type: "button", className: "secondaire", textContent: texte });
      b.dataset.page = id; // clé de la phrase d'infobulle (App : AIDES_NAVIGATION)
      b.addEventListener("click", () => App.afficherPage(id));
      return b;
    }));
  }

  App.enregistrerPage({ id: "accueil", titre: "Accueil", apres });
})();
