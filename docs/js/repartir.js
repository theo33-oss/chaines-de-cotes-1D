"use strict";
// Page « Optimiser les tolérances » : à partir de [Jmin ; Jmax], calcule les IT des maillons de la page Étude.
// Le calcul est celui du bureau (core/inverse.py, services/repartition.py) ; ici, seulement la saisie et l'affichage.

(() => {
  const { $, nombre } = App;
  const CLE_ATELIER = "chainecotes.atelier"; // valeurs d'atelier gardées dans ce navigateur (même fichier que le bureau)
  const CHAMPS = [["c", "c (coût à IT = 0,1 mm)"], ["n", "n (exposant)"], ["itmin", "IT mini"], ["itmax", "IT maxi"]];
  let pont = null;
  let base = []; // procédés et valeurs indicatives
  let noms = []; // noms des maillons de la page Étude
  let signatureNoms = "";
  let figes = new Set();
  let reglagesSet = new Set(); // maillons de réglage : leurs écarts sont décalés
  let modifiablesSet = new Set(); // pièces dont la cote nominale peut changer
  let procedesMaillons = [];
  let atelier = {}; // valeurs d'atelier qui diffèrent des valeurs indicatives : {procédé: {c, n, itmin, itmax}}
  let dernier = null; // dernier résultat : { ecarts, apres, signature }

  const choix = (nom) => document.querySelector(`input[name="${nom}"]:checked`).value;
  const cout = () => choix("rp-methode") === "cout_minimal";

  // ---------- valeurs d'atelier ----------

  function messageAtelier(niveau, texte) {
    App.message($("rp-at-message"), niveau, texte);
  }

  async function garderAtelier() {
    let r;
    try { r = JSON.parse(await pont.atelierExporter(JSON.stringify(atelier))); } catch (e) { return messageAtelier("erreur", "Erreur inattendue : " + e); }
    if (r.erreur) return messageAtelier("erreur", r.erreur);
    try {
      localStorage.setItem(CLE_ATELIER, r.contenu);
      messageAtelier("succes", "Valeurs de l'atelier gardées dans ce navigateur (reprises à chaque visite).");
    } catch (e) {
      messageAtelier("avertissement", "Ce navigateur refuse de garder les valeurs : utilisez « Exporter (.json) ».");
    }
  }

  async function lireAtelierGarde(p) {
    try {
      const texte = localStorage.getItem(CLE_ATELIER);
      if (!texte) return;
      const r = JSON.parse(await p.atelierImporter(texte));
      if (r.valeurs) atelier = r.valeurs;
    } catch (e) { /* stockage indisponible : valeurs indicatives */ }
  }

  function champsAtelier() {
    const utilises = [...new Set(procedesMaillons)];
    $("rp-atelier").replaceChildren(...utilises.map((pid) => {
      const b = base.find((x) => x.id === pid);
      const bloc = document.createElement("div");
      bloc.append(App.titre(b.nom, "h4"));
      const grille = document.createElement("div");
      grille.className = "grille";
      for (const [champ, libelle] of CHAMPS) {
        const l = document.createElement("label");
        l.textContent = libelle;
        const i = Object.assign(document.createElement("input"), { type: "text", inputMode: "decimal", value: String((atelier[pid] || {})[champ] ?? b[champ]).replace(".", ",") });
        i.addEventListener("input", () => {
          const v = nombre(i.value);
          const entier = champ.startsWith("it");
          if (typeof v !== "number" || !(v > 0) || (entier && !Number.isInteger(v))) return; // valeur incomplète : ignorée
          atelier[pid] = { ...(atelier[pid] || {}), [champ]: v };
          if (v === b[champ]) delete atelier[pid][champ];
          if (!Object.keys(atelier[pid]).length) delete atelier[pid];
        });
        l.append(i);
        grille.append(l);
      }
      bloc.append(grille);
      return bloc;
    }));
  }

  // ---------- saisie ----------

  function figesEtReglage() {
    const signature = noms.join("|");
    if (signature !== signatureNoms) { // la liste ou l'ordre a changé : jamais le mauvais maillon
      signatureNoms = signature;
      figes = new Set();
      reglagesSet = new Set(noms.length ? [0] : []); // par défaut : le premier maillon (libre) sert de réglage
      modifiablesSet = new Set();
      procedesMaillons = noms.map(() => base[0].id);
    }
    $("rp-figes").replaceChildren(...noms.map((n, i) => {
      const l = document.createElement("label");
      l.className = "case";
      const c = Object.assign(document.createElement("input"), { type: "checkbox", checked: figes.has(i) });
      c.addEventListener("change", () => { c.checked ? figes.add(i) : figes.delete(i); reglage(); procedesChoix(); });
      l.append(c, document.createTextNode(" " + n));
      return l;
    }));
    reglage();
    procedesChoix();
  }

  // Cases « réglage » et « modifiable » : un maillon figé n'est coché dans aucun des deux groupes (case grisée).
  function reglage() {
    for (const i of figes) { reglagesSet.delete(i); modifiablesSet.delete(i); }
    const libres = noms.map((n, i) => i).filter((i) => !figes.has(i));
    if (libres.length && !libres.some((i) => reglagesSet.has(i) || modifiablesSet.has(i))) reglagesSet.add(libres[0]);
    const groupe = (id, ensemble) => $(id).replaceChildren(...noms.map((n, i) => {
      const l = document.createElement("label");
      l.className = "case";
      const c = Object.assign(document.createElement("input"), { type: "checkbox", checked: ensemble.has(i), disabled: figes.has(i) });
      c.addEventListener("change", () => { c.checked ? ensemble.add(i) : ensemble.delete(i); });
      l.append(c, document.createTextNode(" " + n));
      return l;
    }));
    groupe("rp-reglages", reglagesSet);
    groupe("rp-modifiables", modifiablesSet);
  }

  function procedesChoix() {
    $("rp-cout").hidden = !cout();
    if (!cout()) return;
    $("rp-procedes").replaceChildren(...noms.map((n, i) => {
      const l = document.createElement("label");
      l.textContent = n;
      const s = document.createElement("select");
      App.remplir(s, base.map((b) => [b.id, b.nom]), procedesMaillons[i]);
      s.disabled = figes.has(i);
      s.addEventListener("change", () => { procedesMaillons[i] = s.value; champsAtelier(); });
      l.append(s);
      return l;
    }));
    champsAtelier();
  }

  function afficher() {
    noms = App.analyser.noms();
    const [jmin, jmax] = App.analyser.limites();
    $("rp-jmin").value = jmin;
    $("rp-jmax").value = jmax;
    figesEtReglage();
    $("rp-appliquer").disabled = !dernier || dernier.signature !== JSON.stringify(App.analyser.probleme());
  }

  // ---------- calcul et résultat ----------

  function resultat(r) {
    $("rp-resultat").hidden = false;
    // Verdict honnête : orange quand la conformité ne tient qu'avec un gros décalage du maillon de réglage.
    App.message($("rp-message"), r.niveau || (r.tenue ? "succes" : "erreur"), r.message + (r.avertissement ? " " + r.avertissement : ""));
    App.tracer($("rp-schema"), r.schema.fig);
    $("rp-schema-legende").textContent = r.schema.legende;
    $("rp-valeurs").replaceChildren(App.metriques(r.valeurs));
    $("rp-valeurs-cout").replaceChildren(...(r.metriquesCout ? [App.metriques(r.metriquesCout)] : []));
    $("rp-tableau").replaceChildren(App.tableau(r.tableau));
    $("rp-figures").replaceChildren(...r.figures.flatMap((f, i) => {
      const d = document.createElement("div");
      d.className = "figure";
      d.dataset.cle = "rp-figure-" + i;
      setTimeout(() => App.tracer(d, f.fig), 0); // le tracé a besoin que la figure soit dans la page
      return [d, App.legende(f.legende)];
    }));
    $("rp-explication").replaceChildren(...r.explication.flatMap((b) => {
      const t = document.createElement("div");
      t.innerHTML = App.markdown(b.texte); // texte échappé par App.markdown
      return [t, ...b.formules.map((f) => Object.assign(document.createElement("div"), { className: "formule", innerHTML: f }))]; // HTML de texVersHtml
    }));
    const pr = r.procedes;
    $("rp-procedes-utilises").replaceChildren(...(pr ? [
      App.titre("Procédés utilisés et leurs paramètres"), App.legende(pr.legende), App.tableau(pr.tableau),
      ...(pr.avertissement ? [Object.assign(document.createElement("p"), { className: "message avertissement", textContent: pr.avertissement })] : []),
    ] : []));
  }

  // Les réglages sont lus au clic ; seule la réponse du dernier calcul demandé s'affiche.
  let jeton = 0;
  async function calculer() {
    const mien = ++jeton;
    App.message($("rp-erreur"), "erreur", "");
    App.message($("rp-appliquee"), "succes", "");
    const refus = await App.analyser.refusTolerance();
    if (mien !== jeton) return;
    if (refus) {
      $("rp-resultat").hidden = true;
      dernier = null;
      $("rp-appliquer").disabled = true;
      $("rp-calculer").disabled = false;
      return App.message($("rp-erreur"), "erreur", refus);
    }
    const probleme = App.analyser.probleme();
    $("rp-calculer").disabled = true;
    {
      try {
        const r = JSON.parse(await pont.repartir(
          JSON.stringify(probleme), choix("rp-methode"), choix("rp-critere"), JSON.stringify([...figes]),
          JSON.stringify([...reglagesSet].sort((a, b) => a - b)), JSON.stringify(procedesMaillons), JSON.stringify(atelier), $("rp-arrondi").checked,
          JSON.stringify([...modifiablesSet].sort((a, b) => a - b))));
        if (mien !== jeton) return;
        if (r.erreur) {
          $("rp-resultat").hidden = true;
          dernier = null;
          App.message($("rp-erreur"), "erreur", r.erreur + (r.erreur.includes("Jmin") ? " Saisissez les deux limites." : ""));
        } else {
          dernier = { ecarts: r.ecarts, apres: r.apres, signature: JSON.stringify(probleme) };
          resultat(r);
        }
      } catch (e) {
        if (mien === jeton) App.message($("rp-erreur"), "erreur", "Erreur inattendue : " + e);
      } finally {
        if (mien === jeton) {
          $("rp-calculer").disabled = false;
          $("rp-appliquer").disabled = !dernier;
        }
      }
    }
  }

  function appliquer() {
    if (!dernier) return;
    const avant = App.analyser.probleme().maillons;
    App.analyser.appliquerEcarts(dernier.ecarts);
    const apres = App.analyser.probleme().maillons;
    const cotes = noms.map((n, i) => [n, avant[i]?.cote, apres[i]?.cote]).filter(([, a, b]) => a !== undefined && String(a) !== String(b));
    dernier.signature = JSON.stringify(App.analyser.probleme());
    $("rp-appliquer").disabled = false;
    App.message($("rp-appliquee"), "succes", "Tolérances appliquées à l'étude : la page Étude utilise maintenant ces écarts (la désignation ISO des maillons non figés est vidée)."
      + (cotes.length ? " Cote nominale modifiée : " + cotes.map(([n, a, b]) => `« ${n} » ${String(a).replace(".", ",")} → ${String(b).replace(".", ",")} mm`).join(" ; ") + "." : ""));
  }

  async function apres(p) {
    const d = JSON.parse(await p.procedes());
    base = d.procedes;
    await lireAtelierGarde(p);
    pont = p; // la page est prête : afficher() peut servir
    for (const id of ["rp-jmin", "rp-jmax"]) $(id).addEventListener("input", () => App.analyser.poserLimites($("rp-jmin").value, $("rp-jmax").value));
    for (const r of document.querySelectorAll('input[name="rp-methode"]')) r.addEventListener("change", procedesChoix);
    $("rp-calculer").addEventListener("click", calculer);
    $("rp-appliquer").addEventListener("click", appliquer);
    $("rp-at-garder").addEventListener("click", garderAtelier);
    $("rp-at-effacer").addEventListener("click", () => {
      atelier = {};
      try { localStorage.removeItem(CLE_ATELIER); } catch (e) { /* rien à effacer */ }
      champsAtelier();
      messageAtelier("info", "Valeurs indicatives rétablies.");
    });
    $("rp-at-exporter").addEventListener("click", async () => {
      let r;
      try { r = JSON.parse(await pont.atelierExporter(JSON.stringify(atelier))); } catch (e) { return messageAtelier("erreur", "Erreur inattendue : " + e); }
      if (r.erreur) return messageAtelier("erreur", r.erreur);
      App.telecharger("procedes_atelier.json", r.contenu);
      messageAtelier("succes", "Valeurs de l'atelier exportées : procedes_atelier.json.");
    });
    $("rp-at-importer").addEventListener("click", () => $("rp-at-fichier").click());
    $("rp-at-fichier").addEventListener("change", async (e) => {
      const f = e.target.files[0];
      e.target.value = "";
      if (!f) return;
      let r;
      try { r = JSON.parse(await pont.atelierImporter(await f.text())); } catch (e) { return messageAtelier("erreur", "Lecture impossible : " + e); }
      if (r.erreur) return messageAtelier("erreur", r.erreur);
      atelier = r.valeurs;
      champsAtelier();
      messageAtelier("succes", `Valeurs de l'atelier importées de « ${f.name} ».`);
    });
    afficher();
  }

  App.repartition = { dernier: () => (dernier ? dernier.apres : null) };
  App.enregistrerPage({ id: "repartir", dans: "analyser", titre: "Optimiser", apres, afficher: () => { if (pont) afficher(); } });
})();
