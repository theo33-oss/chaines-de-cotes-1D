# Journal des changements

Le numéro de version est celui de `application/chainecotes/__init__.py`. Le site suit toujours la dernière version ;
l'installateur Windows de chaque version est dans les [Releases](https://github.com/theo33-oss/chaines-de-cotes-1D/releases).

## Non publié

Mode Libre (site et bureau)
- Dessiner la chaîne et le jeu sur l'image d'un plan : étalonnage, cotes qui pilotent le dessin, tableau des maillons synchronisé. Une seule cote condition par plan.
- Bureau : page « Libre » avec les outils Maillon, Jeu, Étalonner et Sélection, import de l'image et lecture du plan d'un fichier du site. Le mode Angle, l'axe et l'arrondi n'y ont pas de bouton.

Site : navigation et agencement
- Une adresse par page (`#/etude`, `#/exemples`, `#/etude/etape-3`…) : « Précédent » et « Suivant » du navigateur, actualisation, favoris et liens ouvrent la bonne page, à la hauteur quittée au retour ; adresse inconnue : accueil. Les liens d'étude `#etude=…` fonctionnent comme avant ; aucune donnée de l'étude dans les adresses de page.
- Parcours guidé : barre d'étapes à numéros reliés, avec une coche sur une étape faite dont les données sont valides ; « Précédent », « Étape n sur 5 » et « Suivant » dans une seule barre fixée en bas ; un seul bouton mis en avant à la fois.
- Exemples : cartes compactes (verdict, description courte, cote condition, « Ouvrir dans Étude »), description, source, maillons et schéma repliés ; filtres « Tous », « Conformes », « Non conformes » et recherche.
- Contours des champs, des boutons et soulignements de titres adoucis (contraste d'au moins 3:1 pour les champs).
- Téléphone en très grande taille : la page ne défile plus de quelques pixels de côté.

Site : résultats de l'étude
- Jauge sous le verdict : limites Jmin et Jmax, zone conforme et hors limites, plage au pire des cas, plage statistique (et celle de la moyenne du procédé s'il est décentré), jeu moyen ; l'échelle est coupée et signalée quand une limite est très loin du jeu.
- Verdict : une icône par niveau ; après un calcul demandé, apparition douce (pas avec les animations réduites).
- « Calculer » : indicateur dans le bouton quand le calcul dure, pas de double lancement ; un seul bouton mis en avant à la fois.
- « Exporter » réunit Bloc-notes, Excel, copie en image et l'accès au dossier de validation (Word, résumé).
- Les chiffres déjà affichés sous le verdict ne sont plus répétés dans l'onglet « Résultats ».

Site : finitions
- Boutons : léger survol à la souris et léger enfoncement à l'appui (rien sur un bouton désactivé, pas d'enfoncement si les animations sont réduites).
- Bulles d'aide : à la souris, la première attend un court instant, les voisines viennent aussitôt ; au clavier, aussitôt ; elles apparaissent en fondu.
- Blocs repliables : ouverture et fermeture glissées quand le navigateur le permet (pas à l'impression ni avec les animations réduites).
- Chargement : une fine barre sous le menu, avec un court texte, remplace le bandeau qui poussait la page.
- Graphiques : la barre d'outils n'apparaît qu'au survol à la souris.
- Supprimer un maillon affiche un message avec « Annuler ».
- Étude : mention « Enregistré dans ce navigateur » ; l'état retrouvé par Annuler ou Rétablir est maintenant lui aussi gardé pour la prochaine visite.

Site : téléphone
- Téléphone tourné à l'horizontale : en-tête et barre de menu sur une ligne, barre « Précédent / Suivant » basse (au moins 75 % de la hauteur pour le contenu, hors encoche du bas) ; jauge à côté des chiffres clés, cartes en deux ou trois colonnes, graphiques, schéma, tableaux et recherche tenant dans l'écran ; le doigt posé sur un graphique fait défiler la page. Marges autour des encoches ; l'application installée suit l'orientation.
- Tourner le téléphone garde la saisie, la page et l'endroit lu.
- Téléphone droit : les longues piles de boutons passent sur deux colonnes.
- « Demander à une IA » : rangé par défaut en languette étroite sur le bord (un choix déjà fait reste respecté).
- Toucher un titre de colonne ou un libellé marqué « ? » montre son explication.
- Correction : un exemple à désignations ISO 286 ne s'affiche plus « Résultat ancien » dès son ouverture, et « Annuler » revient bien à l'étude d'avant.

Site : dossier de validation au choix
- Page « Dossier de validation » : contenu « Résumé court » (par défaut) ou « Dossier complet », aperçu à l'écran, téléchargement en Word, Excel, texte ou HTML, copie en image, impression en PDF ; Word et Excel se préparent à la première utilisation.
- Un dossier généré avant un changement de l'étude est grisé et signalé comme ancien.

Bureau : grands écrans et taille d'affichage
- Réglage « Taille d'affichage » en haut de la fenêtre et dans le menu Affichage (Normale, Grande, Très grande) : texte, boutons, champs, tableaux, schéma et graphiques s'agrandissent sans redémarrer, en plus de la mise à l'échelle de Windows ; choix gardé et appliqué dès l'ouverture.
- Étude sur fenêtre large (1 600 px et plus en taille normale) : saisie à gauche (55 %), résultat à droite. Séparateur à glisser (souris ou flèches, double-clic pour moitié-moitié) et bouton « Empiler » / « Côte à côte » ; choix gardés. Fenêtre plus étroite et mode guidé : inchangés.
- Avant le premier calcul, la zone des résultats dit ce qui s'y affichera.
- Sur un grand écran, les paragraphes gardent une longueur de ligne lisible et le tableau des maillons occupe toute sa largeur.

Site : grands écrans et taille d'affichage
- Toute la largeur de l'écran est utilisée (plus de limite à 1 500 px) ; les paragraphes gardent une longueur de ligne lisible et l'accueil reste groupé au centre (120 rem au plus) sur les très grands écrans.
- Étude en mode expert, sur grand écran (1 600 px et plus en taille normale) : saisie à gauche, résultat à droite dans une colonne qui reste visible pendant la saisie. Séparateur à glisser (souris, doigt, flèches, double-clic pour moitié-moitié) et bouton « Empiler » / « Côte à côte », choix gardés. Avant le premier calcul, la colonne de droite dit ce qu'elle va montrer. Dans une colonne étroite, le schéma passe sous le tableau des maillons. Mode guidé, tablette, téléphone et impression : inchangés.
- Réglage « Taille d'affichage » dans l'en-tête (Normale, Grande, Très grande) : texte, boutons, champs, tableaux, schéma et graphiques s'agrandissent ; choix gardé et appliqué dès l'ouverture. Les seuils de mise en page suivent la taille choisie.
- Les blocs collants (schéma, résultats) se placent sous la barre de menu quelle que soit sa hauteur.

Site : ouverture plus rapide
- Environ 7 Mo en moins à la première visite : graphiques dessinés par la version « basic » de Plotly ; paquet Python plotly allégé de son JavaScript pour Jupyter, fabriqué par `construire_web.py` et hébergé avec le site (`docs/paquets/`).
- numpy et les dépendances de plotly se téléchargent pendant que Python s'ouvre ; l'installateur de paquets (micropip) ne se charge plus qu'au premier export Excel.
- Visite suivante : les fichiers à adresse versionnée sont relus dans la copie du navigateur, sans redemander chacun au serveur.
- scipy n'est plus chargé : convolution, erfc, brentq et pchip sont écrits avec numpy seul (`core/numerique.py`, comparés à scipy par `tests/test_numerique.py`) ; environ 15 Mo en moins à télécharger, ouverture de ~6,8 s à ~3,2 s sur la machine de test.
- Seules l'Accueil et l'Étude se préparent avant d'activer le site ; les autres pages se préparent ensuite en arrière-plan (ou aussitôt si on les ouvre).
- Python tourne dans un fil à part (`docs/moteur.js`) : la page ne se fige plus pendant le chargement ni pendant un calcul, et l'étude se saisit avant que Python soit prêt. Un résultat dépassé par une saisie est signalé comme ancien.

Site : nouvelle présentation
- En-tête sur une ligne (logo, téléchargement, thème) et menu à plat ; cartes claires à liseré violet à la place des bandes pleines ; accueil recentré, « Mes études » repliable.
- Les libellés avec une bulle d'aide portent un petit « ? » au lieu d'un soulignement pointillé.
- Pied de page : plus de défilement horizontal sur téléphone.
- Accueil : nouveau schéma de la chaîne de cotes (coupe hachurée, cotes en vecteurs de l'origine à l'extrémité du jeu).
- « Mes études » : toute la ligne de titre se clique, avec le nombre d'études gardées et un bouton « Ouvrir » / « Fermer ».
- Accueil : une bulle au survol du bouton « Mode expert » dit ce que ce mode apporte.
- Blocs repliables, à la souris : un titre survolé un instant déplie son bloc, qui se replie quand la souris repart par le haut ou le côté ; un clic le garde ouvert. Au doigt, rien ne change.
- Les boutons ronds « i » sont retirés : une explication courte s'affiche au survol des boutons et des titres. Les boutons des deux colonnes s'appellent « Empiler » et « Côte à côte ».
- Mode expert : bouton sur l'accueil, et interrupteur « Guidé / Expert » toujours visible à côté de « Calculer » (il garde l'étape en cours) ; il remplace les deux boutons de la page Étude.

Site : mise en page de l'étude
- Poignée « ⋯ » sous chaque graphique (toutes les pages) pour régler sa hauteur, et sous les tableaux longs (maillons, résultats, comparatif, ISO 286, matériaux…), qui défilent alors avec leurs titres fixes. Même geste partout : souris, doigt, flèches haut / bas, double-clic ou touche Début pour revenir ; le choix est gardé.
- Les graphiques suivent leur cadre pendant qu'on tire une poignée ou qu'on change la taille de la fenêtre ; le schéma est redessiné dès qu'on relâche (silhouettes des pièces à la bonne taille).
- Les « ⋮ » sont plus larges au doigt ; les poignées n'apparaissent ni à l'impression ni dans « Copier l'image ».
- Séparateur à glisser entre le tableau des maillons et le schéma (flèches, double-clic ou « Moitié-moitié » pour 50 / 50), en temps réel ; le choix est gardé.
- « Deux cotes condition » : la deuxième cote condition part des mêmes maillons et des mêmes limites que la première (plus de chaîne vide ni de « il faut au moins deux maillons »).
- Comparer, Optimiser, Mécanisme, Assistant, Ajustements et Dossier : sur grand écran (1 200 px et plus), la saisie et le résultat se mettent côte à côte avec le même séparateur à glisser (flèches, double-clic, « Moitié-moitié ») et un bouton « Empiler » / « Côte à côte » ; réglages gardés par page.
- Bouton « Calculer » toujours visible dans la barre collante du haut.
- « Demander à une IA » se range sur le bord gauche en languette « IA » ; elle s'ouvre au survol et un clic la remet en place.

## 1.1.0 (24 novembre 2026)

Comparer plusieurs chaînes et plusieurs cotes condition (site)
- Page Comparer : un comparatif de 12 chaînes au plus, côte à côte. Une colonne = une chaîne avec sa cote condition, venue de l'étude en cours (deux colonnes si elle a deux cotes condition), de « Mes études », d'un exemple ou d'un fichier ; « Nouvelle CF sur ces maillons » crée une autre cote condition sur les mêmes cotes (sens +, − ou exclu au choix).
- Tableau comparatif (limites, jeu au pire des cas, statistique, Cp, Cpk, ppm, maillon dominant…), meilleure valeur en évidence, écart à la colonne de référence, lignes identiques masquables ; trois graphiques (plages de jeu face aux limites, Cpk, distributions Monte-Carlo) ; copie vers Excel, CSV, enregistrement et réouverture de la comparaison (.json), impression. Une colonne en erreur n'empêche pas les autres.
- « Mes études » (accueil et page Étude) : copies nommées gardées dans le navigateur, favoris, renommer, dupliquer, supprimer, export et import JSON (`schema_version`).
- La comparaison de deux scénarios (A/B) reste dans un volet de la même page. Le calcul ne change pas.
- Reporté de MecaStruct (site) : recherche globale (touche « / » ou Ctrl+K) ; bouton « Partager », manifeste et icônes iPhone ; bouton « Réessayer » si le calcul ne se charge pas ; résultat ancien grisé avec « Recalculer » quand l'étude change après un calcul ; chiffres clés sous le verdict et « Aller à la cause » ; valeurs au-delà de 10^18 refusées et erreurs de calcul écrites en français ; exports « Exporter (.csv) » des tableaux et « Image vectorielle (SVG) » des graphiques ; accessibilité (un seul verdict annoncé, graphiques nommés, focus sur le titre de la page, champs à 16 px au doigt).
- Chargement : le menu et l'accueil s'affichent sans attendre Plotly et Pyodide (chargés en parallèle, avec empreinte `integrity` vérifiée par la CI) ; secondes écoulées affichées.
- Pyodide 0.28.3 devient 314.0.8 (Python 3.14, numpy 2.4, scipy 1.18) : les 9 exemples donnent les mêmes résultats qu'avant à 10⁻⁹ près (aperçu, calcul, texte de l'étude), et le dossier, l'Excel, le comparatif et le mécanisme fonctionnent. Un navigateur récent est nécessaire.
- Finitions (revérification complète) : verdict « conforme en statistique seulement » distinct dans le comparatif, écarts relatifs énormes écrits en facteur, texte de l'étude pour l'IA complété (α, température de service, décalage thermique, levier, absence de limite, définitions de Cp, Cpk, ppm), messages d'erreur plus clairs (« reçu : rien (champ vide) », fichier JSON illisible, « du bloc »), pied de page sans séparateurs orphelins, « Mes études » qui signale un stockage abîmé, onglets de résultats reliés au panneau (ARIA), zones tactiles de 40 px, barre d'outils Plotly masquée au doigt, silhouettes du schéma en clair à l'impression ; bureau : exposants ·10ⁿ dans les tableaux, liens lisibles en thème clair, pas de flash blanc dans les figures, auto-vérification du texte de l'étude.
- Correctif : « Actualiser le site » et le service worker ne touchent plus aux caches des autres projets de la même adresse github.io (MecaStruct).

