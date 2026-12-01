"use strict";
// Vue « Pièces » de l'étape « Maillons » (page Étude) : la même cotation saisie pièce par pièce (js/saisiepieces.js), avec le
// plan de la chaîne à la place du schéma. L'étude ne change que par une saisie faite ici qui donne une chaîne complète.
// Les pièces et les contacts restent dans ce navigateur : jamais dans le fichier d'étude.

(() => {
  const { $, nombre } = App;
  const CLE = "chainecotes.pieces";

  const texte = (v) => String(v ?? "").trim();
  const meme = (a, b) => String(nombre(a)) === String(nombre(b));
  // Ce que la vue saisit de chaque maillon ; avec une désignation ISO, les écarts en découlent et ne comptent pas.
  const signature = (lignes) => JSON.stringify(lignes.map((m) => {
    const iso = texte(m.iso);
    return [texte(m.nom), m.sens, String(nombre(m.cote)), iso, iso ? "" : String(nombre(m.es)), iso ? "" : String(nombre(m.ei)), m.loi];
  }));
  const chaineDe = (lignes) => lignes.map((m) => [texte(m.nom), m.sens]);

  // Pièces gardées pour les mêmes maillons : mêmes noms et mêmes sens, dans le même ordre, chacun relié à une cote.
  const correspond = (g, lignes) => g.chaine.length === lignes.length && chaineDe(lignes).every(([nom, sens], k) =>
    g.chaine[k]?.[0] === nom && g.chaine[k][1] === sens && g.cotes.filter((c) => c.lien === k).length === 1);

  // Les valeurs du tableau sont reportées dans les cotes reliées aux maillons ; `lien` : rang du maillon.
  function reporter(g, lignes) {
    const cotes = g.cotes.map((c) => ({ ...c }));
    lignes.forEach((m, k) => {
      const c = cotes.find((x) => x.lien === k);
      for (const cle of ["cote", "iso", "es", "ei"]) if (!meme(c[cle], m[cle])) c[cle] = m[cle];
      c.loi = m.loi;
    });
    return { ...g, cotes };
  }

  // Une pièce par maillon, de la surface « a » à la surface « b » ; sens « + » : parcourue de a vers b, « − » : de b vers a.
  // La sortie de chaque pièce touche l'entrée de la suivante : le jeu est la somme des sens × cotes.
  function generer(lignes) {
    const prises = new Set();
    const cotes = lignes.map((m, k) => {
      const base = texte(m.nom).replaceAll(".", ",") || `Pièce ${k + 1}`; // « . » sépare la pièce de la surface
      let piece = base, i = 2;
      while (prises.has(piece)) piece = `${base} (${i++})`;
      prises.add(piece);
      return { piece, de: "a", vers: "b", cote: m.cote, iso: m.iso, es: m.es, ei: m.ei, loi: m.loi || "normale", nom: m.nom, lien: k };
    });
    const entree = (k) => `${cotes[k].piece}.${lignes[k].sens === "-" ? "b" : "a"}`;
    const sortie = (k) => `${cotes[k].piece}.${lignes[k].sens === "-" ? "a" : "b"}`;
    const n = cotes.length;
    return {
      cotes, contacts: cotes.slice(1).map((_, k) => ({ a: sortie(k), b: entree(k + 1) })),
      depart: n ? entree(0) : "", arrivee: n ? sortie(n - 1) : "", choix: 0,
    };
  }

  // etude : accès à la page Étude (js/chaine.js) : lire(), afficher(lignes), memoriser(), apercu(), disposer(), deux(),
  // condition(), et vide (ligne de maillon vierge).
  App.vuePieces = (pont, etude) => {
    let actif = false;
    let memoire = null; // pièces gardées : { cotes, contacts, depart, arrivee, choix, chaine, vu }
    let chaine = [], vu = null; // maillons de l'étude auxquels les pièces ont été accordées en dernier
    let conditionVue = "", modifie = false, plan = false;

    const saisie = App.saisiePieces({ prefixe: "ep", fixes: true, condition: () => etude.condition(), afficher, noter });
    saisie.brancher(pont);

    function lire() {
      if (memoire) return memoire;
      try {
        const g = JSON.parse(localStorage.getItem(CLE) || "null");
        const liste = (t) => Array.isArray(t) && t.every((x) => x && typeof x === "object");
        return g && liste(g.cotes) && liste(g.contacts) && Array.isArray(g.chaine) ? g : null;
      } catch (e) { return null; }
    }

    function garder() {
      memoire = { ...saisie.donnees(), chaine, vu };
      try { localStorage.setItem(CLE, JSON.stringify(memoire)); } catch (e) { /* sans mémoire : pièces gardées jusqu'à la fermeture */ }
    }

    // Saisie de l'utilisateur : comme dans le tableau des maillons, un écart saisi retire la désignation ISO ;
    // une désignation ou sa cote qui change vide les écarts, repris de la norme.
    function noter(c, cle, tr) {
      modifie = true;
      const vider = (nom) => { c[nom] = ""; tr.querySelector(`[data-cle="${nom}"]`).value = ""; };
      if (c && (cle === "es" || cle === "ei") && texte(c.iso)) vider("iso");
      else if (c && (cle === "iso" || (cle === "cote" && texte(c.iso)))) { vider("es"); vider("ei"); }
      garder();
    }

    // Ce que les maillons du tableau ont de particulier pour une saisie par pièces.
    function notes(lignes) {
      const noms = (l) => l.map((m) => `« ${texte(m.nom) || "sans nom"} »`).join(", ");
      const fausses = lignes.filter((m) => { const c = nombre(m.cote); return typeof c !== "number" || c < 0; });
      const geometriques = lignes.filter((m) => m.extra && m.extra.geometrie);
      const doubles = lignes.filter((m, i) => lignes.findIndex((x) => texte(x.nom) === texte(m.nom)) !== i);
      const liste = [];
      if (fausses.length) liste.push(["avertissement", `Cote vide, illisible ou négative : ${noms(fausses)}. Une cote de pièce est positive : corrigez-la ici (inversez « De » et « Vers » pour changer son sens) ou dans le tableau.`]);
      if (geometriques.length) liste.push(["info", `Tolérance géométrique : ${noms(geometriques)} apparaît comme une cote de pièce avec ses écarts. Son type reste dans l'étude tant que le maillon garde ce nom.`]);
      if (doubles.length) liste.push(["avertissement", `Noms de maillons en double : ${noms(doubles)}. Matériau, α, température et image sont repris dans l'ordre : donnez un nom différent à chaque maillon.`]);
      $("ep-notes").replaceChildren(...liste.map(([niveau, t]) => Object.assign(document.createElement("p"), { className: "message " + niveau, textContent: t })));
    }

    // Accorde les pièces aux maillons de l'étude, sans jamais la modifier : gardées telles quelles si les maillons n'ont pas
    // changé, complétées avec les valeurs du tableau s'ils correspondent encore, sinon refaites depuis le tableau.
    function synchroniser() {
      saisie.annuler();
      modifie = false;
      const lignes = etude.lire(), s = signature(lignes);
      let g = lire();
      if (!g || g.vu !== s) g = g && correspond(g, lignes) ? reporter(g, lignes) : generer(lignes);
      if (g.vu !== s) chaine = chaineDe(lignes);
      else chaine = g.chaine;
      vu = s;
      conditionVue = JSON.stringify(etude.condition());
      plan = false;
      $("ep-dessin").hidden = true;
      $("ep-plan-note").hidden = false;
      $("ep-plan-note").textContent = "Le plan s'affiche dès que la saisie donne une chaîne.";
      for (const nom of ["ep-etat", "ep-info", "ep-erreur"]) $(nom).hidden = true;
      $("ep-plusieurs").hidden = true;
      $("ep-avertissements").replaceChildren();
      notes(lignes);
      saisie.poser(g);
      garder();
    }

    // Maillons de la chaîne trouvée, complétés par les champs non saisis ici (matériau, image…) du maillon de même nom.
    function fusionner(maillons, lignes) {
      const cotes = saisie.donnees().cotes;
      const cle = (l, k) => { // maillon sans nom : le nom que la chaîne donne à sa cote
        const c = cotes.find((x) => x.lien === k);
        return texte(l.nom) || (c ? `${texte(c.piece)} : ${texte(c.de)} → ${texte(c.vers)}` : "");
      };
      const reste = lignes.map((l, k) => [cle(l, k), l]);
      return maillons.map((m) => {
        const i = reste.findIndex(([nom]) => nom === m.nom);
        const l = i < 0 ? { ...etude.vide, extra: {} } : reste.splice(i, 1)[0][1];
        const ecrit = (ancien, nouveau) => (nouveau == null ? "" : meme(ancien, nouveau) ? ancien : String(nouveau)); // « 0,05 » reste écrit ainsi
        const iso = m.iso ?? "";
        const normalise = iso && texte(l.iso) === iso && meme(l.cote, m.cote); // mêmes écarts ISO : gardés en attendant la norme
        return {
          ...l, nom: texte(l.nom) === m.nom ? l.nom : m.nom, sens: m.sens, sens2: m.sens, cote: ecrit(l.cote, m.cote), iso, loi: m.loi,
          es: normalise && m.es == null ? l.es : ecrit(l.es, m.es), ei: normalise && m.ei == null ? l.ei : ecrit(l.ei, m.ei),
        };
      });
    }

    // Chaîne complète issue d'une saisie : les maillons de l'étude la suivent (historique, mémoire, résultat « ancien »).
    function appliquer(r) {
      const lignes = etude.lire();
      if (signature(lignes) !== vu) return synchroniser(); // étude changée entre-temps : jamais de pièces périmées
      const nouvelles = fusionner(r.maillons, lignes);
      const change = signature(nouvelles) !== vu;
      if (change) {
        etude.memoriser(); // une saisie en cours ailleurs est d'abord gardée
        etude.afficher(nouvelles);
      }
      const cotes = saisie.donnees().cotes;
      for (const c of cotes) delete c.lien;
      (r.cotes || []).forEach((i, k) => { if (cotes[i]) cotes[i].lien = k; });
      const apres = etude.lire();
      vu = signature(apres);
      chaine = chaineDe(apres);
      garder();
      notes(apres);
      if (change) etude.apercu();
    }

    function afficher(r) {
      if (r) {
        plan = true;
        $("ep-dessin").hidden = false;
        $("ep-plan-note").hidden = true;
        App.tracer($("ep-fig"), r.fig);
        $("ep-legende").textContent = r.legende;
      } else if (plan) {
        $("ep-plan-note").hidden = false;
        $("ep-plan-note").textContent = "Plan de la dernière chaîne trouvée : la saisie actuelle n'en forme pas.";
      }
      const perdues = saisie.perdues(), utilisable = !!r && r.utilisable && !perdues.length && !etude.deux();
      if (utilisable && modifie) appliquer(r);
      modifie = false;
      const cause = perdues.length ? `Surface du jeu introuvable (${perdues.join(", ")}) : choisissez-en une autre.`
        : !r ? "La saisie ne forme pas encore une chaîne."
          : !r.utilisable ? "Il manque une tolérance." : "";
      App.message($("ep-etat"), "avertissement", cause && `${cause} L'étude n'est pas mise à jour : elle garde ses derniers maillons valides (${etude.lire().length}), utilisés par le calcul.`);
    }

    function montrer(oui) {
      actif = oui;
      $("zone-maillons").classList.toggle("pieces", oui);
      $("voir-tableau").setAttribute("aria-pressed", String(!oui));
      $("voir-pieces").setAttribute("aria-pressed", String(oui));
      $("apercu-dessin").hidden = oui; // attribut (et non style) : « Copier l'image » ne prend que la vue affichée
      $("ep-plan").hidden = !oui;
      $("t-apercu").textContent = oui ? "Plan de la chaîne et contrôles" : "Schéma et contrôles";
    }

    function basculer(oui) {
      if (oui === actif || (oui && etude.deux())) return;
      montrer(oui);
      if (oui) synchroniser();
      else saisie.attente(); // une saisie encore en pause est prise en compte
      etude.disposer();
      etude.apercu();
    }

    $("voir-tableau").addEventListener("click", () => basculer(false));
    $("voir-pieces").addEventListener("click", () => basculer(true));

    return {
      active: () => actif,
      basculer,
      attente: () => saisie.attente(),
      // Deux cotes condition : la vue « Pièces » n'est pas proposée.
      permettre(deux) {
        $("voir-pieces").disabled = deux;
        $("ep-indispo").hidden = !deux;
        if (!deux) return;
        saisie.annuler();
        modifie = false;
        if (actif) montrer(false);
      },
      // Appelé à chaque aperçu : étude remplacée ou annulée, ou cote condition changée.
      suivre() {
        if (!actif || etude.deux()) return;
        const condition = JSON.stringify(etude.condition());
        if (signature(etude.lire()) !== vu) synchroniser();
        else if (condition !== conditionVue) { conditionVue = condition; saisie.maj(); }
      },
    };
  };
})();
