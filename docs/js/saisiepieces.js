"use strict";
// Saisie par pièces (tableau des cotes, tableau des contacts, surfaces du jeu), partagée par la page « Assistant de chaîne »
// (js/assistant.js) et par la vue « Pièces » de l'étude (js/piecesetude.js). Le calcul vient du pont (pont.assistant).

(() => {
  const { $, nombre } = App;
  const LOIS = ["normale", "uniforme", "triangulaire"];
  const COLONNES = [
    ["piece", "Pièce"], ["de", "De (surface)"], ["vers", "Vers (surface)"], ["cote", "Cote (mm)"], ["iso", "ISO 286"],
    ["es", "ES (mm)"], ["ei", "EI (mm)"], ["loi", "Loi"], ["nom", "Nom du maillon"],
  ];

  // prefixe : début des identifiants de la page (« as », « ep »). condition() : [nom, jmin, jmax] envoyés au pont.
  // afficher(chaine, reponse) : appelé à chaque réponse retenue ; chaine vaut null si la saisie n'en forme pas.
  // noter(cote, cle, ligne) : appelé à chaque saisie de l'utilisateur (sans argument : ajout, retrait, liste).
  // fixes : vrai pour garder les surfaces et la chaîne choisies tant que l'utilisateur ne les change pas.
  App.saisiePieces = ({ prefixe, condition, afficher, noter = () => {}, fixes = false }) => {
    const id = (nom) => $(`${prefixe}-${nom}`);
    let pont = null;
    let cotes = []; // [{ piece, de, vers, cote, iso, es, ei, loi, nom }] ; les autres champs ne partent pas au pont
    let contacts = []; // [{ a, b }]
    let noeuds = []; // surfaces « Pièce.surface » connues (renvoyées par le pont)
    let voulu = { depart: "", arrivee: "" }, choisi = 0; // avec `fixes` : surfaces et chaîne choisies
    let minuterie = null, enCours = null, jeton = 0;

    const differe = () => { clearTimeout(minuterie); minuterie = setTimeout(maj, 300); };

    // ---------- tableaux ----------

    function ligneCote(c, i) {
      const tr = document.createElement("tr");
      for (const [cle, libelle] of COLONNES) {
        const td = document.createElement("td");
        let champ;
        if (cle === "loi") {
          champ = App.remplir(document.createElement("select"), LOIS.map((l) => [l, l]), c.loi || "normale");
        } else {
          const v = c[cle] ?? "";
          champ = Object.assign(document.createElement("input"), { type: "text", value: typeof v === "number" ? App.virgule(v) : v, maxLength: 200 });
          if (["cote", "es", "ei"].includes(cle)) champ.inputMode = "decimal";
        }
        champ.dataset.cle = cle;
        champ.setAttribute("aria-label", `${libelle}, ligne ${i + 1}`);
        champ.addEventListener("input", () => { c[cle] = champ.value; noter(c, cle, tr); differe(); });
        td.append(champ);
        tr.append(td);
      }
      tr.append(boutonRetrait(`Retirer la cote ${i + 1}`, () => { cotes.splice(i, 1); tableaux(); rendreFocus("cotes", i, "button", "ajout-cote"); noter(); maj(); }));
      return tr;
    }

    function ligneContact(c, i) {
      const tr = document.createElement("tr");
      for (const cle of ["a", "b"]) {
        const td = document.createElement("td");
        const options = [["", "(choisir)"], ...noeuds.map((n) => [n, n])];
        if (c[cle] && !noeuds.includes(c[cle])) options.push([c[cle], c[cle]]); // surface plus connue : garde la saisie, le pont la signalera
        const s = App.remplir(document.createElement("select"), options, c[cle] || "");
        s.setAttribute("aria-label", `Surface ${cle === "a" ? 1 : 2}, contact ${i + 1}`);
        s.addEventListener("change", () => { c[cle] = s.value; noter(); differe(); });
        td.append(s);
        tr.append(td);
      }
      tr.append(boutonRetrait(`Retirer le contact ${i + 1}`, () => { contacts.splice(i, 1); tableaux(); rendreFocus("contacts", i, "button", "ajout-contact"); noter(); maj(); }));
      return tr;
    }

    // Tableau refait : le focus revient à la ligne de même rang (ou à la dernière), sinon au bouton d'ajout.
    function rendreFocus(nom, i, selecteur, ajout) {
      const lignes = id(nom).tBodies[0].rows;
      (lignes[Math.min(i, lignes.length - 1)]?.querySelector(selecteur) || id(ajout)).focus();
    }

    function boutonRetrait(libelle, action) {
      const td = document.createElement("td");
      const b = Object.assign(document.createElement("button"), { type: "button", textContent: "✕" });
      b.setAttribute("aria-label", libelle);
      b.dataset.simple = ""; // un double-clic ne retire pas aussi la ligne suivante
      b.addEventListener("click", action);
      td.append(b);
      return td;
    }

    function remplirTableau(nom, titres, lignes) {
      const tr = document.createElement("tr");
      tr.append(...titres.map((t) => Object.assign(document.createElement("th"), { textContent: t })), document.createElement("th"));
      id(nom).tHead.replaceChildren(tr);
      id(nom).tBodies[0].replaceChildren(...lignes);
    }
    const tableauContacts = () => remplirTableau("contacts", ["Surface 1", "Surface 2"], contacts.map(ligneContact));

    function tableaux() {
      remplirTableau("cotes", COLONNES.map(([, l]) => l), cotes.map(ligneCote));
      tableauContacts();
    }

    // ---------- calcul ----------

    // Cotes envoyées au pont : nombres écrits « 0,25 » compris ; une case vide reste vide.
    const cotesPourPont = () => cotes.map(({ lien, ...c }) => ({ ...c, cote: nombre(c.cote), es: nombre(c.es), ei: nombre(c.ei) }));

    // Surface choisie qui n'existe plus : elle reste affichée dans sa liste (jamais remplacée en silence).
    function montrerChoisie(select, v) {
      if (!v) return;
      if (![...select.options].some((o) => o.value === v)) select.add(new Option(`${v} (introuvable)`, v));
      select.value = v;
    }

    // Seule la réponse de la dernière saisie s'affiche (jeton) ; rend vrai si une chaîne a été affichée.
    async function calcul(choix) {
      const mien = ++jeton;
      choisi = choix;
      let r;
      try {
        r = JSON.parse(await pont.assistant(JSON.stringify(cotesPourPont()), JSON.stringify(contacts), (fixes && voulu.depart) || id("depart").value,
          (fixes && voulu.arrivee) || id("arrivee").value, ...condition(), choix));
      } catch (e) {
        if (mien === jeton) App.message(id("erreur"), "erreur", "Erreur inattendue : " + e);
        return false;
      }
      if (mien !== jeton) return false;
      const anciens = noeuds.join("|");
      noeuds = r.surfaces;
      if (noeuds.join("|") !== anciens) {
        App.remplir(id("depart"), noeuds.map((n) => [n, n]), r.depart ?? noeuds[0]);
        App.remplir(id("arrivee"), noeuds.map((n) => [n, n]), r.arrivee ?? noeuds[1]);
        const actif = document.activeElement;
        if (!(actif && actif.closest && actif.closest(`#${prefixe}-contacts`))) tableauContacts(); // les listes des contacts suivent les surfaces
      } else {
        if (r.depart) id("depart").value = r.depart;
        if (r.arrivee) id("arrivee").value = r.arrivee;
      }
      if (fixes) { montrerChoisie(id("depart"), voulu.depart); montrerChoisie(id("arrivee"), voulu.arrivee); }
      App.message(id("info"), "info", r.info || "");
      App.message(id("erreur"), "erreur", r.erreur || "");
      const chaine = r.maillons ? r : null, plusieurs = chaine ? r.plusieurs : [];
      id("plusieurs").hidden = !plusieurs.length;
      if (chaine) choisi = r.choisi;
      if (plusieurs.length) {
        App.remplir(id("choix"), plusieurs.map((t, j) => [j, t]), r.choisi);
        App.message(id("info"), "info", `${plusieurs.length} chaînes de même longueur relient ces surfaces : choisissez celle de votre mécanisme.`);
      }
      // une limite absente est envoyée au pont comme ± 10¹⁸ (core/nombres.py l'écrit « 1·10¹⁸ »)
      id("avertissements").replaceChildren(...(chaine ? r.avertissements : []).map((t) => Object.assign(document.createElement("p"),
        { className: "message avertissement", textContent: t.replace(/[-−]1·10¹⁸/g, "−∞").replace(/1·10¹⁸/g, "+∞") })));
      afficher(chaine, r);
      return !!chaine;
    }

    // Calcul immédiat ; sans `choix`, la première chaîne (ou, avec `fixes`, la chaîne déjà choisie).
    function maj(choix) {
      clearTimeout(minuterie);
      minuterie = null;
      const p = calcul(choix ?? (fixes ? choisi : 0));
      const fin = () => { if (enCours === p) enCours = null; };
      enCours = p;
      p.then(fin, fin);
      return p;
    }

    return {
      brancher(p) {
        pont = p;
        id("ajout-cote").addEventListener("click", () => { cotes.push({ loi: "normale" }); tableaux(); rendreFocus("cotes", cotes.length - 1, "input", "ajout-cote"); noter(); differe(); });
        id("ajout-contact").addEventListener("click", () => { contacts.push({}); tableaux(); rendreFocus("contacts", contacts.length - 1, "select", "ajout-contact"); noter(); differe(); });
        for (const nom of ["depart", "arrivee"]) id(nom).addEventListener("input", () => {
          if (fixes) { voulu[nom] = id(nom).value; choisi = 0; }
          noter();
          maj();
        });
        id("choix").addEventListener("change", (e) => { noter(); maj(Number(e.target.value)); });
      },
      // Remplace toute la saisie par { cotes, contacts, depart, arrivee, choix } et la calcule.
      poser(d) {
        cotes = d.cotes.map((c) => ({ ...c }));
        contacts = d.contacts.map((c) => ({ ...c }));
        voulu = { depart: d.depart || "", arrivee: d.arrivee || "" };
        noeuds = [];
        for (const nom of ["depart", "arrivee"]) App.remplir(id(nom), voulu[nom] ? [[voulu[nom], voulu[nom]]] : [], voulu[nom]);
        tableaux();
        return maj(d.choix || 0);
      },
      vider() {
        cotes = [];
        contacts = [];
        tableaux();
        maj();
      },
      maj,
      // Saisie en cours, avec `fixes` (les cotes sont les objets eux-mêmes).
      donnees: () => ({ cotes, contacts, depart: voulu.depart, arrivee: voulu.arrivee, choix: choisi }),
      // Surfaces choisies qui n'existent plus (renommées ou retirées).
      perdues: () => (noeuds.length < 2 ? [] : [voulu.depart, voulu.arrivee].filter((v) => v && !noeuds.includes(v))),
      // Abandonne le calcul demandé : sa réponse ne sera pas affichée.
      annuler() { clearTimeout(minuterie); minuterie = null; enCours = null; jeton++; },
      // Lance sans attendre la saisie encore en pause ; rend le calcul en cours, ou null.
      attente: () => (minuterie ? maj() : enCours),
    };
  };
})();
