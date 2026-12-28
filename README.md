<div align="center">

# Chaînes de cotes 1D

### Le jeu entre deux pièces reste-t-il dans ses limites ?

Chaînes de cotes à une dimension : un **verdict en une phrase**, la **cote sur laquelle agir en premier**
et un dossier qui **refait le calcul à la main**. Tout est calculé sur votre ordinateur.

**[Ouvrir dans le navigateur](https://theo33-oss.github.io/chaines-de-cotes-1D/)**
&nbsp;·&nbsp;
**[Télécharger l'installateur Windows](https://github.com/theo33-oss/chaines-de-cotes-1D/releases/download/v1.1.0/ChainesDeCotes_Installation_1.1.0.exe)** (189 Mo)

<sub>Version 1.1.0 · [Toutes les versions](https://github.com/theo33-oss/chaines-de-cotes-1D/releases) · [Limites](LIMITES.md) · [Licence PolyForm Noncommercial](LICENSE)</sub>

<img src="docs/captures/accueil.jpg" alt="Page d'accueil : les actions pour démarrer" width="800">

</div>

## Pourquoi cet outil

| | |
|---|---|
| **Dimensionner un jeu** | Jeu axial, serrage ou dépassement, à partir des cotes et des tolérances des pièces. Le verdict dit s'il tient au pire des cas, seulement en statistique, ou pas du tout. |
| **Choisir entre sécurité et coût** | Tolérances serrées et chères (pire des cas), ou plus larges avec un petit taux de rebut accepté (statistique, Monte-Carlo). |
| **Trouver la cote qui pèse** | Savoir quelle cote fait le plus varier le jeu, pour ne resserrer que celle-là. |
| **Répartir et justifier** | Des tolérances qui tiennent un jeu imposé, au moindre coût si besoin, et un dossier de validation qui refait les calculs sans le solveur. |

## Essayer en 1 minute

1. Ouvrez le **[site](https://theo33-oss.github.io/chaines-de-cotes-1D/)** (environ 5 à 10 secondes au premier
   chargement sur une bonne connexion, plus sur un PC ou une connexion lents ; Internet nécessaire).
2. Cliquez sur **Partir d'un exemple**, puis sur **Ouvrir dans Étude** sous la carte
   **Réducteur : jeu axial d'un arbre intermédiaire**. Pour être mené en cinq étapes, choisissez
   **Créer une étude guidée**.
3. Lisez le verdict : le jeu ne tient pas au pire des cas (0,3000 à 0,8920 mm pour 0,20 à 0,85 mm demandés), mais
   tient en statistique (Cpk 2,05). L'outil indique par quelle cote commencer.
4. Parcourez les onglets **Résultats**, **Statistiques**, **Graphiques**, **Sensibilité** et
   **Explications du calcul** (formules remplies). **Enregistrer l'étude** produit le même fichier `.json` que
   l'application de bureau.

## En images

<table>
  <tr>
    <td align="center"><img src="docs/captures/guide.jpg" alt="Parcours guidé" width="290"><br><b>Parcours guidé</b></td>
    <td align="center"><img src="docs/captures/resultats.jpg" alt="Résultats d'une étude" width="290"><br><b>Résultats</b></td>
    <td align="center"><img src="docs/captures/montecarlo.jpg" alt="Tirage Monte-Carlo" width="290"><br><b>Monte-Carlo</b></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="docs/captures/assistant.jpg" alt="Assistant de chaîne" width="450"><br><b>Assistant de chaîne</b></td>
    <td align="center"><img src="docs/captures/telephone.jpg" alt="Résultats sur un téléphone" width="150"><br><b>Sur téléphone</b></td>
  </tr>
</table>

## Ce qu'il y a dedans

| Menu | Pages |
|---|---|
| **Accueil** | Actions pour démarrer ; **Mes études** (copies nommées, favoris, export et import JSON) ; méthodes, outils et limites sous « En savoir plus » |
| **Étude** | **Étude** : saisie (ISO 286, matériaux, effet thermique, décentrage), schéma et contrôles en direct, verdicts, Pareto, Monte-Carlo, sensibilité, explications, mode guidé ; mode **Libre** (chaîne dessinée sur l'image d'un plan) |
| | **Optimiser** : tolérances qui tiennent [Jmin ; Jmax] (égale, proportionnelle, qualité ISO la plus proche ou coût minimal par procédé), maillons figés, maillon de réglage, valeurs d'atelier gardées dans le navigateur |
| | **Comparer** : jusqu'à 12 chaînes ou cotes condition côte à côte (écart à la référence, plages de jeu, Cpk, distributions, copie vers Excel, CSV, enregistrement), et deux scénarios A/B |
| | **Dossier** : dossier de validation, résumé court ou complet (Word, Excel, texte, HTML, image), chaque grandeur refaite à la main puis comparée au solveur |
| **Mécanisme** | Plusieurs chaînes d'un même assemblage : tableau de bord des Cpk, chaîne la plus fragile, export CSV |
| **Tolérances** | **Arbre / alésage** (jeu et serrage), **Choisir selon la fonction** (ajustements ISO 286 classés, avec jeux et schéma), **Tables ISO 286** (écarts, IT, écarts fondamentaux), **Générales** (ISO 2768), **Géométriques** (ISO 1101), **Filetage** (M, MF, G), **Rugosité** (Ra, Rz, classes N), **Rotulage** et **Angles** (rotulage d'une liaison, convertisseur d'angles) |
| **Aides** | **Assistant de chaîne** (des pièces et de leurs contacts à la chaîne minimale, avec le plan), **Exemples** (9, avec leur méthodologie), **Matériaux** (93 : α, domaine d'emploi, courbes de dilatation), **Sources** (bibliographie de toute l'application) |

| Méthode | Question | Principe |
|---|---|---|
| **Pire des cas** | Le jeu est-il garanti à 100 % ? | Toutes les cotes au plus mauvais en même temps : demi-dispersion Σ \|aᵢ\|·ITᵢ / 2 autour du jeu moyen |
| **Statistique (RSS ± kσ)** | Quel taux de pièces hors tolérance ? | σᵢ = \|aᵢ\|·ITᵢ / 2k, σⱼ = √Σσᵢ², avec Cp, Cpk et ppm |
| **Monte-Carlo** | La formule tient-elle avec des lois non normales ? | 100 000 à 200 000 assemblages tirés au hasard (lois normale, uniforme ou triangulaire) |
| **Effet thermique** | Le jeu change-t-il avec la température ? | Dilatation de chaque maillon d'après les courbes de 93 matériaux |

Les tolérances viennent de l'ISO 286 (IT1 à IT18, positions a à zc et A à ZC) ou des écarts ES / EI saisis.

## Navigateur ou bureau

| | Navigateur | Bureau (Windows) |
|---|---|---|
| Installation | aucune | un installateur (Python compris) |
| Démarrage | environ 5 à 10 s la première fois | quelques secondes |
| Internet | au premier chargement, puis au premier dossier et au premier export Excel | jamais après l'installation |
| Données | restent dans votre navigateur | restent sur votre ordinateur |
| En plus | lien de partage (l'étude est dans l'adresse), « Mes études », recherche (`/`), téléphone | dossiers PDF et Word, enregistrement direct sur le disque |

Aucune cote n'est envoyée sur Internet. Une étude enregistrée dans une version s'ouvre dans l'autre ; les champs que
le site ne modifie pas (dérive, mesures d'atelier, levier, angle, géométrie) sont conservés et réenregistrés tels quels.
Le mode Libre existe dans les deux versions, avec moins de réglages sur le bureau (voir [LIMITES.md](LIMITES.md)).
Le bureau n'a pas encore l'onglet Tolérances ; il a « À propos » en plus sous Aides.
Le site écrit aussi dans le fichier les pièces et les contacts saisis dans la vue « Pièces » (le bureau les conserve sans les afficher ; un bureau installé avant cette version refuse un tel fichier).

**Dans les deux versions** : thème clair ou sombre, bulles d'aide, liste ISO 286 qui remplit ES et EI, dupliquer ou
déplacer un maillon, saisie « ±0,1 », copie des tableaux vers Excel, collage depuis Excel, export Excel à formules pour
vérifier le calcul, reprise de l'étude après une fermeture.

**En plus sur le bureau** : dossiers PDF et Word avec les images des graphiques, autres exports Excel (tableau de bord,
cotation), dérive et re-réglage, mesures de l'atelier (σ et moyenne), coefficients de projection (levier, angle),
tolérances géométriques ISO 1101, import d'un fichier Excel de maillons, historique de révisions.

## Limites et avertissement

Chaînes de cotes 1D est un **outil pédagogique et d'aide à la cotation**, fourni **sans garantie** : vérifiez les
résultats avant tout usage réel. Il traite **une seule dimension**, avec des lois **normale, uniforme ou triangulaire
indépendantes**.

Des tests automatisés contrôlent le calcul à partir de tableaux publiés des normes, de formules et de calculs refaits à
la main. Le dossier de validation montre que le calcul est cohérent avec ses formules, pas que ces formules
conviennent à votre cas. Ce que l'outil ne traite pas est écrit dans [LIMITES.md](LIMITES.md). Les changements de
version sont dans [CHANGELOG.md](CHANGELOG.md).

## Pour les développeurs

Depuis le code source, double-cliquer sur `1_Ouvrir_application.bat` (voir [LISEZ-MOI.txt](LISEZ-MOI.txt)), ou à la
main :

```bash
cd application
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock pytest pytest-qt pypdf
.venv\Scripts\python main.py              # application de bureau
.venv\Scripts\python -m pytest -q tests   # tests
```

Site en local, depuis la racine du dépôt, puis ouvrir <http://localhost:8000> :

```bash
python -m http.server 8000 --directory docs
```

| Dossier ou fichier | Contenu |
|---|---|
| `application/chainecotes/core`, `services`, `plots` | le calcul, sans aucune interface |
| `application/chainecotes/bureau` | l'application de bureau (PySide6) |
| `application/data`, `application/tests` | tables (ISO 286, matériaux, exemples) et tests |
| `docs/` | le site publié par GitHub Pages ; `docs/pont.py` relie la page au calcul |
| `construire_bureau.py`, `installateur.iss` | l'application autonome et l'installateur Windows |

Le site exécute avec [Pyodide](https://pyodide.org) **le même code Python** que l'application de bureau : rien n'est
réécrit en JavaScript. Après toute modification de `application/chainecotes`, de `application/data` ou de la page,
`python construire_web.py` reconstruit le calcul et versionne les scripts. `python construire_bureau.py` fabrique
l'application autonome et l'installateur ; sur GitHub, une étiquette `v*` les publie dans les Releases.
`application/tools/essai_pont.py` fait passer tous les exemples par les fonctions de la page, sans navigateur.

## Auteur et licence

Projet de **Théo Brun**, portage en Python de son application MATLAB de chaînes de cotes. Tolérances ISO 286 reprises
de MecaStruct RdM Pro ; coefficients de dilatation sourcés (NIST, Eurocodes, fiches de fabricants).
Du même auteur : [MecaStruct RdM Pro](https://github.com/theo33-oss/MecaStruct), la résistance des matériaux et les
éléments de machines (site et application de bureau).

Application réalisée par Théo Brun à l'aide de Claude, l'assistant IA d'Anthropic.

Licence [PolyForm Noncommercial 1.0.0](LICENSE) : usage non commercial autorisé ; usage commercial sur autorisation
écrite préalable de l'auteur.

---

## In English

**Chaînes de cotes 1D** is a one-dimensional tolerance stack-up calculator: worst case, statistical (RSS), Monte-Carlo
and thermal expansion, with ISO 286 tolerances. It gives a plain-language verdict, shows which dimension to act on
first and builds a validation report that redoes the calculation by hand. Calculations run locally, in your browser
(Pyodide) or in a Windows desktop app; no dimension is sent to a server.
**Educational tool, provided without warranty: always check the results.** Interface and docs are in French.
Made by Théo Brun with the help of Claude, Anthropic's AI assistant.
Licence: PolyForm Noncommercial 1.0.0.
