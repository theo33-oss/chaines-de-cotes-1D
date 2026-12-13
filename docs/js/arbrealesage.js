"use strict";
// Page « Arbre / alésage » : nature, jeux et diamètres limites d'un ajustement ISO 286, à chaque saisie ; tout vient de pont.py.

(() => {
  const { $, nombre, fr } = App;
  const PIECES = [["al", "lettresAlesage"], ["ar", "lettresArbre"]];
  let pont = null;
  let courant = null; // ajustement affiché : { designation, cote, alesage: [lettre, qualité], arbre: [lettre, qualité] }

  App.accesSections($("page-arbrealesage"), $("page-arbrealesage").querySelector("h2"), [
    { id: "aa-b-courants", libelle: "Courants", aide: "Les ajustements courants : un clic remplit l'alésage et l'arbre." },
    { id: "aa-b-jeux", libelle: "Jeux", aide: "Les jeux mini, maxi et moyen de l'ajustement ; le serrage est signalé." },
    { id: "aa-b-ecarts", libelle: "Écarts", aide: "Les écarts, les diamètres limites et l'IT de l'alésage et de l'arbre." },
    { id: "aa-b-schema", libelle: "Schéma", aide: "Les zones de tolérance de l'alésage et de l'arbre, dessinées." },
  ], "Aller à une section de la page Arbre / alésage");

  // Listes « position » et « qualité » de l'alésage puis de l'arbre (identifiants prefixe-al-lettre, prefixe-ar-qualite…),
  // remplies d'après les tables (pont.iso286Donnees) ; la page « Rotulage » s'en sert aussi.
  function listes(prefixe, d, alesage = ["H", 7], arbre = ["g", 6]) {
    PIECES.forEach(([piece, cle], i) => {
      const [lettre, qualite] = i ? arbre : alesage;
      App.remplir($(`${prefixe}-${piece}-lettre`), d[cle].map((l) => [l, l]), lettre);
      App.remplir($(`${prefixe}-${piece}-qualite`), d.qualites.map((q) => [q.q, "IT" + q.q]), qualite);
    });
  }

  // [[lettre, qualité] de l'alésage, [lettre, qualité] de l'arbre] choisis dans les listes.
  const choix = (prefixe) => PIECES.map(([piece]) => [$(`${prefixe}-${piece}-lettre`).value, $(`${prefixe}-${piece}-qualite`).value]);
  const designation = (prefixe) => choix(prefixe).map((c) => c.join("")).join("/"); // « H7/g6 »

  function metrique(j) {
    const bloc = document.createElement("div");
    bloc.className = "metrique" + (j.serrage ? " serrage" : "");
    bloc.append(
      Object.assign(document.createElement("span"), { textContent: j.nom }),
      Object.assign(document.createElement("strong"), { textContent: j.valeur }),
      Object.assign(document.createElement("span"), { className: "detail", textContent: j.detail }),
    );
    return bloc;
  }

  // La liste des cotes usuelles et les raccourcis montrent ce qui est saisi.
  function marquer() {
    const c = nombre($("aa-cote").value);
    $("aa-usuelle").value = [...$("aa-usuelle").options].some((o) => o.value === String(c)) ? String(c) : "";
    const d = designation("aa");
    for (const b of $("aa-raccourcis").children) b.setAttribute("aria-pressed", String(b.textContent === d));
  }

  let jeton = 0; // seule la réponse de la dernière saisie s'affiche
  async function afficher() {
    const mien = ++jeton;
    marquer();
    $("aa-message").hidden = true;
    const [alesage, arbre] = choix("aa");
    let r;
    try { r = JSON.parse(await pont.arbreAlesage(nombre($("aa-cote").value), designation("aa"))); } catch (e) { r = { erreur: "Erreur inattendue : " + e }; }
    if (mien !== jeton) return;
    courant = r.erreur ? null : { designation: r.designation, cote: r.cote, alesage, arbre };
    App.message($("aa-erreur"), "erreur", r.erreur || "");
    $("aa-resultat").hidden = !courant;
    if (!courant) return;
    $("aa-titre").textContent = r.titre;
    App.message($("aa-nature"), r.nature.niveau + " nature", r.nature.texte);
    App.message($("aa-avertissement"), "avertissement", r.avertissement);
    $("aa-jeux").replaceChildren(...r.jeux.map(metrique));
    $("aa-ecarts").replaceChildren(App.tableau(r.ecarts));
    App.tracer($("aa-fig"), r.fig);
    $("aa-legende").textContent = r.legende;
  }

  async function utiliser() {
    if (!courant) return;
    const choisi = courant;
    let r;
    try { r = JSON.parse(await pont.maillonsAjustement(choisi.designation, choisi.cote, JSON.stringify(App.analyser.noms()), App.analyser.tref())); } catch (e) { r = { erreur: "Erreur inattendue : " + e }; }
    if (r.erreur) {
      App.message($("aa-message"), "erreur", r.erreur);
      return;
    }
    if (!App.analyser.ajouterMaillons(r.maillons)) return App.message($("aa-message"), "erreur", "Rien n'est ajouté : 200 maillons au plus.");
    App.message($("aa-message"), "succes", `${choisi.designation} ajouté à la chaîne (alésage en sens +, arbre en sens −). `
      + "Ouvrez la page Étude : la chaîne doit se fermer, ajustez les autres maillons si besoin.");
  }

  async function apres(p) {
    pont = p;
    const d = JSON.parse(await pont.iso286Donnees());
    listes("aa", d);
    App.remplir($("aa-usuelle"), [["", "Choisir…"], ...d.cotesUsuelles.map((c) => [c, fr(c) + " mm"])], 50);
    const courants = JSON.parse(await pont.ajustementsCourants());
    $("aa-raccourcis").replaceChildren(...courants.map(([nom, famille]) => {
      const b = Object.assign(document.createElement("button"), { type: "button", className: "secondaire petit", textContent: nom });
      b.dataset.aide = famille + ".";
      b.addEventListener("click", () => {
        const [alesage, arbre] = nom.split("/").map((x) => x.match(/^([A-Za-z]+)(\d+)$/).slice(1));
        listes("aa", d, alesage, arbre);
        afficher();
      });
      return b;
    }));
    $("aa-usuelle").addEventListener("change", (e) => {
      if (!e.target.value) return;
      $("aa-cote").value = fr(e.target.value);
      afficher();
    });
    for (const id of ["aa-cote", "aa-al-lettre", "aa-al-qualite", "aa-ar-lettre", "aa-ar-qualite"]) $(id).addEventListener("input", afficher);
    $("aa-utiliser").addEventListener("click", utiliser);
    $("aa-rotulage").addEventListener("click", () => { if (courant) App.rotulage.reprendre(courant.cote, courant.alesage, courant.arbre); });
    await afficher();
  }

  App.ajustementISO = { listes, designation };
  App.enregistrerPage({ id: "arbrealesage", titre: "Arbre / alésage", apres });
})();
