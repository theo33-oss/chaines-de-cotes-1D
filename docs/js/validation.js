"use strict";
// Page « Validation et formules » : les cas de référence de services/cas_reference.py (valeurs calculées à la main, formule
// écrite) recalculés par le solveur du site, avec l'écart et le verdict de chacun. Tout vient de pont.py (casReferenceVerifier).

(() => {
  const { $ } = App;
  let pont = null;
  let enCours = false;

  const element = (nom, proprietes, ...enfants) => {
    const el = Object.assign(document.createElement(nom), proprietes);
    el.append(...enfants);
    return el;
  };

  // Verdict d'un cas, écrit dans son titre repliable : lisible sans couleur (texte « Écart »).
  const pastille = (ok) => element("span", { className: "pastille-val " + (ok ? "succes" : "erreur"), textContent: ok ? "OK" : "Écart" });

  function carte(c) {
    const resume = element("summary", {}, c.titre + " ", pastille(c.ok));
    const details = element("details", { id: "val-" + c.id }, resume);
    details.append(App.titre("Formules", "h4"),
      ...c.calcul.split("\n").filter((l) => l.trim()).map((l) => element("p", { textContent: l })));
    if (c.erreur) {
      const m = element("p");
      App.message(m, "erreur", "Le solveur a refusé ce cas : " + c.erreur);
      details.append(m);
    }
    if (c.lignes.length) {
      details.append(App.titre("Valeurs attendues et obtenues", "h4"), App.tableau({
        entetes: ["Grandeur", "Attendu (à la main)", "Obtenu (solveur)", "Écart", "Verdict"],
        lignes: c.lignes.map((l) => [l.grandeur, l.attendu, l.obtenu, l.ecart, l.ok ? "OK" : "Écart"]),
        classes: c.lignes.map((l) => (l.ok ? "succes" : "erreur")),
      }));
    }
    details.append(App.legende("Source : " + c.source));
    if (!c.ok) details.open = true; // un écart ne reste pas replié
    return details;
  }

  function afficher(r) {
    const familles = new Map();
    for (const c of r.cas) {
      if (!familles.has(c.famille)) familles.set(c.famille, []);
      familles.get(c.famille).push(c);
    }
    $("val-cas").replaceChildren(...[...familles].map(([nom, liste]) => element("section", {}, App.titre(nom), ...liste.map(carte))));
    const tous = r.nOk === r.nTotal;
    App.message($("val-bilan"), tous ? "succes" : "erreur", tous
      ? `${r.nTotal} cas sur ${r.nTotal} : le solveur retrouve les valeurs calculées à la main.`
      : `${r.nOk} cas sur ${r.nTotal} conformes : les cas en écart sont ouverts ci-dessous.`);
  }

  async function verifier() {
    if (!pont || enCours) return;
    enCours = true;
    $("val-relancer").disabled = true;
    App.message($("val-erreur"), "erreur", "");
    try {
      afficher(JSON.parse(await pont.casReferenceVerifier()));
    } catch (e) {
      App.message($("val-erreur"), "erreur", "Vérification impossible : " + e);
    } finally {
      enCours = false;
      $("val-relancer").disabled = false;
    }
  }

  // La vérification fait travailler le moteur : lancée à la première ouverture de la page, pas à sa préparation.
  let faite = false;
  async function premiereFois() {
    if (!pont || faite || $("page-validation").hidden) return;
    faite = true;
    await verifier();
  }

  async function apres(p) {
    pont = p;
    $("val-relancer").addEventListener("click", verifier);
    await premiereFois();
  }

  App.enregistrerPage({ id: "validation", titre: "Validation et formules", apres, afficher: premiereFois });
})();
