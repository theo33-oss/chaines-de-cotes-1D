"use strict";
// Page « Bibliothèque d'exemples » : une carte compacte par exemple (verdict au pire des cas, description courte, cote
// condition, « Ouvrir dans Étude » ; description complète, source, maillons et schéma repliés), filtrables.

(() => {
  const { $ } = App;
  let pont = null;

  const sansAccent = (t) => String(t).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const cartes = []; // { element, verdict : « conforme », « nonconforme » ou « », texte cherché }
  let filtre = "";

  const element = (balise, props = {}) => Object.assign(document.createElement(balise), props);

  // Bloc replié d'une carte ; son nom lu précise de quel exemple il s'agit.
  function pli(texte, titre) {
    const d = element("details"), s = element("summary", { textContent: texte });
    s.setAttribute("aria-label", `${texte} : ${titre}`);
    d.append(s);
    return d;
  }

  function carte(c) {
    const art = element("article", { className: "carte exemple" });
    const verdict = c.erreur ? "" : c.pireCas.ok ? "conforme" : "nonconforme";
    const pastille = element("p", {
      className: "pastille " + { conforme: "succes", nonconforme: "erreur", "": "avertissement" }[verdict],
      textContent: { conforme: "Conforme au pire des cas", nonconforme: "Non conforme au pire des cas", "": "Aperçu impossible" }[verdict],
    });
    const cond = element("p", { className: "ex-condition" });
    cond.innerHTML = "<strong>Cote condition</strong> : ";
    cond.append(document.createTextNode(c.condition));
    const b = element("button", { type: "button", className: "primaire", textContent: "Ouvrir dans Étude" });
    b.setAttribute("aria-label", "Ouvrir dans Étude : " + c.titre);
    b.addEventListener("click", async () => {
      let probleme;
      try { probleme = JSON.parse(await pont.charger(c.id)); } catch (e) { return App.messageFlottant("Exemple illisible : " + e, "erreur"); }
      App.afficherPage("analyser");
      App.analyser.charger(probleme);
      window.scrollTo(0, 0);
    });
    art.append(App.titre(c.titre), pastille, element("p", { className: "ex-court", textContent: c.description }), cond, b);

    const detail = pli("Description et maillons", c.titre);
    detail.append(element("p", { textContent: c.description }));
    if (c.source) detail.append(App.legende("Source : " + c.source));
    if (c.erreur) {
      const m = element("p");
      App.message(m, "avertissement", "Aperçu impossible : " + c.erreur);
      detail.append(m);
    } else {
      detail.append(App.metriques([["Jeu mini (pire cas)", c.pireCas.mini], ["Jeu maxi (pire cas)", c.pireCas.maxi]]));
      if (!c.pireCas.ok) detail.append(App.legende("Ouvrez l'exemple pour voir le calcul statistique."));
    }
    detail.append(App.tableau(c.maillons));
    art.append(detail);
    if (c.methodologie.length) {
      const d = pli("Méthodologie", c.titre), ol = element("ol");
      for (const e of c.methodologie) ol.append(element("li", { textContent: e }));
      d.append(ol);
      art.append(d);
    }
    // schéma construit à l'ouverture : une figure par carte alourdirait la page
    const schema = pli("Schéma", c.titre);
    const fig = document.createElement("div");
    fig.className = "figure";
    fig.dataset.cle = "exemple"; // même hauteur pour tous les exemples
    const leg = App.legende("");
    schema.append(fig, leg);
    schema.addEventListener("toggle", async () => {
      if (!schema.open || fig.dataset.fait) return;
      fig.dataset.fait = "1";
      try {
        const s = JSON.parse(await pont.schemaExemple(c.id));
        App.tracer(fig, s.fig);
        leg.textContent = s.legende;
      } catch (e) {
        delete fig.dataset.fait; // redemandé à la prochaine ouverture
        leg.textContent = "Schéma impossible : " + e;
      }
    });
    art.append(schema);
    cartes.push({ element: art, verdict, texte: sansAccent([c.titre, c.description, c.condition, c.source, JSON.stringify(c.maillons.lignes)].join(" ")) });
    return art;
  }

  function filtrer() {
    const mots = sansAccent($("ex-recherche").value).split(/\s+/).filter(Boolean);
    let n = 0;
    for (const c of cartes) {
      c.element.hidden = !((!filtre || c.verdict === filtre) && mots.every((m) => c.texte.includes(m)));
      if (!c.element.hidden) n++;
    }
    $("ex-compte").textContent = n > 1 ? `${n} exemples` : n ? "1 exemple" : "Aucun exemple ne correspond.";
  }

  async function apres(p) {
    pont = p;
    const liste = JSON.parse(await pont.cartes());
    cartes.length = 0;
    $("exemples-liste").replaceChildren(...liste.map(carte));
    for (const b of document.querySelectorAll("#ex-filtre button")) {
      b.addEventListener("click", () => {
        filtre = b.dataset.filtre;
        for (const x of document.querySelectorAll("#ex-filtre button")) x.setAttribute("aria-pressed", String(x === b));
        filtrer();
      });
    }
    $("ex-recherche").addEventListener("input", filtrer);
    filtrer();
  }

  App.enregistrerPage({ id: "exemples", titre: "Exemples", apres });
})();
