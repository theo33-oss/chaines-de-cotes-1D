"""Page « Libre » : plan de l'étude en lecture à gauche (VuePlan), cote condition et tableau des maillons à droite.

Le plan se lit comme le fichier d'étude (bloc facultatif « plan »). La vue est créée une seule fois et n'est jamais dans une
Section : Section.rafraichir() détruit les widgets. Barre d'outils (Maillon, Jeu, Étalonner, Sélection) au-dessus de la vue ;
chaque geste de dessin passe par le modèle puis remet le tableau des maillons à jour. Ctrl+Z / Ctrl+Y : l'historique de la fenêtre
(menu Édition) ; la veille de la fenêtre regroupe les gestes faits à moins de 0,4 s d'intervalle en un seul pas.
"""

import copy

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QSplitter,
                               QVBoxLayout, QWidget)

from chainecotes.bureau import editeur, planimage, state, widgets
from chainecotes.bureau.libre_modele import ModeleLibre
from chainecotes.bureau.vueplan import AIDE_OUTILS, OUTILS, TOUCHES_OUTILS, VuePlan
from chainecotes.bureau.widgets import Page, Section, Zone, defilable


ARRONDIS = ((0.1, "0,1 mm"), (0.5, "0,5 mm"), (1.0, "1 mm"), (None, "Aucun"))  # comme le site


