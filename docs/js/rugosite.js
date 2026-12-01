"use strict";
// Page « Rugosité » : paramètres Ra et Rz, classes N, usages, procédés et normes ; tout vient de pont.py.

(() => {
  const { $ } = App;

  const element = (nom, proprietes, ...enfants) => {
    const el = Object.assign(document.createElement(nom), proprietes);
    el.append(...enfants);
    return el;
  };
  const liste = (id, textes) => $(id).replaceChildren(...textes.map((t) => element("li", { textContent: t })));

  async function apres(pont) {
    const d = JSON.parse(await pont.rugositeDonnees());
    $("rug-parametres").replaceChildren(...d.parametres.map((p) => element("section", { className: "carte" },
      element("h4", { textContent: `${p.id} : ${p.nom}` }), element("p", { textContent: p.definition }))));
    $("rug-serie").replaceChildren(...d.serie.map((v) => {
      const li = element("li", { textContent: v.texte, className: v.courant ? "courant" : "" });
      if (v.courant) li.append(element("span", { className: "cache", textContent: " (valeur courante)" }));
      return li;
    }));
    $("rug-serie-note").textContent = d.serieNote + " En couleur : les valeurs les plus courantes.";
    for (const cle of ["classes", "usages", "procedes", "normes"]) $("rug-" + cle).replaceChildren(App.tableau(d[cle]));
    $("rug-classes-note").textContent = d.classesNote;
    App.message($("rug-correspondance"), "avertissement", d.correspondance);
    App.message($("rug-procedes-note"), "avertissement", d.procedesNote);
    liste("rug-notes", d.notes);
  }

  App.enregistrerPage({ id: "rugosite", titre: "Rugosité", apres });
})();
