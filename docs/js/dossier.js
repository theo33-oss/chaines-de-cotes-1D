"use strict";
// Page « Dossier de validation » : cartouche, choix du contenu (résumé court ou dossier complet), calculs refaits sans le
// solveur (services/validation.py), aperçu, puis Word, Excel, texte, HTML ou image (services/dossier_formats.py).
// Options : sections à inclure, mise « revue » et logo du Word. Le logo reste dans ce navigateur (localStorage) : il ne
// va jamais dans le fichier d'étude et n'est envoyé qu'à Python, en mémoire, pour l'en-tête du fichier Word.

(() => {
  const { $ } = App;
  let pont = null;
  let champs = []; // [{ cle, libelle }]
  let resultat = null; // dernier dossier généré : { probleme, options (textes donnés au pont), contenus: { resume, complet } }
  let enCours = false;
  let sectionsDepart = []; // ids cochés au départ (ceux du dossier complet de départ), donnés par Python
  const CLE_LOGO = "chainecotes.dossier.logo";
  const TYPES_LOGO = { "image/png": [0x89, 0x50, 0x4e, 0x47], "image/jpeg": [0xff, 0xd8, 0xff] }; // type accepté → octets d'en-tête
  let logoMax = 200 * 1024; // octets ; la valeur de Python (dossierOptionsDonnees) la remplace
  let logo = null; // { nom, type, base64 } : le logo choisi (base64 sans l'en-tête « data: »)

  // Fichiers demandés à Python : paquets chargés à la première utilisation seulement (versions de requirements.txt).
  const FICHIERS = {
    docx: { nom: "Word", type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      charger: async () => { await App.paquets(["lxml"]); await App.pip("python-docx>=1.1,<2"); } },
    xlsx: { nom: "Excel", type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      charger: () => App.pip("openpyxl>=3.1,<4") },
  };

  const contenu = () => document.querySelector('input[name="dos-contenu"]:checked').value;
  const nomFichier = (c, extension) => (c === "complet" ? "dossier_de_validation." : "resume_de_validation.") + extension;

  function cartoucheSaisi() {
    const c = { ...(App.analyser.cartouche() || {}) };
    for (const { cle } of champs) {
      const v = $("dos-" + cle).value.trim();
      v ? (c[cle] = v) : delete c[cle];
    }
    return c;
  }

  function lireCartouche() {
    const c = App.analyser.cartouche() || {};
    for (const { cle } of champs) $("dos-" + cle).value = c[cle] || "";
  }

  // ---------- options : sections, mise, logo ----------

  // Options envoyées à Python (JSON) : le logo n'en fait pas partie.
  function optionsSaisies() {
    const coches = [...document.querySelectorAll('input[name="dos-section"]:checked')].map((i) => i.value);
    // Sélection de départ : aucune liste envoyée (chaque contenu garde ses sections de départ, le dossier complet reste la page interactive).
    const sections = coches.length === sectionsDepart.length && sectionsDepart.every((x) => coches.includes(x)) ? null : coches;
    return JSON.stringify({ sections, mise: document.querySelector('input[name="dos-mise"]:checked').value });
  }

  // Logo valide : type PNG ou JPEG, octets d'en-tête cohérents, taille dans la limite. Renvoie le message de refus, ou "".
  function refuserLogo(type, octets) {
    const entete = TYPES_LOGO[type];
    if (!entete) return "Le logo doit être une image PNG ou JPEG.";
    if (!octets.length || octets.length > logoMax) return `Le logo fait ${Math.ceil(octets.length / 1024)} ko : il doit en faire ${Math.floor(logoMax / 1024)} au plus.`;
    if (!entete.every((o, i) => octets[i] === o)) return "Ce fichier n'est pas une vraie image PNG ou JPEG.";
    return "";
  }

  const versBase64 = (octets) => { let t = ""; for (let i = 0; i < octets.length; i += 8192) t += String.fromCharCode(...octets.subarray(i, i + 8192)); return btoa(t); };

  function montrerLogo() {
    $("dos-logo-vue").hidden = $("dos-logo-retirer").hidden = !logo;
    if (logo) $("dos-logo-vue").src = `data:${logo.type};base64,${logo.base64}`;
    else $("dos-logo-vue").removeAttribute("src");
  }

  // Logo gardé dans ce navigateur : relu et revérifié (un stockage modifié à la main ne passe pas).
  function lireLogoGarde() {
    try {
      const g = JSON.parse(localStorage.getItem(CLE_LOGO) || "null");
      if (!g || typeof g.base64 !== "string") return null;
      const octets = Uint8Array.from(atob(g.base64), (c) => c.charCodeAt(0));
      return refuserLogo(g.type, octets) ? null : { nom: String(g.nom || "logo"), type: g.type, base64: g.base64 };
    } catch (e) { return null; }
  }

  function garderLogo() {
    try { logo ? localStorage.setItem(CLE_LOGO, JSON.stringify(logo)) : localStorage.removeItem(CLE_LOGO); } catch (e) { /* stockage bloqué : le logo ne sert que pour cette visite */ }
  }

  async function choisirLogo(e) {
    const choisi = e.target.files[0];
    App.message($("dos-logo-message"), "erreur", "");
    if (!choisi) return;
    e.target.value = ""; // le même fichier pourra être rechoisi
    if (choisi.size > logoMax) return App.message($("dos-logo-message"), "erreur", `Le logo fait ${Math.ceil(choisi.size / 1024)} ko : il doit en faire ${Math.floor(logoMax / 1024)} au plus.`);
    const octets = new Uint8Array(await choisi.arrayBuffer());
    const refus = refuserLogo(choisi.type, octets);
    if (refus) return App.message($("dos-logo-message"), "erreur", refus);
    logo = { nom: choisi.name, type: choisi.type, base64: versBase64(octets) };
    garderLogo();
    montrerLogo();
  }

  function retirerLogo() {
    logo = null;
    garderLogo();
    montrerLogo();
    App.message($("dos-logo-message"), "erreur", "");
  }

  // Cases des sections et choix de mise, d'après Python (ids de services/dossier_formats.py) ; au départ, seules les sections
  // du dossier complet de départ sont cochées (« defaut »).
  function monterOptions(o) {
    logoMax = o.logoMax;
    sectionsDepart = o.defaut;
    const choix = (type, nom, liste, coche) => liste.map(({ id, titre, aide }) => {
      const l = Object.assign(document.createElement("label"), { className: "case" });
      const i = Object.assign(document.createElement("input"), { type, name: nom, value: id, checked: coche(id) });
      i.addEventListener("change", marquerAncien);
      l.append(i, " " + titre);
      if (aide) { l.title = aide; l.append(Object.assign(document.createElement("span"), { className: "legende", textContent: " (" + aide + ")" })); }
      return l;
    });
    $("dos-sections").replaceChildren(...choix("checkbox", "dos-section", o.sections, (id) => o.defaut.includes(id)));
    $("dos-mises").replaceChildren(...choix("radio", "dos-mise", o.mises, (id) => id === "standard"));
    logo = lireLogoGarde();
    montrerLogo();
    $("dos-logo").addEventListener("change", choisirLogo);
    $("dos-logo-retirer").addEventListener("click", retirerLogo);
  }

  // L'étude telle que le dossier la reçoit (cote condition active, cartouche et historique des révisions).
  function problemeDuDossier() {
    const probleme = App.analyser.probleme();
    const revisions = App.analyser.revisions();
    if (!probleme.cartouche?.revisions && revisions.length) { // sans cartouche, il est créé pour porter les révisions
      probleme.cartouche = { ...probleme.cartouche, revisions: revisions.map(({ indice, date, auteur, objet }) => ({ indice, date, auteur, objet })) };
    }
    return JSON.stringify(probleme);
  }

  // Dossier affiché qui ne correspond plus à l'étude : grisé et signalé, comme un résultat de calcul ancien.
  function marquerAncien() {
    const ancien = resultat !== null && (resultat.probleme !== problemeDuDossier() || resultat.options !== optionsSaisies());
    $("dos-resultat").classList.toggle("ancien", ancien);
    $("dos-ancien").hidden = !ancien;
  }

  // Avancement ou erreur d'un export, écrit sous les boutons de format.
  function dire(texte, erreur = false) {
    $("dos-etat").className = erreur ? "message erreur" : "legende";
    $("dos-etat").textContent = texte;
  }

  // Aperçu du contenu choisi (les deux sont déjà prêts : changer de contenu ne refait aucun calcul).
  function montrer() {
    dire("");
    if (!resultat) return;
    $("dos-apercu").innerHTML = resultat.contenus[contenu()].apercu; // fragment fait par le calcul, textes échappés
    dire(resultat.contenus[contenu()].note || ""); // sections cochées qui n'existent pas dans ce contenu
  }

  // Statut « Validé » : l'empreinte du problème est enregistrée (le bureau la compare à l'ouverture) ; sinon elle est retirée.
  // Le statut est gardé tout de suite ; l'empreinte (étude au moment du choix) s'y ajoute à la réponse, si le statut est toujours « Validé ».
  async function majStatut() {
    const c = cartoucheSaisi();
    delete c.empreinte;
    App.analyser.poserCartouche(c);
    marquerAncien();
    if (c.statut !== "Validé") return;
    const p = App.analyser.probleme();
    delete p.cartouche;
    let empreinte;
    try { empreinte = await pont.empreinteProbleme(JSON.stringify(p)); } catch (e) { return App.message($("dos-erreur"), "erreur", "Empreinte impossible : " + e); }
    const actuel = App.analyser.cartouche();
    if (actuel && actuel.statut === "Validé") App.analyser.poserCartouche({ ...actuel, empreinte });
    marquerAncien();
  }

  async function generer() {
    if (enCours) return;
    App.message($("dos-erreur"), "erreur", "");
    if (!document.querySelector('input[name="dos-section"]:checked')) {
      $("dos-options").open = true;
      return App.message($("dos-erreur"), "erreur", "Cochez au moins une section à inclure dans le dossier.");
    }
    enCours = true;
    $("dos-resultat").hidden = true;
    resultat = null;
    const refus = await App.analyser.refusTolerance();
    if (refus) {
      enCours = false;
      return App.message($("dos-erreur"), "erreur", refus);
    }
    $("dos-generer").disabled = true;
    $("dos-generer").textContent = "Dossier en cours… (quelques secondes)";
    try {
      await App.paquets(["jinja2"]); // gabarit du dossier, chargé à la première utilisation seulement
      App.analyser.poserCartouche(cartoucheSaisi());
      const probleme = problemeDuDossier(), options = optionsSaisies();
      await new Promise((r) => setTimeout(r, 30)); // laisse afficher le message avant le calcul
      const r = JSON.parse(await pont.dossier(probleme, options));
      if (r.erreur) return App.message($("dos-erreur"), "erreur", r.erreur);
      resultat = { probleme, options, contenus: r.contenus };
      $("dos-resultat").hidden = false;
      App.message($("dos-bilan"), r.nOk === r.nTotal ? "succes" : "erreur", r.bilan + (r.nOk === r.nTotal ? "." : " : les écarts sont listés ci-dessous et dans le dossier."));
      $("dos-ecarts").replaceChildren(...(r.ecarts.length ? [App.tableau({ entetes: ["Contrôle", "Attendu (refait à la main)", "Obtenu (solveur)"], lignes: r.ecarts.map((e) => [e.nom, e.attendu, e.obtenu]) })] : []));
      montrer();
      marquerAncien(); // l'étude a pu changer pendant le calcul
    } catch (e) {
      App.message($("dos-erreur"), "erreur", "Dossier impossible : " + e);
    } finally {
      enCours = false;
      $("dos-generer").disabled = false;
      $("dos-generer").textContent = "Générer le dossier de validation";
    }
  }

  async function fichier(genre, bouton) {
    const choix = contenu(), { probleme, options } = resultat, { nom, type, charger } = FICHIERS[genre]; // au moment du clic
    bouton.disabled = true;
    dire(`Préparation du fichier ${nom} (la première fois, le module ${nom} se charge : quelques secondes)…`);
    try {
      try { await charger(); } catch (e) {
        console.warn("Module " + nom + " :", e);
        throw new Error(`le module ${nom} n'a pas pu être chargé. Vérifiez la connexion Internet, puis réessayez.`);
      }
      const r = JSON.parse(await pont.dossierFichier(probleme, choix, genre, options, genre === "docx" && logo ? logo.base64 : ""));
      if (r.erreur) throw new Error(r.erreur);
      App.telecharger(nomFichier(choix, genre), Uint8Array.from(atob(r.base64), (c) => c.charCodeAt(0)), type);
      dire(`Fichier enregistré : ${nomFichier(choix, genre)} (dossier des téléchargements).`);
    } catch (e) {
      dire(`Export ${nom} impossible : ${e.message}`, true);
    } finally {
      bouton.disabled = false;
    }
  }

  async function copier() {
    const b = $("dos-image");
    b.disabled = true;
    const r = await App.copierImage($("dos-apercu"), nomFichier(contenu(), "png")); // appelé dans le clic même
    b.disabled = false;
    if (r === "copie") App.confirmer(b, true, "Image copiée", "", "Image copiée dans le presse-papiers : à coller dans Word, un mail…");
    else if (r === "telechargee") App.confirmer(b, true, "Image téléchargée", "", "Copie refusée par le navigateur : l'image a été téléchargée à la place.");
    else App.confirmer(b, false, "", "Copie impossible", "");
  }

  async function apres(p) {
    const c = JSON.parse(await p.cartouche());
    monterOptions(JSON.parse(await p.dossierOptionsDonnees()));
    pont = p; // la page est prête : afficher() peut servir
    champs = c.champs;
    $("dos-champs").replaceChildren(...champs.map(({ cle, libelle }) => {
      const l = document.createElement("label");
      l.textContent = libelle;
      let champ;
      if (cle === "statut") {
        champ = App.remplir(document.createElement("select"), [["", "(aucun)"], ...c.statuts.map((s) => [s, s])]);
        champ.addEventListener("change", majStatut);
      } else {
        champ = Object.assign(document.createElement("input"), { type: "text", maxLength: 200 });
        champ.addEventListener("change", () => { App.analyser.poserCartouche(cartoucheSaisi()); marquerAncien(); });
      }
      champ.id = "dos-" + cle;
      l.append(champ);
      return l;
    }));
    $("dos-generer").addEventListener("click", generer);
    $("dos-regenerer").addEventListener("click", generer);
    for (const r of document.querySelectorAll('input[name="dos-contenu"]')) r.addEventListener("change", montrer);
    document.addEventListener("etudechange", marquerAncien); // envoyé par chaine.js après chaque changement de l'étude
    document.addEventListener("etuderemplacee", lireCartouche); // exemple, fichier, « Annuler » : jamais l'ancien cartouche
    lireCartouche();
    $("dos-word").addEventListener("click", (e) => fichier("docx", e.currentTarget));
    $("dos-excel").addEventListener("click", (e) => fichier("xlsx", e.currentTarget));
    $("dos-texte").addEventListener("click", () => App.telecharger(nomFichier(contenu(), "txt"), resultat.contenus[contenu()].texte, "text/plain;charset=utf-8"));
    $("dos-telecharger").addEventListener("click", () => App.telecharger(nomFichier(contenu(), "html"), resultat.contenus[contenu()].html, "text/html;charset=utf-8"));
    $("dos-image").addEventListener("click", copier);
    $("dos-imprimer").addEventListener("click", () => window.open(URL.createObjectURL(new Blob([resultat.contenus[contenu()].html], { type: "text/html;charset=utf-8" })), "_blank"));
  }

  App.enregistrerPage({ id: "dossier", dans: "analyser", titre: "Dossier", apres, afficher: () => { if (pont) { lireCartouche(); marquerAncien(); } } });
})();
