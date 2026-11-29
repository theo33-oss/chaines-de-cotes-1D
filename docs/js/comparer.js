"use strict";
// Page « Comparer » : l'étude en cours (A) contre le résultat de la répartition, un exemple ou un fichier (B).

(() => {
  const { $ } = App;
  let pont = null;
  let fichierB = null; // problème lu dans le fichier choisi : { nom, probleme }

  const source = () => document.querySelector('input[name="cp-source"]:checked').value;

  function majSource() {
    $("cp-repartition").hidden = source() !== "repartition";
    $("cp-exemple-bloc").hidden = source() !== "exemple";
    $("cp-fichier-bloc").hidden = source() !== "fichier";
  }

  // Problème du scénario B ; null (et message) s'il n'est pas disponible.
  async function scenarioB() {
    if (source() === "repartition") {
      const p = App.repartition.dernier();
      if (!p) App.message($("cp-erreur"), "erreur", "Aucune répartition calculée : ouvrez la bloc « Optimiser », cliquez sur « Calculer », puis revenez ici.");
      return p && { probleme: p, nom: "B (répartition)" };
    }
    if (source() === "exemple") return { probleme: JSON.parse(await pont.charger($("cp-exemple").value)), nom: "B (exemple)" };
    if (!fichierB) App.message($("cp-erreur"), "erreur", "Choisissez un exemple ou ouvrez un fichier valide pour le scénario B.");
    return fichierB && { probleme: fichierB.probleme, nom: "B (fichier)" };
  }

  // A (l'étude) et B sont lus au clic ; seule la réponse de la dernière demande s'affiche.
  let jeton = 0;
  async function comparer() {
    const mien = ++jeton;
    App.message($("cp-erreur"), "erreur", "");
    $("cp-resultat").hidden = true;
    const a = App.analyser.probleme();
    $("cp-calculer").disabled = true;
    {
      try {
        const b = await scenarioB();
        if (!b || mien !== jeton) return;
        const r = JSON.parse(await pont.comparer(JSON.stringify(a), JSON.stringify(b.probleme), b.nom));
        if (mien !== jeton) return;
        if (r.erreur) return App.message($("cp-erreur"), "erreur", r.erreur);
        $("cp-resultat").hidden = false;
        $("cp-phrases").textContent = r.phrases.join(" ");
        $("cp-grandeurs").replaceChildren(App.tableau(r.grandeurs));
        $("cp-maillons").replaceChildren(App.tableau(r.maillons));
        App.tracer($("cp-fig"), r.fig);
        $("cp-legende").textContent = r.legende;
      } catch (e) {
        if (mien === jeton) App.message($("cp-erreur"), "erreur", "Erreur inattendue : " + e);
      } finally {
        if (mien === jeton) $("cp-calculer").disabled = false;
      }
    }
  }

  async function ouvrirFichier(f) {
    if (!f) return;
    let o;
    try { o = JSON.parse(await pont.ouvrir(await f.text())); } catch (e) { o = { erreur: "Lecture impossible : " + e }; }
    if (o.erreur) {
      fichierB = null;
      $("cp-fichier-nom").textContent = "";
      return App.message($("cp-erreur"), "erreur", o.erreur);
    }
    fichierB = { nom: f.name, probleme: o.probleme };
    $("cp-fichier-nom").textContent = "Fichier choisi : " + f.name;
    App.message($("cp-erreur"), "erreur", "");
  }

  async function apres(p) {
    pont = p;
    App.remplir($("cp-exemple"), JSON.parse(await pont.exemples()).map((e) => [e.id, e.titre]));
    for (const r of document.querySelectorAll('input[name="cp-source"]')) r.addEventListener("change", majSource);
    $("cp-ouvrir").addEventListener("click", () => $("cp-fichier").click());
    $("cp-fichier").addEventListener("change", async (e) => { await ouvrirFichier(e.target.files[0]); e.target.value = ""; });
    $("cp-calculer").addEventListener("click", comparer);
    majSource();
  }

  App.enregistrerPage({ id: "comparer", dans: "analyser", titre: "Comparer", apres });
})();
