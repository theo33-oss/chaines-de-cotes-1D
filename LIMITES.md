# Limites connues

Chaînes de cotes 1D est un outil pédagogique et d'aide à la cotation, fourni sans garantie. Les résultats ne
remplacent ni une note de calcul certifiée ni les normes en vigueur et doivent être vérifiés avant tout usage réel.
Cette page dit ce que l'outil ne traite pas, et ce qui a été vérifié.

## Ce que l'outil ne traite pas

- **Une dimension seulement** : une chaîne suit un axe. Un facteur (levier) et un angle donnent un coefficient libre,
  mais il n'y a ni chaîne 2D ou 3D, ni basculement.
- **Lois normale, uniforme ou triangulaire, indépendantes** : aucune corrélation entre maillons n'est prise en compte.
- **Thermique linéaire par courbes** : dilatation libre lue sur les courbes ε(T) des matériaux ; ni gradient, ni
  contrainte thermique, ni déformation mécanique.
- **Géométrie simplifiée** : une tolérance géométrique ISO 1101 est une zone ajoutée comme maillon dans le sens de la
  chaîne (± t/2, bonus au maximum de matière) ; pas d'analyse 3D des zones.

## Ce qui est vérifié

- Des tests automatisés (`application/tests/`) : écarts ISO 286 recoupés sur des tableaux publiés, chaînes et
  dilatation recalculées avec leurs formules sans le solveur, cas refaits à la main, et concordance entre le calcul du
  mode Libre du site et celui du bureau. Ils ne couvrent pas tous les cas possibles.
- Le dossier de validation refait chaque grandeur à la main puis la compare au solveur (32 contrôles sur l'exemple du
  réducteur). Il prouve que le calcul est cohérent avec ses formules, pas que ces formules conviennent à votre cas.

## Sources des données

- Tolérances ISO 286 (IT1 à IT18, positions a à zc et A à ZC) : table reprise de MecaStruct RdM Pro.
- Coefficients de dilatation des 93 matériaux : sources citées dans la page Matériaux (NIST, Eurocodes, fiches de
  fabricants).

## Entre le site et le bureau

Un fichier d'étude enregistré dans l'une des versions s'ouvre dans l'autre. Les champs que le site ne modifie pas
(dérive, mesures d'atelier, levier, angle, géométrie) sont conservés et réenregistrés tels quels.
Une étude à deux cotes condition enregistrée sur le site est un fichier de mécanisme : sur le bureau, elle s'ouvre dans
la page Mécanisme, pas dans Étude.
Les pièces saisies sur le site sont écrites dans le fichier seulement s'il y en a (le bureau les garde sans les utiliser, un bureau installé avant cette version refuse un tel fichier).

## Mode Libre (site et bureau)

- **Une seule condition par plan** : un plan porte un seul jeu (une cote condition).
- **Pas d'import PDF ou DXF** : le fond du plan est une image (PNG ou JPEG sur le site ; PNG, JPEG, BMP ou WebP sur le
  bureau).
- **Image non enregistrée dans le fichier d'étude** : sur un autre ordinateur ou dans l'autre version, il faut la
  redonner. Le site réduit les images de plus de 2000 px, pas le bureau : une telle image peut ne pas être reconnue.
- **Réglages absents du bureau** : pas de bouton pour le mode Angle, l'axe de la chaîne ou l'arrondi des cotes ; le
  bureau applique ceux du fichier.
- **Ancien bureau** : un bureau installé avant cette version refuse un fichier d'étude qui contient un plan.
- **Cotes d'angle seulement en mode Angle** : en mode parallèle (bouton Angle inactif), une flèche oblique donne sa projection sur l'axe, sans angle.
