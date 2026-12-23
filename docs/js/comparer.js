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
      if (!p) App.message($("cp-erreur"), "erreur", "Aucune répartition calculée : ouvrez le bloc « Optimiser », cliquez sur « Calculer », puis revenez ici.");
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
    const refus = await App.analyser.refusTolerance();
    if (mien !== jeton) return;
    if (refus) return App.message($("cp-erreur"), "erreur", refus);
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

  // ---------- « Comparer deux révisions » : révisions du fichier d'étude ouvert, et l'étude en cours ----------

  const EN_COURS = "cours";
  const libelleRevision = (r) => [r.indice, r.date, r.objet].filter(Boolean).join(" — ") || "Révision sans indice";

  // Listes A et B : les révisions de l'étude, plus l'étude en cours. Par défaut : la dernière révision contre l'étude en cours.
  function majRevisions() {
    const revisions = App.analyser.revisions().filter((r) => r && r.probleme);
    const choix = [...revisions.map((r, i) => [String(i), libelleRevision(r)]), [EN_COURS, "Étude en cours (non enregistrée)"]];
    const avant = [$("cr-a").value, $("cr-b").value];
    for (const [id, defaut] of [["cr-a", revisions.length ? String(revisions.length - 1) : EN_COURS], ["cr-b", EN_COURS]]) {
      const choisi = avant[id === "cr-a" ? 0 : 1]; // gardé, sauf si A et B étaient les mêmes (aucune révision jusque-là)
      App.remplir($(id), choix, avant[0] !== avant[1] && choix.some(([v]) => v === choisi) ? choisi : defaut);
    }
    $("cr-calculer").disabled = !revisions.length;
    $("cr-gestion").hidden = !revisions.length;
    const choisi = $("cr-choix").value;
    App.remplir($("cr-choix"), choix.slice(0, -1), Number(choisi) < revisions.length && choisi !== "" ? choisi : String(revisions.length - 1));
    $("cr-aide").textContent = revisions.length
      ? "A est la référence, B la variante ; les écarts sont B − A."
      : "Cette étude n'a pas encore de révision.";
  }

  async function creerRevision() {
    App.message($("cr-erreur"), "erreur", "");
    const d = new Date(), date = [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
    let r;
    try {
      r = JSON.parse(await pont.revisionAjouter(JSON.stringify(App.analyser.complete()), JSON.stringify(App.analyser.revisions()), date, $("cr-indice").value, $("cr-auteur").value, $("cr-objet").value));
    } catch (e) { r = { erreur: "Erreur inattendue : " + e }; }
    if (r.erreur) return App.message($("cr-erreur"), "erreur", r.erreur);
    $("cr-indice").value = $("cr-objet").value = "";
    App.analyser.poserRevisions(r.revisions, `Révision ${r.indice} enregistrée`);
  }

  const revisionChoisie = () => App.analyser.revisions().filter((r) => r && r.probleme)[Number($("cr-choix").value)];
  function chargerRevision() {
    const r = revisionChoisie();
    if (r && !App.analyser.chargerRevision(r)) App.message($("cr-erreur"), "erreur", "Révision illisible.");
  }
  function supprimerRevision() {
    const r = revisionChoisie();
    if (r) App.analyser.poserRevisions(App.analyser.revisions().filter((x) => x !== r), `Révision ${r.indice} supprimée`);
  }

  let jetonRev = 0;
  async function comparerRevisions() {
    const mien = ++jetonRev;
    App.message($("cr-erreur"), "erreur", "");
    $("cr-resultat").hidden = true;
    const refus = [$("cr-a").value, $("cr-b").value].includes(EN_COURS) ? await App.analyser.refusTolerance() : "";
    if (mien !== jetonRev) return;
    if (refus) return App.message($("cr-erreur"), "erreur", refus);
    const revisions = App.analyser.revisions().filter((r) => r && r.probleme);
    const lire = (v) => (v === EN_COURS ? { probleme: App.analyser.probleme(), nom: "Étude en cours" } : { probleme: revisions[Number(v)].probleme, nom: libelleRevision(revisions[Number(v)]) });
    if ($("cr-a").value === $("cr-b").value) return App.message($("cr-erreur"), "erreur", "Choisissez deux états différents pour A et B.");
    $("cr-calculer").disabled = true;
    try {
      const [a, b] = [lire($("cr-a").value), lire($("cr-b").value)];
      const r = JSON.parse(await pont.revisionsComparer(JSON.stringify(a.probleme), JSON.stringify(b.probleme), "A : " + a.nom, "B : " + b.nom));
      if (mien !== jetonRev) return;
      if (r.erreur) return App.message($("cr-erreur"), "erreur", r.erreur);
      $("cr-resultat").hidden = false;
      $("cr-saisie").replaceChildren(...(r.saisie.length ? r.saisie : ["Aucun changement de saisie entre ces deux états."]).map((t) => Object.assign(document.createElement("li"), { textContent: t })));
      $("cr-phrases").textContent = r.phrases.join(" ");
      $("cr-grandeurs").replaceChildren(App.tableau(r.grandeurs));
      $("cr-maillons").replaceChildren(App.tableau(r.maillons));
      App.tracer($("cr-fig"), r.fig);
      $("cr-legende").textContent = r.legende;
    } catch (e) {
      if (mien === jetonRev) App.message($("cr-erreur"), "erreur", "Erreur inattendue : " + e);
    } finally {
      if (mien === jetonRev) $("cr-calculer").disabled = !App.analyser.revisions().length;
    }
  }

  async function apres(p) {
    pont = p;
    App.remplir($("cp-exemple"), JSON.parse(await pont.exemples()).map((e) => [e.id, e.titre]));
    for (const r of document.querySelectorAll('input[name="cp-source"]')) r.addEventListener("change", majSource);
    $("cp-ouvrir").addEventListener("click", () => $("cp-fichier").click());
    $("cp-fichier").addEventListener("change", async (e) => { await ouvrirFichier(e.target.files[0]); e.target.value = ""; });
    $("cp-calculer").addEventListener("click", comparer);
    majSource();
    $("cr-calculer").addEventListener("click", comparerRevisions);
    $("cr-creer").addEventListener("click", creerRevision);
    $("cr-charger").addEventListener("click", chargerRevision);
    $("cr-supprimer").addEventListener("click", supprimerRevision);
    $("cmp-rev").addEventListener("toggle", () => { if ($("cmp-rev").open) majRevisions(); });
    document.addEventListener("etuderemplacee", () => { $("cr-resultat").hidden = true; majRevisions(); }); // fichier ouvert, exemple, « Annuler »
    majRevisions();
  }

  App.enregistrerPage({ id: "comparer", dans: "analyser", titre: "Comparer", apres });
})();
