"use strict";
// Copie d'une case au clic (tableaux de résultats et de référence, chiffres clés, série de Ra, symboles) : un seul mécanisme,
// délégué ; les cases ajoutées plus tard sont repérées au vol. Au clavier : un seul arrêt de tabulation par tableau
// (ou groupe de chiffres), flèches pour changer de case, Entrée ou Espace pour copier.
// Jamais : les tableaux de saisie (maillons, assistant…), les en-têtes, une case qui contient un champ, un bouton ou un
// lien, un libellé qui a une explication (bulle), une case vide.

(() => {
  const CASES = "td, .metrique, .serie-ra > li, [data-copie]"; // data-copie : texte à copier d'une case qui montre un dessin
  const GROUPES = "table, .metriques, .serie-ra, .symbole";
  const SAISIE = "input, select, textarea";
  const ACTIONS = "input, select, textarea, button, a[href], label, summary, [role=button], [role=option], [contenteditable=true]";
  // un nombre seul suivi d'une unité écrite en lettres (« 0,009 mm ») : seul le nombre est copié ; tout autre texte, tel
  // quel (les angles « ± 20′ » ou « ± 1° » gardent leur signe : un même tableau mêle les deux, et « % » change la valeur)
  const NOMBRE_UNITE = /^([+\-−±]?\s?\d+(?:\s\d{3})*(?:[.,]\d+)?(?:·10[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)?)\s+(?:mm|µm|μm|rad|mrad|ppm|°C|MPa|GPa)$/;
  const contenu = document.getElementById("contenu");

  const groupe = (c) => c.closest(GROUPES) || c;

  // Texte à copier, propre et sur une ligne (sans les écarts du comparatif ni les mentions réservées aux lecteurs d'écran).
  function valeur(c) {
    if (c.dataset.copie) return c.dataset.copie;
    const source = c.matches(".metrique") ? c.querySelector("strong") : c;
    if (!source) return "";
    const copie = source.cloneNode(true);
    for (const x of copie.querySelectorAll(".cache, .cmp-ecart")) x.remove();
    for (const x of copie.querySelectorAll("br")) x.replaceWith(" ");
    const texte = copie.textContent.replace(/\s+/g, " ").trim().replace(/^[✓✗•]\s+/, "");
    const seul = NOMBRE_UNITE.exec(texte);
    return App.versTableur(seul ? seul[1] : texte);
  }

  function copiable(c) {
    if (c.matches("[data-aide]") || c.closest(ACTIONS + ", .capture-hors-ecran") || c.querySelector(ACTIONS)) return false;
    const table = c.closest("table");
    if (table && (table.id === "maillons" || table.querySelector(SAISIE))) return false;
    return !!c.dataset.copie || !/^[\s—–-]*$/.test(c.textContent);
  }

  // ---------- repérage des cases ----------

  function marquer(cases) {
    const groupes = new Set();
    for (const c of cases) {
      if (!c.isConnected) continue;
      const oui = copiable(c);
      groupes.add(groupe(c));
      if (oui === c.classList.contains("copiable")) continue;
      c.classList.toggle("copiable", oui);
      if (oui) {
        c.tabIndex = -1;
        c.setAttribute("aria-describedby", "copie-aide");
      } else {
        c.removeAttribute("tabindex");
        c.removeAttribute("aria-describedby");
      }
    }
    // un seul arrêt de tabulation par groupe (pas sur une ligne que « masquer les lignes identiques » peut cacher)
    for (const g of groupes) {
      const siennes = (g.matches(".copiable") ? [g] : [...g.querySelectorAll(".copiable")]).filter((x) => groupe(x) === g);
      if (siennes.length && !siennes.some((x) => x.tabIndex === 0)) (siennes.find((x) => !x.closest(".cmp-identique")) || siennes[0]).tabIndex = 0;
    }
  }

  const aVoir = new Set();
  function noter(el) {
    const autour = el.closest(CASES);
    if (autour) aVoir.add(autour);
    for (const c of el.querySelectorAll(CASES)) aVoir.add(c);
  }
  new MutationObserver((changements) => {
    const vide = !aVoir.size;
    for (const m of changements) {
      if (m.target.nodeType === 1) { const autour = m.target.closest(CASES); if (autour) aVoir.add(autour); }
      for (const n of m.addedNodes) if (n.nodeType === 1) noter(n);
    }
    if (vide && aVoir.size) queueMicrotask(() => { const cases = [...aVoir]; aVoir.clear(); marquer(cases); });
  }).observe(contenu, { childList: true, subtree: true });

  // ---------- copie ----------

  async function copier(c) {
    const texte = valeur(c);
    if (!texte) return;
    const avaitFocus = document.activeElement === c;
    const ok = await App.copier(texte);
    if (avaitFocus && document.activeElement !== c) c.focus({ preventScroll: true }); // la copie de secours déplace le focus
    if (ok) {
      c.classList.add("copie-faite");
      clearTimeout(c.finCopie);
      c.finCopie = setTimeout(() => c.classList.remove("copie-faite"), 900);
    }
    const court = texte.length > 60 ? texte.slice(0, 59) + "…" : texte;
    App.messageFlottant(ok ? "Copié : " + court : "Copie impossible : le navigateur refuse l'accès au presse-papiers.", ok ? "succes" : "erreur");
  }

  let depart = null; // début du geste : un glisser sélectionne du texte, il ne copie pas
  contenu.addEventListener("pointerdown", (e) => { depart = { x: e.clientX, y: e.clientY }; });
  contenu.addEventListener("click", (e) => {
    const c = e.target.closest(".copiable");
    if (!c || e.defaultPrevented || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || !copiable(c)) return;
    const occupe = e.target.closest(ACTIONS + ", [data-aide]"); // dans la case : ce clic sert à autre chose
    if (occupe && c.contains(occupe)) return;
    if (depart && e.detail && Math.hypot(e.clientX - depart.x, e.clientY - depart.y) > 5) return;
    const choix = getSelection();
    if (choix && !choix.isCollapsed && choix.containsNode(c, true)) return;
    copier(c);
  });

  // ---------- clavier ----------

  // Case voisine pour une touche de déplacement ; null : bord atteint ; undefined : autre touche.
  function voisine(c, touche) {
    const pas = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 }[touche];
    if (pas === undefined && touche !== "Home" && touche !== "End") return undefined;
    if (c.matches("td") && (touche === "ArrowUp" || touche === "ArrowDown")) { // même colonne, ligne visible suivante
      const lignes = c.closest("table").rows;
      for (let i = c.parentElement.rowIndex + pas; lignes[i]; i += pas) {
        const x = lignes[i].cells[c.cellIndex];
        if (x?.classList.contains("copiable") && x.getClientRects().length) return x;
      }
      return null;
    }
    const liste = [...(c.matches("td") ? c.parentElement : groupe(c)).querySelectorAll(".copiable")];
    if (touche === "Home") return liste[0] || null;
    if (touche === "End") return liste[liste.length - 1] || null;
    return liste[liste.indexOf(c) + pas] || null;
  }

  contenu.addEventListener("keydown", (e) => {
    const c = e.target;
    if (!c.classList.contains("copiable") || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      if (!e.repeat) copier(c);
      return;
    }
    const suivante = voisine(c, e.key);
    if (suivante === undefined) return;
    e.preventDefault();
    suivante?.focus();
  });
  // la dernière case visitée devient l'arrêt de tabulation de son groupe
  contenu.addEventListener("focusin", (e) => {
    const c = e.target;
    if (!c.classList.contains("copiable")) return;
    const g = groupe(c);
    for (const x of g.querySelectorAll('.copiable[tabindex="0"]')) if (groupe(x) === g) x.tabIndex = -1;
    c.tabIndex = 0;
  });

  document.body.append(Object.assign(document.createElement("span"), { id: "copie-aide", hidden: true, textContent: "Entrée pour copier, flèches pour changer de case." }));
  marquer(contenu.querySelectorAll(CASES)); // cases écrites dans la page
})();