class PageLibre(Page):
    def construire(self) -> None:
        self.modele: ModeleLibre | None = None
        self.vue = VuePlan()  # créée une fois : le zoom survit aux rafraîchissements
        self.haut = Section(self, self._tete)
        self.droite = Section(self, self._saisie)
        self.sections += [self.haut, self.droite]
        self.d.addWidget(self.haut)
        gauche = QWidget()
        colonne = QVBoxLayout(gauche)
        colonne.setContentsMargins(0, 0, 0, 0)
        colonne.setSpacing(4)
        barre = QHBoxLayout()
        barre.setSpacing(4)
        self.boutons: dict[str, QPushButton] = {}
        groupe = QButtonGroup(self)
        touches = {v: k for k, v in TOUCHES_OUTILS.items()}
        for nom, libelle in OUTILS.items():
            b = QPushButton(f"{libelle} ({touches[nom].name[-1]})")
            b.setObjectName("bouton")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setToolTip(AIDE_OUTILS[nom])
            b.clicked.connect(lambda _=False, n=nom: self.vue.setOutil(n))
            groupe.addButton(b)
            barre.addWidget(b)
            self.boutons[nom] = b
        self.boutonSupprimer = QPushButton("Supprimer")
        self.boutonSupprimer.setObjectName("bouton")
        self.boutonSupprimer.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.boutonSupprimer.setToolTip("Supprimer la sélection (Suppr)")
        self.boutonSupprimer.setEnabled(False)
        self.boutonSupprimer.clicked.connect(lambda _=False: self.vue.supprimerSelection())
        barre.addWidget(self.boutonSupprimer)
        barre.addStretch(1)
        self.boutonImporter = self._bouton("Importer un plan…", self.importerPlan)
        self.boutonRetirer = self._bouton("Retirer l'image", self.retirerImage)
        self.boutonRetrouver = self._bouton("Retrouver l'image…", self.retrouverPlan)
        for b in (self.boutonImporter, self.boutonRetirer, self.boutonRetrouver):
            barre.addWidget(b)
        colonne.addLayout(barre)
        colonne.addLayout(self._barreReglages())
        self.messageImage = QLabel()
        self.messageImage.setWordWrap(True)
        self.messageImage.hide()
        colonne.addWidget(self.messageImage)
        self._empreinteAffichee: str | None = None
        self.banniere = QFrame()
        ligne = QHBoxLayout(self.banniere)
        ligne.setContentsMargins(8, 4, 8, 4)
        ligne.addWidget(QLabel("Plan non étalonné : les cotes restent à saisir."), 1)
        self.boutonEtalonner = QPushButton("Étalonner")
        self.boutonEtalonner.setObjectName("bouton")
        self.boutonEtalonner.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.boutonEtalonner.clicked.connect(lambda: self.vue.setOutil("etalonner"))
        ligne.addWidget(self.boutonEtalonner)
        self.banniere.hide()
        colonne.addWidget(self.banniere)
        self.avertPlan = QLabel()  # jeu vertical ou oblique, étalonnage trop court
        self.avertPlan.setWordWrap(True)
        self.avertPlan.hide()
        colonne.addWidget(self.avertPlan)
        colonne.addWidget(self.vue, 1)
        self.etatBoucle = QLabel()  # boucle fermée ou ouverte, flèches hors boucle, échelle
        self.etatBoucle.setWordWrap(True)
        self.etatBoucle.hide()
        colonne.addWidget(self.etatBoucle)
        self.aide = QLabel(AIDE_OUTILS[self.vue.outil])
        self.aide.setWordWrap(True)
        colonne.addWidget(self.aide)
        self.vue.statut.connect(self.aide.setText)
        self.vue.changement.connect(self._majOutils)
        self.vue.selectionChangee.connect(self._majSelection)
        self.vue.modifie.connect(self._apresGeste)
        self.vue.flecheChoisie.connect(self._choisirLigne)
        self._majOutils()
        partage = QSplitter(Qt.Orientation.Horizontal)
        partage.addWidget(gauche)
        partage.addWidget(defilable(self.droite))
        partage.setStretchFactor(0, 3)
        partage.setStretchFactor(1, 2)
        partage.setSizes([840, 560])
        partage.setChildrenCollapsible(False)
        self.partage = partage
        self.d.addWidget(partage, 1)

    def _bouton(self, libelle: str, action) -> QPushButton:
        b = QPushButton(libelle)
        b.setObjectName("bouton")
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda _=False: action())
        return b

    def _barreReglages(self) -> QHBoxLayout:
        """Réglages du plan (axe, angle, arrondi) et gestes sur la flèche choisie (retirer du tableau, retourner)."""
        barre = QHBoxLayout()
        barre.setSpacing(4)
        self.choixAxe = QComboBox()
        self.choixAxe.addItem("Horizontal", "h")
        self.choixAxe.addItem("Vertical", "v")
        self.choixAxe.activated.connect(lambda _: self._regler(lambda m: m.definirAxe(self.choixAxe.currentData())))
        self.boutonAngle = self._bouton("Angle", self._basculerAngle)
        self.boutonAngle.setCheckable(True)
        self.boutonAngle.setToolTip("Actif : une flèche oblique donne sa vraie longueur et un angle. Inactif : sa projection sur l'axe.")
        self.choixArrondi = QComboBox()
        for valeur, libelle in ARRONDIS:
            self.choixArrondi.addItem(libelle, valeur)
        self.choixArrondi.activated.connect(lambda _: self._regler(lambda m: m.definirArrondi(self.choixArrondi.currentData())))
        self.boutonTableau = self._bouton("Retirer du tableau", self._retirerOuRendre)
        self.boutonRetourner = self._bouton("Retourner", self._retourner)
        self.boutonRetourner.setToolTip("Inverser le sens de la flèche ou du jeu choisi")
        self.case15 = QCheckBox("Aimanter à 15°")
        self.case15.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.case15.toggled.connect(lambda oui: setattr(self.vue, "pas15", oui))
        for w in (QLabel("Axe"), self.choixAxe, self.case15, self.boutonAngle, QLabel("Arrondi des cotes"), self.choixArrondi,
                  self.boutonTableau, self.boutonRetourner):  # fmt: skip
            barre.addWidget(w)
        barre.addStretch(1)
        return barre

    def _regler(self, action, message: str = "") -> None:
        """Applique un réglage au modèle, puis remet le dessin et le tableau d'aplomb."""
        if self.modele is None:
            return
        action(self.modele)
        self.vue.recharger()
        if message:
            self.aide.setText(message)
        self._apresGeste()

    def _basculerAngle(self) -> None:
        self._regler(lambda m: m.definirParallele(not m.parallele))

    def _retirerOuRendre(self) -> None:
        sel = self.vue.selection
        if not sel or sel[0] != "fleche":
            return
        f = sel[1]
        if not f.get("liaison"):
            self._regler(lambda m: m.retirerDuTableau(f), "Flèche retirée du tableau : elle devient une liaison.")
        elif self.modele.rendreAuTableau(f):
            self._regler(lambda m: None, "Flèche rendue au tableau.")
        else:
            self.aide.setText("Cette flèche est perpendiculaire à l'axe : elle ne peut pas être un maillon.")

    def _retourner(self) -> None:
        sel = self.vue.selection
        if sel and sel[0] in ("fleche", "jeu"):
            self._regler(lambda m: m.retourner(sel[1]), "Flèche retournée.")

    def _majSelection(self) -> None:
        self.boutonSupprimer.setEnabled(bool(self.vue.elements))
        sel = self.vue.selection
        f = sel[1] if sel and sel[0] == "fleche" else None
        self.boutonTableau.setEnabled(f is not None)
        self.boutonTableau.setText("Rendre au tableau" if f is not None and f.get("liaison") else "Retirer du tableau")
        self.boutonRetourner.setEnabled(bool(sel) and sel[0] in ("fleche", "jeu"))

    def _majReglages(self) -> None:
        m = self.modele
        if m is None:
            return
        self.choixAxe.setCurrentIndex(self.choixAxe.findData(m.plan["axe"]))
        self.boutonAngle.setChecked(not m.parallele)
        pas = m.arrondi
        rang = next((i for i in range(self.choixArrondi.count()) if self.choixArrondi.itemData(i) == pas), -1)
        if rang < 0:  # pas venu d'un fichier
            self.choixArrondi.addItem(f"{pas:g} mm".replace(".", ","), pas)
            rang = self.choixArrondi.count() - 1
        self.choixArrondi.setCurrentIndex(rang)

    def afficher(self) -> None:
        super().afficher()
        self._synchroniser()

    def _synchroniser(self) -> None:
        """Le modèle suit l'étude : un nouveau problème donne un nouveau modèle et une vue ajustée ; sinon la vue se relit."""
        p = state.probleme()
        if self.modele is None or self.modele.probleme is not p:
            self.modele = ModeleLibre(p)
            self.modele._noterCotes()  # cotes du tableau connues : une cote retapée sera reconnue
            self.vue.definirModele(self.modele)
            self._empreinteAffichee = None
            self._afficherImage(force=True)  # sans image : « Retirer » grisé, « Retrouver » caché
            self._majOutils()
        else:
            self.vue.recharger()
            self._afficherImage()

    # ----- image du plan -----

    def _message(self, texte: str = "") -> None:
        self.messageImage.setText(texte)
        self.messageImage.setVisible(bool(texte))

    def _afficherImage(self, force: bool = False) -> None:
        """Montre l'image du plan de l'étude : cache, puis fichier à côté du .json ; sinon bouton « Retrouver l'image… »."""
        meta = self.modele.plan.get("image") if self.modele else None
        emp = meta["empreinte"] if meta else None
        if emp == self._empreinteAffichee and not force:
            return
        self._empreinteAffichee = emp
        image = planimage.retrouver(meta, state.chemin()) if meta else None
        self.vue.definirModele(self.modele)  # la taille du plan peut avoir changé : scène et cadrage
        self.vue.definirImage(image)
        self.boutonRetirer.setEnabled(bool(meta))
        self.boutonRetrouver.setVisible(bool(meta) and image is None)
        if meta and image is None:
            self._message(f"Image du plan absente (« {meta['nom']} ») : elle n'est pas gardée sur cet ordinateur. "
                          "Les points et les cotes restent valables ; cliquez sur « Retrouver l'image… ».")
        else:
            self._message()

    def importerPlan(self) -> None:
        chemin, _ = QFileDialog.getOpenFileName(self, "Importer un plan", "", planimage.filtreFichiers())
        if chemin:
            self.importerFichier(chemin)

    def demanderChoixImage(self) -> str:
        """Le plan contient déjà des maillons dessinés : « garder », « supprimer » ou « annuler » (à patcher dans les tests)."""
        q = QMessageBox(self)
        q.setIcon(QMessageBox.Icon.Question)
        q.setWindowTitle("Importer un plan")
        q.setText("Le plan contient déjà des points et des flèches.")
        garder = q.addButton("Garder les maillons dessinés", QMessageBox.ButtonRole.AcceptRole)
        supprimer = q.addButton("Supprimer les maillons dessinés", QMessageBox.ButtonRole.DestructiveRole)
        annuler = q.addButton("Annuler", QMessageBox.ButtonRole.RejectRole)
        q.setDefaultButton(garder)
        q.setEscapeButton(annuler)
        q.exec()
        return {garder: "garder", supprimer: "supprimer"}.get(q.clickedButton(), "annuler")

    def importerFichier(self, chemin, choix: str | None = None) -> bool:
        """Importe l'image : empreinte, cache, bloc plan.image ; une autre image efface l'échelle (avertissement).

        Plan déjà dessiné : `choix` ("garder", "supprimer", "annuler") ou, sans lui, la question posée à l'utilisateur."""
        if self.modele is None:
            return False
        try:
            image, meta = planimage.lireImage(chemin)
        except planimage.ErreurPlan as e:
            self._message(str(e))
            return False
        efface = False
        if self.modele.points or self.modele.fleches or self.modele.jeu:
            choix = choix or self.demanderChoixImage()
            if choix == "annuler":
                return False
            efface = choix == "supprimer"
        if efface:
            self.modele.effacerPlan()
        note = self.modele.definirImage(meta)
        if not planimage.garder(chemin, meta["empreinte"]):
            note += " Le plan n'a pas pu être gardé sur cet ordinateur : il faudra le retrouver à la prochaine ouverture."
        self._empreinteAffichee = meta["empreinte"]
        self.vue.definirModele(self.modele)  # nouvelle taille de plan : scène et cadrage
        self.vue.definirImage(image)
        self.boutonRetrouver.hide()
        self._message(f"Plan « {meta['nom']} » importé ({meta['largeur']} × {meta['hauteur']} px)." + (" " + note.strip() if note else ""))
        self._apresGeste()
        return True

    def retirerImage(self) -> None:
        if self.modele is None or not self.modele.plan.get("image"):
            return
        self.modele.retirerImage()
        self._empreinteAffichee = None
        self.vue.definirModele(self.modele)
        self.vue.definirImage(None)
        self.boutonRetrouver.hide()
        self._message("Image retirée : la grille la remplace.")
        self._apresGeste()

    def retrouverPlan(self) -> None:
        chemin, _ = QFileDialog.getOpenFileName(self, "Retrouver l'image du plan", "", planimage.filtreFichiers())
        if chemin:
            self.retrouverFichier(chemin)

    def retrouverFichier(self, chemin) -> bool:
        meta = self.modele.plan.get("image") if self.modele else None
        if not meta:
            return False
        try:
            image = planimage.depuisFichier(chemin, meta)
        except planimage.ErreurPlan as e:
            self._message(str(e))
            return False
        self.vue.definirImage(image)
        self.boutonRetrouver.hide()
        self._message()
        return True

    def maj(self) -> None:
        """Saisie modifiée (condition, tableau) : une cote retapée redessine la flèche (et n'est plus écrasée par le dessin) ; le zoom reste."""
        if self.modele is not None:
            avant = copy.deepcopy(self.modele.probleme["maillons"])
            if not self.modele.synchroniserTableau():
                self.modele.recalculerTout(False)
            if self.modele.remarque:  # sens ou angle retapé sur une ligne dessinée : remis d'aplomb, on le dit
                self.aide.setText(self.modele.remarque)
            if self.modele.probleme["maillons"] != avant:  # le dessin a réécrit des cases : le tableau est rebâti hors de son propre rappel
                QTimer.singleShot(0, self.droite.rafraichir)
        self._synchroniser()
        self._majOutils()

    def _majOutils(self) -> None:
        self.boutons[self.vue.outil].setChecked(True)
        self._majReglages()
        self._majSelection()
        self.banniere.setVisible(self.vue.proposeEtalon and self.modele is not None and not self.modele.echelle)
        m = self.modele
        refus = m.refusCalcul() if m else ""
        manque = f"Calcul impossible pour l'instant, {refus}" if refus else ""
        texte = "\n".join(t for t in (manque, m.avertissementJeu(), m.avertissementSomme(), m.avertissementEtalonnage()) if t) if m else ""
        self.avertPlan.setText(texte)
        fond, encre = widgets.COULEURS_MESSAGE["avertissement"]
        self.avertPlan.setStyleSheet(f"background:{fond};color:{encre};padding:8px;border-radius:5px;")
        self.avertPlan.setVisible(bool(texte))
        niveau, etat = m.etatBoucle() if m else ("", "")
        if m and m.echelle:
            etat = f"{etat} Échelle : 1 px = {f'{m.echelle:.4g}'.replace('.', ',')} mm.".strip()
            niveau = niveau or "info"
        self.etatBoucle.setText(etat)
        if etat:
            fond, encre = widgets.COULEURS_MESSAGE[niveau]
            self.etatBoucle.setStyleSheet(f"background:{fond};color:{encre};padding:6px;border-radius:5px;")
        self.etatBoucle.setVisible(bool(etat))

    def _apresGeste(self) -> None:
        """Le dessin a changé le plan : le tableau des maillons (et la cote condition) repartent du problème."""
        state.v[editeur.CLE_VERSION] = state.v.get(editeur.CLE_VERSION, 0) + 1
        self.droite.rafraichir()
        self._majOutils()
        surveiller = getattr(self.fenetre, "_surveiller", None)
        if surveiller:
            surveiller()

    def _choisirLigne(self, rang: int) -> None:
        """Une flèche choisie sur le plan sélectionne sa ligne dans le tableau."""
        if state.v.get(editeur.CLE_SELECTION) != rang:
            state.v[editeur.CLE_SELECTION] = rang
            self.droite.rafraichir()

    def _tete(self, z: Zone) -> None:
        z.modes("libre")
        z.titre("Plan de l'étude")
        plan = state.probleme().get("plan")
        z.texte("Vue du plan enregistré dans l'étude : points, flèches des maillons, liaisons, jeu et cotes. "
                "Molette : zoom ; touche 0 : tout voir. Outils D, J, C, E, V : voir la barre au-dessus du plan." if plan else
                "Cette étude n'a pas de plan : tracez des flèches avec l'outil Maillon (D) ; la grille remplace l'image pour l'instant.")  # fmt: skip

    def _saisie(self, z: Zone) -> None:
        replis = z.repliable("Cote condition", ouvert=True)
        editeur.editeurCondition(replis, self.maj)
        z.sousTitre("Maillons")
        editeur.editeurMaillons(z, self.maj)
