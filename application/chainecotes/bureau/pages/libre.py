"""Page « Libre » : plan de l'étude en lecture à gauche (VuePlan), cote condition et tableau des maillons à droite.

Le plan se lit comme le fichier d'étude (bloc facultatif « plan »). La vue est créée une seule fois et n'est jamais dans une
Section : Section.rafraichir() détruit les widgets. Le dessin sur le plan viendra dans une phase suivante.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSplitter

from chainecotes.bureau import editeur, state
from chainecotes.bureau.libre_modele import ModeleLibre
from chainecotes.bureau.vueplan import VuePlan
from chainecotes.bureau.widgets import Page, Section, Zone, defilable


class PageLibre(Page):
    def construire(self) -> None:
        self.modele: ModeleLibre | None = None
        self.vue = VuePlan()  # créée une fois : le zoom survit aux rafraîchissements
        self.haut = Section(self, self._tete)
        self.droite = Section(self, self._saisie)
        self.sections += [self.haut, self.droite]
        self.d.addWidget(self.haut)
        partage = QSplitter(Qt.Orientation.Horizontal)
        partage.addWidget(self.vue)
        partage.addWidget(defilable(self.droite))
        partage.setStretchFactor(0, 3)
        partage.setStretchFactor(1, 2)
        partage.setSizes([840, 560])
        partage.setChildrenCollapsible(False)
        self.partage = partage
        self.d.addWidget(partage, 1)

    def afficher(self) -> None:
        super().afficher()
        self._synchroniser()

    def _synchroniser(self) -> None:
        """Le modèle suit l'étude : un nouveau problème donne un nouveau modèle et une vue ajustée ; sinon la vue se relit."""
        p = state.probleme()
        if self.modele is None or self.modele.probleme is not p:
            self.modele = ModeleLibre(p)
            self.vue.definirModele(self.modele)
        else:
            self.vue.recharger()

    def maj(self) -> None:
        """Saisie modifiée (condition, tableau) : le plan se redessine, le zoom reste."""
        self._synchroniser()

    def _tete(self, z: Zone) -> None:
        z.modes("libre")
        z.titre("Plan de l'étude")
        plan = state.probleme().get("plan")
        z.texte("Vue du plan enregistré dans l'étude : points, flèches des maillons, liaisons, jeu et cotes. "
                "Molette : zoom ; glisser : déplacer ; touche 0 : tout voir." if plan else
                "Cette étude n'a pas de plan : la grille est vide. Le dessin sur le plan arrive dans une prochaine version.")  # fmt: skip

    def _saisie(self, z: Zone) -> None:
        replis = z.repliable("Cote condition", ouvert=True)
        editeur.editeurCondition(replis, self.maj)
        z.sousTitre("Maillons")
        editeur.editeurMaillons(z, self.maj)
