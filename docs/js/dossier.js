"use strict";
// Page « Dossier de validation » : cartouche, choix du contenu (résumé court ou dossier complet), calculs refaits sans le
// solveur (services/validation.py), aperçu, puis Word, Excel, texte, HTML ou image (services/dossier_formats.py).

(() => {
  const { $ } = App;
  let pont = null;
  let champs = []; // [{ cle, libelle }]
  let resultat = null; // dernier dossier généré : { probleme (texte donné au pont), contenus: { resume, complet } }
  let enCours = false;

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

  // L'étude telle que le dossier la reçoit (cote condition active, cartouche et historique des révisions).
  function problemeDuDossier() {
    const probleme = App.analyser.probleme();
    const revisions = App.analyser.revisions();
    if (probleme.cartouche && !probleme.cartouche.revisions && revisions.length) {
      probleme.cartouche = { ...probleme.cartouche, revisions: revisions.map(({ indice, date, auteur, objet }) => ({ indice, date, auteur, objet })) };
    }
    return JSON.stringify(probleme);
  }

  // Dossier affiché qui ne correspond plus à l'étude : grisé et signalé, comme un résultat de calcul ancien.
  function marquerAncien() {
    const ancien = resultat !== null && resultat.probleme !== problemeDuDossier();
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
    enCours = true;
    App.message($("dos-erreur"), "erreur", "");
    $("dos-resultat").hidden = true;
    resultat = null;
    $("dos-generer").disabled = true;
    $("dos-generer").textContent = "Dossier en cours… (quelques secondes)";
    try {
      await App.paquets(["jinja2"]); // gabarit du dossier, chargé à la première utilisation seulement
      App.analyser.poserCartouche(cartoucheSaisi());
      const probleme = problemeDuDossier();
      await new Promise((r) => setTimeout(r, 30)); // laisse afficher le message avant le calcul
      const r = JSON.parse(await pont.dossier(probleme));
      if (r.erreur) return App.message($("dos-erreur"), "erreur", r.erreur);
      resultat = { probleme, contenus: r.contenus };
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
    const choix = contenu(), probleme = resultat.probleme, { nom, type, charger } = FICHIERS[genre]; // au moment du clic
    bouton.disabled = true;
    dire(`Préparation du fichier ${nom} (la première fois, le module ${nom} se charge : quelques secondes)…`);
    try {
      try { await charger(); } catch (e) {
        console.warn("Module " + nom + " :", e);
        throw new Error(`le module ${nom} n'a pas pu être chargé. Vérifiez la connexion Internet, puis réessayez.`);
      }
      const r = JSON.parse(await pont.dossierFichier(probleme, choix, genre));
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
