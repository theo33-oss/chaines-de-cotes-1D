"use strict";
// Page « Assistant de chaîne » : des pièces, leurs cotes et leurs contacts à la chaîne de cotes minimale
// (core/construction.py du bureau). Les tableaux sont ceux de js/saisiepieces.js ; le calcul vient du pont.

(() => {
  const { $, nombre } = App;
  let pont = null;
  let saisie = null;
  let courant = null; // dernière chaîne affichée

  function condition() {
    const jmin = nombre($("as-jmin").value), jmax = nombre($("as-jmax").value);
    return [$("as-nom").value, typeof jmin === "number" ? jmin : 0, typeof jmax === "number" ? jmax : 1];
  }

  function afficher(r) {
    courant = r;
    $("as-resultat").hidden = !r;
    if (!r) return;
    $("as-tableau").replaceChildren(App.tableau(r.tableau));
    App.tracer($("as-fig"), r.fig);
    $("as-legende").textContent = r.legende;
    $("as-utiliser").disabled = !r.utilisable;
  }

  async function charger() {
    const d = JSON.parse(await pont.assistantExemple());
    $("as-nom").value = d.condition.nom;
    $("as-jmin").value = App.virgule(d.condition.jmin);
    $("as-jmax").value = App.virgule(d.condition.jmax);
    await saisie.poser({
      cotes: d.cotes.map((c) => ({ ...c, iso: c.iso ?? "", es: c.es ?? "", ei: c.ei ?? "", nom: c.nom ?? "" })),
      contacts: d.contacts, depart: d.depart, arrivee: d.arrivee,
    });
  }

  // « Tout effacer » : la saisie d'avant revient par le message « Annuler ».
  function vider() {
    const { cotes, contacts, choix } = saisie.donnees();
    const avant = { cotes, contacts, choix, depart: $("as-depart").value, arrivee: $("as-arrivee").value };
    saisie.vider();
    if (cotes.length || contacts.length) App.messageFlottant("Saisie effacée", "info", { libelle: "Annuler", agir: () => saisie.poser(avant) });
  }

  function utiliser() {
    if (!courant || !courant.utilisable) return;
    const reglages = App.analyser.probleme().reglages; // réglages gardés, comme sur le bureau
    App.afficherPage("analyser");
    App.analyser.charger({ condition: courant.condition, reglages, maillons: courant.maillons });
    window.scrollTo(0, 0);
  }

  async function apres(p) {
    pont = p;
    saisie = App.saisiePieces({ prefixe: "as", condition, afficher });
    saisie.brancher(p);
    $("as-exemple").addEventListener("click", () => charger().catch((e) => App.message($("as-erreur"), "erreur", "Erreur inattendue : " + e)));
    $("as-vider").addEventListener("click", vider);
    for (const id of ["as-nom", "as-jmin", "as-jmax"]) $(id).addEventListener("input", () => saisie.maj());
    $("as-utiliser").addEventListener("click", utiliser);
    await charger();
  }

  App.enregistrerPage({ id: "assistant", titre: "Assistant de chaîne", apres });
})();