Confort d'utilisation et forme, reportés de MecaStruct RdM. Le calcul et ses résultats ne changent pas.

Site et bureau
- Nombres lisibles : 2,487·10⁷ au lieu de 2,487e+07.
- Retour visible des actions : le bouton passe au vert avec une coche (au rouge avec une croix si l'action échoue) pendant
  2 s, et un message s'affiche en bas de la fenêtre. Sur le site, rebond et secousse, sans animation si le système demande
  moins de mouvement.
- « Copier l'image » au-dessus des figures, des tableaux, du schéma et des résultats : l'image va dans le presse-papiers
  (sur le site, elle est téléchargée si le navigateur refuse la copie).
- « Demander à une IA » : copie une consigne et toute l'étude (données, résultats, conclusion, démarche) ; l'IA présente le
  problème, puis on lui pose ses questions. Liens Claude et ChatGPT ; rien n'est envoyé automatiquement.
- Export « Bloc-notes (.txt) » de l'étude.
- Noms accessibles pour lecteur d'écran sur les champs du bureau.

Site
- Schéma et contrôles à droite, à gauche, au-dessus ou en dessous du tableau des maillons (bouton ou glisser-déposer de la
  poignée) ; le choix est gardé.
- Chargement plus rapide : zip et pont téléchargés pendant le démarrage de Python, numpy, scipy et plotly chargés ensemble ;
  durées dans `App.mesures` (console).
- Téléphone : en-tête compact, menus qui défilent avec fondu, zones tactiles de 40 px. Impression en clair, sans barres ni
  boutons.
- Usage hors ligne (service worker), numéro de build dans le pied de page, bouton « Actualiser le site » et bandeau quand une
  version plus récente est en ligne.
- Lien « Aller au contenu » et onglets de résultats au clavier (flèches, Début, Fin).
- `construire_web.py` : zip conservé s'il est inchangé, empreintes identiques sous Windows et Linux ; la CI vérifie que
  `docs/` est à jour.

Bureau
- `main.py --captures dossier` : une image par page et par onglet pour contrôler la forme ;
  `CHAINECOTES_THEME=clair` ou `sombre` force le thème.

## 1.0.0 (16 novembre 2026)

- Première version numérotée : site, application de bureau et installateur Windows (plus besoin d'installer Python).
- Calcul d'une chaîne de cotes 1D au pire des cas, en statistique (RSS ± kσ) et par Monte-Carlo, avec effet thermique
  (93 matériaux), tolérances ISO 286, décentrage et sensibilité.
- Étude guidée en cinq étapes, optimisation des tolérances, comparaison de scénarios, mécanisme à plusieurs chaînes,
  assistant de chaîne, exemples, ajustements, tables ISO 286.
- Dossier de validation (HTML sur le site ; HTML, PDF et Word sur le bureau) et export Excel à formules.
- Site et bureau aux couleurs de MecaStruct RdM Pro ; fichier d'étude commun aux deux versions.
