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

  App.accesSections($("page-rugosite"), $("page-rugosite").querySelector("h2"), [
    { id: "rug-b-parametres", libelle: "Paramètres", aide: "Ce que définissent Ra, Rz et les autres paramètres." },
    { id: "rug-b-serie", libelle: "Série Ra", aide: "Les valeurs de Ra préférées, les plus courantes en couleur." },
    { id: "rug-b-classes", libelle: "Classes N", aide: "Les classes N et le Ra qui correspond à chacune." },
    { id: "rug-b-usages", libelle: "Usages", aide: "Quel Ra viser selon l'usage de la surface (indicatif)." },
    { id: "rug-b-procedes", libelle: "Procédés", aide: "Le Ra que donne chaque procédé d'usinage (indicatif)." },
    { id: "rug-b-normes", libelle: "Normes", aide: "Les normes sur l'état de surface, avec leurs notes." },
  ], "Aller à une section de la page Rugosité");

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
