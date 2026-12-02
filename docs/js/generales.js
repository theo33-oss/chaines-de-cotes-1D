"use strict";
// Page « Générales » : tolérances générales ISO 2768 (calculette, tableaux, statut des normes) ; tout vient de pont.py.

(() => {
  const { $, nombre } = App;
  let pont = null;
  let natures = [];

  App.accesSections($("page-generales"), $("page-generales").querySelector("h2"), [
    { id: "gen-b-calcul", libelle: "Calculette", aide: "La tolérance d'une cote sans indication, selon la classe choisie." },
    { id: "gen-b-tableaux", libelle: "Tableaux", aide: "Les tableaux de l'ISO 2768, éditions de 1989, avec un schéma chacun." },
    { id: "gen-b-regles", libelle: "Sans tableau", aide: "Les caractéristiques sans tableau, avec leur règle de lecture." },
    { id: "gen-b-statut", libelle: "Statut", aide: "Le statut de chaque partie de la norme ISO 2768." },
    { id: "gen-b-edition", libelle: "Édition 2026", aide: "Ce qui change dans l'édition 2026 de la norme." },
  ], "Aller à une section de la page Tolérances générales");

  const nature = () => natures.find((n) => n.id === $("gen-nature").value);

  // Une carte par tableau : titre, schéma de ce que la table mesure, façon de lire la plage, tableau.
  function carte(titre, legende, table, nature) {
    const bloc = Object.assign(document.createElement("section"), { className: "carte" });
    const contenu = Object.assign(document.createElement("div"), { className: "compact" });
    contenu.append(App.tableau(table));
    bloc.append(App.titre(titre, "h4"), App.schema2768(nature), App.legende(legende), contenu);
    return bloc;
  }

  let jeton = 0; // seule la réponse de la dernière saisie s'affiche
  async function calculer() {
    const mien = ++jeton;
    const id = $("gen-nature").value, saisie = nombre($("gen-dimension").value);
    let r;
    try { r = JSON.parse(await pont.generalesCalculer(id, $("gen-classe").value, saisie)); } catch (e) { r = { erreur: "Erreur inattendue : " + e }; }
    if (mien !== jeton) return;
    App.message($("gen-erreur"), "erreur", r.erreur || "");
    $("gen-resultat").replaceChildren(...(r.erreur ? [] : [App.metriques(r.valeurs)]));
    // le schéma reste affiché ; en cas d'erreur il ne porte aucune valeur
    const dimension = !r.erreur && nature().libelle ? String(+saisie.toPrecision(10)).replace(".", ",") : "";
    $("gen-schema").replaceChildren(App.schema2768(id, r.erreur ? null : r.valeurs, dimension));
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
    $("gen-tableaux").replaceChildren(...d.tableaux.map((t, i) => carte(t.titre, t.legende, t.table, natures[i].id))); // même ordre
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
