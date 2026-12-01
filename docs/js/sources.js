"use strict";
// Page « Sources » : bibliographie de toute l'application, rangée par partie du site ; tout vient de pont.py.

(() => {
  const { $ } = App;

  const element = (nom, proprietes, ...enfants) => {
    const el = Object.assign(document.createElement(nom), proprietes);
    el.append(...enfants);
    return el;
  };

  function entree(s) {
    const titre = /^https?:\/\//.test(s.url)
      ? element("a", { href: s.url, target: "_blank", rel: "noopener", textContent: s.titre })
      : element("strong", { textContent: s.titre });
    const li = element("li", {}, titre);
    if (s.editeur) li.append(` (${s.editeur})`);
    li.append(element("p", { textContent: s.appuie }));
    if (s.consulte) li.append(element("p", { className: "legende", textContent: `Consulté le ${s.consulte}.` }));
    return li;
  }

  function rubrique(r) {
    const titre = App.titre(r.titre);
    titre.tabIndex = -1;
    const section = element("section", { id: "src-" + r.id }, titre);
    if (r.note) section.append(element("p", { className: "legende", textContent: r.note }));
    if (r.sources.length) section.append(element("ul", { className: "bibliographie" }, ...r.sources.map(entree)));
    for (const [nom, textes] of [["Normes nommées par le projet, sans exemplaire indiqué", r.normes], ["Source non renseignée", r.manques]]) {
      if (textes.length) section.append(App.titre(nom, "h4"),
        element("ul", { className: "details" }, ...textes.map((t) => element("li", { textContent: t }))));
    }
    return section;
  }

  // Le sommaire fait défiler sans toucher à l'adresse : le routeur du site lit « #/… ».
  function bouton(r) {
    const b = element("button", { type: "button", className: "secondaire petit", textContent: r.titre });
    b.addEventListener("click", () => {
      const section = $("src-" + r.id);
      section.querySelector("h3").focus({ preventScroll: true });
      section.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    return b;
  }

  async function apres(pont) {
    const d = JSON.parse(await pont.sourcesDonnees());
    $("src-sommaire").replaceChildren(...d.rubriques.map(bouton));
    $("src-rubriques").replaceChildren(...d.rubriques.map(rubrique));
  }

  App.enregistrerPage({ id: "sources", titre: "Sources", apres });
})();
