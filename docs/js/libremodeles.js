"use strict";
// Modèles de plans du mode « Libre » : petits plans d'exemple SANS image (grille), échelle déjà calibrée, avec leurs points, leurs flèches
// et les lignes du tableau (App.libreModeles, lu par js/libre.js). Toutes les cotes et tolérances sont des VALEURS D'EXEMPLE.
//
// Un modèle : { id, nom, plan, maillons: [{ nom, sens, cote, es, ei }], condition: { nom, jmin, jmax } }.
// `plan` suit le bloc « plan » du fichier d'étude, sauf `lien` : rang dans la liste `maillons` (null pour une liaison).
// Le plan est dessiné à l'échelle (mm par pixel) : une cote de c mm fait c / échelle pixels. Points en pixels, y vers le bas.
// Boucle de cotes : le jeu va de P(n-1) à P(n) ; les pièces, dessinées de gauche à droite, sont parcourues à l'envers (sens « − ») ;
// la cote du logement (en haut) est parcourue à l'endroit (« + ») ; deux liaisons verticales (perpendiculaires, hors calcul) ferment le chemin.

(() => {
  // Construit un modèle : `pieces` = cotes des pièces empilées (mm), `logement` = cote du logement (mm), échelle en mm par pixel.
  function modeleEmpilage({ id, nom, echelle, x0, haut, bas, logement, pieces, jeu, condition }) {
    const px = (mm) => mm / echelle;
    const points = [{ id: "P1", nom: "A", x: x0, y: haut }, { id: "P2", nom: "B", x: x0 + px(logement.cote), y: haut }];
    let x = x0;
    points.push({ id: "P3", nom: "C", x, y: bas });
    pieces.forEach((p, i) => { x += px(p.cote); points.push({ id: "P" + (4 + i), nom: String.fromCharCode(68 + i), x, y: bas }); });
    const dernier = "P" + (3 + pieces.length);
    const finJeu = { id: "P" + (4 + pieces.length), nom: String.fromCharCode(68 + pieces.length), x: x0 + px(logement.cote), y: bas };
    points.push(finJeu);
    const fleches = [{ de: "P1", vers: "P2", lien: 0, coteEcrite: logement.cote }];
    pieces.forEach((p, i) => fleches.push({ de: "P" + (3 + i), vers: "P" + (4 + i), lien: i + 1, coteEcrite: p.cote }));
    fleches.push({ de: "P3", vers: "P1", lien: null, coteEcrite: null, liaison: true }, { de: "P2", vers: finJeu.id, lien: null, coteEcrite: null, liaison: true });
    return {
      id, nom,
      plan: {
        axe: "h", echelle, etalon: [x0, bas + 90, Math.round((x0 + px(logement.cote)) * 100) / 100, bas + 90, logement.cote],
        image: null, points: points.map((q) => ({ ...q, x: Math.round(q.x * 100) / 100 })), fleches, jeu: { de: dernier, vers: finJeu.id },
      },
      maillons: [{ nom: logement.nom, sens: "+", cote: logement.cote, es: logement.es, ei: logement.ei },
        ...pieces.map((p) => ({ nom: p.nom, sens: "-", cote: p.cote, es: p.es, ei: p.ei }))],
      condition: { nom: jeu, ...condition },
    };
  }

  // 1 mm de jeu nominal : 40 − 25 − 14 = 1 ; au plus 40,2 − 38,8 = 1,4 et au moins 40 − 39 = 1.
  const empilage = modeleEmpilage({
    id: "empilage3", nom: "Empilage de 3 pièces dans un carter (valeurs d'exemple)", echelle: 0.1, x0: 150, haut: 200, bas: 400,
    logement: { nom: "Carter", cote: 40, es: "0.2", ei: "0" },
    pieces: [{ nom: "Pièce 1", cote: 25, es: "0", ei: "-0.1" }, { nom: "Pièce 2", cote: 14, es: "0", ei: "-0.1" }],
    jeu: "Jeu d'empilage", condition: { jmin: 0.5, jmax: 1.5 },
  });

  // 1 mm de jeu nominal : 100 − 20 − 59 − 20 = 1 ; au plus 100,15 − 98,66 = 1,49 et au moins 100 − 99 = 1.
  const arbre = modeleEmpilage({
    id: "arbre2roulements", nom: "Arbre entre deux roulements (valeurs d'exemple)", echelle: 0.125, x0: 100, haut: 180, bas: 420,
    logement: { nom: "Logement", cote: 100, es: "0.15", ei: "0" },
    pieces: [{ nom: "Roulement gauche", cote: 20, es: "0", ei: "-0.12" }, { nom: "Arbre", cote: 59, es: "0", ei: "-0.1" }, { nom: "Roulement droit", cote: 20, es: "0", ei: "-0.12" }],
    jeu: "Jeu axial", condition: { jmin: 0.5, jmax: 1.5 },
  });

  const modeles = [empilage, arbre];
  if (typeof App !== "undefined") App.libreModeles = modeles;
  if (typeof module !== "undefined" && module.exports) module.exports = modeles;
})();
