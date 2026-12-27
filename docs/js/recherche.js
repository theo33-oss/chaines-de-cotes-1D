"use strict";
// Recherche globale : « / » ou Ctrl+K ouvre une fenêtre pour aller à une page, une étape de l'étude ou un sujet
// (Cpk, Monte-Carlo, dilatation, ISO 286, Excel…). Flèches pour choisir, Entrée pour y aller, Échap pour fermer.

(() => {
  const { $ } = App;

  const sansAccent = (t) => String(t).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

  const etape = (id) => () => {
    if (!App.allerSection(id)) App.messageFlottant("Pas encore de résultat : cliquez sur « Calculer » dans la page Étude.", "info");
  };
  const page = (id) => () => App.afficherPage(id);

  // [titre, mots-clés, action]
  const ENTREES = [
    ["Accueil", "demarrer commencer presentation methodes limites", page("accueil")],
    ["Mes études", "enregistrer copies favoris exporter importer navigateur", () => { App.afficherPage("accueil"); requestAnimationFrame(() => { const m = $("mes-etudes"); if (m) { m.open = true; m.scrollIntoView({ behavior: "smooth" }); } }); }],
    ["Étude : départ (exemple, ouvrir, lien)", "exemple charger ouvrir enregistrer fichier json lien partage reprendre", etape("b-depart")],
    ["Étude : cote condition (Jmin, Jmax)", "jeu limites jmin jmax condition k sigma temperature reference tolerance generale 2768 decentrage deux cotes condition cf2", etape("b-condition")],
    ["Étude : maillons (cotes, sens, tolérances)", "cotes tolerances iso 286 h7 sens plus moins loi normale uniforme triangulaire dilatation materiau alpha effet thermique image", etape("b-maillons")],
    ["Étude : résultats et verdict", "calculer verdict pire des cas statistique rss monte-carlo cp cpk ppm pareto excel", etape("resultats")],
    ["Optimiser les tolérances", "repartir repartition cout budget procedes atelier resserrer", page("repartir")],
    ["Comparer des chaînes et des cotes condition", "comparatif plusieurs chaines colonnes scenarios ab cf nouvelle cote condition tableau cote a cote", page("comparer")],
    ["Dossier de validation", "dossier validation cartouche note de calcul html pdf word excel texte image resume controles", page("dossier")],
    ["Mécanisme (plusieurs chaînes)", "mecanisme assemblage chaines jeux fonctionnels", page("mecanisme")],
    ["Assistant de chaîne", "assistant construire pieces contacts surfaces", page("assistant")],
    ["Bibliothèque d'exemples", "exemples reducteur roulement bibliotheque cas", page("exemples")],
    ["Arbre / alésage (jeu et serrage)", "tolerances arbre alesage jeu serrage diametre ajustement h7 g6 iso 286 limites", page("arbrealesage")],
    ["Choisir un ajustement selon la fonction", "tolerances ajustement arbre alesage jeu serrage glissant assistant", page("ajustement")],
    ["Tables ISO 286", "iso 286 ecarts it tolerances normalisees tables", page("iso286")],
    ["Rotulage d'une liaison", "tolerances rotulage angle jeu guidage longueur rotule lineaire annulaire pivot glissant centrage", page("rotulage")],
    ["Convertisseur d'angles", "tolerances rotulage convertir angle degres minutes secondes radians milliradians mrad dms minute d'angle", page("angles")],
    ["Tolérances générales ISO 2768", "tolerances generales iso 2768 22081 mk fh cartouche lineaires angles chanfrein aretes abattues planeite rectitude perpendicularite symetrie battement", page("generales")],
    ["Tolérances géométriques ISO 1101", "tolerances geometriques gps symboles cadre planeite rectitude circularite cylindricite parallelisme perpendicularite inclinaison localisation position coaxialite concentricite symetrie battement profil", page("geometriques")],
    ["Règles de lecture d'un plan (enveloppe, références, Ⓜ, vis)", "tolerances geometriques gps enveloppe independance maximum de matiere etat virtuel references isostatisme 3-2-1 ambigu localisation groupe trous cz vis boulon jeu de passage inclusion", () => { App.afficherPage("geometriques"); requestAnimationFrame(() => { const m = $("geo-famille-regles"); m.open = true; m.scrollIntoView({ behavior: "smooth" }); }); }],
    ["Filetage (M, MF, G)", "tolerances filetage taraudage ecrou vis percage foret avant taraudage filet metrique pas gros fin gaz m3 m4 m5 m6 m8 m10 m12 m16 m20 mf g1/2 6h 6g angle helice", page("filetage")],
    ["Rugosité (Ra, Rz, classes N)", "tolerances rugosite etat de surface ra rz n1 n7 n8 usinage procede rectification tournage fraisage iso 1302 21920", page("rugosite")],
    ["Matériaux et dilatation", "materiaux dilatation alpha acier aluminium temperature courbes", page("materiaux")],
    ["Validation et formules (cas de référence)", "aides validation formules cas de reference verification solveur calcul a la main ecart attendu obtenu test controle pire cas monte-carlo iso 286 levier angle", page("validation")],
    ["Sources (bibliographie)", "aides sources bibliographie references normes liens cours methodes calcul iso tolerances filetage rugosite rotulage materiaux logiciels bibliotheques licences", page("sources")],
    ["Capabilité Cp et Cpk", "cp cpk capabilite ppm hors tolerance", etape("resultats")],
    ["Monte-Carlo", "simulation tirages aleatoires rebut", etape("resultats")],
    ["Pire des cas et statistique (RSS)", "pire des cas statistique rss somme quadratique", etape("resultats")],
    ["Exporter (Excel, Bloc-notes, image)", "exporter excel xlsx formules classeur bloc-notes txt copier image word demander a une ia", etape("resultats")],
  ];

  let dialogue = null, champ = null, liste = null, trouvees = [], actif = 0, ouvertPar = null;

  function chercher(q) {
    const mots = sansAccent(q).split(/\s+/).filter(Boolean);
    if (!mots.length) return ENTREES.slice(0, 8).map((e) => ({ e, score: 0 }));
    return ENTREES.map((e) => {
      const titre = sansAccent(e[0]), tout = titre + " " + e[1];
      let score = 0;
      for (const m of mots) {
        if (titre.split(/[\s:()'’,-]+/).some((w) => w.startsWith(m))) score += 3;
        else if (tout.includes(m)) score += 1;
        else return { e, score: -1 };
      }
      return { e, score };
    }).filter((x) => x.score > 0).sort((a, b) => b.score - a.score).slice(0, 8);
  }

  function rendre() {
    trouvees = chercher(champ.value);
    actif = Math.min(actif, Math.max(0, trouvees.length - 1));
    liste.replaceChildren(...trouvees.map((x, i) => {
      const li = Object.assign(document.createElement("li"), { id: "rech-" + i, textContent: x.e[0] });
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", String(i === actif));
      li.addEventListener("mousedown", (ev) => { ev.preventDefault(); aller(i); });
      return li;
    }));
    if (!trouvees.length) liste.append(Object.assign(document.createElement("li"), { className: "rech-vide", textContent: "Rien ne correspond. Essayez « cpk », « excel », « dilatation »…" }));
    champ.setAttribute("aria-activedescendant", trouvees.length ? "rech-" + actif : "");
  }

  function aller(i) {
    const x = trouvees[i];
    fermer(false);
    if (x) x.e[2]();
  }

  function fermer(rendreFocus = true) {
    if (dialogue && dialogue.open) dialogue.close();
    if (rendreFocus && ouvertPar && ouvertPar.isConnected) ouvertPar.focus();
  }

  function ouvrir() {
    if (!dialogue) construire();
    if (dialogue.open) return;
    ouvertPar = document.activeElement;
    champ.value = "";
    actif = 0;
    rendre();
    dialogue.showModal();
    champ.focus();
  }

  function construire() {
    dialogue = document.createElement("dialog");
    dialogue.id = "recherche";
    dialogue.setAttribute("aria-label", "Rechercher dans l'outil");
    const titre = Object.assign(document.createElement("p"), { className: "legende", textContent: "Aller à… (page, étape ou sujet). Échap pour fermer." });
    champ = Object.assign(document.createElement("input"), { type: "search", placeholder: "Rechercher : cpk, excel, dilatation, comparer…" });
    champ.setAttribute("role", "combobox");
    champ.setAttribute("aria-expanded", "true");
    champ.setAttribute("aria-controls", "rech-liste");
    champ.setAttribute("aria-label", "Rechercher");
    liste = Object.assign(document.createElement("ul"), { id: "rech-liste" });
    liste.setAttribute("role", "listbox");
    dialogue.append(titre, champ, liste);
    champ.addEventListener("input", () => { actif = 0; rendre(); });
    champ.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); actif = (actif + 1) % Math.max(1, trouvees.length); rendre(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); actif = (actif - 1 + Math.max(1, trouvees.length)) % Math.max(1, trouvees.length); rendre(); }
      else if (e.key === "Enter") { e.preventDefault(); aller(actif); }
    });
    dialogue.addEventListener("click", (e) => { if (e.target === dialogue) fermer(); }); // clic sur le fond
    document.body.append(dialogue);
  }

  function apres() {
    document.addEventListener("keydown", (e) => {
      const saisie = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName) || document.activeElement?.isContentEditable;
      if ((e.key === "k" || e.key === "K") && (e.ctrlKey || e.metaKey)) { e.preventDefault(); ouvrir(); }
      else if (e.key === "/" && !saisie && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); ouvrir(); }
    });
    const b = Object.assign(document.createElement("button"), { type: "button", className: "recherche-bouton", innerHTML: App.icone("recherche") + "<span>Rechercher</span>" }); // textes écrits ici
    b.title = "Aller à une page ou un sujet (touche / ou Ctrl+K)";
    b.setAttribute("aria-keyshortcuts", "/ Control+K");
    b.addEventListener("click", ouvrir);
    document.querySelector("#menu .principal")?.append(b);
  }

  App.enregistrerPage({ id: "recherche", module: true, titre: "Recherche", apres });
})();
