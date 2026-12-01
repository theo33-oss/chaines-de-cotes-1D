"use strict";
// Page « Générales » : tolérances générales ISO 2768 (calculette, tableaux, statut des normes) ; tout vient de pont.py.

(() => {
  const { $, nombre } = App;
  let pont = null;
  let natures = [];

  const nature = () => natures.find((n) => n.id === $("gen-nature").value);

  // Une carte par tableau : titre, façon de lire la plage, tableau.
  function carte(titre, legende, table, classe) {
    const bloc = Object.assign(document.createElement("section"), { className: "carte" });
    const contenu = Object.assign(document.createElement("div"), { className: classe });
    contenu.append(App.tableau(table));
    bloc.append(App.titre(titre, "h4"), App.legende(legende), contenu);
    return bloc;
  }

  let jeton = 0; // seule la réponse de la dernière saisie s'affiche
  async function calculer() {
    const mien = ++jeton;
    let r;
    try { r = JSON.parse(await pont.generalesCalculer($("gen-nature").value, $("gen-classe").value, nombre($("gen-dimension").value))); } catch (e) { r = { erreur: "Erreur inattendue : " + e }; }
    if (mien !== jeton) return;
    App.message($("gen-erreur"), "erreur", r.erreur || "");
    $("gen-resultat").replaceChildren(...(r.erreur ? [] : [App.metriques(r.valeurs)]));
  }

  // Autre caractéristique : ses classes (celle choisie est gardée si elle existe), sa dimension et sa règle de lecture.
  function changer() {
    const n = nature();
    const classe = $("gen-classe").value;
    App.remplir($("gen-classe"), n.classes, n.classes.some(([c]) => c === classe) ? classe : n.classeDefaut);
    $("gen-dimension-bloc").hidden = !n.libelle;
    $("gen-libelle").textContent = n.libelle;
    $("gen-dimension").value = n.defaut;
    $("gen-aide").textContent = n.aide;
    calculer();
  }

  async function apres(p) {
    pont = p;
    const d = JSON.parse(await pont.generalesDonnees());
    natures = d.natures;
    App.message($("gen-avertissement"), "avertissement", d.avertissement);
    App.remplir($("gen-nature"), natures.map((n) => [n.id, n.nom]), natures[0].id);
    $("gen-designation").textContent = d.designation;
    $("gen-tableaux").replaceChildren(...d.tableaux.map((t) => carte(t.titre, t.legende, t.table, "compact")));
    $("gen-regles").replaceChildren(App.tableau(d.regles));
    $("gen-statut").replaceChildren(App.tableau(d.statut));
    $("gen-indicatif").hidden = !d.changements.indicatif;
    $("gen-changements").replaceChildren(...d.changements.points.map((t) => Object.assign(document.createElement("li"), { textContent: t })));
    $("gen-nature").addEventListener("change", changer);
    $("gen-classe").addEventListener("change", calculer);
    $("gen-dimension").addEventListener("input", calculer);
    changer();
  }

  App.enregistrerPage({ id: "generales", titre: "Générales", apres });
})();
